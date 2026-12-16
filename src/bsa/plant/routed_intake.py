"""Check approved intake coils against occupied operation.

Only interchangeable options within one intake assembly are comparable.
Ducts, fan, pressure, cabinet, mounting, access and COP must be common.
"""

import re

from .routed_air import fields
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
