import copy
import json
from pathlib import Path
import tempfile
import unittest

import ezdxf
from bsa.drawing_document import author, audit, run, validate, verify

ROOT=Path(__file__).resolve().parents[1]


class DrawingDocumentTests(unittest.TestCase):
    def setUp(self):
        self.spec=json.loads((ROOT/'examples/drawing-document.json').read_text())
        self.tmp=tempfile.TemporaryDirectory(dir=ROOT/'runs');self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def drawings(self):
        doc,_=author(self.spec);a=self.root/'source.dxf';b=self.root/'changed.dxf';doc.saveas(a);doc.saveas(b)
        return a,b

    def test_local_nts_note_does_not_change_the_sheet_scale(self):
        next(e for e in self.spec['entities'] if e['kind']=='text')['text']='Key plan / NTS'
        for scale in (1, 50):
            self.spec['sheet'].update(scale=scale, window=[0,0,290*scale,200*scale], reference_length=50*scale)
            doc, ref = author(self.spec)
            frame = [t.dxf.text for t in doc.modelspace().query('TEXT') if t.dxf.layer=='BSA_DOC_FRAME']
            self.assertIn(f'DEMO-01 | 1:{scale} | mm', frame)
            self.assertIn(f'Reference {50*scale} mm', frame)
            bar = doc.entitydb[ref].dxf
            self.assertEqual((bar.end.x-bar.start.x)/scale, 50)

    def test_nts_needs_paper_coordinates_and_cannot_mask_dimensions(self):
        self.spec['sheet']['not_to_scale'] = True
        with self.assertRaisesRegex(ValueError, 'NTS'):
            validate(self.spec)
        dims = [e for e in self.spec['entities'] if e['kind']=='dimension']
        self.spec['entities'] = [e for e in self.spec['entities'] if e not in dims]
        self.spec['blocks']['VALVE'].append(dims[0])
        with self.assertRaisesRegex(ValueError, 'dimensions inside symbol definitions'):
            validate(self.spec)
        self.spec['blocks']['VALVE'].pop()
        for flag, scale, units in (('NTS',1,'mm'),(1,1,'mm'),(True,50,'mm'),(True,1,'m')):
            with self.subTest(flag=flag,scale=scale,units=units), self.assertRaisesRegex(ValueError, 'NTS'):
                self.spec['sheet'].update(not_to_scale=flag, scale=scale)
                self.spec['units']=units
                validate(self.spec)

    def test_native_true_colour_and_right_aligned_text_keep_effective_style_and_position(self):
        from bsa.drawing_document import compare_documents
        def drawing(aci,baseline,anchor=40):
            doc=ezdxf.new()
            layer=doc.layers.new("Tags",dxfattribs={"color":aci})
            layer.rgb=(24,45,62)
            doc.modelspace().add_text("VAV-010",dxfattribs=dict(layer="Tags",insert=(baseline,10),
                                       halign=2,align_point=(anchor,10),height=2.5))
            return doc
        source=drawing(7,40)
        self.assertTrue(compare_documents(source,drawing(169,32))["editable_entity_correspondence"])
        with self.assertRaises(ValueError):
            compare_documents(source,drawing(169,32,anchor=41))
        changed=drawing(169,32)
        changed.layers.get("Tags").rgb=(23,45,62)
        with self.assertRaises(ValueError):
            compare_documents(source,changed)

    def test_dimensions_preserve_real_measurements_and_unit_scale(self):
        before=copy.deepcopy(self.spec)
        doc,_=author(self.spec)
        self.assertEqual(self.spec,before)
        dims=list(doc.modelspace().query('DIMENSION'))
        for dim,expected in zip(dims,[105.,55.,30.]):self.assertAlmostEqual(float(dim.get_measurement()),expected,places=10)
        for d in dims:
            self.assertEqual(d.get_acad_dstyle(d.get_dim_style())['dimlfac'],1.)
            self.assertTrue(list(d.virtual_entities()))
        a,b=self.drawings();self.assertEqual(audit(a,b)['entity_types']['DIMENSION'],3)

    def test_print_typeface_and_weight_survive_reopen(self):
        from bsa.drawing_document import compare_documents
        self.spec["sheet"]["typeface"] = "sans"
        item = next(e for e in self.spec["entities"] if e["kind"] == "text")
        item["emphasis"] = "bold"
        source, _ = author(self.spec)
        actual, _ = author(self.spec)
        self.assertTrue(compare_documents(source, actual)["editable_entity_correspondence"])
        actual.styles.get("BSA_HEADING").dxf.font = "arial.ttf"
        with self.assertRaisesRegex(ValueError, "typeface"):
            compare_documents(source, actual)

    def test_symbol_and_dimension_mutation_rejected(self):
        for mutation in ('symbol','dimension','layer','hidden','units'):
            with self.subTest(mutation=mutation):
                a,b=self.drawings();d=ezdxf.readfile(b)
                if mutation=='symbol':d.blocks['VALVE'].query('CIRCLE')[0].dxf.radius=2
                elif mutation=='dimension':
                    dim=d.modelspace().query('DIMENSION')[0];o=dim.override();o['dimlfac']=100;o.commit()
                elif mutation=='layer':d.layers.get('GEOMETRY').off()
                elif mutation=='hidden':d.modelspace().query('LINE')[0].dxf.invisible=1
                else:d.units=6
                d.saveas(b)
                with self.assertRaises(ValueError):audit(a,b)

    def test_polyline_roundtrip_noise_uses_existing_numeric_bound(self):
        from bsa.drawing_document import compare_documents
        a,_=author(self.spec);b,_=author(self.spec)
        obj=b.modelspace().query('LWPOLYLINE')[0]
        points=[list(v) for v in obj.get_points()];points[0][0]+=1e-10;obj.set_points(points)
        self.assertTrue(compare_documents(a,b)['editable_entity_correspondence'])
        points=[list(v) for v in obj.get_points()];points[0][0]+=.01;obj.set_points(points)
        with self.assertRaises(ValueError):compare_documents(a,b)

    def test_bad_coordinates_duplicate_identity_and_nested_blocks_rejected(self):
        for mutation in ('nan','identity','nested','runtime'):
            with self.subTest(mutation=mutation):
                s=copy.deepcopy(self.spec)
                if mutation=='nan':s['entities'][0]['points'][0][0]=float('nan')
                elif mutation=='identity':s['entities'][1]['id']=s['entities'][0]['id']
                elif mutation=='nested':s['blocks']['VALVE'].append(copy.deepcopy(next(e for e in s['entities'] if e['kind']=='insert')))
                else:s['autocad']='untrusted document-selected executable'
                with self.assertRaises(ValueError):validate(s)

    def test_no_native_claim_without_autocad_and_no_overwrite(self):
        p=self.root/'drawing.json';p.write_text(json.dumps(self.spec));out=self.root/'result'
        r=run(p,out);self.assertFalse(r['native_reopen_pass']);self.assertFalse((out/'Drawing.dwg').exists())
        with self.assertRaises(ValueError):run(p,out)

    def test_rehashed_geometry_forgery_and_source_changes_rejected(self):
        from bsa.cli import digest
        p=self.root/'drawing.json';p.write_text(json.dumps(self.spec));out=self.root/'result';run(p,out)
        self.assertTrue(verify(p,out)['integrity_pass'])
        doc=ezdxf.readfile(out/'Drawing.dxf');doc.modelspace().query('CIRCLE')[0].dxf.radius=12;doc.saveas(out/'Drawing.dxf')
        result=json.loads((out/'drawing-result.json').read_text());result['dxf_sha256']=digest(out/'Drawing.dxf')
        (out/'drawing-result.json').write_text(json.dumps(result))
        with self.assertRaisesRegex(ValueError,'entity or symbol mismatch'):verify(p,out)
        p.write_text(json.dumps(dict(self.spec,source='Changed source')))
        with self.assertRaisesRegex(ValueError,'source, methods'):verify(p,out)


if __name__=='__main__':unittest.main()
