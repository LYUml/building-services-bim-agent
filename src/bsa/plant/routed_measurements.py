"""Cooling traverse and simultaneous balance records for issued air trees."""

import hashlib
import json
import math
from pathlib import Path

import shapely as sh

from bsa import workspace
from bsa.module_contract import read_json
from bsa.split_system import air_log, field
from . import bank_measurements, routed_revision
from bsa.issue_files import digest, save

FILE = "air-test.json"
SCHEMA = "bsa.routed-measurements/1"


def stations(plan, receipt, proof):
    """Derive identities from the native review and duties from the issued paths."""
    if "room_layout" not in plan:
        raise ValueError("Select a routed room layout with independent room balances")
    rooms = {}
    for level in plan["levels"]:
        for room in level["boundaries"]:
            key = room["key"]
            area = sh.Polygon(room["ring"])
            points = field.traverse(dict(wkt=area.wkt))
            if room["h"] <= 1.1 or len({tuple(p["xyz_m"]) for p in points}) != len(
                points
            ):
                points = []
            rooms[key] = dict(
                id=proof["enclosures"][key]["id"],
                floor_m=level["z"],
                traverse=points,
                supply=[],
                extract=[],
            )
    ends = {}
    circuits = {}
    items = receipt["items"]
    for name, solution in plan["pressure"].items():
        row = solution["final"]
        unit = row["root"]
        ports = items[unit]["ports"]
        members = []
        for mark, path in row["paths"].items():
            obj = items[mark]
            node = plan["nodes"][mark]
            side = plan["ducts"][path[-1]]["system"]
            flow = node["duty_m3h"]
            if (
                mark in ends
                or not flow > 0
                or not obj["uid"]
                or abs(obj["ports"][0]["flow"] - flow) > 0.01
            ):
                raise ValueError("Check reopened air test target " + mark)
            room = node.get("room")
            if node["kind"] == "terminal":
                rooms[room]["supply" if side == "S" else "extract"].append(mark)
            elif node["kind"] != "hood":
                raise ValueError("Unsupported test station at " + mark)
            ends[mark] = dict(
                room=room,
                system=side,
                circuit=name,
                uid=obj["uid"],
                xyz_m=obj["xyz"],
                target_lps=flow / 3.6,
            )
            members.append(mark)
        q = math.fsum(ends[k]["target_lps"] for k in members)
        if abs(3.6 * q - row["q_m3h"]) > 0.01:
            raise ValueError("Station duty mismatch " + name)
        branches = {v[0] for v in row["paths"].values()}
        connections = [p for p in ports if set(p["owners"]) & branches]
        if len(connections) != len(branches) or any(
            not p["connected"] for p in connections
        ):
            raise ValueError("Reopened air branches " + name)
        circuits[name] = dict(
            unit=unit,
            system=side,
            uid=items[unit]["uid"],
            target_lps=q,
            ends=members,
            ports=[p["xyz"] for p in connections],
        )
    fans = {
        k: dict(
            unit=f["unit"],
            uid=items[f["unit"]]["uid"],
            circuits=f["circuits"],
            clean_pa=f["clean"]["pressure_pa"],
            loaded_pa=f["loaded"]["pressure_pa"],
            clean_speed=f["clean"]["speed_ratio"],
            loaded_speed=f["loaded"]["speed_ratio"],
        )
        for k, f in plan.get("fans", {}).items()
    }
    if set(ends) != {
        k for k, v in plan["nodes"].items() if v["kind"] in ("hood", "terminal")
    }:
        raise ValueError("Incomplete routed measurements")
    for key, room in rooms.items():
        supply, extract = [
            sum(ends[k]["target_lps"] for k in room[side])
            for side in ("supply", "extract")
        ]
        if supply <= 0 or not math.isclose(supply, extract, abs_tol=0.001):
            raise ValueError("Review the individual room balance at " + key)
        room["target_lps"] = supply
    return dict(
        schema=SCHEMA,
        basis=dict(
            ifc=plan["ifc_sha256"],
            design=plan["design_sha256"],
            model=proof["sha256"],
            review=proof["review_sha256"],
        ),
        conditions="Steady cooling at the clean or reset loaded operating point. Survey XY in metres. Traverse heights above finished floor. Confirm access, calibration and fan test planes before reading.",
        criteria=dict(field.CRITERIA, total_rise_tolerance_pa=5.0),
        measured=False,
        rooms=rooms,
        ends=ends,
        circuits=circuits,
        fans=fans,
    )


def summary(z):
    return dict(
        rooms=len(z["rooms"]),
        ends=len(z["ends"]),
        hoods=sum(e["system"] in ("OA", "EA") for e in z["ends"].values()),
        circuits=len(z["circuits"]),
        fans=len(z["fans"]),
        points=sum(len(r["traverse"]) for r in z["rooms"].values()),
        unsampled=sorted(k for k, r in z["rooms"].items() if len(r["traverse"]) != 12),
        measured=False,
    )


def targets(z):
    for k, r in z["ends"].items():
        yield f"end/{k}/flow_lps", "L/s", r["uid"]
    for k, r in z["circuits"].items():
        yield f"unit/{k}/flow_lps", "L/s", r["uid"] + "/" + k
    for k, r in z["fans"].items():
        yield f"fan/{k}/total_pa", "Pa", r["uid"] + "/" + k
    for k, r in z["rooms"].items():
        yield f"{k}/control_c", "degC", str(r["id"])
        for i in range(1, len(r["traverse"]) + 1):
            for field_name, unit in (("temperature_c", "degC"), ("speed_ms", "m/s")):
                yield f"{k}/{i}/{field_name}", unit, f"{r['id']}/{i}"


def channel_map(z, pin):
    return dict(
        schema=air_log.FORMAT,
        receipt_sha256=pin,
        time_column="timestamp",
        interval_s=None,
        tolerance_s=None,
        evidence=None,
        source=None,
        conditions_confirmed=False,
        filter_state=None,
        instruments=None,
        calibration_due=None,
        stations_sha256=fingerprint(z),
        channels=[
            dict(target=k, column=k, unit=u, station_id=uid) for k, u, uid in targets(z)
        ],
    )


def fingerprint(z):
    return hashlib.sha256(
        json.dumps(z, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class Balance(bank_measurements.Residuals):
    def __init__(self, plan, state):
        super().__init__()
        self.plan, self.state = plan, state

    def sample(self, stamp, row):
        z = self.plan
        c = z["criteria"]

        def flow(key, target):
            if key not in row:
                return None
            self.check(stamp, key, row[key], target, c["flow_tolerance"] * target)
            return row[key]

        def total(marks):
            keys = [f"end/{k}/flow_lps" for k in marks]
            if all(k in row for k in keys):
                return math.fsum(row[k] for k in keys)

        def residual(name, left, right, target):
            if left is not None and right is not None:
                self.check(
                    stamp, name, left - right, 0, c["imbalance_fraction"] * target
                )

        for key, r in z["ends"].items():
            flow(f"end/{key}/flow_lps", r["target_lps"])
        for key, r in z["circuits"].items():
            q = r["target_lps"]
            observed = flow(f"unit/{key}/flow_lps", q)
            residual(f"tree/{key}", observed, total(r["ends"]), q)
        for key, r in z["rooms"].items():
            residual(
                f"room/{key}", total(r["supply"]), total(r["extract"]), r["target_lps"]
            )
        for key, r in z["fans"].items():
            sensor = f"fan/{key}/total_pa"
            if sensor in row:
                if row[sensor] < 0:
                    raise ValueError("Negative measured fan rise " + key)
                self.check(
                    stamp,
                    sensor,
                    row[sensor],
                    r[self.state + "_pa"],
                    c["total_rise_tolerance_pa"],
                )
            if len(r["circuits"]) == 2:
                a, b = r["circuits"]
                left, right = [z["circuits"][k] for k in (a, b)]
                residual(
                    f"fan/{key}/ends",
                    total(left["ends"]),
                    total(right["ends"]),
                    left["target_lps"],
                )
                residual(
                    f"fan/{key}/ports",
                    row.get(f"unit/{a}/flow_lps"),
                    row.get(f"unit/{b}/flow_lps"),
                    left["target_lps"],
                )


def review(z, pin, path, spec):
    if spec.get("receipt_sha256") != pin or spec.get("stations_sha256") != fingerprint(
        z
    ):
        raise ValueError("Channel map does not match the issued measurement plan")
    expected = {k: (u, uid) for k, u, uid in targets(z)}
    for ch in spec["channels"]:
        if not isinstance(ch, dict) or ch.get("target") not in expected:
            raise ValueError("Unknown routed station")
        key = ch["target"]
        unit, uid = expected[key]
        if (
            air_log.UNITS.get(ch.get("unit"), (None, None))[1] != unit
            or ch.get("station_id") != uid
        ):
            raise ValueError("Wrong station or quantity " + key)
    state = spec.get("filter_state")
    if state not in ("clean", "loaded") or state == "loaded" and not z["fans"]:
        raise ValueError("Specify clean or modelled loaded filters at reset speed")
    if (
        spec.get("evidence") not in ("instrument_export", "synthetic")
        or not isinstance(spec.get("source"), str)
        or not spec["source"].strip()
    ):
        raise ValueError(
            "Declare synthetic or instrument_export evidence and its source"
        )
    checks = Balance(z, state)
    series = air_log.reduce_log(path, spec, service=z, observer=checks.sample)
    missing, pending = bank_measurements.coverage(expected, spec, series)
    flags = {k: r for k, r in checks.results.items() if r["outside"]}
    for key, room in z["rooms"].items():
        t = series["simultaneous"]["cooling"].get(key)
        if len(room["traverse"]) != 12 or not t or t["incomplete"]:
            pending.append("Cooling traverse " + key)
        if t and t["below_limit"]:
            flags["room/" + key + "/distribution"] = t
    if set(z["circuits"]) != {
        name for fan in z["fans"].values() for name in fan["circuits"]
    }:
        pending.append("Unassigned fan pressure stations")
    if any(q["samples"] != series["timestamps"] for q in checks.results.values()):
        pending.append("Incomplete simultaneous readings")
    numerical = "fail" if flags else "pending" if pending else "within_screen"
    if spec["evidence"] == "synthetic":
        pending.append("Synthetic inputs. Supply field observations.")
    return dict(
        status="fail" if flags else "pending" if pending else "within_screen",
        numerical=numerical,
        filter_state=state,
        source=spec["source"],
        evidence=spec["evidence"],
        checks=checks.results,
        missing=missing,
        pending=pending,
        failures=flags,
        log=series,
    )


def run(issued, receipt_sha256, out, *, record=None, mapping=None):
    root = Path(issued).resolve()
    output = Path(out).resolve()
    if (
        not workspace.intake_output(output)
        or output.exists()
        or output.is_relative_to(root)
        or (record is None) != (mapping is None)
    ):
        raise ValueError(
            "Use a fresh output outside the issue with both measurement files or neither"
        )

    def recover():
        _, plan, observed = routed_revision.sealed(root, output, receipt_sha256)
        issue = read_json(root / "routed-issue.json")
        z = stations(plan, observed, issue["native_review"])
        if "measurement_plan" in issue and (
            read_json(root / FILE) != z
            or issue["measurement_plan"] != dict(summary(z), sha256=digest(root / FILE))
        ):
            raise ValueError("Changed measurement targets")
        if digest(root / "routed-issue.json") != receipt_sha256:
            raise ValueError("Changed issue")
        return z

    z = recover()
    result = dict(
        status="pending",
        missing=[k for k, _, _ in targets(z)],
        failures={},
        pending=[
            "Complete the channel map and provide an instrument export",
            *["Cooling traverse " + k for k in summary(z)["unsampled"]],
        ],
    )
    if record is not None:
        paths = [Path(q).resolve() for q in (record, mapping)]
        if not all(q.is_file() and workspace.allowed(q) for q in paths):
            raise ValueError("Use a project CSV and channel map")
        pins = list(map(digest, paths))
        result = review(z, receipt_sha256, paths[0], air_log.read_map(paths[1]))
        if pins != list(map(digest, paths)):
            raise ValueError("Changed source log or map")
        result.update(record_sha256=pins[0], mapping_sha256=pins[1])
    if recover() != z:
        raise ValueError("Changed routed issue")
    result.update(
        receipt_sha256=receipt_sha256,
        measurement_plan=summary(z),
        stations_sha256=fingerprint(z),
        field_verified=False,
        construction_approved=False,
        scope="Single cooling test. Verify access, calibration, quantities and test conditions independently. A numerical screen cannot confirm installation or annual performance.",
    )
    output.mkdir(parents=True, exist_ok=False)
    if record is None:
        save(output / FILE, z)
        save(output / "channel-map.json", channel_map(z, receipt_sha256))
    save(output / "review.json", result)
    return {
        k: v
        for k, v in result.items()
        if k not in ("log", "checks", "missing", "failures")
    } | dict(
        out=str(output),
        failed_checks=len(result["failures"]),
        unmapped=len(result["missing"]),
    )
