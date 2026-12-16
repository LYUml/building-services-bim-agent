"""Independent three-issue verification on miniature native observations."""

from copy import deepcopy
from pathlib import Path
import json

import pytest
from reportlab.pdfgen.canvas import Canvas


@pytest.fixture
def checker(monkeypatch):
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "benchmarks/independent-hvac")
    )
    import check_routed_restore

    return check_routed_restore


def mini(prefix):
    def end(k, other):
        port = dict(
            domain="DomainHvac",
            direction="Out" if k == "F" else "In",
            diameter_mm=150,
            flow_m3h=77,
            origin_m=[0, 0, 1],
            normal=[1 if k == "F" else -1, 0, 0],
            references=[
                dict(
                    reciprocal_reference=True,
                    api_connected_to=True,
                    owner_unique_id=prefix + other,
                )
            ],
        )
        return dict(
            mark=k,
            unique_id=prefix + k,
            role="DuctCurves",
            diameter_mm=150,
            connectors=[port],
        )

    bay = dict(mark="panel", upper=[[0, 0, 2]], lower=[[0, 0, 1]])
    line = dict(
        mark="C", service="Gravity", diameter="25", length="3000", comment="Trap"
    )
    return dict(
        elements=[end("F", "R"), end("R", "F")],
        access_zones=[bay],
        pipe_tables=[dict(rows=[line])],
    )


@pytest.mark.parametrize(
    "fault",
    [
        "duty",
        "schedule",
        "missing",
        "bay",
        "normal",
        "duplicate",
        "physical",
        "peer",
        "role",
        "section",
        "gravity",
    ],
)
def test_compare_by_marks_instead_of_transient_ids(checker, fault):
    old, new = mini("job1"), mini("job2")
    new["elements"].reverse()
    cells = dict(verified_cells=[dict(role="DuctCurves", mark="F", text="21.4 L/s")])
    other = deepcopy(cells)

    def read():
        return checker.physical(old, new, cells, other)

    assert read() == dict(components=2, ports=2, access=1, flow_cells=1, pipe_rows=1)
    row = new["elements"][0]
    port = row["connectors"][0]
    if fault == "duty":
        port["flow_m3h"] += 5
    if fault == "schedule":
        other["verified_cells"][0]["text"] = "0.0 L/s"
    if fault == "missing":
        new["elements"].pop()
    if fault == "bay":
        new["access_zones"][0]["lower"][0][1] = 1
    if fault == "normal":
        port["normal"][0] *= -1
    if fault == "duplicate":
        new["elements"].append(deepcopy(row))
    if fault == "physical":
        port["references"][0]["reciprocal_reference"] = False
    if fault == "peer":
        port["references"][0]["owner_unique_id"] = row["unique_id"]
    if fault == "role":
        row["role"] = "DuctFitting"
    if fault == "section":
        row["diameter_mm"] = 100
    if fault == "gravity":
        new["pipe_tables"][0]["rows"][0]["length"] = "3001"
    with pytest.raises(ValueError):
        read()


def emit(folder, name, record):
    (folder / name).write_text(json.dumps(record), encoding="utf8")


def stage(folder):
    folder.mkdir()
    emit(folder, "services.json", mini(folder.name))
    emit(
        folder,
        "airflow-cells.json",
        dict(verified_cells=[dict(role="DuctCurves", mark="F", text="21.4 L/s")]),
    )
    emit(folder, "design.json", dict(source=folder.name, loads={"office": 12}))
    emit(folder, "layout.json", dict(source=folder.name, people=1))
    details = dict(
        engine="study",
        result={"unmet_h": 2.5},
        files={"model.idf": "a", "climate.epw": "b", "hvac.csv": "c"},
    )
    record = dict(issued=dict(outdoors=details, declared=details))
    emit(folder, "annual.json", record)
    emit(folder, "routed-issue.json", dict(drawings={"M-401": {}}))
    (folder / "M-401").mkdir()
    return folder


def plot(folder, text):
    pdf = Canvas(str(folder / "M-401" / "Drawing.pdf"), pagesize=(168, 120))
    pdf.setAuthor(folder.name)
    pdf.drawString(10, 80, text)
    pdf.save()


@pytest.mark.parametrize(
    "fault", ["extra", "design", "annual", "model", "trace", "plot"]
)
def test_restoration_includes_simulations_and_visible_plot_contents(
    checker, tmp_path, fault
):
    a, b = [stage(tmp_path / n) for n in ["first", "restored"]]
    for folder in (a, b):
        plot(folder, "21.4 L/s")

    def read():
        return checker.compare(a, a, b, b)

    assert read()["identical_plots"] == 1 and not read()["design_accepted"]
    if fault == "extra":
        emit(b, "routed-issue.json", dict(drawings={"M-401": {}, "M-402": {}}))
    if fault == "design":
        emit(b, "layout.json", dict(source="restored", people=2))
    if fault == "plot":
        plot(b, "21.0 L/s")
    annual = json.loads((b / "annual.json").read_text())
    case = annual["issued"]["outdoors"]
    if fault == "annual":
        case["result"]["unmet_h"] = 3
    if fault == "model":
        case["files"]["model.idf"] = "x"
    if fault == "trace":
        case["files"]["hvac.csv"] = "y"
    emit(b, "annual.json", annual)
    with pytest.raises(ValueError):
        read()


def test_missing_intermediate_delivery_cannot_compare_first_and_third(checker):
    import check_routed_package as package

    with pytest.raises(ValueError, match="Missing reversal evidence"):
        package.verify(None, None, None, None, None, None, restored="only third")
