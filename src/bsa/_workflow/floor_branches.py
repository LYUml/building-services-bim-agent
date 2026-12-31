"""Plan floor branches from verified room geometry and optional placement or case evidence."""
from pathlib import Path

from . import workspace
from .coordination_providers import rooms
from .floor_branch_layout import layout, scheduled_rooms
from .floor_sources import check_inputs, read, read_bound, room_request, write
from .source_refs import file_hash as digest


def recognise(room, directory, upstream, deps):
    request = room_request(room, directory)
    result = rooms(request,directory/"recognition",upstream=upstream,deps=deps)
    if result["execution"]["status"] != "completed":
        raise ValueError(f"MOOSAS room {room['number']} failed: {result['execution']}")
    return result["payload"]["spaces"][0]


def reviewed_points(binding, model, source, work, *, inputs=None):
    from .revit_hvac_placement import inspect, load, PRODUCER_COMMIT
    path=Path(binding).resolve()
    spec, binding_hash = read_bound(path)
    if inputs is not None:
        inputs[path] = binding_hash
    if (spec.get("schema")!="bsa.floor-placement/1" or spec.get("coordinate_frame")!="revit_internal_origin"
            or spec["model_sha256"]!=digest(model) or spec["link_sha256"]!=source["link_sha256"]
            or set(spec["rooms"])!=set(work["room_duties_l_s"])):
        raise ValueError("Placement data must be bound to the selected RVT, link, coordinate frame and scheduled rooms")
    data=[]
    for role in ("floor_export","placement"):
        item=spec[role]
        file=(path.parent/item["path"]).resolve()
        if not workspace.allowed(file) or digest(file)!=item["sha256"]:
            raise ValueError("Changed or out-of-project placement input")
        if inputs is not None:
            inputs[file] = item["sha256"]
        data.append(load(file))
    review=inspect(*data,0.0005)
    if review["status"]!="pass":
        raise ValueError("Resolve the placement proposal's floor, role or coordinate issues")
    points={(p["role"],p["source_index"]):[v*1000 for v in p["point_m"]]
            for p in review["placements"] if p["floor"]==spec["floor"]}
    assigned={}
    used=set()
    for room,ids in spec["rooms"].items():
        indices=[("VAV",ids["vav"]),*(("SupplyDiffuser",i) for i in ids["supply"])]
        if (len(indices)!=3 or len(set(indices))!=3 or used.intersection(indices)
                or any(type(i) is not int or (role,i) not in points for role,i in indices)):
            raise ValueError("Select one unique VAV and an ordered pair of unique supply diffuser indices per room")
        used.update(indices)
        assigned[room]=[points[key] for key in indices]
    return assigned,dict(binding_sha256=binding_hash,producer_format_commit=PRODUCER_COMMIT,
                         floor_sha256=spec["floor_export"]["sha256"],placement_sha256=spec["placement"]["sha256"])


def plan(inventory, model, brief, mapping, out, *, upstream=None, deps=None, placement_input=None,
         library=None, project=None, layout_rules=None):
    inventory, brief, mapping = map(Path, (inventory, brief, mapping))
    source, inventory_hash = read_bound(inventory)
    work, brief_hash = read_bound(brief)
    family, mapping_hash = read_bound(mapping)
    out = Path(out).resolve()
    model = Path(model).resolve()
    if not workspace.intake_output(out) or not workspace.intake_output(model):
        raise ValueError("Select a project output and native working model")
    if source.get("schema") != "bsa.native-floor/1" or Path(source["document"]).resolve() != model:
        raise ValueError("The native inventory must describe the selected model")
    model_hash = digest(model)
    if source.get("model_sha256") and source["model_sha256"] != model_hash:
        raise ValueError("Working model changed since its native inventory")
    if library is not None and (not project or placement_input):
        raise ValueError("Case planning requires a project key and cannot override an explicit placement")
    inputs = {inventory: inventory_hash, brief: brief_hash, mapping: mapping_hash, model: model_hash}
    proposals, provenance = {}, None
    if placement_input:
        proposals, provenance = reviewed_points(placement_input, model, source, work, inputs=inputs)
    out.mkdir(parents=True,exist_ok=False)
    rows = []
    decisions = []
    for room, flows in scheduled_rooms(source["architecture"], work["room_duties_l_s"]):
        number = room["number"]
        recognised = recognise(room, out / ("room-" + number), upstream, deps)
        row, bounds = layout(source, room, recognised, flows, family, proposals.get(number))
        rows.append(row)
        if library is not None:
            from . import case_layout
            decisions.append(case_layout.plan(library, project, source, row, room, bounds,
                                              family["type_ids"], layout_rules or work.get("layout_rules")))
    check_inputs(inputs)
    result = dict(schema="bsa.floor-branches/1",model_sha256=model_hash,link_sha256=source["link_sha256"],
                  inventory_sha256=inventory_hash,brief_sha256=brief_hash,mapping_sha256=mapping_hash,
                  level_id=family["level_id"],system_duct_id=family["system_duct_id"],type_ids=family["type_ids"],branches=rows)
    if provenance:
        result["placement_source"]=provenance
    if decisions:
        result["case_decisions"] = decisions
    write(out/"plan.json",result)
    return result
