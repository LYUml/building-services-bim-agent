# Pipe and duct projections from saved IFC

## Choose a straight or coplanar route drawing

For segment schedules or projected pipe/duct diagrams, read `docs/cad/IFC_DRAWINGS.md`
and use `ifc_drawing` on the saved producer IFC. The adapter checks direct hollow
profiles against metre metadata and directed ports, preserves GUID links in the DXF and
lists omitted equipment classes. Inspect unsupported-segment errors and the preview. Do
not present centreline projection, analytic wall volume or successful DXF reload as an
installation drawing, material takeoff or native/printed acceptance.

For coplanar routes containing finite elbows, read `docs/cad/IFC_ROUTE_DRAWINGS.md` and
use `ifc_route_drawing` with saved IFC, original source model and drawing settings.
Require full physical-piece coverage, actual world bounds alongside hollow-wall/port
checks, and true circular arcs with OD outlines. The old straight-only adapter does not
acquire fitting coverage. Reject unsupported units/planes rather than flattening
geometry. Use `ifc_native` with a sourced straight reference and a window enclosing all
arcs/labels, then inspect the actual PDF separately. Generic OD outlines do not
establish manufacturer, support/joint, BIM-viewer or full installation acceptance.

## Reconcile annotations and verify the native plot

Inspect `annotation-layout.json` and the actual sheet as well. Outward OD stubs and
conservative OD/prior-leader obstacle checks must reconcile to the saved DXF. An
unproven bounded search is a drawing failure, not permission to revert to a crossing
leader. Graphic margins are derived from text height and must not be treated as
engineering clearances. Use `docs/air/ELBOW_RISER.md` for the independent
negative-quadrant elevation and its failed visual/low-supply controls. Do not inherit
its scenario inputs as measured project data.

For saved annotation QA read `docs/air/SAVED_ROUTE_AUDIT.md`. Require
`independent_saved_audit` after DXF reopen. It checks actual linked lines/text, source
anchors, obstacle/pair/self intersections and dimensions without trusting planner flags.
Require linked annotation visibility flags to pass, including raw paper-space markers
before reader normalization and on/thawed/plot-enabled layers. Layer locking is
permitted. Use `bsa.route_drawing_qa` to recheck an existing native export against
actual source IFC/model/settings and the layout record. Flags do not prove visible
pixels. The audit does not replace full native body identity, glyph/legend inspection or
PDF review.

For native delivery of that diagram, use `ifc_native` with an explicit sheet
window/scale and reference IFC GUID, supplying the local AutoCAD path through the
workflow CLI. Check the independent DWG reopen geometry and complete model/XDATA
identity audit, then inspect the actual PDF and keep a hash-bound visual record. A
numerically correct reference length does not establish equipment/fitting detail or
complete sheet acceptance.

## Produce multiple views from a saved model

For a three-axis model, read `docs/bim/IFC_VIEWS.md` and use `ifc_views` plus
`ifc_views_native`. Source two/three distinct axis planes, unique GUID callouts,
symbolic end-on size and each sheet's nonzero reference/window/scale. Require every
segment in every view and a nonzero axis somewhere. Do not drop end-on segments or treat
symbol size as bore. Inspect all merged PDF pages after native reopen/per-page scale
checks and keep a separate source-bound review. Hidden lines, overlaps, finite
fittings/equipment and complete installation sheets remain pending.

For drawings of a supported circular-profile common model, use `ifc_views` with
`depends_on` referencing `module_authoring`, then `ifc_views_native`. The source is
resolved from the verified model-artifact payload. See
`examples/modular-drawing-plan.json`. Native AutoCAD reopening and per-sheet scale
checks must execute, then inspect every actual merged PDF page. Existing
pipe-only/profile/label restrictions and
hidden-line/fitting/equipment/hydraulic/installation gaps remain explicit.
