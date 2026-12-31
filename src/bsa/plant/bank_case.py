"""Execute or reconstruct one EnergyPlus case for a floor or an isolated handler."""

import json

from bsa.issue_files import digest, save
from bsa.roomair import annual_checks, completion, energy
from . import bank_control
from .bank_balance import review
from .bank_evidence import check_json, same
from .bank_requirements import validate


# Keep manifest order stable for historical issues. Engine logs are bound
# through completion.json and checked again by the shared native verifier.
ARTIFACTS = (
    "model.idf",
    "climate.epw",
    "eplusout.sql",
    "eplusout.err",
    "completion.json",
    "balance.json",
)


def run(out, rooms, banks, b, weather, exe, *, hourly=None):
    validate(b)
    site = energy.weather(weather, b)
    text = bank_control.model(rooms, banks, b, site)
    done = energy.execute(out, weather, exe, text, expand=False)
    if energy.sha(out / "climate.epw") != b["simulation"]["epw_sha256"]:
        raise ValueError("Changed simulation weather")
    result = review(out, rooms, banks, b, hourly=hourly)
    save(out / "balance.json", result)
    manifest = {name: digest(out / name) for name in ARTIFACTS}
    save(
        out / "proof.json",
        dict(
            status=done["status"],
            sha256=manifest,
            version=energy.VERSION,
            engine=energy.sha(exe),
        ),
    )
    return result


def _verify_run(d, safe):
    """Check native completion independently before interpreting service performance."""
    names = (*ARTIFACTS, "proof.json", "engine.log", "eplusout.end")
    before = {name: digest(safe(d / name)) for name in names}
    proof = json.loads((d / "proof.json").read_text(encoding="utf-8-sig"))
    done = json.loads((d / "completion.json").read_text(encoding="utf-8-sig"))
    same(proof["version"], energy.VERSION, "simulation version")
    same(done["engine_sha256"], proof["engine"], "engine")
    for name in ARTIFACTS:
        same(before[name], proof["sha256"][name], name)
    saved = json.loads((d / "balance.json").read_text(encoding="utf-8-sig"))
    case = dict(
        completion=proof["status"],
        sql_sha256=before["eplusout.sql"],
        warnings=saved["warnings"],
    )
    completion.replay(d, case, annual_checks.reviewed_warnings)
    return before


def replay(d, rooms, units, b, safe, *, hourly=None):
    validate(b)
    before = _verify_run(d, safe)
    site = energy.weather(d / "climate.epw", b)
    same(
        (d / "model.idf").read_text(encoding="ascii"),
        bank_control.model(rooms, units, b, site),
        "simulation input",
    )
    data = review(d, rooms, units, b, hourly=hourly)
    check_json(d / "balance.json", data)
    for name, expected in before.items():
        same(digest(safe(d / name)), expected, name)
    return data
