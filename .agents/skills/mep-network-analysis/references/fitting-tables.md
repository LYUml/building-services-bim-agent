# Fitting data, reference velocities and table applicability

## Bind the source and inspect missing data

For external source/manufacturer rectangular fitting tables, use `duct_fitting_data`
with basis and `depends_on` referencing the saved `duct_fitting_chain`. Read
`docs/air/DUCT_FITTING_DATA.md`. Bind exact product/native body/path/reference-port
identities and hash-pinned source documents. Native quantities supply the queries. Null
support cells and bounds remain pending, never clamped or extrapolated. Keep negative
coefficients signed and parallel paths separate. A complete numeric table set or
declared applicability/friction note cannot accept full pressure.
Physical/transcription/friction/boundary review remains pending and required downstream
consumers must stay blocked. Do not publish licensed/private tables.

Use `data-requests.json` and the `workflow_status` `engineering_data_requests` queue to
acquire missing data. Each unique path preserves saved geometry source and
classification, actual owned-port quantities and affected outlet identities. Retain the
upstream plan's complete requirement context and original states separately from
declared local dependencies. Interpolated results still require physical review. Changed
model/source/generator evidence requires a fresh study.

External fitting tables may declare native quantity conditions with explicit
minimum/maximum bounds. Failed conditions stay pending with a null coefficient.
`deflection_deg` comes from actual inward-inlet/outward-outlet world port axes. It is
not a transition's wall opening angle. Record partial geometric checks without accepting
full method applicability. Follow exact source cross-references. A supported main-path
table does not resolve that fitting's unsupported branch.

## Reconcile references, tees and bends

For comparing coefficients with different actual port references, use `loss_reference`
per `docs/networks/LOSS_REFERENCE.md`. Preserve signed pressure. Validate owned ports,
same transition flow and common density convention. Reference normalization cannot
select a physical correlation or complete fan duty. Current reference correspondence
uses relative-only arithmetic checks and rejects nonzero underflow. Do not reinterpret
failed small values as zero. Keep old method-bound receipts historical after a guard
change.

For saved equal/reduced sharp rectangular tees, use the explicit selection and literal
branch-profile reconciliation in `docs/air/RECTANGULAR_TEE_PROFILES.md`. Do not feed
crosses/compound junctions into this reader, assume the branch matches the main bore, or
treat profile replay as complete network/MCP acceptance.

For native rectangular quarter-bend source queries, use `duct_elbow_quantities` through
`source_fitting_data` per `docs/air/DUCT_ELBOW_QUANTITIES.md`. Read actual radial W,
normal H, profile/Axis radius and source hydraulic Reynolds. Never infer a round
diameter or skip angle/Reynolds corrections. Source plateau versus bounded-grid
interpretations must be explicit, and complete physical/friction/interaction and
pressure acceptance remains pending.

## Match a transition and the actual flow direction

For centred rectangular transition source matching, use `transition_geometry` in the
fresh chain product/data-request records. It provides native taper length, separate end
straights, width/height opening angles and outlet hydraulic-diameter ratios. These are
available as transition-only table quantities. Preserve reversed flow and mixed
width/height change classes. Boolean bore extensions are not physical length, and a
major angle is not both plane angles. Reject unavailable quantities on tees. Native
geometry still needs applicable source/product/regime evidence. Hydraulic diameter alone
does not authorize a circular correlation.

For published/manufacturer transition tables, declare `transition_flow_change` from the
source coverage for the actual path. It must match the fresh native class of
contraction, expansion or `mixed_width_height_change`. Missing declarations remain
`source_applicability_required`. Wrong ones remain `native_condition_failed`, with no
coefficient. Do not substitute net area reduction for mixed width/height geometry.
Synthetic controls may omit the source declaration but never establish physical
acceptance. Matching this one guard cannot clear the remaining method review.

For transition sources with a common width/height opening angle, inspect both native
angles and use `taper_angle_difference_deg` in declared conditions where appropriate. Do
not substitute `major_taper_angle_deg` for a source's equal-angle geometry. Bounds used
for software alignment are not regulatory or fabrication tolerances. The source
conditions still require explicit interpretation.

For centred transition source tables, declare `transition_family` when the diagram
requires one-plane or equal-angle pyramidal geometry. See
`docs/air/TRANSITION_FAMILY_CHECK.md`. For a conditional equal-angle contraction query
and independent controls, read `docs/air/TRANSITION_SOURCE_QUERIES.md`. Keep inlet A0/V0
reference and tentative source-region caveats. A matching geometry is only a candidate.
Never substitute maximum angle for family matching, silently repair ambiguous source
headers, or discard tentative contraction-data caveats.

## Isolate research and end-straight studies

For a pinned python-hvac contraction data-only crosscheck, use `contraction_candidate`
per `docs/air/CONTRACTION_CANDIDATE.md`. This does not execute the upstream package or
accept its physical correlation. Require source/license pins, actual equal wall-angle
screening and bounded small-duct-reference inputs. Never feed probe coefficients into
production paths or collapse unequal angles.

For saved transition end-straight friction, `source_fitting_data` records a separate
developed-flow study per `docs/air/TRANSITION_END_STRAIGHTS.md`. Do not add it to
source-table or outlet-path totals without resolving station/friction inclusion and
physical development/interaction. Taper friction stays unknown.
