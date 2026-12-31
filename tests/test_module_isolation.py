"""Run engineering leaves in fresh processes with no CAD, BIM or drawing SDKs."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from textwrap import dedent

ROOT = Path(__file__).resolve().parents[1]

HARNESS = """\
import sys, json
sys.path.insert(0, sys.argv[1])
forbidden = {
    "bpy", "ifcopenshell", "openstudio", "rhino3dm", "win32com", "pythoncom",
    "pyrevit", "ezdxf", "reportlab", "fitz", "pypdf", "mcp",
}
attempts = []

class NoHost:
    def find_spec(self, fullname, path, target=None):
        if fullname.partition(".")[0] in forbidden:
            attempts.append(fullname)
            raise ImportError("No host in this process: " + fullname)

sys.meta_path.insert(0, NoHost())
"""
RESULT = """
print(json.dumps(dict(
    attempted=attempts,
    loaded=sorted(forbidden.intersection(sys.modules)),
    modules=sorted(k[4:] for k in sys.modules if k.startswith("bsa.")),
    result=result,
), allow_nan=False))
"""


def isolated(code, allowed, *, stdlib=False):
    cmd = [sys.executable, "-I", "-B"]
    if stdlib:
        cmd.append("-S")
    proc = subprocess.run(
        [*cmd, "-c", HARNESS + dedent(code) + RESULT, str(ROOT / "src")],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode:
        raise AssertionError(proc.stderr or proc.stdout)
    data = json.loads(proc.stdout)
    unexpected = sorted(set(data["modules"]) - set(allowed))
    if unexpected or data["attempted"] or data["loaded"]:
        raise AssertionError(
            f"Outside engineering boundary {unexpected}, attempted {data['attempted']}, loaded {data['loaded']}"
        )
    return data["result"]


class HostFreeTests(unittest.TestCase):
    def test_measured_glass_and_wall_contacts_need_only_plan_geometry(self):
        result = isolated(
            """
            import shapely as sh
            from bsa.roomair.survey import envelope
            from bsa.split_system import space_boundaries, survey_rooms

            boxes = [(-.2, 0, 0, 3), (0, -.2, 4, 0), (4, 0, 4.2, 3), (0, 3, 4, 3.2)]
            walls = {str(i): dict(p=sh.box(*v), z=0, h=3, kind="WALL") for i,v in enumerate(boxes)}
            links = [dict(wall=k, kind="PHYSICAL", boundary="EXTERNAL" if k == "1" else "INTERNAL")
                     for k in walls]
            room = dict(id="a", p=sh.box(0, 0, 4, 3), h=3, z=0)
            faces = space_boundaries.physical(room, walls, dict(wall_boundaries=links))
            win = dict(id="w", m2=1.5, center=[2, -.1], east=0, north=-1)
            zone = dict(id="a", **envelope(room, None, [win], physical=faces))
            data = dict(
                elements=[dict(id="a", guid="A"), dict(
                    id="w", guid="W", kind="WINDOW", wkt=sh.box(1.5, -.2, 2.5, 0).wkt, h=1.5,
                )],
                rooms={"A": dict(exterior_windows=["W"])},
            )
            survey_rooms.verify_glazing(data, dict(zones=[zone], scope_ids=["a"]))
            result = zone["glass_m2"], zone["facade_m"], sum(e["glass"] for e in zone["edges"])
            """,
            {
                "roomair", "roomair.survey", "roomair.room_use", "roomair.occupancy_schedule",
                "roomair.outdoor_loads", "unit_selection", "unit_selection.temperatures",
                "split_system", "split_system.space_boundaries", "split_system.opening_policy",
                "split_system.survey_rooms", "field", "field.spaces",
            },
        )
        self.assertEqual(result, [1.5, 4, 1.5])

    def test_installed_air_choice_and_provisional_heat_need_no_pdf_or_solver(self):
        result = isolated(
            """
            from bsa.roomair import radiant_trials

            trial = dict(index=1, zone="Z", results=dict(
                base=dict(failed_h=0), near_rating=dict(failed_h=2),
            ))
            study = dict(
                selected=0, attempts=[dict(heat=22), dict(radiant=dict(key="Z"))],
                radiant=dict(installed=False, baseline=0, trials=[trial]),
            )
            selected = radiant_trials.selected_air(study)
            rows = radiant_trials.checked(study)
            result = selected, radiant_trials.triggers(rows)
            """,
            {"roomair", "roomair.radiant_trials", "roomair.control_checks", "roomair.simulation_time"},
            stdlib=True,
        )
        self.assertEqual(result, [{"heat": 22}, [1]])

    def test_native_evidence_reader_needs_no_revit_or_schema_runtime(self):
        result = isolated(
            """
            from hashlib import sha256
            from pathlib import Path
            from bsa.plant import service_capture, review_evidence

            path = Path(sys.argv[1]).parent / "benchmarks/roomair/brief.json"
            record = service_capture.read(path, sha256(path.read_bytes()).hexdigest())
            try:
                service_capture.read(path, "0" * 64)
            except ValueError:
                result = "ROOM" in record["kinds"] and callable(review_evidence.certificate)
            else:
                result = False
            """,
            {
                "plant", "plant.service_capture", "plant.review_evidence", "plant.service_topology",
                "source_refs", "project_inputs", "workspace",
            },
            stdlib=True,
        )
        self.assertTrue(result)

    def test_survey_geometry_checks_without_sheet_or_host(self):
        result = isolated(
            """
            from bsa.roomair.room_boundaries import separators, enclosures

            ring = [[0, 0], [4, 0], [4, 3], [0, 3], [0, 0]]
            room = dict(key="S", ring=ring, seed=[2, 1])
            level = dict(z=3, boundaries=[room])
            observed = dict(
                kind="Room", number="S", id=7, uid="R", origin_m=[2, 1, 3], level_m=3,
                area_m2=12, loops=[list(zip(ring, ring[1:]))],
            )
            spans, changed = separators(level)
            result = len(spans), changed, enclosures([level], [observed])["S"]["area_m2"]
            """,
            {"roomair", "roomair.room_boundaries"},
        )
        self.assertEqual(result, [4, False, 12])

    def test_synchronous_air_readings_do_not_need_a_model_or_array_runtime(self):
        result = isolated(
            """
            from bsa.split_system.coincident import Coincident
            from bsa.split_system.field_checks import STATIONS, draft_check

            units = {"A/supply_lps": "L/s", "A/return_lps": "L/s"}
            check = Coincident(units, dict(rooms={"A": dict(air=dict(target_lps=100))}))
            check.add("first", {"A/supply_lps": 110})
            check.add("second", {"A/supply_lps": 110, "A/return_lps": 98})
            flow = check.result()["flow"]["A"]
            result = [
                STATIONS, flow["samples"], flow["incomplete"], flow["above_limit"],
                draft_check(24, 24, .15), draft_check(25, 24, .35)[1],
            ]
            """,
            {"project_inputs", "split_system", "split_system.coincident", "split_system.field_checks"},
            stdlib=True,
        )
        self.assertEqual(result, [12, 1, 1, 1, [0.0, True], False])

    def test_room_brief_rejects_an_unverified_product_without_geometry_or_numpy(self):
        result = isolated(
            """
            from pathlib import Path
            from bsa.roomair import design_brief

            path = Path(sys.argv[1]).parent / "examples/optimization/roomair-low-static.json"
            brief = json.loads(path.read_bytes())["brief"]
            design_brief.validate(brief)
            brief["devices"][0][6] += 1
            try:
                design_brief.validate(brief)
            except ValueError as exc:
                result = str(exc)
            else:
                raise AssertionError("Accepted a different fan pressure for the published pair")
            """,
            {
                "plant", "plant.wenta", "plant.ventilation_inputs", "roomair",
                "roomair.control_options", "roomair.design_brief", "roomair.electricity_basis",
                "roomair.occupancy_schedule", "roomair.outdoor_loads", "roomair.preheat_options",
                "roomair.product_specs", "roomair.product_specs.samsung", "roomair.radiant_proposal",
                "roomair.room_use", "roomair.simulation_time", "split_system",
                "split_system.room_labels", "split_system.sanitary_inputs",
                "split_system.ventilation_duty", "unit_selection", "unit_selection.catalogue",
                "unit_selection.temperatures", "unit_selection.winter",
            },
            stdlib=True,
        )
        self.assertIn("AC026", result)

    def test_installed_air_pairs_recheck_without_importing_an_ifc_survey(self):
        result = isolated(
            """
            from pathlib import Path
            from bsa.roomair.control_prediction import prediction

            brief = json.loads(
                (Path(sys.argv[1]).parent / "benchmarks/low-speed/brief.json").read_bytes()
            )
            room = dict(
                key="A", id="office", h=3, net_area_m2=10, glass_m2=2,
                facade_m=4, base=False, roof=False,
            )
            row = dict(
                key="A", room="office", indoor="other", outdoor="other",
                services=dict(air=dict(fan_pa=31)),
            )
            result = prediction([room], [row], brief)
            """,
            {
                "roomair", "roomair.control_prediction", "roomair.thermal_loads",
                "roomair.room_use", "roomair.occupancy_schedule", "roomair.outdoor_loads",
                "split_system", "split_system.service_zones", "field", "field.spaces",
                "unit_selection", "unit_selection.temperatures", "unit_selection.capacity",
                "unit_selection.catalogue", "unit_selection.winter",
            },
        )
        self.assertEqual(result, [[], "A equipment change required"])

    def test_annual_control_comparison_without_simulation_or_array_packages(self):
        result = isolated(
            """
            from bsa.roomair import control_result
            from bsa.roomair.control_checks import MODES

            def annual(kwh):
                hours = dict(status="pass", unavailable_hours=0, inside_hours=95, hours=100)
                room = dict(
                    heat_c=22, comfort=hours, sensitivity=hours,
                    unmet_pass=True, unmet_heating_h=0, unmet_cooling_h=0,
                )
                return {
                    mode: dict(
                        hours=8760, total_kwh=kwh, peak_hour_kw=3, warnings=[],
                        shgc=0.3, zones={"A": room},
                    )
                    for mode in MODES
                }

            baseline, revised = annual(100), annual(98)
            revised["near_rating"]["warnings"].append("New warning")
            reasons = control_result.assess(baseline, revised, dict(max_extra_kwh=0))
            trials = [
                dict(cases=control_result.compact(report), reasons=issues)
                for report, issues in ((baseline, []), (revised, reasons))
            ]
            result = [reasons, control_result.choose(trials, ["A"])[0]]
            """,
            {"roomair", "roomair.control_result", "roomair.control_checks"},
            stdlib=True,
        )
        self.assertEqual(result, [["near_rating new simulation warning"], 0])

    def test_water_emitter_size_binds_the_room_without_the_annual_engine(self):
        result = isolated(
            """
            from bsa.roomair import emitter, radiant_proposal

            room = dict(key="A", h=3, edges=[dict(a=[0, 0], b=[4, 0], glass=2)])
            spec = dict(
                supply_c=55, drop_k=5, floor_share=0.6, pump_pa=15000, pump_efficiency=0.25,
            )
            proposal = radiant_proposal.proposal(room, spec, dict(rated_w=1000))
            point = emitter.size(proposal, 23, 1029.44)
            result = [proposal["receivers"], emitter.water_cp(52.5), point["reason"]]
            """,
            {
                "roomair", "roomair.emitter", "roomair.radiant_proposal",
                "roomair.water_properties",
            },
        )
        self.assertEqual(result, [{"AF": 0.6, "AW0": 0.4}, 4182, None])

    def test_ventilation_point_needs_no_geometry_or_annual_solver(self):
        duty = isolated(
            """
            from bsa.split_system.ventilation_duty import operating_point

            result = operating_point(
                dict(lps=42, efficiency=0.5, fan_pa=100),
                dict(required_pa=87, loaded_pa=107, margin_pa=20),
                dict(efficiency=0.5),
            )
            """,
            {
                "split_system", "split_system.ventilation_duty",
                "plant", "plant.ventilation_inputs", "plant.wenta",
            },
            stdlib=True,
        )
        self.assertEqual(duty["balance_pa"], 13)
        self.assertEqual(duty["margin_pa"], 7)
        self.assertAlmostEqual(duty["clean_w"], 8.4)
        self.assertAlmostEqual(duty["loaded_w"], 10.08)

    def test_terminal_interpolation_without_the_fan_solver_or_ifc(self):
        duty = isolated(
            """
            from bsa.plant.bank_branches import terminal
            assert "scipy" not in sys.modules
            try:
                terminal("OMNI8", 280 * 0.4719474432)
            except ValueError as error:
                assert "Outside manufacturer curve" in str(error)
            else:
                raise AssertionError("Extrapolation accepted")
            result = terminal("OMNI8", 226.5 * 0.4719474432)
            """,
            {
                "plant", "plant.bank_branches", "plant.wenta", "air_coverage", "field",
                "field.spaces", "roomair", "roomair.occupancy_schedule", "roomair.outdoor_loads",
                "roomair.room_use", "roomair.thermal_loads", "split_system",
                "split_system.product_data", "split_system.rating_curve",
                "split_system.terminal_catalogue", "unit_selection", "unit_selection.temperatures",
            },
        )
        # Halfway between the 209 and 244 cfm rows. Use the upper noise rating.
        self.assertAlmostEqual(duty["throw_m"], 9.5 * .3048)
        self.assertAlmostEqual(duty["face_pa"], .0475 * 249.08891)
        self.assertEqual(duty["mm"], 203.2)
        self.assertEqual(duty["nc_bound"], 12)

    def test_scheduled_outdoor_duty_keeps_the_source_and_design_pressure(self):
        result = isolated(
            """
            from bsa.roomair.room_use import requirements
            policy = dict(method="Sum", lps_person=4, lps_m2=.4, ach=.6, fixed_lps=6,
                          fan_pa=100, fan_efficiency=.5)
            use = dict(outdoor=policy, m2_person=10, sensible_w_person=70, latent_w_person=50)
            room = dict(id="x", key="Z", kind="office", net_area_m2=20, h=3)
            brief = dict(
                room_program=dict(
                    source="brief", basis="study", uses=dict(office=use),
                    rooms={"x":dict(people=3, source="survey")},
                ),
                simulation=dict(awake_hours=[1, 23], operating_hours=[1, 2, 22, 23, 24]),
                _ventilation_pa={"Z":80},
            )
            result = requirements(room, brief)
            """,
            {
                "unit_selection", "unit_selection.temperatures", "roomair",
                "roomair.room_use", "roomair.occupancy_schedule", "roomair.outdoor_loads",
            },
            stdlib=True,
        )
        self.assertEqual(result["source"], "survey")
        self.assertEqual(result["outdoor_lps"], 36)
        self.assertEqual(result["duty_periods"]["air"], "00-02, 21-24")
        self.assertAlmostEqual(result["fan_each_w"], 5.76)
        self.assertAlmostEqual(result["sizing_fan_w"], 7.2)

    def test_run_comparison_keeps_duty_units_and_reports_reselection(self):
        result = isolated(
            """
            from bsa.plant import bank_changes, bank_snapshot
            duty = dict(program=dict(use="test", people=3), cooling_w=1250., heating_w=840.)
            original = dict(pairs={"A":dict(model="u", valve="v")})
            revised = dict(units={"A":{}}, pairs={"A":dict(model="u", valve="w")})
            result = [
                bank_snapshot.requirements(duty, 12.3456),
                bank_changes.dx_effects(original, revised),
            ]
            """,
            {"plant", "plant.bank_snapshot", "plant.bank_changes", "plant.service_topology"},
            stdlib=True,
        )
        self.assertEqual(
            result[0],
            dict(use="test", people=3, outdoor_lps=12.346, cooling_w=1250., heating_w=840.),
        )
        self.assertEqual(result[1], {"A": "Reselected"})

    def test_restricted_end_panel_rotates_with_the_selected_cabinet(self):
        result = isolated(
            """
            import math
            import shapely as sh
            from bsa.plant.route_geometry import access
            cabinet = dict(xyz=[2, 2, 2.6], angle=math.pi / 2)
            unit = dict(size=[1.0, .6, .4], access_m=.5)
            walls = sh.box(0, 0, 4, 4)
            blocked = [sh.box(1, 2.95, 3, 3.05)]
            try:
                access(cabinet, unit, walls, blocked, .05, side=1)
            except ValueError:
                bay = access(cabinet, unit, walls, blocked, .05)
                result = [bay["side"], sh.from_wkt(bay["wkt"]).bounds]
            else:
                raise AssertionError("Blocked side accepted")
            """,
            {
                "plant", "plant.route_geometry", "plant.wall_geometry",
                "plant.interference", "plant.segment",
            },
        )
        self.assertEqual(result[0], -1)
        for value, expected in zip(result[1], [1.7, 1, 2.3, 1.5], strict=True):
            self.assertAlmostEqual(value, expected)

    def test_transit_identity_and_drain_direction_need_no_survey_reader(self):
        result = isolated(
            """
            from bsa.plant import passage_rules, pipe_receipt
            passage = dict(room="A", wall_guid="outer", source="survey",
                           via=[dict(room="B", wall_guid="partition")])
            pipe = dict(a="A", b="B", service="C")
            outlet = dict(assigned_direction="Out", direction="Out")
            passage_rules.permitted(dict(rooms=["B"], source="brief"), "A", {"A", "B"})
            passage_rules.validate(passage)
            pipe_receipt.check_flow_direction(pipe, "A", "D1", outlet)
            result = []
            for validate, args in [
                (passage_rules.validate, [dict(passage, wall_guid="partition")]),
                (pipe_receipt.check_flow_direction, [pipe, "B", "D1", outlet]),
            ]:
                try:
                    validate(*args)
                except ValueError as exc:
                    result.append(str(exc))
            """,
            {
                "plant", "plant.passage_rules", "plant.design_fields", "plant.pipe_receipt",
                "plant.drain_hydraulics", "plant.service_topology",
            },
            stdlib=True,
        )
        self.assertEqual(len(result), 2)
        self.assertIn("Repeated", result[0])
        self.assertIn("requires In", result[1])

    def test_project_input_uses_a_relative_file_and_explicit_pointer(self):
        result = isolated(
            """
            from pathlib import Path
            from bsa.project_inputs import ProjectError, local_path, pointer, relative_file
            root = Path(sys.argv[1]).resolve()
            path = local_path(root, "bsa/__init__.py")
            evidence = relative_file(root, "bsa/__init__.py")
            data = {"q/c": [{"~end": 17.5}]}
            try:
                pointer(data, "/q~1c/01")
            except ProjectError:
                result = [path == evidence, pointer(data, "/q~1c/0/~0end")]
            else:
                raise AssertionError("Ambiguous array pointer was accepted")
            """,
            {"project_inputs"},
            stdlib=True,
        )
        self.assertEqual(result, [True, 17.5])

    def test_sloped_drain_uses_measured_exterior_and_keeps_approval_open(self):
        actual = isolated(
            """
            from bsa.plant import routed_sleeves
            import shapely as sh
            building = dict(z=0, h=3, floor="L")
            face = dict(mark="W", wall="surveyed", role="exposed", opposite="EXTERNAL")
            wall = dict(**building, id="W", guid="surveyed", p=sh.box(-.2,0,0,6), kind="WALL", category="wall")
            room = dict(**building, key="Q", p=sh.box(0,0,4,5), exposure=dict(faces=[face]))
            line = dict(start=[3,2,2.45], end=[-1,2,2.40], service="C", od_mm=32, insulation_mm=6, a="U", b="end")
            policy = dict(clearance_m=.02, free_m=2.1, opening_head_m=.05, opening_margin_m=.035)
            allowed = routed_sleeves.permissions(
                {"U":{"drain":dict(passage=dict(room="Q",wall_guid="surveyed"), C=dict(mark="C"))}},
                {"Q":room},
            )
            result, = routed_sleeves.review(dict(nodes={},ducts={}), {}, {"C":line}, [wall], policy, allowed)
            """,
            {
                "plant",
                "plant.routed_sleeves",
                "plant.passage_geometry",
                "plant.interference",
                "plant.segment",
                "plant.route_geometry",
                "plant.sleeve_geometry",
                "plant.wall_geometry",
            },
        )
        self.assertEqual(actual["guid"], "surveyed")
        self.assertEqual(actual["approval"], "required")
        self.assertEqual(actual["envelope_mm"], 48)
        self.assertAlmostEqual(actual["opening_m"], 0.121)
        self.assertAlmostEqual(actual["centre_m"][2], 2.45 - 3.1 * 0.0125)

    def test_rectangular_section_from_standard_library_only(self):
        result = isolated(
            """
            from bsa import section_duty
            area = section_duty.rectangular_area(.4, .25)
            result = section_duty.velocity(.45, area)
            """,
            {"section_duty"},
            stdlib=True,
        )
        self.assertAlmostEqual(result, 4.5)

    def test_hourly_calendar_and_comfort_without_an_engine_or_document_modules(self):
        result = isolated(
            """
            import numpy as np
            from bsa.roomair import annual_checks, hourly_meters, simulation_time
            calendar = list(simulation_time.hour_endings())
            settings = dict(
                met=1.1, winter_clo=1.0, summer_clo=0.6,
                pmv_limit=0.5, ppd_limit=10, comfort_fraction=0.8,
            )
            t = np.array([22., 25., 23.])
            comfort = annual_checks.comfort(
                t, t, np.array([50., 50., 50.]), np.array([1, 7, 12]),
                np.array([True, True, False]), settings, 0.1,
            )
            result = [
                len(calendar), calendar[0], calendar[-1],
                comfort["hours"], comfort["unavailable_hours"],
            ]
            """,
            {
                "roomair", "roomair.annual_checks", "roomair.comfort",
                "roomair.simulation_time", "roomair.hourly_meters",
            },
        )
        self.assertEqual(result, [8760, [2025, 1, 1, 1], [2025, 12, 31, 24], 2, 0])

    def test_paired_selection_keeps_the_chart_and_annual_rating_distinct(self):
        actual = isolated(
            """
            from bsa.unit_selection import catalogue, capacity, temperatures
            from bsa.roomair import capacity as public
            from bsa.split_system import winter
            assert capacity.select is public.select
            brief = dict(
                loads=dict(heat_c=21, cold_c=-7, margin=1.1),
                split={"low_tap_reach": True},
                references=dict(units_sha256=catalogue.UK, units="catalogue"),
                _room_heat_c={"R":22},
                _preheat={"R":23},
                devices=[
                    ["FDXM35F9", "RXM35R9", 3320, 2260, 4000, 145],
                    ["FDXM50F9", "RXM50R", 4890, 3330, 5800, 263],
                ],
            )
            room = dict(zone_key="R", key="R-1")
            duty = dict(cooling_w=2613, sensible_w=1800, latent_w=813, heating_w=2397)
            pair = capacity.choose(duty, brief, room)
            limit = public.diagnose(duty, brief, room)["alternatives"][0]
            result = [winter.conditions(brief, room), pair[0], limit["winter_net_w"],
                      limit["nominal_heating_w"], limit["minimum_identical_pairs"],
                      temperatures.heating({"key":"R"},brief), limit["winter_basis"]]
            """,
            {
                "unit_selection",
                "unit_selection.capacity",
                "unit_selection.catalogue",
                "unit_selection.temperatures",
                "unit_selection.verification",
                "unit_selection.winter",
                "roomair",
                "roomair.capacity",
                "split_system",
                "split_system.winter",
            },
            stdlib=True,
        )
        self.assertEqual(actual, [[23, -7], "FDXM50F9", 2275, 4000, 2, 22, "saturation_bound"])

    def test_thermal_loads_separate_intake_fan_heat_and_room_preheat(self):
        actual = isolated(
            """
            from bsa.roomair.thermal_loads import duty
            room = dict(key="A", h=3, net_area_m2=10, glass_m2=2, facade_m=4, base=0, roof=0)
            loads = dict(
                wall=1.5, glass=2.5, base=2, roof=3, ach=.7, rho=1.2, cp=1000,
                hot_c=35, cold_c=2, internal_w_m2=5, solar_glass_w_m2=5, latent_w_m2=2,
                heat_c=20, cool_c=26, delta_w=.005, latent_heat=2.5e6,
            )
            spec = dict(background_ach=0, zones={"A":dict(flow_l_s=10, pressure_pa=100, total_efficiency=.5)})
            brief = dict(loads=loads, _room_cool_c={"A":25}, _preheat={"A":22}, _intake=spec)
            result = duty(room, brief)
            try:
                duty(room, brief, central_outdoor=True)
            except ValueError as exc:
                assert "one outdoor-air model" in str(exc)
            else:
                raise AssertionError("Outdoor air was counted twice")
            """,
            {
                "unit_selection",
                "unit_selection.temperatures",
                "roomair",
                "roomair.thermal_loads",
                "roomair.room_use",
                "roomair.occupancy_schedule",
                "roomair.outdoor_loads",
            },
            stdlib=True,
        )
        self.assertEqual(actual["outdoor_air"]["design_fan_w"], 2)
        self.assertAlmostEqual(actual["heating_w"], 640)
        self.assertAlmostEqual(actual["sensible_w"], 382)
        self.assertAlmostEqual(actual["latent_w"], 170)
        self.assertAlmostEqual(actual["cooling_w"], 552)

    def test_terminal_coverage_does_not_import_a_layout_or_an_optimizer(self):
        actual = isolated(
            """
            import numpy as np
            import shapely as sh
            from bsa.air_coverage import SightGrid, coverage
            room = sh.Polygon([(0,0), (3,0), (3,1), (1,1), (1,3), (0,3)])
            points = np.array([[.5,.5], [.5,2.5], [2.5,.5]])
            sight = SightGrid(room, points=points)
            result = coverage(room, sight.points, (.5,2.5), [1, 2, 4], stable=True, sight=sight)
            assert result == coverage(room, points, (.5,2.5), [1, 2, 4])
            assert not sight.points.flags.writeable
            """,
            {"air_coverage"},
        )
        self.assertEqual(actual, [1 / 3, 2 / 3, 2 / 3])

    def test_fan_and_drain_checks_with_only_the_standard_library(self):
        actual = isolated(
            """
            from bsa.plant import design_fields, drain_hydraulics, fan_curve
            design_fields.fields({"flow": 0.5}, "flow")
            assert not any(map(design_fields.positive, [True, -1, 0, float("inf"), float("nan")]))
            curve = [[0.0, 200], [1.0, 100]]
            result = dict(
                name=design_fields.identity("Fan.S-1"),
                limit=fan_curve.speed_ratio(curve, 0.5, 150),
                above=fan_curve.speed_ratio(curve, 0.5, 151),
                drain=drain_hydraulics.half_full_lph(0.02, 0.02, 0.011),
            )
            """,
            {
                "plant", "plant.design_fields", "plant.drain_hydraulics",
                "plant.fan_curve", "plant.wenta",
            },
            stdlib=True,
        )
        self.assertEqual(actual["name"], "fan.s-1")
        self.assertAlmostEqual(actual["limit"], 1.0)
        self.assertIsNone(actual["above"])
        self.assertAlmostEqual(actual["drain"], 212.58112, places=4)

    def test_design_paths_without_native_audit(self):
        result = isolated(
            """
            from bsa.plant.service_topology import intended
            nodes = dict(A=dict(kind="AHU"), B=dict(kind="terminal"))
            edge = dict(a="A", b="B", system="S", q=180)
            result = intended(nodes, {"D":edge})["B"]
            try:
                intended(nodes, {"D":dict(edge, system="E")})
            except ValueError as exc:
                assert "Conflicting terminal service" in str(exc)
            else:
                raise AssertionError("Wrong exhaust direction accepted")
            """,
            {"plant", "plant.service_topology"},
            stdlib=True,
        )
        self.assertEqual(result["owners"], ["B", "D", "A"])
        self.assertEqual(result["target_m3h"], 180)
