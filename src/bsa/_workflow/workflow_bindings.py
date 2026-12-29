"""Check that related producers and consumers use the same source evidence."""

from pathlib import Path

from .engine import ProjectError
from .source_refs import file_hash as digest
from .workflow_sources import local_path


def regulatory_source_bindings(tasks, root):
    """Match known shared-source consumers, including inherited producer inputs."""
    shared = {
        "electrical",
        "electrical_fault",
        "electrical_coordination",
        "electrical_lighting",
        "electrical_regulations",
        "lighting_regulations",
    }
    geometric = {"electrical_coordination", "electrical_lighting", "lighting_regulations"}
    known = {}
    ancestors = {}
    sources = {}
    bindings = []
    hashes = {}
    fluid_declarations = {}

    def hashed(path):
        if path not in hashes:
            hashes[path] = digest(path)
        return hashes[path]

    for task in tasks:
        name = task["id"]
        kind = task["kind"]
        parents = [p for p in task.get("requires_pass", []) if p in known]
        parents += [
            task[k]
            for k in ("depends_on", "ifc_from", "junction_from", "connector_from")
            if isinstance(task.get(k), str) and task[k] in known
        ]
        upstream = set(parents)
        for parent in parents:
            upstream.update(ancestors[parent])
        ancestors[name] = upstream
        current = {}
        if kind in ("epanet_pipe_regulations", "circulation_duty", "water_network") and not task.get(
            "depends_on"
        ):
            current["circulation"] = local_path(root, task.get("project"))
        elif kind in (
            "plumbing_pump_regulations",
            "pump_operating_point",
            "water_pipe_regulations",
            "network",
        ) and not task.get("depends_on"):
            current["network"] = local_path(root, task.get("project"))
        elif kind in ("network_coordination", "ifc_network"):
            current = {
                field: local_path(root, task[key])
                for field, key in (
                    ("network_template", "project"),
                    ("network_model", "model"),
                    ("network_binding", "binding"),
                )
            }
        elif kind in shared:
            current["project"] = local_path(root, task.get("project"))
            if kind in geometric:
                current["geometry"] = local_path(root, task.get("geometry"))
        elif kind == "pump_electrical":
            current = dict(sources.get(task.get("depends_on"), {}))
            current["project"] = local_path(root, task.get("project"))
        elif isinstance(task.get("depends_on"), str):
            current = dict(sources.get(task["depends_on"], {}))
        if kind == "plumbing_pump_set":
            from .plumbing_pump_set import inputs as set_inputs

            current = {
                "pump_set": local_path(root, task["project"]),
                "plumbing_basis": local_path(root, task["basis"]),
            }
            for row in set_inputs(current["pump_set"])[1]:
                for field in ("network", "curve"):
                    current[row["role"] + "_" + field] = row[field]
        if kind in ("plumbing_pump_regulations", "pump_operating_point"):
            current["pump_curve"] = local_path(root, task.get("curve"))
        if kind == "plumbing_pump_regulations":
            current["plumbing_basis"] = local_path(root, task.get("basis"))
        set_parents = [p for p in upstream if known[p]["kind"] == "plumbing_pump_set"]
        role_kinds = (
            "network",
            "pump_operating_point",
            "plumbing_pump_regulations",
            "water_pipe_regulations",
        )
        if "pump_role" in task and (kind not in role_kinds or not set_parents):
            raise ProjectError("pump_role requires a supported consumer and upstream pump-set gate")
        for parent in sorted(upstream):
            if known[parent]["kind"] not in (
                "plumbing_pump_set",
                "plumbing_pump_regulations",
                "epanet_pipe_regulations",
                "circulation_duty",
                "electrical_regulations",
                "lighting_regulations",
                "water_pipe_regulations",
            ):
                continue
            if known[parent]["kind"] == "plumbing_pump_set" and kind in role_kinds:
                role = task.get("pump_role")
                if role not in ("duty", "standby") or "network" not in current:
                    raise ProjectError("pump-set gate requires explicit pump_role and source network")
                pairs = {"network": role + "_network"}
                if kind in ("pump_operating_point", "plumbing_pump_regulations"):
                    pairs["pump_curve"] = role + "_curve"
                if kind == "plumbing_pump_regulations":
                    pairs["plumbing_basis"] = "plumbing_basis"
                for field, source_field in pairs.items():
                    checked = sources[parent][source_field]
                    consumed = current[field]
                    if hashed(checked) != hashed(consumed):
                        raise ProjectError(
                            f"pump-set gate {parent} checks different {role} {field} bytes from consumer {name}"
                        )
                    bindings.append(
                        dict(
                            check=parent,
                            consumer=name,
                            field=field,
                            pump_role=role,
                            checked=str(checked),
                            consumed=str(consumed),
                            sha256=hashed(checked),
                        )
                    )
            if (
                known[parent]["kind"] == "plumbing_pump_regulations"
                and "network_template" in sources[parent]
                and kind in ("network", "pump_operating_point", "plumbing_pump_regulations")
                and "network_template" not in current
            ):
                raise ProjectError(
                    "derived plumbing gate requires the same inherited network producer; explicit replacement cannot establish correspondence"
                )
            for field in current.keys() & sources[parent].keys():
                checked = sources[parent][field]
                consumed = current[field]
                if hashed(checked) != hashed(consumed):
                    raise ProjectError(
                        f"regulatory gate {parent} checks different {field} bytes from consumer {name}"
                    )
                bindings.append(
                    dict(
                        check=parent,
                        consumer=name,
                        field=field,
                        checked=str(checked),
                        consumed=str(consumed),
                        sha256=hashed(checked),
                    )
                )
        if kind in ("circulation_duty", "epanet_pipe_regulations"):
            from .fluid_bindings import check_density_consistency, density_declarations

            fluid_declarations[name] = density_declarations(task, local_path(root, task.get("basis")))
            check_density_consistency(fluid_declarations[name])
        # Include sibling prerequisites converging on a consumer, not only a chain.
        participants = (upstream | {name}) & fluid_declarations.keys()
        groups = {}
        for participant in sorted(participants):
            scenario = (
                current.get("circulation") if participant == name else sources[participant].get("circulation")
            )
            if scenario is not None:
                groups.setdefault(hashed(scenario), []).extend(fluid_declarations[participant])
        for scenario_hash, declarations in groups.items():
            from .fluid_bindings import check_density_consistency

            check_density_consistency(declarations)
            if len({q["task"] for q in declarations}) > 1:
                bindings.append(
                    dict(
                        consumer=name,
                        field="density_consistency",
                        hydraulic_sha256=scenario_hash,
                        declarations=declarations,
                        basis_hashes={q["basis"]: hashed(Path(q["basis"])) for q in declarations},
                    )
                )
        known[name] = task
        sources[name] = current
    return bindings


def inventory_source_bindings(tasks, root):
    """Bind supported saved-IFC consumers to upstream inventory checks."""
    electrical_readers = {
        "three_phase_ifc_project",
        "three_phase_ifc",
        "three_phase_topology",
        "three_phase_bend_limits",
        "three_phase_coordination",
        "three_phase_cable_regulations",
        "cable_route_drawing",
    }
    readers = {
        "circular_fan_metadata",
        "circular_fan_selection",
        "circular_fan_operating_point",
        "route_pressure",
        "route_material",
        "route_join",
        "route_ports",
        "duct_fitting_data",
        "duct_chain_analysis",
        "connector_ports",
        "ifc_preview",
        "product_ports",
        "tee_drawing",
        "tee_split",
        "tee_pressure",
        "tee_losses",
        "ifc_network",
        "ifc_metadata",
        "ifc_query",
        "ids_check",
        "ifc_clash",
        "ifc_drawing",
        "ifc_route_drawing",
        "ifc_views",
        "water_coordination",
        "annual_energy_ifc",
    } | electrical_readers
    known = {}
    ancestors = {}
    identities = {}
    bindings = []
    rechecks = {}
    for task in tasks:
        name = task["id"]
        refresh = task.get("refresh_inventory", False)
        if type(refresh) is not bool or "refresh_inventory" in task and task["kind"] != "ifc_query":
            raise ProjectError("refresh_inventory is a Boolean option on ifc_query only")
        parents = set(task.get("requires_pass", []))
        parents.update(
            task[k]
            for k in ("depends_on", "ifc_from", "junction_from", "connector_from")
            if isinstance(task.get(k), str)
        )
        parents &= known.keys()
        upstream = set(parents)
        for parent in parents:
            upstream.update(ancestors[parent])
        ancestors[name] = upstream
        superseded = set()
        for parent in upstream:
            superseded.update(rechecks.get(parent, set()))
        applicable = upstream - (superseded - parents)
        if refresh:
            rechecks[name] = {p for p in upstream if known[p]["kind"] == "ifc_query"} | superseded
        derived_plumbing = (
            task["kind"] == "plumbing_pump_regulations" and task.get("depends_on") in identities
        )
        if task["kind"] in readers or derived_plumbing:
            if task["kind"] in electrical_readers:
                identity = {"sha256": digest(local_path(root, task["ifc"]))}
            elif derived_plumbing:
                identity = identities[task["depends_on"]]
            elif task.get("depends_on"):
                identity = {"producer": task["depends_on"]}
            else:
                path = local_path(root, task["ifc"])
                identity = {"sha256": digest(path)}
            identities[name] = identity
            for parent in sorted(applicable):
                if parent not in identities:
                    continue
                if known[parent]["kind"] not in (
                    "duct_fitting_data",
                    "duct_chain_analysis",
                    "tee_split",
                    "tee_pressure",
                    "ifc_query",
                    "ifc_network",
                    "plumbing_pump_regulations",
                ) and not (task["kind"] == "ifc_preview" and known[parent]["kind"] == "ids_check"):
                    continue
                if refresh and known[parent]["kind"] == "ifc_query":
                    bindings.append(
                        dict(
                            check=parent,
                            consumer=name,
                            previous_model_identity=identities[parent],
                            model_identity=identity,
                            fresh_inventory_required=True,
                        )
                    )
                    continue
                if identities[parent] != identity:
                    raise ProjectError(
                        f"IFC inventory gate {parent} checks a different model from consumer {name}; use the same explicit bytes or inherited producer"
                    )
                bindings.append(dict(check=parent, consumer=name, model_identity=identity))
        if refresh:
            ancestors[name] = set()  # New inventory is the downstream correspondence boundary.
        known[name] = task
    return bindings


def three_phase_rule_bindings(tasks):
    """A drawing cannot borrow a rule pass from a different numerical producer."""
    known = {}
    ancestors = {}
    bindings = []
    for task in tasks:
        parents = set(task.get("requires_pass", []))
        parents.update(
            task[k]
            for k in ("depends_on", "ifc_from", "junction_from", "connector_from")
            if isinstance(task.get(k), str)
        )
        parents &= known.keys()
        rules = set()
        for parent in parents:
            rules.update(ancestors[parent])
        if task["kind"] in (
            "three_phase_regulations",
            "three_phase_ifc",
            "three_phase_topology",
            "three_phase_bend_limits",
            "three_phase_coordination",
            "three_phase_cable_regulations",
        ):
            rules.add(task["id"])
        if task["kind"] in ("three_phase_drawing", "cable_route_drawing"):
            if task["kind"] == "cable_route_drawing" and not {
                "three_phase_bend_limits",
                "three_phase_coordination",
            } <= {known[r]["kind"] for r in rules}:
                raise ProjectError("cable route drawing requires bend and coordination release gates")
            for rule_id in sorted(rules):
                if known[rule_id]["depends_on"] != task["depends_on"]:
                    raise ProjectError(
                        "three-phase rule gate checks a different study from drawing " + task["id"]
                    )
                bindings.append(dict(check=rule_id, consumer=task["id"], study_producer=task["depends_on"]))
        ancestors[task["id"]] = rules
        known[task["id"]] = task
    return bindings


def three_phase_model_bindings(root, tasks):
    """Native gates must check one exact saved model and cable-role mapping."""
    root = Path(root).resolve()
    known = {t["id"]: t for t in tasks}
    native = {
        "three_phase_ifc",
        "three_phase_topology",
        "three_phase_bend_limits",
        "three_phase_coordination",
        "three_phase_cable_regulations",
        "cable_route_drawing",
    }
    identities = {}
    records = []

    def identity(task):
        return dict(
            ifc_sha256=digest(local_path(root, task["ifc"])),
            geometry_binding_sha256=digest(local_path(root, task["binding"])),
        )

    for task in tasks:
        if task["kind"] not in native:
            continue
        current = identities[task["id"]] = identity(task)
        parent = known[task["depends_on"]]
        if parent["kind"] == "three_phase_ifc_project":
            if current != identity(parent):
                raise ProjectError(
                    "native electrical check uses a different IFC or cable binding from derived study "
                    + task["id"]
                )
            records.append(dict(producer=parent["id"], consumer=task["id"], **current))
    drawing_models = {t["id"]: identities[t["id"]] for t in tasks if t["kind"] == "cable_route_drawing"}
    for link in three_phase_rule_bindings(tasks):
        if known[link["check"]]["kind"] not in native:
            continue
        current = identities[link["check"]]
        drawing = link["consumer"]
        if drawing in drawing_models and drawing_models[drawing] != current:
            raise ProjectError(
                "electrical drawing prerequisites check different IFC models or cable bindings " + drawing
            )
        drawing_models[drawing] = current
        records.append(dict(producer=link["check"], consumer=drawing, **current))
    return records
