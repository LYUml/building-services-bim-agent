# Spaces, facades and service openings

## Issue and verify builders’ work openings

For a builders' work opening issue, use
`bsa ifc-openings run source.ifc requests.csv --out issue` or MCP
`bsa_author_ifc_openings`. Issue one row per authorised wall and service pair with
columns `mark,wall_guid,service_guid,shape,clearance_mm,basis`. The tool derives the
outer service size and setting-out coordinates from the IFC and creates a revised model,
CSV and editable wall elevations. Use `bsa ifc-openings verify` with the same inputs or
`bsa_inspect_ifc_openings` for saved material/clearance and drawing checks. For a DXF
issue, verify the saved editable elevation and review its modelspace. For requested DWG
or plotted sheets, use host AutoCAD and inspect the actual PDF. See
`docs/bim/IFC_SERVICE_OPENINGS.md`. For an information-delivery audit use the `ids`
action with a fresh `--audit-out`. For independent geometry verification run
`bsa ifc-openings sections` with `--tolerance-mm` on the same issue.

## Read source rooms

For MOOSAS source rooms, use `bsa coordination rooms` or the combined room/terminal
workflow. The HVAC installation includes the BSA-maintained room engine.

## Model a building concept

For source-defined concept massing without equipment, use the explicit concept-space
scope in `docs/cad/CONCEPT_SPACES.md` and `scripts/run_public_massing.py`. Require
sourced storeys, gross-footprint basis and native saved geometry/provenance checks.
Never add fake MEP to satisfy input requirements or equate space boxes with thermal
zones, net area, facade/window geometry or completed building design. Keep all original
brief obligations and performance/delivery gates pending until implemented and verified.

For a unified concept BIM task, optionally supply `concept_layout` settings with exact
source, `window_wall_ratio` and `layout=centered-equal-fraction`. The saved-IFC handoff
is inventoried under the task concept-layout directory. See
`docs/cad/CONCEPT_SPACES.md`. This is draft geometry only. Retain source obligations,
material/glazing and native simulation/delivery checks.

## Revise the facade

For native concept facade revisions use `bsa.concept_facade` per
`docs/cad/CONCEPT_SPACES.md` with exact original concept IFC/source/layout and explicit
sourced thickness decisions. It creates real void/filling relationships and preserves
original records. Require reopened through-hole topology/corner/volume checks and source
identity. Window bodies remain envelopes, not rated glazing/frame products. Do not infer
thermal boundaries or completed architecture. The standalone command leaves workflow
inheritance and full performance/delivery pending.

For the registered `concept_facade` workflow, `depends_on` must identify the earlier
concept `bim` task with `concept_layout`. Supply explicit thickness decisions in
`basis`. Do not supply replacement model/project/layout. Downstream supported IFC
consumers inherit `facade.ifc`. Retain artifact pins and scope restrictions. See
`docs/cad/CONCEPT_SPACES.md`.

## Cut and plot storey sections

For source-bound concept facade material cuts and all-storey native sheets, use
`bsa.concept_section` per `docs/cad/CONCEPT_SECTIONS.md`. Require matching native
facade/original geometry/layout/thickness plus explicit cut/text/scale decisions.
Preserve actual mesh-plane/polygon/analytic-area checks and independent
saved/native-export audits. Native DWG release requires AutoCAD reopen and actual PDF
review. DXF-only stays `native_reopen_pass=false`. These are concept sections with no
completed room program/MEP/products/site north, not full architectural/installation
acceptance.

For `concept_section`, set `depends_on` to the earlier `concept_facade` and provide a
sourced drawing basis. Original model/layout/thickness are inherited. The workflow
rejects replacement and runtime fields. Without `--autocad`, the task stays pending and
produces no drawings. A failed native reopen fails the task. Retain native producer pins
and actual PDF review. See `docs/cad/CONCEPT_SECTIONS.md`.
