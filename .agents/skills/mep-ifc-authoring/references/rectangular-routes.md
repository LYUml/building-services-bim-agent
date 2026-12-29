# Rectangular ducts, selection and drawing checks

## Build and bind straight sections

For axis-aligned hollow rectangular straight ducts, use `bsa.bim` with the explicit
rectangular scope/`body_shape` in `docs/air/RECTANGULAR_AIR_NETWORKS.md`. Require
independent internal width/height/thickness and a matching outer envelope with
end-face-centre ports. Saved profile/metadata/placement and native through-bore,
connected wall, mass and port-axis checks are executed. This straight-body check covers
sharp corners only. Bends, transitions, junctions and hydraulic binding need separate
checks. Do not call an envelope box a hollow duct or infer fabrication/installation
acceptance from this geometry check.

For source-defined rectangular straight duct chains bound to pressure analysis, use
`rectangular_network_binding` with project/model/binding per
`docs/air/RECTANGULAR_AIR_NETWORKS.md`. Omit duplicated numerical geometry. The adapter
derives source dimensions/port lengths, independently verifies saved native wall
profiles and reconciles directed saved ports before analysis. This binding alone does
not revise the model from a catalogue or resolve bend and junction physics.

## Revise a straight route from the catalogue

For catalogue-selected rectangular straight model revision, use
`rectangular_model_design` per `docs/air/RECTANGULAR_AIR_NETWORKS.md`. Require stable
`project_uuid` and separately sourced wall thickness per option. Reject outer-space
failures before selection. Preserve baseline/rejections, fixed world endpoints and saved
object/port GUIDs, then reauthor/reopen and repeat bound pressure. This revision applies
only to supported straight chains. Clashes, bends/junctions, fabrication and full
acceptance remain separate.

Gate rectangular selected-model delivery using `ifc_clash` with `depends_on` referencing
`rectangular_model_design` (or source-defined `rectangular_network_binding`). It reads
the exact native producer model and checks artifact pins before/after.
Unknown/replaced/changed evidence cannot pass. Use sourced clash policy and actual
represented context. Synthetic fan envelopes are not physical fan selection or
whole-building coverage. Keep downstream `requires_pass` and full drawing/engineering
review separate. See `docs/air/RECTANGULAR_AIR_NETWORKS.md`.

## Preserve bend geometry and piece losses

For native hollow rectangular 90-degree bend geometry, use `bsa.bim`'s explicit
rectangular straight/elbow scope and `docs/air/RECTANGULAR_ELBOWS.md`. Require radial
width, normal height, wall thickness, radius, signed perpendicular axes and actual
arc-end ports. Preserve native profile/revolution/arc/mass/centroid/port checks.
Pressure binding supports sourced per-piece excess K with matched section rolls/opposed
normals. No fitting K is inferred. Catalogue bend redesign remains unsupported.
Bend-plane curved DXF projection and independent saved-entity audit are implemented,
with native curved-sheet reopening, independent exported-DXF audit and visual PDF checks
executed for the synthetic lead/quarter/tail case (`docs/air/RECTANGULAR_ELBOWS.md`),
while real fitting applicability/fabrication and full engineering acceptance remain
pending.

## Verify a native sheet

For a supported rectangular outer-envelope sheet use `rectangular_drawing` with a native
rectangular producer, same-producer `ifc_clash` required gate, settings/sheet and
explicit AutoCAD CLI path. It uses actual saved rectangular profiles and complete
supported fan-envelope context, not circular size labels. Native reopen/scale checks and
actual PDF review remain separate. End-on/unsupported elements reject. See
`docs/air/RECTANGULAR_AIR_NETWORKS.md`. Do not label the diagnostic outline/notes as
full installation drawings.

Rectangular sheets independently audit actual saved and AutoCAD-reopened/exported DXF
entities against source-checked native bounds, axis endpoints and inside dimensions.
Preserve complete geometry/text/GUID and raw model-space/visibility/plot checks. Do not
substitute a writer success flag or invented expected records. Approximate font boxes do
not replace actual PDF review. See `docs/air/RECTANGULAR_AIR_NETWORKS.md`.

When fan-power scope is required, combine same-producer `rectangular_fan_regulations`
and `ifc_clash` in `rectangular_drawing` `requires_pass`. The executed synthetic native
delivery in `docs/air/HK_FAN_POWER.md` retains failed/unknown rule branches without
drawing folders. Drawing/native-export audits and actual PDF review remain mandatory.
This still does not prove real fan selection, inventory or full installation acceptance.
