"""Exercise the installed file adapters and a regenerated coordination drawing without native desktop apps."""

import argparse
import json
from pathlib import Path

from bsa import model_conversion, plan_review, workspace

PROFILE = {
    "exchange": "preserved",
    "ifc": "preserved",
    "dxf": "preserved",
    "rhino": "preserved",
    "gbxml": "spaces_only",
    "moosas": "spaces_only",
}
COUNTS = dict(elements=7, ports=12, reciprocal_pairs=6, spaces=1)


def check(out):
    example = workspace.ROOT / "examples/model-readback"
    source = example / "model.json"
    models, plan = out / "models", out / "plan"
    common = dict(frame="office-local", brief=example / "duties.json")
    args = dict(targets=list(PROFILE), context=example / "floor-context.json", **common)
    report = model_conversion.run(source, models, **args)
    if not report["complete"]:
        failures = {k: v for k, v in report["targets"].items() if v["status"] in ("failed", "changed")}
        raise ValueError(f"Model exchange failed. Review {models / 'conversion.json'} and {failures}")
    replay = model_conversion.verify(source, models, **args)
    statuses = {k: v["status"] for k, v in replay["targets"].items()}
    if statuses != PROFILE or replay["counts"] != COUNTS or replay["air"] != "pass":
        raise ValueError("Unexpected model set, inventory or supply checks in the installed example")
    for name, expected in PROFILE.items():
        item = replay["targets"][name]
        if item["differences"] or item["air"] != ("pass" if expected == "preserved" else "not_applicable"):
            raise ValueError("Unexpected comparison for installed adapter " + name)

    # Start the drawing from the reopened IFC rather than the authoring input.
    converted = models / "ifc/model.ifc"
    options = dict(
        adapter="ifc",
        details=True,
        sheet=example / "sheet.json",
        context=models / "floor-context.json",
        **common,
    )
    plan_review.run(converted, plan, **options)
    checked = plan_review.verify(converted, plan, **options)
    if (
        checked["counts"] != COUNTS
        or checked["air"] != "pass"
        or checked["notes"]
        or checked["sheet_set"]["pages"] != 3
        or checked["sheet_set"]["details"][0]["tagged"] != 3
        or checked["sheet_set"]["index_only"]
        or checked["floor"]["alignment"] != {"aligned": 2}
        or not checked["drawing"]["paper_space"]["locked"]
        or not checked["drawing"]["editable_entity_correspondence"]
    ):
        raise ValueError("Unexpected sheet or branch review in the installed example")
    return dict(
        model_set=str(models / "conversion.json"),
        targets=statuses,
        sample_ifc=str(converted),
        floor_context=str(models / "floor-context.json"),
        example_dxf=str(plan / "plan.dxf"),
        example_pdf=str(plan / "plan.pdf"),
        example_set=str(plan / "drawings.pdf"),
        plan_report=str(plan / "plan-report.json"),
        paper_mm=checked["pdf"]["paper_mm"],
        scale_denominator=checked["pdf"]["scale_denominator"],
        replayed=True,
        sample_air_checks=checked["air_checks"],
        native_plot_verified=False,
        design_accepted=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    print(json.dumps(check(parser.parse_args().out.resolve())))
