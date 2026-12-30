"""Issue measured routing inputs or replay them without changing a saved study."""

from math import fsum
from pathlib import Path

from . import workspace
from .exchange_files import directory, record, write_or_check
from .readback.codec import load_json
from .sheet_templates.schedule_csv import csv_table
from .source_refs import file_hash


def _duty(site):
    if site["units"] == {"length": "m", "flow": "L/s"}:
        return "flow_l_s", "demand_l_s"
    if site["units"] == {"length": "m", "electrical": "kW"}:
        return "electrical_kw", "demand_kw"
    raise ValueError("Unrecognized routing duty")


def _port_rows(site, field):
    points = {row["id"]: row["xyz_m"] for row in site["nodes"]}
    for label in ("sources", "terminals"):
        for port in site[label]:
            x, y, z = points[port["node"]]
            yield dict(
                id=port["id"],
                room=port["room"],
                node=port["node"],
                x_m=x,
                y_m=y,
                z_m=z,
                **{field: port.get(field)},
                access_nodes=" ".join(port.get("first_nodes") or port["last_nodes"]),
            )


def _crossings(site):
    for edge in site["edges"]:
        if edge["penetrations"]:
            enter, leave = edge["wall_span_m"]
            yield dict(
                a=edge["a"],
                b=edge["b"],
                wall=edge["penetrations"][0],
                opening=edge["penetration_opening"],
                enter_m=enter,
                exit_m=leave,
                projected_width_m=edge["clear_width_m"],
                door_head_clearance_m=edge["door_head_clearance_m"],
                status="PROPOSED / REVIEW REQUIRED",
            )


def _excluded(report):
    for kind, items in (("node", report["blocked_nodes"]), *report["blocked_box_nodes"].items()):
        for node, affected in sorted(items.items()):
            for asset in affected:
                yield dict(kind=kind, a=node, occupied=asset)
    for edge in report["blocked_edges"]:
        for asset in edge["occupied"]:
            yield dict(kind="edge", a=edge["a"], b=edge["b"], occupied=asset)
    for node in report["isolated_nodes"]:
        yield dict(kind="isolated", a=node)


def _outputs(site):
    field, _ = _duty(site)
    if "occupancy" in site:
        yield "exclusions.csv", csv_table("kind a b occupied".split(), _excluded(site["occupancy"]))
    yield (
        "connections.csv",
        csv_table(f"id room node x_m y_m z_m {field} access_nodes".split(), _port_rows(site, field)),
    )
    yield (
        "crossings.csv",
        csv_table(
            "a b wall opening enter_m exit_m projected_width_m door_head_clearance_m status".split(),
            _crossings(site),
        ),
    )
    reach = site["reachability"]
    rows = []
    for s in site["sources"]:
        for t in site["terminals"]:
            rows.append(
                dict(
                    source=s["id"],
                    terminal=t["id"],
                    room=t["room"],
                    without_new_penetrations=t["id"] in reach["without_new_penetrations"][s["id"]],
                    with_declared_options=t["id"] in reach["with_declared_options"][s["id"]],
                )
            )
    yield (
        "access.csv",
        csv_table("source terminal room without_new_penetrations with_declared_options".split(), rows),
    )


def _issue(source, folder, *, brief, adapter, occupied, replay):
    from . import readback, routing_site

    root = directory(folder, replay)
    path = Path(brief).resolve()
    model = Path(source).resolve()
    if any(not workspace.allowed(p) or not p.is_file() or p.is_relative_to(root) for p in (model, path)):
        raise ValueError("Select project building and brief files outside the routing study")
    digest = file_hash(path)
    config = load_json(path)
    if (
        not isinstance(config, dict)
        or not isinstance(config.get("model"), dict)
        or config["model"].get("adapter") != adapter
    ):
        raise ValueError("Caller and routing brief must specify the same building adapter")
    reserve = None
    details = {}
    if occupied is not None:
        existing = Path(occupied).resolve()
        if (
            not workspace.allowed(existing)
            or not existing.is_file()
            or existing.is_relative_to(root)
            or existing.suffix.lower() != ".json"
        ):
            raise ValueError("Select an existing exchange JSON outside the routing study")
        details["occupied_sha256"] = file_hash(existing)
        reserve = readback.read(existing)
    study = routing_site.build(config, model=model, occupied=reserve)
    field, total = _duty(study)
    if reserve is not None:
        report = study["occupancy"]
        details["occupied"] = dict(
            reservations=report["reservations"],
            blocked_nodes=len(report["blocked_nodes"]),
            blocked_edges=len(report["blocked_edges"]),
            isolated_nodes=len(report["isolated_nodes"]),
            original_counts=report["original_counts"],
        )
    if not replay:
        root.mkdir(parents=True, exist_ok=False)
    files = {"site.json": record(root, "site.json", study, replay)}
    for name, data in _outputs(study):
        files[name] = write_or_check(root, name, data, replay, label="routing evidence")
    pairs = {
        k: sum(map(len, study["reachability"][k].values()))
        for k in ("without_new_penetrations", "with_declared_options")
    }
    if digest != file_hash(path) or study["model_sha256"] != file_hash(model):
        raise ValueError("Building inputs changed while issuing routing study")
    counts = {
        k: len(study[k])
        for k in ("rooms", "transit_rooms", "obstacles", "sources", "terminals", "nodes", "edges")
    }
    if reserve is not None and details["occupied_sha256"] != file_hash(existing):
        raise ValueError("Occupied equipment changed during routing study")
    requirements = any(e["penetrations"] for e in study["edges"])
    report = dict(
        schema="bsa.routing-review/1",
        adapter=adapter,
        model_sha256=study["model_sha256"],
        brief_file_sha256=digest,
        frame=study["frame"],
        counts=counts,
        **{total: fsum(r[field] for r in study["rooms"])},
        **details,
        z_m=study["z_m"],
        pairs=pairs,
        offers_proposed_penetrations=requirements,
        failures=study["failures"],
        height_basis=study["scope"]["height_basis"],
        scope=study["reachability"]["scope"],
        design_accepted=False,
    )
    record(root, "review.json", dict(report, files=files), replay)
    return dict(report, artifacts=sorted([*files, "review.json"]), replayed=replay)


def run(source, out, *, brief, adapter, occupied=None):
    return _issue(source, out, brief=brief, adapter=adapter, occupied=occupied, replay=False)


def verify(source, run_dir, *, brief, adapter, occupied=None):
    return _issue(source, run_dir, brief=brief, adapter=adapter, occupied=occupied, replay=True)
