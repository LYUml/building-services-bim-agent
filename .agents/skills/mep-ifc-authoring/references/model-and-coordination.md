# IFC4 models, identity and coordination

## Define envelopes and logical ports

Read `docs/bim/IFC_MODELS.md`. Use `python -m bsa.bim <project.json> --out <new-run>` or
the `bim` workflow adapter. Install the optional `bim` dependencies first. Input
examples are under `examples/mep-ifc`.

Every dimension, origin, device class, containing space, system and connection must come
from source data or an explicit scenario assumption. The adapter uses SI metres and
axis-aligned bounding envelopes at minimum-corner origins. Do not pass centre
coordinates or assume actual manufacturer shape. Device rotations, arbitrary routing and
multi-system equipment are unsupported. Do not synthesize their results through this
adapter. Reversible water pipes may explicitly use SOURCEANDSINK on both connected
ports. Require both saved relationship arcs and preserve the separate pump inlet/outlet
directions. Mixed directed/bidirectional connection pairs remain unsupported.

Keep equipment IDs consistent with the calculations and CAD used in the same actual
project. The separate synthetic IFC examples are not automatically reconciled with the
earlier three-light CAD dataset. Preserve source descriptions and electrical input kW.
Never label thermal capacity as electrical input.

Port connections represent explicit logical topology, not a routed or sized pipe/cable.
Provide local port offsets and source-to-sink or two explicitly bidirectional
directions. Read `bim-verification.json` and `schema-validation.json` after native IFC
reopen. They check entity counts, source properties, space/system membership,
world-coordinate envelope bounds, metre units, port direction/placement and connection
endpoints. Schema/EXPRESS validity does not prove physical feasibility, performance or
code compliance. For saved hollow water routes, use `docs/water/WATER_BINDING.md` and
`water_coordination`. Bind actual GUIDs, cover the entire selected system and source
zero-loss node and aggregate-K idealizations. Never collapse a finite separated-port
fitting into a coincident node.

## Preserve identity across revisions

For revisions, supply a canonical `project_uuid` to keep class/input-ID object and
device/port GUIDs stable. Retain that namespace for the same project and use a new UUID
for an independent project. Do not promise stable relationship/representation IDs or
byte-identical IFC files. For geometry-linked network sizing, use
`docs/networks/NETWORK_MODEL_DESIGN.md` with explicit outside dimensions. It preserves
source endpoints and checks the new saved IFC against selected calculations while
keeping product and visual gates pending.

## Use a common model provider

For modular authoring, use `module_authoring` with `ifcopenshell.bim-authoring` and a
source-pinned `authoring.ifc.bim` request. It reuses `bsa.bim` in a fixed subprocess and
emits model-artifact/1. See `docs/platform/MODULES.md` and
`examples/modular-authoring-plan.json`. Downstream spatial modules inherit its verified
IFC and require matching coordinate frames. Scoped native checks are not
visual/product/installation/design acceptance. Only one authoring provider is verified.
Revit/AutoCAD replacement is pending.

## Check saved geometry and contacts

For saved-model coordination read `docs/bim/CLASH.md` and use `ifc_clash`/`bsa.clash`
with sourced thresholds and explicit contact rules. Require complete geometry/solid
coverage, review both intersection and clearance findings, and never waive a solid
overlap because ports are connected. Legacy pair-minimum exceptions leave other zones
pending. `outside_regions` mode requires both conservative outside-to-full proofs.
Neither mode certifies connector/product compatibility. Unrepresented, rejected or
unverified geometry prevents a pass. Numerical checks do not replace the BIM-viewer and
engineering gates.

Inspect the model in a BIM viewer and record artifact-hash-bound visual evidence before
claiming visual acceptance. Keep detailed shape, clash/routing, system performance and
domain compliance pending until actually verified. Do not claim RVT fidelity from an IFC
result.

## Inspect a product or edit metadata

Use workflow `ifc_preview` with an explicit element `guid` and either inherited
`depends_on` or an explicit `ifc` to generate four fixed body/port views. Gate it
through the relevant `requires_pass` checks. Inventory and IDS prerequisites must select
the same model, including transitive prerequisites. Inspect the actual PNG and retain a
separate source/PNG-hash-bound review. Successful generation leaves visual review
pending. Preview arrows are illustrative, omitted elements are listed, and
projected-triangle artifacts prevent treating it as a complete BIM-viewer, hidden-line
drawing or installation review.

For saved-model inventories or a new text property set on an existing pump,
[mep-ifc-mcp](../../mep-ifc-mcp/SKILL.md) provides the verified official MCP path and
source-preservation checks. Keep geometry authoring separate. Local OpenCascade loading
is blocked, while queries and scoped metadata saves have separate evidence. Do not treat
unchanged original entity records as verification of new geometry or equipment truth.
