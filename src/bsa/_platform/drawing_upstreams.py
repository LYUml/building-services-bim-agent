"""Surveyed drawing repositories, engineering entry points and source maintenance boundaries."""
import json
from pathlib import Path


def catalogue():
    rows=[]

    def add(repo, status, entry, use, evidence, *, source_boundary, decision, source_evidence=None):
        rows.append(dict(repository=repo, status=status, entry=entry, use=use, evidence=evidence,
                         source_boundary=source_boundary, maintenance_decision=decision, source_evidence=source_evidence or evidence))

    coord="docs/workflow/COORDINATION_TOOLS.md"
    survey="docs/REUSE_SURVEY.md"
    early="docs/research/reuse-candidates-2026-11-09.json"
    freecad="docs/cad/OSE_FREECAD_TRIAL.md"
    fittings="docs/air/FITTING_UPSTREAM_SCREEN.md"
    add("JBjoernskov/Ifc2Graph", "callable", "bsa knowledge case-extract",
        "World-coordinate IFC space meshes grouped by storey", survey,
        source_boundary="vendored_source", source_evidence="src/bsa/knowledge/ifc2graph/upstream.json",
        decision="Keep the IFC space traversal and mesh grouping in source, with GlobalId keys and explicit missing geometry.")
    add("dorianbrown/rank_bm25", "callable", "bsa knowledge case-find",
        "BM25Plus scoring for room terms after project exclusion", survey,
        source_boundary="vendored_source", source_evidence="src/bsa/knowledge/bm25/upstream.json",
        decision="Maintain the scalar BM25Plus scorer for the local engineering library.")
    add("networkx/networkx", "callable", "bsa knowledge case-inspect",
        "Equipment groups from explicit port relationships", survey,
        source_boundary="source_and_runtime", source_evidence="src/bsa/_bim/owner_components/upstream.json",
        decision="Maintain connected component traversal and keep NetworkX as the pinned general graph engine.")
    add("jrathlev/InnoUnpacker-Windows-GUI","dependency","Setup.cmd",
        "Extract and verify the vendor's released Revit bridge inside redirected Windows application-data folders",
        "docs/workflow/INSTALL.md",source_boundary="external_runtime",source_evidence="scripts/setup_redirected_revit.py",
        decision="Use the pinned console archive reader only during isolated-profile installation. BSA maintains the file selection and signature checks.")
    add("pyrevitlabs/pyRevit","callable","bsa coordination issue-office",
        "Run a fixed native Revit API job in a dedicated licensed process and close/reopen the working copy",
        "docs/REUSE_SURVEY.md",source_boundary="external_runtime",source_evidence="locks/pyrevit-runner-windows.json",
        decision="Setup installs the pinned external command runtime privately. BSA owns the floor authoring and verification code.")
    add("KLEGB/MOOSAS","callable","bsa coordination rooms / floor-plan","Boundary recognition, area and height in the source frame","docs/evidence/native-sales-floor.json",
        source_boundary="vendored_source", source_evidence="src/bsa/_bim/moosas/upstream.json",
        decision="Maintain the recognition geometry and native persistence in BSA.")
    add("DynamoDS/DynamoRevit","hosted","bsa coordination floor-graph","Revit's installed manual Dynamo host runs the reviewed native room, family, duct and connector operations","docs/evidence/native-sales-floor.json",
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/revit_floor_node.py",
        decision="Use the Dynamo runtime supplied with the installed Revit release.")
    add("HorizunGroup/horizun-revit-mcp","callable","bsa coordination revit-terminal","Signed bridge for native family, straight duct and physical peer checks",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/revit_terminal_link.py",
        decision="Keep the signed host bridge for its separate straight-duct operation.")
    add("SurajCCtech/HVAC-AI-Autoconnec","interchange","bsa revit-prepare-hvac-placement / bsa coordination floor-plan --placement-input","Model-bound VAV and diffuser point interchange, native connections and saved 70 mm relocation. The producer licence is unverified","docs/evidence/floor-placement-and-product.json",
        source_boundary="bsa_implementation", source_evidence="src/bsa/_bim/revit_hvac_placement.py",
        decision="Maintain the placement contract and native connector checks in BSA.")
    add("Thaynabarreiro/revit-hydro-designer","callable","bsa hydro-cold-water","Residential cold-water quantities and diameters from reviewed fixtures","src/bsa/_water/hydro_vendor/upstream.json",
        source_boundary="vendored_source",
        decision="Maintain the fixture and diameter rules in the shipped water module.")
    add("chuongmep/OpenMEP","reference",None,"Reviewed Revit fitting calls. The native host already supplies the required factories","adapters/openmep/research.json",
        source_boundary="research_or_trial",
        decision="Use native Revit fitting factories already exercised by the floor graph.")
    add("rui-branco/revit-mcp","reference",None,"ExternalEvent patterns. Its reviewed pipe geometry lacks native MEP connectors",survey,
        source_boundary="research_or_trial",
        decision="Retain the connector-capable floor authoring implementation.")
    add("lookup-foundation/RevitLookup","reference",None,"Interactive inspection reference. Current readback uses native connector and parameter queries",survey,
        source_boundary="research_or_trial",
        decision="Use the checked model readback in unattended issue work.")
    add("geberit/Revit.TestRunner","reference",None,"Native test harness evaluated against this Revit host. Keep host-version admission separate from a test passing",survey,
        source_boundary="research_or_trial",
        decision="Keep the installed-host test harness separate from drawing production.")
    add("DrunkOnJava/rvt-rs","callable","bsa revit-file-metadata","Offline RVT identification and metadata before native reopening",survey,
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/revit_file_metadata.py",
        decision="Keep the compiled Rust reader pinned for offline file identification.")
    add("autodesk-platform-services/aps-revit-automation-cli","conditional",None,"Cloud engine, app bundle and work-item lifecycle require an authorised APS service",survey,
        source_boundary="research_or_trial",
        decision="Defer APS job submission until a project requires licensed cloud execution.")
    add("autodesk-platform-services/aps-da-cli","conditional",None,"Alternative APS work-item client. No cloud execution evidence on this floor",survey,
        source_boundary="research_or_trial",
        decision="Keep the alternate APS client outside the local issue package.")
    add("IfcOpenShell/IfcOpenShell","callable","bsa ifc-openings run / ids; bsa workflow; bsa ifc-port-bcf","IFC geometry, IfcTester IDS, isolated IfcMCP properties and bcf-client issues. Bonsai GUI remains a reference",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/ifc_openings.py",
        decision="Pin the IFC schema, geometry and validation distribution together.")
    add("Show2Instruct/bonsai-mcp","reference",None,"Bonsai scene-authoring bridge. Editable IFC authoring already uses the verified IfcOpenShell path","THIRD_PARTY.md",
        source_boundary="research_or_trial",
        decision="Use the existing IFC authoring path for the covered elements.")
    add("ThatOpen/engine_web-ifc","callable","bsa ifc-openings sections","Independent sections and actual saved wall-opening contours","adapters/web-ifc/package-lock.json",
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/wall-sections.cjs",
        decision="Keep the WASM section checker independent of the writing kernel.")
    add("elalish/manifold","callable","bsa ifc-openings verify","Independent solid and clearance checks on reopened IFC geometry",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/contact_clearance.py",
        decision="Keep the independent compiled solid intersection kernel pinned.")
    add("buildingSMART/BCF-XML","schema","bsa ifc-port-bcf / ifc-port-bcf-verify","Standards-based issue viewpoints, selected components and archive verification",survey,
        source_boundary="data_or_standard", source_evidence="src/bsa/_bim/ifc_port_bcf.py",
        decision="Maintain the BSA issue writer against the published schema.")
    add("mozman/ezdxf","callable","bsa drawing run; bsa coordination floor-sheet","Editable native entity generation and independent reload for the floor plan and schedule",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/drawing_document.py",
        decision="Pin the CAD format engine. Maintain engineering entities and sheet rules locally.")
    add("ckjellson/textalloc","callable","bsa drawing run","Allocated callouts on editable sheets via the drawing-labels recipe","docs/cad/DRAWING_DOCUMENT.md",
        source_boundary="vendored_source", source_evidence="src/bsa/_cad/textalloc/upstream.json",
        decision="Ship the three collision and candidate placement modules without the matplotlib frontend.")
    add("secnot/rectpack","callable","bsa drawing run","Fixed-scale view packing via the drawing-layout recipe","docs/cad/DRAWING_DOCUMENT.md",
        source_boundary="vendored_source", source_evidence="src/bsa/_cad/rectpack/upstream.json",
        decision="Ship fixed-scale packing, bin selection and placement in the CAD package.")
    add("gitlab.com/graphviz/graphviz","callable","bsa drawing run","Topology to editable system diagrams via the drawing-graph recipe",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/drawing_graph.py",
        decision="Keep the compiled graph layout engine. BSA owns its DXF projection.")
    add("DomCR/ACadSharp","callable","bsa dwg-readback","Independent DXF/DWG handle, geometry and dimension inventory",coord,
        source_boundary="external_runtime", source_evidence="adapters/acadsharp/Bsa.DwgReadback.csproj",
        decision="Keep the independent .NET DWG reader for cross-engine verification.")
    add("U-C4N/Autocad-MCP","callable","bsa workflow","Upstream source and schedule reader on the guarded AutoCAD path","docs/cad/AUTOCAD_SCHEDULE_PROVIDER.md",
        source_boundary="vendored_source", source_evidence="src/bsa/_cad/uc4n/upstream.json",
        decision="Maintain entity frames, inventory, bound edits and flow arrows in BSA.")
    add("dcc-mcp/dcc-mcp-autocad","host_blocked",None,"Core import failed host admission in the same-DWG trial","docs/cad/AUTOCAD_SOURCE_PROVIDER.md",
        source_boundary="research_or_trial",
        decision="Use the admitted file backend for the covered DWG revision instead of the blocked bridge.")
    add("thewisekape/autocad-mcp","reference",None,"Separate AutoCAD bridge. Guarded document-specific operations already have a verified entry",early,
        source_boundary="research_or_trial",
        decision="Keep a single guarded AutoCAD execution path for this duplicate operation.")
    add("LibreDWG/libredwg","limited",None,"Recorded reader trial found inconsistent JSON. ACadSharp supplies the independent inventory",survey,
        source_boundary="research_or_trial",
        decision="Retain ACadSharp for the records the alternate reader lost.")
    add("qcad/qcad","reference",None,"Community CAD reference. The proposed Professional batch plot path needs its own licensed runtime",survey,
        source_boundary="research_or_trial",
        decision="Use the installed AutoCAD for native plot and reopen.")
    add("CadQuery/cadquery","callable","bsa coordination fitting","Parametric hollow fitting, reopened STEP sections and dimensioned collar drawings","adapters/cadquery/README.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/cadquery_rect_round.py",
        decision="Keep the BRep modeling engine pinned and maintain the fitting definitions locally.")
    add("CadQuery/OCP","dependency","bsa coordination fitting","Pinned Python bindings used by the native fitting worker","adapters/cadquery/README.md",
        source_boundary="external_runtime", source_evidence="adapters/cadquery/requirements.lock",
        decision="Keep the compiled OCCT Python bindings with the CadQuery environment.")
    add("Open-Cascade-SAS/OCCT","dependency","bsa coordination fitting","Geometry kernel beneath the checked STEP worker","adapters/cadquery/README.md",
        source_boundary="external_runtime",
        decision="Keep the STEP and BRep kernel version with its bindings.")
    add("FreeCAD/FreeCAD","host_blocked",None,"The recorded Windows trial could not load Part. CadQuery remains the tested solid-authoring route",freecad,
        source_boundary="research_or_trial",
        decision="Retain the tested CadQuery fitting route while Part is unavailable.")
    add("rkrenzler/ose-piping-workbench","limited",None,"Socket standards and fitting geometry reviewed. Native FreeCAD creation shares the Part dependency",freecad,
        source_boundary="research_or_trial",
        decision="Defer socket tee construction until the shoulder/interface dimensions are sourced.")
    add("oddtopus/dodo","conditional",None,"FreeCAD piping workbench shares the native Part dependency",early,
        source_boundary="research_or_trial",
        decision="Keep the workbench out of the release while its required Part host is unavailable.")
    add("neka-nat/freecad-mcp","conditional",None,"FreeCAD host bridge shares the native Part dependency",early,
        source_boundary="research_or_trial",
        decision="No second bridge can supply its missing Part host on the tested machine.")
    add("specklesystems/speckle-server","reference",None,"Multi-application exchange and sharing. No deployed service or engineering round-trip evidence",early,
        source_boundary="research_or_trial",
        decision="Defer server deployment until a project requires multi-user exchange.")
    add("CalebBell/fluids","callable","bsa workflow","Source-bound duct and pipe losses, sizing and network iteration",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_networks/network.py",
        decision="Pin the hydraulic property library and maintain source-linked sizing and drawing rules in BSA.")
    add("USEPA/WNTR","callable","bsa coordination module","Registered WNTR network provider for IFC-linked hydraulic calculations","docs/water/EPANET_PIPE_RULES.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_water/epanet.py",
        decision="Keep the maintained network model API paired with its EPANET solver.")
    add("OpenWaterAnalytics/EPANET","dependency","bsa coordination module","Hydraulic solver behind WNTR, checked against an independent pipe equation","docs/water/EPANET_PIPE_RULES.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_water/epanet.py",
        decision="Keep the independently validated hydraulic solver as a binary dependency.")
    add("e2nIEE/pandapower","callable","bsa workflow","Electrical load flow and source-bound editable single-line drawings","docs/power/THREE_PHASE_DRAWINGS.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_power/three_phase.py",
        decision="Keep the numerical load-flow engine and maintain the editable SLD projection in BSA.")
    add("LYUml/k-select-agent-toolkit","callable","bsa coordination terminal-product","Native diffuser selection report checked against the scheduled terminal and duty","docs/air/KSELECT_MCP_REUSE.md",
        source_boundary="vendored_source", source_evidence="src/bsa/_air/kselect/upstream.json",
        decision="Ship the Apache-licensed portable GRD verifier with requests, unit checks and native report cross-checks.")
    add("LYUml/dialux-agent-toolkit","callable","bsa coordination lighting-sheet / module (bsa.lighting-source-power)","Read native lighting reports into the existing source, room and power audit","docs/lighting/LIGHTING_SOURCE_AUDIT.md",
        source_boundary="bsa_implementation", source_evidence="src/bsa/lighting_audit/runtime.py",
        decision="Maintain a BSA parser of the selected report format and its editable lighting sheet.")
    add("shapely/shapely","dependency","bsa coordination floor-plan","Polygon correspondence, ceiling coverage and engineering service areas","docs/evidence/native-sales-floor.json",
        source_boundary="external_runtime", source_evidence="src/bsa/_bim/floor_branch_layout.py",
        decision="Pin the polygon kernel used by room correspondence and ceiling coverage.")
    add("mikedh/trimesh","dependency","bsa workflow","Independent planar geometry and sectional audit tools for model-derived drawings","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/drawing_ifc_sections.py",
        decision="Keep the independent mesh section reader for comparison with the generating kernel.")
    add("ladybug-tools/honeybee-radiance","callable","bsa workflow","Source-linked lighting scene and analysis evidence","adapters/honeybee-scene/README.md",
        source_boundary="external_runtime", source_evidence="adapters/honeybee-scene/worker.py",
        decision="Retain the pinned optical-scene translator with its independent execution profile.")
    add("LBNL-ETA/Radiance","dependency","bsa workflow","Installed optical solver used for illuminance and lighting-plan checks","adapters/honeybee-scene/README.md",
        source_boundary="external_runtime",
        decision="Use the native ray-tracing engine for illuminance evidence.")
    add("NatLabRockies/OpenStudio","callable","bsa workflow","Energy model and thermal result handoff for engineering decisions","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_energy/energy.py",
        decision="Keep the OpenStudio distribution with its model/version translator.")
    add("NatLabRockies/EnergyPlus","dependency","bsa workflow","Installed simulation engine and retained native result files","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_energy/energy.py",
        decision="Keep the native building simulation solver and result format together.")
    add("NatLabRockies/openstudio-mcp","reference",None,"A standalone MCP trial loaded the model and queried spaces and zones. The issued workflow uses the OpenStudio SDK and EnergyPlus","THIRD_PARTY.md",
        source_boundary="research_or_trial", source_evidence="scripts/probe_openstudio_mcp.py",
        decision="Reuse BSA's current model queries instead of shipping a duplicate transport.")
    add("LBNL-ETA/EnergyPlus-MCP","reference",None,"EnergyPlus tool interface screened alongside the local simulation pipeline","THIRD_PARTY.md",
        source_boundary="research_or_trial",
        decision="Keep the direct simulation worker for the EnergyPlus workflow.")
    add("TomLXXVI/python-hvac","data_only","python -m bsa.source_fitting_data","Pinned bounded coefficient tables for supported geometries and source cells",fittings,
        source_boundary="data_or_standard", source_evidence="src/bsa/_air/source_fitting_data.py",
        decision="Retain attributed bounded coefficient cells and flag unsupported geometries.")
    add("JeremySimonneau/hvac-fitting-loss","limited",None,"Scoped coefficient trial. Its bounds and geometry limit the fittings it can validate",fittings,
        source_boundary="research_or_trial", source_evidence="scripts/probe_hvac_pressure.py",
        decision="Use only the recorded coefficient domain. Unsupported fittings need applicable measurements.")
    add("TunaLobster/pyduct","reference",None,"Circular tapered branch correlation has a different geometric scope",fittings,
        source_boundary="research_or_trial",
        decision="Keep the tapered branch study separate from the rectangular branch calculations.")
    add("Jebraouilyass/Revit_Extensions","reference",None,"Inspected fitting reference without a verified reuse licence",fittings,
        source_boundary="research_or_trial",
        decision="No redistribution permission was identified for the reviewed fitting code.")
    add("DaltonGOO/RevitMEPTransparent","reference",None,"Reviewed pressure server leaves the required fitting K calculation unimplemented",fittings,
        source_boundary="research_or_trial",
        decision="No implemented pressure correlation to adopt for the selected fitting.")
    add("pyswmm/swmm-python","host_blocked",None,"Native SWMM library failed host admission in the drainage trial","docs/water/SWMM_TRIAL.md",
        source_boundary="research_or_trial",
        decision="Keep drainage solver execution pending the native library admission condition.")
    add("USEPA/PPMtools","reference",None,"Stochastic water use requires a different fixture-demand basis","adapters/ppmtools/research.json",
        source_boundary="research_or_trial",
        decision="Keep stochastic demand models separate from the specified fixture-demand method.")
    add("firemodels/fds","callable","bsa workflow","Scoped fire-model output checks and retained verification case",survey,
        source_boundary="external_runtime", source_evidence="src/bsa/_simulation/fds_temperature.py",
        decision="Keep the native fire solver and independently verify its recorded outputs.")
    add("OpenFOAM/OpenFOAM-13","reference",None,"Reference route for fitting-loss studies. Project cases need suitable pressure measurement stations",fittings,
        source_boundary="research_or_trial",
        decision="Defer fitting-loss adoption until port pressure sampling is validated.")
    add("nomic-ai/aec-bench","benchmark",None,"Drawing review and cross-reference benchmark corpus","https://github.com/nomic-ai/aec-bench",
        source_boundary="data_or_standard",
        decision="Use independently identified benchmark inputs for evaluation.")
    add("sylvainHellin/cobbie","reference",None,"BIM question answering. Current drawing acceptance requires native physical and dimensional readback","https://github.com/sylvainHellin/cobbie",
        source_boundary="research_or_trial",
        decision="Use the native IFC geometry and connector checks for the current issue tasks.")
    add("docling-project/docling","reference",None,"Document extraction for intake. The selected floor source is native RVT and its architectural link","https://github.com/docling-project/docling",
        source_boundary="research_or_trial",
        decision="Retain the native RVT reader for this model and the existing PDF intake for drawings.")
    add("lbl-srg/modelica-buildings","reference",None,"Component dynamics for a separate controls or plant simulation assignment","https://github.com/lbl-srg/modelica-buildings",
        source_boundary="research_or_trial",
        decision="Defer dynamic controls simulation until a design brief specifies control states.")
    add("buildingsmart-community/Community-Sample-Test-Files","dataset",None,"Public architectural and plumbing inputs for IFC verification",survey,
        source_boundary="data_or_standard",
        decision="Use authorised model fixtures and their hashes for regression.")
    add("buildingSMART/Certification-datasets","dataset",None,"Pinned IFC interoperability samples used as source fixtures",survey,
        source_boundary="data_or_standard",
        decision="Use the pinned certification inputs to check interoperability.")
    add("magnetar-io/revit-test-datasets","dataset",None,"Pinned independent RVT regression data rather than a modelling engine",survey,
        source_boundary="data_or_standard",
        decision="Use the public native model fixtures for reopening tests.")
    add("MineDojo/Voyager","reference",None,"Skill-library and feedback methodology reviewed for improvement trials",survey,
        source_boundary="research_or_trial",
        decision="Keep the feedback methodology as a development reference.")
    add("gepa-ai/gepa","reference",None,"Proposed instruction optimization for benchmark studies",survey,
        source_boundary="research_or_trial",
        decision="Keep instruction optimisation outside the engineering runtime.")
    add("ERGO-Code/HiGHS","dependency","python -m bsa.elbow_radius_selection","Choose feasible elbow radii within available straight lengths before IFC authoring","docs/air/ELBOW_RADIUS_SELECTION.md",
        source_boundary="external_runtime",
        decision="Keep the numerical optimisation engine separate from the elbow geometry rules.")
    add("scipy/scipy","dependency","python -m bsa.elbow_radius_selection","Pinned MILP interface for the elbow geometry selection constraints","docs/air/ELBOW_RADIUS_SELECTION.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_air/elbow_radius_selection.py",
        decision="Pin the solver interface and scientific routines used by room and fitting checks.")
    add("adamkucharski/pdf2plot","callable","bsa coordination fan-curves; bsa workflow","Native vector curves and source coordinates for manufacturer fan performance","docs/evidence/rectangular-air/tcf-vector-extraction.json",
        source_boundary="vendored_source", source_evidence="src/bsa/_air/pdf2plot/upstream.json",
        decision="Maintain the vector calibration and native TCF replay inside the air module.")
    add("pymupdf/PyMuPDF","dependency","bsa workflow","Pinned PDF drawing-path reader inside the isolated vector-curve worker","docs/evidence/rectangular-air/tcf-vector-extraction.json",
        source_boundary="external_runtime", source_evidence="src/bsa/_air/tcf_vectors.py",
        decision="Install the pinned PDF path reader automatically in the Windows drawing profiles.")
    add("huangjn58/scientific-plot-digitizer","callable","python -m bsa.raster_chart_points","Convert selected raster chart pixels using checked calibration ticks before sizing","docs/workflow/RASTER_CHART_POINTS.md",
        source_boundary="vendored_source", source_evidence="src/bsa/_workflow/plot_digitizer/upstream.json",
        decision="Ship the pixel calibration and its licence in both the wheel and source ZIP.")
    add("live-clones/gmsh","dependency","Gmsh CLI on the exported BREP","Fuse and mesh the exported clear-air junction geometry. The retained mesh has checked port faces","docs/simulation/CFD_AIR_DOMAIN.md",
        source_boundary="external_producer", source_evidence="docs/simulation/CFD_NODE_ORDER.md",
        decision="Keep the mesh producer independent and verify saved port geometry.")
    add("su2code/SU2","limited","python -m bsa.cfd_convergence","Reads saved solver histories. The tested junction has no adopted converged pressure for the sheet","docs/simulation/CFD_AIR_DOMAIN.md",
        source_boundary="external_producer", source_evidence="src/bsa/_simulation/cfd_convergence.py",
        decision="Keep solver histories for research. Adopt pressure only after convergence is evidenced.")
    add("OpenFOAM/OpenFOAM-12","callable","bsa openfoam-pressure-review / openfoam-history-review","BSA reads saved native solver output and checks pressure differences and mass flow","docs/evidence/openfoam-prescribed-flow.json",
        source_boundary="external_producer", source_evidence="src/bsa/_simulation/openfoam_history.py",
        decision="Keep the solver as an external producer and maintain flow/pressure checks locally.")
    add("decalage2/olefile","dependency","python -m bsa.rfa_metadata","Inspect native family file metadata when preparing a Revit family palette","docs/bim/RFA_METADATA.md",
        source_boundary="vendored_source", source_evidence="src/bsa/_bim/olefile/upstream.json",
        decision="Ship the Python 3 compound-file reader for saved Revit family PartAtom data.")
    add("ladybug-tools/ladybug","callable","bsa workflow","Read EPW climate inputs and site solar context for source-linked studies","docs/energy/CLIMATE_CONTEXT.md",
        source_boundary="external_runtime", source_evidence="adapters/honeybee-scene/climate_worker.py",
        decision="Pin the EPW reader used by site and solar analysis.")
    add("ladybug-tools/honeybee-energy","reference",None,"Honeybee model translation evaluated. Current tested energy workflow uses the source OpenStudio model",survey,
        source_boundary="research_or_trial",
        decision="Retain the tested OpenStudio model path for the covered energy tasks.")
    add("py-pdf/pypdf","dependency","bsa drawing run; bsa coordination floor-sheet","Verify physical page size, location and plotted calibration distance",coord,
        source_boundary="external_runtime", source_evidence="src/bsa/_cad/cad_sheet.py",
        decision="Pin the PDF parser for physical-page and plot-scale checks.")
    add("matplotlib/matplotlib","dependency","bsa workflow","Saved-model views and measured thermal result plots","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_energy/climate_context.py",
        decision="Keep plotting machinery separate from the editable DWG source.")
    add("RapidAI/RapidOCR","callable","python -m bsa.ocr","Source-page text and location extraction before drawing interpretation","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_workflow/ocr.py",
        decision="Keep the recogniser and its model dependencies in the OCR profile.")
    add("PaddlePaddle/PaddleOCR","dependency","python -m bsa.ocr","Pinned local recognition and detection models used by the offline OCR adapter","THIRD_PARTY.md",
        source_boundary="external_runtime",
        decision="Keep the trained models pinned with their recognition runtime.")
    add("microsoft/onnxruntime","dependency","python -m bsa.ocr","Native inference runtime for the source-page OCR models","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="src/bsa/_workflow/ocr.py",
        decision="Keep the native inference runtime with the compatible model versions.")
    add("opencv/opencv-python","dependency","python -m bsa.ocr","Image preprocessing inside the declared OCR runtime","THIRD_PARTY.md",
        source_boundary="external_runtime", source_evidence="pyproject.toml",
        decision="Keep the image-processing binary with the OCR profile.")
    add("modelcontextprotocol/python-sdk","dependency","bsa-mcp","Task discovery, tool transport and typed engineering invocation","docs/evidence/mcp-server.json",
        source_boundary="external_runtime", source_evidence="src/bsa/_platform/mcp_server.py",
        decision="Pin protocol transport and maintain the engineering operations locally.")
    add("pytest-dev/pytest","dependency","bsa workflow","Required by the pinned IFC EXPRESS rule executor","THIRD_PARTY.md",
        source_boundary="external_runtime",
        decision="Keep the pinned dependency required by the IFC EXPRESS executor.")
    add("benjaminp/six","dependency",None,"WNTR imports six on the tested Linux water profile",survey,
        source_boundary="external_runtime", source_evidence="pyproject.toml",
        decision="Keep the compatibility shim with the optional WNTR environment.")
    add("yaml/pyyaml","reference",None,"Development skill validation only. It contributes no separate engineering drawing operation","THIRD_PARTY.md",
        source_boundary="dev_only", source_evidence="pyproject.toml",
        decision="Use YAML validation only in development.")
    reviewed = {r["repository"]: r for r in json.loads(
        Path(__file__).with_name("drawing-source-review.json").read_text(encoding="utf-8"))}
    for item in rows:
        name=item["repository"]
        item["url"]="https://"+name if name.startswith("gitlab.com/") else "https://github.com/"+name
        if name in reviewed:
            review = reviewed[name]
            item["source_review"] = review
            item["maintenance_decision"] = review["finding"]
            if review.get("local_source"):
                keeps_runtime = review["previous_boundary"] == "external_runtime"
                item["source_boundary"] = "source_and_runtime" if keeps_runtime else "vendored_source"
                item["source_evidence"] = review["local_source"]
                if not keeps_runtime:
                    item.update(status="callable",entry="bsa coordination storey-schedule",
                                use="SI section area, hydraulic diameter and velocity in a native duct duty schedule")
    return rows
