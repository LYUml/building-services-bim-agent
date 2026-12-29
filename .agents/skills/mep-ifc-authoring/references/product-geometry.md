# Manufacturer geometry and joint evidence

## Measure the original CAD body

For supplied manufacturer CAD geometry, read `docs/workflow/PRODUCT_INTAKE.md`.
`bsa.cad_block` extracts an explicitly identified named definition using native AutoCAD.
`bsa.cad_sections` measures sourced circular annular samples in its local frame. Keep
sampled CAD bore measurements separate from manufacturer specifications and hydraulic
inputs. End samples do not prove interior connectivity or minimum passage. Preserve
vendor licensing and keep restricted source/derived geometry local.

For explicitly chosen internal clearance paths, `bsa.cad_passage` checks native
solid/cylinder intersections after verifying the actual probe bounds/volume. Require a
positive wall-control intersection and preserve blocked passage results. Clear probes
alone do not establish that they connect the intended ports, determine minimum bore or
validate hydraulic coefficients. Use the local model frame and declared drawing units.
Read `docs/workflow/PRODUCT_INTAKE.md` for the exact scope and executed controls.

## Convert one solid and declare the port source

`bsa.cad_ifc` converts a selected single CAD solid into a separate unconnected
tessellated IFC fitting. It explicitly compensates native STL relocation and checks
original native volume/bounds/centroid, mesh closure and saved IFC triangles. Supply
source units, project namespace and conversion tolerances. `predefined_type` defaults to
JUNCTION. Explicitly select CONNECTOR for the connector path. Nested connector shells
require the sourced cavity contract in `docs/workflow/PRODUCT_INTAKE.md`, including
count and numerical containment/volume tolerances. This body has no inferred ports or
system placement and is not compatible with the source-parametric `tee_assembly`
contract. Saved IFC passage/clash and viewer checks remain required for their respective
claims.

For a converted CONNECTOR with actual source POINT nodes and a LINE axis, use workflow
`connector_ports` with `depends_on` on `cad_ifc` and an explicit source-node/placement
basis. It inherits the producer, preserves cavities and tessellation, and creates two
model ports. Use the resulting producer for `ifc_query`, `ids_check` with
`examples/ids/cad-connector-provenance.ids`, and `ifc_preview`. Never reinterpret CAD
node separation as installed pipe-end gap or reuse the three-port junction adapter. The
nodes do not establish bore, gasket, external connection or hydraulic applicability.
Require separate installation evidence and geometric joint checks.

Use `bsa.product_ports` for the separate source-anchored three-port placement path in
`docs/workflow/PRODUCT_INTAKE.md`. Select actual CAD LINE endpoints, linked same-source
passage probes and sourced rigid placement/grouping. Require outward support-plane and
probe coverage checks, saved port/provenance/world-body reconciliation and the fresh
saved-IFC passage/wall checks. It preserves stable product/port/group IDs but does not
establish physical coupling compatibility, external pipe connections or hydraulic
readiness.

## Inspect the placed product and its provenance

For a requirement-linked manufacturer chain, use workflow kinds `cad_ifc` then
`product_ports`, followed by `ifc_query` and `ids_check` on the placed producer. The
official MCP inventory supports fitting, port and logical-system minimum counts.
`examples/ids/cad-product-provenance.ids` checks information presence only. A
pre-placement inventory requires a fresh post-placement query with
`refresh_inventory: true`. Read `docs/workflow/PRODUCT_INTAKE.md` for the source
contracts and runtime options.

## Compare the junction and connector

For a sourced junction/connector pair, use workflow `product_alignment` with
`junction_from` on `product_ports`, `connector_from` on `connector_ports`, and a sourced
alignment basis. It composes actual saved bodies through upstream IfcOpenShell asset
append. It does not establish an installed joint or hydraulic connection. Inspect
`model_alignment_pass`, `calculated_checks_pass` and overlap-component locations
separately. An inventory of either input does not cover the combined model. Use a fresh
same-producer inventory boundary before downstream delivery.

If placement passes but mesh overlap fails, use workflow `alignment_native` with
`depends_on` on the alignment and an explicit AutoCAD runtime to investigate. It derives
the relative transform and original DWGs from the saved source chain. Do not add the
failed alignment to the diagnostic's `requires_pass` unless deliberately blocking
investigation. Ordinary release consumers must retain their pass gates. Native clear
plus mesh fail remains a failed comparison requiring review. Do not widen thresholds or
infer installed pipe-end spacing to make it pass. Native support requires equal declared
units and a proper rigid rotation. Full three-dimensional relative rotations are passed
through, while mirrors/scales are rejected. Read the workflow sections at the end of
`docs/workflow/PRODUCT_INTAKE.md` for schemas and evidence.

For standalone native investigations use `bsa.cad_joint`, which compensates DWG INSBASE
and verifies the actual insertion and body properties. Never manually equate INSERT
coordinates with a geometry transform. `bsa.cad_sections` retains primitive inventories
even when a mixed section fails annulus classification. A retained circle is not
automatically a bore. Preserve both native and tessellated findings and restrict
conclusions to the measured scope.
