"""Reduce a timestamped instrument export. No interpolation or implicit site sign-off."""

from copy import deepcopy
from pathlib import Path

from bsa import workspace
from bsa.issue_files import digest as sha, save
from bsa.project_inputs import load_json, same_json
from .air_samples import (
    FORMAT as FORMAT,
    UNITS as UNITS,
    read_map as read_map,
    reduce_log as reduce_log,
)


def targets(template):
    """Only observed fields can be mapped. IDs, XY, Z and model links stay immutable."""
    for name, room in template["rooms"].items():
        for field, unit in (
            ("supply_lps", "L/s"),
            ("return_lps", "L/s"),
            ("static_pa", "Pa"),
            ("control_c", "degC"),
        ):
            yield f"{name}/{field}", unit, room, field
        for i, p in enumerate(room["traverse"]):
            for field, unit in (("temperature_c", "degC"), ("speed_ms", "m/s")):
                yield f"{name}/{i + 1}/{field}", unit, p, field
    for key, w in template["windows"].items():
        yield f"window/{key}/dba", "dBA", w, "dba"


def suggested(template, fingerprint):
    return dict(
        schema=FORMAT,
        template_sha256=fingerprint,
        time_column="timestamp",
        interval_s=None,
        tolerance_s=None,
        instruments=None,
        calibration_due=None,
        channels=[dict(column=k, target=k, unit=u) for k, u, _, _ in targets(template)],
    )


def bind(original, spec, summary, record_sha, template_sha):
    if spec.get("template_sha256") != template_sha:
        raise ValueError("Channel map belongs to another field template")
    t = deepcopy(original)
    refs = {k: (unit, row, field) for k, unit, row, field in targets(t)}
    for k, q in summary["channels"].items():
        if k not in refs or refs[k][0] != q["unit"]:
            raise ValueError("Unknown measurement or incompatible dimensions " + k)
        _, row, field = refs[k]
        if not q["missing"]:
            row[field] = q["average"]
    t.update(
        date=summary["first"][:10],
        calibration_due=spec.get("calibration_due"),
        instruments=spec.get("instruments"),
        record_sha256=record_sha,
        measured=True,
    )
    return t


def check_log(t, doc, spec, summary, record_sha, template_sha):
    """Replay the original samples, allowing only separate site observations to be filled."""
    expected = bind(t, spec, summary, record_sha, template_sha)
    for key, room in expected["rooms"].items():
        for name in ("drain_test_ok", "receptor_verified"):
            room[name] = doc["rooms"][key][name]
    if not same_json(doc, expected):
        raise ValueError("Field observations differ from the reduced instrument log")
    return concerns(summary)


def excursion_targets(summary, review):
    """Flag individual excursions even where the reported mean meets a project target."""
    criteria = review["criteria"]
    for name, channel in summary["channels"].items():
        lo, hi = channel["minimum"], channel["maximum"]
        if lo is None:
            continue
        if name.startswith("window/"):
            outside = hi > criteria["window_dba"]
        else:
            zone, field = name.split("/", 1)
            room = review["rooms"][zone]
            if field in ("supply_lps", "return_lps"):
                target = room["target_lps"]
                outside = (
                    max(target - lo, hi - target) > criteria["flow_tolerance"] * target
                )
            elif field == "static_pa":
                target = room["fan_pa"]
                outside = (
                    max(target - lo, hi - target) > criteria["static_tolerance_pa"]
                )
            elif field.endswith("/speed_ms"):
                outside = hi >= criteria["max_air_speed_ms_exclusive"]
            else:
                continue
        if outside:
            yield name


def excursions(summary, review):
    return [
        "Check individual samples at " + name
        for name in excursion_targets(summary, review)
    ]


def concerns(summary):
    reasons = []
    if summary["gaps"]:
        reasons.append("Sampling interval outside the declared tolerance")
    if summary["first"][:10] != summary["last"][:10]:
        reasons.append("Select a single test date to verify calibration")
    for k, paired in summary["simultaneous"]["flow"].items():
        if paired.get("above_limit"):
            reasons.append("Check simultaneous supply and return at " + k)
    for k, traverse in summary["simultaneous"]["cooling"].items():
        if traverse["below_limit"]:
            reasons.append("Check simultaneous cooling distribution at " + k)
    reasons.extend(
        "Incomplete channel " + k
        for k, v in summary["channels"].items()
        if v["missing"]
    )
    return reasons


def run(record, mapping, out, issued=None):
    paths = [Path(record), Path(mapping)]
    out = Path(out).resolve()
    if issued:
        d = Path(issued)
        paths += [
            d / f
            for f in (
                "field-template.json",
                "issue.json",
                "Air.rvt",
                "reopened.json",
                "services.json",
            )
        ]
    if (
        not all(workspace.allowed(p) for p in paths)
        or not workspace.intake_output(out)
        or out.exists()
    ):
        raise ValueError("Use project files and a new output folder")
    hashes = list(map(sha, paths))
    spec = read_map(mapping)
    service = None
    if issued:
        info = load_json(paths[3])["sha256"]
        if [info[k] for k in ("Traverse", "Revit", "Readback", "Services")] != [
            hashes[2],
            *hashes[4:],
        ]:
            raise ValueError("Changed issue or template")
        service = load_json(paths[6])
    summary = reduce_log(record, spec, service=service)
    summary.update(
        record_sha256=hashes[0],
        map_sha256=hashes[1],
        status="review",
        pending=concerns(summary),
        construction_approved=False,
    )
    if issued:
        original = load_json(paths[2])
        if any(
            original["basis"][k] != info[k]
            for k in ("Model", "Brief", "Revit", "Readback", "Services")
        ):
            raise ValueError("Stale template basis")
        candidate = bind(original, spec, summary, hashes[0], hashes[2])
        summary.update(template_sha256=hashes[2], basis=original["basis"])
        summary["pending"].append(
            "Confirm the site tests and run check-split-measurements"
        )
    elif spec.get("template_sha256"):
        raise ValueError("Provide the issued model for a mapped traverse")
    else:
        summary["pending"].append("No link to an issued model")
    if hashes != list(map(sha, paths)):
        raise ValueError("Changed measurement input")
    out.mkdir(parents=True, exist_ok=False)
    save(out / "air-log.json", summary)
    if issued:
        save(out / "measurements.json", candidate)
    return dict(
        status="review",
        summary=str(out / "air-log.json"),
        measurements=str(out / "measurements.json") if issued else None,
        channels=len(summary["channels"]),
        timestamps=summary["timestamps"],
        timing_exceptions=len(summary["gaps"]),
        pending=len(summary["pending"]),
        construction_approved=False,
    )
