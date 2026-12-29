"""Source-bound design review of a reopened native supply-air distribution system."""
from collections import Counter
import json
import math
from pathlib import Path

from . import workspace
from .air_checks import duty_findings, finding, finite, status
from .air_design_paths import PhysicalNetwork
from .air_design_placement import placement, service_gap
from .delivery import pointer, relative_file
from .source_refs import file_hash


def read(path):
    def reject(value):
        raise ValueError("Nonfinite JSON value: " + value)
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), parse_constant=reject)


def sourced(root, reference):
    path = relative_file(root, reference["file"])
    if file_hash(path) != reference["sha256"]:
        raise ValueError("Changed design source: " + reference["file"])
    return pointer(read(path), reference["pointer"])


def service_rule(root, reference):
    if not reference:
        return None
    root = Path(root).resolve()
    declared = reference.get("file")
    if not isinstance(declared,str) or Path(declared).is_absolute() or not (root/declared).resolve().is_relative_to(root):
        raise ValueError("Select a project-relative service requirement")
    if not (root/declared).is_file():
        return None
    try:
        rule = sourced(root, reference)
    except (KeyError,IndexError):
        return None
    if not isinstance(rule,dict) or not all(rule.get(k) for k in ("minimum_mm","basis","locator")):
        return None
    if rule.get("kind") != "vertical_below_housing_mm" or not finite(rule["minimum_mm"]) or rule["minimum_mm"] <= 0:
        raise ValueError("Expected a supported positive vertical service dimension")
    return rule


def brief_inputs(path):
    brief = read(path)
    if brief.get("schema") != "bsa.air-design-brief/1" or not brief.get("scope"):
        raise ValueError("A scoped bsa.air-design-brief/1 is required")
    duties = sourced(path.parent, brief["duty_source"])
    rooms = brief["rooms"]
    if not rooms or set(rooms) != set(duties):
        raise ValueError("Every room of the source schedule must have one design binding")
    terminals = []
    for number, row in rooms.items():
        marks = row["terminals"]
        if (not isinstance(marks,list) or not marks or len(marks) != len(duties[number])
                or any(not isinstance(m,str) or not m.strip() for m in marks)
                or not all(q is None or (finite(q) and q >= 0) for q in duties[number])):
            raise ValueError("Each design flow requires one named terminal in source order")
        terminals.extend(marks)
        if not isinstance(row.get("passages"),list) or row["supply"].get("toward") not in ("network","equipment"):
            raise ValueError("Declare equipment passages and the traced side of the supply port")
        if not isinstance(row.get("equipment"),list) or not row["equipment"]:
            raise ValueError("Identify the equipment requiring the project service check")
    if len(set(terminals)) != len(terminals):
        raise ValueError("A terminal mark is assigned more than once")
    if not finite(brief["flow_tolerance_l_s"]) or brief["flow_tolerance_l_s"] < 0:
        raise ValueError("Finite nonnegative project flow tolerance required")
    if not isinstance(brief.get("complete_supply_coverage"),bool):
        raise ValueError("Declare whether the named supplies cover all their downstream terminals")
    if "require_pressure" in brief and not isinstance(brief["require_pressure"],bool):
        raise ValueError("Pressure acceptance must be declared as a boolean")
    rules = {mark:service_rule(path.parent,brief.get("service_by_equipment",{}).get(mark,brief.get("service_requirement")))
             for row in rooms.values() for mark in row["equipment"]}
    return brief, duties, rules


def read_case(root):
    root = Path(root).resolve()
    receipt = read(relative_file(root,"capture.json"))
    observed = relative_file(root,"reopened.json")
    if (receipt.get("schema") != "bsa.air-design-capture/1" or receipt.get("saved_closed_reopened") is not True
            or receipt.get("revit_exit_code") != 0 or file_hash(observed) != receipt["observed_sha256"]):
        raise ValueError("A completed native reopen receipt matching this observation is required")
    for key in ("model","link"):
        if file_hash(relative_file(root,receipt[key])) != receipt[key+"_sha256"]:
            raise ValueError("The selected saved "+key+" differs from the native observation")
    data = read(observed)
    if (data.get("schema") != "bsa.air-design-observation/1" or data.get("action") != "inspect"
            or data.get("model_modified") is not False or any(data.get(k) != receipt[k] for k in
            ("model_sha256","link_sha256","application"))):
        raise ValueError("Expected an unmodified native inspection of the selected RVT and link")
    return data, receipt


def evaluate(brief, duties, rules, data):
    arch = data["architecture"]
    network = PhysicalNetwork(data["elements"], brief["rooms"].values())
    checks, all_reached, stations, assigned = [], set(), {}, {}
    supply_paths, discharge_targets = {}, {}
    for number, binding in brief["rooms"].items():
        p = binding["discharge"]
        discharge_targets.setdefault((p["mark"],p["port"]),[]).extend(duties[number])
    identities = {}
    for number, binding in brief["rooms"].items():
        marks = binding["terminals"]
        supply = binding["supply"]
        start = network.interface(supply)
        source_key = (start,supply["toward"])
        if source_key not in supply_paths:
            supply_paths[source_key] = network.downstream(supply)
        graph, reached = supply_paths[source_key]
        all_reached.update(reached)
        declared = assigned.setdefault(source_key, set())
        declared.update(marks)
        discharge = network.interface(binding["discharge"])
        flow = network.ports[discharge]["flow_l_s"] if discharge else None
        measured = {}
        rooms = [r for r in arch["rooms"] if r["number"] == number and
                 ("room_uid" not in binding or r["uid"] == binding["room_uid"])]
        rows = [finding("room_identity", "pass" if len(rooms)==1 else "pending" if rooms else "fail", [],
                        candidates=[r["uid"] for r in rooms])]
        rows.append(finding("design_interfaces", "pass" if start and discharge else "fail",
                            [supply["mark"],binding["discharge"]["mark"]], supply=supply,
                            discharge=binding["discharge"], observed_supply=network.port_ref(start) if start else None,
                            observed_discharge=network.port_ref(discharge) if discharge else None))
        for mark in [*binding["equipment"], *marks]:
            e = network.one(mark)
            rows.append(finding("element_identity", "pass" if e else "fail", [mark],
                                matches=[r["id"] for r in network.marks.get(mark,())]))
            if not e:
                continue
            identities[mark] = dict(id=e["id"], uid=e["uid"], category=e["category"])
            if mark in marks:
                measured[mark] = e.get("flow_l_s")
            if len(rooms) == 1:
                rows.extend(placement(rooms[0],e,arch))
                if mark in binding["equipment"]:
                    rows.append(service_gap(e,rooms[0],arch,data["elements"],rules[mark]))
        d = binding["discharge"]
        rows.extend(duty_findings(dict(zip(marks,duties[number])),measured,flow,brief["flow_tolerance_l_s"],
                                  discharge_targets=discharge_targets[d["mark"],d["port"]]))
        for mark in marks:
            result, route = network.trace(supply,mark,graph,reached)
            rows.append(result)
            if result["status"] == "pass" and discharge not in route:
                rows.append(finding("required_discharge", "fail", [supply["mark"],mark],
                                    required=binding["discharge"], reason="path_bypasses_design_discharge"))
            if route and discharge in route:
                stations[mark] = dict(supply=network.port_ref(start), discharge=network.port_ref(discharge),
                                      terminal=network.port_ref(route[-1]), design_l_s=duties[number][marks.index(mark)])
        checks.extend(dict(room=number, **row) for row in rows)
    if brief.get("complete_supply_coverage") is True:
        for source_key, marks in assigned.items():
            if source_key[0] is None:
                continue
            _,reached = supply_paths[source_key]
            ends = {k[0] for k in reached if network.owners[k[0]]["category"] == "OST_DuctTerminal"}
            extras = [network.owners[k] for k in sorted(ends) if network.owners[k].get("mark") not in marks]
            checks.append(finding("served_terminals", "fail" if extras else "pass", sorted(marks),
                                  undeclared=[dict(id=e["id"],uid=e["uid"],mark=e.get("mark")) for e in extras]))
            bad = [network.port_ref(k) for k in sorted(reached) if k in network.ports and k != source_key[0]
                   and (not network.ports[k]["peers"] or k in network.inconsistent)]
            unknown = [dict(**network.port_ref(k),reason=network.unknown[k]) for k in sorted(reached.keys() & network.unknown.keys())]
            checks.append(finding("downstream_ports", "fail" if bad else "pending" if unknown else "pass",
                                  sorted(marks), open_or_inconsistent=bad, unresolved=unknown))
    pressure_checks = [r for r in checks if r["check"] not in ("device_in_room","terminal_ceiling_host","service_gap")]
    return dict(status=status(checks), network_status=status(pressure_checks),
                counts=dict(Counter(r["status"] for r in checks)), findings=checks,
                components=identities, metrics=network.component_metrics(all_reached), stations=stations,
                scoped_networks=[dict(source=network.port_ref(key), toward=side, element_ids=sorted({k[0] for k in paths}))
                                 for (key,side),(_,paths) in supply_paths.items() if key is not None])


def pressure_result(case, root, brief_sha, data):
    """A total-pressure survey/calculation at common stations supersedes guessed loss coefficients."""
    root = Path(root).resolve()
    path = root / "pressure.json"
    pending = dict(status="pending", critical_drop_pa=None, critical_terminals=[])
    if not path.is_file():
        from .air_design_pressure import critical_sections
        return critical_sections(case,data)
    reference = read(relative_file(root,"pressure.json"))["study"]
    source = sourced(root, reference)
    if (source.get("schema") != "bsa.station-pressure-study/1" or source.get("model_sha256") != case["model_sha256"]
            or source.get("brief_sha256") != brief_sha or source.get("quantity") != "total_pressure_pa"
            or not all(isinstance(source.get(k),str) and source[k].strip() for k in ("method","datum","boundary_conditions"))):
        raise ValueError("The pressure study must match the native model, work order and common total-pressure basis")
    pressures = {}
    for row in source["stations"]:
        key = (row["uid"],row["port"])
        if key in pressures or not finite(row["pa"]) or not finite(row["flow_l_s"]) or not row.get("locator"):
            raise ValueError("Unique measured or calculated pressure stations, duties and locators required")
        pressures[key] = row
    drops, missing = {}, []
    for mark, bound in case["stations"].items():
        refs = [bound[k] for k in ("discharge","terminal")]
        start,end = (pressures.get((r["uid"],r["port"])) for r in refs)
        if start is None or end is None or any(abs(row["flow_l_s"]-ref["flow_l_s"]) > .01 for row,ref in zip((start,end),refs)):
            missing.append(mark)
        else:
            drops[mark] = start["pa"]-end["pa"]
    details = dict(study=reference, method=source["method"], datum=source["datum"],
                   boundary_conditions=source["boundary_conditions"], outlet_drops_pa=drops, missing_stations=missing,
                   scope="Total pressure from each declared discharge to each terminal neck at the observed duty.")
    if case["network_status"] != "pass" or missing or not drops:
        return dict(**pending, **details, reason="incomplete_or_infeasible_path")
    maximum = max(drops.values())
    return dict(status="pass", critical_drop_pa=maximum, critical_terminals=sorted(k for k,v in drops.items() if v == maximum),
                **details)


def compare_cases(cases):
    if len(cases) < 2:
        return None
    reason = None
    first = cases[0]
    for case in cases:
        if case["feasibility_status"] != "pass":
            reason = "every_compared_layout_must_pass_the_requested_feasibility_checks"
            break
        if case["link_sha256"] != first["link_sha256"] or set(case["stations"]) != set(first["stations"]):
            reason = "different_architecture_or_served_terminals"
            break
        for mark,bound in case["stations"].items():
            reference = first["stations"][mark]
            if any(math.dist(bound[k]["xyz_mm"], reference[k]["xyz_mm"]) > .5 or
                   bound[k]["port"] != reference[k]["port"] or bound[k]["mark"] != reference[k]["mark"] or
                   bound[k]["size_mm"] != reference[k]["size_mm"] or bound[k]["shape"] != reference[k]["shape"] or
                   not bound[k]["axis"] or not reference[k]["axis"] or math.dist(bound[k]["axis"],reference[k]["axis"]) > 1e-5 or
                   abs(bound[k]["flow_l_s"]-reference[k]["flow_l_s"]) > .01
                   for k in ("supply","discharge","terminal")):
                reason = "different_supply_or_terminal_boundary"
                break
    if reason:
        return dict(status="pending", reason=reason)
    comparable = all(c["pressure"]["status"] == "pass" for c in cases) and len({
        (c["pressure"]["method"],c["pressure"]["datum"],c["pressure"]["boundary_conditions"],
         tuple(sorted(c["pressure"].get("air",{}).items()))) for c in cases}) == 1
    complete = all(c["metrics"][key] is not None for c in cases for key in ("installed_duct_length_m","elbow_count"))
    return dict(status="pass" if complete else "pending", pressure_status="pass" if comparable else "pending",
                alternatives=[dict(case=c["case"], installed_duct_length_m=c["metrics"]["installed_duct_length_m"],
                                   elbow_count=c["metrics"]["elbow_count"],
                                   critical_drop_pa=c["pressure"]["critical_drop_pa"] if comparable else None) for c in cases])


def run(brief, cases):
    path = Path(brief).resolve()
    roots = [Path(p).resolve() for p in cases]
    if not roots or len(set(roots)) != len(roots) or not all(workspace.allowed(p) for p in [path,*roots]):
        raise ValueError("Select the work order and distinct native case directories in the host workspace")
    spec, duties, rules = brief_inputs(path)
    brief_sha = file_hash(path)
    results = []
    for root in roots:
        data, receipt = read_case(root)
        case = evaluate(spec,duties,rules,data)
        case.update(case=root.name, model_sha256=receipt["model_sha256"], link_sha256=receipt["link_sha256"],
                    observation_sha256=receipt["observed_sha256"], capture_sha256=file_hash(root/"capture.json"))
        case["pressure"] = pressure_result(case,root,brief_sha,data)
        case["feasibility_status"] = case["status"]
        if spec.get("require_pressure") is True:
            case["status"] = status([case,case["pressure"]])
        results.append(case)
    comparison = compare_cases(results)
    if comparison and spec.get("require_pressure") is True and comparison.get("pressure_status") != "pass":
        comparison["status"] = "pending"
    return dict(schema="bsa.air-design-review/1", scope=spec["scope"], brief_sha256=brief_sha,
                duty_source=spec["duty_source"], service_requirement=spec.get("service_requirement"),
                service_by_equipment=spec.get("service_by_equipment",{}), pressure_required=bool(spec.get("require_pressure")),
                status=status(results+([comparison] if comparison else [])), cases=results, comparison=comparison)
