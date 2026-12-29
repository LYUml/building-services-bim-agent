# Chart readings, fan vectors and mesh evidence

## Calibrate a raster chart and check round-duct readings

For a raster engineering chart, `docs/workflow/RASTER_CHART_POINTS.md` provides a pinned
MIT upstream axis converter for explicitly selected pixels with units, held-out ticks
and declared pixel bounds. Use the host-selected project workspace. Inspect the original
image and record point identities. This does not separate overlapping black curves,
validate image derivation or provide accepted chart readings. Do not substitute equation
replay for an original requested graphical method.

After explicitly identifying manual round-duct chart points, use
`docs/air/ROUND_DUCT_CHART_CHECK.md` to replay source points and compare the declared
diameter/air conditions with the existing friction engine. Preserve center differences
and non-overlap. Endpoint-range overlap never clears curve identity, graphical method
coverage, physical applicability or the full sizing requirement.

## Verify vector extraction and interpolation

For the reviewed TCF source vector extraction use `adapters/pdf2plot/README.md` and
pinned `scripts/bootstrap_pdf2plot.py` / `scripts/extract_tcf_vectors.py`. Preserve six
disjoint native LINE paths, source tick/speed labels, unchanged upstream log export and
independent reconstruction. Extracted points remain research-only until
source/digitization/interpolation uncertainty and operating applicability are resolved.
CSV precision checks are not fan-performance accuracy.
`scripts/check_tcf_interpolation.py` reopens the native source and analytically bounds
physical-linear versus native log-log segment interpolation. Keep this separate from
endpoint/source/manufacturer uncertainty and operating-point sensitivity. A small
interpolation difference alone cannot release a curve. For research-only operating
sensitivity use `scripts/run_tcf_curve_research.py`. It reopens source points, uses
unrounded native coordinates and bounds chord interpolation with independent lower/upper
fan solves. Keep synthetic duty/viscosity/K explicit. Pending
manufacturer/source/installation uncertainty keeps wrapper
`calculated_checks_pass=false`. Never promote endpoint calculation success to
product/design acceptance.

## Inspect wall layers in a native CFD mesh

For native CFD mesh evidence, see `docs/simulation/OPENFOAM_IMPORT_PRECISION.md`. Mesh
OK and intermediate added-cell percentages do not prove wall layers. Bind actual
nSurfaceLayers and patch face counts to source hashes and screen them separately with
`openfoam_mesh_review.assess_layer_coverage`. Face-count coverage does not clear wall
area, actual first height, yPlus or pressure. Use the pinned upstream native dictionary
reader. Do not invent layer values.
