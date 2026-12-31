"""Evaluate a synchronized field log at one documented filter condition."""

from datetime import date
import json
import math
from pathlib import Path

from bsa import workspace
from bsa.roomair import transmittal
from bsa.split_system import air_log, field
from . import bank_field, bank_filter, pressure, wenta
from bsa.issue_files import digest, save


def targets(plan):
    for tag, r in plan.get("separate_exhaust", {}).items():
        yield tag + "/flow_lps", "L/s", r["uid"]
        yield r["fan"] + "/flow_lps", "L/s", r["fan_uid"]
        yield r["fan"] + "/static_pa", "Pa", r["fan_uid"]
        yield r["hood"] + "/flow_lps", "L/s", r["hood_uid"]
        if "door" in r:
            yield tag + "/door/flow_lps", "L/s", r["door"]
            yield tag + "/door/drop_pa", "Pa", r["door"]
    for ah, unit in plan["units"].items():
        for code, side in unit["sides"].items():
            yield f"{ah}/{code}/flow_lps", "L/s", unit["uid"]
            yield f"{ah}/{code}/static_pa", "Pa", unit["uid"]
            weather = side["weather"]
            yield weather["mark"] + "/flow_lps", "L/s", weather["uid"]
            for mark, value in side["terminals"].items():
                yield mark + "/flow_lps", "L/s", value["uid"]
    for zone, room in plan["rooms"].items():
        yield f"{zone}/control_c", "degC", room["id"]
        for i in range(1, len(room["traverse"]) + 1):
            yield f"{zone}/{i}/temperature_c", "degC", room["id"]
            yield f"{zone}/{i}/speed_ms", "m/s", room["id"]


def channel_map(plan, fingerprint):
    return dict(
        schema=air_log.FORMAT,
        template_sha256=fingerprint,
        time_column="timestamp",
        interval_s=None,
        tolerance_s=None,
        instruments=None,
        calibration_due=None,
        conditions_confirmed=False,
        filter_state="clean",
        channels=[
            dict(column=name, target=name, unit=unit, station_id=uid)
            for name, unit, uid in targets(plan)
        ],
    )


def fan_limits(plan, brief, performance):
    """Bind the fan and cabinet to the selected equipment in the sealed issue."""
    air = brief.get("shared_alternative", brief)["shared_air"]
    extra = bank_filter.loading(air)
    products = {u["id"]: u for u in air["units"]}
    result = {}
    for b in performance["banks"]:
        name = "AH" + b["tag"]
        unit = products[b["unit"]]
        spec = dict(
            fan_curves=unit["fan_curves"],
            fan_budget_pa=air["fan_budget_pa"],
            fan_reserve_pa=air.get("fan_reserve_pa", 0),
            limits_m3h=unit["limits_m3h"],
        )
        for code, side in plan["units"][name]["sides"].items():
            limit = pressure.limit(spec, code, side["target_lps"] * 3.6)
            if not math.isclose(limit, side["available_pa"], abs_tol=0.001):
                raise ValueError("Wrong fan or reserve basis at " + name + "/" + code)
            if "filter_loading" in air:
                state = b["performance"]["loaded"]["sides"][code]
                if (
                    extra[code] != side.get("filter_pa")
                    or side.get("loaded_pa") != state["required_pa"]
                    or abs(side["required_pa"] + extra[code] - state["required_pa"])
                    > 0.001
                    or state["required_pa"] > limit + 1e-7
                ):
                    raise ValueError("Wrong loaded pressure at " + name + "/" + code)
            elif "loaded_pa" in side or "filter_pa" in side:
                raise ValueError(
                    "Missing source for loaded pressure at " + name + "/" + code
                )
        result[name] = spec
    if result.keys() != plan["units"].keys():
        raise ValueError("Incomplete fan schedule")
    stations = plan.get("separate_exhaust", {})
    circuits = performance.get("separate_exhaust", {}).get("circuits", {})
    if stations.keys() != circuits.keys() or bool(stations) != (
        "separate_exhaust" in air
    ):
        raise ValueError("Incomplete separate fan schedule")
    if stations:
        from .bank_exhaust import requirements

        models = {f["id"]: f for f in requirements(air)["fans"]}
        for mark, r in stations.items():
            base = circuits[mark]
            e = base["entry"]
            duty = base["duty"]
            if (
                any(r[k] != v for k, v in e.items())
                or r["selection"] != duty["fan"]
                or any(
                    r[k] != duty[k]
                    for k in ("required_pa", "loaded_pa", "available_pa", "reserve_pa")
                )
                or r["reserve_pa"] != air["fan_reserve_pa"]
                or r["fan"] in result
            ):
                raise ValueError("Unbound separate fan duty " + mark)
            result[r["fan"]] = models[r["selection"]]["curve"]
    return result


class Residuals:
    """Track out-of-tolerance counts and the time of the largest discrepancy."""

    def __init__(self):
        self.results = {}

    def check(self, stamp, key, observed, expected, tolerance, *, minimum=False):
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


class Balance(Residuals):
    """Accumulate worst simultaneous residuals without filling a missing timestamp."""

    def __init__(self, plan, curves, state="clean"):
        self.plan = plan
        self.pressure_key = "loaded_pa" if state == "loaded" else "required_pa"
        if state not in ("clean", "loaded") or any(
            self.pressure_key not in s
            for unit in plan["units"].values()
            for s in unit["sides"].values()
        ):
            raise ValueError("Unsupported filter state for this issue")
        self.curves = curves
        self.out_of_range = {}
        super().__init__()
        self.criteria = plan["criteria"]

    def sample(self, stamp, row):
        c = self.criteria

        def flow(name, target):
            value = row.get(name + "/flow_lps")
            if value is not None:
                self.check(
                    stamp,
                    name + "/flow_lps",
                    value,
                    target,
                    c["flow_tolerance"] * target,
                )
            return value

        def balance(key, a, b, target):
            if a is not None and b is not None:
                self.check(stamp, key, a - b, 0, c["imbalance_fraction"] * target)

        transfers = {}
        donors = {}
        for tag, ref in self.plan.get("separate_exhaust", {}).items():
            q = ref["lps"]
            mark = ref["fan"]
            terminal = flow(tag, q)
            fan = flow(mark, q)
            hood = flow(ref["hood"], q)
            balance(mark + "/room_residual_lps", fan, terminal, q)
            balance(mark + "/weather_residual_lps", fan, hood, q)
            static = row.get(mark + "/static_pa")
            if static is not None:
                self.check(
                    stamp,
                    mark + "/static_pa",
                    static,
                    ref[self.pressure_key],
                    c["static_tolerance_pa"],
                )
            if fan is not None:
                cap = wenta.margin(self.curves[mark], fan / 1000, 0)
                if cap is None:
                    self.out_of_range.setdefault(mark, dict(time=stamp, flow_lps=fan))
                elif static is not None:
                    self.check(
                        stamp,
                        mark + "/pressure_margin_pa",
                        cap - ref["reserve_pa"] - static,
                        0,
                        0,
                        minimum=True,
                    )
            if "door" in ref:
                door = flow(tag + "/door", q)
                transfers.setdefault(ref["donor"], []).append(door)
                balance(tag + "/transfer_residual_lps", terminal, door, q)
                drop = row.get(tag + "/door/drop_pa")
                if drop is not None:
                    self.check(
                        stamp,
                        tag + "/door/drop_pa",
                        drop,
                        ref["transfer_pa"],
                        c["static_tolerance_pa"],
                    )
                    if drop <= 0:
                        self.check(stamp, tag + "/door/direction", 0, 1, 0)
            else:
                donors[ref["guid"]] = (tag, terminal, q)
        if transfers.keys() != donors.keys():
            raise ValueError("Missing surveyed transfer source")
        for guid, (tag, reading, q) in donors.items():
            if None not in transfers[guid]:
                balance(
                    tag + "/makeup_residual_lps", reading, math.fsum(transfers[guid]), q
                )

        for ah, u in self.plan["units"].items():
            fans = {}
            air = {}
            by_zone = {}
            for code, s in u["sides"].items():
                fan = f"{ah}/{code}"
                q = s["target_lps"]
                fans[code] = flow(fan, q)
                available = None
                if fans[code] is not None:
                    spec = self.curves[ah]
                    reading = fans[code]
                    self.check(
                        stamp,
                        fan + "/cabinet_margin_lps",
                        spec["limits_m3h"] / 3.6 - reading,
                        0,
                        0,
                        minimum=True,
                    )
                    if (
                        wenta.margin(spec["fan_curves"][code], reading * 3.6 / 3600, 0)
                        is None
                    ):
                        self.out_of_range.setdefault(
                            fan, dict(time=stamp, flow_lps=reading)
                        )
                    else:
                        available = pressure.limit(spec, code, reading * 3.6)
                hood = s["weather"]
                air[code] = flow(hood["mark"], hood["target_lps"])
                pa = row.get(fan + "/static_pa")
                if pa is not None:
                    self.check(
                        stamp,
                        fan + "/static_pa",
                        pa,
                        s[self.pressure_key],
                        c["static_tolerance_pa"],
                    )
                if available is not None and pa is not None:
                    self.check(
                        stamp,
                        fan + "/pressure_margin_pa",
                        available - pa,
                        0,
                        0,
                        minimum=True,
                    )
                values = []
                for mark, m in s["terminals"].items():
                    value = flow(mark, m["target_lps"])
                    values.append(value)
                    by_zone.setdefault(m["zone"], {"S": [], "E": []})[code].append(
                        value
                    )
                if None not in values:
                    balance(fan + "/sum_residual_lps", math.fsum(values), fans[code], q)
                if None not in (air[code], fans[code]):
                    self.check(
                        stamp,
                        fan + "/recirculation_lps",
                        fans[code] - air[code],
                        0,
                        0,
                        minimum=True,
                    )
            supply = u["sides"]["S"]
            balance(
                ah + "/fan_residual_lps", fans["S"], fans["E"], supply["target_lps"]
            )
            balance(
                ah + "/weather_residual_lps",
                air["S"],
                air["E"],
                supply["weather"]["target_lps"],
            )
            for key, flows in by_zone.items():
                room = self.plan["rooms"][key]
                total = {
                    code: math.fsum(v) if v and None not in v else None
                    for code, v in flows.items()
                }
                balance(
                    key + "/room_residual_lps",
                    total["S"],
                    total["E"],
                    room["target_lps"],
                )
                if None not in (air["S"], fans["S"], total["S"]) and fans["S"] > 0:
                    estimated = total["S"] * min(1, air["S"] / fans["S"])
                    self.check(
                        stamp,
                        key + "/estimated_outdoor_lps",
                        estimated,
                        room["required_outdoor_lps"],
                        0,
                        minimum=True,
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
            field.number(stats["minimum"], 0, 60)
            field.number(stats["maximum"], 0, 60)
        if stats["unit"] == "m/s":
            field.number(stats["maximum"], 0, 20)
    return missing, pending


def review(plan, fingerprint, record, spec, curves):
    if spec.get("template_sha256") != fingerprint:
        raise ValueError("Channel map belongs to another issue")
    expected = {k: (u, uid) for k, u, uid in targets(plan)}
    for ch in spec["channels"]:
        if not isinstance(ch, dict) or ch.get("target") not in expected:
            raise ValueError("Unknown station in shared-air survey")
        unit, identity = expected[ch["target"]]
        if (
            air_log.UNITS.get(ch.get("unit"), (None, None))[1] != unit
            or ch.get("station_id") != identity
        ):
            raise ValueError("Incompatible unit or station identity at " + ch["target"])
    if "filter_state" not in spec and any(
        "loaded_pa" in s
        for unit in plan["units"].values()
        for s in unit["sides"].values()
    ):
        raise ValueError("Identify clean or loaded filter state for this survey")
    state = spec.get("filter_state", "clean")
    screen = Balance(plan, curves, state)
    service = {"rooms": {k: {"air": r} for k, r in plan["rooms"].items()}}
    summary = air_log.reduce_log(record, spec, service=service, observer=screen.sample)
    missing, pending = coverage(expected, spec, summary)
    pending.extend("Outside fan curve " + name for name in screen.out_of_range)
    flags = {name: r for name, r in screen.results.items() if r["outside"]}
    traverse = summary["simultaneous"]["cooling"]
    for k, room in plan["rooms"].items():
        stats = traverse.get(k)
        if len(room["traverse"]) != 12 or not stats or stats["incomplete"]:
            pending.append("Cooling traverse " + k)
        if stats and stats["below_limit"]:
            flags[k + "/cooling_distribution"] = stats

    if any(r["samples"] != summary["timestamps"] for r in screen.results.values()):
        pending.append("Incomplete simultaneous balance")
    return dict(
        status="fail" if flags else "pending" if pending else "within_screen",
        failures=flags,
        missing=missing,
        pending=pending,
        checks=screen.results,
        outside_fan_curves=screen.out_of_range,
        filter_state=state,
        log=summary,
    )


def run(issued, manifest_sha256, out, *, record=None, mapping=None):
    root = Path(issued).resolve()
    output = Path(out).resolve()
    if (
        not workspace.intake_output(output)
        or output.exists()
        or output.is_relative_to(root)
        or (record is None) != (mapping is None)
    ):
        raise ValueError(
            "Use a fresh project review outside the issue. Provide both record and mapping or neither."
        )
    transmittal.verify(root, manifest_sha256)
    path = root / bank_field.FILE
    issue = json.loads((root / "issue.json").read_bytes())
    if "AirTest" not in issue["sha256"] or not path.is_file():
        raise ValueError("Select a sealed shared issue with its air-test.json")
    fingerprint = digest(path)
    plan = json.loads(path.read_bytes())
    if (
        plan["schema"] != bank_field.SCHEMA
        or plan["measured"] is not False
        or plan["criteria"] != field.CRITERIA
        or fingerprint != issue["sha256"]["AirTest"]
        or plan["basis"]
        != {
            k: issue["sha256"][k]
            for k in ("Model", "Brief", "Revit", "Readback", "Duties")
        }
        or bank_field.summary(plan) != issue["measurement_plan"]
    ):
        raise ValueError("Changed shared-air evidence or project criteria")
    details = dict(
        status="pending",
        pending=["Original instrument log and completed channel map required"],
        failures={},
        missing=[key for key, _, _ in targets(plan)],
    )
    if record is not None:
        paths = [Path(p).resolve() for p in (record, mapping)]
        if not all(workspace.allowed(p) and p.is_file() for p in paths):
            raise ValueError("Supply the original CSV and project channel map")
        hashes = list(map(digest, paths))
        curves = fan_limits(
            plan,
            json.loads((root / "inputs/brief.json").read_bytes()),
            json.loads((root / "performance.json").read_bytes()),
        )
        details = review(
            plan, fingerprint, paths[0], air_log.read_map(paths[1]), curves
        )
        details["fan_limits"] = curves
        if hashes != list(map(digest, paths)):
            raise ValueError("Changed log or map during calculation")
        details.update(record_sha256=hashes[0], map_sha256=hashes[1])
    transmittal.verify(root, manifest_sha256)
    details.update(
        manifest_sha256=manifest_sha256,
        template_sha256=fingerprint,
        measurement_plan=bank_field.summary(plan),
        construction_approved=False,
        field_verified=False,
        scope="Numerical screen at one filter condition only. The outdoor share assumes complete mixing. Confirm calibration, instrument position, leakage, weather and actual operating conditions independently.",
    )
    output.mkdir(parents=True, exist_ok=False)
    if record is None:
        save(output / "channel-map.json", channel_map(plan, fingerprint))
    save(output / "review.json", details)
    return {
        k: v
        for k, v in details.items()
        if k not in ("checks", "log", "failures", "missing", "fan_limits")
    } | dict(
        failed_checks=len(details["failures"]),
        unmapped=len(details.get("missing", [])),
        out=str(output),
    )
