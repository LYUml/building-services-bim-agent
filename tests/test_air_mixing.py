"""Air mixer, eligibility, and end-to-end changes to the branch schedules."""

import pytest
from test_shared_air import geometry, brief
from bsa.plant import banks, bank_sheet, mixing


def config():
    return dict(
        source="Synthetic",
        eligible_uses=["OFFICE"],
        basis="brief",
        minimum_fraction=0.15,
    )


def rows():
    return {
        k: dict(flow_lps=q, duty=dict(program=dict(use="OFFICE", outdoor_lps=v)))
        for k, q, v in [("first", 75, 12), ("second", 130, 28)]
    }


@pytest.mark.parametrize(
    "a,b", [((1, 32, 0.018), (3, 24, 0.010)), ((2, -5, 0.001), (6, 20, 0.006))]
)
def test_conservation(a, b):
    r = mixing.state(a, b, 101325)

    def h(t, w):
        return 1006 * t + w * (2501000 + 1860 * t)

    s = sum(m * h(t, w) for m, t, w in [a, b])
    assert r["kg_s"] == a[0] + b[0]
    assert r["kg_s"] * h(r["dry_c"], r["humidity_ratio"]) == pytest.approx(s)
    assert r["kg_s"] * r["humidity_ratio"] == pytest.approx(a[0] * a[2] + b[0] * b[2])
    assert mixing.state(b, a, 101325) == pytest.approx(r)


def test_mixer_stops_at_fog_or_bad_inputs():
    with pytest.raises(ValueError, match="Condensation"):
        mixing.state((1, 30, 0.026), (1, 0, 0.0037), 101325)
    with pytest.raises(ValueError, match="unsaturated"):
        mixing.state((1, 10, 0.04), (1, 18, 0.005), 101325)
    with pytest.raises(ValueError, match="dry air"):
        mixing.state((0, 12, 0.003), (0, 18, 0.005), 101325)


def test_governing_air_and_balanced_intake():
    r = rows()
    opts = dict(return_air=config())
    unit = dict(mixing_box=True)
    a = mixing.duty(r, opts, unit)
    assert a["critical"] == "second"
    assert a["outdoor_m3h"] == a["relief_m3h"] == 159
    assert a["recirculated_m3h"] == 579
    assert a["delivered_lps"]["second"] >= 28
    assert a["delivered_lps"]["first"] > 12
    net = dict(tag="A", air_balance=a, ducts=dict(DOAA=dict(q=159), DEAA=dict(q=159)))
    mixing.confirm(net, r)
    net["ducts"]["DEAA"]["q"] += 1
    with pytest.raises(ValueError, match="imbalance"):
        mixing.confirm(net, r)
    net["ducts"]["DEAA"]["q"] -= 1
    r["second"]["duty"]["program"]["outdoor_lps"] = 29
    with pytest.raises(ValueError, match="second"):
        mixing.confirm(net, r)
    opts["return_air"]["minimum_fraction"] = 0.5
    assert mixing.duty(r, opts, unit)["outdoor_m3h"] == 369
    assert mixing.duty(r, opts, {})["outdoor_m3h"] == 738
    r["first"]["duty"]["program"]["use"] = "LAB"
    assert mixing.duty(r, opts, unit)["outdoor_m3h"] == 738
    r["first"]["duty"]["program"]["outdoor_lps"] = 80
    with pytest.raises(ValueError, match="first"):
        mixing.duty(r, opts, unit)


@pytest.mark.parametrize(
    "bad",
    [
        dict(source=" "),
        dict(eligible_uses=[]),
        dict(eligible_uses=[""]),
        dict(basis="guess"),
        dict(minimum_fraction=True),
        dict(minimum_fraction=1.1),
    ],
)
def test_bad_permission(bad):
    with pytest.raises(ValueError):
        mixing.duty(
            rows(), dict(return_air=dict(config(), **bad)), dict(mixing_box=True)
        )


def test_mixed_selection_traverses_terminals_and_cuts():
    task = brief()
    m = geometry()

    def design():
        return banks.plan(m, task, ["a", "b"])

    before = design()["banks"][0]
    task["shared_air"]["return_air"] = config()
    for u in task["shared_air"]["units"]:
        u["mixing_box"] = True
    plan = design()
    bank = plan["banks"][0]
    net = bank["network"]
    p = bank["performance"]
    a = net["air_balance"]
    assert a["eligible"]
    assert a["outdoor_m3h"] < a["return_m3h"] == p["plant"]["q"]
    assert a["outdoor_m3h"] == p["plant"]["outdoor_m3h"]
    for field in ["cooling_coil_kw", "frost_bypass_heat_kw", "condensate_kg_h"]:
        assert p["plant"][field] < before["performance"]["plant"][field]
    level = dict(id="A", rooms=m["zones"], h=2.7, z=3)
    floor = bank_sheet.floor(m, level, plan)
    notes = [e["text"] for e in floor["entities"] if e["kind"] == "text"]
    assert notes.count(str(a["outdoor_m3h"])) >= 2
    for role, prefix in (("S", "DOA"), ("E", "DEA")):
        leg = prefix + bank["tag"]
        side = p["sides"][role]
        assert side["duct_m3h"][leg] == a["outdoor_m3h"]
        assert all(path[0] == leg for path in side["paths"].values())
        assert "D%.0f" % net["ducts"][leg]["mm"] in notes
    bank["cuts"][0]["centre_m"] = [1, 2, 5.4375]
    detail = bank_sheet.section(m, level, plan)
    assert any(e.get("text") == "5437.5" for e in detail["entities"])
