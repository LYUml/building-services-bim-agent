import copy
import json
import unittest
import ezdxf
from bsa.spatial_terminal_drawing import run,verify
from bsa.cli import digest
from tests import test_spatial_terminal_performance as fixtures

class SpatialTerminalDrawingTests(unittest.TestCase):
    def test_saved_source_geometry_flows_and_tampering(self):
        f=fixtures.SpatialTerminalPerformanceTests();f.setUp();self.addCleanup(f.temp.cleanup);out,_=f.run_workflow()
        settings=f.root/'drawing-settings.json';settings.write_text(json.dumps(dict(annotation_height_m=.08,source='Explicit synthetic annotation design choice')))
        allocation = out / 'terminal-allocation/terminal-allocation.json'
        report = json.loads(allocation.read_bytes())
        rooms = report['calculation']['rooms']
        spaces = json.loads((out / 'recognition/result.json').read_bytes())['payload']['spaces']
        # JSON object order cannot define the R1, R2, ... tags on the sheet.
        report['calculation']['rooms'] = dict(reversed(list(rooms.items())))
        allocation.write_text(json.dumps(report))
        folder=f.root/'drawing';r=run(allocation,settings,folder)
        for i, space in enumerate(spaces, 1):
            terminals = rooms[space['id']]['allocation']['terminals']
            self.assertEqual(r['id_bindings'][f'R{i}'], dict(
                room_id=space['id'], terminals={f'R{i}-T{j}': t['id'] for j, t in enumerate(terminals, 1)}))
        self.assertFalse(r['native_reopen_pass']);self.assertEqual(r['entity_count'],18)
        drawing=folder/'Terminal Airflow Schematic.dxf';doc=ezdxf.readfile(drawing)
        self.assertIn('TERMINAL AIRFLOW SCHEMATIC',[e.dxf.text for e in doc.modelspace().query('TEXT')])
        self.assertEqual(len(doc.modelspace().query('POINT')),3);self.assertEqual(len(doc.modelspace().query('LWPOLYLINE')),3)
        points = [list(e.dxf.location)[:2] for e in doc.modelspace().query('POINT')]
        self.assertEqual(points, [t['center_m'] for s in spaces for t in rooms[s['id']]['allocation']['terminals']])
        record = folder / 'drawing.json'
        changed = copy.deepcopy(r)
        changed['id_bindings']['R1']['room_id'] = spaces[-1]['id']
        record.write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError, 'identity bindings'):
            verify(folder)

        def reject_rehashed(message):
            doc.saveas(drawing)
            record.write_text(json.dumps(dict(r, dxf_sha256=digest(drawing))))
            with self.assertRaisesRegex(ValueError, message):
                verify(folder)

        doc.header['$PDMODE'] = 1
        reject_rehashed('cross markers')
        doc.header['$PDMODE'] = 3
        doc.layers.get('BSA_FLOW').off()
        reject_rehashed('plottable')
        doc.layers.get('BSA_FLOW').on()
        point = next(iter(doc.modelspace().query('POINT')))
        point.dxf.invisible = 1
        reject_rehashed('Visible')
        point.dxf.invisible = 0
        point.dxf.location = (999, 999, 0)
        reject_rehashed('source replay')
        with self.assertRaises(ValueError):run(out/'terminal-allocation/terminal-allocation.json',settings,folder)

    def test_room_label_anchor_independent_of_boundary_start(self):
        from bsa.spatial_terminal_drawing import expected
        report={'calculation':{'rooms':{'room':dict(floor_elevation_m=0,allocation=dict(terminals=[]))}}}
        producer=dict(payload_schema='bsa.spatial-polygons/1',payload=dict(spaces=[dict(id='room',boundary_vertices=[[0,0],[4,0],[4,3],[0,3]])]))
        settings=dict(annotation_height_m=.2,source='Synthetic annotation control')
        first=expected(report,producer,settings);changed=copy.deepcopy(producer);points=changed['payload']['spaces'][0]['boundary_vertices'];changed['payload']['spaces'][0]['boundary_vertices']=points[2:]+points[:2]
        labels=lambda rows:[r for r in rows if r['kind']=='TEXT']
        self.assertEqual(labels(first),labels(expected(report,changed,settings)))
