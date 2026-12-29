# Building cases and retrieval

[Reuse survey](../REUSE_SURVEY.md)

## Partitioned rooms and annual comparison

* Reused BSA field space polygons, glazing attribution and the pinned fluids interpolation used by the existing terminal module. The prior annual rectangular envelope cannot represent these room polygons. New service in `src/bsa/roomair` uses the existing Windows EnergyPlus 25.2.0-cf7368216c installation, expansion utility and native completion audit. It fixes explicit flow at each fan, unit and coil, checks each against SQL and accounts for every hour, meter and room. The documented unwritten SQL flags exception remains visible. No patched simulation results.
* Incorporated the MIT [pythermalcomfort](https://github.com/pythermalcomfort/pythermalcomfort/tree/d5aab373285c0c65ff3495378036986360354067) Fanger kernel, PPD transformation, applicability checks and SI conversion into `comfort.py`. See adjacent `upstream.json` for pinned original file hashes and changes, and `comfort.LICENSE` for the original notice. NumPy replaces the runtime compiler. Across 204 dry bulb, clothing and speed combinations the maximum absolute PMV difference against the frozen scalar source was zero. Occupied hours outside applicability remain in the denominator. Relative air speed is an assumption, independent of diffuser neck velocity.
* [Swiss Dwellings v3](https://zenodo.org/records/7788422) by Matthias Standfest et al., Archilyse AG, CC BY 4.0. Field extractor changes include metric room identifiers and coordinates, inferred exposures, simplified thermal surfaces and redistributed glazing. Source heights may include defaults. [Daikin UK performance](https://www.basildonacr.co.uk/wp-content/uploads/2023/11/FDXM-F9-RXM-R-Datasheet.pdf#page=2) and [Titus horizontal TMRA](https://www.titus-hvac.com/file/827/TMRAperf_diffusers_2017.pdf#page=1) supply selected numerical facts for the task. References, file digests, assumptions and units in `benchmarks/roomair/brief.json`. No permission to redistribute product sheets, standards or weather is assumed. The [Zurich comparison weather](https://climate.onebuilding.org/WMO_Region_6_Europe/CHE_Switzerland/) is a separately provided input. The 25 model uses the documented medium tap to stay within generic DX flow bounds. Fan curves and non-isothermal throw require evidence.
* Development building 14870. CLI design-room-air produced seven selections. Each of three runs reconciled 8760 hours, 12 months and annual totals with zero EnergyPlus warnings. At 22 C, 4/7 rooms met the project PMV and PPD hour threshold, at 22.8 C 7/7 did. Electricity was 12867.38 and 13430.57 kWh respectively. Changing SHGC from 0.45 to 0.31 at 22.8 C increased it to 13558.55 kWh. Served areas only, imposed climate, idealized interzone boundaries, single-speed curves. No calibrated prediction or construction approval. Regression cases in tests/test_roomair.py include missing hours, product and throw limits, coordinates, comfort and bad weather.

## Independent roof plant validation

[Final comparison](../../benchmarks/plant/RESULTS.md) and [machine-readable results](../evidence/plant-final.json).
The installed source freeze `5a8ff2be7458ca5919043dca9af2c5c6a7e6fc8e`
excluded 84 prior candidate sites. Three new building types were selected before design.
Both arms passed 65/65 checks and reopened all three coordinated issues. The direct MCP
calls independently passed 65/65 with the same selected specs as the assisted jobs.
The three direct files were issued separately. Each cohort included 199 editable
MEP objects, 40 full paths and six visually reviewed AutoCAD plots. This validates
the bounded air-side design method. The shorter layouts increased required terminal
reach. Equipment selection, measured comfort and building approvals remain open.

No further third-party source was added. Reused [the existing port check](../../benchmarks/plant/trace_control.py)
on nine native issues, including the three direct ones. The clean package installed its
own dependency environments and used the licensed Autodesk hosts. Focused application,
MCP, IPC, field and coordination tests passed 60 cases and 199 subtests. The reference
library case that patches the entire environment was isolated in a separate test process
after a Windows empty Git configuration value disappeared on restoration. The CadQuery
check used the setup-provisioned interpreter.

## Frozen replication and direct product replay

[Per-answer checks](../evidence/plant-replication.json) at `4f1a9ce` cover three existing
Berlin shells. The inferred open plates, occupancy and new roof plant were study
conditions. Codex with BSA and stock Codex both passed 69/69. Six native RVTs,
14 DWGs and 44 report pages were checked, with 96 physical terminal routes.
Cumulative design time was 629.25 versus 889.32 seconds. Duct lengths totalled
172.6212 and 179.7353 m. The workshop required an agent-authored solution after
the direct BSA command rejected a box. The office layout was also adjusted.

[The revised command](../workflow/ROOFTOP_HVAC.md) was then invoked without a submitted
proposal at `5a8ff2b`. Three replays passed 69/69, reopening all three models, seven
new DWGs and 22 report pages. These are known cases. No host edits or UI interventions
during either set of jobs. The independent [route check](../../benchmarks/plant/trace_control.py)
uses standard Python only. It walks reopened port observations and checks ordered
pressures, direction and balance. It also rejected four altered records on a
development model. This extra check did not alter the anonymous grades.

## Independent placement at recessed facades

A separate direct MCP call at `4f1a9ce` failed on a recessed workshop. A uniform
640 mm inset could put a junction beyond one face even where the terminal fit.
Reused the existing Shapely and NumPy engines, the station fabrication interface and
the network and pressure validators in [plant](../../src/bsa/plant). No new third-party
source or model output embedded. [stations.py](../../src/bsa/plant/stations.py) checks
opposing half-strip polygons and takeoff and outlet envelopes independently. It
offers reach, central and compact arrangements at several shaft positions.
The ranking uses length, surface, static pressure and displacement scaled by strip
width and depth. These are screening heuristics. Supply throw and comfort are open.

On previously seen inputs the new solver passed 69/69 checks on the three new plates
and 92/92 on the four earlier plates, using the current independent judge. The new
three proposals used 81.35, 20.77 and 56.68 m between duct faces.
`tests/test_plant.py` passed seven tests including mirrored synthetic recesses, a
shorter route against central stations at no increase in maximum static, and rejection
of an impossible reach. The check made no change to the second frozen comparison.
See [the next trial](../../benchmarks/plant/PROTOCOL.md) for the independent replication.

## Native plant replication gate

[First lock and post-run controls](../evidence/plant-pilot.json). Revision
`ea9865f411640bc2ef1061a9ec545d43064c27f1` was installed with a clean Setup.cmd.
The first independent referee clipped some west facade at a nominal strip edge. Its raw
counts are invalid evidence for a superiority claim. Recalculation for both arms found a
15 m³/h building deficit in the stock office plan. Five of the six original plans issued.
The industrial OSM tag conflicted with a municipal office record for site 125208759.
An industrial supplemental pair was locked separately before running either group.
Both supplemental operators stopped at a 2.76 mm endpoint-sum offset. Its BSA design
command failed, and Codex provided its own plan. No submitted answer was overwritten.

The [replication protocol](../../benchmarks/plant/PROTOCOL.md) excludes all 41 distinct ways
queried during this selection. It requires evidence for actual use, local geometry translation
before computing orientation, and independent area and facade closure checks. `plant.sheet`
now dimensions the two actual extrema. Native drawing errors in the first run reached
1.31 mm. A fresh two-floor control showed 0.00 mm at both extremes after correction.
The revised package binds instance airflow, compares symmetric endpoint setbacks and checks
schedule completeness. The retail control measured 71.7954 m between duct faces, including
weather and shaft segments. Both revised AutoCAD plots were visually inspected.

The three physical controls in `benchmarks/plant/controls.py` ran on the revised development
model. The equivalent safe operator and a second DWG-to-RVT check are retained in
`benchmarks/plant/operator_native.py` and `supplementary_readback.py`.
The recalculation and controls are separate from the frozen design grades.

## Residential drawing replay and editable air quantities

Further development on the same three former residential cases samples usable wall strips at
up to 32 intervals and refines the air terminal grid in `field/design.py` and `field/search.py`.
The wall-opening and minimum-distance filters remain in force. `field/transfer.py` assigns
local T marks to proposals. Both the coordination drawing and report now use those identifiers.
No third-party code was added. This follows the earlier assisted-routing reuse record below.

The existing 503 independent checks passed again. 963, 17042 and 2085 used 164.14, 69.57
and 91.17 m respectively, 324.88 m total with 17 turns. The three IFC readbacks found
147 segments, 294 connections and zero schema errors. All 14 floor-unit DWGs reopened
in AutoCAD. Reviewed all 14 A1 plots, matched 19 T marks and free areas in native exports,
and balanced each room within 0.01 m³/h using the transfer ledger. Survey and approval of
the free paths are still open. The three field cases are now development material.

Revit 2027 development controls used a dedicated duplicate of the retail rig. Changing a
terminal type could create an unmarked fitting. The reviewer now names the unknown neighbour.
AssignedFlow rejected a write on a fixed connector. The existing Autodesk API integration now
binds the connector flow to an editable instance parameter. The saved control retained 12115 m³/h
at VS2 while BS11 and BS21 changed from 1810 and 1795 to 1795 and 1810 m³/h.
Physical disconnection at S11, a false label at S11 and equal-total swapped duties each failed
review after reopening. Job processes exited normally. These controls test the checker independently
of the blind design submissions. `tests/test_plant.py` covers missing references and locked duties.

## Physical supply and extract from rooftop plant

The earlier dwelling workflow stops at a service interface. The new `bsa.plant` package uses a
packaged all-outdoor-air heat pump with balanced sensible heat recovery. It is scoped to open-floor
refurbishments. No recirculating, process, combustion, smoke-control or wet distribution service is inferred.

* [ht/hx.py](https://github.com/CalebBell/ht/blob/85e0ee686ec91b35919925fd31d73d140a9de135/ht/hx.py#L322-L329)
  by Caleb Bell, MIT, revision `85e0ee686ec91b35919925fd31d73d140a9de135`.
  Adapted only the independent counterflow branch for the two balanced streams in `recovery.py`.
  Retained the unmodified notice in `ht.LICENSE` and both original SHA-256 values and changes in
  [upstream.json](../../src/bsa/plant/upstream.json). Tested unity, unequal capacity rates and invalid states.
  No third-party equipment tables. Reused BSA's existing PsychroLib moist-air code and the pinned
  fluids Colebrook engine. Inputs in [brief.json](../../benchmarks/plant/brief.json) are trial project conditions.
* Native ducts, editable fitting and terminal families, real supply, return and weather systems, walls,
  pierced slabs, views and schedule are issued via the installed Revit API and pinned private runner.
  [native.py](../../src/bsa/plant/native.py) compiles data for the fixed command in `_revit.py`.
  [readback.py](../../src/bsa/plant/readback.py) validates both physical references, direction, flow,
  size, origin, edit rollback, tags and every terminal path against the submitted design.
  AutoCAD remains the existing drawing-document adapter. No host binary redistributed.
* Development shell [OSM way 118861198](https://www.openstreetmap.org/way/118861198),
  © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0.
  Height and floor count from [Berlin Environmental Atlas](https://daten.berlin.de/datensaetze/gebaudehohen-umweltatlas-wfs-d918088d),
  dl-de-zero 2.0. Geodata and native files are separate from the source licence.
  Floor spacing, new penetrations, site access and roof capacity need confirmation.
* A development probe with two connected ends gave zero flow until a mechanical system and calculated
  source were assigned. The first full trial exposed a return main with the right quantity and wrong
  classification. Rebuilding with explicit system types resolved it. A dedicated development instance
  required one Windows accessibility acknowledgement of off-axis outline warnings. The private command
  now journals those warnings and IDs, rolls back errors and rejects unexpected warnings at review.
  An early plotted title collided with the frame. The revised layout passed both plot inspections.
* 2026-12-13, MCP `bsa_design_plant` then `bsa_issue_plant`, two occupied floors, 8 zones,
  12115 m³/h, 77 editable objects, 38 physical ducts, 16 complete paths, two native DWG reopenings
  and seven PDF pages read back. Both 50 mm controls measured 49.996 mm. The job exited with code zero.
  RVT SHA-256 `6101a59ceb2e753569517e7d698bbd321fc836e0b32e70ef806f5a0100dd7f62`.
  Performance PDF SHA-256 `5b6e22c6fff4e26d739ffe5cd773e65be1d4cadb94478454dcc4516069d49755`.
  Regression command `python -m pytest tests/test_plant.py`. The physical readback and plot
  results do not certify the building, fittings or products.

## Generalising assisted residential repairs

The 2026-12-13 development replay uses the former [paired inputs and unchanged checks](../../benchmarks/field/RESULTS.md).
The author's own BSA-assisted scratch work from that run informed this change.
Case 3 route.py (SHA-256 `8765a6395f0336ad703d371376b50deffccab9f2e1622f85f9db332adf3c6ed9`)
and finalise.py (`a15b94136b700e5d17256abb7a35bceee73076772eb7a1bb0357a2eb95f7ccf8`)
supply the vectorised visibility and adjacency sampling in `bsa.field.search`.
Case 2 refine.py (`dc164c86667432f57b779c7f42995c3d2b830f5473c2fe55936ab4cf173bda45`)
informed endpoint variation. No case IDs, plans, input geometry or sampled answers are embedded.
BSA now tests several hub placements, a bounded neighbourhood of the retrieved seed, usable wall strips,
and inset visibility vertices. Exact branch envelopes are checked against other branches in each service plane.
The 2.85 m search limit and strip dimensions are coordination heuristics. Throw and coverage need review.

`bsa.field.transfer` uses integer min-cost flow on the existing pinned NetworkX engine. It prices door
adaptations, inferred open passages and possible internal grilles separately. It then rechecks the rounded
additional free areas on a fresh capacity calculation. Obstructed, protected and unexplained gaps cannot
supply a new path. Provide known protected room, wall and door IDs in `air.protected_ids`.
All added paths need a survey and fire, acoustic and structural agreement. No new downstream licence.

| MCP bsa_design_building, then benchmarks/field/judge.py | Checks | Branches | m | Turns | Projected residual m³/h |
| --- | ---: | ---: | ---: | ---: | ---: |
| 963 | 130/130 | 40 | 170.51 | 13 | 0 |
| 17042 | 162/162 | 48 | 81.37 | 0 | 0 |
| 2085 | 211/211 | 59 | 95.71 | 8 | 0 |

The 347.59 m sum includes both hydronic legs. The middle case is still 1.89 m longer than stock.
The earlier 408.37 m assisted design had five fewer bends. The 503 prior checks do not score transfer.
Supplementary tests cover blocked paths, openings, protection, missing evidence and balance.
Ran `python -m pytest -q tests/test_field_design.py tests/test_field_issue.py tests/test_field_physics.py` (11 passed).
These are in-sample design regressions. The original blinded results are unchanged.

## Dwelling field study results and reproducible checks

The [frozen study](../../benchmarks/field/RESULTS.md) and [redacted invocation and issue evidence](../evidence/dwelling-field.json)
separate the original six paired runs from two post-study presentation changes.
The existing AutoCAD reader and BSA MCP IFC port inventory were applied to both arms.
The supplementary contact list uses IfcOpenShell and Shapely on the saved centre lines.
These engines are pinned in the existing HVAC installation. No additional upstream
sources or private model geometry were distributed.

The three frozen CLI replays without agent iteration passed 495 of 503 checks.
Assisted design passed 503 and stock Codex passed 493. The first issuer completed
two of three buildings in each group. With the same plan bytes, a separate issuer
compatibility replay reopened six IFC models, 28 DWGs and six performance reports.
Design scores were left unchanged. Outstanding transfer, aperture and plant checks
remain explicit in the results. Nine field tests passed after the reporting changes.

## Apartment issue and frozen comparison method

The [IFC4 author](../../src/bsa/field/model.py) reuses the pinned IfcOpenShell runtime
and the distribution port conventions already used by BSA route inspection.
It reopens each branch, checks bore, loss, flow, physical reciprocal port edges and
takeoff ownership, checks placement and tessellates the saved shape.
The [two-view sheets](../../src/bsa/field/sheet.py) use the existing drawing document
contract with AutoCAD Core Console path guards, DWG entity readback and calibrated
plot checks. [Thermal reporting](../../src/bsa/field/report.py) reuses ReportLab and
PyMuPDF. There is no additional host plug-in, family library or UI automation.
The [study protocol](../../benchmarks/field/README.md) distinguishes these operations
from an RVT test, full plant or construction acceptance.

MCP `bsa_issue_building` regenerated development building 483 from the saved
proposal. The IFC reopened with 66 spaces, 105 runs, 210 reciprocal links and
zero schema errors. Six DWGs passed independent reopening with 2,112 corresponding
editable entities. All six A1 plots were inspected. The second apartment type
exposed an exhaust mark on a wall, corrected by testing the architectural ink
envelope and replotting apartment 12266. The performance PDF reopened with eight
pages. The revised plan tests disconnect a port, change a bore, change a duty
and refuse a stale proposal against a changed brief. Independent development scores
were 335/335 for 483, 358/358 for 1349, 308/308 for 17092 and 42/42 for 2980.
These examples must not be counted toward the held-out score.

## Dwelling distribution and independently checked retrieval

[Design](../../src/bsa/field/design.py) reuses the pinned Shapely geometry engine,
NetworkX visibility search and minimum cuts, BSA's [Darcy solver](../../src/bsa/_networks/network.py)
and its pinned fluids Colebrook implementation. All are already maintained or provisioned
within the project. The project-specific candidate ranking, radial containment checks and
door sizing live in [routes.py](../../src/bsa/field/routes.py). There is no extra solver checkout.
The apartment interface bounds this design. Local coil return, transfer openings, changes of
plant mode, facade connections and minor losses require review.

[Development screening](../../benchmarks/field/screen.py) tried 87 buildings, retained 613 unique
single-terminal room signatures from 58 buildings and preserved
[rejection counts and scope](../../src/bsa/field/screened.json). A unit must pass the separate
[geometric and hydraulic tests](../../benchmarks/field/judge.py) with room peaks checked by a
[three-node matrix solution](../../benchmarks/field/reference.py). A calculated door improvement
is allowed. Retrieval checks new clearances and does not copy a previous room's duties.
Run `python benchmarks/field/screen.py ARCHIVE OUTPUT` to regenerate from the base seeds.

On development building 483 the CLI `bsa coordination design-building` and stdio MCP
`bsa_design_building` agreed on 6 apartments and 105 runs. All 335 automatic checks passed.
39 out of 42 served rooms used unit-screened examples. The seven tests in
`tests/test_field_design.py` and `tests/test_field_physics.py` also cover a disconnected
route, misplaced airflow with an unchanged total, blocked balance and a revised brief.
This evidence does not establish installation suitability or blind-test performance.

## Dwelling geometry and seasonal design days

The residential tree commands start from project duties. The new [field modules](../../src/bsa/field)
derive outdoor air and room loads from a client brief and metric geometry. These calculations
do not replace project weather, a ventilation standard or a construction review.

* [RC_BuildingSimulator](https://github.com/architecture-building-systems/RC_BuildingSimulator/tree/97c1cdd72679de891e2a8526a991dc59234873bb)
  supplies the hourly nodal equations and setpoint interpolation. Credit the Department
  of Architecture and Building Systems, ETH Zürich in any research, as required by its amended MIT license.
* [PsychroLib](https://github.com/psychrometrics/psychrolib/tree/3066345dc8cf91bf59134147cf917f982c1fce13)
  supplies the SI saturation, humidity ratio and enthalpy kernels under MIT.
  [Source pins, original hashes and changes](../../src/bsa/field/upstream.json) accompany both complete licenses.
  The adapted implementations run locally without either upstream checkout. With the pinned
  files under rc/ and psy/, `python benchmarks/field/parity.py ROOT` reproduced all 100 RC
  states including ideal convective delivery and all 101 moist-air states from -40 to 60 °C.
* [Swiss Dwellings v3](https://zenodo.org/records/7788422) by Standfest et al., Archilyse AG,
  is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) geometry, separate from software licensing.
  Archive SHA-256 is 382e528fae3220b7747f4e6bc7d79261fee1b5d4d7902f18c548c0e6f22ef80a.
  `python benchmarks/field/library.py ARCHIVE src/bsa/field` produced 7,112 room profiles
  from 100 buildings on 100 development sites and 5,411 unique use/shape seeds passing
  reprojected 450 mm disk clearance. See [transformations and digest](../../src/bsa/field/rooms.json).
  These are architectural examples with generated seeds. No installed terminal, as-built
  service, confirmed headroom or engineering approval is inferred. The search excludes
  same-site and identical signatures and checks the proposed points again.
* [Daikin FWT data](https://www.daikin.eu/content/dam/document-library/installation-manuals/as/fan-coil-units/fwt-ct/FWT-CT%2CFWT-GT_R08019037507J_Installation%20manual.pdf)
  and Zehnder [Q350](https://www.zehnder.co.uk/en/indoor-ventilation/solutions/mechanical-ventilation-with-heat-recovery/zehnder-comfoair-q350-st/zehnder-comfoair-q350)
  and [Q450](https://www.zehnder.co.uk/en/indoor-ventilation/solutions/mechanical-ventilation-with-heat-recovery/zehnder-comfoair-q450-st/zehnder-comfoair-q450)
  are references for nominal points only. No manuals, product families or normative texts are redistributed.
  The trial client assumptions are separate in [brief.json](../../benchmarks/field/brief.json).

`python -m pytest -q tests/test_field_physics.py` passed four checks covering numeric
anchors, periodic loads, latent capacity shortfall, the site split, holes and spacing.

## Residential native issue and independent review

See the [source and host acceptance record](../evidence/residential-air.json) for both timed
planning runs, clean installation, reopened fault fixtures and subsequent diagnostic checks.

The [exercise and entry points](../../benchmarks/residential/README.md) reuse Revit 2027.3 through
the pinned private pyRevitRunner and native AutoCAD Core Console through cad_intake and
storey_sheet_check. Host content remains local. The BSD-3-Clause NetworkX 3.7 traversal
in `_bim/port_paths` checks reachability separately at the equipment interfaces. Geometric
checks distinguish curve taps on the duct skin from ordinary end contacts. Authoring, branch
revision, local-search moves, intersection volume checks and report generation are BSA source
under `_air`, `_bim` and `_cad` with the residential prefix. The PDF uses the pinned ReportLab
dependency. No additional upstream code or manufacturer documents were copied.

The stock and assisted proposals, original default and refined default all passed grade.py
using the same survey. It rejected a broken physical contact, a wrong distribution preserving
total flow and a stale label. The refined issue retained 83 identities, 15 terminal paths,
an editable 2,075 to 2,325 mm dimension, 45 schedule cells and 15 plan notes after AutoCAD
reopening. Both refined AutoCAD plots were visually inspected. One cupboard returned by
the Revit intersection filter had zero positive intersecting solid volume. The 15 nonzero
partition contacts are held for review. The independent native reader matched all 14 supply
terminals to their expected rooms. The return grille on the boundary stays unassigned in the case
index. The tested host recipe is scoped to the sample and the specified change.

## Setup geometry starter set

The HVAC profile now runs `bsa.knowledge.starter` inside the installed interpreter.
It uses the already registered [buildingSMART community sources](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08)
and their fixed LFS hashes in `knowledge/case_samples.py`. BSI (2020), Medical-Dental Test Files
and Duplex Apartment Test Files, CC BY 4.0. Original files are downloaded locally. Derived room
and supply-pair checks use the existing IfcOpenShell and BSA geometry readers. Reopening the two
indices yielded 263 and 42 rooms respectively, with 13 and 0 admissible pairs at geometry grade.
No reviewed flow, product approval or engineering acceptance is implied. The eight direct zones
on the residential floor had no eligible layout match. The design recalculated from the brief.
An explicit project library remains authoritative. The starter and setup tests include selection,
hash rejection and preservation of existing data.

## Residential preliminary air design

The operator and independent planning runs share the [frozen brief](../../benchmarks/residential/order.json)
and the [exchange requirements](../../benchmarks/residential/work-order.md). The supply layout, single
offset search, transfer grouping and equal-weight comparison in `_air/residential_*.py` are BSA code.
Existing sources reused in place include MOOSAS (room boundaries), the MIT hvac-fitting-loss SI
section functions (revision 5158848, see `_air/section_duty`), BSA air_load and air_tree_flow, the
pinned fluids Colebrook solver through network.friction_factor and Shapely polygon predicates.
Source, attribution, hashes and modifications remain with each prior integration. No new external
repository or CAD path generator is required. The [GMCAIR 4KTA table](https://www.gmcairgrille.com/files/products/units-of-measurement/en-us-english/performance-data/4-way-aluminum-square-ceiling-diffuser-performance-data.pdf)
supplies one effective area from page 1 for a velocity screen. No catalogue, product family or
Autodesk model is redistributed. The trial loads and local coefficients are assumptions.

`bsa coordination design-air` on the fresh L1 survey returned 26 accounted primary spaces,
8 direct zones, 14 supply outlets and six layouts. Each layout was checked again with the
specified change. The initial choice was 57.254 m including the return and tail with 435 L/s.
The shared checker recalculates both stages from the submitted coordinates. The residential,
whole-storey and coordination tests passed (23 tests), including a concavity with an interior
void, an equal-total allocation error and a capacity threshold crossed on revision. MCP route
checks passed. This result alone does not establish a constructible design.

## Repository-level drawing inventory

### Residential air survey

The [Autodesk Pacific Continental Residence](https://help.autodesk.com/cloudhelp/2027/ENU/RevitLT-GetStarted/files/GUID-8D515481-AF33-4C33-9DBC-962D4E969D6A.htm)
is a local Revit 2027 teaching sample. No prior case or benchmark in this
checkout used it. Keep licensed RVTs, templates, families and native logs
local. The documented Revit API and pinned private runner read the primary
options, space loops, physical solid bounds and port sizes in a copy. The
temporary family transaction is rolled back. A first exploratory family
copy needed a duplicate-material confirmation in the private host. The
subsequent copy probe used the native destination-type handler and exited
without interaction.

The [MOOSAS source](../../src/bsa/_bim/moosas/upstream.json) is maintained at
dbf4eb6 under Apache-2.0. The contour and assembly stages use discovery
cutoffs for area and width. These suppressed a 610 mm wide closet. The
wrapper now scopes the cutoffs and area precision to a single known native
enclosure, restoring the original constants in the same worker. The shared
storey validator checks each closed-space XML reload, its height, boundary,
holes and area. The CLI survey of L1 found 26 primary rooms totalling
197.127 m², four secondary room records and four candidate air handlers.
Maximum absolute area difference was below 0.000001 m². Two plumbing
fixtures and two walls without positive volume remain unverified. All 21
focused storey, MCP startup and coordination tests passed, including a
0.2738 m² triangular niche. The SDK route audit passed.

### Engineering case retrieval

The [admission replay](../../benchmarks/model-cases/check_admission.py) used
five freshly authored and reopened Revit controls. The issuer now fixes the
initial 30.1625 mm gap, so the benchmark creates its low-clearance control
in a separate model from the original plan. The independent validator
agreed with CLI and MCP on eight checks, including the wrong handoff and
the capped-tail comparison. The five admission trials agreed across both
interfaces. Only the baseline created a case in each private library.
The [admission record](../evidence/model-case-qualification.json) includes
the new observation hashes and the separate final sheet-model review.

The [native comparison](../evidence/model-case-design.json) records two fresh
Sales Office issues from the same pinned Autodesk model, link, family map
and task. The CLI control disabled references. The stdio MCP issue found
the project library automatically, excluded Sales Office, and borrowed
only relative outlet positions from Clinic HVAC 2D11. Revit 27.3.0.28
confirmed the four duties of 45, 55, 50 and 60 L/s after saving and reopening.
The two VAVs each moved up 47 mm to leave 77.1625 mm for the exercise's
76.2 mm vertical condition. Both cases passed 38 checks to the specified
primary inlets. A separate capture of the final sheet model confirmed the
selected positions, 11.069699 m of duct and 79.472501 Pa. Admission replay
on that model qualified only 010 and 011. The other fourteen rooms remain
outside the branch design review.

The [replay script](../../benchmarks/model-cases/check_design.py) cross-checked
the MOOSAS metre boundaries against linked Revit rooms in millimetres
and reproduced both choices from the saved library and control branches.
A second search using only Clinic HVAC and the held-out control returned
the same room and all four plan positions. The script also checked the
eight editable dimensions, 20 physical links, 22 notes, title fields and
228 schedule cells against saved observations and AutoCAD exports. Plot
review used the PDF output of all three reopened DWGs for each issue,
including a close view of the two bays. The door arc crossed the first
010 symbol in the control. Reversing the transverse offsets in 010 kept
the symbol clear. Room 011 used the fitted pair directly. The earlier
overrunning detail failed replay. The remade one passed. The 6.486%
shorter run is specific to this geometry and the comparison is internal
to BSA. There was no desktop interaction. The 83 focused tests passed.

The office issue now reuses the [maintained textalloc overlap kernel](../../src/bsa/_cad/textalloc/upstream.json)
under MIT in `storey_callouts.py`. It checks model-space rectangles before
placing native room and leader notes, then recomputes text extents from the
AutoCAD export with the installed ezdxf engine. The first two plots had 16
of 44 text frames intersecting projected HVAC bounds. After moving the notes,
the controls had no such intersections. Enlarged plot review also exposed
a door arc over a terminal and an east-wall label overrun. The planner now
tests reflection against door zones. The native view and detail author put
the mark on the inside when needed. The DWG check rejected the earlier
overrun and verified eight mark and flow labels on the regenerated detail.
Door zones are a graphics screen only. The [qualification record](../evidence/model-case-qualification.json)
links the case counts and negative controls. A local stale-copy test also
confirmed that a change to the access source invalidates the stored review.

The floor planner and `case-find --scope layout` share the same cross-project
filter, ranking and source checks. The Ifc2Graph storey and mesh adaptation,
IfcOpenShell 0.8.5 world-coordinate vertex reader and Shapely projection are
reused. BSA checks explicit space and port relations, horizontal supply
bodies, elevation, overlap and containment. Thirteen of fourteen candidate
pairs in the Clinic HVAC example passed this geometry-only screen. Native
pairs need the replayed air review. No reference contributes target flows.

The source bearing and outlet location come from a matching target VAV
symbol. BSA fits the pair to the available trunk, keeping the native
400 mm flex approach and checking the spacing and room-corner distances.
In the first default-library MCP issue both direct mappings from Clinic 2D11
failed. Both fitted pairs passed. Independent RVT recapture and the drawing
grader measured 11.069699 m of duct against 11.837513 m in the control.
The two critical losses were 79.4725 and 79.4740 Pa. The changed terminal
locations preclude a fixed-station pressure comparison. These are layout
observations, with no inferred energy saving. All 79 targeted tests passed.
The first whole-floor plot revealed a callout over the moved diffuser.

The admission gate reuses the existing NetworkX port path implementation,
the source-linked air brief reader, face-host and service-space checks and
native critical-section reconciliation. A connected component alone cannot
establish a discharge route or project duty. On the independently recaptured
Sales Office issue the CLI and MCP admitted exactly rooms 010 and 011 with
a critical drop of 79.474 Pa. The disconnected, redistributed and inadequate
clearance captures failed. A missing clearance reference stayed pending.
None of the four controls published a reference. The library excluded the
same project on a second search. The 39 focused tests passed including
rejection of a room carrying an unverified review flag.

For attribution review, the installed Shapely STRtree and the existing native
room validator share the same polygons and strict interior test. The installed
IfcOpenShell 0.8.5 containment helper returns the first direct container. The
exception inspector enumerates every original relation to expose storey-only
assignments. Both remain pinned geometry engines. BSA owns the audit in
`src/bsa/knowledge/case_quality.py`. Ten CLI audits and paged inspections
accounted for 189 distinct exceptions within their models. There were 85
height misses, 68 outside the XY footprints, 33 inside overlapping prisms and
three IFC sidewall terminals on a storey only. Five height differences were
0.0438 mm. No tolerance was inferred to promote them. Tests cover holes,
boundaries, missing insertion points, overlapping spaces and small height gaps.

The [two-building replay](../../benchmarks/model-cases/README.md) needs only
the default HVAC installation and two opt-in community IFC files. BSA reads
the IFC spatial hierarchy, uses the adapted algorithms below and stores
source-linked room and network records. No graph server, model API or extra
checkout is required. Community case data carry their own credits, licence
and original file digests. The source-code licences cover the respective
algorithms only. The library does not import standards or certify examples.

An [isolated Windows installation](../evidence/model-case-install.json) of
`dc1bc48` ran `Setup.cmd --skip-floor` and all five installed MCP tools.
Esplan 119 returned three Clinic air references and no qualified native
supply reference. The two prism volume checks gave 63.840885 and
50.950835 m². An IfcMonetaryUnit present in Esplan is skipped when selecting
the declared length unit. Failed public imports can be retried at the same
output name. The updated targeted suite passed 55 tests.

The [extended trial](../evidence/model-case-library.json) verified ten entries
from seven projects. Seven out of seven queries matched the specified count
and first result with identical CLI and MCP responses. The Golden Nugget
diffuser matched the separately recorded initial position within 0.001 mm,
125 mm connector and 41.6667 L/s within 0.0001 L/s. The raw reciprocal
neighbour was 3100553. Across all observations, 189 of 1,145 terminals
remained unassigned. The 1,209 room records include different disciplines
of the same building. No retrieval score establishes engineering acceptance.

The [Ifc2Graph adaptation](../../src/bsa/knowledge/ifc2graph/upstream.json) retains
storey traversal and world-space mesh grouping. BSA uses GlobalIds instead of
room-name keys and skips the dense voxel grid and pickle cache. IfcOpenShell
0.8.5 remains the model engine. Projected triangle union and Z extents describe
geometry. Direct IFC containment and explicit port relations describe associations.
In the public Medical-Dental Clinic HVAC IFC, 437 of 440 air terminals had direct
space containment. The file's unqualified IfcReal flow values remain unknown in
L/s. The Duplex MEP export had 105 flow terminals and zero typed air terminals.
Their identities and the CC BY 4.0 collection are pinned in
[case_samples.py](../../src/bsa/knowledge/case_samples.py).

The Revit reader uses the project's room area boundary setting. For the Japanese
sample, applying CoreCenter increased the number matching native areas from 7 to
113 of 113. It records reciprocal curve taps separately from coincident ends.
The five case tools ran over local stdio. Snowdon architectural room 302 returned
four cross-project air references while 301 returned none at the default area
ratio. The CLI and worker, case controls, knowledge, coordination, native floor,
startup and installer regressions passed 54 tests.

The existing document knowledge index provides FTS5 text search. The case library
uses [Dorian Brown's BM25Plus](../../src/bsa/knowledge/bm25/upstream.json) on filtered
room names and [NetworkX connected components](../../src/bsa/_bim/owner_components/upstream.json)
on reciprocal native HVAC contacts. BSA maintains both adapted source modules.
The fixed pyRevit job reuses native_storey_reader for room boundaries, sections
and physical connector peers. Revit 27.3.0.28 read Snowdon Towers (57 room
records, 2,627 HVAC members, 17 sheets) and Golden Nugget (86, 487, 19) and
both processes exited with code zero. These counts precede geometric filtering.
Autodesk models stay on the licensed host. The source and licence pins are
checked by tests/test_case_algorithms.py.

The default floor issuer now consumes the saved-model checks in `air_design_review`. A clearance deficit in an owned branch yields a measured vertical translation of its equipment, trunk and takeoffs. The floor issuer reopens the corrected RVT and checks the design before exporting. In the Sales Office host trial the two measured gaps increased from 30.1625 to 77.1625 mm against the project's 76.2 mm requirement. The final native critical path was 79.474 Pa.

The existing MOOSAS source module, its retained upstream licence and the pinned GEOS/Shapely runtime cover the Golden Nugget room surfaces. Straight native wall segments split at inserts are coalesced within 0.001 mm for face adjacency. The unsimplified source polygon still grades the reconstructed room. BSA owns the single-drop correction, native drawing refresh and regression cases. The Revit and AutoCAD APIs remain host adapters. The installed Golden Nugget model and architectural link are Autodesk example data, recorded by SHA-256 in the [floor order](../../benchmarks/issued-revision/golden-nugget.json). The source release ships the work order and code. [Autodesk project description](https://blogs.autodesk.com/bimblog/bibliothek/golden-nugget/)

The HG ground floor has 83 main-model and primary-option HVAC members and 53 members in a secondary alternative. The native trial preserved all 79 scoped physical edges when diffuser 70 moved 300 mm and changed from 41.67 to 50 L/s. The existing rigid approach lengthened from 257.37 to 557.37 mm. Revit and AutoCAD reopened two sheets, including 47 scheduled members. [Revision tests](../../tests/test_air_floor_change.py) · [Clean installation, native readbacks and stock Codex comparison](../evidence/windows-beta6-acceptance.json)

The German A0 family places its sheet origin at the lower right. The AutoCAD grader measures the four full-size frame edges in paper space and plots the resulting window at 1:1. It then checks the printed sheet number, plan notes and schedule values inside the PDF. The issue preserves the title graphic's black ink on white paper when Revit exports a transparent PNG with AutoCAD transparency disabled. The same procedure was exercised on the translated E1 office frame. [Plot regressions](../../tests/test_storey_plot_window.py)

The supply-air design review uses the NetworkX 3.7 breadth-first path helper from
`algorithms/shortest_paths/unweighted.py` at commit `49ca2290b80c1389eb4d8d8e49dcba73f8fec016`.
The original BSD-3-Clause licence, upstream and shipped file hashes and modification
record accompany the BSA-owned [port path module](../../src/bsa/_bim/port_paths/upstream.json).
The existing storey comparison identifies changed peer owners. This review needs a
path of reciprocal port IDs through a specified side of a supply boundary. Its own
adapter supplies those permitted edges and the declared internal equipment passage.
[Regression cases](../../tests/test_air_design_paths.py) cover a cyclic graph,
boundary isolation, a one-sided peer, coincident disconnected ends, an unknown passage,
an external peer and a return-air port.

### Reopened supply-air design review

| Material inspected | Maintenance decision and applicability |
| --- | --- |
| [NetworkX 3.7 source](https://github.com/networkx/networkx/blob/49ca2290b80c1389eb4d8d8e49dcba73f8fec016/networkx/algorithms/shortest_paths/unweighted.py) | The small breadth-first helper is the newly incorporated upstream source. Its BSD licence and original file hashes ship with the installed module. A native physical path is established by BSA's port semantics and equipment binding. |
| [Shapely 2.2.0](https://github.com/shapely/shapely/tree/2.2.0) | Reuse Setup's pinned Shapely and GEOS geometry engine for polygons with holes and union of ceiling faces. BSA owns the room, linked hosting and vertical service-volume checks in `air_design_placement.py`. Existing engine notices are recorded in THIRD_PARTY.md. |
| [pyRevit runner](../../locks/pyrevit-runner-windows.json) and [Revit MEPSection API](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/a618b793-4084-a631-191a-043aac84d039.htm) | Reuse the pinned GPLv3 external runner with the user's licensed Revit. The new BSA native reader captures actual curve lengths, fitting part types, physical peers, ceiling tops, system calculation settings and critical section pressures. The BSA reviewer independently adds each numbered section and checks its scope and terminal against the native port sequence. |
| [Autodesk public mechanical lesson](../../benchmarks/floor-network/brief.json) | The two source RVTs are public tutorial data. The harness verifies the original hashes and keeps RVTs, generated control copies and native reports in the local project. The source-code licences apply to their respective code modules. |
| [Titus FB-IOM-1.0](https://www.titus-hvac.com/file/11695/fb-iom%2012-11-23.pdf) | A manufacturer document supplies the vertical service dimension adopted as a benchmark design target. BSA records its page, edition, file hash, conversion and specific scope in its own [requirement record](../../benchmarks/floor-network/air-review-basis.json). The manufacturer PDF and its diagrams stay with the publisher. The generic training family has no verified Titus product identity. |
| Existing BSA floor, delivery and DWG checks | Reuse the native floor reader, the delivery review's hashed JSON field access, named duty checking and the native AutoCAD sheet grader. BSA owns the evaluation rules. The [native results](../evidence/air-design-review.json) and [replay procedure](../../benchmarks/floor-network/README.md) cover both formal transports and the independent drawing grade. |

The December full-storey review inspected one or more named implementation files at fixed
revisions for all 67 former external runtimes and candidates. The review records the
implementation and licence file hashes, the drawing task, the decision, and the local
source manifest for each adopted algorithm. One repository had no redistribution licence
in its reviewed tree. The signed Revit host and numerical engines retain their original
maintenance boundaries. [Per-repository evidence](../../src/bsa/_platform/drawing-source-review.json)

BSA now maintains the Shapely room-label search, the projected area calculation from ezdxf,
the Horizun rectangular section label parser, and the SI duct section and velocity functions
from Jeremy Simonneau's HVAC pressure package. BSA uses the first two in the native floor key
plan and the latter two in editable duty schedules. The L2 trial read 193 rigid and flexible
ducts and 51 air terminals from Autodesk's coordinated Snowdon Towers sample. It queried native
body parameters on tapped ducts and the neck dimensions of single-port terminals. The
AutoCAD reader compared 1,464 reopened schedule cells on four A3 sheets with those model
rows. An independent same-task Codex run with BSA produced five native sheets on its first
submission. Stock Codex produced four native sheets after one AutoCAD import correction.
Both covered all 244 members within the work order's numerical tolerances.

Two native observations of this existing floor yielded 855 HVAC ports. Of 397 reciprocal
pairs on the floor, 39 had separated origins at the 0.1 mm comparison tolerance.
Another 61 references led outside the floor selection. The two observations agreed on
these conditions. A dedicated Revit API job subsequently saved, closed and reopened a copy
with editable native sheets and itemized schedules. The recovered storey has seven architectural
rooms, seven mechanical spaces and three measured room voids. On the public Sales Office floor,
BSA recognized all 16 rooms, retained the original 44 elements and issued two new VAVs and four
ceiling terminals. The two new discharges carried 100 and 110 L/s. The native issue and the
paper-space AutoCAD reopening are available through the installed MCP tools.
Setup retains the signed pyRevit engine's upstream directory structure. Its 68 hashed files include
the shared assemblies the loader resolves two directories above the engine. The native job requests
exit after closing its own saved documents. The issuer waits for that process to finish before starting
the next Revit stage. [Runtime lock](../../locks/pyrevit-runner-windows.json)

The extra pyRevit source origin supplies the signed job-local runner. BSA maintains the native
reader, family placement, connectors, sheet authoring and drawing reconciliation. [Native results and per-sheet hashes](../evidence/snowdon-l2-mcp-schedules.json) · [Floor work order](../../benchmarks/whole-floor/brief.json)

Setup uses a pinned Inno Setup archive reader in redirected Windows profiles to provision the verified vendor bridge. Standard profiles use the vendor installer. [Native bridge setup](../workflow/INSTALL.md)

BSA maintains the MOOSAS surface-to-room algorithm, space objects and XML/GEO readback
in its Python package. The provider and native floor planner use this module by default.
The upstream checkout is optional for independent comparison. NumPy, SciPy, Shapely and
NetworkX remain pinned numerical dependencies installed by Setup. [Source and upstream hashes](../../src/bsa/_bim/moosas/upstream.json)

The [drawing upstream audit](../research/DRAWING_UPSTREAM_AUDIT.md) maps the named
repositories to operations, source records and specific gaps. Run
`bsa coordination upstreams` for the same catalogue from an installed BSA checkout.
The [paired native floor trial](../../benchmarks/floor-network) records the measured
Revit/DWG result with stock Codex and BSA on identical public source models.
