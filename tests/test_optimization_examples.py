"""Exercise the local example generators without any private survey or native engine."""

import csv
from copy import deepcopy
import runpy
from types import SimpleNamespace

import pytest

from bsa import workspace
from bsa.optimization import solve
from bsa.readback.codec import dump_json, load_json

EXAMPLES = workspace.ROOT / "benchmarks/optimization"


def test_shared_and_explicit_controls_only_match_after_resolving_the_zone_binding():
    resolve = runpy.run_path(str(EXAMPLES / "controls.py"))["resolved_idf"]
    common = (b"HVACTemplate:Thermostat,Control,,22.8,,24.0;\n"
              b"HVACTemplate:Zone:PTHP,Z001,Control,0.133;\n")
    local = (b"HVACTemplate:Thermostat,Control,,22.8,,24.5;\n"
             b"HVACTemplate:Thermostat,Z001Control,,22.8,,24.0;\n"
             b"HVACTemplate:Zone:PTHP,Z001,Z001Control,0.133;\n")
    actual = ((22.8,), (24.0,))
    same = resolve(common, actual, (22.8, 24.0))
    assert same == resolve(local, actual, (22.8, 24.5))
    assert same != resolve(local.replace(b"0.133", b"0.132"), actual, (22.8, 24.5))
    for invalid in (local.replace(b"Z001,Z001Control", b"Z001,Control"), local.replace(b"24.0", b"24.1"),
                    local + local, local.replace(b"24.5", b"25.0"), local.split(b"HVACTemplate:Zone:")[0]):
        with pytest.raises(ValueError):
            resolve(invalid, actual, (22.8, 24.5))


def test_speed_share_audit_retains_ties_and_finds_an_unsupported_minimax_design():
    check = runpy.run_path(str(EXAMPLES / "controls.py"))["speed_tradeoff"]
    rows = [dict(id=uid, primary=a, sensitivity=b) for uid, a, b in
            [("A", 1, 10), ("B", 7, 7), ("C", 10, 1), ("D", 7, 8), ("E", 1, 10)]]
    answer = check(rows)
    assert answer["unsupported"] == ["B"]
    assert answer["intervals"] == {"A": ["0", "1/2"], "E": ["0", "1/2"], "C": ["1/2", "1"]}
    assert answer["minimax"] == "B" and answer["worst_gaps"]["B"] == 6
    assert "D" not in answer["worst_gaps"]
    rows.append(dict(id="F", primary=4, sensitivity=7))
    assert check(rows)["intervals"]["F"] == ["1/2", "1/2"]


def test_dwelling_links_resolve_an_alternative_only_with_its_exact_source(monkeypatch, tmp_path):
    code = runpy.run_path(str(EXAMPLES / "links.py"))
    parse, bind = code["requested_books"], code["deliveries"]
    choices = [dict(id=f"C{i:05d}", feasible=i != 2) for i in range(1, 4)]
    saved = dict(evaluator="roomair", selected_id="C00003", candidates=choices)
    pairs = [("seasonal", "default-book"), ("seasonal@C00001", "other-book")]
    requests = parse(["seasonal"], pairs)["seasonal"]
    assert requests == {None: "default-book", "C00001": "other-book"}
    # Reject malformed labels and unobserved, duplicated or failed choices before looking for files.
    for label in ("other", "seasonal@", "seasonal@C1", "seasonal@c00001", "seasonal@C00001@C00002"):
        with pytest.raises(ValueError, match="listed dwelling"):
            parse(["seasonal"], [(label, "book")])
    with pytest.raises(ValueError, match="once"):
        parse(["seasonal"], pairs + [pairs[-1]])
    for uid in ("C00002", "C00004"):
        with pytest.raises(ValueError, match="original performance checks"):
            bind(tmp_path, saved, {uid: "missing"}, None)
    with pytest.raises(ValueError, match="only one"):
        bind(tmp_path, saved, {None: "a", "C00003": "b"}, None)
    with pytest.raises(ValueError, match="original performance checks"):
        bind(tmp_path, dict(saved, evaluator="annual"), requests, None)
    with pytest.raises(ValueError, match="sibling"):
        bind(tmp_path, saved, {"C00001": "../other"}, None)

    def checked(study, study_data, row, name, check):
        assert study == tmp_path and study_data is saved and check == "survey"
        return name, row["id"]

    monkeypatch.setitem(bind.__globals__, "_dwelling", checked)
    assert bind(tmp_path, saved, requests, "survey") == {
        "dwelling": ("default-book", "C00003"), "candidate_books": {"C00001": ("other-book", "C00001")}
    }
    assert "dwelling" not in bind(tmp_path, saved, {"C00001": "other-book"}, "survey")


def test_model_transfer_tolerance_never_changes_a_height_decision():
    pytest.importorskip("shapely")
    check_model = runpy.run_path(str(EXAMPLES / "links.py"))["_mounting"]
    summary = dict(file="installation.json", construction_approved=False, field_verified=False, status="hold",
                   decision_disagreements={}, height_failures=["Z001"])
    limits = dict(unit="U001", source_room="room 1", status="fail", axis_mm=2380.,
                  upper_bound_mm=2380., margin_mm=-120.)
    check = dict(circuits={"Z001": dict(limits, products=["FDXM25F9"])})
    zone = dict(mounting=dict(limits, indoor="FDXM25F9"))
    native = dict(margin_mm=-119.9996, status="hold")
    level = dict(units={"Z001": zone}, by_target={"blender": {"Z001": native}})
    report = dict(schema="bsa.dwelling-installation/1", summary=summary, floors=[level])
    check_model(report, summary, check, ["blender"])
    native.update(status="review")
    with pytest.raises(ValueError, match="native model"):
        check_model(report, summary, check, ["blender"])
    native.update(status="hold", margin_mm=-119.)
    with pytest.raises(ValueError, match="native model"):
        check_model(report, summary, check, ["blender"])
    native.update(margin_mm=.0005)
    check["circuits"]["Z001"]["margin_mm"] = zone["mounting"]["margin_mm"] = -.0005
    with pytest.raises(ValueError, match="native model"):
        check_model(report, summary, check, ["blender"])


def test_book_links_need_matching_performance_height_and_section(tmp_path):
    check = runpy.run_path(str(EXAMPLES / "links.py"))["_book"]
    summary = dict(pages=1, links=0, sections=1, construction_approved=False,
                   file="drawings.pdf", rooms_csv="book/rooms.csv")
    (tmp_path / "book").mkdir()
    table = tmp_path / "book/rooms.csv"
    table.write_text("zone,heat_c,held_any_target,section_pdf_page,section_drawing\nZ001,23,True,1,M-301\n")
    hashed = {"drawings.pdf": "pdf", "book/rooms.csv": "csv", "book/section-001.pdf": "page"}
    page = dict(number="M-301", position=1, pdf="book/section-001.pdf", sha256="page")
    dump_json(tmp_path / "book/index.json", dict(schema="bsa.dwelling-book/1", files=hashed,
                                                summary=summary, references=[], pages=[page]))
    zones = {"Z001": {"heat_c": 23}}
    hold = dict(held_zones=["Z001"])
    assert check(tmp_path, hashed, summary, zones, hold)["pages"] == 1
    with pytest.raises(ValueError, match="room access sheet"):
        check(tmp_path, hashed, summary, {"Z001": {"indoor": "AC026BNLDKG/EU"}}, hold)
    with pytest.raises(ValueError, match="installation"):
        check(tmp_path, hashed, summary, zones, dict(held_zones=[]))
    with pytest.raises(ValueError, match="performance"):
        check(tmp_path, hashed, summary, {"Z001": {"heat_c": 22}}, hold)
    table.write_text(table.read_text().replace("M-301", "M-302"))
    with pytest.raises(ValueError, match="sheet index"):
        check(tmp_path, hashed, summary, zones, hold)


def test_control_catalogues(tmp_path, monkeypatch):
    monkeypatch.setenv("BSA_PROJECT_ROOT", str(tmp_path))
    script = runpy.run_path(str(EXAMPLES / "zoned.py"))
    prepare = script["prepare"]
    folder = tmp_path / "decisions"
    prepare(folder)
    with pytest.raises(FileExistsError):
        prepare(folder)
    with pytest.raises(ValueError, match="fresh directory"):
        prepare(tmp_path.parent / "elsewhere")

    survey = load_json(workspace.ROOT / "examples/optimization/roomair-config.json")
    for name, method, count, group_count in [
        ("grouped", "adaptive", 27, 3), ("independent", "adaptive", 36, 7),
        ("binary", "exact", 128, 7), ("ternary", "exact", 2187, 7),
    ]:
        problem = load_json(folder / (name + ".json"))
        config = load_json(folder / (name + "-config.json"))
        assert problem["policy"]["search"] == dict(method=method, max_evaluations=count)
        bound, = problem["policy"]["constraints"]
        assert (bound["metric"], bound["op"], bound["unit"], bound["value"]) == (
            "min_sensitivity_fraction", ">=", "1", survey["brief"]["simulation"]["comfort_fraction"])
        assert config["brief"] == survey["brief"] and config["baseline"] == survey["baseline"]
        for key in ("equipment", "cooling"):
            assert list(config["options"][key]) == [config["baseline"][key]]
        assert list(config["options"]["heating"].values()) == (
            [22.8, 23] if name == "binary" else [22, 22.8, 23])
        groups = config["heating_groups"]
        assert len(groups) == group_count
        assert sorted(z for room_ids in groups.values() for z in room_ids) == [f"Z{i:03d}" for i in range(1, 8)]
    assert (folder / "ternary-config.json").read_bytes() == (folder / "independent-config.json").read_bytes()
    alternate = tmp_path / "alternative"
    prepare(alternate, low_static=True)
    for name, reference in script["LOW_STATIC"].items():
        spec = load_json(alternate / f"{name}.json")
        equipment = load_json(alternate / f"{name}-config.json")
        settings = load_json(folder / f"{reference}-config.json")
        assert spec == load_json(folder / f"{reference}.json")
        assert equipment["options"] == settings["options"]
        assert list(equipment["options"]["heating"]) == list(settings["options"]["heating"])
        assert equipment["heating_groups"] == settings["heating_groups"]
        assert equipment["brief"]["devices"][0][0] == "AC026BNLDKG/EU"
        for field in ("limits", "loads", "simulation", "scope"):
            assert equipment["brief"][field] == settings["brief"][field]


def test_equipment_book_needs_the_correct_access_sheet(tmp_path):
    check = runpy.run_path(str(EXAMPLES / "links.py"))["_book"]
    summary = dict(pages=2, links=0, sections=1, access_plans=1, construction_approved=False,
                   file="drawings.pdf", rooms_csv="book/rooms.csv")
    (tmp_path / "book").mkdir()
    table = tmp_path / "book/rooms.csv"
    table.write_text("zone,held_any_target,section_pdf_page,section_drawing,access_pdf_page,access_drawing\n"
                     "Z001,False,1,M-301,2,M-A01\n")
    hashed = {"drawings.pdf": "pdf", "book/rooms.csv": "csv", "section.pdf": "S", "access.pdf": "A"}
    pages = [dict(number="M-301", position=1, pdf="section.pdf", sha256="S"),
             dict(number="M-A01", position=2, pdf="access.pdf", sha256="A")]
    dump_json(tmp_path / "book/index.json", dict(schema="bsa.dwelling-book/1", files=hashed,
                                                 summary=summary, references=[], pages=pages))
    args = tmp_path, hashed, summary, {"Z001": {}}, dict(held_zones=[])
    assert check(*args)["pages"] == 2
    table.write_text(table.read_text().replace("2,M-A01", "1,M-A01"))
    with pytest.raises(ValueError, match="Access panel"):
        check(*args)


def test_trace_matches_a_separate_search_and_rejects_different_priorities(monkeypatch):
    monkeypatch.syspath_prepend(str(workspace.ROOT))
    viewer = runpy.run_module("benchmarks.optimization.compare")
    domain = SimpleNamespace(variables={"choice": list("ABCDE")}, baseline={"choice": "C"}, units={"load": "kWh"})

    def observe(uid, choices):
        value = ord(choices["choice"]) - ord("A")
        return dict(metrics={"load": value}, failures=["Rejected"] if not value else [], details={})

    def search(method, count):
        p = dict(source="example", objectives={"load": dict(weight=1, scale=1, sense="min", unit="kWh")},
                 constraints=[], search=dict(method=method, max_evaluations=count))
        r = dict(solve(p, domain, observe), policy=p, inputs={"problem": method, "weather": "one"})
        r["trace"] = viewer["progression"](r, {c["id"]: c for c in r["candidates"]}, domain)
        return r

    full = search("exact", 5)
    limited = search("adaptive", 3)
    assert full["trace"]["order"][:3] == ["C00001", "C00004", "C00003"]
    assert full["trace"]["changes"] == [[1, "C00001"], [3, "C00003"]]
    assert limited["trace"] is None
    pair = viewer["compare_trials"]
    assert pair(full, limited) == 3
    for field in ("inputs", "policy", "units"):
        other = deepcopy(limited)
        other[field]["unexpected"] = 1
        with pytest.raises(ValueError):
            pair(full, other)
    limited["candidates"][1]["metrics"]["load"] += 1
    with pytest.raises(ValueError, match="differs"):
        pair(full, limited)


def test_example_checker_reconstructs_zone_failures(tmp_path):
    flags = runpy.run_path(str(EXAMPLES / "check.py"))["dwelling"]
    sources = dict(model="m", epw="w", energyplus="e")
    row = dict(choices={"heating": "base"}, metrics=dict(electricity_kwh=36, hvac_kwh=36, warning_count=0))
    sim = dict(awake_hours=[9], comfort_fraction=0.8, unmet_h_limit=20)
    cfg = dict(brief=dict(simulation=sim), warning_policy="review")
    dump_json(tmp_path / "source.json", dict(configuration=cfg, choices=row["choices"],
                                               inputs=dict(model="m", epw="w", engine="e")))
    hours = dict(inside_hours=280, unavailable_hours=0)
    zone = dict(comfort=hours, sensitivity=hours)
    meters = {n + ":Electricity": dict(kwh=12, monthly_kwh=[1] * 12) for n in ("Heating", "Cooling", "Fans")}
    dump_json(tmp_path / "annual.json", dict(base=dict(zones=dict(Z001=zone), meters=meters, warnings=[])))
    fields = dict(zone="Z001", awake_h=365, comfort_fraction=280/365, sensitivity_fraction=280/365,
                  comfort_status="fail", sensitivity_status="fail", outside_or_unavailable_h=85,
                  unmet_heating_h=19, unmet_cooling_h=2, capacity_pass=True, geometry_pass=True, spare_pa=3)

    def save():
        with (tmp_path / "zones.csv").open("w", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerow(fields)

    save()
    assert flags(tmp_path, row, sources) == ["Z001 failed annual unmet time", "Z001 failed awake thermal comfort"]
    fields["comfort_status"] = "pass"
    save()
    with pytest.raises(ValueError, match="comfort screen"):
        flags(tmp_path, row, sources)
    with pytest.raises(ValueError, match="source"):
        flags(tmp_path, row, dict(sources, epw="second weather"))
