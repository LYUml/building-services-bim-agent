"""Apply a terminal change to an authenticated project source, never to its readback."""

from collections import defaultdict
from copy import deepcopy
from fractions import Fraction
import math
from pathlib import Path
import re

from bsa import workspace
from bsa.module_contract import read_json
from . import (
    air_circuit,
    ceiling_reserve,
    design_fields,
    issue_audit,
    return_balance,
    routed_levels,
    routed_motion,
    service_topology,
    wenta,
)
from bsa.issue_files import digest


def _check_terminal_order(order):
    design_fields.fields(
        order,
        "schema previous_sha256 source terminals preserve_room_balance",
        "fixed_joints fixed_returns ceiling_reserves max_drop_m",
    )
    if (
        order["schema"] != "bsa.routed-air-change/1"
        or not isinstance(order["source"], str)
        or not order["source"].strip()
        or order["preserve_room_balance"] is not True
        or not isinstance(order["terminals"], dict)
        or not (order["terminals"] or order.get("ceiling_reserves"))
        or (
            "ceiling_reserves" in order
            and not isinstance(order["ceiling_reserves"], dict)
        )
    ):
        raise ValueError(
            "Specify the reason, changed terminals or ceiling reserves and preservation of room balance"
        )


def bind(folder, out, ifc_sha256, order):
    """The receipt hash must have been retained outside the prior issue."""
    from . import room_reselection

    if order.get("schema") == room_reselection.CHANGE:
        room_reselection.check_order(order)
    else:
        _check_terminal_order(order)
    return sealed(folder, out, order["previous_sha256"], ifc_sha256)


def sealed(folder, out, receipt_sha256, ifc_sha256=None):
    """Bind the issued source, model and separate review without a design change."""
    folder = Path(folder).resolve()
    if not workspace.allowed(folder) or out.is_relative_to(folder):
        raise ValueError("Use a separate project directory for the revised issue")

    def check(name, expected):
        p = folder / name
        if (
            not p.resolve().is_relative_to(folder)
            or not p.is_file()
            or digest(p) != expected
        ):
            raise ValueError("Missing or changed previous " + name)
        return p

    issue = read_json(check("routed-issue.json", receipt_sha256))
    if ifc_sha256 is None:
        ifc_sha256 = issue["ifc_sha256"]
    if (
        issue["schema"] != "bsa.routed-air-issue/1"
        or issue["status"] != "issued_for_review"
        or issue["ifc_sha256"] != ifc_sha256
        or not issue["drawings"]
    ):
        raise ValueError("Expected a routed issue of this IFC")
    design = read_json(check("design.json", issue["design_sha256"]))
    plan = read_json(check("plan.json", issue["plan_sha256"]))
    if (
        design["ifc_sha256"] != ifc_sha256
        or plan["ifc_sha256"] != ifc_sha256
        or plan["design_sha256"] != issue["design_sha256"]
    ):
        raise ValueError("Different prior model or design")
    if "revision" in issue:
        check("change.json", issue["revision"]["order_sha256"])
        check("revision.json", issue["revision"]["comparison_sha256"])
    if "room_layout" in plan or "layout_sha256" in issue:
        study = plan["room_layout"]
        if (
            issue["layout_sha256"] != study["brief_sha256"]
            or read_json(check("layout.json", issue["layout_sha256"])) != study["brief"]
        ):
            raise ValueError("Changed room layout brief")
    yearly = "simulation" in plan.get("room_layout", {}).get("brief", {})
    if yearly != ("annual" in issue) or yearly != issue.get("report", {}).get(
        "annual_simulation", False
    ):
        raise ValueError("Missing annual scope")
    if yearly:
        from . import routed_annual

        routed_annual.sealed(folder, issue["annual"], plan)
    if "report" in issue:
        report = "Air performance.pdf"
        if (folder / "transmittal.json").is_file():
            ref = folder / "transmittal.json"
            if ref.resolve() != ref or ref.stat().st_nlink != 1:
                raise ValueError("Unexpected routed manifest location")
            manifest = read_json(ref)
            if (
                manifest.get("system") != "routed"
                or manifest.get("report") != "Performance.pdf"
                or (folder / report).exists()
            ):
                raise ValueError("Ambiguous routed report")
            report = "Performance.pdf"
        check(report, issue["report"]["sha256"])
    if "measurement_plan" in issue:
        check("air-test.json", issue["measurement_plan"]["sha256"])
    for sheet, row in issue["drawings"].items():
        if not re.fullmatch(r"M-[0-9]+", sheet):
            raise ValueError("Unknown prior drawing " + sheet)
        check(sheet + "/Drawing.dwg", row["dwg_sha256"])
        check(sheet + "/Drawing.pdf", row["pdf_sha256"])
    if issue_audit.certificate(folder) != issue["native_review"]:
        raise ValueError("Changed previous native review")
    return design, plan, read_json(folder / "reopened.json")


def amend(
    source, plan, requests, *, fixed_joints=(), fixed_returns=(), ceiling_reserves=None
):
    """Keep the signed air surplus at each unit/room boundary unchanged."""
    updated = deepcopy(source)
    if ceiling_reserves is not None:
        if not isinstance(ceiling_reserves, dict) or not ceiling_reserves:
            raise ValueError("Expected room-specific ceiling instructions")
        prior = updated.setdefault("ceiling_reserves", {})
        for room, record in ceiling_reserves.items():
            if (
                room not in updated["rooms"]
                or prior.get(room, ceiling_reserve.surveyed(plan).get(room)) == record
            ):
                raise ValueError("Unknown room or unchanged ceiling reserve " + room)
            prior[room] = deepcopy(record)
    nodes = updated["nodes"]
    branches = service_topology.terminal_branches(plan)
    delta = defaultdict(Fraction)
    returns = defaultdict(list)
    manual = set()
    automatic = {}

    def group(mark):
        run = plan["ducts"][branches[mark]]
        return updated["circuits"][run["circuit"]]["unit"], nodes[mark]["room"]

    for mark, branch in branches.items():
        if plan["ducts"][branch]["system"] == "E":
            key = plan["ducts"][branch]["circuit"]
            if branch not in updated["circuits"][key]["ducts"]:
                raise ValueError("Return branch outside the prior source at " + mark)
            returns[group(mark)].append(mark)
    available = {m for members in returns.values() for m in members}
    if (
        not isinstance(fixed_returns, (list, tuple))
        or any(not isinstance(m, str) or m not in available for m in fixed_returns)
        or len(set(fixed_returns)) != len(fixed_returns)
    ):
        raise ValueError("Expected unique fixed return terminals")
    for mark, changes in requests.items():
        if mark not in branches:
            raise ValueError("Unknown terminal " + mark)
        design_fields.fields(changes, "", "xyz duty_m3h")
        node = nodes[mark]
        run = plan["ducts"][branches[mark]]
        if "xyz" in changes:
            xyz = design_fields.vector(changes["xyz"])
            offset = [a - b for a, b in zip(xyz, node["xyz"], strict=True)]

            def move(p):
                return [v + d for v, d in zip(p, offset, strict=True)]

            node["label"] = move(node["label"])
            node["xyz"] = list(xyz)
            link = updated["circuits"][run["circuit"]]["ducts"][branches[mark]]
            face = "start" if link["a"] == mark else "end"
            if face in link:
                link[face] = move(link[face])
        if "duty_m3h" in changes:
            if run["system"] not in ("S", "E"):
                raise ValueError(
                    "Replan extract and outdoor air together in the full design"
                )
            q = wenta.number(changes["duty_m3h"], mark + " duty", positive=True)
            sign = 1 if run["system"] == "S" else -1
            if mark in fixed_returns:
                raise ValueError("Cannot revise fixed return duty " + mark)
            delta[group(mark)] += sign * (
                return_balance.volume(q) - return_balance.volume(node["duty_m3h"])
            )
            node["duty_m3h"] = q
            manual.add(mark)
        if node == source["nodes"][mark]:
            raise ValueError("Unchanged terminal " + mark)
    for (unit, room), diff in sorted(delta.items()):
        if diff == 0:
            continue
        candidates = set(returns[unit, room]).difference(manual, fixed_returns)
        changes = return_balance.allocate(nodes, candidates, diff, f"{unit} in {room}")
        for mark, change in changes.items():
            nodes[mark]["duty_m3h"] = change["after_m3h"]
            automatic[mark] = dict(unit=unit, room=room, **change)
    for mark in manual.union(automatic):
        if "loss_curve" in nodes[mark]:
            nodes[mark]["loss_pa"] = air_circuit.end_loss(mark, nodes[mark])
    targets = {k: v["xyz"] for k, v in requests.items() if "xyz" in v}
    routed_motion.move_joints(updated, plan, targets, fixed_joints)
    return updated, automatic


def compare(previous, plan, receipt, order, automatic):
    """Record the actual changes after both native checks, including shared trunks."""
    if previous[1].get("services") != plan.get("services"):
        raise ValueError(
            "Air-only revision would change the pipe layout. Review the new service design separately."
        )
    _, old, observed = previous
    dropped = routed_levels.verify(old, plan, observed, receipt, order)
    joints = routed_motion.observed(
        old, plan, observed, receipt, order, dropped=dropped
    )
    affected = {
        plan["ducts"][branch]["circuit"]
        for tag, branch in service_topology.terminal_branches(plan).items()
        if tag in order["terminals"] or tag in automatic or tag in dropped
    }
    for item in plan.get("lowering", {}).values():
        affected.update(item["circuits"])
    ceilings = {}
    prescribed = order.get("ceiling_reserves", {})
    implied = ceiling_reserve.surveyed(old)
    if implied != ceiling_reserve.surveyed(plan):
        raise ValueError("Surveyed ceiling evidence changed")
    requested = implied | previous[0].get("ceiling_reserves", {}) | prescribed
    if plan.get("ceiling_reserves", {}).keys() != requested.keys():
        raise ValueError("Ceiling scope changed")
    for room, instruction in requested.items():
        row = plan["ceiling_reserves"][room]
        if any(row.get(k) != v for k, v in instruction.items()):
            raise ValueError("Different ceiling reserve at " + room)
        if room in prescribed:
            earlier = old.get("ceiling_reserves", {}).get(room)
            ceilings[room] = dict(before=earlier, after=row)
            for record in (earlier, row):
                if record:
                    affected.update(
                        plan["ducts"][m]["circuit"]
                        for m in record["checked"]
                        if m in plan["ducts"]
                    )
    changes = {}
    if old.get("fans", {}).keys() != plan.get("fans", {}).keys():
        raise ValueError("Changed fan inventory")
    for tag, fan in plan.get("fans", {}).items():
        before = old["fans"][tag]
        if before != fan:
            if not affected.intersection(fan["circuits"]):
                raise ValueError("Unexpected fan change on " + tag)
            affected.update(fan["circuits"])
            changes[tag] = {
                key: {
                    k: r[k]
                    for k in ("selected", "q_m3h", "clean", "loaded", "spare_pa")
                }
                for key, r in (("before", before), ("after", fan))
            }
    responses = {}
    for tag, row in plan.get("filter_response", {}).items():
        original = old.get("filter_response", {}).get(tag)
        if original is None:
            # Earlier receipts can predate the unchanged-speed calculation.
            continue
        a = original.get("unchanged_speed", {}).get("terminal_m3h", {})
        b = row.get("unchanged_speed", {}).get("terminal_m3h", {})
        first = original["reset"]["terminal_m3h"]
        second = row["reset"]["terminal_m3h"]
        if (
            all(
                original.get(k) == row.get(k)
                for k in (
                    "status",
                    "boundary",
                    "reason",
                    "bounds",
                    "limited_by",
                    "input_over_limit",
                )
            )
            and a.keys() == b.keys()
            and all(abs(a[k] - b[k]) <= 1e-5 for k in a)
            and first.keys() == second.keys()
            and all(abs(first[k] - second[k]) <= 1e-5 for k in first)
        ):
            continue
        if not affected.intersection(plan["fans"][tag]["circuits"]):
            raise ValueError("Unexpected filter response change on " + tag)
        responses[tag] = {
            step: dict(
                status=mode["status"],
                worst=mode.get("worst"),
                terminal_m3h=mode.get("unchanged_speed", {}).get("terminal_m3h"),
                minimum_fraction=min(mode.get("retained", {}).values(), default=None),
            )
            for step, mode in (("before", original), ("after", row))
        }
    runs, terminals, pressure = {}, {}, {}
    end_losses = {}
    for key, record in plan["pressure"].items():
        earlier = old["pressure"][key]
        if record != earlier:
            if key not in affected:
                raise ValueError("Unexpected pressure change on " + key)

            def result(r):
                return {
                    field: r["final"][field]
                    for field in ("critical", "required_pa", "q_m3h", "balance_pa")
                }

            pressure[key] = dict(before=result(earlier), after=result(record))

    def duct(item):
        return dict(diameter_mm=item["mm"], flow_m3h=item["q"], length_m=item["m"])

    for mark, r in plan["ducts"].items():
        a, b = (duct(cap["items"][mark]) for cap in (observed, receipt))
        if old["ducts"][mark] != r:
            if r["circuit"] not in affected:
                raise ValueError("Unexpected circuit change on " + mark)
            runs[mark] = dict(circuit=r["circuit"], before=a, after=b)
        elif any(
            abs(a[k] - b[k]) > tol
            for k, tol in (
                ("diameter_mm", 0.01),
                ("flow_m3h", 0.01),
                ("length_m", 1e-5),
            )
        ):
            raise ValueError("Unexpected native branch change on " + mark)
    for tag in service_topology.terminal_branches(plan):
        a, b = (cap["items"][tag] for cap in (observed, receipt))
        if abs(a["airflow"] - b["airflow"]) > 0.01:
            node = plan["nodes"][tag]
            end_losses[tag] = dict(
                before_pa=old["nodes"][tag]["loss_pa"],
                after_pa=node["loss_pa"],
                basis=node.get("loss_curve", {}).get("basis", "fixed_allowance"),
            )
        if tag in order["terminals"] or tag in automatic or tag in dropped:
            terminals[tag] = {
                key: dict(
                    xyz=item["xyz"],
                    flow_m3h=item["airflow"],
                    display=item["displayed_flow"]["text"],
                )
                for key, item in (("before", a), ("after", b))
            }
        elif (
            math.dist(a["xyz"], b["xyz"]) > 1e-5
            or abs(a["airflow"] - b["airflow"]) > 0.01
            or a["displayed_flow"]["text"] != b["displayed_flow"]["text"]
        ):
            raise ValueError("Unexpected native terminal change on " + tag)
    return dict(
        previous_sha256=order["previous_sha256"],
        source=order["source"],
        requested=order["terminals"],
        **(dict(lowering=plan["lowering"]) if dropped else {}),
        **(dict(ceiling_changes=ceilings) if ceilings else {}),
        automatic_returns=automatic,
        fixed_joints=order.get("fixed_joints", []),
        fixed_returns=order.get("fixed_returns", []),
        moved_joints=joints,
        terminals=terminals,
        return_method="bounded_proportional",
        end_losses=end_losses,
        affected_circuits=sorted(affected),
        **(dict(fan_changes=changes) if "fans" in plan else {}),
        **(dict(filter_changes=responses) if responses else {}),
        **(
            dict(
                plant_checks=dict(
                    before=old["pipe_checks"],
                    after=plan["pipe_checks"],
                    geometry_preserved=True,
                )
            )
            if "services" in plan
            else {}
        ),
        pressure=pressure,
        ducts=runs,
        unchanged_terminals=len(service_topology.terminal_branches(plan)) - len(terminals),
        untouched_circuits=sorted(plan["pressure"].keys() - affected),
        scope="Changed air duties and positions, duct sizing and calculated pressure. Confirm real fan duty, acoustics, transfer and outdoor air separately.",
    )
