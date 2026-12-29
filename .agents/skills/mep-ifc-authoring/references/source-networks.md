# From a duct sheet to a connected source network

## Derive the backbone and fit finite elbows

For all straight sections of a passing native duct sheet, use `bsa.duct_backbone_ifc`
and `docs/air/DUCT_BACKBONE_IFC.md`. Supply classified elevation, wall gauge and
explicit nominal/internal interpretation. Do not invent installed values. Inherit exact
source nodes/selected sizes/flows. The saved study has untrimmed walls and unlinked
ports. Use existing clash checks to retain junction interference. No logical links or
shared-node exemption can replace physical fittings/trim. Final export removes the
internal coordination envelope and uses a named reference storey, not a real
room/thermal zone. Keep complete BIM, products, installation and pressure pending.

For finite equal-section elbows in a source backbone, use `bsa.duct_elbow_backbone` and
`docs/air/DUCT_ELBOW_BACKBONE.md`. Declare every original elbow radius with its
classification/source and retain both-end section budgets. Do not shrink radii or remove
blocked corners to make the whole study appear feasible. Freshly verify trimmed native
cap stations, body geometry and actual same-file links. Retain all remaining source
connection classes and raw clash findings. Partial authored bends do not complete
physical joints, pressure, products or installation.

For source-backed equal-section elbows with explicit alternative radii, use
`bsa.elbow_radius_selection` per `docs/air/ELBOW_RADIUS_SELECTION.md`. Preserve original
candidates/source constraints, verify native outputs and run separate coordination. No
feasible radius combination means no authoring. Geometric fit is not installation
approval.

## Screen and integrate tees and crosses

For unequal source tees after a verified elbow selection, use `source_tee_candidates`
per `docs/air/SOURCE_TEE_CANDIDATES.md` with explicit construction/method choices. Keep
both-end blocked nodes and unattempted multi-branch obligations. Local native assemblies
do not repair/trim/accept the original network until a verified merge.

For partial integration after `source_tee_candidates`, use `source_tee_network` per
`docs/air/SOURCE_TEE_NETWORK.md`. Require independent source/component replay, both-end
straight trims, native cap/section-roll agreement and exact saved same-file links. Keep
blocked/multi-branch nodes explicit and run full raw clash analysis on the new model. A
successful append or schema check cannot clear coordination.

For original four-arm multi-branch nodes, use `source_cross_candidates` and the native
`rectangular_cross`/`rectangular_cross_transitions` adapters per
`docs/air/SOURCE_CROSS_CANDIDATES.md`. Cover every source node, inherit the verified
parent straight budgets and blocked tees, and reject unsupported/opposed-ray or overrun
cases. Isolated cross candidates do not repair the parent network until trimmed,
connected and independently rechecked with all raw clash findings.

For partial integration of verified `source_cross_candidates`, use
`source_cross_network` per `docs/air/SOURCE_CROSS_NETWORK.md`. Reconstruct parent trims,
preserve distinct tee/cross consumption, verify native cross cap/roll/flow and all
same-file links, then rerun raw clashes. Retain blocked nodes. Native topology success
does not complete physical/network/engineering acceptance.

## Compose adjacent junctions

For an explicitly declared adjacent three/four-arm compound construction, use
`source_compound_junction` and `compound_junction` per `docs/air/COMPOUND_JUNCTION.md`.
Require exact original source coverage, existing elbow-cap identity, explicit absorbed
sections/profile revision, retained-straight budgets and native
station/branch/material/bore checks. Keep this construction scenario separate. Do not
clear old failed models, new network coordination, product/loss or design acceptance
from the candidate alone.

Use `source_compound_network` for the separate verified integration. Only explicitly
absorbed source bodies/links may be replaced. Preserve prior tee/cross trims and all
requirement IDs. Require actual saved native cap/geometry/link checks and a single
represented directed tree, then repeat raw clash/clearance with the source policy. Even
with zero intersections, pressure, product and installation checks remain open.

## Check caps and proposed joints

For actual material-cap matching and separately assumed outside-interface clearance
studies on the source compound network, use `interface_contacts` per
`docs/bim/INTERFACE_CONTACTS.md`. Identify physical pairs by IFC GUID, never display
names. Preserve the raw no-waiver result, source-bound numerical mask choices,
nonvacuous proof scope and all physical/product/installation review. Fresh
source/cap/proof replay is required. Study pass is not design acceptance.

For proposed stepped outside sleeves, see `docs/air/STEPPED_CUFF_JOINTS.md`. Keep
nominal material coverage separate from tested sealing/cure/fastener approval. Source
metal-mastic guidance is not approval of custom sleeve dimensions or UL 181 closure.
Preserve unknown joint losses and original flow connections.

## Represent lined chambers and logical connections

For declared lined four-outlet chamber construction, see
`docs/air/OPEN_LINED_PLENUM.md`. Use native CSG with explicit metal/liner/collar
assumptions. Remove old assigned representations through official APIs. Require saved
material topology, connected air probes and owned-cap checks. Do not infer sealed joints
or pressure loss.

For source-positioned VAV/plenum logical closure, see
`docs/air/LOGICAL_SUPPLY_NETWORK.md`. Preserve unknown internal areas and physical-cap
status. `boundary_paths` propagates `interface_basis`/`physical_cap_verified`. Logical
joins cannot certify material caps. Use fresh annotated ledger outputs after method
changes. One logical tree does not prove open device airways, pressure balance or
complete pressure.
