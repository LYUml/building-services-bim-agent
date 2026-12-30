"""Independent IFC readback and deterministic coordination schedules for a single level."""

from pathlib import Path

from bsa import exchange_files as files
from bsa import readback
from bsa.model_adapters import Host, ifc
from bsa.readback.comparison import compare
from bsa.source_refs import file_hash

from . import inspection, systems


def issue(occ, supply_model, out: Path, *, verify=False):
    """Check the original or replay a saved issue. A valid issue may show conflicts."""
    root = files.directory(out, verify)
    combined = systems.assemble(occ, supply_model)
    duties, _ = systems.duties(occ, supply_model)
    if not verify:
        root.mkdir(parents=True, exist_ok=False)
        ifc.write(combined, root / "combined.ifc", host=Host())
    name = "combined.ifc"
    path = files.artifact(root, name)
    hashes = {name: file_hash(path)}
    observation = ifc.read(path, frame=occ.frame, host=Host())
    model = observation.model
    comparison = compare(combined, model, precision=ifc.PRECISION)
    if comparison["status"] != "preserved" or file_hash(path) != hashes[name]:
        raise ValueError("Combined IFC does not preserve the supplied model")
    if observation.evidence["swept_envelopes_checked"] != sum(
        e.role == "duct" or e.box is not None for e in combined.elements
    ):
        raise ValueError("Missing swept runs or connection boxes")
    hashes["combined.json"] = files.record(root, "combined.json", readback.to_document(combined), verify)
    if compare(combined, readback.read(root / "combined.json"))["status"] != "preserved":
        raise ValueError("Joint exchange no longer matches its inputs")
    hashes["duties.json"] = files.record(root, "duties.json", duties, verify)
    checks, schedules = inspection.review(occ, supply_model, model, duties)
    for filename, table in schedules.items():
        hashes[filename] = files.write_or_check(root, filename, table, verify, label="coordination schedule")
    report = dict(
        schema="bsa.roomair-coordination/1",
        floor=occ.floor.source_id,
        frame=occ.frame,
        scope="One measured level. Recirculation circuits and separate mechanical intake. Supply boxes reserve connections only. Duct bores are distinct from the outer coordination reservation.",
        design_accepted=False,
        wall_openings_cut=False,
        construction_approved=False,
        limitations=[
            *observation.limitations,
            "Elbows and tees use port-bounded reservations. Their fabricated bodies, access and supports are unverified.",
            "Wall crossings require separate approval. No fan casing, outside intake, fire protection or ceiling void verified.",
        ],
        model_sha256=occ.scope.inputs.model["sha256"],
        comparison=comparison,
        ifc=observation.evidence,
        files=hashes,
        **checks,
    )
    files.record(root, "coordination.json", report, verify)
    if {p.name for p in root.iterdir()} != set(hashes) | {"coordination.json"}:
        raise ValueError("Unexpected coordination files")
    return report
