# Attribution and upstream integration register

[rhino3dm 8.32.1](https://github.com/mcneel/rhino3dm/tree/8.32.1)
by Robert McNeel & Associates is an optional MIT-licensed file I/O dependency.
It provides OpenNURBS bindings for [3DM exchange](docs/bim/MODEL_EXCHANGE.md#rhino-3dm).
BSA installs the wheel from PyPI and maintains its own reader and writer.

[Ifc2Graph](src/bsa/knowledge/ifc2graph/upstream.json) by Jakob Bjørnskov
(BSD-2-Clause) supplies the adapted storey and space mesh traversal.
The opt-in [BSI (2020) "Medical-Dental Test Files," buildingSMART International](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08/IFC%202.3.0.1%20%28IFC%202x3%29/Medical-Dental%20Clinic),
[BSI (2020) "Duplex Apartment Test Files," buildingSMART International](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08/IFC%202.3.0.1%20%28IFC%202x3%29/Duplex%20Apartment)
and [© Esplan](http://www.esplan.ee/en) IFC examples come from the
[buildingSMART community collection](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The original models stay in the local case folders. BSA derives room measurements
and relationship summaries. This community corpus is test data without a design endorsement.

The local engineering case library uses [BM25Plus](src/bsa/knowledge/bm25/upstream.json)
from Dorian Brown's rank_bm25 (Apache-2.0) and the [connected component traversal](src/bsa/_bim/owner_components/upstream.json)
from NetworkX 3.7 (BSD-3-Clause). Each module ships the original licence and records
upstream and adapted file hashes. Project model rights are separate from these code licences.

The supply-air design reviewer ships NetworkX 3.7's unweighted shortest-path helper
under BSD-3-Clause. BSA maintains the small source module for native port tracing.
[Revision, original hashes, adaptations and licence](src/bsa/_bim/port_paths/upstream.json)

The floor issue ships four additional source modules. Each linked manifest gives the pinned
commit, original file hashes, local file hashes and changes. The corresponding directory
contains the licence and any additional attribution.

| Original work | Shipped algorithm | Manifest |
| --- | --- | --- |
| Shapely contributors and Mapbox polylabel | Interior label point in an irregular room polygon | [BSD-3-Clause and Mapbox notice](src/bsa/_cad/room_label/upstream.json) |
| Manfred Moitzi and ezdxf contributors | Projected area of a closed room boundary | [MIT](src/bsa/_cad/ring_area/upstream.json) |
| Horizun Group | Parse displayed rectangular duct sizes and identify the unit of each axis | [Apache-2.0 and NOTICE](src/bsa/_cad/duct_label/upstream.json) |
| Jeremy Simonneau | Cross-section area, rectangular hydraulic diameter and mean velocity | [MIT](src/bsa/_air/section_duty/upstream.json) |

## Drawing sources shipped from beta.4

The installed package maintains the following source selections. Manifests identify the original revision, covered files and local adaptations. Earlier trials below refer to their recorded releases.

| Maintained source | Drawing operation | Licence and origin |
| --- | --- | --- |
| K-Select Agent Toolkit 0.1.1 | GRD performance requests and native PDF verification | Apache-2.0, including upstream NOTICE. [Manifest](src/bsa/_air/kselect/upstream.json) |
| U-C4N/Autocad-MCP | WCS entity, layer, dimension and hatch fields for guarded CAD inventory and revisions | MIT. [Manifest](src/bsa/_cad/uc4n/upstream.json) |
| pdf2plot | Native vector coordinates and linear/logarithmic axis calibration | MIT. [Manifest](src/bsa/_air/pdf2plot/upstream.json) |
| rectpack 0.2.2 | Fixed-scale view packing | Apache-2.0. [Manifest](src/bsa/_cad/rectpack/upstream.json) |
| textalloc 1.2.4 | Candidate generation and label collision checks | MIT. [Manifest](src/bsa/_cad/textalloc/upstream.json) |
| olefile 0.47 | Revit family PartAtom compound streams | BSD terms plus the original PIL notice. [Manifest](src/bsa/_bim/olefile/upstream.json) |
| scientific-plot-digitizer | Calibrated raster points, also included in the wheel | MIT. [Manifest](src/bsa/_workflow/plot_digitizer/upstream.json) |

The Windows installer downloads Node 26.13.0 and web-ifc 0.0.81 into the private project runtime. It checks the Node distribution SHA-256 and npm integrity, verifies extracted file hashes and retains both licence files. The isolated CadQuery worker installs the existing locked package versions. [Windows runtime manifest](adapters/web-ifc/windows-runtime.json) · [CadQuery lock](adapters/cadquery/requirements.lock)

BSA's DIALux reader was written from the English report layout and the required page/surface contract. The DIALux Agent Toolkit served as a compatibility reference. Manufacturer programs, databases, native reports, and Autodesk executables are supplied by their respective owners. PyMuPDF 1.26.7 is a separately installed dependency under its AGPL/commercial licensing. [BSA reader](src/bsa/lighting_audit/runtime.py) · [PyMuPDF pin](adapters/pdf2plot/lock.json)


The sales-floor benchmark obtains two hash-pinned RVTs from Autodesk's public
mechanical-systems training lesson. The ZIP, RVTs, licensed Revit/Dynamo host and AutoCAD
engine remain external. BSA's original native adapter calls the installed Revit API and the
in-package MOOSAS room module, ezdxf and AutoCAD adapters. The BSA repository distributes the
work order, adapter and derived measurements. [Publisher and source hashes](benchmarks/floor-network/brief.json)

Service opening coordination uses the pinned IfcOpenShell 0.8.5 feature and
geometry APIs, Manifold3D 3.5.4 Mesh64 Booleans and distance, textalloc 1.2.4
and ezdxf 1.4.5. The textalloc package fingerprints are included in the
[installed adapter manifest](src/bsa/_cad/textalloc-1.2.4.json). Existing
upstream licenses and authorship below apply. Native plotting uses the
host's AutoCAD. The [coordination workflow](docs/bim/IFC_SERVICE_OPENINGS.md)
describes the original orchestration and saved-file checks.

The optional [web-ifc readback](adapters/web-ifc/README.md) executes the
unmodified MPL-2.0 web-ifc 0.0.81 distribution from That Open. The npm lock
contains the registry integrity and the [license](third_party/licenses/web-ifc-0.0.81.txt)
is retained. The buildingSMART International Ltd. wall/window input used for
its external-model trial is CC BY 4.0. The [source and modifications](docs/bim/IFC_SERVICE_OPENINGS.md#independent-engine-and-public-model)
identify the new synthetic pipe and clearance.

The issued-pair IDS uses IfcTester's `ids` and `facet` APIs to author a
buildingSMART IDS 1.0 document. The existing pinned IfcTester CLI audits the
saved IFC. The [IfcTester attribution](#adopted-ifctester-cli) applies to both.

The scoped native triangle-mesh conversion reuses the already installed pinned
IfcOpenShell0.8.5 `geom.create_shape(..., geometry_library='cgal-simple')` API.
The installed signature and actual native execution were checked; the original
OpenCascade path remains for other representations and conversion fallback.
No library implementation or native binary is copied or distributed here, and
no new dependency is introduced. Existing upstream notices still apply to a
separately installed runtime; the wheel metadata below is not an audit of every
bundled native component. See docs/REUSE_SURVEY.md for scope and rejected trials.

The optional recorded-lighting source adapter invokes the user's existing
DIALux Agent Toolkit checkout at ade128b7ae446c6ea253776a5ead866280d6bf4a
through its fixed report-read CLI. No upstream source is vendored. No root
license was identified (NOASSERTION), so this integration does not grant
redistribution rights. The checkout, interpreter and environment are supplied
separately by the user. See docs/lighting/LIGHTING_SOURCE_AUDIT.md for executed scope,
source/page binding and limitations. Existing pypdf7.0.0 retains its upstream
license and pinned documents profile.

Reduced-branch revision authoring uses the already pinned IfcOpenShell0.8.5
ShapeBuilder/extrusion/Boolean APIs, Manifold3D3.5.4 checks and existing ezdxf/
AutoCAD adapters. Source binding, unequal-section declarations and independent
prism-volume/port checks are original glue. Existing notices below apply; no
new dependency, upstream engine body or coefficient database is redistributed.
See docs/air/REDUCED_BRANCH_TEE.md.

Native rectangular bend quantity binding reuses the existing pinned IfcOpenShell
profile/Axis reader and SciPy 1.18.1 table engine. Publisher base/correction grids,
derived grids, PDF and images remain private; no coefficient database is
distributed. Generic quantity code and fictional controls are local adapters;
see docs/air/DUCT_ELBOW_QUANTITIES.md for primary references and executed scope.

Complete-network fitting-table studies reuse pinned SciPy 1.18.1 (BSD-3-Clause)
RegularGridInterpolator and the repository's existing source/native guards.
Publisher fitting tables, source PDFs and their transcriptions remain private
and are not distributed. Only the generic adapter, fictional numerical tests
and safe aggregate evidence are committed; see docs/air/SOURCE_FITTING_DATA.md.

Complete represented source-network flow/path analysis reuses existing native
cap and graph adapters and pinned fluids 1.3.1 (MIT, Caleb Bell) Colebrook/Darcy
through duct_equivalent. Source binding/reconciliation is local orchestration;
no new solver or upstream implementation is copied. Existing license notices
remain, and docs/air/SOURCE_NETWORK_ANALYSIS.md records primary references and limits.

Compound rectangular junctions reuse pinned IfcOpenShell 0.8.5 ShapeBuilder
faceted BRep/extrusion/Boolean/port APIs and existing Manifold3D 3.5.4 QA under
the licenses below. The explicit source compiler and polynomial volume/moment
checks are local adapters. No new kernel/dependency was copied or installed;
see docs/air/COMPOUND_JUNCTION.md for upstream references and scoped execution.

Four-port rectangular crosses reuse the existing pinned IfcOpenShell 0.8.5
ShapeBuilder/Boolean APIs and Manifold3D 3.5.4 checks under the upstream licenses
recorded below. The source mapping, explicit prism construction and independent
QA adapter are local code; no new upstream engine or dependency was copied.
See docs/air/SOURCE_CROSS_CANDIDATES.md for references and executed scope.

- KLEGB/MOOSAS, Apache-2.0. BSA ships and maintains the selected surface transformation,
  space model and XML/GEO persistence sources from commit
  `dbf4eb6ed955a1ba9d5052ed0e1d4a9f3411a66c`. Per-file upstream hashes,
  the licence and BSA geometry-only changes are recorded alongside the module.
  [Source manifest](src/bsa/_bim/moosas/upstream.json) · [Notice](src/bsa/_bim/moosas/NOTICE)
- The [daylight colour scale](src/bsa/_lighting/daylight_analysis/palette.py) adapts
  [MoosasDaylight.result_color](https://github.com/KLEGB/MOOSAS-Sketchup/blob/1a593f8d4a9a61864865173e470dbc40c20e4731/skp/src/MoosasDayligt.rb#L207-L214).
  See the [MIT license](src/bsa/_lighting/daylight_analysis/palette.LICENSE)
  and [source record](src/bsa/_lighting/daylight_analysis/palette.json).
- The optional [MOOSAS host](docs/bim/MOOSAS.md) downloads a separate
  [MoosasPy](https://github.com/KLEGB/MOOSAS/tree/fc24f62a8054a69656eb0bb9d7fb4b2f35c0d664)
  distribution (Apache-2.0) and [SketchUp scripts](https://github.com/KLEGB/MOOSAS-Sketchup/tree/1a593f8d4a9a61864865173e470dbc40c20e4731)
  (MIT) with the Python 3.12.10 embeddable runtime. See the
  [release lock](src/bsa/_platform/moosas_runtime/release.json) for all source
  and dependency hashes. Their licences and individual native tool terms stay
  with those installations. No installer binaries or RBZ are distributed by BSA.
- Windows setup uses the Astral python-build-standalone CPython 3.12.16 distribution
  when a tested interpreter is unavailable. The pinned archive retains its Python
  and bundled-library licences in the installed runtime. [Distribution and checksums](https://github.com/astral-sh/python-build-standalone/releases/tag/20261201)

Ideal equal-section rectangular tee authoring is original source/frame/volume
binding around already pinned IfcOpenShell0.8.5 extrusion/Boolean/system APIs and
Manifold3D3.5.4 material checks. Existing notices apply; no new solver, dependency,
upstream function body or binary is vendored. The OpenMEP/ShapeBuilder reuse survey
and exact scope are in docs/air/MEP_FITTING_REUSE.md and docs/air/RECTANGULAR_TEES.md.

`bsa.drainage_input` is original model-preparation code informed by EPA SWMM 5.2 User's Manual Appendix D input field semantics. It emits SWMM input for later upstream execution and does not implement hydraulic solving. Official manual link, limited support and unverified native-parser status are recorded in docs/water/SWMM_TRIAL.md; no upstream source text or solver binary is copied.

SWMM reuse evaluation installs `swmm-toolkit==0.17.0` from [pyswmm/swmm-python](https://github.com/pyswmm/swmm-python), with `aenum==3.1.17`. Distributed SWMM/toolkit/OpenMP notices and AUTHORS are retained verbatim under `third_party/licenses/swmm-toolkit-*`; metadata, hashes and blocked import evidence are in docs/evidence/swmm-trial/runtime.json. No binaries or engine source are redistributed. Native swmm5.dll is blocked by host policy, so this is not a verified drainage adapter. See docs/water/SWMM_TRIAL.md.

Hong Kong emergency-accommodation checks are original adapter code around the existing jurisdiction evaluator. Numeric conditions are attributed to the Hong Kong Fire Services Department's May 2021 technical guidance, local modifications to BS 5266-1 clauses 5.2.2/5.2.6. Official URLs, edition, pages and PDF SHA256 are retained in the versioned pack and source inventory; original PDFs remain local and are not redistributed. This is a sourced-assertions comparison, not a reproduction of the complete British Standards or an independent compliance certification. See docs/lighting/HK_EMERGENCY_LIGHTING.md.

Native completion diagnosis is original read-only Python code informed by EnergyPlus commit `cf7368216c73c43181e057fa33b479c4e0c86df0`: [API finalization](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/api/EnergyPlusPgm.cc), [guarded success update](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/UtilityRoutines.cc) and [SQL initialization](https://github.com/NatLabRockies/EnergyPlus/blob/cf7368216c73c43181e057fa33b479c4e0c86df0/src/EnergyPlus/SQLiteProcedures.cc). Source SHA256 values, tag/commit, verified official archive/executable bytes and actual normal/fatal control runs are retained in docs/evidence/energy-completion. No vendor source body/binary was changed or newly redistributed; existing EnergyPlus notices apply. The known unwritten-flag limitation is source/byte-bound and never treats actual failure or an unknown engine as verified.

Annual weather integration reuses pinned OpenStudio 3.11.0 / EnergyPlus 25.2.0 and original hourly-calendar/SQLite accounting code. The exact Chicago TMY3 EPW distributed in the verified official EnergyPlus Windows archive is retained as a lossless gzip verification asset, with full raw/asset/archive hashes and source details in [WEATHER_SOURCE.md](examples/annual-energy/WEATHER_SOURCE.md). Its original header/source flags and the existing EnergyPlus distribution notice are preserved. No engine binary or replacement meteorological data were vendored. Typical-year weather is not relabelled historical 2025 or Hong Kong design weather. [SQLite reference source](https://github.com/NatLabRockies/EnergyPlus/blob/v25.2.0/src/EnergyPlus/SQLiteProcedures.cc) and [EPW format documentation](https://energyplus.readthedocs.io/en/stable/auxiliary-programs/auxiliary-programs.html) inform the accounting/validation; native completion observations now use the source/binary-bound diagnosis above; real model/weather/HVAC applicability remains pending.

Orthographic IFC views use original projection/end-on/coverage/orchestration code around the already pinned IfcOpenShell, ezdxf, AutoCAD and pypdf adapters. pypdf 7.0.0 merges verified individual sheets; its existing BSD notice applies. AutoCAD remains an external licensed local engine, not redistributed. No new dependency, vendor source or binary was added for this feature. Reference scale/geometry checks and actual visual reviews are separate.

## Executed EPANET water graphs

Saved IFC water binding and bidirectional port authoring use the existing pinned IfcOpenShell 0.8.5 API, with original profile/topology/GUID reconciliation and WNTR orchestration code. The upstream [connect_port API](https://docs.ifcopenshell.org/autoapi/ifcopenshell/api/system/connect_port/index.html) documents SOURCEANDSINK connectivity; its installed implementation and two saved relationship arcs were inspected/tested. The newer documentation does not imply a runtime upgrade. Unit conversion tests call the installed `convert_file_length_units`; no upstream function bodies or new binaries are vendored. Existing IfcOpenShell, WNTR and EPANET attribution/notices apply.

The independent scalar pipe-energy audit is original Python code implementing the documented Poiseuille, Swamee-Jain and Dunlop endpoint/slope interpolation equations. Mathematical methods and engine unit conventions are attributed to [EPANET 2.2 manual section 12.1](https://usepa.github.io/EPANET2.2/12_analysis_algorithms.html) and the OWA v2.2 reference source [types.h](https://github.com/OpenWaterAnalytics/EPANET/blob/v2.2/src/types.h), [input1.c](https://github.com/OpenWaterAnalytics/EPANET/blob/v2.2/src/input1.c) and [hydcoeffs.c](https://github.com/OpenWaterAnalytics/EPANET/blob/v2.2/src/hydcoeffs.c). No C function bodies were copied. The existing EPANET notices remain retained; this audit adds no dependency or binary.

**WNTR 1.5.0**, revised BSD, [USEPA source tag](https://github.com/USEPA/WNTR/tree/1.5.0), is a pinned optional `water` dependency. Original orchestration calls its EpanetSimulator with EPANET 2.2 and retains native inputs/results; no upstream source or binaries are vendored. The installed distribution's exact license text is preserved at `third_party/licenses/wntr-1.5.0.txt`, including its EPANET MIT and NumPy notices. The EPANET 2.2 [AUTHORS](https://github.com/OpenWaterAnalytics/EPANET/blob/v2.2/AUTHORS) notice is preserved at `third_party/licenses/epanet-2.2-authors.txt`. These reference notices do not establish an exact source commit for the wheel's bundled native library. Actual engine version/DLL SHA256 and WNTR/NumPy/SciPy/pandas versions are recorded in each run. Dependencies remain installed packages; a full transitive lock/license audit is not claimed.

Research checked 2026-11-08. These are integration candidates, not bundled implementations. A link is not a license audit, compatibility test or evidence of an executed integration. Before vendoring or installing, record exact commit/version, inspect its license and preserve required notices. Papers are methodology references, not proof of a runnable tool.

| Upstream | Intended use | Initial license observation / status |
|---|---|---|
| https://github.com/U-C4N/Autocad-MCP | live AutoCAD COM authoring and inspection; study workflow skill | repository advertises MIT; not installed here |
| https://github.com/NatLabRockies/openstudio-mcp | OpenStudio/EnergyPlus model creation, simulation, workflow skills | inspect LICENSE.txt at pinned revision before reuse; not installed |
| https://github.com/LBNL-ETA/EnergyPlus-MCP | alternative IDF inspection/simulation | inspect License.txt at pinned revision; not installed |
| https://github.com/Show2Instruct/bonsai-mcp | IFC semantic authoring through Bonsai/IfcOpenShell | inspect license at pinned revision; not installed |
| https://github.com/ladybug-tools/honeybee-radiance | lighting and daylight analysis | AGPL family; inspect selected component/revision before integration |

The Python engine, DXF integration wrapper and skills are original code authored for this project; DXF serialization uses ezdxf as credited below. An archived workflow informed provenance, common device/circuit data, native CAD verification, and visual acceptance practices; no coursework assets are redistributed.

Saved-IFC segment schedule/projection code is original integration using the already pinned IfcOpenShell 0.8.5 placement/system/unit APIs and ezdxf 1.4.5. No additional dependency or upstream source is bundled. The optional recorded preview was rendered by a local isolated headless Microsoft Edge process; Edge is not redistributed and SVG inspection does not establish native CAD acceptance.

Native IFC-diagram delivery reuses the original isolated AutoCAD export and ezdxf reconciliation adapters, with additional complete model/XDATA identity checks and the existing pypdf physical-reference verifier. AutoCAD 2027 is the user's licensed local engine, not redistributed. Actual PDF previews use the already credited Poppler runtime; no new dependency or third-party source is vendored.

The fixed-speed single-line pump intersection/bisection and power accounting are original orchestration around the pinned fluids 1.3.1 pressure engine. No new dependency or upstream source is copied. Method references are the [Hydraulic Institute combined pump/system curves](https://datatool.pumps.org/pump-fundamentals/combined.html), [pump curve definitions](https://datatool.pumps.org/pump-fundamentals/pump-curves) and [US DOE pumping sourcebook](https://www.energy.gov/sites/prod/files/2014/05/f16/pump.pdf). Combined wire-to-water efficiency is an explicit input assumption, distinct from pump-only shaft efficiency. References do not certify synthetic curve points or manufacturer suitability.

The rectangular level air-tree adapter also reuses fluids 1.3.1 (MIT, Caleb Bell; existing license notice retained) through the existing tree budget engine. Actual-area/hydraulic-diameter and workflow glue are original repository code. [ASHRAE duct design section 3.1/3.2](https://handbook.ashrae.org/Handbooks/F17/SI/f17_ch21/f17_ch21_si.aspx) is a method reference only; no proprietary fitting database, table or figure is copied. See docs/air/RECTANGULAR_AIR_NETWORKS.md for applicability and executed evidence.

Pump/electrical/IFC property binding is original integration using the same pinned fluids, IfcOpenShell and ezdxf libraries. No upstream source or new dependency is vendored. [DOE motor load/efficiency guidance](https://www.energy.gov/sites/prod/files/2014/04/f15/10097517.pdf) supports keeping operating estimates, load-dependent PF and rated motor data distinct; it supplies no embedded motor defaults or regulation tables.

Source-bound delivery review code is original and uses the Python standard library plus existing workflow/hash helpers. No new dependency or upstream source is copied. The retained SVG evidence image was produced by an isolated local headless Microsoft Edge renderer, not bundled with the project. Review hashes do not authenticate reviewers or certify engineering completeness.

Conditional TN fault-envelope verification is original Python standard-library code; no upstream implementation or regulation table is copied. Method references are Schneider Electric's [TN protection](https://www.electrical-installation.org/enwiki/TN_system_-_Principle), [breaker capacity](https://www.electrical-installation.org/enwiki/Other_characteristics_of_a_circuit-breaker), [thermal withstand](https://www.electrical-installation.org/enwiki/Verification_of_the_withstand_capabilities_of_cables_under_short-circuit_conditions), and Siemens' [MCB primer](https://cache.industry.siemens.com/dl/files/304/109482304/att_866617/v1/MiniatureCircuitBreakers_primer_EN_201601250852395217.pdf). All numerical guarantees/limits in the fixture are synthetic inputs, not imported manufacturer data or a local compliance decision.

## Installed runtime dependency

- **ezdxf 1.4.5**, MIT, https://github.com/mozman/ezdxf â€” used as an installed library for DXF document writing and independent reload checks; not vendored. Its distribution retains upstream license notices. The initial handwritten R12 writer was replaced after inspection showed missing explicit metre units/layer table declarations. No DWG fidelity claim is inferred.
- **PyYAML 6.0.3**, MIT, https://github.com/yaml/pyyaml â€” development-only prerequisite for the host skill validator, not used by runtime calculations.

Drawing intake also uses the pinned ezdxf library for read-only entity inventory and OCS-to-WCS coordinates. Original selection/hash/unit-proof and straight-polygon area code is provided in bsa.cad_intake. Native DWG export requires the user's licensed AutoCAD installation and runs on isolated copies; AutoCAD is not redistributed.

Base-overlay preservation and physical PDF-scale verification are original adapters using the same pinned ezdxf/pypdf packages. The PDF verifier interprets stroked paths and transformation matrices; no upstream implementation is copied. AutoCAD handles native save/reopen/export and plotting locally; generated PDFs are independently rendered with the already credited Poppler installation.

Finite-catalogue network design search is original orchestration around the existing fluids-backed pressure solver. It enumerates supplied options and retains conditional comparison evidence; no new solver source is copied. Existing fluids attribution and pinned runtime apply. Independent laminar and velocity-bound tests are method checks, not upstream product or code certification.

Model-aware sizing/revision uses the existing pinned IfcOpenShell/fluids libraries plus original fixed-centreline envelope and reconciliation code. Stable IFC object/port identities use Python's standard UUID namespace mechanism and IfcOpenShell's GUID compression API; no new dependency or upstream source is vendored. The stability contract covers declared objects/ports, not every IFC relationship or file bytes.

Straight circular wall authoring uses the same pinned IfcOpenShell 0.8.5 runtime and the normative IFC4 [IfcCircleHollowProfileDef](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/FINAL/HTML/schema/ifcprofileresource/lexical/ifccirclehollowprofiledef.htm) schema contract. Original QA code checks the native profile, topology, signed mesh volume and port axes. Mesher settings were verified against the installed runtime and referenced in [official documentation](https://docs.ifcopenshell.org/ifcopenshell/geometry_settings); no newer runtime or copied source is bundled. Standard mathematical annular-volume and manifold checks do not certify materials, fabrication or professional compliance.

## Geometry coordination integration

- **Manifold3D 3.5.4**, Apache-2.0, [source tag](https://github.com/elalish/manifold/tree/v3.5.4), [package release](https://pypi.org/project/manifold3d/3.5.4/) â€” installed as a pinned optional `clash` dependency, not vendored. Its double-precision Mesh64 Boolean intersections supplement a demonstrated aligned/coplanar overlap blind spot in the installed IfcOpenShell 0.8.5 triangle intersection queries. Arbitrary accepted closed meshes, including rotated tessellated bodies and hollow walls, use the same backend; bounding boxes only screen candidates.
- The installed distribution's unmodified LICENSE and AUTHORS are retained at third_party/licenses/manifold3d.txt and manifold3d-authors.txt, with exact byte preservation in .gitattributes. Their SHA256 values are recorded in docs/evidence/ifc-clash/runtime.json alongside the installed module hash/runtime versions. This is package provenance and top-level attribution, not a full transitive native-binary license audit.
- Original policy/contact/coverage/orchestration code uses the existing pinned IfcOpenShell geometry iterator and clearance interface, plus Manifold3D. No upstream source is copied or renamed. Product geometry accuracy, threshold applicability and professional acceptance remain independent gates.

## Executed energy integrations

- **OpenStudio(R) SDK 3.11.0** installed as an optional Python library. Original two-zone authoring code calls the official SDK and its ForwardTranslator. It targets EnergyPlus 25.2.0; matching was checked at runtime. This project is not an endorsed or renamed version of OpenStudio.
- **EnergyPlus 25.2.0-cf7368216c**, official Windows x64 portable release, SHA256 `4136901f7e1708f6536d84278e26ad88b414c7efc905febf6d49c2539a36f3cd` (archive, verified against GitHub asset digest). Actual engine executes translated IDFs with ExpandObjects; binary package stays ignored under tools. License retained at third_party/licenses/energyplus.txt.
- **openstudio-mcp**, commit `9f8b6bd0b5a58fd4f97cfd8b9f7393f222a1bb43`, installed from its unmodified checkout; its OpenStudio license is retained at third_party/licenses/openstudio-mcp.txt. Stdio MCP initialization, tool discovery, model loading, space and zone queries were executed against our generated model. Simulation in this milestone uses our SDK/engine adapter, not the upstream simulation tool.
- Observed upstream limitation: get_building_info returns structured `ok:false` for this unoccupied model (division by zero in floorAreaPerPerson). We do not insert artificial people to hide it; the probe uses space/zone queries and treats structured failures as failures. Windows native execution does not provide the upstream Linux sandbox; generated-code tools are disabled for this read-only probe.

## Document and OCR integrations

- **pypdf 7.0.0**, BSD-3-Clause, https://github.com/py-pdf/pypdf â€” optional read-only PDF text/page extraction. Installed distribution license retained at third_party/licenses/pypdf.txt.
- **rapidocr_onnxruntime 1.4.4**, Apache-2.0, https://github.com/RapidAI/RapidOCR â€” optional offline OCR wrapper with bundled PP-OCRv4 detection/recognition and mobile classification models originating from PaddleOCR (https://github.com/PaddlePaddle/PaddleOCR). No upstream source or model binaries are vendored. Installed package metadata declares Apache-2.0; upstream main-branch license retrieved 2026-11-08 is retained at third_party/licenses/rapidocr.txt, with its hash in docs/evidence/document-intake/review.json. This is not an audited license inventory of every transitive binary component. Model hashes and actual inference versions are recorded per run.
- **ONNX Runtime 1.31.1**, MIT, https://github.com/microsoft/onnxruntime; **opencv-python 5.0.0.93**, upstream OpenCV licensing, https://github.com/opencv/opencv-python â€” pinned OCR optional dependencies; remain installed packages rather than copied source.
- **Poppler pdftoppm**, https://poppler.freedesktop.org/ â€” external local PDF renderer, not redistributed here; record executable checksum in OCR evidence and supply your own compatible binary.

RapidOCR legacy package was selected for bundled local models, avoiding implicit runtime downloads and making model checksums available. It is not asserted to be the latest RapidOCR API or a general engineering-document understanding model.

## Executed IFC integration

- **IfcOpenShell 0.8.5**, LGPL-3.0-or-later as declared by installed wheel metadata, https://github.com/IfcOpenShell/IfcOpenShell â€” used as an optional installed library for IFC4 authoring, geometry evaluation and schema/EXPRESS checking. No source or native binary is vendored. Original project code calls documented APIs (https://docs.ifcopenshell.org/). The repository does not expose a v0.8.5 source tag; no claim is made to have audited a matching source revision. Upstream v0.9.0 COPYING and COPYING.LESSER texts are retained as license reference copies, not represented as exact wheel-source provenance.
- **pytest 9.2.0**, MIT, https://github.com/pytest-dev/pytest â€” required by the selected IfcOpenShell EXPRESS rule executor; it is part of the optional BIM dependencies even when unittest runs the project's tests.

Observed upstream runtime diagnostic: EXPRESS rule loading emits a Python ResourceWarning for an unclosed rules source file. The generated IFC schema/EXPRESS diagnostics themselves were empty for both fixtures. Upstream code was not modified to suppress the warning.

## Network calculation library

- **fluids 1.3.1**, MIT, Caleb Bell and contributors, https://github.com/CalebBell/fluids â€” installed optional library used for the turbulent Colebrook Darcy factor. License from the selected wheel retained at third_party/licenses/fluids.txt. Method documentation: https://fluids.readthedocs.io/fluids.friction.html. The original project code implements prescribed-demand tree aggregation, source/elevation budgets and reporting; no upstream network solver is implied.
- Installed SciPy version for this milestone: 1.18.1 (transitive dependency). Neither library implementation nor binary dependencies are vendored. A full multi-platform transitive lock is not claimed.

## Executed Radiance integration

- **Radiance 6.0.2**, official release rad6R0P2 / binary c1700d56cc, https://github.com/LBNL-ETA/Radiance â€” original adapter calls ies2rad, xform, oconv and rtrace. Windows archive SHA256 `c4f02efcb4a33f4a43b7ce0ba58100544abc317a1be61f7b0425a64a66eb8a09` matched the GitHub release asset digest. Bootstrap checks installed bytes against that archive. No binary or engine source is vendored.
- Radiance Software License v2.0 from the selected c1700d56 upstream revision is retained at third_party/licenses/radiance.txt. Its upstream header is retained unchanged. This project is not endorsed by the Radiance authors or LBNL.
- All IES files currently committed under examples/lighting are original synthetic verification distributions, not manufacturer data. No electrical watt-to-photometry conversion or general photometry certification is claimed.

Saved-IFC thermal-space binding is original integration using the already pinned IfcOpenShell 0.8.5 world-coordinate geometry/unit APIs, NumPy and OpenStudio 3.11.0 / EnergyPlus 25.2.0. Mesh corner, boundary-plane, area, edge-winding and volume checks are original code; no new upstream source/dependency is bundled. Existing license notices and engine/weather attribution apply.

Opaque construction authoring/reconciliation is original integration using the existing pinned OpenStudio 3.11.0 and EnergyPlus 25.2.0. Individual Material/Material:NoMass field ranges were checked against the official binary archive Energy+.idd (SHA256 5f71380fdeb7d2456dbfb71913b90c40f87e109051c62c44f08577451974f44f); no new upstream source/dependency is vendored. Existing engine notices apply. Layer R and areal capacity calculations exclude films/bridges/moisture and do not certify supplied properties.

Weekly gain/schedule and simple outdoor-air authoring/reconciliation is original integration using the existing pinned OpenStudio 3.11.0 / EnergyPlus 25.2.0 and standard Python calendar/SQLite tools. No new source/dependency is bundled. Method references: [EnergyPlus airflow input/output](https://energyplus.readthedocs.io/en/latest/guides/input-output-reference/1.17-group-airflow.html), [infiltration/ventilation engineering](https://energyplus.readthedocs.io/en/stable/guides/engineering-reference/8.3-infiltrationventilation.html). Balanced simple ventilation represents two equal fans; nominal design volumes are kept distinct from engine density-dependent mass flow. These references supply model semantics, not project ventilation requirements.

Fixed-size DX PTAC authoring/reconciliation is original integration using the existing pinned OpenStudio 3.11.0 and EnergyPlus 25.2.0. Quadratic/biquadratic extrema validation and component balance checks are original code; the example unity curves are synthetic, not copied manufacturer or ASHRAE performance data. Model semantics: [EnergyPlus zone forced-air equipment](https://energyplus.readthedocs.io/en/stable/guides/input-output-reference/1.31-group-zone-forced-air-units.html) and [engineering reference](https://energyplus.readthedocs.io/en/stable/guides/engineering-reference/19.6-zone-equipment-and-zone-forced-air-units.html); individual DX fields were checked against the existing pinned Energy+.idd. No new dependency/source is vendored. Native standard-rating/ancillary defaults remain unaccepted for product/code claims.

Saved PTAC equipment/GUID/rating binding and property-only result IFC revision are original integration using the already pinned IfcOpenShell 0.8.5, NumPy, OpenStudio and EnergyPlus. No new upstream source/dependency is vendored. Existing license notices apply. Whole-original-entity equality and schema/property checks establish preservation/traceability, not real product, duct, electrical rating or code acceptance.

HVAC equipment plan/schedule generation and source-bundle checks are original integration around the existing pinned IfcOpenShell/NumPy/ezdxf stack. Strict rectangular mesh checks are shared with thermal-space extraction. Native equipment DWG/PDF uses the existing isolated AutoCAD 2027 wrappers and pypdf physical measurement; Poppler renders actual PDF previews. No new upstream source/dependency is bundled. All native/unit/identity and visual/installation/engineering acceptance scopes remain separate.

Thermal exterior-window geometry/simple-glazing authoring and result reconciliation are original integration using the already pinned OpenStudio 3.11.0 / EnergyPlus 25.2.0. No new dependency/source is bundled. Model semantics: [official simple glazing reference](https://energyplus.readthedocs.io/en/stable/guides/input-output-reference/1.9-group-surface-construction-elements.html), [window output definitions](https://energyplus.readthedocs.io/en/stable/guides/input-output-reference/1.10-group-thermal-zone-descriptiongeometry.html). Local field ranges were checked against the existing pinned Energy+.idd. Film-inclusive U, transmitted solar, window net gain/loss and HVAC electricity remain distinct; synthetic geometry/indices are not manufacturer or code data.

The retained thermal-window solar comparison figure was rendered with local Matplotlib 3.11.2 (Matplotlib Development Team; [project](https://matplotlib.org/)). Its installed distribution license file/hash is recorded in docs/evidence/thermal-windows/figure-source.json; no Matplotlib source or new core runtime dependency is bundled. The figure uses hash-bound actual engine outputs, not generated estimates.
# Finite elbow geometry references

The finite 90-degree annular-wall tessellator and independent saved-circle reconstruction are original repository code. They reuse the already pinned/attributed IfcOpenShell and NumPy runtime; no new upstream code or dependency was added. Concept references: buildingSMART [IfcArcIndex](https://technical.buildingsmart.org/projects/2024tunnel/schema/ifcgeometryresource/lexical/ifcarcindex.htm) and [IfcSweptDiskSolid](https://standards.buildingsmart.org/IFC/RELEASE/IFC4_1/FINAL/HTML/schema/ifcgeometricmodelresource/lexical/ifcsweptdisksolid.htm). The actual accepted Body is tessellated, with an exact Axis reference; these references do not imply an IFC4.1/4.3 output-file claim.

Finite elbow coordination reuses the already attributed pinned IfcOpenShell 0.8.5 and Manifold3D 3.5.4 adapters without vendor-source changes or new dependencies. The synthetic contact policy, regression controls and workflow source-tracking correction are original repository work. Existing upstream licenses and the geometry references above remain applicable.

Planar finite-elbow route drawings add original source/bounds/identity checks and true-circle/OD projection code around existing pinned IfcOpenShell 0.8.5, ezdxf 1.4.5 and native AutoCAD/PDF adapters. Existing geometry snapshots reconcile ARC centre/radius/angles/extrusion; no vendor source or new dependency was copied or installed. AutoCAD remains external licensed software and is not redistributed. The numerical CAD/printed-reference evidence and inspected-sheet review are separate from product or full installation acceptance.

The independent elbow riser reuses those same pinned adapters. Conservative leader routing, rectangle clipping, bounded label-order search and rectilinear visibility routing are original repository Python using standard-library math/heapq/itertools; no upstream code was copied and no dependency was added. OD-rectangle graphic avoidance is distinct from Manifold material/clearance checking. The retained initial bad sheet is failed visual evidence, not an accepted deliverable.

Saved annotation auditing adds original source-contract reconstruction, physical-interval clipping and planar segment-distance checks around the existing pinned ezdxf and IfcOpenShell readers. It reuses source OD geometry but does not invoke the annotation search planner. No vendor code or new dependency was added. It is a linked annotation audit, not a second geometry kernel or full drawing/engineering certification.
# Hong Kong official regulatory sources

The initial jurisdiction pack records official EMSD, WSD, FSD, Buildings Department and ArchSD sources in `regulations/hk/2026.11.08/pack.json`. These are official reference publications, not dependencies licensed as open-source software. Full official documents are linked and hash-verified in local cache rather than redistributed here. Rule interpretations, verified page locators, scope and remaining coverage are documented in `docs/networks/REGULATION_PACKS.md`.

## Adopted IfcTester CLI

IfcTester 0.8.5 is a pinned optional installed dependency, used through its upstream CLI to execute IDS information requirements. The installed ids.py notice identifies Artur Tomczak, Thomas Krijnen and Dion Moult and LGPL-3.0-or-later. No source implementation is vendored or modified. Original bsa.ids_check is a thin process/report/hash adapter. Official COPYING and COPYING.LESSER reference texts are retained as third_party/licenses/ifctester-gpl3.txt and ifctester-lgpl3.txt, fetched from the exact IfcOpenShell commit recorded in docs/evidence/ifctester/runtime.json; that reference commit is not claimed to be the wheel build commit. Runtime module hash, versions and actual positive/negative CLI evidence are retained. Full transitive licensing audit is not claimed. Other researched CLI/MCP options and unverified status are in docs/REUSE_SURVEY.md.

## OSE Piping and FreeCAD evaluation (runtime blocked)

[OSE Piping](https://github.com/rkrenzler/ose-piping-workbench), by Ruslan Krenzler, is checked out unmodified under ignored tools at 690ab65511be2cdbe8ce292cb59e5335d157ac09. LICENSE says LGPLv3 while README says GPLv3; this inconsistency remains explicit. No upstream implementation is copied into this repository. The original probe calls its Tee API. [FreeCAD 1.1.4](https://github.com/FreeCAD/FreeCAD/releases/tag/1.1.4) official portable runtime and bundled notices are retained locally, with archive hash verification; no binaries are redistributed. Windows Code Integrity blocked Part.pyd before the geometry trial. See docs/cad/OSE_FREECAD_TRIAL.md and docs/evidence/ose-freecad/runtime.json; no working integration or complete transitive-license review is claimed.

The WSD April 2026 Technical Requirements and related 2026 circulars are official reference publications, not open-source engine dependencies. The new plumbing-pump pack cites selected clause/page and pins the PDF; source-review hashes and interpreted check evidence are retained, with official publications cached locally rather than redistributed. See docs/water/HK_PLUMBING_PUMPS.md.


## Isolated official IfcMCP trial

IfcOpenShell contributors and Bruno Postle's IfcMCP/IfcQuery/IfcEdit tools are reused unmodified from published packages: ifcopenshell-mcp, ifcquery, ifcedit, ifc5d and ifcopenshell 0.9.0. Exact installed license metadata is retained in docs/evidence/ifcmcp/runtime.json; upstream IfcMCP/IfcQuery/IfcEdit source declares LGPL-3.0-or-later and the MCP Python SDK 1.26.0 is MIT. No vendor source or binaries are committed. The ignored tools/ifcmcp-runtime installation retains upstream notices. Original scripts/probe_ifcmcp.py is a thin official-client protocol trial; versions, module hashes, published wheel hashes and the observed dependency lock are retained. Full transitive-license review and untested editing/geometry capabilities are not claimed. See docs/bim/IFCMCP_TRIAL.md.

The scoped IfcMCP pump-property adapter reuses the same isolated pinned upstream runtime and official MCP client without vendor modifications. JSON response/argument adaptation, source contracts and saved-entity preservation checks are original repository code. No new dependency or copied upstream implementation is introduced.

The IfcMCP plotting trial additionally installed CairoSVG 2.8.2 and Pillow 12.0.0 in the isolated environment; its observed transitive versions are pinned in docs/evidence/ifcmcp-plot/requirements.lock.txt. It loads the Cairo DLL from the existing verified official FreeCAD portable distribution, preserving that distribution and notices locally; no binaries are redistributed. CairoSVG/Pillow/Cairo are upstream rendering components, not original drawing engines. The actual plot was blocked by host policy on the separate IfcOpenShell geometry DLL; no successful rendering integration or full transitive license audit is claimed.

The equal-bore tee trial uses unmodified IfcOpenShell 0.8.5 ShapeBuilder and geometry.add_boolean (installed source notice credits Dion Moult and LGPL-3.0-or-later) plus previously pinned Manifold3D 3.5.4. Official API reference: https://docs.ifcopenshell.org/autoapi/ifcopenshell/api/geometry/add_boolean/index.html . The online reference may describe newer releases; the actual installed 0.8.5 source signature was inspected and used. Tee composition, parameter contract, analytic-volume comparison and regression controls are original project code; no new dependency or vendor implementation was copied.

The tee assembly trial reuses the same pinned IfcOpenShell 0.8.5 and Manifold3D 3.5.4, including upstream system.connect_port and the existing bsa.solid_clash.from_mesh adapter. No vendor source or new dependency was introduced; assembly source contracts and geometric/topology controls are original project code.

The directional tee diagnostic calls Caleb Bell and contributors' unmodified fluids 1.3.1 fittings functions (existing MIT dependency). Upstream: https://github.com/CalebBell/fluids ; documentation: https://fluids.readthedocs.io/fluids.fittings.html . The library attributes this correlation to Crane (2009); no Crane publication or upstream implementation is copied. Source/geometry binding and regression controls are original project code.

The tee pressure budget reuses the existing bsa.network friction adapter and pinned fluids 1.3.1 Colebrook implementation. Face-to-face coefficients in its example are declared synthetic inputs, not copied Crane/manufacturer data. No new solver dependency or vendor source is introduced.

The bounded tee split reuses SciPy 1.18.1 optimize.brentq (SciPy contributors, BSD-3-Clause), pinned in the tee optional dependency. Reference: https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.brentq.html . Its bracket requires a continuous function and opposing endpoint signs; the adapter retains regime and residual checks. No SciPy implementation is copied.

Fraction-dependent tee coefficients use the existing NumPy 2.5.4 interpolation routine (now explicitly pinned in the tee extra) with explicit range validation; SciPy 1.18.1 still supplies the root solver. Table examples are original synthetic mathematical controls, not copied manufacturer or Crane data.

Tee assembly diagrams reuse existing pinned ezdxf 1.4.5, IfcOpenShell 0.8.5 and NumPy plus the established native AutoCAD adapter. Local-frame silhouette/schedule composition is original code; no new dependency or vendor implementation was copied.

Tee candidate selection reuses the existing tee assembly/pressure/split adapters and their pinned IfcOpenShell, Manifold, fluids, NumPy and SciPy dependencies. It follows the existing circulation-pump catalogue pattern of retained trials and selected rerun; catalogue/duty binding is original repository code. No new solver or vendor implementation was introduced.

Manufacturer research cites Victaulic publication 07.01 (1449 Rev AP, June 2026), https://assets.victaulic.com/assets/uploads/literature/07.01.pdf . Copyright 2026 Victaulic Company, all rights reserved; this is not an open-source dependency. Only a limited factual product record and original adapter assessment are committed. The full PDF/images remain local and are not redistributed. No manufacturer endorsement or product/code acceptance is implied. See docs/workflow/PRODUCT_INTAKE.md.

The native manufacturer trial uses locally downloaded Victaulic product content under the license at https://www.victaulic.com/resource-software/ . It is not relicensed by this repository; no vendor models, extracted drawings or previews are committed. `bsa.cad_block` is original orchestration around the existing AutoCAD native engine and pinned ezdxf 1.4.5. It is not an original solid modeller or a geometry-fidelity validator.

The circular-section adapter likewise reuses the installed native AutoCAD SECTION/EXPLODE engine and ezdxf 1.4.5; its source binding, circular-boundary interpretation and synthetic controls are original code. Autodesk command reference: https://help.autodesk.com/cloudhelp/2025/ENG/AutoCAD-Core/files/GUID-C649EE10-5FE3-4703-9301-C97AEF7C5BD7.htm . The documented command was exercised on AutoCAD 2027. No vendor geometry kernel or implementation is copied.

The passage adapter reuses native AutoCAD CYLINDER, MASSPROP and INTERSECT, with existing ezdxf 1.4.5 for saved exports. Original code supplies probe/source contracts and analytic cylinder checks. Autodesk references: https://help.autodesk.com/cloudhelp/2020/ENU/AutoCAD-Core/files/GUID-81157F00-D5A5-4307-AD0C-4332066DE2AE.htm and https://help.autodesk.com/cloudhelp/2022/ENU/AutoCAD-Core/files/GUID-904008EB-D92A-4B69-B79F-6C3A033DB3DF.htm . All native executions used the installed AutoCAD 2027; restricted manufacturer geometry is not redistributed.

CAD-to-IFC conversion reuses AutoCAD STLOUT, ezdxf 1.4.5 `addons.meshex.stl_loadb`, IfcOpenShell 0.8.5 and Manifold3D 3.5.4 under their existing notices. Source binding, explicit export-origin recovery and geometry-statistic checks are original code. Autodesk STL reference: https://help.autodesk.com/cloudhelp/2022/ENU/AutoCAD-Core/files/GUID-5E9946B5-D769-4881-BC0F-21F54840683D.htm . No new kernel dependency or copied implementation is introduced; vendor-derived STL/IFC remains subject to the vendor content license and is not committed.

Source-anchored product ports reuse the same pinned IfcOpenShell placement/port/system APIs, ezdxf source inventory and Manifold3D saved-mesh Boolean engine. Source/anchor applicability and stable-identity checks are original code. Restricted vendor geometry and derived placements remain local, with only limited execution/provenance summaries committed.

The standalone saved IFC preview reuses IfcOpenShell 0.8.5, NumPy 2.5.4 and Matplotlib 3.11.2 (Matplotlib Development Team, Matplotlib license; Copyright (c) 2012- Matplotlib Development Team; All Rights Reserved). Upstream https://github.com/matplotlib/matplotlib ; the installed distribution retains its full LICENSE and font notices. No upstream code is copied or modified. Original code selects saved IFC geometry/ports and composes four fixed views. Vendor-derived rendered images remain local under the content license.

Connection research uses Victaulic 06.04 (1469 Rev Y, September 2026) and 25.01 (1687 Rev T, March 2026), official URLs under https://assets.victaulic.com/assets/uploads/literature/ . Copyright 2026 Victaulic Company; all rights reserved. These are manufacturer reference publications, not open-source dependencies. Only limited DN40 factual records, citations and original implementation assessment are committed; full PDFs and page renders remain local. No endorsement, installation or regulatory approval is implied.

Nested CAD connector verification reuses pinned Manifold3D 3.5.4 decomposition, Minkowski sum and Boolean operations, plus existing IfcOpenShell 0.8.5 saved geometry and native AutoCAD checks. The cavity contract, reconstruction checks and independent synthetic controls are original code; upstream implementations are unchanged. Existing Manifold and IfcOpenShell license notices apply. Manufacturer-derived geometry remains local.

Connector source-node placement reuses the existing pinned ezdxf, IfcOpenShell, NumPy and Manifold dependencies. The explicit POINT/LINE anchor contract and saved-source reconciliation are original code; upstream code is unchanged. Restricted manufacturer-derived placements and renders remain local.
# pandapower evaluation

Electrical calculation schematics reuse external Graphviz 13.1.2 (EPL-2.0, [official license](https://graphviz.org/license/)) from the existing verified official FreeCAD portable package, plus the already credited ezdxf 1.4.5, AutoCAD and Poppler runtimes. Original code translates JSON layout primitives and binds declared source/results, without copying upstream layout/CAD/solver implementation or redistributing the external executables. Exact executable/plugin/config hashes are retained locally in drawing evidence. Source-specific PDF visual review remains distinct from numerical/CAD acceptance. See `docs/power/THREE_PHASE_DRAWINGS.md`.

**pandapower 3.5.6**, BSD-3-Clause, [upstream](https://github.com/e2nIEE/pandapower), is used through its public API by the original `scripts/probe_pandapower.py`. Installed only in ignored `tools/pandapower-runtime`; no upstream implementation is copied into the adapter. The installed distribution's LICENSE and AUTHORS are preserved in `docs/evidence/pandapower`, with exact selected package artifact hashes. This is a numerical evaluation, not production integration or a full transitive license audit. See `docs/power/THREE_PHASE_TRIAL.md`.

Honeybee Radiance 1.66.304 / Honeybee Core 1.64.83 / Ladybug Geometry 1.35.7 and pinned transitive packages are used by the isolated adapters/honeybee-scene/worker.py (AGPL-3.0-only). Upstream https://github.com/ladybug-tools/honeybee-radiance ; installed licenses/notices and exact dependency versions are retained in that adapter directory. No environment/binaries are committed. This actually executed HBJSON/grid/Radiance export adapter does not launch the solver or establish annual daylight validation. See docs/lighting/HONEYBEE_SCENE.md.

GIS context uses pyproj 3.7.2 / bundled PROJ 9.5.1 (MIT) and certifi 2026.10.23 (MPL-2.0) in ignored tools/gis-runtime, plus parent Shapely 2.2.0 (BSD-3-Clause, GEOS notices retained). Installed notices and exact runtime pins are in adapters/gis-context. Original code calls public projection/geodesic/topology APIs; no engine implementation is copied. Chicago/Cook County public geospatial data retains separate metadata/terms and is not assigned an open-source library license. Raw/derived geometry and plots remain local. See docs/cad/GIS_CONTEXT.md.

Trimesh 5.2.0 (MIT, https://github.com/mikedh/trimesh) is used through mesh_plane for actual saved native IFC facade section linework; installed LICENSE is preserved under third_party/licenses/trimesh. The existing NumPy 2.5.4, Shapely 2.2.0, IfcOpenShell 0.8.5, ezdxf 1.4.5, AutoCAD and Poppler components retain their separate licenses/notices. Original code composes source binding, closed section/area audits and CAD delivery without copying upstream engine implementation. Exact section dependencies are in pyproject.toml optional section extra; environments and generated drawings stay ignored.

Identical-appliance demand reuses SciPy1.18.1 scipy.stats.binom (SciPy contributors,
BSD-3-Clause; Boost Math routines under the retained upstream licenses). The demand
optional dependency pins SciPy/NumPy; no upstream implementation is copied.
Reference: https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binom.html .

Source-linked rectangular fitting table studies also reuse SciPy1.18.1
RegularGridInterpolator (SciPy contributors,BSD-3-Clause). Original glue binds
source/native path identities and rejects out-of-bounds or unpublished support
cells; no interpolation engine or coefficient database is copied. Reference:
https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.RegularGridInterpolator.html .

Source-declared rectangular tee assemblies compose the credited IfcOpenShell0.8.5
profile/extrusion, system-port and placement APIs with Manifold3D3.5.4 material
operations and existing NumPy checks. These dependencies retain their upstream
licenses/notices above. Source contracts, independent volume/topology checks and
workflow binding are original adapter code; no upstream engine body is copied.

The source-declared rectangular transition adapter similarly calls existing
IfcOpenShell0.8.5 ShapeBuilder transition/faceted-BRep and native Boolean/port APIs,
plus the credited Manifold3D3.5.4 and NumPy components. Original source binding,
area-polynomial volume/moment integration and saved-model checks do not copy the
upstream shape engine implementation. Existing licenses/notices above apply.

Tee/transition composition reuses the same credited engines and IfcOpenShell0.8.5
project.append_asset/system APIs to import actually saved component bodies and
owned ports. The source binding, identity namespace and parent-relative placement
checks are original glue; no upstream engine or fitting source body is vendored.

Source-bound straight spans use the already credited IfcOpenShell0.8.5 hollow
profile/extrusion/port APIs and Manifold3D3.5.4 material operations. Original code
binds both fitting extents and actual saved frames to source centreline length;
the existing dependency licenses/notices apply without copying their engines.

Connected local duct chains reuse the credited IfcOpenShell0.8.5 asset/placement/
port/system APIs and Manifold3D3.5.4 native material operations. Original code
fingerprints transferred geometry and binds saved native cap frames to a directed
placement tree; no upstream implementation is copied. The existing isolated
official IfcMCP runtime supplies read-only duct class counts under its retained
notices, without changing the engineering environment.

Saved RFA metadata inspection reuses olefile0.47 by Philippe Lagadec, retaining
its BSD redistribution terms and inherited PIL notices in
third_party/olefile/LICENSE.txt. Source: https://github.com/decalage2/olefile .
No upstream implementation is modified or vendored. This reads CFB/PartAtom
text only; it does not implement Revit geometry or connectors. Manufacturer
BIM assets are copyrighted local-only sources, not open-source dependencies.

MCP server integration reuses the official Model Context Protocol Python SDK `mcp==1.30.0` (MIT), unmodified. Upstream: https://github.com/modelcontextprotocol/python-sdk/releases/tag/v1.30.0 ; maintenance documentation: https://py.sdk.modelcontextprotocol.io/v1/ . The original installed distribution license is retained verbatim at third_party/licenses/mcp-1.30.0.txt. The repository adds only a stdio adapter and fixed JSON worker over existing engineering APIs. Actual protocol/native isolation evidence is in docs/evidence/mcp-server.json; no SDK/solver binary is redistributed.

MCP source-page viewing reuses the already credited external Poppler pdftoppm renderer and pinned pypdf7.0.0/Pillow13.0.0, plus SDK1.30.0 ImageContent. It extracts the existing OCR rendering call into a shared helper without adding OCR inference or copying a renderer implementation. Poppler is supplied by the host and not redistributed. Actual executable hash, PNG transport and review-preservation evidence are in docs/evidence/mcp-source-page.json.

Visual transcription/source review are original integration over existing Poppler page receipts, pypdf/Pillow, document validators, requirements modules and MCP SDK1.30.0. They do not reuse a new OCR model/service or generate confidence scores. Existing licenses/notices remain; execution and source/runtime-boundary evidence are recorded in docs/evidence/visual-transcription.json.

The MCP reference library invokes the existing external Git for Windows CLI (tested2.56.0.windows.4; https://gitforwindows.org/) and official MCP SDK1.30.0 resource interface. Git binaries/source are not redistributed, and no Git storage/parser implementation is copied. Existing reference/schema/example attribution remains unchanged. Exact runtime hash and actual committed-asset protocol execution are recorded in docs/evidence/reference-library.json.

MCP pump recovery is an original thin protocol adapter around the existing pump catalogue/iteration/verification engines and official SDK1.30.0. It adds no upstream code or dependency and preserves existing fluids/IfcOpenShell/ezdxf/Git and source-data attribution. Actual source/diagnosis/selection/IFC/DXF protocol evidence is in docs/evidence/mcp-pump-recovery.json.

Circular-elbow compact storage reuses the installed pinned IfcOpenShell0.8.5 ShapeBuilder.triangulated_face_set, with existing source geometry/unit/native verification. No upstream implementation is copied, new dependency added or mesh resolution relaxed. Existing IfcOpenShell notices apply; controlled legacy comparison and executed evidence are in docs/bim/IFC_MESH_STORAGE.md.

U-C4N/Autocad-MCP independent EzdxfBackend is reused unmodified from commit6f6a538255ca9f885232e845ac32f10b4433fe3e (MIT), via a fixed isolated worker and existing native AutoCAD export. Original copyright/license retained at third_party/licenses/uc4n-autocad-mcp-6f6a5382.txt. No whole FastMCP server or COM integration is claimed; ezdxf1.4.5,pydantic2.14.3,numpy2.5.4 remain pinned. Actual real-source trial and the blocked alternative framework are recorded in docs/cad/AUTOCAD_SOURCE_PROVIDER.md.


AutoCAD schedule writing also reuses the exact MIT U-C4N backend above for bound
TEXT edits and arrow LINE creation. Existing calculation/native engines remain.
Actual same-task comparison, source preservation and native/visual results are
recorded in docs/cad/AUTOCAD_SCHEDULE_PROVIDER.md and its aggregate evidence.


Finite elbow-radius selection reuses SciPy1.18.1 scipy.optimize.milp with embedded
HiGHS1.12.0 (actual core version constants and binary SHA recorded), and existing
NumPy2.5.4/IfcOpenShell authoring. SciPy contributors retain BSD-3-Clause rights;
HiGHS is MIT. Exact installed SciPy wheel notices and upstream HiGHS1.12.0 notice
are retained under third_party/licenses/scipy-1.18.1.txt and highs-1.12.0.txt.
No solver implementation or native binary is vendored. See docs/air/ELBOW_RADIUS_SELECTION.md
and https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html .


The explicit source-station transition variant calls the existing pinned
IfcOpenShell0.8.5 ShapeBuilder.faceted_brep API. Source ring/face connectivity and
source-node/budget glue are original adapter code; no upstream implementation or
new binary is copied. Existing IfcOpenShell/Manifold attribution and license
notices apply. The original MEP-helper authoring path remains separately checked.
# External K-Select MCP

K-Select Agent Toolkit 0.1.1, LYUml and contributors, Apache-2.0,
commit `3eecd3710e976927c4b7c639900e833d12150453`:
https://github.com/LYUml/k-select-agent-toolkit
Consumed as an existing external MCP stdio service; no source is vendored here.
Its NOTICE credits HKUDS/CLI-Anything REPL at
`34f519533bc175d2fe287ab8316b0dd99bb9cc43`, Apache-2.0.
Krueger GRD executables/databases remain separate manufacturer software.
See docs/air/KSELECT_MCP_REUSE.md for actual executed scope and limitations.

# CadQuery local loft worker

CadQuery2.6.1 (CadQuery contributors), Apache-2.0:
https://github.com/CadQuery/cadquery/tree/2.6.1
cadquery-ocp7.8.1.1.post1 bindings (CadQuery/OCP contributors), Apache-2.0:
https://github.com/CadQuery/OCP
Linked Open CASCADE Technology7.8.1 is LGPL-2.1 with its additional exception:
https://github.com/Open-Cascade-SAS/OCCT/tree/V7_8_1
License copies:third_party/licenses/cadquery-2.6.1.txt,
cadquery-ocp-7.8.1.1.post1.txt,occt-7.8.1-LGPL-2.1.txt and
occt-7.8.1-exception.txt. No upstream source or native binary is vendored;
this repository supplies a thin isolated API worker. Exact tested installed
versions are in adapters/cadquery/requirements.lock. Existing IfcOpenShell,
Manifold,fluids and trimesh notices continue to apply to downstream project
composition. See docs/air/VAV_INLET_CONNECTIONS.md for actual scope/evidence.

# Local knowledge retrieval

SQLite FTS5 is used through Python's existing sqlite3 module; no SQLite source
or binary is vendored. SQLite code and documentation are public domain:
https://www.sqlite.org/copyright.html . FTS5 API reference:
https://www.sqlite.org/fts5.html . Each index pins the actual SQLite version,
Python version and trusted runtime binary hash; this host reports SQLite3.53.1.
Existing pypdf7.0.0 and document-reader notices/pins continue to apply.
Course, regulatory and manufacturer originals remain separate source material;
indexing does not grant redistribution rights. Private source/index artifacts
are excluded from public snapshots. See docs/workflow/KNOWLEDGE.md.
## Native Revit terminal authoring

The native air-terminal adapter calls the separately installed, signed
Horizun Revit MCP 4.0.1 at commit `f0384484ea994c93e16dddf9e023dc18b76cbc67`
(Apache-2.0). Autodesk provided the Snowdon Towers HVAC sample used on the
licensed native host. The repository contains the synthetic test positions and
type mapping. The Revit model, bridge binaries and host journals stay local.
[Pinned Horizun source and license](https://github.com/HorizunGroup/horizun-revit-mcp/tree/f0384484ea994c93e16dddf9e023dc18b76cbc67)

## BCF coordination archives

The optional `bcf` extra pins IfcOpenShell's `bcf-client` 0.9.0
(GPLv3 per distribution metadata), xsdata 26.10 (MIT), and the tested
IfcOpenShell, NumPy and Requests versions. The adapter invokes the installed
BCF XML library and does not vendor its source or binaries.
[Upstream BCF documentation](https://docs.ifcopenshell.org/bcf.html)

The residential cold-water estimator includes the M2/M3/M4 script and fixture catalogue from [Revit Hydro Designer](https://github.com/Thaynabarreiro/revit-hydro-designer/tree/c08b5a0f12e40110e230338fce3e55c6781f302b), copyright 2026 Thayna Barreiro, MIT. See the [original license](src/bsa/_water/hydro_vendor/LICENSE) and [source fingerprints](src/bsa/_water/hydro_vendor/upstream.json).

## Manufacturer report schedules and HVAC point exchange

The terminal product adapter invokes `verify_report` from the externally installed
LYUml/k-select-agent-toolkit 0.1.1, Apache-2.0, at commit
`3eecd3710e976927c4b7c639900e833d12150453`. The isolated worker checks the verifier's
source hash and version. The two GRD sample PDFs and the proprietary manufacturer
software remain external. HVAC point import reads the data format studied at
SurajCCtech/HVAC-AI-Autoconnec `7ece1f83fb8e3de0dde3bfb565f825edca978a3f`
using the existing BSA review code. The floor adapter consumes coordinates and
checks them in Revit. [Measurements](docs/evidence/floor-placement-and-product.json)
The Windows native Revit batch jobs use the pyRevit 7.1 external command runner from its GPLv3 release.
Setup downloads the upstream distribution and verifies the archive, engine DLLs and Windows signature.
BSA supplies the engineering commands. The package uses a job-local manifest for the selected Revit
process. [Runtime hashes](locks/pyrevit-runner-windows.json) · [pyRevit source and licence](https://github.com/pyrevitlabs/pyRevit/tree/b3470c90dcd949658bd3bfb071b3ece44cd58004)

Redirected Windows application-data profiles use the Inno Setup Unpacker 2.67 console tool to read the official signed Horizun installer. Setup downloads it temporarily and validates its archive and executable against the recorded SHA-256 values. [Upstream source and distribution](https://github.com/jrathlev/InnoUnpacker-Windows-GUI/tree/aa211ee002394ce74dcffa2c35aac22454deaf06/innounp-2) · [BSA installation and checksums](scripts/setup_redirected_revit.py)
