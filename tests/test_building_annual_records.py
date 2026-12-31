"""A metered job can be shared only when the physical identity and observations agree."""

from copy import deepcopy

import pytest

from bsa.annual_evaluator import metrics
from bsa.building_design_workflow.annual_records import _coverage
from bsa.system_design import thermal_input


def test_lighting_sharing_preserves_room_loads():
    choices = {"wide": {"a": 3.5, "b": 4}, "shift": {"a": 4, "b": 3.5},
               "alternate": {"b": 4, "a": 3.5}}
    expected = {"wide": "alternate", "alternate": "alternate", "shift": "shift"}
    assert thermal_input.lighting_representatives(choices) == expected
    assert thermal_input.lighting_representatives(dict(reversed(choices.items()))) == expected


def test_consistent_office_duty_is_required_even_when_total_flow_matches():
    site = {"rooms": [{"id": "x", "area_m2": 12, "flow_l_s": 6},
                      {"id": "y", "area_m2": 16, "flow_l_s": 8}],
            "scope": {"ifc_products": {"XX": dict(id="x", entity="IfcSpace"),
                                       "YY": dict(id="y", entity="IfcSpace")}}}
    building = dict(spaces=[dict(id="a"), dict(id="b")], north_axis_deg=30,
                    operation=dict(ventilation=dict(type="Intake", flow_m3_s_per_m2=0.0005)))
    operation = dict(source="Study", zones={"x": "a", "y": "b"})
    binding = thermal_input.office_binding(building, site, operation)
    assert [(r["guid"], r["id"]) for r in binding["spaces"]] == [("XX", "a"), ("YY", "b")]
    site["rooms"][0]["flow_l_s"] += 1
    site["rooms"][1]["flow_l_s"] -= 1
    with pytest.raises(ValueError, match="Outdoor airflow mismatch"):
        thermal_input.office_binding(building, site, operation)


@pytest.mark.parametrize("defect", ["unassigned", "no_job", "missing_metric", "unmetered", "invalid_name",
                                    "nonfinite", "boolean", "changed", "failure", "limit", "coverage"])
def test_annual_inventory_requires_all_observations_and_failures(defect):
    row = dict(id="C00001", metrics=dict.fromkeys(metrics.UNITS, 1.0), failures=[])
    r = dict(metrics=deepcopy(row["metrics"]), failures=[], source_sha256="a" * 64)
    job = "E../wrong" if defect == "invalid_name" else "E00001"
    index = dict(schema="bsa.distribution-annual/1", requests={job: {}}, assignments={"C00001": job},
                 results={job: r}, issued={}, supply_fan_in_facility_meter=True)
    op = dict(max_simulations=1)
    proof = dict(issued=[], thermal=dict(method="annual", assignment_count=1, count=1, issued={}))
    if defect != "invalid_name":
        _coverage(index, [row], op, proof)
    if defect == "unassigned":
        index["assignments"].clear()
    elif defect == "no_job":
        index["results"].clear()
    elif defect == "missing_metric":
        del r["metrics"]["occupied_discomfort_kh"]
    elif defect == "unmetered":
        index["supply_fan_in_facility_meter"] = False
    elif defect in ("nonfinite", "boolean", "changed"):
        r["metrics"]["ventilation_fan_kwh"] = {"nonfinite": float("nan"), "boolean": True, "changed": 2}[defect]
    elif defect == "failure":
        r["failures"].append("Unmet hours")
    elif defect == "limit":
        op["max_simulations"] = 0
    elif defect == "coverage":
        proof["thermal"]["count"] = 2
    with pytest.raises(ValueError):
        _coverage(index, [row], op, proof)
