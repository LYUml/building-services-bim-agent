"""Daylight-specific map selection, separate from solver and BIM execution."""

from ..daylight_analysis import maps
from ..exchange_files import write_or_check
from ..model_adapters import Host
from . import publish, room


def issue(root, models, results, summary, files, selected, verify, *, year=None, prefix="", blender=None):
    from .. import result_viewer

    cases = {}
    records = []
    for key, selection in models.items():
        model = room(selection.observation.model)
        calc = results[key]
        source = prefix + key + "/"
        inputs = calc.records["inputs.json"]
        table = source + ("refined/points.csv" if year else "readings.csv")
        context = dict(
            frame=model.frame,
            room_uid=model.spaces[0].uid,
            case=key,
            status=summary["status"],
            source_sha256=selection.digest,
            readings_sha256=files[table],
            optics_sha256=files[source + "optics.json"],
            settings_sha256=summary["settings_sha256"],
            scenario_sha256=summary["scenario_sha256"],
            weather_sha256=summary["weather_sha256"],
            profile=year["profile"] if year else summary["profile"],
        )
        field = calc.fields["refined"]
        grids = (
            maps.annual(context, field, year)
            if year
            else maps.overcast(context, field, inputs["scenario"]["daylight"])
        )
        layers = {}
        for grid in grids:
            info, review = publish(root, model, grid, selected, files, verify, host=Host(blender))
            layers[grid["field"]["metric"]] = info
            review["sources"] = dict(csv=table)
            if "drawings.pdf" in files:
                review["sources"]["pdf"] = "drawings.pdf"
            records.append((model, review))
        observed = selection.observation.model
        cases[key] = dict(
            readings=table,
            layers=layers,
            omitted=dict(
                service_elements=len(observed.elements), architectural_parts=len(observed.architecture)
            ),
        )
    index = "maps/index.html"
    content = result_viewer.render(records)
    files[index] = write_or_check(root, index, content, verify, label="result map")
    return dict(
        targets=selected,
        viewer=index,
        cases=cases,
        scope="Refined workplane and measured glass only. Numeric values remain unclipped. No design acceptance.",
    )
