"""Apply project cooling criteria to fixed stations and measured SI readings."""

from datetime import date
import math

from bsa.project_inputs import same_json

HEIGHTS_M = (0.1, 0.6, 1.1)
STATIONS = 4 * len(HEIGHTS_M)
CRITERIA = dict(
    flow_tolerance=0.10,
    imbalance_fraction=0.10,
    static_tolerance_pa=5.0,
    min_in_band=0.80,
    edt_c=[-1.5, 1.0],
    max_air_speed_ms_exclusive=0.35,
    basis="Project cooling traverse only. SI EDT per AIRAH Feb 2014 Eq. 1, ASHRAE Handbook Applications 2015 ch.57. Verify sampling and calibration separately.",
)


def draft_check(temperature, control, speed):
    """Apply the same project screen to a point or a simultaneous sample."""
    draft = temperature - control - 8 * (speed - 0.15)
    lo, hi = CRITERIA["edt_c"]
    return draft, lo <= draft <= hi and speed < CRITERIA["max_air_speed_ms_exclusive"]


def number(x, lo, hi):
    if x is None:
        return None
    if type(x) not in (int, float) or not math.isfinite(x) or not lo <= x <= hi:
        raise ValueError("Invalid field reading or unit")
    return x


def assess(t, doc, service, limit, evidence=None):
    fails = []
    missing = []
    rows = {}
    if set(doc) != set(t) or any(
        not same_json(t[k], doc[k]) for k in ("schema", "basis", "conditions")
    ):
        raise ValueError("Issue or traverse mismatch")
    if doc["measured"] is not True or not evidence:
        missing.append("Measured record required")
    if evidence and evidence != doc["record_sha256"]:
        raise ValueError("Unmatched field evidence")
    if not isinstance(doc["instruments"], str) or not doc["instruments"].strip():
        missing.append("Instrument identification")
    if (
        not doc["date"]
        or not doc["calibration_due"]
        or date.fromisoformat(doc["date"])
        > min(date.today(), date.fromisoformat(doc["calibration_due"]))
    ):
        missing.append("Calibration on test date")
    for group in ("rooms", "windows"):
        if set(doc[group]) != set(t[group]):
            raise ValueError("Missing or additional stations")
    for k, r in t["rooms"].items():
        v = doc["rooms"][k]
        if set(r) != set(v) or any(not same_json(r[a], v[a]) for a in r if a.endswith("_uid")):
            raise ValueError("Changed room or UID " + k)
        a = service["rooms"][k]["air"]
        q = a["target_lps"]
        s = number(v["supply_lps"], 0, 5000)
        ret = number(v["return_lps"], 0, 5000)
        pa = number(v["static_pa"], -500, 5000)
        control = number(v["control_c"], 0, 50)
        for name, x, target, tol in (
            ("supply", s, q, CRITERIA["flow_tolerance"] * q),
            ("return", ret, q, CRITERIA["flow_tolerance"] * q),
            ("static", pa, a["fan_pa"], CRITERIA["static_tolerance_pa"]),
        ):
            if x is None:
                missing.append(k + " " + name)
            elif abs(x - target) > tol:
                fails.append(k + " " + name)
        if (
            s is not None
            and ret is not None
            and abs(s - ret) > CRITERIA["imbalance_fraction"] * q
        ):
            fails.append(k + " imbalance")
        for label in ("drain_test_ok", "receptor_verified"):
            if v[label] is False:
                fails.append(k + " " + label)
            elif v[label] is not True:
                missing.append(k + " " + label)
        edt = []
        for p, f in zip(r["traverse"], v["traverse"], strict=True):
            if not same_json(p["xyz_m"], f["xyz_m"]):
                raise ValueError("Changed sample location " + k)
            vel = number(f["speed_ms"], 0, 20)
            temp = number(f["temperature_c"], 0, 60)
            if None in (control, temp, vel):
                continue
            draft, in_band = draft_check(temp, control, vel)
            edt.append(
                dict(
                    xyz_m=p["xyz_m"],
                    edt_c=draft,
                    in_band=in_band,
                )
            )
        band = None
        if len(edt) != STATIONS:
            missing.append(k + " incomplete traverse")
        else:
            band = sum(u["in_band"] for u in edt) / len(edt)
            if band < CRITERIA["min_in_band"]:
                fails.append(k + " cooling distribution")
        rows[k] = dict(
            target_lps=q,
            supply_lps=s,
            return_lps=ret,
            static_pa=pa,
            fan_pa=a["fan_pa"],
            supply_error_pct=100 * (s / q - 1) if s is not None else None,
            points=edt,
            fraction=band,
        )
    for k, w in t["windows"].items():
        field = doc["windows"][k]
        if not same_json(field["xyz_m"], w["xyz_m"]):
            raise ValueError("Changed window " + k)
        dba = number(field["dba"], 0, 180)
        if dba is None:
            missing.append("Receiver " + k)
        elif dba > limit:
            fails.append("Receiver " + k)
    if not t["windows"]:
        missing.append("Window survey")
    return dict(
        status="fail" if fails else "review" if missing else "pass",
        failed=fails,
        pending=missing,
        criteria=dict(CRITERIA, window_dba=limit),
        basis=t["basis"],
        rooms=rows,
        windows=doc["windows"],
        record_sha256=evidence,
        construction_approved=False,
        scope="Comparison against project test tolerances. No certification of instrument accuracy, record authenticity, code compliance or whole-room ADPI.",
    )


class Residuals:
    """Track out-of-tolerance counts and the time of the largest discrepancy."""

    def __init__(self):
        self.results = {}

    def check(self, stamp, key, observed, expected, tolerance, *, minimum=False):
        if not all(math.isfinite(x) for x in (observed, expected, tolerance)) or tolerance < 0:
            raise ValueError("Invalid measurement comparison at " + key)
        difference = expected - observed if minimum else abs(observed - expected)
        stats = self.results.setdefault(key, dict(samples=0, outside=0))
        stats["samples"] += 1
        stats["outside"] += int(difference > tolerance + 1e-7)
        if "worst" not in stats or difference > stats["worst"]["deviation"]:
            stats["worst"] = dict(
                time=stamp,
                observed=observed,
                expected=expected,
                tolerance=tolerance,
                deviation=difference,
                minimum=minimum,
            )


def coverage(expected, spec, summary):
    """Data quality checks shared by field logs using the same unit map."""
    channels = summary["channels"]
    missing = sorted(expected.keys() - channels.keys())
    pending = []
    if missing:
        pending.append("Unmapped stations")
    if summary["gaps"]:
        pending.append("Sampling gaps")
    if any(c["missing"] for c in channels.values()):
        pending.append("Missing samples")
    if not isinstance(spec.get("instruments"), str) or not spec["instruments"].strip():
        pending.append("Instrument IDs")
    if spec.get("conditions_confirmed") is not True:
        pending.append("Confirm design conditions and test locations")
    first, last = (date.fromisoformat(summary[k][:10]) for k in ("first", "last"))
    if (
        first != last
        or first > date.today()
        or not spec.get("calibration_due")
        or date.fromisoformat(spec["calibration_due"]) < last
    ):
        pending.append("Single valid test day with calibration")
    for name, stats in channels.items():
        if stats["samples"] == 0:
            continue
        if stats["unit"] == "degC":
            number(stats["minimum"], 0, 60)
            number(stats["maximum"], 0, 60)
        if stats["unit"] == "m/s":
            number(stats["maximum"], 0, 20)
    return missing, pending



def cooling_checks(rooms, summary):
    """Yield incomplete and out-of-band traverses in the original room order."""
    cooling = summary["simultaneous"]["cooling"]
    for key, room in rooms.items():
        stats = cooling.get(key)
        incomplete = len(room["traverse"]) != STATIONS or not stats or stats["incomplete"]
        yield key, incomplete, stats if stats and stats["below_limit"] else None
