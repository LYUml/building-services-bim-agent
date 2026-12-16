"""Protocol regressions on disposable text fixtures only. No design or host claims."""

import json
from pathlib import Path
import sys
import zipfile

import pytest

BENCH = Path(__file__).resolve().parents[1] / "benchmarks" / "independent-hvac"
sys.path.insert(0, str(BENCH))
try:
    import delivery_totals
    import isolation
    import measurements
    import parity
    import quality
    import seals
    import visual_review
finally:
    sys.path.pop(0)


def put(p, data="test"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf8")
    return p


@pytest.mark.parametrize("fault", ["token", "capture", "model", "receipt", "duplicate"])
def test_retired_submission_requires_original_and_bound_receipt(
    tmp_path, monkeypatch, fault
):
    monkeypatch.syspath_prepend(str(BENCH))
    import ports

    d = tmp_path / "issue"
    host = tmp_path / "work/check"
    model = put(d / "Air.rvt", "sealed")
    manifest = put(
        d / "transmittal.json", dict(sha256={model.name: ports.digest(model)})
    )
    token = ports.digest(manifest)
    evidence = put(
        host / "reopen.json",
        dict(
            schema="bsa.hvac-reopen/1",
            model=dict(revit_exit_code=0, sha256=ports.digest(model)),
        ),
    )
    receipt = put(
        host.parent / "readback.json",
        dict(manifest_sha256=token, reopen_sha256=ports.digest(evidence)),
    )
    ports.published_read(host, model, token)
    with pytest.raises(FileNotFoundError, match="submitted.rvt"):
        ports.verify(host, model, [])
    if fault == "token":
        token = "0" * 64
    elif fault == "capture":
        put(evidence, "other")
    elif fault == "model":
        put(model, "other")
    elif fault == "duplicate":
        put(host / "submitted.rvt", "other")
    else:
        put(receipt, dict(manifest_sha256="0" * 64))
    with pytest.raises(ValueError, match="Unmatched"):
        ports.verify(host, model, [], published_sha256=token)


def test_retained_bank_separates_service_change_from_energy(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCH))
    from check_coil_contact import unaffected

    old = dict(trim_kwh=2, trim_w=500)
    new = dict(old, trim_kwh=1.99)
    bank = dict(electric_kwh=12)
    reduced = dict(electric_kwh=11.9)
    delta = unaffected("A", {}, {}, old, new, bank, reduced)
    assert delta == pytest.approx(dict(trim_kwh=-0.01, bank_kwh=-0.1))
    for a, b, x, y in (
        (old, new, reduced, bank),
        (new, old, bank, reduced),
        (old, dict(new, trim_w=1500), bank, reduced),
    ):
        with pytest.raises(ValueError):
            unaffected("A", {}, {}, a, b, x, y)
    with pytest.raises(ValueError, match="installed"):
        unaffected("A", {}, {"flow": 3}, old, new, bank, reduced)


def test_shared_dwg_scope_follows_the_brief_and_unit_count(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCH))
    from check_service_revision import required_sheets

    original = {"M-101", "M-501", "M-601"}
    assert required_sheets({}, 4) == original
    air = {"condensate": {}, "heat_rejection": {}}
    paired = original | {"M-502", "M-701"}
    assert required_sheets(air, 4) == paired
    air["heat_rejection"]["outdoor_sound"] = {}
    assert required_sheets(air, 4) == paired | {"M-401"}
    assert required_sheets(air, 5) == paired | {"M-401", "M-402", "M-702"}
    assert "M-503" in required_sheets(air, 13)
    assert required_sheets(dict(air, separate_exhaust={}), 4) == paired | {
        "M-301",
        "M-401",
    }
    with pytest.raises(ValueError, match="unit count"):
        required_sheets(air, 0)


def test_survey_traces_real_junction_after_heater_and_counts_per_handler(
    monkeypatch, tmp_path
):
    monkeypatch.syspath_prepend(str(BENCH))
    from check_shared_balance import demand, tap

    route = dict(
        terminal=dict(mark="out"),
        equipment=dict(mark="fan"),
        steps=[
            dict(mark=k) for k in "out b b heat heat u tap main tap2 root fan".split()
        ],
    )
    objects = {s["mark"]: dict(role="DuctCurves") for s in route["steps"]}
    objects["heat"]["role"] = "DuctAccessory"
    objects["tap"]["role"] = objects["tap2"]["role"] = "DuctFitting"
    assert tap(route, objects) == ("main", "b", {"heat"}, 2)
    paths = [
        dict(service="SupplyAir", equipment=dict(mark=k))
        for k in ["fan"] * 8 + ["other"] * 3
    ]
    paths.append(dict(service="ReturnAir", equipment=dict(mark="other")))
    put(tmp_path / "physical-paths.json", dict(paths=paths))
    assert demand(tmp_path) == {"M-201", "M-202"}
    for i, p in enumerate(paths):
        p["terminal"] = {"mark": str(i)}
    paths.extend(
        dict(service="SupplyAir", equipment=dict(mark=x), terminal=dict(mark=x))
        for x in ("abc", "def")
    )
    put(tmp_path / "physical-paths.json", dict(paths=paths))
    assert demand(tmp_path) == {"M-201", "M-202", "M-203"}
    assert demand(tmp_path, {"abc", "def"}) == {"M-201", "M-202"}


def test_traverse_is_inside_source_space_at_all_heights(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCH))
    from check_shared_balance import traverse

    points = [
        dict(xyz_m=[x, y, z], speed_ms=None, temperature_c=None)
        for x in (1, 2)
        for y in (2, 3)
        for z in (0.1, 0.6, 1.1)
    ]
    bounds = [(0, 3), (1, 4), (6, 8.7)]
    traverse(points, bounds, "A")
    for i in range(3):
        points[i]["xyz_m"][0] = 3.1
    with pytest.raises(ValueError, match="sample locations"):
        traverse(points, bounds, "A")


def test_loaded_filter_reader_requires_matching_duty_and_report(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCH))
    from check_shared_balance import filter_duty

    side = dict(
        critical="t",
        added_pa=5,
        margin_pa=4,
        required_pa=15,
        terminal_lps={"t": 62},
        path_pa={"t": 15},
    )
    loaded = dict(
        field_verified=False,
        reserve_pa=30,
        control="constant_volume",
        sides={"S": side},
        added_fan_w=1.0,
        plant=dict(static_pa=[15], fan_electric_kw=[0.0015]),
    )
    bank = dict(
        tag="A",
        revision=dict(initial_loaded_margin_pa={"S": -1}),
        performance=dict(
            loaded=loaded,
            sides=dict(S=dict(q_m3h=223.2, required_pa=10)),
            limits_pa={"S": 19},
            plant=dict(fan_electric_kw=[0.001]),
        ),
    )
    args = bank, "S", {"t": {"airflow": 223.2}}, {"t": 10}, {"t": 15}, 19
    text = "AHA/S t 62.0 10.00 5.00 15.00 19.00 -1.00 4.00 1.0 1.5 1"
    air = dict(
        fan_eff=0.62,
        fan_reserve_pa=30,
        filter_loading=dict(control="constant_volume", added_pa={"S": 5, "E": 5}),
    )
    assert filter_duty(*args, text, air) == 4
    air["filter_loading"]["added_pa"]["E"] = 20
    with pytest.raises(ValueError, match="filter duty"):
        filter_duty(*args, text, air)
    loaded["added_fan_w"] = 2.5
    assert filter_duty(*args, text, air) == 4
    with pytest.raises(ValueError, match="filter report"):
        filter_duty(*args, text.replace("4.00", "3.90"), air)
    side["terminal_lps"]["t"] = 55
    with pytest.raises(ValueError, match="branch readings"):
        filter_duty(*args, text, air)
    side["terminal_lps"]["t"] = 62
    side["margin_pa"] = 9
    with pytest.raises(ValueError, match="filter duty"):
        filter_duty(*args, text, air)


def test_read_dwg_in_sealed_order_and_reject_substitutions(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(BENCH))
    from check_shared_condensate import issued_order, sha

    ids = ["M-101", "M-701", "M-601"]
    paths = [put(tmp_path / k / "Drawing.dwg", k) for k in ids]
    put(tmp_path / "transmittal.json", dict(sheets=ids))
    put(
        tmp_path / "issue.json",
        dict(
            sheets=[dict(sheet=k) for k in ids],
            sha256={p.parent.name: sha(p) for p in paths},
        ),
    )
    assert issued_order(tmp_path) == paths
    put(tmp_path / "transmittal.json", dict(sheets=sorted(ids)))
    with pytest.raises(ValueError, match="drawing sequence"):
        issued_order(tmp_path)
    put(tmp_path / "transmittal.json", dict(sheets=ids))
    put(paths[1], "M-601")
    with pytest.raises(ValueError, match="drawing sequence"):
        issued_order(tmp_path)
    put(paths[1], ids[1])
    put(tmp_path / "M-801" / "Drawing.dwg")
    with pytest.raises(ValueError, match="drawing sequence"):
        issued_order(tmp_path)


@pytest.fixture
def study(tmp_path):
    root = tmp_path / "private"
    cand = dict(
        commit="a" * 40,
        archive="b" * 64,
        verified_files=1,
        comparison=dict(control_imports_bsa=False),
    )
    anchor = seals.lock_contract(
        root,
        cand,
        put(tmp_path / "rules" / "test.py").parent,
        put(tmp_path / "brief", "initial"),
        put(tmp_path / "change", "second"),
        put(tmp_path / "resources" / "manual").parent,
    )
    sources = {case: put(tmp_path / (case + ".ifc"), case) for case in seals.CASES}
    return root, anchor, sources


def submit(root, d, phase, first=None):
    s = seals.start(root, d, phase, first)
    for case, slot in seals.entries():
        w = seals.station(root, phase, case, slot)
        assert seals.index(w / "input") == seals.common(root, phase, case)
        assert (w / "input" / "change.md").exists() == (phase == "revision")
        if phase == "revision":
            old = seals.index(w / "previous")
            assert (
                old
                == seals.read(root / "initial.json")["attempts"][case + slot]["files"]
            )
            assert not old or (w / "previous" / "work.txt").read_text() == case + slot
        if (case, slot) != ("case-1", "A"):
            put(w / "submission" / "work.txt", case + slot)
        put(
            root / "operator" / phase / case / slot / "log.txt",
            "observations or failure",
        )
    return s


def test_separate_visual_observations_before_joining_provenance(tmp_path):
    pdf = pytest.importorskip("pymupdf")
    if pdf.VersionBind != visual_review.RENDERER:
        pytest.skip("The operator uses the pinned PDF engine")
    root = tmp_path / "operator"
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "visual_review.py").write_bytes(Path(visual_review.__file__).read_bytes())
    candidate = dict(
        commit="a" * 40,
        archive="b" * 64,
        verified_files=1,
        comparison=dict(control_imports_bsa=False),
    )
    frozen = seals.lock_contract(
        root,
        candidate,
        rules,
        put(tmp_path / "brief", "task"),
        put(tmp_path / "change", "edit"),
        put(tmp_path / "refs" / "data").parent,
    )
    draw = seals.draw(
        root, frozen, {k: put(tmp_path / (k + ".ifc"), k) for k in seals.CASES}
    )
    last = None
    for phase in seals.ROUNDS:
        start = submit(root, draw, phase, last)
        for case, slot in seals.entries():
            folder = seals.station(root, phase, case, slot) / "submission"
            folder.mkdir(parents=True, exist_ok=True)
            put(folder / "work.txt", case + slot)
            doc = pdf.open()
            page = doc.new_page()
            page.insert_text((20, 40), "BSA     Zone 01    85 L/s")
            if case == "case-2":
                page.insert_text((30, 90), "C:/Users/Author/project")
            doc.set_metadata(dict(author="Producer"))
            doc.save(folder / "RevealingName.pdf")
            doc.close()
        last = seals.finish(root, draw, phase, start)
    packet = tmp_path / "anonymous"
    preview = tmp_path / "private-preview"
    seal = visual_review.prepare(root, draw, last, preview)
    screen = seals.read(root / "private/screen-template.json")
    inspection = tmp_path / "screen.json"
    put(inspection, screen)
    with pytest.raises(ValueError, match="page inspection"):
        visual_review.dispatch(root, seal, preview, inspection, packet)
    assert not packet.exists()
    for item in screen["pages"].values():
        item["status"] = "clear"
    put(inspection, screen)
    anchor = visual_review.dispatch(root, seal, preview, inspection, packet)
    assert seals.index(preview) == seals.index(packet)
    with pytest.raises(ValueError, match="repeated"):
        visual_review.dispatch(root, seal, preview, inspection, tmp_path / "another")
    with pytest.raises(ValueError, match="Lock visual"):
        seals.lock_review(root, draw, last, {})
    notes = tmp_path / "feedback"
    cards = sorted(packet.glob("*/*/pages.json"))
    assert len(cards) == 12 and len({p.parents[1] for p in cards}) == 6
    assert sum(seals.read(p)["withheld"] for p in cards) == 4
    for path in cards:
        assert "RevealingName" not in path.read_text()
        card = seals.read(path)
        put(
            notes / path.relative_to(packet).parent / "findings.json",
            dict(
                card=card,
                identity_observed=False,
                notes={
                    name: dict(status="pass", finding="Flow readable")
                    for name in card["pages"]
                },
            ),
        )
    page = next(packet.rglob("*.png"))
    original = page.read_bytes()
    assert b"Producer" not in original
    page.write_bytes(original + b"x")
    with pytest.raises(ValueError, match="pages changed"):
        visual_review.lock(root, anchor, packet, notes)
    page.write_bytes(original)
    locked = visual_review.lock(root, anchor, packet, notes)
    receipts = visual_review.verify(root, draw, last, locked)
    assert len(receipts) == 12
    issue = receipts["initial/case-1/A"]
    assert issue["complete"] and not issue["unresolved"]
    attempt = seals.read(root / "initial.json")["attempts"]["case-1A"]
    passing = dict(gates={n: dict(status="pass") for n in seals.GATES})
    visual_review.gate(issue, attempt, passing)
    with pytest.raises(ValueError, match="identity"):
        visual_review.gate(dict(issue, exposed=True), attempt, passing)
    with pytest.raises(ValueError, match="outstanding"):
        visual_review.gate(dict(issue, unresolved=1), attempt, passing)
    with pytest.raises(ValueError, match="Different anonymous"):
        visual_review.gate(issue, {}, passing)
    (root / "private/visual-lock.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="Lock visual"):
        visual_review.verify(root, draw, last, locked)


def test_frozen_sources_and_hidden_change(study):
    root, a, models = study
    with pytest.raises(ValueError, match="Duplicate"):
        seals.draw(root, a, dict.fromkeys(models, models["case-2"]))
    d = seals.draw(root, a, models)
    with pytest.raises(ValueError, match="round seal"):
        seals.start(root, d, "revision")
    assert not (root / "stations/revision").exists()
    for name in (
        "references/manual",
        "rules/test.py",
        "change.md",
        "brief.md",
        "case-2/model.ifc",
        "salt.json",
        "mapping.json",
    ):
        p = root / "private" / name
        saved = p.read_bytes()
        put(p, "{}")
        with pytest.raises(ValueError, match="changed"):
            seals.check(root, d)
        p.write_bytes(saved)
        seals.check(root, d)


def test_log_missing_preflight_and_identity(study):
    root, a, models = study
    d = seals.draw(root, a, models)
    s = submit(root, d, "initial")
    x = root / "operator/initial/case-3/B/log.txt"
    put(x, "")
    with pytest.raises(ValueError, match="timed attempt"):
        seals.finish(root, d, "initial", s)
    assert not (root / "locked").exists()
    put(x, "Actual failure")
    first = seals.finish(root, d, "initial", s)
    with pytest.raises(ValueError, match="already"):
        seals.finish(root, d, "initial", s)
    put(root / "locked/initial/case-3/B/submission/work.txt", "overwritten")
    with pytest.raises(ValueError, match="Sealed work"):
        seals.start(root, d, "revision", first)


def test_aliases_rejected(tmp_path):
    p = put(tmp_path / "original")
    (tmp_path / "copy").hardlink_to(p)
    with pytest.raises(ValueError, match="private regular"):
        seals.index(tmp_path)


def test_public_counts_exclude_drafts_empty_files_and_unbound_captures(tmp_path):
    d = tmp_path / "diagnostic-development"
    f = put(d / "submitted.rvt", "model")
    files = {"model.RVT": parity.sha(f), "old.rvt": delivery_totals.EMPTY}
    assert delivery_totals.issue_counts(files) == {"rvt": 1, "dwg": 0, "pdf": 0}
    put(tmp_path / "capture/services.json", {"error": "host warning"})
    air = dict(domain="DomainHvac", physically_connected=True)
    element = dict(
        role="DuctTerminal",
        connectors=[
            air,
            dict(air, flow_m3h=0),
            dict(air, flow_m3h=12, physically_connected=False),
        ],
    )
    source = put(d / "services.json", dict(elements=[element], warnings=[]))
    put(
        d / "reopen.json",
        dict(model=dict(sha256=parity.sha(f), capture_sha256=parity.sha(source))),
    )
    counts = delivery_totals.port_counts(tmp_path, files)
    assert counts["terminals"] == 3 and counts["open_ports"] == 1
    assert counts["terminal_zero"] == counts["terminal_unknown"] == 1
    assert counts["diagnostic_reads"] == 1 and counts["frozen_reads"] == 0
    with pytest.raises(ValueError, match="issued model"):
        delivery_totals.port_counts(tmp_path, {})
    put(f, "draft")
    with pytest.raises(ValueError, match="this submission"):
        delivery_totals.port_counts(tmp_path, files)


def test_both_rounds_keep_failed_entries_and_verify_every_review(study, tmp_path):
    root, a, models = study
    d = seals.draw(root, a, models)
    s = submit(root, d, "initial")
    put(root / "stations/initial/case-2/A/input/brief.md", "edited")
    first = seals.finish(root, d, "initial", s)
    s = submit(root, d, "revision", first)
    put(root / "stations/revision/case-3/A/previous/work.txt", "edited")
    last = seals.finish(root, d, "revision", s)
    assert not seals.read(root / "initial.json")["attempts"]["case-2A"][
        "inputs_unchanged"
    ]
    assert not seals.read(root / "revision.json")["attempts"]["case-3A"][
        "previous_unchanged"
    ]
    assert not seals.read(root / "initial.json")["attempts"]["case-1A"]["files"]
    packet = tmp_path / "anonymous"
    preview = tmp_path / "private-preview"
    token = visual_review.prepare(root, d, last, preview)
    template = root / "private/screen-template.json"
    assert seals.read(template)["pages"] == {}
    anchor = visual_review.dispatch(root, token, preview, template, packet)
    notes = tmp_path / "feedback"
    for card in packet.glob("*/*/pages.json"):
        put(
            notes / card.relative_to(packet).parent / "findings.json",
            dict(card=seals.read(card), notes={}, identity_observed=False),
        )
    locked = visual_review.lock(root, anchor, packet, notes)
    reviews = {}
    for phase in seals.ROUNDS:
        attempts = seals.read(root / (phase + ".json"))["attempts"]
        for case, slot in seals.entries():
            key = (phase, case, slot)
            folder = tmp_path.joinpath("observations", *key)
            put(folder / "trace", "missing outputs")
            gates = list(seals.GATES) + (["change"] if phase == "revision" else [])
            review = dict(
                entry="/".join(key),
                attempt_sha256=seals.digest(attempts[case + slot]),
                gates={
                    k: dict(
                        status="fail",
                        finding="No evidence of delivery",
                        evidence=["trace"],
                    )
                    for k in gates
                },
            )
            put(folder / "verdict.json", review)
            reviews[key] = folder
    with pytest.raises(ValueError, match="every attempt"):
        seals.lock_review(root, d, last, {}, visual=locked)
    p = folder / "verdict.json"
    for broken, error in [
        ({}, "identify"),
        (dict(review, entry="revision/case-3/A"), "identify"),
        (dict(review, attempt_sha256="f" * 64), "identify"),
        (dict(review, gates={}), "every review"),
        (
            dict(
                review,
                gates=dict(
                    review["gates"],
                    change=dict(status="pass", finding="ok", evidence=["no-such-file"]),
                ),
            ),
            "evidence",
        ),
        (
            dict(
                review,
                gates=dict(
                    review["gates"],
                    native=dict(status="pass", finding="ok", evidence=["trace"]),
                ),
            ),
            "Missing deliverable",
        ),
    ]:
        put(p, broken)
        with pytest.raises(ValueError, match=error):
            seals.lock_review(root, d, last, reviews, visual=locked)
        assert not (root / "reviews").exists()
    put(p, review)
    stamp = seals.lock_review(root, d, last, reviews, visual=locked)
    keys = seals.reveal(root, d, stamp)
    assert all(set(row.values()) == set(seals.PARTIES) for row in keys.values())
    decision = quality.result(root, d, stamp)
    assert (
        not decision["comparison_pass"] and decision["wins"] == decision["pairs"] == 0
    )
    put(root / "reviews/revision/case-3/A/trace", "replacement")
    with pytest.raises(ValueError, match="verdicts changed"):
        seals.reveal(root, d, stamp)


def test_only_disposable_retired_siblings_can_be_protected(tmp_path):
    box = tmp_path / "new"
    vault = isolation.initialize(box)
    old = isolation.reserve(box)
    with pytest.raises(ValueError):
        isolation.profile(old, [])
    with pytest.raises(ValueError):
        isolation.profile(old, [vault, tmp_path])
    isolation.profile(old, [vault])
    new = isolation.reserve(box)
    for guards in ([vault], [vault, old]):
        with pytest.raises(ValueError):
            isolation.profile(new, guards)
    isolation.retire(old)
    assert "permissions.entry.network.enabled=false" in isolation.profile(
        new, [vault, old]
    )
    with pytest.raises(ValueError):
        isolation.profile(old, [vault, new])
    put(old / "sentinel", "replaced")
    with pytest.raises(ValueError):
        isolation.profile(new, [vault, old])


def test_environment_does_not_leak(tmp_path, monkeypatch):
    base = tmp_path / "box"
    vault = isolation.initialize(base)
    w = isolation.reserve(base)
    for key in (
        "GITHUB_TOKEN",
        "CODEX_HOME",
        "PYTHONPATH",
        "BSA_PROJECT_ROOT",
        "VIRTUAL_ENV",
        "WINDIR",
    ):
        monkeypatch.setenv(key, str(tmp_path))
    for active in (True, False):
        cmd, env = isolation.session_command(
            "codex", tmp_path / "plain/python.exe", w, [vault], active, "test", "medium"
        )
        assert not set(env).intersection(
            ("GITHUB_TOKEN", "CODEX_HOME", "PYTHONPATH", "VIRTUAL_ENV")
        )
        assert ("BSA_PROJECT_ROOT" in env) == active
        assert "--ignore-user-config" in cmd and "--ephemeral" in cmd
        assert 'default_permissions="entry"' in cmd and "-s" not in cmd
        assert str(tmp_path / "plain") == env["PATH"].split(isolation.os.pathsep)[0]


def test_installed_and_command_identity(tmp_path):
    package = tmp_path / "BSA"
    archive = tmp_path / "source.zip"
    with zipfile.ZipFile(archive, "w") as f:
        f.write(put(package / "Setup.cmd"), "Setup.cmd")
    sha = parity.sha(archive)
    receipt = put(
        tmp_path / "receipt.json",
        dict(commit="0" * 40, sha256=sha, verified_committed_members=1),
    )
    put(
        package / ".bsa/setup-result.json",
        dict(
            floor_saved_closed_reopened=True,
            floor_rooms=8,
            floor_sheets=2,
            floor_schedule_members=47,
        ),
    )
    record = dict(
        archive_sha256=sha,
        command=["Setup.cmd"],
        exit_code=0,
        rooms=8,
        sheets=2,
        members=47,
        empty_roaming_and_local_profiles=True,
        uses_installed_licensed_autodesk_hosts=True,
        prior_tools_on_path=dict.fromkeys(
            ("python", "py", "git", "pip", "node", "bsa")
        ),
        revit_exit_codes=[0],
    )

    def verify(**kw):
        put(tmp_path / "clean-release.json", dict(record, **kw))
        return parity.installed(tmp_path, archive, receipt)

    assert verify()["verified_files"] == 1
    for kw in (
        dict(command=["ignored"]),
        dict(revit_exit_codes=[1]),
        dict(revit_exit_codes=[]),
        dict(rooms=7),
    ):
        with pytest.raises(ValueError):
            verify(**kw)
    put(package / "Setup.cmd", "different")
    with pytest.raises(ValueError, match="mismatch"):
        verify()


def test_runtime_library_parity(tmp_path, monkeypatch):
    py = tmp_path / "plain/python.exe"
    candidate = tmp_path / "installed/python.exe"
    original = dict(
        arch="AMD64",
        version="3.12",
        executable=put(tmp_path / "base"),
        bsa=False,
        packages=dict(lib="1.1"),
    )
    extra = dict(original, bsa=True, packages={"lib": "1.1", parity.IDENTITY: "1.0"})
    monkeypatch.setattr(parity, "runtime", lambda p: extra if p == candidate else plain)
    plain = original
    assert parity.compare(candidate, py)["libraries"] == 1
    for kw in (
        dict(packages={}),
        dict(bsa=True),
        dict(arch="x86"),
        dict(version="3.11"),
    ):
        plain = dict(original, **kw)
        with pytest.raises(ValueError):
            parity.compare(candidate, py)


@pytest.fixture
def windows_base(tmp_path):
    base = tmp_path / "standalone"
    for name in (
        "python.exe",
        "python3.dll",
        "python312.dll",
        "LICENSE.txt",
        "Lib/os.py",
        "Lib/site-packages/pip/__init__.py",
    ):
        put(base / name)
    put(base / "Lib/__pycache__/os.cpython-312.pyc")
    return base


def test_trial_owns_a_separate_interpreter(windows_base, tmp_path, monkeypatch):
    control = tmp_path / "stock"
    candidate = tmp_path / "app/python.exe"
    own = parity.base_folder(control)
    exe = parity.copy_base(windows_base, own)
    source = windows_base / "python.exe"
    assert not (own / "Lib/__pycache__").exists()
    assert not source.samefile(exe)
    monkeypatch.setattr(
        parity,
        "runtime",
        lambda path: dict(executable=source if path == candidate else exe),
    )
    assert parity.detached(candidate, control)["files"] == 6
    put(windows_base / "Lib/os.py", "replaced")
    with pytest.raises(ValueError, match="files differ"):
        parity.detached(candidate, control)
    assert (own / "Lib/os.py").read_text() == "test"
    monkeypatch.setattr(parity, "runtime", lambda path: dict(executable=source))
    with pytest.raises(ValueError, match="depends"):
        parity.detached(candidate, control)


@pytest.mark.parametrize(
    "extra",
    [
        "Lib/site-packages/bsa/__init__.py",
        "Lib/site-packages/loader.pth",
        "Lib/sitecustomize.py",
        "python312._pth",
    ],
)
def test_control_does_not_copy_product_or_import_hooks(windows_base, tmp_path, extra):
    put(windows_base / extra)
    dest = tmp_path / "reserved"
    with pytest.raises(ValueError, match="Unexpected package"):
        parity.copy_base(windows_base, dest)
    assert not dest.exists()


def test_leave_existing_runtime_and_donor_untouched(windows_base, tmp_path):
    old = put(tmp_path / "existing/python.exe", "original")
    for target in (old.parent, windows_base / "child"):
        with pytest.raises(ValueError, match="independent"):
            parity.copy_base(windows_base, target)
    assert old.read_text() == "original"
    assert not (windows_base / "child").exists()


def comparison_fixture():
    mapping = {
        case: dict(A="control", B="augmented")
        if i % 2
        else dict(A="augmented", B="control")
        for i, case in enumerate(seals.CASES)
    }
    values = dict(
        hvac_kwh=10000,
        peak_kw=10,
        comfort_pct=85,
        unmet_h=22,
        receptor_dba=47,
        duct_skin_m2=110,
        duct_m=95,
        pipe_m=20,
        equipment=3,
        terminal_paths=24,
        supply_m3h=3000,
    )
    results = {}
    for phase in seals.ROUNDS:
        for case, slot in seals.entries():
            key = "/".join((phase, case, slot))
            enhanced = mapping[case][slot] == "augmented"
            results[key] = dict(
                entry=key,
                valid=True,
                basis=phase + case,
                elapsed_s=100 if enhanced else 200,
                values=dict(values, hvac_kwh=9450 if enhanced else 10000),
            )
    return results, mapping


def test_preserve_pairs_reversal_and_absolute_deltas():
    results, mapping = comparison_fixture()
    d = quality.compare_all(results, mapping)
    assert d["wins"] == 3 and d["comparison_pass"]
    for row in d["cases"].values():
        assert row["outcome"] == "first"
        for v in row["metrics"].values():
            power = v["hvac_kwh"]
            assert power["delta"] == -550 and power["relative_pct"] == -5.5
            assert "relative_pct" not in v["receptor_dba"]
    other = quality.compare_all(
        results, {k: dict(A=v["B"], B=v["A"]) for k, v in mapping.items()}
    )
    assert other["wins"] == 0 and other["losses"] == 3 and not other["comparison_pass"]
    assert d["mean_advantage"]["paired"] == -other["mean_advantage"]["paired"]


@pytest.mark.parametrize(
    "change,expected",
    [
        (dict(hvac_kwh=9999.99), "tie"),
        (dict(hvac_kwh=10000, duct_skin_m2=60, duct_m=10), "limited"),
        (dict(comfort_pct=81.9), "trade-off"),
        (dict(peak_kw=11), "trade-off"),
        (dict(receptor_dba=50), "trade-off"),
        (dict(unmet_h=34), "trade-off"),
        (dict(hvac_kwh=10000, comfort_pct=88), "first"),
        (dict(hvac_kwh=10000, receptor_dba=44), "first"),
        (dict(hvac_kwh=10000, unmet_h=10), "first"),
    ],
)
def test_materiality_speed_does_not_score(change, expected):
    records, labels = comparison_fixture()
    for record in records.values():
        if record["elapsed_s"] == 100:
            record["values"].update(change)
    d = quality.compare_all(records, labels)
    assert {v["outcome"] for v in d["cases"].values()} == {expected}
    assert d["comparison_pass"] == (expected == "first")


def test_only_persistent_benefits_count_and_no_invalid_awards():
    records, labels = comparison_fixture()
    records["revision/case-1/A"]["values"].update(hvac_kwh=10000, peak_kw=9)
    d = quality.compare_all(records, labels)
    assert d["cases"]["case-1"]["outcome"] == "limited" and d["wins"] == 2
    records["initial/case-3/B"]["valid"] = False
    d = quality.compare_all(records, labels)
    assert d["pairs"] == 2 and d["wins"] == 1 and not d["comparison_pass"]
    assert d["cases"]["case-3"]["outcome"] == "ineligible"
    records["revision/case-1/A"]["valid"] = False
    d = quality.compare_all(records, labels)
    assert d["accepted"]["augmented"] == 2 and not d["comparison_pass"]


def test_reject_unequal_boundary_conditions():
    records, labels = comparison_fixture()
    records["initial/case-2/A"]["basis"] = "other"
    result = quality.compare_all(records, labels)
    assert (
        result["pairs"] == 2 and result["wins"] == 2 and not result["comparison_pass"]
    )
    assert result["cases"]["case-2"]["outcome"] == "incomparable"
    del records["initial/case-2/A"]
    with pytest.raises(ValueError, match="Keep all"):
        quality.compare_all(records, labels)


def test_acoustic_sum_and_receiver_scope():
    key, q = measurements.receivers(
        dict(a=dict(x=42.0, y=42.0), b=dict(x=20.0, y=22.0)), ["a", "b"]
    )
    assert key == "a" and q == pytest.approx(45.0102999566)
    for bad in (
        {},
        dict(a={}),
        dict(a=dict(x=30)),
        dict(a=dict(x=30), b=dict(y=25)),
        dict(a=dict(x=30), b=dict(x=float("nan"))),
    ):
        with pytest.raises(ValueError):
            measurements.receivers(bad, ["a", "b"])


def test_takeoff_and_hourly_data_validation():
    specs = [
        dict(shape="Rectangular", width_mm=300, height_mm=200),
        dict(shape="Round", diameter_mm=250),
    ]
    ducts = [
        dict(role="Duct", native_class="Duct", length_m=10, connectors=[d, d])
        for d in specs
    ]
    take = measurements.distribution({"elements": ducts})
    assert take["duct_skin_m2"] == pytest.approx(17.853982)
    ducts[-1]["connectors"][0] = dict(specs[-1], diameter_mm=180)
    with pytest.raises(ValueError, match="Nonuniform"):
        measurements.distribution({"elements": ducts})
    for bad in ([0] * 8759, [0] * 8759 + [float("nan")], [True] * 8760):
        with pytest.raises(ValueError):
            measurements.vector(bad)


def test_prestart_reader_rejects_out_of_window_or_failed_operation(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCH))
    import check_prestart
    import numpy as np

    active = np.zeros(8760)
    active[5] = 0.75
    data = {
        "AH Prestart": active,
        "AH PrestartFault": np.zeros(8760),
        "AH Limited": np.ones(8760),
        "AH Humidity": np.full(8760, 0.009),
    }
    rule = dict(hour_end=6, limit_w=0.0095)
    saved = dict(
        **rule,
        duration_h=0.75,
        hours_touched=1,
        fault_h=0,
        start_max_w=0.009,
        occupied_max_w=0.009,
    )
    assert check_prestart.trace("AH", data, rule, saved) == saved
    active[5], active[6] = 0, 0.75
    with pytest.raises(ValueError, match="bypass hour"):
        check_prestart.trace("AH", data, rule, saved)
    active[5], active[6] = 0.75, 0
    data["AH PrestartFault"][5] = 0.01
    with pytest.raises(ValueError, match="control error"):
        check_prestart.trace("AH", data, rule, saved)


def test_revision_reader_requires_both_transfer_digests(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(BENCH))
    import check_service_revision as review

    a, b = tmp_path / "a", tmp_path / "b"
    x, y = (review.sha(put(p / "transmittal.json", p.name)) for p in (a, b))
    for published, captures in (
        ([x, y], None),
        ([x, x], (a, b)),
        ([y, x], (a, b)),
        ([x], (a, b)),
    ):
        with pytest.raises(ValueError, match="paired delivery identities"):
            review.compare(None, a, b, captures=captures, published=published)


def test_prestart_reader_checks_the_other_native_capture(monkeypatch):
    monkeypatch.syspath_prepend(str(BENCH))
    import check_prestart

    suffix = "Control AH09E 05-06 wet bypass with reheat"
    control = "Heat trim / " + suffix
    r = dict(kind="Room", number="Z2", remarks="People 3 || " + control)
    args = {"Z2": control}, {"Z2": suffix}
    check_prestart.remarks([r], *args)
    for rooms in (
        [r, r],
        [dict(r, remarks=suffix)],
        [dict(r, remarks="People 3")],
        [r, dict(r, number="Z3")],
    ):
        with pytest.raises(ValueError):
            check_prestart.remarks(rooms, *args)
