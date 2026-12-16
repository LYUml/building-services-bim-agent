# BIM and CAD coordination tools

## Deliver a room HVAC design

If the project already specifies the equipment and connected branches, `bsa_author_air_network` can [calculate terminal flow with and without a fan speed reset](ROUTED_AIR.md#check-branch-flow-under-filter-loading). Check the control assumptions, pending cases and field measurements before using these predictions.

For an aligned IFC floor, an authorised shared alternative can include [external heat pumps and gravity drains](SHARED_AIR.md#paired-outdoor-units). The delivery receipt lists missing branches and unresolved equipment conditions.

Controlled split systems also support [automatic outdoor position review](OUTDOOR_WIND.md#check-positions-before-native-authoring) before Revit authoring.

Start with `bsa_deliver_hvac` for a [supported room-air brief](IFC_ROOM_AIR.md), its original IFC or surveyed room model, and matching weather. This uses the normal design, simulation and native issue workflow, including a permitted [shared alternative](SHARED_AIR.md) where applicable. The command takes project inputs and requires no project-specific Autodesk scripts. The brief must already express the engineering scope, assumptions and permitted product choices. Complete intake and resolve unsupported room geometry first.

After Setup, run these commands from the installation root with a host-selected project. The CLI uses the Revit, runner and AutoCAD paths from Setup unless overridden explicitly. MCP takes them only at server startup. Keep two new locations on the same volume. `work` defaults to the output name with `-work` appended. To separate private history from a submission, give `--work` explicitly.

```powershell
$project = $env:BSA_PROJECT_ROOT
$bsa = ".\.bsa\venv\Scripts\bsa.exe"
$first = & $bsa coordination deliver-hvac "$project\building.ifc" "$project\brief.json" --weather "$project\station.epw" --out "$project\Initial" | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $first.status -ne 'delivered_for_review') { throw 'Inspect the issue hold before continuing' }
$first | ConvertTo-Json -Depth 40 | Set-Content -Encoding utf8 "$project\initial-receipt.json"
$second = & $bsa coordination deliver-hvac "$project\building.ifc" "$project\change.json" --weather "$project\station.epw" --revise-from "$project\Initial" --previous-sha256 $first.manifest_sha256 --out "$project\Changed" | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $second.status -ne 'delivered_for_review') { throw 'Keep the first delivery and inspect the revision hold' }
$second | ConvertTo-Json -Depth 40 | Set-Content -Encoding utf8 "$project\changed-receipt.json"
```

For MCP supply `model`, `brief`, `weather`, `out` and optional `work` relative to the selected project. On changes add both `revise_from` pointing to the previous delivery and `previous_sha256` from its separate receipt. The previous files are verified before design and again before handoff. Keep them for rollback.

Use the same command for [routed room layouts with annual simulation](ROUTED_AIR.md#deliver-a-simulated-layout). A routed change also carries the earlier issue digest inside the order. Keep the two digests separate. Check the revised ventilation and equipment limits alongside room comfort.

The working directory contains the full issue, recalculation history and a separate readback of the transfer. Revit reads the saved RVT again, with element and connector IDs governing comparisons. The check covers the captured inventory, physical paths, warnings and schedule values. AutoCAD opens each transferred DWG and the checker compares editable entities, dimensions and layer properties with the drawing source. A host fault, changed input, coverage gap or readback mismatch leaves the proposed handoff unpublished. Inspect `hold.json` in the working directory and any partial evidence. Use a fresh name for the corrected attempt.

`delivered_for_review` establishes a reproducible copy with matching native readback. Check `review_items`, inspect all plots and read the simulation assumptions. Outstanding ratings, site evidence and commissioning remain open. The [separate package commands](#local-hvac-review-package) support issues already on disk.

## Issue from architecture

Use `bsa_issue_plant` for [shared air](SHARED_AIR.md) or `bsa_issue_room_air` for [split rooms](IFC_ROOM_AIR.md). Provide the source model, supported brief, weather and a fresh output location. The [native author](HVAC_JOINTS.md#automatic-checks-during-issue) checks and can repair direct joints and generated terminal controls before an independent Revit process verifies the entire saved service inventory. Inspect `native_review` and unresolved engineering evidence separately. Keep the complete previous issue for `revise_from` on split jobs and [annual shared floor changes](SHARED_AIR.md#change-an-issued-floor-programme).

## Local HVAC review package

Use `bsa_package_hvac` with the original `model`, the `issued` directory and a separate new local `out`. For a revision include `revise_from` with the preceding issue or its verified package. Supported inputs are native shared-air issues on named IFC floors and native ducted split issues with service and simulation records. Use the complete working directory for a conditional glazing amendment or legacy case without native verification.

The package rechecks the saved issue, including model identity, physical review receipts and the source, export and plotted reference of each sheet. It retains the one issued Air.rvt, the formal Drawing.dwg and Drawing.pdf in each named sheet directory, Performance.pdf and the evidence needed to replay the job. It excludes scratch copies, working families, author programs and host journals. The external source model stays with the project. Preserve the original job directory and authoring environment. The copy may contain private project information, installation paths, instrument data, simulation logs and weather data. Keep it inside the authorized project.

Use these commands in the installed environment. Save each returned `manifest_sha256` separately from the copy.

```powershell
$project = $env:BSA_PROJECT_ROOT
$bsa = ".\.bsa\venv\Scripts\bsa.exe"
$first = & $bsa coordination package-hvac "$project\building.ifc" "$project\issued" --out "$project\Initial" | ConvertFrom-Json
& $bsa coordination verify-hvac-package "$project\Initial" --manifest-sha256 $first.manifest_sha256
$changed = & $bsa coordination package-hvac "$project\building.ifc" "$project\revised" --revise-from "$project\Initial" --out "$project\Change" | ConvertFrom-Json
& $bsa coordination verify-hvac-package "$project\Change" --manifest-sha256 $changed.manifest_sha256
```

After copying, use `bsa_verify_hvac_package(package, manifest_sha256)` with the separate digest. Keep all new observations outside the bundle. Preserve the reported review items. Use `bsa_reopen_hvac` with the packaged Air.rvt and the list of formal DWGs. Use the original model and the packaged `inputs/brief.json` with `bsa_review_room_air` for ducted splits or `bsa_review_plant` for shared air. Inspect the plots. The copy check does not execute Autodesk, approve the design or replace an independent review.

On previously used KIT data, the two split packages each carried one RVT and four DWGs. The two shared packages each carried one RVT and three DWGs. Independent native reopen from these packages traced 94 terminal paths and 438 physical connection pairs. File checks compared 893 artifacts against the original issues. The split change retained holds for outdoor wind and cooling rating evidence. The combined office result covers the 17 selected offices only.

## Install designed HVAC connections

Call `bsa_connect_hvac(model, intent, out)` on a local standalone RVT with a source-bound connection design. Read the [joint contract and development evidence](HVAC_JOINTS.md) before allowing an offset. Use `bsa_reopen_hvac` alone for independent inspection. The authoring command changes a fresh project copy and withholds `Connected.rvt` on any failed request. Successful joint checks cover the specified connections only.

## Reconcile terminal airflow

In a new working copy, both regular and staged reconciliation fill missing marks on verified duct transitions. Run [the read-only inspection](#reopen-a-standalone-hvac-submission) first to see the proposed names. See [duct fitting identification](HVAC_JOINTS.md#recover-missing-duct-transition-marks) for the limits and evidence.

Use `bsa_reconcile_airflow(model, duties, out)` on a trusted standalone RVT and a complete project JSON schedule. This is a design operation. Use `bsa_reopen_hvac` alone when judging an unchanged submission. Inspect `assigned_flow_m3h`, `flow_configuration` and native `flow_m3h` independently. A calculated terminal connected to calculated equipment can have a positive assignment and zero actual model flow.

```powershell
$root = $env:BSA_PROJECT_ROOT
$hosts = (Get-Content .\.bsa\setup-result.json -Raw | ConvertFrom-Json).floor_hosts
& .\.bsa\venv\Scripts\bsa.exe coordination reconcile-airflow "$root\design\Air.rvt" "$root\design\Duties.json" --out "$root\working" --revit $hosts.revit --runner $hosts.runner
```

The following synthetic example assumes balanced ventilation with one intake and one discharge. Replace the digest with the exact input RVT SHA-256, identify the independent source in `basis` and include every terminal. Omit `sum_of` for fixed design duties.

```json
{
  "schema": "bsa.air-duties/1",
  "model_sha256": "<input RVT SHA-256>",
  "basis": "Development brief, balanced ventilation for room A",
  "terminals": [
    {"mark":"S1", "equipment":"A1", "service":"supply", "flow_lps":30},
    {"mark":"E1", "equipment":"A1", "service":"extract", "sum_of":["S1"]},
    {"mark":"I1", "equipment":"A1", "service":"intake", "sum_of":["S1"]},
    {"mark":"X1", "equipment":"A1", "service":"discharge", "sum_of":["E1"]}
  ]
}
```

| Service | Native classification | Terminal direction | Optional source on the same equipment |
|---|---|---|---|
| supply | SupplyAir | In | Fixed L/s |
| return | ReturnAir | Out | Supply marks |
| extract | ExhaustAir | Out | Supply marks |
| intake | OtherAir | Out | Supply marks |
| discharge | ExhaustAir | In | Extract marks |

Declare tracking only where specified. Check `resolved.json` for derived duties and equipment totals. Two-sided schedules with unequal inlet and outlet volumes stop before a native edit. A one-sided boundary remains unverified. Volume agreement alone cannot prove zone balance, density corrections or safe exhaust separation.

For a subsequent design revision, the optional top-level `design_comments` array lists the marks whose Revit instance comments explicitly describe the design airflow. Include only confirmed design fields. One positive existing flow in L/s or m³/h must match the old model at its displayed precision. The operation retains the original unit, precision and other text. Ambiguous fields and recognised measurement or rating labels stop the edit. Inspect `comments.json` for old and new values and remaining review items. Other calculations in a comment may need revision.

The native reader evaluates mechanical flows before reading itemized schedules. It uses visible Mark, Flow and Comments field IDs. Compare `air_tables` in both captures and `schedules` in the result. Review grouped tables, missing rows, custom units and additional notes separately. The default plant and room-air authors include terminal and duct schedules and require the design flow, reopened parameter and displayed value to agree before CAD issue.

The command supports unlinked trees with a unique calculated equipment port per system, matching round or rectangular joints and editable single-port terminal families. It rejects incomplete scope, grouped, pinned or shared families and foreign parameter controls. It follows reciprocal joints before editing, creates or reuses instance bindings in an isolated working file, then opens a separate copy in another Revit process. It verifies native port directions, duct parameters, directed paths, sizes, duties and captured geometry. The agreement tolerance is 0.1 m³/h, a model comparison tolerance only.

Read `reconcile.json`, both native captures and `air-duties.json`. Only a reconciled run promotes `Air.rvt`. A review hold returns CLI exit 2. Keep the previous model as rollback. Never issue files under `work`. Bind subsequent revisions to the new RVT hash. Changes to terminal duties require fresh sizing, performance checks, schedule and drawing review. Neither field performance nor delivery is approved here.

For balanced four-port units, include a [pressure basis](VENTILATION_REPLAY.md) to screen the design before editing and recalculate on reopened ducts. Add `--autocad $hosts.autocad` for the editable M-610 register. The MCP server uses its configured AutoCAD path. Review `pressure-plan.json`, `pressure.json`, `Performance.pdf` and the AutoCAD plots alongside the model.

For independent gravity drains, add [condensate sizing inputs](VENTILATION_REPLAY.md#condensate-at-air-equipment) to the same schedule. Verify the equipment sizing table, physical port flows, M-710 and the drainage pages. Report unavailable system totals and missing loads separately.

For a combined revision pass the optional joint `intent` to the same tool or use `--intent path`. Bind both inputs to the starting RVT. All requested connections must pass the independent recheck before the normal edit. During design only, [stage presets](HVAC_JOINTS.md#recover-air-controls-during-design) with `stage_presets=True` to study incomplete systems, report unresolved branches and verify a native terminal schedule. This mode always withholds issue.

## Reopen a standalone HVAC submission

For rectangular ducts inspect `model.rectangular_joint_profiles` and `physical-paths.json`. The reader keeps the two Revit port references and compares their dimensions along the observed axes in the same coordinate frame. A quarter turn with transposed width and height can describe the same opening. The `rectangular_joints.transposed` records identify both ports, their original sizes and the directions used. A different opening or roll interrupts air path verification. Missing or invalid axes put the joint on hold. The physical pair count includes all reciprocal references, including those with a section fault. Inspect the fitting body, clearances and fabrication details separately.

Use `bsa_reopen_hvac` with project paths `model`, `out` and an optional ordered list `drawings`. Configure Revit, the pinned runner and AutoCAD Core Console at server start. Use a new destination for every capture. For a trusted standalone RVT saved in the installed version, the tool opens a private copy and closes it without saving. It records all supported air and piping elements, including unmarked equipment, and collects ports independently of the author's element list. Each supplied DWG is opened on a separate copy in AutoCAD. Compare the file digests with the locked submission.

### Visible airflow

Open `airflow-cells.json` beside `services.json` after `bsa coordination reopen-hvac` or `bsa_reopen_hvac`. Compare its capture digest and the file digest in `reopen.json`. The inspection covers air terminals and rigid and flexible ducts. Find each duty by role, mark and Revit element ID. Follow the schedule ID and body row index back to each affected cell. Check `faults` for zero or conflicting quantities and `pending` for unavailable, repeated or unidentifiable rows. A deliberate zero on retained equipment needs a project scope decision.

The issue and change checks compare both printed quantities with the raw parameter. Two identical stale displays can fail together. Schedule format overrides can legitimately use a different unit and rounding increment. Unitless cells need a captured format. For older captures with explicit units, the decimal places determine the rounding interval. The check covers native flow fields. Check equipment duties, text notes, unscheduled elements, the room requirements and field measurements separately.

Example from PowerShell with the installed CLI and a selected project root

```powershell
$root = $env:BSA_PROJECT_ROOT
$hosts = (Get-Content .\.bsa\setup-result.json -Raw | ConvertFrom-Json).floor_hosts
& .\.bsa\venv\Scripts\bsa.exe coordination reopen-hvac "$root\issued\Air.rvt" --out "$root\inspection" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad --dwg "$root\issued\M-101\Drawing.dwg" --dwg "$root\issued\M-501\Drawing.dwg"
```

`services.json` uses shared coordinates in metres, sizes in millimetres and native design flows in m³/h. On a family connector compare the assigned direction with the intended service. The instantaneous direction can vary with the system, even when the assignment is bidirectional. Unavailable assignments remain null. Check drainage by both slope and connector direction. Repeat for all issued sheets, up to 32 per capture.

Use `physical-paths.json` to follow an air terminal to the first connected equipment port. Check design flow at both sides of each joint, at branches and at the equipment. A connected terminal may still have zero native duty. Compare its ID, mark and connector reading to the required duty and the drawing schedule.

The `condensate` section traces explicit service names such as `SS Condensate`, `Gravity Condensate`, `CD Gravity condensate`, `Condensate Drain` and `冷凝水`, optionally followed by a number. Compare `named_ports` and `untraced_ports` with the expected scope. A bare abbreviation such as `CD 54` needs confirmation even on a sanitary system. Its ports appear separately in `ambiguous_ports` and the pending candidates. Warning leads for those systems carry `ambiguous_service`. Other names require separate review.

The trace starts at a mechanical equipment outlet and follows straight pipes and two-port fittings to a receiving equipment or plumbing fixture inlet. Branches, unknown passages and missing directions require investigation. Inspect the local `gradient` on every piece. It is vertical drop divided by horizontal run. A vertical piece has a null gradient and must descend. The 1% threshold comes from the BSA split design study. Check project requirements separately.

Trace counts include paths with faults. Check `faults`, `pending` and `warning_leads` even with a positive `net_drop_m`. Each zero-based `warning_index` refers to `warnings.json`. A system-name match is a lead only. Fitting chords cannot establish the internal invert. Confirm receiver suitability, hydraulic capacity, pumps and downstream connections separately.

Use `service-intersections.json` to locate straight duct and pipe overlaps. Check `capture_sha256` against services.json. Each finding gives the two native IDs, available marks and a point in shared coordinates inside both finite nominal sections. The inset is the distance from that point to the nearer surface or end in the two test profiles. It does not specify a rerouting distance. Review skipped runs individually. The test uses the nominal pipe size and the circle inscribed in a rectangular duct. It can miss corner contacts, insulation, fittings and required working space. Zero findings cannot certify clearance.

Read `reopen.json` together with the detailed observations and CAD exports. Linked contents, field performance, operational readiness, plot approval and engineering compliance remain outside this inventory. Unpinned elements alone cannot prove a successful edit. See the [physical review procedure](../../benchmarks/independent-hvac/README.md#independent-host-readback).

For room groups on a named IFC floor see [shared air](SHARED_AIR.md).
It covers common air units, outdoor and return balance, annual controls, native
issue and read-only review of the retained design decisions.
After delivery, use `bsa_check_shared_measurements` or
`bsa coordination check-shared-measurements` with the sealed package and
its separate manifest digest to export the [station map](SHARED_AIR.md#shared-air-measurement-plan)
and review synchronized readings outside the package.

For a complete storey already open in Revit, call `bsa_read_revit_storey` with the active
project copy, its process ID, the exact level and the architectural document title for
linked rooms. The signed local bridge traverses every result page. The tool checks
the document path and query coverage, records native member IDs, and keeps room and
MEP space counts separate. Call `bsa_draw_revit_storey_schedule` with the returned
inventory, the same saved RVT and a new output directory. Native sheet mode requires
the host's configured AutoCAD Core Console. It produces editable DWGs and PDFs and
checks the reopened schedule text against the native body or neck section. Equivalent
CLI operations are `bsa coordination read-storey` and `bsa coordination storey-schedule`.

Call `bsa_compare_revit_storey_connections` or `bsa coordination storey-connections`
with two inventories to compare the floor's native connector references and their XYZ positions.
The result identifies both ends of each offset and reports references to elements outside the
selected floor. The default comparison tolerance is 0.1 mm. Use an independently acquired
post-reopen inventory and host evidence to establish persistence after a model edit.

The linked-floor workflow connects Revit room boundaries, MOOSAS recognition, native
ceiling-mounted supply diffusers, fan-powered VAVs and duct routing to a reopened dimensioned
DWG. Start with `bsa coordination floor-graph inventory` and `floor-plan`. Use the host's
manual Dynamo Run on the selected RVT for `floor-graph author` and a fresh `floor-graph inspect`
after Save, Close and Open. `floor-check` reconciles the original inventory, reciprocal physical
peers, host faces and issued flows. `floor-sheet` uses measured geometry to draw the plan,
schematics and schedules. The public teaching-floor brief specifies both room pairs and the
upstream interfaces. [Work order and reproducible inputs](../../benchmarks/floor-network)
and [native run measurements](../evidence/native-sales-floor.json).

`bsa coordination upstreams` and `bsa_list_drawing_references` report where each
implementation lives (`source_boundary`, `source_evidence`) and how BSA uses it
(`status`, `entry`, `evidence`). The inventory includes the per-repository counts
and the engineering functions proposed for inclusion in BSA. [Upstream inventory](../research/DRAWING_UPSTREAM_AUDIT.md)
The [paired native floor grades](../../benchmarks/floor-network) include the
actual reopened sheets and single-run comparative measurements.

For an outside HVAC placement proposal, supply `--placement-input binding.json`
to `floor-plan`. Use schema `bsa.floor-placement/1`, `coordinate_frame` set to
`revit_internal_origin`, the host and link SHA-256 values, the exchange floor name,
and relative `floor_export` and `placement` records containing `path` and `sha256`.
For each scheduled room set `vav` to its zero-based VAVUnits index and `supply`
to its ordered SupplyDiffusers indices. An external floor key is used to review
exchange coordinates. The signed source model and actual linked ceilings determine
the native hosts. The [public revision fixture](../../benchmarks/floor-network/placement_case.py)
uses the two real room outlines and moves the four proposed points east by 70 mm.
Revit retained all four displacements and all 20 reciprocal connections after
save, close and reopen. The regenerated 278-entity DWG carries the updated dimension
chains and schedules. [Executed handoff and selection records](../evidence/floor-placement-and-product.json)

`bsa coordination terminal-product` verifies native manufacturer PDFs against
explicit diffuser marks and selection duties and produces an editable catalogue
schedule. Use the separate [K-Select input and output contract](../air/KSELECT_MCP_REUSE.md).

`bsa coordination list` shows each task's CLI, MCP tool, input files and output. `bsa coordination providers` discovers the 17 installed provider adapters from the Python package and checks their identities against BSA's existing registry. The MCP equivalents are `bsa_list_coordination_tools` and `bsa_list_coordination_providers`. Results carry source identities and can be passed to the next operation.

| Engineering task | Formal entry and upstream | Observed issue or drawing |
| --- | --- | --- |
| Wall penetration and setting out | `bsa ifc-openings run`, `verify`, `sections`, `ids`. IfcOpenShell, Manifold3D, web-ifc, IfcTester, textalloc and ezdxf | On the buildingSMART wall/window, a separately issued 160 mm pipe at 20 mm per-side clearance produced a 200 mm opening. Three independent sections and seven information requirements passed. The saved DWG reopened, with the original window and new mark legible on the plot. |
| Rectangular-to-round fittings | `bsa coordination fitting run` and `verify`. Pinned isolated CadQuery/OCP, ezdxf and optional AutoCAD | T-01's hollow STEP was reopened and sectioned. The inlet measured 460 × 290 mm and outlet Ø315 mm. The native detail carries internal and external sections, an editable inlet dimension and a 55 + 380 + 65 mm axial chain. |
| Room outlines and terminal airflow | `bsa coordination rooms` for a source-bound MOOSAS GEO/IFC request. `bsa workflow` composes recognition, room area, calculation, allocation and the terminal drawing | A 14 m², 3 m high concave room retained its outline and terminal identity. The reopened HV-01 sheet shows R1-T1 and 179.2 / 71.7 L/s. Its editable project, title, scale, unit and issue status agree with the 1:50 plot. The 100 mm reference measured 99.99 mm. The lighting check passed and the project design review remains open. |
| Electrical CAD overlay | `bsa workflow`, `base_overlay`. Existing CAD source reader and ezdxf with optional AutoCAD | The issued L-shaped base, original symbol and text were retained. Three fixtures and marks were added on separate layers. The six-metre reference measured 119.97 mm at 1:50. |
| Independent DWG inventory | `bsa dwg-readback` and `bsa_read_dwg_inventory`. Locked ACadSharp worker | On the final fitting sheet ACadSharp matched all 22 DXF handles, compared geometry for 17 entities and matched five dimension identities. AutoCAD separately reopened and plotted the dimensions. |
| Systems, sheet packing and annotation | `bsa drawing run` / `inspect` for `drawing-graph`, `drawing-layout`, `drawing-labels`. Graphviz, rectpack and textalloc | Three separate editable native sheets were reopened. The graph preserves the source-to-load edge, the packed sheet shows plan, detail and system views, and the label sheet keeps SD-01, SD-02 and SD-03 distinct. |
| IFC metadata and pipe elevation | `bsa workflow` with `ifc_metadata`, inventory, projection and native drawing | Official isolated IfcMCP revised the property set. Both inventories passed. The X/Z riser drawing identifies RISE-LOW and RISE-HIGH, each with 32 mm ID, 40 mm OD and 2.5 m measured length. |
| Locating IFC coordination defects | `bsa ifc-port-bcf` and `ifc-port-bcf-verify`. IfcOpenShell BCF 3 | A controlled saved IFC with displaced connections produced two issues. The reopened BCF retained the affected components and viewpoint, and the IFC review continued to report the failed connections. |
| Native Revit air terminals | `bsa revit-prepare-hvac-placement`, then `bsa coordination revit-terminal connect` and `verify`. HVAC-AI-Autoconnec interchange, Shapely and signed Horizun 4.0.1 | On a standalone Autodesk Snowdon Towers HVAC copy, one supply terminal and its 1,200 mm rectangular duct retained matching 406.4 × 101.6 mm cross sections and reciprocal connector references after native save, close and reopen. |
| Professional analyses | `bsa coordination module` runs any registered provider and verifies its saved result. `bsa hydro-cold-water` also has a direct MCP entry | All 17 providers executed through the shared CLI using source-bound controls. These cover design inputs, electrical and lighting power, airflow allocation and friction, EPANET hydraulics, regulatory checks, IFC authoring and spatial exchange. The room case shows a calculated duty on a native sheet. The residential fixture case yielded 0.30 L/s and a 750 L selected tank on its declared basis. |

The [reopened delivery record](../evidence/coordination-tools.json) contains measured values, artifact hashes and review scope. The [historical reuse survey](../REUSE_SURVEY.md) records prior tools, trials and host limitations. [Wall benchmark](../../benchmarks/ifc-openings/README.md) · [Fitting benchmark](../../benchmarks/fitting-detail/README.md)

## Installed report drawings

The source ZIP and wheel contain the engineering modules used by these commands. Setup provisions their pinned Python dependencies. Native DWG save, reopen and plotting use the installed AutoCAD Core Console supplied with `--autocad`.

| Task | Normal entry | Result |
| --- | --- | --- |
| Diffuser selection | `bsa coordination terminal-product selection.json --out issue` | A4 HV-02, seven identity/duty checks, an editable indexed table and on-sheet report references. The `issue` field in `product-schedule.json` gives the DXF path relative to the output directory and the 1:1 plot window. |
| Fan catalogue | `bsa coordination fan-curves tcf-m300.pdf --out issue` | HV-03, six editable log-scale polylines, native source paths and CSV |
| Lighting room summary | `bsa coordination lighting-sheet report.pdf --pages 254 255 --header "exact room and light scene" --out issue` | EL-01, named surfaces, reported values, physical pages and source hash. Select the actual pages of the supplied report. |
| Bound duct schedule | `bsa autocad-sheet run --help` | Recalculated TEXT cells, independent replay, source-preserving flow arrows and optional native A1 plot |

The corresponding report MCP tools are `bsa_verify_terminal_product`, `bsa_draw_fan_curves` and `bsa_draw_lighting_results`. Use a fresh output folder for each issue. The two-page lighting reader works on English room summaries. It reads recorded results. The fan chart covers the pinned catalogue and speeds. A project duty and manufacturer tolerances are separate inputs.

## Run a project task

Run the Windows HVAC Setup profile to install the pinned CadQuery worker, IFC libraries and web-ifc/Node reader. The two CLI and MCP operations locate these engines automatically. An alternate preconfigured installation can still select the host paths explicitly. Use `BSA_PROJECT_ROOT` to identify the project directory.


```powershell
bsa coordination fitting run benchmarks/fitting-detail/source.json --out runs/fitting-issue
bsa coordination fitting verify benchmarks/fitting-detail/source.json --out runs/fitting-issue
bsa coordination rooms examples/moosas-transform/l-shaped-room.request.json --out runs/room-issue
bsa coordination module examples/modular/water-graph.json --provider wntr.epanet-steady --out runs/water-issue
bsa ifc-openings sections source.ifc requests.csv --out issued-openings --tolerance-mm 0.5
```

Add `--autocad <accoreconsole.exe>` to fitting creation for DWG and fixed-scale PDF. At MCP server startup, the host may configure `--cadquery-python`, `--web-ifc-runtime`, `--moosas-upstream`, `--moosas-deps`, `--module-sources` and `--horizun`. The connected client supplies project paths. After modifying a running server's code or configuration, its next startup loads the new tools.

For an end-to-end room example, use `examples/moosas-transform/build_workflow.py --help` with the issued room, terminal allocation, drawing and native settings. The [HV-01 drawing settings](../../examples/moosas-transform/terminal-sheet-title.json) supply its title block. The native adapter compares its stated scale with the plot settings and measures a known line on the PDF. Source-pinned regulation checks require the matching published source. The other replayable sheet inputs are `examples/base-overlay/plan.json`, `examples/drawing-graph.json`, `examples/drawing-layout.json`, `examples/drawing-labels.json` and `examples/ifcmcp-drawing-plan.json`.

```powershell
python examples/moosas-transform/build_workflow.py --out runs/hv01-input --sources C:/host/regulatory-sources --air-balance --terminal-allocation --drawing-settings examples/moosas-transform/terminal-sheet-title.json --native-settings examples/moosas-transform/terminal-native-sheet.json
bsa workflow runs/hv01-input/plan.json --out runs/hv01 --autocad "C:/Program Files/Autodesk/AutoCAD 2027/accoreconsole.exe"
```

## Revit model and connection

Use a standalone Revit 2027 working copy, an explicitly mapped family, the reviewed points file and a project duct route. The native connection scope is one supply or return terminal with a single round or rectangular HVAC port and one straight duct. The duct type, system type, length and direction come from the route JSON. An explicit unit vector uses internal-origin XYZ. `from_placement_to_connector` continues the direction from the insertion point to the measured port. The type and level are rehearsed inside a rolled-back transaction before authoring. The bridge is the installed signed binary pinned to commit `f0384484ea994c93e16dddf9e023dc18b76cbc67`.

The [four Snowdon test inputs](../../examples/revit-terminal) specify the synthetic floor, proposed point, family mapping and duct route. Copy Autodesk's locally licensed `Snowdon Towers Sample HVAC.rvt` into a fresh project workspace as `working.rvt`. The mapping expects source SHA-256 `3368fdbbe667c7a69255ccd7e5b638a98111857fc2ae600ff14649036d34e304`. Open that copy in native Revit and use the input files below. For another model, issue its own floor, types, level and route against its original hash.

```powershell
bsa revit-prepare-hvac-placement floor.json points.json --model working.rvt --mapping mapping.json --tolerance-m 0.0005 --out placement.json
bsa coordination revit-terminal connect placement.json duct-route.json working.rvt --out native-issue --horizun C:/host/horizun-mcp.exe
bsa coordination revit-terminal verify placement.json duct-route.json working.rvt --out native-issue --horizun C:/host/horizun-mcp.exe --saved-model reopened-copy.rvt
```

`connect` records the created element IDs and uses idempotency keys for resumable native transactions. It checks the active document before each write and verifies both directions of the physical connector relationship and the free end. Save with Revit's native Save or Save As. To check persistence, close the saved model and reopen the issued RVT or a byte-identical read-only copy, then use `verify` against that active model. The sample trial used Revit's normal Save As and Open and retained the host's `safe_write` bridge profile. Host journal and live captures stay in local runs. The sample's five unloaded links, synthetic floor rectangle, short open stub and outstanding full-system coordination are explicit. Hosted family placement, automatically routing multiple terminals to a VAV, fabrication and statutory approval require additional project evidence.

## Native supply-air design review

Use `bsa_capture_air_design` and `bsa_review_air_design` for named room and
terminal duties, physical paths, vertical service space and comparisons of
length, fittings and model-calculated pressure. The [project contract and
replay commands](../../.agents/skills/mep-delivery-check/references/air-design.md)
describe the scope and the decisions returned for missing evidence.
