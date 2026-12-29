# Rectangular tees, transitions and local chains

## Choose the fitting and authoring method

Use `bsa coordination list` to find input formats, outputs and MCP names by drawing
task. For a rectangular-to-round duct transition,
`bsa coordination fitting run source.json --out issue --cadquery-python <host-python>`
uses the isolated CadQuery runtime, reopens the STEP and draws both measured collar
sections. The `verify` action rechecks the saved issue.

## Build a tee or an assembly

For an explicitly sourced ideal equal-section sharp rectangular tee, use standalone
`bsa.rectangular_tee` and `docs/air/RECTANGULAR_TEES.md`. Require dimensions, thickness
interpretation/classification, rigid placement and three port directions. No product or
coefficient defaults exist. It verifies saved native Boolean/prism geometry, stable
owned port frames, material/bore topology and independent volume. This does not support
variable-section takeoffs, production fabrication, pressure losses, adjoining assemblies
or workflow release. Do not substitute this limited geometry for the different-section
branches of a real supply tree.

For the explicitly source-declared equal-section rectangular tee plus three butt-ended
straight walls, use `rectangular_tee_assembly` with `tee_spec` and `assembly_spec` in
`docs/air/RECTANGULAR_TEES.md`. Require three positive sourced lengths and retain
inherited rigid frames, exact saved bodies/ports/system membership, material
union/independent volume and centre-bore probes. The actual synthetic assembly and
same-producer `ifc_clash` execute with explicit contact regions and outside-region
proofs. Do not reuse those QA tolerances as installation rules or infer variable
sections, product joints, losses or actual coursework acceptance.

For a separately declared reduced-branch sharp rectangular tee study, use
`bsa.unequal_rectangular_tee run/verify` per `docs/air/REDUCED_BRANCH_TEE.md`. Reuse the
existing IFC/Boolean engines. Preserve source main frames and independently check the
revised branch external cap. Native local geometry never implies a whole-network merge,
applicable loss data, full pressure or installation acceptance. Keep existing course
scenarios and old method-bound receipts unchanged.

## Compose transitions on source rays

For source-declared centred rectangular transitions, use `rectangular_transition` with
project in `docs/air/RECTANGULAR_TRANSITIONS.md`. Require explicit inside end sections,
section-plane wall offset, straight/taper lengths, upstream angle, directions and
sourced rigid placement. The helper's filled envelope is converted to a native
outer-minus-inner wall with stable owned ports and saved schema, corners/stations,
independent volume/moment/angle, closed-mesh and centre-bore checks. This is not
constant sheet-normal construction. Keep product, joint, loss, adjoining assembly,
unequal-tee and project end-station checks open. The synthetic transition cannot
complete the real differing-section tee layout.

For a source-declared equal-section core tee with one to three separate centred
transition arms, use `rectangular_tee_transitions` with project in
`docs/air/RECTANGULAR_TEE_TRANSITIONS.md`. Bare arms must be explicit. Preserve saved
component/source hashes, owned stable ports, parent-relative frames, complete
inventory/system checks, material union/volume/topology and centre-bore checks. For one
local study on an existing native route, use `bsa.duct_fitting_fit` with the exact
arm-section binding. It freshly inherits source rays/nominal sizes and retains overrun.
Remaining centreline is not installed straight length. Keep opposite-end fitting
consumption, elevation/roll, product joints, sheet-normal taper wall, loss and
entire-project acceptance pending. Do not treat a local source-placed software candidate
as release of all real unequal tees.

## Trim and merge the span

For a straight candidate between two source-bound tee/transition compositions, use
`bsa.duct_fitting_span` and `docs/air/DUCT_FITTING_SPANS.md`. Require the same native
source section and fresh endpoint/source-model checks. Deduct both fitting reaches,
independently match saved end-plane separation/section/roll and reject overrun. No
installed length or product allowance is inferred. Check saved native wall/ports/mass
and material intersections against both endpoint models. The result has boundary ports
in a separate IFC, not inter-file logical connections or a merged system. Keep
installation, elevation, product and pressure checks pending.

To merge the two source-bound fitting compositions and their fresh trimmed span into one
saved directed local system, use `duct_fitting_chain` with project in
`docs/air/DUCT_FITTING_CHAINS.md`. Require native source cap/port agreement, unchanged
source shape/property fingerprints, complete owned inventory, exact same-file links, one
system, connected material/independent volume and boundary-bore topology. The seven-body
example has 16 ports, six interfaces and four external boundaries. This is not the
entire supply network. Use same-producer `ifc_query` for independent official inventory
with the isolated runtime. Keep construction, elevation, products, pressure and full
assignment acceptance under separate review. Whole-model diagnostics do not override the
existing labelled preview's 12-port budget or native drawing gates.

## Handoff to analysis

For source-flow/straight-friction checks on a saved `duct_fitting_chain`, route to
[mep-network-analysis](../../mep-network-analysis/SKILL.md) and
`docs/air/DUCT_CHAIN_ANALYSIS.md`. Native connectivity and inventory cannot clear
missing fitting-loss/pressure scope. The source-bound analysis remains pending and
blocks required releases. It accepts no replacement IFC, copied flows, air properties or
lengths.
