# Cable bends, continuous routes and drawings

## Represent the bend and its tangents

For solid round quarter-circle cable envelopes use `docs/power/CABLE_QUARTER_BENDS.md`
and `quarter_cable`, with standard IfcRevolvedAreaSolid, independent exact three-point
ArcIndex, true arc length, proper rigid 3D frame and outward end-port Z normals. The
synthetic author supports `--body-kind mixed-revolution` with explicit `quarter_bends`
source data. Do not route these solid envelopes into hollow pipe/bore/loss adapters.
Unsupported angles, profiles or composite paths must remain unresolved rather than be
approximated by chords.

For the scoped continuous cable reader see `docs/power/CABLE_CONTINUITY_TRIAL.md`. One
quarter revolution with an outgoing tangent extrusion and optional incoming tangent
extrusion is supported, with exact independent composite Axis pieces and native UNION
checks. Require saved connected-solid/analytic checks, endpoint port normals, source
anchors and true full length. Include the composite line in bend-limit coverage.
Synthetic fixture modes quarter-straight and straight-quarter-straight require exact
`tangent_extensions_m` and, for the latter, `lead_extensions_m` maps. Composite
primitives are authored in a common local frame and source-rigid-placed together. Retain
the initial rotated NotManifold failure and verified fix.
`run_continuous_cable_demo.py --lead 1.2` exercises the three-piece numerical path.
Physical route drawing supports both scoped planar forms with independent
saved/native-export audits and same-model workflow gates. Full
multi-bend/product/installation acceptance remains pending.

## Check product limits on this revision

Before claiming a cable bend meets selected product requirements, use
`docs/power/CABLE_BEND_LIMITS.md` and its saved native product/source/condition checks.
Geometry validity and R>a do not establish a manufacturer minimum. Product metadata
edits are model revisions, so preserve source documents and rerun the intended
same-model study/gates. The read-only command will not populate metadata or infer a
radius datum. Full product selection and installation acceptance remain pending.

Workflow `three_phase_bend_limits` registers the declared bend comparison on the same
numerical producer and exact IFC/binding bytes. Source/condition metadata must belong to
that revised model. Regenerate the model-derived study after edits and require the check
before drawing. Failed or unknown limits block release. The repeatable runner adds
synthetic source-backed fixture metadata only, not manufacturer-approved hardware.

## Draw the route in context

For a selected single continuous quarter-plus-tangent cable's planar geometry drawing,
use `docs/power/CABLE_ROUTE_DRAWINGS.md` and `bsa.cable_route_drawing`. It first
requires the saved electrical IFC reader's native checks, then emits true ARC/LINE axes,
OD outlines and nonassociative LINE/TEXT dimensions with the actual cable GUID. Reject
nonplanar/oblique projections. Workflow `cable_route_drawing` inherits an IFC-derived
study, explicit exact same-model IFC/binding, settings/`native_settings`, and mandatory
bend plus coordination pass gates. It rechecks study/check artifacts before native
output. `bsa.ifc_native` accepts `BSA_CABLE_AXIS` for fixed-scale native
reopening/plotting. List omitted elements and review actual PDF. Technical pass is not
coordinated installation acceptance. Standalone output carries no workflow release
authorization.

The verified cable route drawer/auditor supports lead-quarter-tail geometry. Preserve
the incoming start and its separate axis/OD/dimension graphics. Independent auditing
must reject an omitted lead. The native scale reference remains the tail's unique
`BSA_CABLE_AXIS` LINE, while the lead uses `BSA_CABLE_LEAD_AXIS` with the same cable
GUID. The synthetic runner accepts `--lead 1.2` together with
`--route --include-obstacles`. Fixed-scale sheet fit, same-model checks, native readback
and actual PDF review remain mandatory. See `docs/power/CABLE_ROUTE_DRAWINGS.md`.

For source-box context in `cable_route_drawing`, optionally declare obstacles with the
same sourced inventory used for native append. `bsa.obstacle_projection` checks exact
native box identity, provenance and saved bounds. Complete physical cable/box coverage
is mandatory in this mode. The drawing shows actual projected rectangles and
omitted-axis depth intervals, not fabricated coplanar obstacles. Projection overlap
never replaces same-model 3D coordination. Inspect the actual PDF and retain full
installation review. The synthetic runner supports `--route --include-obstacles`.

## Audit saved and exported drawings

Cable route delivery audits actual saved DXF entities through `bsa.cable_route_audit`
against already source-checked geometry, including true arc/OD/straight,
dimensions/notes, IFC identities and model/plot visibility flags. Workflow repeats the
audit on AutoCAD's reopened/exported DXF. Never supply invented expected geometry or
treat writer flags as audit evidence. Preserve actual PDF, crowded-layout, font and
installation review separately. See `docs/power/CABLE_ROUTE_DRAWINGS.md`.

Cable route text placement uses whole ezdxf text boxes and the saved/native-export
auditor checks bounded outward dimension regions, text/text and text/LINE/ARC-box
interference. Preserve exact source dimension graphics and notes. Don't bypass a
crowded-layout failure by trusting a writer flag or widening physical tolerances. Font
boxes are approximate and ARC-box rejection is conservative. Actual native PDF review
remains required. The `--quarter-turn` synthetic case is executed at an explicitly
chosen 1:25 scale (`docs/power/CABLE_ROUTE_DRAWINGS.md`).
