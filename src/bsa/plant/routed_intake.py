"""Check approved intake coils against occupied operation.

Only interchangeable options within one intake assembly are comparable.
Ducts, fan, pressure, cabinet, mounting, access and COP must be common.
"""

import re

from .design_fields import fields
from .wenta import number

CAPS = ("sensible_w", "latent_w", "cooling_w", "heating_w")


def validate(spec):
    s = spec["simulation"]
    if "intake_coils" not in s:
        return
    cfg = s["intake_coils"]
    fields(cfg, "basis source allowance_h same_assembly options")
    number(cfg["allowance_h"], "allowance_h")
    if (
        "ventilation" not in spec
        or cfg["same_assembly"] is not True
        or cfg["basis"] not in ("assumption", "catalogue", "brief")
        or not isinstance(cfg["source"], str)
        or not cfg["source"].strip()
        or cfg["allowance_h"] > len(s["awake_hours"]) * 365
        or not isinstance(cfg["options"], list)
        or not 1 <= len(cfg["options"]) <= 3
    ):
        raise ValueError(
            "Identify the approved intake assembly, rating basis and occupied limit"
        )
    base = spec["ventilation"]["intake"]
    codes = {"base"}
    seen = {tuple(base[k] for k in CAPS)}
    for option in cfg["options"]:
        fields(option, "code " + " ".join(CAPS))
        code = option["code"]
        if (
            not isinstance(code, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,7}", code)
            or code.casefold() in codes
        ):
            raise ValueError("Use distinct short intake coil codes")
        codes.add(code.casefold())
        for k in CAPS:
            number(option[k], k, positive=True)
        curve = tuple(option[k] for k in CAPS)
        if (
            curve in seen
            or max(curve[:2]) > option["cooling_w"]
            or any(option[k] < base[k] for k in CAPS)
        ):
            raise ValueError(
                "Require distinct intake ratings that preserve the design point"
            )
        seen.add(curve)


def alternatives(s):
    yield None
    yield from s.get("intake_coils", {}).get("options", [])


def eligible(spec, required):
    """A single approved coil must cover every reserved duty at design flow."""
    offered = {"Base": spec["ventilation"]["intake"]}
    for option in spec.get("simulation", {}).get("intake_coils", {}).get("options", []):
        offered[option["code"]] = option
    rejected = {}
    for code, coil in offered.items():
        for field in CAPS:
            if required[field] > coil[field] + 1e-7:
                rejected[code] = (
                    f"{code} requires {required[field]:.2f} {field} including reserve"
                    f" (available {coil[field]:.2f})"
                )
                break
    if len(rejected) == len(offered):
        raise ValueError("Outdoor treatment / " + " / ".join(rejected.values()))
    return {code: coil for code, coil in offered.items() if code not in rejected}


def selected(spec, room, controls):
    """Resolve the issued rating again before native authoring and publication."""
    duty = room["ventilation"]
    offered = eligible(spec, duty["required"])
    if "intake_coils" not in spec.get("simulation", {}):
        return offered["Base"]
    control = controls.get(room["unit"], {})
    tag = duty["intake"]["unit"]
    if control.get("intake") != tag or control.get("coil") not in offered:
        raise ValueError("Missing or undersized intake selection " + tag)
    return offered[control["coil"]]


def verify(layout, controls):
    for room in layout["issued"].values():
        if "ventilation" in room:
            selected(layout["brief"], room, controls)


def trials(s):
    for rank, option in enumerate(alternatives(s)):
        for target in s["targets"]:
            yield rank, option, target


def target(r, s, option, settings):
    dev = r["machines"].get("Outside")
    if "intake_coils" in s and dev:
        return dict(
            settings, intake=dev["tag"], coil=option["code"] if option else "Base"
        )
    return settings


def apply(r, s):
    """Apply to a private copy of this case, never to the next trial."""
    t = r["targets"]
    unit = r["machines"].get("Outside")
    if "intake_coils" not in s or not unit:
        if "coil" in t or "intake" in t:
            raise ValueError("Unexpected intake option")
        return
    if t.get("intake") != unit["tag"]:
        raise ValueError("Wrong outdoor unit for room control")
    if t["coil"] != "Base":
        (choice,) = [v for v in s["intake_coils"]["options"] if v["code"] == t["coil"]]
        unit.update({k: choice[k] for k in CAPS})
    unit["coil"] = t["coil"]


def notes(controls):
    return {
        t["intake"]: " | Coil " + t["coil"] for t in controls.values() if "coil" in t
    }
