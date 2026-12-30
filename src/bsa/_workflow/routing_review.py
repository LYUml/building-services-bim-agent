"""Issue measured routing inputs or replay them without changing a saved study."""

from math import fsum
from pathlib import Path

from . import workspace
from .exchange_files import record, write_or_check
from .exchange_session import directory
from .readback.codec import load_json
from .sheet_templates.schedule_csv import csv_table
from .source_refs import file_hash


def _port_rows(site):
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
                flow_l_s=port.get("flow_l_s"),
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


def _outputs(site):
    yield (
        "connections.csv",
        csv_table("id room node x_m y_m z_m flow_l_s access_nodes".split(), _port_rows(site)),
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


def _issue(source, folder, *, brief, adapter, replay):
    from . import routing_site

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
    study = routing_site.build(config, model=model)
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
    requirements = any(e["penetrations"] for e in study["edges"])
    report = dict(
        schema="bsa.routing-review/1",
        adapter=adapter,
        model_sha256=study["model_sha256"],
        brief_file_sha256=digest,
        frame=study["frame"],
        counts=counts,
        demand_l_s=fsum(r["flow_l_s"] for r in study["rooms"]),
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


def run(source, out, *, brief, adapter):
    return _issue(source, out, brief=brief, adapter=adapter, replay=False)


def verify(source, run_dir, *, brief, adapter):
    return _issue(source, run_dir, brief=brief, adapter=adapter, replay=True)
