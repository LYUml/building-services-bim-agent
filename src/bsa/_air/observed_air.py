"""Compare a separate design schedule with saved model observations in L/s."""

from .air_checks import duty_findings, finding, status
from .observed_air_paths import SERVICE, AirPaths
from .readback.model import Model, identifier, number
from .readback.topology import Index


def _fields(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError("Required fields: " + ", ".join(keys))


def check_brief(brief):
    _fields(
        brief,
        (
            "schema",
            "basis",
            "frame",
            "joint_tolerance_m",
            "size_tolerance_m",
            "flow_tolerance_l_s",
            "branches",
            "passages",
        ),
    )
    if brief["schema"] != "bsa.air-readback/1":
        raise ValueError("Expected bsa.air-readback/1")
    identifier(brief["frame"], "coordinate frame")
    identifier(brief["basis"], "design basis")
    for field in ("joint_tolerance_m", "size_tolerance_m", "flow_tolerance_l_s"):
        if number(brief[field]) < 0:
            raise ValueError("Nonnegative project tolerances required")
    if (
        not isinstance(brief["branches"], list)
        or not brief["branches"]
        or not isinstance(brief["passages"], list)
    ):
        raise ValueError("Declare at least one branch and a list of passages")
    for passage in brief["passages"]:
        _fields(passage, ("mark", "inlet", "outlet"))
        for value in passage.values():
            identifier(value)
    terminals = set()
    starts = set()
    for branch in brief["branches"]:
        _fields(branch, ("supply", "terminal_duties_l_s"))
        source = branch["supply"]
        _fields(source, ("mark", "port"))
        pair = (identifier(source["mark"]), identifier(source["port"]))
        if pair in starts:
            raise ValueError("Duplicate supply. Group all terminals on this discharge together")
        starts.add(pair)
        duties = branch["terminal_duties_l_s"]
        if not isinstance(duties, dict) or not duties:
            raise ValueError("Each supply needs its complete downstream terminal schedule")
        for name, value in duties.items():
            if identifier(name) in terminals or (value is not None and number(value) < 0):
                raise ValueError("Unique terminal marks and nonnegative duties required")
            terminals.add(name)


def _branch(paths, branch, brief):
    source = branch["supply"]
    mark = source["mark"]
    index = paths.index
    expected = branch["terminal_duties_l_s"]
    marks = sorted(expected)
    device = index.one(mark)
    start = (device.uid, source["port"]) if device else None
    if start not in index.ports:
        return [finding("supply_interface", "fail", [mark], reason="missing_or_ambiguous_supply")]
    port = index.ports[start]
    if port.service != SERVICE or device.role == "terminal":
        return [
            finding(
                "supply_interface",
                "pending" if port.service is None else "fail",
                [mark],
                reason="unconfirmed_supply_service",
            )
        ]
    graph, routes = paths.downstream(start)
    tolerances = {k: brief[k] for k in ("joint_tolerance_m", "size_tolerance_m")}
    rows = paths.check_component(graph, routes, start, marks, tolerances)
    served = {uid for uid, _ in routes if index.elements[uid].role == "terminal"}
    extras = sorted(uid for uid in served if index.elements[uid].mark not in expected)
    if extras:
        rows.append(finding("served_terminals", "fail", marks, undeclared=extras))
    observed = {}
    for name in marks:
        result, observed[name] = paths.trace(start, name, routes)
        rows.append(result)
        station = index.one(name)
        if station and station.role == "terminal" and station.flow_l_s is not None:
            for p in station.ports:
                if (
                    p.service == SERVICE
                    and p.flow_l_s is not None
                    and abs(station.flow_l_s - p.flow_l_s) > brief["flow_tolerance_l_s"]
                ):
                    rows.append(
                        finding(
                            "terminal_and_port_disagree",
                            "fail",
                            [name],
                            element_l_s=station.flow_l_s,
                            port_l_s=p.flow_l_s,
                        )
                    )
    rows.extend(
        duty_findings({k: expected[k] for k in marks}, observed, port.flow_l_s, brief["flow_tolerance_l_s"])
    )
    return rows


_DUTIES = {"terminal_duty", "supply_discharge", "terminal_sum", "terminal_and_port_disagree"}
_GEOMETRY = {"joint", "run_geometry"}


def _breakdown(rows):
    return dict(
        duties=status(r for r in rows if r["check"] in _DUTIES),
        geometry=status(r for r in rows if r["check"] in _GEOMETRY),
        connectivity=status(r for r in rows if r["check"] not in _DUTIES | _GEOMETRY),
    )


def review(model: Model, brief: dict):
    check_brief(brief)
    if brief["frame"] != model.frame:
        raise ValueError("Project frame differs from the selected model")
    paths = AirPaths(Index(model), brief["passages"])
    results = []
    for branch in brief["branches"]:
        rows = _branch(paths, branch, brief)
        results.append(
            dict(supply=branch["supply"], status=status(rows), checks=_breakdown(rows), findings=rows)
        )
    return dict(
        schema="bsa.air-readback-result/1",
        basis=brief["basis"],
        status=status(results),
        checks={
            key: status([dict(status=r["checks"][key]) for r in results]) for key in results[0]["checks"]
        },
        branches=results,
        design_accepted=False,
        scope="Declared supply branches, reciprocal links, observed joints, runs and model duties only. "
        "Field airflow, available pressure, installation and model delivery need separate evidence.",
    )
