# Reuse survey

## Regional A3 title blocks

The [Hong Kong profile](cad/HK_SHEET_STYLE.md) draws on DEVB CSWP 1.03.00
§7.1.2 for selected English text heights. Existing BSA register, PDF and
DXF writers use the same dimensions. No CAD font or third-party template
was copied. The three-page example passed plan replay. Switching the
register left duct and terminal CSVs and the detail index byte-identical.
This is a presentation option for review drawings.

## Dense branch annotations

The [layout search](../src/bsa/_cad/annotation_layout.py) reuses Shapely
STRtree intersection queries and the existing ordered candidate interface.
The vendored textalloc candidate code and its attribution remain unchanged.
BSA tracks which placements removed an alternative and backtracks only to
relevant choices. The [synthetic A1 check](../tests/test_annotation_layout.py)
reopened M-381 as editable DXF with 36 tags, 12 measured dimensions and no
audit errors. It checks label and line intersections independently. No native
DWG plot was assessed.

Use the [drawing tool inventory](research/DRAWING_UPSTREAM_AUDIT.md) to check which
capabilities BSA maintains and which need a host. The records below give the source,
revision or hash, integration decision, checks run and limits of each result.
See [third-party notices](../THIRD_PARTY.md) for attribution and licences.

## Drawing credits

The README shows design studies for review. BSA added the services, annotations and analysis to the source geometry. Site conditions, equipment and installation still require verification.

| Drawing | Source geometry |
| --- | --- |
| Mechanical floor and sales offices | Autodesk [Golden Nugget sample](../benchmarks/issued-revision/README.md) and [mechanical systems lesson](../benchmarks/floor-network/README.md) |
| Office air distribution, exhaust and outdoor plant | [KIT IFC Examples](https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples), Institute for Automation and Applied Informatics (IAI) / Karlsruhe Institute of Technology (KIT) |
| Residential ductwork, system schematic and condensate sections | [SUM4Re](https://doi.org/10.5281/zenodo.23808860), Balado Frías et al. |
| Apartment floor plans | [Swiss Dwellings v3](https://zenodo.org/records/7788422), Matthias Standfest et al. and Archilyse AG |
| Daylight and equipment layouts | BSA daylight study and [equipment plan](evidence/hvac-drawing/sheet.pdf) |

The SUM4Re and Swiss Dwellings models are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

AutoCAD 2027 reopened and plotted all nine KIT sheets. The 50 mm bar measured 49.996 mm throughout. The two schematics and the control schedule are marked NTS.

BSA sets a shared [dimension text style](https://help.autodesk.com/view/ACD/2025/ENU/?guid=GUID-38DAEEF0-AB44-4C58-8D0E-955BFCFF71A7) in ezdxf 1.4.5. It compares the [editable dimension and its graphics](https://ezdxf.readthedocs.io/en/stable/dxfentities/dimension.html) after reopening. On paper, pypdf and fontTools checked 1,654 labels, including 31 searchable dimensions. The smallest capital measured 2.50 mm high.

The plot check traced 3,488 segments, including extension lines and ticks, within 0.2 mm. It caught a clipped table rule on two earlier plant sheets. Five replots passed after the rule was aligned with the frame. Visual and engineering approval remain separate.

## Performance optimization

The [coordinated building search](optimization/BUILDING.md) combines
the existing service trees, `electrical_paths` voltage calculation,
`epanet_energy.pipe_loss`, price ledger and EnergyPlus hourly meters.
The [EPANET manual](https://nepis.epa.gov/Exe/ZyPURL.cgi?Dockey=P10113EM.TXT)
and [WNTR simulator](https://usepa.github.io/WNTR/apidoc/wntr.sim.epanet.EpanetSimulator.html)
support checking selected fixed-head networks through BSA's WNTR 1.5.0
adapter. [pandapower's three-phase solver](https://pandapower.readthedocs.io/en/stable/powerflow/ac_3ph.html)
addresses unbalanced power flows. This study has single-phase radial data
and explicit loop resistances only. A separate
[SciPy 1.18.1 MILP](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html)
uses HiGHS to confirm minima for the finite alternatives. The small
cross-product tests check individual geometry exclusions, simultaneous
current losses, pump duty and discounted bills. The full office example
retained 34,560 compatible choices and all eight bounds matched.

For mixed-service export, the [buildingSMART cable description](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcCableSegment.htm)
provided terminology. The writer uses the IFC4 schema installed with
IfcOpenShell 0.8.5, validates EXPRESS and checks distribution ports,
physical bodies, service assignment and measured clearance after reopening.
The worked selection retained 92 ports, 46 pairs and five observed obstacles.
Both measured bores and outside sizes survive the round trip. These are
coordination envelopes, with separate upstream, protection, access and
installation design still required. No new third-party source was copied.

The optional room lighting search reuses BSA's Radiance 6.0.2 point
readings and the IfcOpenShell 0.8.5 closed-space check. A separate
[IFC inventory](../src/bsa/_bim/model_adapters/ifc/optical_scope.py)
blocks opening, glazing and unknown boundary signals. On four synthetic
spaces, a separate 13-light run reproduced the rays, RGB samples and
point tables. The IFC had no wall records. Optical isolation and omitted
obstacle shadows are declared assumptions. Physical clearances, annual
loads and coincident feeder losses were recalculated.

The [connection screen](optimization/BUILDING.md#check-fixed-connection-locations-first)
reuses the IFC routing adapter, its candidate boxes and the joint service
clearance calculation. BSA enumerates alternative sources and required
room terminals separately before routing. An independent check enumerated
816 tuples and measured 1,435 connection boxes in 90 reopened IFCs. No
issued minimum exceeded its bound. A four-room study reached its 60 mm
bound, while a two-room study reached only 60 mm among 11 issued designs
with a 290 mm bound. These are study reservations. A field installation
still needs confirmed equipment, cable drops and access.

The [distribution study](optimization/DISTRIBUTION.md) joins the existing
routing kernel, fluids 1.3.1 [tree calculator](networks/NETWORKS.md), isolated
Radiance room studies, EnergyPlus 25.2 and IfcOpenShell 0.8.5 through their
maintained adapters. It reuses the MIT route union logic below. Separate
zone fan commands use the existing OpenStudio weekly intake. A label swap with unchanged total electricity failed the
hourly zone check. Complete repeat calculations agreed on 59,052 office
and 74,304 dwelling fan-only records. The office thermal study used
1,088 annual requests for 50,688 engineering combinations. The IFC writer
preserves branch duties and straight envelopes. Connection boxes, balancing
assumptions and potential openings still require project review.

[Service routing](networks/SERVICE_ROUTES.md) also carries explicitly typed
electrical kW per room. The same MIT path-union code sums positive loads.
BSA traces each downstream room set independently from the resulting branches.
Electrical current, voltage drop and losses remain separate from fluid calculations.
Every valid tree on the ten-link control matched the volumetric geometry with
the electrical field substituted. The three-room IFC read back 8.5 electrical kW
under test allowances, with mixed duties rejected. Reopening the routing fixture
in IFC, SketchUp and Blender preserved the candidate connection graph.

The service routing generator uses the existing
MIT [RouteOptions port](../src/bsa/plant/route_options.json) from
[RevitAirflowDesigner b050519](https://github.com/RevitAirflowDesigner/RevitAirflowDesigner/blob/b0505195723ea8583849375b0f8cfe829a2d6c05/python/RevitAirflowDesigner.py)
for combining outlet paths and accumulating shared flows. The pinned
[NetworkX 3.7 simple path engine](https://networkx.org/documentation/stable/_modules/networkx/algorithms/simple_paths.html)
supports optional routing shortlists. BSA supplies the turning states,
source assignment, clearance and exact small-grid traversal. The existing
`route_optimize` covers one fixed-bore pipe and `room_trees` proposes
in-room outlet bands. Neither alone assigns several sources across rooms.
A check of every subset of ten links found the same nine admissible forests.
No additional upstream code or dependencies are needed.

The [life cycle cost calculation](optimization/COST.md) uses explicit asset
cash flows and the present value convention in [NIST HB 135e2025](https://nvlpubs.nist.gov/nistpubs/hb/2025/NIST.HB.135e2025.pdf),
chapters 3, 4 and section 8.6.6.1. The existing field route score lacks
prices and service lives. [EnergyPlus life cycle costing](https://bigladdersoftware.com/epx/docs/23-2/input-output-reference/life-cycle-costing.html)
can price simulation resources, but some networks use measured geometry
and operating bins without a thermal model. BSA therefore keeps a common
year-end cash ledger in a separate local module. No part of the EnergyPlus
tariff engine was copied. Independent series sums and 810 direct tariff
comparisons passed. Prices, disposal policy and applicability remain project
inputs.

The [decision layer](optimization/SEARCH.md) generalizes the finite catalogue
search in `network_design` and the problem-specific frontiers in
`plant.pressure.surface_frontier` and `split_system.layout.optimize`. Their
pressure-path and sound pruning rules do not preserve arbitrary energy and
comfort objectives. The new finite-grid traversal, dominance comparisons and
evidence bindings are local code. They require no third-party optimizer.

The [coupled studies](optimization/STUDIES.md) reuse the existing air duty
and path checks, IFC4 writer and swept-body reader (IfcOpenShell 0.8.5),
`network.calculate` with the installed fluids 1.3.1 Colebrook implementation,
the pinned OpenStudio/EnergyPlus annual adapter and the IES-backed Radiance
host workflow. Each engine retains its source and licence records. No copies
of their solvers or executable paths enter input documents. Existing pinned
HVAC dependencies cover the air study. The optional optical study also
requires the [Radiance setup](lighting/LIGHTING.md).

An independent all-pairs calculation agreed on 30 small randomized catalogues.
Native replay of all 72 air designs found 30 feasible candidates and seven on
the front. Repeating the search under two additional pressure and efficiency
scenarios retained 14 feasible candidates and three on the front. Each result
is specific to the example assumptions.

The [surveyed dwelling evaluator](energy/ROOMAIR_OPTIMIZATION.md) applies the
same search contract to real building polygons, a fixed catalogue and
illustrative controls. The [independent checks](../benchmarks/optimization/README.md)
read native electricity meters and recompute dominance without importing BSA.

Decision sensitivity uses a local two-dimensional lower hull with Python
standard-library rational arithmetic. It retains tied points and reports
unsupported trade-offs. All-pairs weight bounds agreed on 60 random fronts.
The offline example comparison reuses `field.spaces` to read the original
survey polygons and displays the Radiance sensor table without interpolation.
It requires no new solver or browser service.

The [minimax regret rule](optimization/SEARCH.md#regret-under-uncertain-priorities)
reuses the same feasible frontier and unit scales. Its closed form follows
from linear maximization over a simplex. Python's standard-library fractions
preserve comparison ties. Direct comparisons against every alternative and
15 mixtures agreed in 40 randomized small studies. A separate check of 231
mixtures on the 64 feasible seven-room controls recovered C02094.

Independent exact trials use the Python standard library process pool
with a bounded queue. Adaptive trials reuse the sequential solver for
both live studies and retrospective budget comparisons. A three-process
replay recovered all 48 coupled designs, including the optical checks.
Comparing the uniform-sampling formula with every subset for catalogues
of up to nine alternatives reproduced each probability.

For fixed outdoor air, the [factored search](optimization/STUDIES.md#sharing-identical-annual-inputs)
uses the existing thermal binding and complete resolved annual input. It
compares canonical request bytes after separating the IFC identity. This
allows exact sharing without a surrogate or a new dependency. An independent
check of 12,288 combinations traced 1,024 air designs, three optical layouts
and 960 distinct annual inputs. All 48 prior bundled cases reproduced their
metrics and failures. Two native direct trials also matched the corresponding
shared results in the automated regression.

The optional post-processing height constraint reuses the room-air survey,
circuit layout and `split_system.indoor_height` manufacturer bounds. The
[selected dwelling drawings](energy/ROOMAIR_DELIVERY.md) provide an
independent comparison with reopened model elevations. All seven rooms
failed the fixed-axis height bound across all 2,187 thermostat combinations.
The constraint excludes them without rewriting the annual evidence.

The [matched comparison](optimization/STUDIES.md#compare-equipment-and-controls-together)
uses the existing `roomair.products.slim` checks and circuit endpoints for
the alternative family. Each complete study retains its own equipment,
source hashes, flow rates and pressure evidence. Their common control and
load basis is checked before solving the product space. Independent
calculations checked both clear runs and spare pressure in all 128 AC026
trials. The paired search retained 64 of 256 choices after mounting checks.
The illustrative additional 5 Pa reserve excluded all 64 at the specified
design point. Operational performance still uses generic PTHP models.

The [per-room constraint](optimization/STUDIES.md#protect-each-room-against-a-reference-design)
uses the existing annual comfort counts, planned room identities and zone
schedules. It compares integer deficits including unavailable periods.
With the 23°C reference, a total-hours ceiling retained five choices,
separate primary room limits retained four and limits at both speeds
retained one. Decisions exported from the example viewer reproduced all
three selections in the read-only MCP worker.

The [seasonal study](../benchmarks/optimization/README.md#heating-and-cooling-together)
reuses the room-air evaluator's separate heating and cooling partitions.
The independent verifier expands both control mappings and reads the native
SQL temperature extrema and hour counts. All ten uniform trials and two
additional checks with separate controls matched. Supplying multiple decisions
through `--also` shares the checked inventory within one read-only call.
The 256-choice equipment comparison reproduced the four separate outputs
for original weights, regret, pressure reserve and per-room protection.

The [air speed decisions](optimization/SEARCH.md#air-speed-scenarios)
reuse the two comfort counts on each room's annual trajectory. Independent
room assignments separate into a sum of maxima. No additional solver or
probability model is needed. The checked 384-choice study gave different
decisions for a shared speed and independent speeds. All eight viewer
decisions agreed with the MCP worker, including the enumeration of the
128 speed assignments for the selected designs with derived objectives.

The [variable-speed check](optimization/SEARCH.md#variable-speed-in-each-awake-hour)
uses the same EnergyPlus histories and the existing room-air PMV and PPD
implementation. It aligns hourly pass and failure states at both speeds
and counts how many primary passes a change could remove. This finite
set calculation needs no new dependency. Direct enumeration of all
switches on short histories matched the bound and included missing
states. The 10-trial control study agreed in the local CLI, MCP and
viewer. Restricting the original 3,200 trials to [controller increments](../benchmarks/optimization/controller.py)
gave the same decisions in all nine viewer exports and both replay paths.
New commanded temperatures require separate annual simulations.

The [per-group option limits](energy/ROOMAIR_OPTIMIZATION.md#restrict-commands-by-thermostat-group)
reuse the room-air controller partition and the existing baseline and
device checks. Catalogue expansion and candidate validation share one
set of option filters. The 256 generated assignments matched a separate
enumeration of physical setpoints. The [hourly audit](../benchmarks/optimization/speed_audit.py)
loads simulated readings by calendar date and variable, reuses
the PMV and PPD kernel, and sorts marginal hourly losses. This independently
checks the allowance calculation for every possible integer hour budget.
In the 3,200-choice grid it covered all 800 performance passes plus the
original reference row. The CLI and the separate calculation agreed on
the best allowance of 285 hours per room.

The [shared cooling comparison](../benchmarks/optimization/sharing.js)
enumerates the 52 partitions of five rooms and reuses the existing
`equal_choices` filter and decision export. The seven thermal zones
and individual feedback loops stay in place. The browser and
`bsa reselect` agreed on the admissible counts, selected IDs and full
Pareto lists for all 156 partition and priority combinations. MCP
replayed the same results. A separate enumeration assigned consecutive
labels to groups as each first appeared. It checked both the count
of options and the equalities in the actual thermostat inputs.
Of 25 ways to divide the five rooms into three groups, only one
retained the same three preferred designs under their respective
priorities. None of the 15 two-group partitions did.

The [empty-decision diagnostic](optimization/SEARCH.md#diagnosing-an-empty-intersection)
uses intersections over the existing verified rows. A new solver would
add a dependency for a finite set operation. Independent all-row checks,
the CLI, the viewer and the read-only MCP agreed on the three mutually
incompatible limits in the five-section study. The nearest value for
each limit also matched when the other two were held fixed. The viewer
checks alternate drawing links against the exact source candidate.
Both tested dwelling deliveries rejected an intentionally mismatched ID.

The [order-averaged comparison](optimization/SEARCH.md#averaging-over-design-change-orders)
uses the permutation definition of the Shapley value. The local calculation
reads the simulated rows and counts orders for each predecessor set.
It requires no additional library or solver run. Direct enumeration of
all 720 orders for C00001 to C06044 matched the contributions, minima and
maxima of 20 metrics. The API and CLI agreed across a second decision
and an empty selection. The eight observations for the dwelling's
uniform-cooling comparison also yielded matching order averages.

The [shared control checks](optimization/STUDIES.md#compare-common-and-independent-setpoints)
use existing option IDs and intersect sets in connected groups of variables.
The local counting algorithm matched explicit enumeration in 100 tests of
overlapping groups and fixed options. A common heating restriction on the
384-choice grid left six combinations. Three passed the original screens
and two remained under the reference electricity cap. The viewer, local
MCP and direct inspection agreed. The separate [control checker](../benchmarks/optimization/controls.py)
uses zone temperatures to compare matched studies independently of the
optimizer's option IDs.

The 3,200-choice control grid reuses this evidence and the existing
regret calculation.
A separate calculation intersected rational weight intervals for all
623 eligible outcomes under the example cap. Two of the eight efficient
designs can win by weighting. The remaining six include the choice with the
smallest worst gap. Browser checks covered all 99 interior integer weights,
and the CLI and MCP both returned the 196 room-hour gap. For 650 matched
observations across studies, the checker resolves constant thermostat
references and checks all other IDF inputs, ratings and zone results.
It requires no new engine or mathematical programming package.

The annual room schedule reuses the existing
drawing and verification workflow. It now prints the recorded control
values without rounding a quarter-degree setpoint to one decimal place.
For the C01390 example the seven room values agreed across the input
schedule, result table, editable DXF and combined A3 PDF. The five rooms
at 24.75°C retained that setting. Tests also preserve the original
whole-degree and one-decimal labels. This change adds no new dependency.

## Model exchange

The [exchange workflow](bim/MODEL_EXCHANGE.md) reuses the Revit air inspection
and services receipts, the pinned NetworkX path helper and BSA duty checks.
The neutral schema, side takeoff projection and comparison are local code. Five
retained Revit air cases were exported to JSON and independently replayed. Each
contained 66 elements, 124 ports and 16 rooms. Three met the branch schedule.
The disconnected and redistributed cases retained their failures. This exercised
the captured data without opening a new Revit session.

The IFC adapter calls [IfcOpenShell](https://docs.ifcopenshell.org/autoapi/ifcopenshell/util/system/index.html)
0.8.5 as a maintained engine. It shares BSA's port inventory and closed space
prism validation. The installed `util/system.py` SHA-256 is
`686f7a7299f6160c2debf33ec5afee7db04b7e8f782939249b9551264637a7db`.
The `api/system/connect_port.py` SHA-256 is
`d57c6ef4884e6ced88b395551e254a35391ff1aaf5fb309b3606bbab1d2acf0d`.
Its bidirectional writer uses opposite relationships. The new reader checks
both declarations before counting one physical connection. No engine source
was copied. The IFC4 writer, properties and geometry checks are local.

All 28 tracked IFC examples at `a59767ce` were read, including 26 with room
geometry and 22 with explicit connections. Five saved Revit inspections converted
to IFC4 with matching observations and branch decisions. IfcOpenShell schema and
EXPRESS validation reported zero findings on each. The maximum absolute differences
from the captured room area and area times height across 80 reopened room solids
were below 5e-9 m² and 1.4e-8 m³ respectively. These are repeated cases on one
floor. A separate test checks a void and conflicting edited properties and solids.

The SketchUp adapter uses Trimble's installed
[standalone C API](https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/index.html)
for native SKP groups, faces, loops and persistent IDs. Tested API 11.0 on
Windows, library SHA-256 `1e19c19ce1c6881a657bcd5912144d4f9885984aa224ec514bed6c46cdd75b10`.
No SDK, SketchUp application or Ruby code is distributed. Blender and SketchUp
share [sweep topology](../src/bsa/_bim/readback/sweep_mesh.py) and isolated
job handling. Five saved Revit observations transferred to SKP and replayed
with unchanged air decisions and inlet sections. The baseline reopened 16
native room volumes, 124 connector groups and 12 straight run bodies. All five
drawing sets reopened with six A3 pages and 26 detail references each.
[Native tests](../tests/test_readback_sketchup.py) include a 141 cubic metre
room with a shaft, a separate rotated A-ROOM solid, moved terminal, missing
peer, altered body and scaled axis, and SKP to IFC to SKP. Desktop extension
activation and interactive visual acceptance remain separate.

The Blender adapter uses the installed application as a maintained host.
[Blender file loading](https://github.com/blender/blender/blob/e13b728c6880/source/blender/windowmanager/intern/wm_files.cc)
was inspected at the tested build `e13b728c6880` (5.2.3 LTS, source blob
`686250cdde326a50dc580d6c5a432cac021f95dc`). No Blender source is bundled.
Separate offline background processes wrote and reopened the public example
and all five retained Revit cases. The maximum position deviation in those
cases was below 1.1e-6 m. The branch decisions matched. The opt-in tests
(`BSA_TEST_BLENDER=1`) moved a terminal by 20 mm, edited a mesh vertex, checked
a 141 m³ room with a void and completed IFC to Blender to IFC on the public case.
They also rejected a generic untagged scene. Only the tagged exchange is covered.

The [MOOSAS](https://github.com/KLEGB/MOOSAS/tree/dbf4eb6ed955a1ba9d5052ed0e1d4a9f3411a66c/MoosasPy)
room adapter reuses the existing Apache-2.0 geometry implementation, its
[revision and file hashes](../src/bsa/_bim/moosas/upstream.json), BSA storey
envelopes and XML/GEO reload checks. It adds portable room identity, explicit
loss reporting, a separate void boundary check and point location using Shapely.
XML inputs are checked with defusedxml 0.7.1. No new upstream sources were copied.
Three projections of the same floor from a Revit receipt, IFC and a Blender scene
each reopened 16 rooms, located 12 terminal points and returned room geometry to
IFC4. Tests also covered a relocated bundle, changed GEO, a shaft with 46 m²
net area versus 48 m² gross and overlapping rooms. No energy or airflow solver ran.

The DXF model adapter uses [ezdxf 1.4.5 polyline APIs](https://ezdxf.readthedocs.io/en/stable/dxfentities/polyline.html)
and native XDATA. The installed graphics factory SHA-256 is
`aa2a3f9286615be4d74b72a4a0fdb95a348c1a70597ea092fa901040cd6c2b9e`.
The DXF entity source SHA-256 is
`a8daf7734a8770f2514617406f018c072e90dd5d7bed24eae02975dc6b8b54f5`.
The existing drawing document represents annotated XY sheets. The new
exchange keeps XYZ centrelines and connector handles in the CAD model.
No library code was copied. Five saved Revit cases retained their branch
decisions on DXF reopen. Native-entity tests include a changed point, orphan
records, peer handles, two length units and rejected ambiguous footprints.
No AutoCAD plot or DWG approval is implied.

The [3DM bindings](https://github.com/mcneel/rhino3dm/blob/8.32.1/src/bindings/bnd_extensions.cpp)
at rhino3dm 8.32.1 (MIT, Git blob `c819997cc78b37af3eab10a6da29daac56c205ad`)
provide the OpenNURBS model table and extrusion API. The CPython 3.12 Windows x64
[wheel](https://pypi.org/project/rhino3dm/8.32.1/) used here has SHA-256
`3dfe4059d9a0c4bd06c64bd667155341f832fb6fff39f0ec667dfb4b5b345a67`.
The distribution pin follows PyPI metadata. The binding itself reports 8.32.2.
BSA shares its footprint validation with DXF and MOOSAS, and its section rules
with IFC and Blender. No upstream code was copied. All five saved Revit cases
retained the same geometry and branch decisions after native file replay.
The baseline reopened with 66 element points, 124 connectors, 26 axes, 12
run solids and 16 rooms. Tests moved a terminal point by 20 mm, moved a solid
independently, broke references and recovered a 47 m2 floor with a shaft.
Rhino desktop and Grasshopper operation remain unverified.

### Native MOOSAS runtime

The built-in XML and GEO path remains independent of the optional
[standalone MOOSAS host](bim/MOOSAS.md). We inspected
[the SketchUp job scripts](https://github.com/KLEGB/MOOSAS-Sketchup/tree/1a593f8d4a9a61864865173e470dbc40c20e4731/skp/scripts)
and [MoosasPy's gbXML converter](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/model/io/gbxml/__init__.py).
These are maintained engines with native binaries and their own dependencies.
The [lock](../src/bsa/_platform/moosas_runtime/release.json) pins both source
archives, CPython 3.12.10 for Windows and all Python distribution artifacts.
The installer invokes neither desktop application nor the upstream network
bootstrap. It preserves the supplied libraries, package notices and licences
in the host work area. No engine binaries are committed.

In a fresh work area the online installer checked the downloaded bytes, built
the runtime and verified 13,156 installed files. A second invocation verified
the same inventory. A separate test installed from pinned offline inputs.
Independent setup checks loaded MoosasPy 1.3.5 and eight Python script modules.
The SketchUp main and daylight job scripts import unavailable
`MoosasPy.model.resources` and `build_daylight_grids` respectively. No desktop
extension acceptance is claimed. The upstream recognition script created
Turtle and GEO for the 48 square metre closed test office. It also recognized
two 1.92 square metre windows in a separate fixture. Its SVG and IDF jobs ran.
The [native RDF adapter](../src/bsa/_bim/model_adapters/moosas_rdf/) read back
both cases separately and retained the glazing count.

Running unlabelled recognition one room at a time on the 16-room floor left
four enclosures without a ceiling. The engine classified them as voids. A
private topology conversion using measured labelled surfaces instead reopened
all 16 rooms without overrides to void flags. Adding the exact native
`boundaryWKT` also resolved a millimetre-grid discrepancy in the reported
areas. Independent surface totals and the engine both measured 286.546499
square metres to six decimals. The SKP to Turtle case was reopened from the
Turtle file alone and returned to IFC, SKP and gbXML. A second test measured
47 square metres and 141 cubic metres around a shaft. These are transfers of
geometry. Thermal boundary conditions require separate inputs.

The upstream converter also saves an external thermal record and uses a
shading category for unclassified faces. When staging BSA's own generated
coordinates we omit that empty thermal record and translate the geometry
roles to the native categories for horizontal faces, walls and glazing. The
reader never deletes external records. The office example went through all
nine model targets, saved-model verification and the three-sheet SKP review.

### MOOSAS study controls

The [single-room workflow](simulation/MOOSAS_STUDY.md) uses the installed,
pinned MoosasPy, its bundled engines and eppy. We inspected upstream
[hourly energy](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/simulation/energy/runner.py#L553-L562),
[Radiance](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/simulation/radiation/runner.py#L111-L175),
[airflow](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/simulation/airflow/runner.py#L166-L226)
and the [NIST CONTAM guide](https://nvlpubs.nist.gov/nistpubs/TechnicalNotes/NIST.TN.1887r1.pdf).
BSA owns input checks, schedules, geometry binding and output verification.
No additional upstream solver source is copied.

The same single-zone office from SKP, IFC, Blender, 3DM, DXF, JSON, gbXML,
MOOSAS XML/GEO and native Turtle gave identical results across all nine
sources and their separate replays. The explicit two-window case gave 12
overcast sensors at 0.78 m above the floor and mean 270.47 lx for 15,000 lx
outside. The input energy series covers 8,760 hours. The tests use one
Beijing Nanyuan demonstration weather file and a named bundled office
template. Neither the climate nor the exposure is inferred from a real site.

A wind prediction control with opposite horizontal wind vectors at 2 m/s
returned the same two coefficients (0.46274, 0.89025) and applied pressures
(1.40847, 2.70974 Pa) for both directions. The text output instead recorded
-0.31 and 0.74. The [prediction path](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/simulation/airflow/pressure_model.py#L78-L83)
combines orientation with an [azimuth](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/transform/geometry/geos.py#L216-L226)
whose units need review. The [reported and returned scales](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/simulation/airflow/pressure_model.py#L161-L170)
also differ. BSA supplies explicit external pressures and does not call this
predictor. No automatic correction to its coefficients was attempted.

For the two 1.6 by 1.2 m glazing rectangles the native airflow writer scaled
both dimensions by its operable parameter. A value of 0.10 gave 0.0192 square
metres in the CONTAM file. For a **10 percent area** scenario the adapter uses
the square root as a linear scale and checks the actual PRJ. At plus and minus
1 Pa the two written 0.192 square metre openings passed 689.02 cubic metres
per hour in opposite directions at the upstream reference density of 1.204
kg per cubic metre. Reversing pressure reversed the flow. Equal pressure and
closed controls each gave zero flow. This establishes the conversion and
steady balance for a synthetic case. Leakage and discharge coefficients
remain assumptions.

The upstream [IDF writer](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/model/io/idf/input.py#L178-L203)
insets each window edge by 100 mm. EnergyPlus 26.1 read two 1.40 square metre
panes from the original file, even though the upstream IDF importer returned
no windows in this test. BSA preserves that original and verifies the annual
copy with the IDD and eppy. The annual copy restores the stated net glass
and binds the measured geometry and hourly schedules. A separate Ubuntu
26.1 run recorded 1.92 square metres per pane, 48 square metres per zone and
144 cubic metres. The largest hourly lighting and equipment differences
against MOOSAS were below 3e-8 kWh. There was one wet-bulb iteration warning
and zero severe errors. Thermal predictions remain engine-specific.

### Explicit equipment envelopes and short wall returns

The [optional box](bim/MODEL_EXCHANGE.md#equipment-and-terminal-allocations)
reuses the native run writers and a shared right-handed extrusion. The IFC4
writer uses the installed IfcOpenShell schema for
[unitary equipment](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcUnitaryEquipment.htm)
and [extruded profiles](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcExtrudedAreaSolid.htm).
In an independent geometry kernel check the rotated test unit had the
declared volume. The IFC4 EXPRESS validation had no findings. Native trials
covered DXF, 3DM, SKP, BLEND and IFC. Negative tests changed position, depth,
outline, product type and body membership.

For single rooms made from validated storey rings, BSA selects the existing
[MOOSAS option](https://github.com/KLEGB/MOOSAS/blob/dbf4eb6ed955a1ba9d5052ed0e1d4a9f3411a66c/MoosasPy/transform/options.py)
to skip [coplanar wall merging](https://github.com/KLEGB/MOOSAS/blob/dbf4eb6ed955a1ba9d5052ed0e1d4a9f3411a66c/MoosasPy/transform/geometry/cleanse.py#L581-L615).
The general recognizer and upstream sources remain unchanged. A comparison
on the seven surveyed rooms isolated one
lost room and two displaced boundaries with the default merge. Across
seven reloaded XML/GEO rooms the largest boundary distance was below
6e-10 m with merging disabled, against the same 0.001 m file tolerance.
This measures numerical transfer of coordinates. Survey accuracy remains
unknown. Six branches fit on the lower A3 plan and all 14 duct references
were placed on the enlarged views from the saved SKP files.

### Survey context and indoor circuit transfer

The [architectural profile](bim/MODEL_EXCHANGE.md#architectural-parts)
reuses the existing wall slicer, directed port index, swept geometry and
A3 drawing modules. The IFC writer selects
[virtual elements](https://ifc43-docs.standards.buildingsmart.org/IFC/RELEASE/IFC4x3/HTML/lexical/IfcVirtualElement.htm)
for opening and stair reservations. A dual-use room object would have
increased the simulated floor area. No new geometry engine was added.
The [Daikin installer guide, pp. 23 and 24](https://www.daikin.eu/content/dam/document-library/Installer-reference-guide/ac/split/fdxm-f3/FDXM-F3.FDXM-F9_Installer%20reference%20guide_4PEN550955-1D_English.pdf#page=24)
requires inlet and outlet flange coordination. The current round duct end
is a project allowance. The [Titus data](https://www.titus-hvac.com/file/827/TMRAperf_diffusers_2017.pdf)
support an isothermal throw screen. Heating throw, actual transition losses,
access and comfort in a particular occupied location remain open.

Two floors from Swiss Dwellings gave
315 parts from 206 survey sources. The 7 served rooms and 35 service
objects stayed separate. IFC4 EXPRESS reported no findings in either
file. Recreating 357 shapes with IfcOpenShell at 0.005 mm linear and
0.01 rad angular mesh deflection gave a maximum relative volume error
below 0.000005. The coarser default mesh had about 0.51% error on round
ducts. Both saved SKP plans placed all 14 runs on 7 enlarged views.
Reopened IFC, SKP, BLEND, DXF and 3DM records each recovered 28 paired
interfaces. The closest wall was about 176 mm from the Z003 return
allocation. The check covers model interference only. Removing a DXF
inner ring, 3DM reservation or IFC railing failed the corresponding read.
The [synthetic example](../examples/optimization/dwelling.json) can run
the same checks without distributing survey or weather data.

The dwelling delivery combines this mapping
with the existing annual evaluator and shared file checks. A CLI issue of
nine formats replayed through a separate MCP process with 179 matching
files. A second test changed a return length and updated its SHA-256.
Recomputation from the saved IFC rejected the altered check.

### Indoor unit and terminal installation

The [installation check](energy/ROOMAIR_DELIVERY.md#installation-review)
reuses `split_system.indoor_height`, existing H-tap samples and the common
readback geometry. It adds factual dimensions from Daikin 4P550955-1D,
the 2025 Sky Air catalogue and the Titus TMRA submittal. Links, pages,
drawing numbers and file digests live in `roomair.installation.catalogue`.
No product artwork, software or new dependency is distributed.

On the seven-room trial the five engineering readers independently found
the same height shortfall. A fresh issue and replay using three hosts
preserved seven holds on twelve A3 pages. A separate legacy replay
preserved the original 104 files. The dated model, assumed casing and
diffuser and unverified site conditions remain distinct.

### Linked A3 section and equipment book

The [room sections](energy/ROOMAIR_DELIVERY.md#linked-drawing-book) use the
shared paper register, measured section plane and installation review.
Drawing content stays in `dwelling_sheets`. The delivery workflow joins
model evidence and annual data by room, floor and unit. The
[ArchSD guide](https://www.archsd.gov.hk/media/reports/practices-and-guidelines/BIM-guides/BIM_Guide_for_BS_Installation_Version_3.1_FINAL.pdf)
informed drawing relationships and presentation. Datum and numbering
remain local. The existing [pypdf 7.0.0 writer](https://github.com/py-pdf/pypdf/blob/8eeb0509d712e324e68e2bd38aff69e3b672e0cd/pypdf/_writer.py)
and ezdxf 1.4.5 dimension renderer remain pinned runtime dependencies.

A nine-format issue using saved SketchUp models replayed all 210 files.
The combined proof kept the original 12 floor pages. A second reader
checked 63 internal links across 21 A3 pages. Reopening CAD confirmed
the 42 dimension values on seven sections. A test altered the anonymous
DXF dimension text without touching its measurement. Verification rejected
the altered graphic. The existing 104- and 105-file issues also replayed.

### Low static pressure alternative and ceiling access

The [AC026 study](energy/LOW_STATIC.md) combines the existing RoomAir
duty and generic EnergyPlus model with the [UK specification](https://samsung-climatesolutions.com/content/dam/dtnl-aem-samsung-seace/gb/en-gb/pi-sheets/cac/CAC%20-%20Slim%20Ducted%20%28DPM%29.pdf#page=2),
[installation manual](https://wellair.dk/wp-content/uploads/2024/04/cac-slim-duct-installationsmanual.pdf#page=7),
[European performance samples](https://www.climamarket.bg/wp-content/uploads/TDB-Single-for-Europe-R32-HP-ver.4.1_240221.pdf#page=108)
and the same Titus terminal data. Only selected facts and source hashes
are recorded. The drawings, manuals and proprietary configuration codes
stay outside BSA. Placement uses the existing Shapely geometry and sight
grid. Saved-model checks reconstruct each clear duct run, height and both
service orientations on the common section plane. The A3 plan derives
its dimensions from these coordinates, uses the existing title block
and retains the commissioning limitations. No additional dependency.

One seven-room run on EnergyPlus 25.2 replayed all zone records. Its
nine-target issue replayed 180 files and retained the same seven review
decisions on the six engineering targets. The independent FDXM replay
preserved the prior 210-file book with all seven installation holds.
A fresh MCP process verified 231 files for the alternative book. A
second PDF reader checked all 105 destinations on 28 A3 sheets. The
seven new 1:10 access plans and seven sections carried 77 editable DXF
dimensions. Reopening each confirmed both geometry and printed values.

### Residential survey before weather simulation

The survey-only [layout workflow](energy/ROOMAIR_DELIVERY.md#design-before-annual-analysis)
uses the same RoomAir sizing, pressure, placement and saved-file readers as
annual delivery. It adds a design duty schedule and a distinct replay
inventory. The service paths and installation checks stay common. Seven
surveyed rooms produced identical plans, sections and access drawings
from the two routes with identical controls. A clean exchange install
exposed a missing network dependency. Setup now includes that pinned
group and checks a synthetic two-room IFC and ten linked A3 sheets.
Annual replay can opt into the existing
[EnergyPlus 25.2.0](https://github.com/NatLabRockies/EnergyPlus/releases/tag/v25.2.0)
adapter. Four host hashes in `scripts/setup_energy.py` were checked against
the pinned x64 archive. No solver or manufacturer files are redistributed.

### Ubuntu annual cross-check

The optional [annual check](simulation/MOOSAS_STUDY.md#optional-ubuntu-simulation)
uses the official [EnergyPlus 26.1 release](https://github.com/NatLabRockies/EnergyPlus/releases/tag/v26.1.0).
The Ubuntu 24.04 x86-64 archive SHA-256 is
`b651f4197bfc147a0f66dc92c58895d1748bdadb7a0288145fa9d50375edfbca`.
The [component manifest](../src/bsa/_platform/ubuntu_energyplus/release.py)
pins the executable, API, IDD, schema, Python library and licences. The host
extracts those components locally. No solver source or binary is vendored.

The [Ubuntu completion check](../src/bsa/_energy/ubuntu_completion.py) verifies
the installation and all process, log, version and error conditions. This
release can leave both SQL completion columns at their original text values.
The inspected [initial values](https://github.com/NatLabRockies/EnergyPlus/blob/6f2e40d10250a105b49966baa24d843711e61048/src/EnergyPlus/SQLiteProcedures.cc#L1183-L1186),
[normal wrap-up](https://github.com/NatLabRockies/EnergyPlus/blob/6f2e40d10250a105b49966baa24d843711e61048/src/EnergyPlus/api/EnergyPlusPgm.cc#L374-L398)
and [conditional status write](https://github.com/NatLabRockies/EnergyPlus/blob/6f2e40d10250a105b49966baa24d843711e61048/src/EnergyPlus/UtilityRoutines.cc#L526-L528)
explain the observed `FALSE` pair. The raw columns remain unchanged. A
deliberate invalid-object run failed the process and completion checks.
The Windows 25.2 and general completion rules remain separate.

The existing room exchange, native calendar checks and shared SQL reader
support this workflow. Nine formats of one synthetic office were run and
replayed on Ubuntu 24.04 in WSL. The seven hourly outputs agreed within
the documented tolerances. A separate control moved one pane to the south
wall, yielding a 180° azimuth. Tests rejected switched window dimensions,
wrong hosts, incorrect net wall areas, moved loads with unchanged annual
totals and a modified table with a replacement checksum.

### gbXML room shells

The adapter follows the [Green Building XML schemas](https://github.com/GreenBuildingXML/gbXML_Schemas)
and [Revit ShellGeometry documentation](https://help.autodesk.com/cloudhelp/2025/ENU/Revit-DocumentPresent/files/GUID-04402F6D-7A78-4EAC-A728-3E7691C32EFB.htm).
The existing IFC prism reader consumes triangles. gbXML supplies polygonal
faces with local units, split walls and sometimes multiple ceiling levels.
The new verifier projects each wall onto the perimeter at its elevation.
MOOSAS and gbXML share room comparison and terminal location. Shapely 2.2.0
[constrained triangulation](https://shapely.readthedocs.io/en/stable/reference/shapely.constrained_delaunay_triangles.html)
retains holes in planar caps. The installed constructive module has SHA-256
`44df96cd12cf564945b0d109df5316c6dede4e2371fbcdc73963efed8e84ac96`.
No engine code, schema or sample model was copied into this repository.

The writer declares 6.01, which is enumerated by both tested schema files.
The synthetic office and five saved Revit conversions each passed both
[6.01](https://github.com/GreenBuildingXML/gbXML_Schemas/blob/master/GreenBuildingXML_Ver6.01.xsd)
(Git blob `bab2e1022b786e168a48ce16f4b5ee96e333b12f`) and
[8.01](https://github.com/GreenBuildingXML/gbXML_Schemas/blob/master/GreenBuildingXML_Ver8.01.xsd)
(`c8a172f2ee2df431dc38605f7c095faa427bc20a`) with xmlschema 4.3.2.
Schema validation was an independent regression check. It is not performed
on every conversion.

Two [official samples](https://github.com/GreenBuildingXML/Sample_gbXML_Files)
were tested in an isolated directory. The 2016 test model
(`720116e63686b43e278ba545fae6d43545d69e31`) closed with 74 faces.
The declared 2224.54 m3 and measured 2503.40 m3 differ, so the adapter flagged
the record. No load basis was inferred. The room reopened from JSON, IFC,
DXF, 3DM and MOOSAS. Urban House MEP (`92bfff633e0187caccac5027a5b08c60e9708a61`)
gave 26 measured rooms, 10 stepped ceilings, 577.15 m2 of floor and
1912.14 m3 of enclosed volume. JSON, DXF and 3DM replay preserved the
supported fields. Stepped rooms retained a footprint without a single height.
No thermal surfaces or solver inputs were validated.

### Floor references and terminal alignment

The [Revit instance direction](https://help.autodesk.com/view/RVT/2026/ENU/?guid=a11ec72c-2498-aaea-4b2e-2adac454856c)
and [family origin](https://help.autodesk.com/cloudhelp/2024/ENU/Revit-Customize/files/GUID-5EEEBD08-97D9-4353-BF24-2D2B9BC8EF09.htm)
are interpreted through the existing `revit_floor_node` survey, including the
link transform. Draw the family width as a schematic mark at the insertion.
Jambs, exterior faces and door swing need additional geometry. The new
reference reuses the 0.5 mm comparison of `air_design_placement`, the common
room footprint routines and Shapely 2.2.0 spatial indexing. No Autodesk or
third-party code was copied. Keep the source inspection for host validation.

On the retained floor benchmark, seven target formats matched 16 room
boundaries. The maximum offset was 0.00000103 m after Blender readback.
Five service projections repeated the same ten aligned insertions and
two without covering soffit evidence. The drawing retained 13 door marks,
28 window marks and explicit checks at T07 and T08. The two room projections
were checked only for room geometry. Moved floors, replaced room references,
voids, shifted terminals, conflicting hosts and duplicate ceilings were tested.
No door or window geometry was inferred for energy calculations.

### Model coordination drawings

The coordination plan uses the existing drawing document and PDF line inspection
modules. It reuses the attributed [Shapely label algorithm](../src/bsa/_cad/room_label/upstream.json)
for room anchors, Shapely 2.2.0 for collision checks, ezdxf 1.4.5 for editable
entities, ReportLab 4.4.9 for vector output and pypdf 7.0.0 for measurement.
The layout and schedule code is local. The synthetic office reopened with native
DXF measurements of 6000 and 8000 mm. The captured floor via IFC produced 36
labels at 1:100 and four centreline-only notes. Its A3 PDF was rendered for
visual inspection. A 50 mm reference measured 50.000006 mm in the PDF. Changes
to CAD text, the PDF, the schedule and inspection records failed replay.
Two separate AutoCAD Core Console regressions timed out at startup. Two new
Revit starts did not reach document open. The plan evidence covers saved
observations, DXF and vector PDF only.

For run geometry, compared BSA's native Revit connector basis capture,
air supply route checks and plant joint logic with the common readback model.
The adapters now share basis validation with the route checks. The new
host-independent end, length and section checks use recorded fields and the
supplied joint and size tolerances. No added runtime or upstream source.
Regrading the earlier five cases held four rectangular joints in each for
missing roll. Three schedules and their paths passed with geometry pending.
The disconnected and redistributed controls still failed. These more specific
results supersede the earlier aggregate verdicts on the same captures.

One conversion session now feeds multiple registered writers. A CLI run on
the public office saved and reopened IFC, Blender, DXF, JSON and MOOSAS with
the expected projections, then replayed all five formats. Another test
with a missing Blender executable retained the verified DXF and returned an
incomplete result. Portable MOOSAS outputs omit installation-specific probe
and diagnostic files. The standalone recognition workflow keeps its logs.

### Coordination sheet template

Reviewed the [ArchSD BIM Guide for Building Services Installation, version 3.1](https://www.archsd.gov.hk/media/reports/practices-and-guidelines/BIM-guides/BIM_Guide_for_BS_Installation_Version_3.1_FINAL.pdf),
sections 4.9 and 4.10 and Annex B. The model supplies dimensions and duties.
An independent register supplies project details absent from the model. Supply,
return and exhaust ducts use separate continuous 0.35 mm layers. This is a
project review convention. Contract conventions and native issue checks remain
project-specific.

Inspected the original government-hosted sheets for
[23 Coombe Road, BSP-006, PDF page 94](https://www.heritage.gov.hk/filemanager/heritage/sc/content_1300/Coombe23_RK_CHI.pdf#page=94)
and [Luen Wo Market, existing MVAC, PDF page 63](https://www.heritage.gov.hk/filemanager/heritage/en/content_207/LuenWoMarket_Resource_Kit-Eng_R1.pdf#page=63).
The BSA template uses an original right-hand register and a separate bottom
strip for the terminal and branch schedules. It incorporates no government
artwork, signatures, logos or project data. Checked the maintained
[ezdxf paper layout API](https://ezdxf.readthedocs.io/en/stable/layouts/layouts.html)
and local 1.4.5 `layouts/layout.py`, SHA-256
`da0306a8dbcf821c55cf43ab0f9e38095256563e4c384e325fe996143c8ec3ab`.
The shared parser uses pypdf 7.0.0 transformations independently of the
CAD host. For A3 readback, ezdxf 1.4.5 supplies circular arc control points
and Bézier flattening. Shapely 2.2.0 checks label clearance against half the
measured stroke width plus 0.002 mm for curve approximation. These are API
calls. No upstream source was copied. Rechecked 63 pages from six drawing
sets. Tests also rejected cropped pages, altered pen widths, displaced
dimensions, text under curves and changed DXF plot settings.

The reopened 1:100 floor viewport matched the paper window. The PDF contained
234 text objects including dimension text. All 36 placed labels remained in
their reserved areas. Tests changed the viewport scale, inserted a segment
through text and altered the register. The [public preview](evidence/model-readback/office-plan.png)
is the synthetic office at 1:40. These checks cover DXF and PDF, with no DWG
acceptance or claim of official approval.

### Paged air and space schedules

Compared the existing air calculations, floor location checks, CAD table
primitives and [ASHRAE duct design chapter](https://handbook.ashrae.org/Handbooks/F21/SI/f21_Ch21_si.aspx).
The [MIT SI functions](../src/bsa/_air/section_duty/upstream.json) already retain
round and rectangular area and mean velocity from
[hvac-fitting-loss at 5158848](https://github.com/JeremySimonneau/hvac-fitting-loss/blob/5158848247c35fb0a45b97a60c392829fac6b6d2/hvac_pressure/core.py).
Reused these unchanged. The new local code selects a measured inlet at an
axis end, checks a reciprocal joint and separates tap flows. No upstream
fitting tables or pressure coefficients enter the calculation. A measured
area supports a nominal speed even if rectangular roll is still under review.

The plan and schedule sheets share the existing A3 template. The PDF renderer
accepts the discipline palette, with line weights from the same records used by
the DXF writer. Five saved inspections were exported and replayed in seven
formats each. All five network targets per case reproduced the inlet decisions.
One disconnected inlet lost its velocity. The two room-only targets omit
ducts by design. The baseline IFC produced three sheets with 26 ducts, four
devices, 12 terminals, 16 rooms and two scoped branch reviews. PDF readback
checked 1,123 text positions. A separate synthetic test paginated 70 terminals.
Tests changed an editable cell, an individual PDF, the bound set and CSVs.
Each edit failed independent replay.

### Duct references and key plans

Compared [Autodesk's callout types](https://help.autodesk.com/cloudhelp/2025/ENU/Revit-DocumentPresent/files/GUID-0B2E5E33-7410-47AB-91E4-B76B0D9D7E87.htm),
[BSA split system details](../src/bsa/split_system/detail.py) and
[plant drawing checks](../src/bsa/plant/routed_details.py). Reused the
existing [NetworkX component traversal](../src/bsa/_bim/owner_components/upstream.json)
from [49ca229](https://github.com/networkx/networkx/blob/49ca2290b80c1389eb4d8d8e49dcba73f8fec016/networkx/algorithms/components/connected.py).
The module and BSD licence moved unchanged to BIM. The old knowledge import
remains available. Shapely 2.2.0 clips boundary linework using intersection
from `set_operations.py` (SHA-256
`e0e3184600f849f84955f9a1e3c7558666ce433432aa2f60773642e66d2d244c`).
Only the API is used. BSA draws from its own measured axis and section data.

The plan and detail views share the leader placement routine. Both take
duct references from the inlet schedule. Reopening two sets matched all
seven long-run callouts to the corresponding DXF entities and inlet rows.
The dense plan showed four callouts and retained all 26 references in
the details. Short runs and unresolved geometry still need review.

Five reopened IFCs produced five six-page A3 sets. Each had one floor plan,
two schedules and three details at 1:50, 1:25 and 1:25. All 26 runs per set
had tagged positions. A detached terminal no longer contributed projected
spacing to the connected group. A full table test caught a centre tick
through the last row. Shortening that tick kept the reference outside the
text. Checks cover the PDF and DXF, with no native DWG acceptance.

## Annual evaluator for measured rooms

The [multizone evaluator](energy/ANNUAL_EVALUATOR.md) reuses the existing
OpenStudio 3.11.0 and EnergyPlus 25.2.0 host adapters, thermal audits, IFC solid
checks and model readers. No new engine code is vendored. The saved weather link
uses [OpenStudio's relative URL implementation](https://github.com/NatLabRockies/OpenStudio/blob/v3.11.0/src/model/WeatherFile.cpp#L277-L306).
[EnergyPlus intake fan heat and electricity](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/ZoneEquipmentManager.cc#L5887-L5926)
are already part of the simulation. The separate duct pressure is an input.

Nine representations of three synthetic rooms were converted, reopened,
simulated and replayed. The 71 native hourly series per result agreed with
their independent reruns. On one local file with 621,960 report rows, sharing
one read-only snapshot across the four existing audits reduced the measured
extraction time from 6.35 s to 0.98 s. This excludes model generation and
solver time. Tests cover rejected geometry, a heating shortfall, pressure
feedback and changed reports with rewritten hashes. The example is a
comparison under declared assumptions, with no engineering sign-off.

## Engineering records

| Engineering task | Evidence and decisions |
| --- | --- |
| [Room layouts, outlets and DX services](research/ROUTED_ROOMS.md) | Outlet coverage, equipment selection, service routes and revisions |
| [Ventilation and air handling](research/VENTILATION.md) | Pressure budgets, filters, ventilation openings, heat and moisture |
| [Operating conditions and the envelope](research/OPERATING_CONDITIONS.md) | Winter capacity, operating schedules, controls and room boundaries |
| [Editable networks and floor drawings](research/NATIVE_NETWORKS.md) | Native branches, transitions, fittings, labels and physical connectivity |
| [Shared air and split systems](research/SYSTEM_SELECTION.md) | System choice, gravity drains, return air, issue packages and revisions |
| [Native model verification](research/NATIVE_REVIEW.md) | Connector direction, terminal duties, hydronic services, schedules and warnings |
| [Performance analysis and independent review](research/PERFORMANCE.md) | Annual simulation, fan response, operating points and controls |
| [Outdoor installations and field checks](research/FIELD.md) | Noise, weather, airflow measurements, service clearance and placement |
| [Building cases and retrieval](research/BUILDING_CASES.md) | Residential systems, roof plant, design cases and evidence for reuse |
| [Tool selection and project data](research/PLATFORM.md) | Drawing tools, IFC, project identity, analysis inputs, MCP and release handling |
| [Engineering calculations and upstream sources](research/ENGINEERING.md) | Airflow, CFD, water, lighting, electrical checks and earlier upstream evaluations |
| [Commands and engineering workflows](research/WORKFLOWS.md) | Design iteration, source binding, multi-service workflows and output checks |
| [CAD and BIM adapters](research/CAD_BIM.md) | Revit, IFC, DWG readback, bridge selection and native floor delivery |

Add new findings to the relevant task record. Keep source code, example data and
standards permissions separate. Record the location of the maintained code or
adapter and the regression result. Put temporary output in the [work area](workflow/STORAGE.md).

## Port path indexing

The [local NetworkX 3.7 copy](../src/bsa/_bim/port_paths/upstream.json)
retains the [upstream traversal](https://github.com/networkx/networkx/blob/49ca2290b80c1389eb4d8d8e49dcba73f8fec016/networkx/algorithms/shortest_paths/unweighted.py)
and its BSD licence. The new [BSA index](../src/bsa/_bim/port_paths/index.py)
keeps one shared prefix per reached port. Only a requested route becomes a list.
The order of equal-length paths still follows the neighbours supplied by the caller.
This index answers reachability questions. Pressure and unique-path checks remain separate.

On Python 3.12, a synthetic directed chain of 4,001 nodes was traced from node 0
to nodes 1000, 2000, 3000 and 4000. With the graph already built, median time for
seven builds and lookups on the local test machine fell from 49.65 to 1.14 ms per run.
Peak traced Python allocation in a separate run fell from 64,420,088 to 455,960 bytes.
These measurements exclude model loading and do not predict whole-project speed.
[Differential tests](../tests/test_port_index.py) compare all reachable paths for
561 starts and exercise a 20,001-node chain. Five existing saved Revit inspections
of the floor benchmark produced identical review records with both implementations,
including failed checks for disconnection and redistributed terminal duties.

## Air duty review and tool registration

The [module review](platform/MODULARITY.md) separates existing per-terminal
checks from model traversal. The calculation uses the original BSA comparison
in L/s. Physical path tracing retains the existing attributed implementation
in `_bim/port_paths`. No new numerical algorithm, SDK or external dependency
was introduced. The MCP boundary uses the same pinned Python SDK and fixed worker
operations. The review records the differential checks and remaining host limits.

## Signed Horizun Revit bridge trial candidate

The [Revit bridge record](research/CAD_BIM.md#signed-horizun-revit-bridge-trial-candidate)
covers the pinned host adapter, trial results and installation constraints.

## Survey orientation, thermal enclosures and leaders on reopened plans

The [survey corrections](research/PERFORMANCE.md#survey-orientation-thermal-enclosures-and-leaders-on-reopened-plans)
document the model inputs and checks used by the outdoor siting comparison.

## Net glass from native geometry

The [common rectangle check](../src/bsa/_bim/readback/glazing.py) reuses BSA's
room footprints and prism surfaces. The [MOOSAS scenario](simulation/MOOSAS_STUDY.md#measure-the-glass-in-the-model)
binds pressure and operable fractions by ID. It accepts exactly one source
for geometry. The adapters below use the existing pinned libraries or
installed hosts. No new solver, proprietary library or copied algorithm
enters the package.

- [SketchUp groups](https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/struct_s_u_group_ref.html),
  [face loops](https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/struct_s_u_face_ref.html)
  and [tags](https://help.sketchup.com/en/sketchup/controlling-visibility-tags)
  allow a survey group to be transformed independently of its room.
- IFC4 [IfcAnnotation](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/FINAL/HTML/schema/ifcproductextension/lexical/ifcannotation.htm)
  and [IfcCurveBoundedPlane](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/FINAL/HTML/schema/ifcgeometryresource/lexical/ifccurveboundedplane.htm)
  represent a surface measurement without assigning a product size, material
  or frame. The IFC reader composes the room, object and plane placements.
  IfcOpenShell 0.8.5 independently tessellated both 1.92 m² patches.
  IFC4 EXPRESS validation reported no issues on the mixed service fixture.
- The pinned [MOOSAS topology converter](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/model/io/gbxml/__init__.py)
  attaches an opening to a surface. BSA recovers its polygon and actual
  parent through MoosasPy on reopening. Untagged glazing stays count-only.

A [standalone SKP fixture](../tests/fixtures/sketchup_glazing.py) used
differently placed groups without BSA dictionaries. The installed C API
measured a 48 m² room, 144 m³ volume and 3.84 m² of net glass. A skew pane
and a pane 30 mm off the wall were rejected. The CLI implementation and an
independent MCP session reopened the SKP, IFC and native Turtle files.
The three paths produced byte-identical geometry, annual solver input,
8,760-hour MOOSAS and Ubuntu EnergyPlus tables, daylight data and CONTAM
input. Raw MOOSAS IDF object order varies between processes. In one trial
this changed total thermal cooling by 0.00000023 kWh. Measured studies order
only the solver copy and retain the original. The scenario-only replay
retains its original comparison rules.

Moving just the east pane 125 mm changed the native mean from 270.47 to
289.82 lx at the same twelve points under the same synthetic overcast sky.
The steady flow stayed 689.02 m³/h under the same prescribed pressures and
opening areas. Both runs retained a wet-bulb convergence warning. This
tests geometry propagation. A design recommendation requires a sampling
study, credible exposure and project-specific boundary data.

The local 13,156-file MOOSAS installation also retained its full original
digest in eight interleaved verification runs. Median wall time was 5.27 s
with sequential traversal and 3.20 s with bounded ordered reads on the same
Windows machine. Disk load varies. The check reads every file on every use.
[Regression tests](../tests/test_moosas_runtime.py) cover order, file changes
and directory links.

### Blender, 3DM and DXF net glass

Checked [Blender world matrices](https://docs.blender.org/api/current/bpy.types.Object.html#bpy.types.Object.matrix_world),
[mesh connectivity](https://docs.blender.org/api/current/bpy.types.Mesh.html),
[Rhino mesh faces](https://mcneel.github.io/rhino3dm/python/api/reference/rhino3dm/MeshFaceList.html)
and [ezdxf 3DFACE](https://ezdxf.readthedocs.io/en/stable/dxfentities/3dface.html).
These extensions use the existing adapters and pinned packages. Blender
5.2.3 reads local vertices in a background process. The BSA host checks
the resulting world coordinates with the same polygon engine used for IFC
and SketchUp. Rhino uses double-precision mesh vertices and the room
extrusion UUID. In DXF the first room ring has a native handle referenced
by XDATA group 1005. The [6.01 gbXML schema](https://github.com/GreenBuildingXML/gbXML_Schemas/blob/master/GreenBuildingXML_Ver6.01.xsd)
requires a surface type, a construction reference and an opening type for
a window on a wall. A bare glass rectangle cannot establish these fields.

The [CAD](../tests/test_cad_glazing.py) and [Blender](../tests/test_blender_glazing.py)
fixtures cover independently authored geometry, shifted faces, deleted
objects and damaged host relationships. A real MCP export from SKP to all
nine targets reopened and replayed. The six service formats retained the
seven objects, twelve connectors and two glass faces. All six passed the air
checks. MOOSAS Turtle retained the room and both panes. The legacy XML/GEO
and gbXML summaries reported the two missing glass faces and service counts.

The synthetic study ran with eight inputs from seven formats, including two
independent Blender representations. Each was rerun from disk. Relative to the
independent SKP, the maximum absolute difference across all 8,760 hourly
EnergyPlus room temperatures was 0.000000118 °C or less. The maximum hourly
difference in heating or cooling was below 0.000000060 kWh thermal. The
12-point daylight files matched exactly and the steady flows matched.
These figures describe the particular fixture and coordinate precision.
They provide no bound on the accuracy of a real building model.

### Net glass drawings and performance schedules

Reviewed the published window schedules for
[Luen Wo Market, PDF page 71](https://www.heritage.gov.hk/filemanager/heritage/en/content_207/LuenWoMarket_Resource_Kit-Eng_R1.pdf#page=71)
and [Homi Villa, PDF page 93](https://www.heritage.gov.hk/filemanager/heritage/tc/content_225/Homi_Villa_Resource_Kit_Chi_R1.pdf#page=93).
Their elevation references, window marks and level information informed the
[original A3 set](bim/GLAZING_SET.md). BSA uses a local room-floor datum,
clear extents, view direction and a separate register. A model pane alone
does not establish a rough opening, frame type or finished floor level.

The existing SketchUp and other native readers already extract pane
corners. The new [wall schedule](../src/bsa/_bim/readback/glazing_schedule.py)
and [plotter](../src/bsa/_cad/glazing_sheets/) use BSA's room geometry,
paper-space checks, common grid, vector renderer and the pinned ezdxf
reader. No third-party artwork, additional engine or code import was
needed. The drawing check reconstructs 3D positions from saved elevation
polylines. It keeps locator symbols off the pane layer. The optional
analysis reuses the installed MOOSAS and EnergyPlus adapters, checks the
original scene and [retotals hourly data](../src/bsa/_simulation/moosas_case/periods.py).

The [synthetic example](evidence/model-readback/glazing.pdf) was generated
from the public JSON and the bundled weather scenario with the optional
Ubuntu run. All five A3 pages were visually reviewed. A second PDF reader
confirmed 16 link destinations. The independent annual report retained
one wet-bulb convergence warning. The geometry-only path issued three
sheets without a simulation. A separate MOOSAS-only test included monthly
inputs and omitted EnergyPlus thermal values.

Eight inputs across seven formats and an additional 125 mm pane shift
ran through a fresh MCP server and CLI replay. Each of the nine sets
had 18 editable dimensions. Recovering the two pane outlines from DXF
gave a combined area within 0.000001 m² of 3.84 m² for these fixtures.
The independent SKP, its IFC and its MOOSAS Turtle conversion gave identical
PDFs. The other JSON fixture and its DXF and 3DM matched each other.
The tagged Blender model matched the latter at the rendered text and
pixel level. The independently authored Blender mesh retained its own
room name. The shifted east pane returned 2.325 m and 2.075 m offsets.
The [regressions](../tests/test_glazing_set.py) include stacked panes,
continuation links, altered dimensions and changed files with refreshed
hashes. The checks cover model consistency and PDF review only.

## Measured daylight and numerical sensitivity

BSA's [electric lighting](../src/bsa/_lighting/lighting.py) consumes IES
sources and explicit fitting positions. The new daylight check instead
reuses the [room and glass contract](bim/MODEL_EXCHANGE.md#net-glass),
the single-zone RDF exporter and the verified MOOSAS installation.
The [MOOSAS runner](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/simulation/radiation/runner.py)
and [optical exporter](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/simulation/radiation/scene.py)
remain unmodified in the pinned host. The new
[adapter](../src/bsa/_simulation/moosas_light/) checks the geometry
actually sent to Radiance and runs only fixed profiles locally. The
[grid and comparison code](../src/bsa/_lighting/daylight_analysis/) is
independent of the native host. No new third-party code is bundled.
The [Radiance material description](https://radsite.lbl.gov/radiance/refer/refman.pdf#page=9),
[sky arguments](https://radsite.lbl.gov/radiance/man_html/gensky.1.html)
and [irradiance options](https://radsite.lbl.gov/radiance/man_html/rtrace.1.html)
inform the file checks and isolated repeats.

The original and displaced SKP fixture
each yielded 28 optical triangles, 176.16 m² of opaque surface and 3.84 m²
of clear glass. The recovered normal transmittance agreed with the assumed
0.70 within 0.000001. Reversing the fine sensor sequence changed the mean
of the baseline by only 0.0764 lx but changed one point by about 19%.
The [paired review](simulation/DAYLIGHT_REVIEW.md#reproduced-example)
kept a HOLD for the 125 mm move. The direction of the native mean change
reversed after increasing ray sampling. [Independent geometry tests](../tests/test_daylight_analysis.py)
and [host replay](../tests/test_moosas_daylight.py) include holes and
disconnected clipped cells, hidden glass, changed sensor order, modified
RGB records and relocation of the saved results. The MOOSAS study itself
still requires a single ring. No daylight credit enters the energy model.

The CLI wrote 56 files for the paired SKP case. A fresh MCP server
recomputed and verified them from the two original models and study inputs.
A separate finer diagnostic with 3,072 cell centres, 32,768 divisions
and eight bounces returned 334.69 and 334.60 lx. The mean difference
remained too small to support a placement decision.

## Daylight plan, difference map and numerical register

The [Berkeley Lab daylight distribution study](https://eta-publications.lbl.gov/sites/default/files/daylighting-nytimes-final.pdf#page=221)
describes comparing plan illuminance at a common scale. The
[Luen Wo Market record drawings](https://www.heritage.gov.hk/filemanager/heritage/en/content_207/LuenWoMarket_Resource_Kit-Eng_R1.pdf#page=71)
informed the shared reference and drawing conventions. The original
[BSA views](../src/bsa/_cad/daylight_sheets/) use existing A3 borders,
scale references, linked sheet numbers and measured glass marks.
Clipped strokes and circles use the same editable DXF primitives,
Shapely and vector PDF renderer as other plans. No external drawing,
template or graphics code was copied.

Eight model inputs across seven adapters reproduced the same 768
fine-grid values at the screen settings and each passed independent
replay. At the review settings, the CLI produced [four A3 pages](evidence/model-readback/daylight.pdf)
from the two public JSON models and an identical PDF from the two
independently authored SKPs. An additional check recovered 2,304 DXF
points and bands per set, six overall dimensions, 12 PDF destinations
and 48 m² on each plan. All pages and a grayscale rendering of the
difference map were reviewed. [Tests](../tests/test_daylight_plots.py)
cover both the two-page and four-page paths, one-millimetre point
changes, wrong layers and a changed index. Two separate AutoCAD Core
Console tests timed out at startup. No native DWG approval is claimed.

## Annual workplane daylight from the same model

The existing single-sky trace cannot measure annual hours or direct exposure.
Use the [pinned MOOSAS runner](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/simulation/radiation/runner.py#L261)
through an isolated adapter. Its [optical exporter](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/simulation/radiation/scene.py)
and [Radiance tools](https://radsite.lbl.gov/radiance/man_html/gendaymtx.1.html)
remain in the verified installation. No native source, executable or weather
file was copied into the repository. The adapter selects float sky output
and the low-discrepancy sampling switch on the pinned Windows build.
[The Radiance maintainer](https://discourse.radiance-online.org/t/is-it-possible-to-set-the-seed-for-the-monte-carlo-simulation/5628)
describes the limits of repeatability. Two default runs differed by as
much as 1,673 lx at one point-hour. The new settings reproduced the
48 and 192 point test arrays exactly on this machine. Binary output
also avoids three-significant-digit sky rounding.

The [EPW data dictionary](https://bigladdersoftware.com/epx/docs/24-2/auxiliary-programs/energyplus-weather-file-epw-data-dictionary.html)
and the [Radiance weather converter](https://github.com/LBNL-ETA/Radiance/blob/master/src/cv/epw2wea.c)
informed the input checks. The installed converter rounded the test
longitude from 116.383 to 116.38 degrees. BSA writes numeric WEA rows
from its checked EPW inputs, preserving coordinates and fractional time
zones. A Zurich IFC test retained 12 early-morning brightness warnings
in each grid, all outside the selected 2,610 occupied hours.

BSA independently measures the optical meshes and sensor supports,
reassembles every hour from the solver matrices in double precision
and recalculates point and area summaries. The paired SketchUp review
replayed all 79 files through MCP. Eight inputs across seven formats
matched the SKP screen run for all 1,681,920 fine-grid readings in
each of the total and direct fields. Higher sampling erased the
small change in qualifying area, so the review remains on hold. The
extended comparison replayed all 161 files from the original pair.
See the [study and limitations](simulation/DAYLIGHT_YEAR.md),
[metric tests](../tests/test_annual_daylight.py),
[matrix checks](../tests/test_daylight_matrices.py) and
[host replay](../tests/test_moosas_daylight_year.py).

## Ground and ceiling in the annual copy

The pinned [gbXML importer](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/model/io/gbxml/__init__.py#L781-L798)
creates a zero storey. The [IDF exporter](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/model/io/idf/input.py#L66-L79)
classifies an exterior floor at the first level as ground. The independent
[energy request](https://github.com/KLEGB/MOOSAS/blob/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664/MoosasPy/simulation/energy/input.py#L634-L639)
uses a separate ground level. Keep both engines external. BSA checks the
private graph before removing an unused lower datum and explicitly supplies
the assumed ground elevation. The raw IDF remains available. The annual
copy applies the [EnergyPlus zone origin](https://bigladdersoftware.com/epx/docs/26-1/input-output-reference/group-thermal-zone-description-geometry.html)
to preserve [height above ground](https://bigladdersoftware.com/epx/docs/26-1/input-output-reference/group-location-climate-weather-file-access.html#siteheightvariation).
No solver source was copied.

With the same 48 m² ground-contact test room, the upstream template recorded
a 4 m ceiling for a 3 m prism. Even after fixing floor exposure, leaving
the zone origin unchanged at a +3 m drawing datum shifted annual cooling by
8.20 kWh thermal. With the measured height and corrected origin, Ubuntu
EnergyPlus 26.1 produced 2,831.03 kWh heating and 1,548.33 kWh cooling
at −3, 0 and +3 m. The largest absolute annual difference was below
0.000001 kWh. SQL returned 0, 1.5 and 3 m for the floor, centroid and roof.
The wet-bulb iteration warning on 25 February remains. These are synthetic
ideal loads. See [scope and replay](simulation/MOOSAS_STUDY.md#project-elevation-and-thermal-ground),
[height and winding tests](../tests/test_moosas_datum.py) and
[receiving SQL checks](../tests/test_moosas_annual.py).

## SketchUp occurrences and room extracts

The earlier SKP survey path read root groups. The independent reader now
uses Trimble's [entity collections](https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/struct_s_u_entities_ref.html),
[component instances](https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/struct_s_u_component_instance_ref.html)
and [instance paths](https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/struct_s_u_instance_path_ref.html).
For nested groups and component instances it adds a real face as the leaf.
On the installed C API 11.0 a path without the leaf did not return the final
instance ID. Checking the entire path and its native transform against the
traversed instances distinguished two placements of the same definition.
BSA uses the installed signed API only. The [small test SKP](../examples/model-readback/office-pair.skp)
was created with the [independent fixture](../tests/fixtures/sketchup_assemblies.py).
No desktop process, extension or Trimble binaries are included.

IfcOpenShell's [ExtractElements](https://github.com/IfcOpenShell/IfcOpenShell/blob/v0.8.0/src/ifcpatch/ifcpatch/recipes/ExtractElements.py)
copies IFC entities with spatial parents. It does not address selection from
other hosts. Reuse the common BSA model, pane-to-room identities and registered
writers. No new package or imported implementation is required.

Four independent assemblies reopened in all nine targets, including stacked
and rotated occurrences. Five saved Revit inspections supplied two-room
extracts while retaining the full observed networks. These were recorded
inspections, with no new RVT session. See [selection tests](../tests/test_room_selection.py)
and [native invalid geometry cases](../tests/test_sketchup_assemblies.py).

The [two-office walkthrough](bim/MODEL_EXCHANGE.md#select-rooms-before-conversion)
produced identical five-page PDFs via the selected SKP and the portable
observation through IFC. The seven glass-preserving routes each supplied
8,760 hours of independently verified EnergyPlus results. Across the seven,
the largest hourly differences from SKP were 0.00000136 °C or less and
0.00000043 kWh or less. The largest annual ideal-load difference was under
0.0002 kWh. Blender stored a 1.6 m width as 1.5999984741 m, consistent with
its two single-precision vertices. Both shell-only outputs were rejected by
the measured-window scenario. This checks a synthetic assembly, without
certifying a building, the application UI or a construction issue.

## gbXML room envelope

The [7.03 schema documentation](https://www.gbxml.org/schema_doc/7.03/GreenBuildingXML_Ver7.03.html)
defines the separate gross surfaces, openings, zone links and SI construction
fields used in this [optional transfer](bim/GBXML_ENVELOPE.md).
Checked the [official XSD](https://github.com/GreenBuildingXML/gbXML_Schemas/blob/master/GreenBuildingXML_Ver7.03.xsd)
at Git blob `d4cd02bf98db335ad0482e570c965d60a3a5a214`, SHA-256
`74d29fcd38d31dfa1906518c1cbfcc8a9999f2b88e4808d021a92b3e0a9c03ea`.
Only a local test copy was used, with external resolution disabled. No
downloaded schema or translator source is required by the exchange writer.

Checked OpenStudio 3.11.0 upstream [version and geometry handling](https://github.com/NatLabRockies/OpenStudio/blob/v3.11.0/src/gbxml/ReverseTranslator.cpp)
and [construction and glazing translation](https://github.com/NatLabRockies/OpenStudio/blob/v3.11.0/src/gbxml/MapEnvelope.cpp)
at blobs `836e8e69ab404b5dca297fb181016d1b941de7ab` and
`e131aea9bdd71419680b88419929f7f59ba3e4a4`. The initial 6.01 test passed
its own XSD but the SDK skipped its schema check. The SDK validator rejected
the 7.03 file with extension `.gbxml`. Using `.xml` for that profile
produced a valid document and imported one space, one thermal zone, six
surfaces, two operable windows, the four ordered opaque layers and two
simple glazing materials with zero translator errors or warnings.
The historical 6.01 shell writer keeps its original file and defaults.

BSA supplies the [profile and strict native checks](../src/bsa/_bim/model_adapters/gbxml/envelope/).
It shares wall numbering, pane measurements and opaque layer validation
with the existing geometry and energy modules. The material example uses
the synthetic office template from the pinned MOOSAS 1.3.5 run. It makes
no material or regulatory inference from geometry. See
[malformed data and replay tests](../tests/test_gbxml_envelope.py).

Both SKP and JSON produced the same 7.03 bytes. The saved XML returned
through IFC, SKP, Blender, Rhino, DXF, neutral JSON, MOOSAS RDF and gbXML.
The largest clear dimension difference was under 0.00000153 m in Blender.
Using the same separate MOOSAS study assumptions, all seven EnergyPlus
series matched the direct SKP case for 8,760 hours, including checks against
both SQLite outputs. The linked five-sheet PDF also matched byte for byte.
These tests check geometry transfer. They do not establish that an
independent simulation has applied the XML material properties.

## OpenStudio site and envelope transfer

Use the [pinned OpenStudio SDK](../pyproject.toml) for reading and writing
native OSM objects. For 3.11.0, checked
[Model.cpp](https://github.com/NatLabRockies/OpenStudio/blob/v3.11.0/src/model/Model.cpp#L1891-L1912)
at blob `47f31580b5e0b814de45de569ebd1451be30fe37`. Staging just the
model and invoking VersionTranslator directly avoids the companion workflow
lookup. Upstream [PlanarSurfaceGroup.cpp](https://github.com/NatLabRockies/OpenStudio/blob/v3.11.0/src/model/PlanarSurfaceGroup.cpp#L51-L96)
at `c32972f14c0c24fe817788e138ee6ecc94775430` and
[Building.cpp](https://github.com/NatLabRockies/OpenStudio/blob/v3.11.0/src/model/Building.cpp#L954-L957)
at `dc23546c8073489b07c041ffef9907640e9d4285` establish the site transform.
Checked [Space.cpp](https://github.com/NatLabRockies/OpenStudio/blob/v3.11.0/src/model/Space.cpp#L1027-L1102)
at `a35deddbe367e0cd1a5fb29eb8daf2053df017f9` for quantity overrides
and [SubSurface.cpp](https://github.com/NatLabRockies/OpenStudio/blob/v3.11.0/src/model/SubSurface.cpp#L502-L519)
at `b06e31377970e586efe2b0a18e91c97b93aed548` for frame handling.
No OpenStudio sources are redistributed by this change.

The [reader](../src/bsa/_bim/model_adapters/osm/) reuses BSA's shell,
wall patch and glass checks. The [optional import](bim/OPENSTUDIO.md)
uses the SDK translator, adds provenance and compares the actual saved
layers, boundary conditions and exposed polygons. The annual evaluator
and this transfer share OSM reference normalization.

The existing three-zone design measured 48, 24 and 30 m² with a 30° building
rotation. Four ordinary windows stayed in native evidence. A second SDK
test combined relative north, placement, stacked spaces, zone multipliers
and explicit quantity overrides. Two interface runs, two oblique placements,
a concave L-shaped room and multilingual punctuation all passed independent
translation and read-only replay. The tagged room round-tripped to identical
gbXML bytes. MOOSAS using the same independent study template also matched
the original seven hourly series and the five-page PDF after OSM transfer.
See [SDK regressions](../tests/test_openstudio_exchange.py).

## Thermal envelope transfer

The [optional model-based study](simulation/THERMAL_ENVELOPE.md) reuses
the shared [room and layer checks](../src/bsa/_bim/room_envelope.py),
the signed SketchUp library, the gbXML and OpenStudio readers and the
existing native MOOSAS and Ubuntu workflows. The study keeps the template
for MOOSAS loads, steady airflow and the optical model. Only the separate
EnergyPlus annual copy receives the model constructions.

- [MOOSAS 1.3.5](https://github.com/KLEGB/MOOSAS/tree/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664)
  supplies the IDF exporter and its pruning function. Checked the runtime
  files in `MoosasPy/model/io/idf`. SHA-256 for `materials.py` was
  `7e8d446444f490f46b25d3a3a065c943c54ddfa24b59db3bc46071e64f495fa3`,
  and for `construction.py` it was
  `8b5466e60eb73474684bf661d140f915205cb3b2cb5a38a2247e32930f549300`.
  [The adapter](../src/bsa/_simulation/moosas_case/native/materials.py)
  uses Eppy to assign and reopen ordered layers. No upstream code is copied.
- The two 26.1 hosts use the same EnergyPlus IDD with SHA-256
  `0bc882a38e9229c28289615ac6469a990f9050a4f95b071ac89584ffaac58e59`.
  Checked the [simple glazing inputs](https://bigladdersoftware.com/epx/docs/26-1/input-output-reference/group-surface-construction-elements.html)
  and [Material.cc](https://github.com/NatLabRockies/EnergyPlus/blob/v26.1.0/src/EnergyPlus/Material.cc#L3103-L3324)
  at blob `e290cc51f3383284c1af048280e9a0b4e60bd04c`. The solver derives
  an equivalent layer from the declarations. Both sets of values appear on
  the sheet. The [SQL checks](../src/bsa/_simulation/moosas_annual/materials.py)
  follow the [roughness enum](https://github.com/NatLabRockies/EnergyPlus/blob/v26.1.0/src/EnergyPlus/Material.hh#L164-L174)
  at `63d641eac81f2eb909f360a22ced2c03a4325dec` and the
  [native layer links](https://github.com/NatLabRockies/EnergyPlus/blob/v26.1.0/src/EnergyPlus/SQLiteProcedures.cc#L878-L894)
  at `9a6bea129fef64309cc05bf3ff8c91897b77c124`. The engine performs the
  thermal calculations. BSA checks the assignments and receiving evidence.
- For the [A3 sheet](evidence/model-readback/thermal.pdf) reviewed the
  [ArchSD BIM guide, p. 37](https://www.archsd.gov.hk/media/reports/practices-and-guidelines/BIM-guides/BIM_Guide_for_Facilities_Upkeep_Ver3.1_FINAL.pdf#page=44),
  the [Homi Villa window schedule](https://www.heritage.gov.hk/filemanager/heritage/tc/content_225/Homi_Villa_Resource_Kit_Chi_R1.pdf#page=93)
  and the [Buildings Department layer conventions](https://www.bd.gov.hk/doc/en/resources/codes-and-references/code-and-design-manuals/OTTV1995_e.pdf#page=8).
  The original BSA layout aligns numbered schematic sections over ruled
  schedules and keeps notes and issue fields at the right. The diagrams
  indicate order only. No OTTV assessment or approval is implied.

Thirteen native runs and separate replays checked all seven hourly values
for 8,760 hours each. Three gbXML and OSM pairs agreed exactly. The six
DXFs reopened with 18 native dimensions, no audit errors and no repairs.
Inspected the rendered A3 pages and all 21 PDF destinations. CLI and MCP
produced the same reference PDF. The earlier five sheets replayed unchanged.
The [IDF tests](../tests/test_moosas_materials.py), [native run](../tests/test_thermal_envelope_live.py)
and [sheet tests](../tests/test_thermal_sheets.py) cover assignment changes,
in-memory database edits, pagination, navigation and untrusted labels.

## Measured daylight results in SketchUp

The [MOOSAS SketchUp colour procedure](https://github.com/KLEGB/MOOSAS-Sketchup/blob/1a593f8d4a9a61864865173e470dbc40c20e4731/skp/src/MoosasDayligt.rb#L169-L214)
is small and self-contained. The [BSA port](../src/bsa/_lighting/daylight_analysis/palette.py)
preserves the two branches, clamping and byte truncation, with no
dependency on Ruby or a running desktop. The [source manifest](../src/bsa/_lighting/daylight_analysis/palette.json)
records the commit, original hashes and changes. The
[MIT notice](../src/bsa/_lighting/daylight_analysis/palette.LICENSE) is included.
Annual scale limits are separate BSA conventions. Clipping a display never
changes a stored value.

We also checked the older [radiation exports](https://github.com/KLEGB/MOOSAS/blob/f58eb88f5b114232fd75ef976119d9bf6d4c8d08/MoosasPy/simulation/radiation/__init__.py).
The inspected 1.3.2, 1.3.3 and 1.3.4 revisions shared the same module
(blob `554deb2f304e3ea042f833503358e354b5aa69e5`), without the
`build_daylight_grids` symbol requested by the [desktop daylight job](https://github.com/KLEGB/MOOSAS-Sketchup/blob/1a593f8d4a9a61864865173e470dbc40c20e4731/skp/scripts/daylight_job.py).
The [main job](https://github.com/KLEGB/MOOSAS-Sketchup/blob/1a593f8d4a9a61864865173e470dbc40c20e4731/skp/scripts/main_analysis.py)
also imports the former model resources path. A downgrade would leave the
grid mismatch. Kept the pinned standalone engine, existing BSA clipped
cells, optical checks and annual matrix reconstruction. No automatic
extension activation, upstream script patch or host downgrade.

The [native adapter](../src/bsa/_bim/model_adapters/sketchup/maps/) uses
the installed SketchUp C API for
[faces](https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/struct_s_u_face_ref.html),
[materials](https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/struct_s_u_material_ref.html),
[text](https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/struct_s_u_text_ref.html)
and [cameras](https://extensions.sketchup.com/developers/sketchup_c_api/sketchup/struct_s_u_camera_ref.html).
The BSA [result grid](../src/bsa/_bim/readback/result_grid.py) checks exact
sensor identities, readings, metric support areas, coverage and winding
independently of the host. The [offline viewer](../src/bsa/_cad/result_viewer/)
is original HTML, CSS, JavaScript and SVG. No scripts from the input or
third-party browser runtime are shipped.

The [example](simulation/DAYLIGHT_MAPS.md) ran through CLI and fresh MCP
sessions. An overcast SKP used as the input for the annual study preserved
all 4,204,800 values from the direct 48 and 192 point comparison, counting
8,760 hours and two channels. The [host tests](../tests/test_sketchup_maps.py)
measured 45.91 m² around an internal hole and rejected six independent
native alterations. [Neutral tests](../tests/test_result_grid.py) and
[solver replays](../tests/test_moosas_maps.py) cover clipping, point
identity, profile selection and altered outputs. Headless Chrome with
Playwright Core 1.56.1 in an isolated QA folder exercised both languages,
cell selection, keyboard control, relative files and single-page A3 printing.
Inspected rendered views and print pages. No GUI or construction acceptance
is inferred from the standalone API, and the synthetic design retains HOLD.

## Measured workplanes in IFC and Blender

The [buildingSMART annotation template](https://standards.buildingsmart.org/IFC/RELEASE/IFC4_2/FINAL/HTML/schema/templates/annotation-3d-geometry.htm)
supports surface geometry in a geometric set. Use dedicated IFC4 annotations
and typed property sets so analysis tiles do not become slabs or thermal
surfaces. Retain the existing IfcOpenShell 0.8.5
[geometry and style APIs](https://docs.ifcopenshell.org/autoapi/ifcopenshell/api/style/index.html).
In a direct test of a bounded plane with a 0.09 m² inner loop, the tessellator
returned 3.09 m² of triangles and a 3.00 m² union. Both should be 2.91 m².
Reuse BSA's constrained prism triangulation for cells with holes and
reconstruct support rings from measured facets. Test both area and coverage.

The [Blender mesh API](https://docs.blender.org/api/current/bpy.types.Mesh.html)
provides loop triangles for each saved polygon. Use the host's
[colour conversions](https://docs.blender.org/api/current/mathutils.html)
for workbench materials. Both native adapters implement the same workplane
contract as SketchUp. Keep the colour scale, field and comparison rules
independent of these adapters. No new dependency or copied host code.

Exercised two synthetic window layouts with all three native targets.
Checked four IFC4 files against EXPRESS and 768 reopened sensor records.
Sampled 768 cell centres from four Blender 5.2.3 LTS renders within one
8-bit channel level. [IFC](../tests/test_ifc_maps.py) and
[Blender](../tests/test_blender_maps.py) tests cover geometry, colours,
properties and deliberate edits. Both CLI and MCP replays retained HOLD.
In the mixed-host comparison a 0.00000027 m coordinate change on the west
pane was below the existing glazing tolerance. Report this drift separately
from the 0.125 m east move and preserve the original analysis inputs.
The round trip matched all 8,409,600 annual
values on two grids. Only this room, its glass and these sensor fields
were checked. Tolerances and coverage are binding even for a display copy.

## Supply routing inputs from a measured building

For the [routing study](bim/ROUTING_SITE.md), reuse
[metric room and frame geometry](../src/bsa/field/spaces.py), saved
[IFC prism checks](../src/bsa/_bim/ifc_space_surfaces.py), the
[obstacle writer](../src/bsa/_bim/obstacle_boxes.py) and the neutral
room and envelope readers. The existing [terminal grid search](../src/bsa/_air/terminal_grid_search.py)
selects room grids with a catalogue. [Pressure optimisation](../src/bsa/_networks/route_optimize.py)
compares routes for one prescribed pipe. [Routed annual simulation](../src/bsa/plant/routed_annual.py)
expects selected systems. None supplies the search graph for unconnected
rooms with explicit door-head conditions. Preserve these specialised
engines. Construct the new graph separately.

The Swiss Dwellings v3 data dictionary
explains floor, unit, polygon and default height fields. Credit Matthias
Standfest et al. and Archilyse AG under CC BY 4.0. Use the existing
metric building extract in the external test area. Keep original geometry
and replay the rigid transform. For IFC, use [IfcOpenShell geometry
settings](https://docs.ifcopenshell.org/ifcopenshell/geometry_settings.html)
and [world geometry](https://docs.ifcopenshell.org/ifcopenshell-python/geometry_processing.html)
with subtraction disabled so openings cannot silently clear a wall.
Shapely [oriented envelopes](https://shapely.readthedocs.io/en/stable/reference/shapely.oriented_envelope.html)
provide the plan axes and [coverage](https://shapely.readthedocs.io/en/stable/reference/shapely.covered_by.html)
checks the complete swept clearance. Retain the existing IfcOpenShell
0.8.5, Manifold 3.5.4 and Shapely 2.2.0 dependencies and their native
implementations. No new third-party code or runtime.

[Tests](../tests/test_routing_site.py) mapped 517 edges back into
the original plan and independently checked their round-capped footprints.
All 18 residential feed and terminal pairs required at least one proposed
crossing. Removing the eight crossing options disconnected all three rooms.
The other test preserved every original IFC entity, checked the obstacle
inventory and reopened the three rooms. All 18 pairs remained accessible.
CLI and stdio MCP exchanged and replayed each report on the three cases.
An independent building with a door, column and low obstruction retained
its graph through JSON, IFC, SketchUp C API and Blender. Tests also caught
a thin obstruction between nodes, altered schedules and changed identities.
These tests establish individual geometric access only.

## Mechanical intake in the room-air optimizer

The [seven-zone intake study](energy/ROOMAIR_INTAKE.md) reuses BSA's room
program ventilation writer, duty selection and annual meter reader. Reviewed
the [airflow object reference](https://bigladdersoftware.com/epx/docs/25-1/input-output-reference/group-airflow.html),
the installed 25.2 IDD and the corresponding EnergyPlus source for
[flow density](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/ZoneEquipmentManager.cc#L5387-L5405),
[intake fan electricity and heat](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/ZoneEquipmentManager.cc#L5552-L5586)
and [defrost and crankcase end uses](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/DXCoils.cc#L5277-L5295).
The engine stays external. The new input validation, design increments and
IDF, SQL and hourly comparisons are local code. The four intake cases
and original no-intake selection were independently replayed. Old model
decks, source, plan, results and zone schedule matched byte for byte.
The alternate air-speed check still flags one room in three intake cases.

## Occupied service spaces

[Occupied routing sites](bim/ROUTING_SITE.md#existing-equipment-and-branches)
reuse the neutral equipment envelopes, grid, crossing checks and connection
selector. Reviewed [Shapely distance](https://shapely.readthedocs.io/en/stable/reference/shapely.distance.html)
and [buffer caps](https://shapely.readthedocs.io/en/stable/reference/shapely.buffer.html).
BSA maps the original survey into local axes and applies full clear sweeps
and connection boxes. No third-party code was copied. In Swiss Dwellings
unit 130264, 30 existing reservations removed 55 blocked nodes, one isolated
node and 138 edges. All 18 individual pairs still depend on proposed wall
crossings. Native IFC, SketchUp and Blender input regression and a thin
between-node obstruction were checked separately.

## Combined room-air and outdoor supply readback

[Storey coordination](bim/ROOMAIR_COORDINATION.md) reuses the BSA IFC
adapter, air path reader, room projection, measured survey references,
wall intervals and common exchange file checks. Local code reserves
supply outside diameter separately from air bore and tests each measured
prism against the existing system. Reviewed the [Manifold minimum gap
API](https://manifoldcad.org/docs/html/classmanifold_1_1_manifold.html).
An independent test used IfcOpenShell 0.8.5 and Manifold 3.5.4 to read
native placements, tessellate equipment, reconstruct the specified outside
reservations and check 2,070 solid pairs in four saved models. Maximum
absolute difference was below 1e-12 m. All seven overlaps in the control
remained visible. No EXPRESS findings arose on these files. No library
source was copied. CLI and MCP also cross-replayed the reserved graph with
35 L/s and a separate 1.5 kW unit regression using synthetic power duties.

## Ceiling access during supply selection

[Service hand review](bim/ROOMAIR_COORDINATION.md#check-access-before-ranking-a-route)
reuses the source-bound Samsung provisions, installation panel checks,
local section plane and measured service envelope geometry. The model
reader now owns the supply-tree check and common schedule columns.
Table serialization has no drawing dependency. No external code or
catalogue was added. Three unblocked network examples had an obstruction
at the same left-hand access opening. A fourth cleared both hands.
The original six-file issues replayed unchanged, including the seven
overlaps in the control. A synthetic pair of rooms exercises this
distinction without the private study output.

## Coordinated air-service drawing set

[RoomAir coordination](bim/ROOMAIR_COORDINATION.md#drawing-references) records
the mechanical plans and ArchSD drawing conventions reviewed for this set.
Reuse the pinned IfcOpenShell 0.8.5 and Manifold3D 3.5.4 adapters, ezdxf 1.4.5,
the existing sheet templates and PDF assembly. Keep service access, native
IFC solids, sheet layout and linked output in separate modules. The label
layout is shared with model plans through a compatible import. No external
drawing geometry or source code was copied. Eight reopened packages agreed
on 4,380 clearance comparisons. The outdoor air plan uses Shapely to place
leaders on exposed edges and route them around services. Rechecking four
sets covered 54 sheets, 240 internal links and 2,310 pairs. All 54 leaders
cleared neighbouring equipment, ducts and each other. The duct and access
tables were byte-identical to the originals. Three sets retained installation
holds. All four require site checks.
