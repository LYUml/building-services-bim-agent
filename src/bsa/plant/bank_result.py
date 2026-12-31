"""Compare shared-air results at the system and every occupied room."""

from . import bank_contact, prestart_control


def decision(plan, result):
    return dict(
        status=result["status"],
        failed=result["failed"],
        sensitivity=result["sensitivity_review"],
        worst_h=result["worst_unmet_h"],
        nominal=result["min_comfort"],
        sensitivity_fraction=result["min_sensitivity"],
        electric_kwh=result["hvac_kwh"],
        flow_m3h=plan["metrics"][0],
        local_kwh=sum(v["local_kwh"] for v in result["systems"].values()),
        installed_w=sum(v["trim_w"] for v in result["zones"].values()),
    )


def check_rooms(selected, actual):
    """A lost hour in a non-controlling zone can leave every minimum unchanged."""
    bank_contact.check(selected, actual)
    prestart_control.check(selected, actual)
    old, new = selected["zones"], actual["zones"]
    if old.keys() != new.keys():
        raise ValueError("Room scope changed after native reopening")
    if abs(selected["hvac_peak_hour_kw"] - actual["hvac_peak_hour_kw"]) > 0.001:
        raise ValueError("Peak demand changed after native reopening")
    for key, r in old.items():
        t = new[key]
        if (
            any(r[name] != t[name] for name in ("unit", "people", "trim_w"))
            or any(
                r[name]["inside_hours"] != t[name]["inside_hours"]
                for name in ("comfort", "sensitivity")
            )
            or any(
                abs(r[name] - t[name]) > tol
                for name, tol in [
                    ("outdoor_lps", 0.001),
                    ("supply_lps", 0.001),
                    ("min_on_lps", 0.001),
                    ("trim_kwh", 0.01),
                    ("heat_unmet_h", 1e-6),
                    ("cool_unmet_h", 1e-6),
                ]
            )
        ):
            raise ValueError("Room " + key + " changed after native reopening")


def check_replay(after, plan, record):
    before = record["attempts"][record["selected"]]
    now = decision(plan, after)
    if now["status"] != "pass" or any(
        abs(now[k] - before[k]) > tol
        for k, tol in [
            ("electric_kwh", 0.1),
            ("worst_h", 0.01),
            ("nominal", 0.0001),
            ("sensitivity_fraction", 0.0001),
            ("local_kwh", 0.1),
        ]
    ):
        raise ValueError("Annual result changed after native reopening")
    return after
