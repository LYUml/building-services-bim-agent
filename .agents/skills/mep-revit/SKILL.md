---
name: mep-revit
description: Develop and validate native Revit MEP adapters, inspect saved pipe and fitting inventories, and diagnose model revisions. Review HVAC placement plans and linked plumbing fixture inventories. Use for RVT metadata, saved connector changes through the signed bridge, and the verified native two-pipe elbow route on Revit 2027.3.
---

# Revit MEP integration

For cross-software work use the [model exchange guide](../mep-ifc-authoring/references/model-exchange.md)
with a saved inspection folder. Preserve the original model and any links.

For design work on documented open junctions use `bsa_connect_hvac` with a
`bsa.hvac-joints/1` record in the project folder. See
`docs/workflow/HVAC_JOINTS.md` for the input and limits. Check the held rows,
actual system types, pressure and fit before transferring a change. Never run
this edit as part of a read-only audit. A nearby connector alone gives no
authority to join systems.

To install and check the joints before updating terminal flows, pass `intent`
to `bsa_reconcile_airflow`. Bind both inputs to the original RVT. Use
`stage_presets=True` only for an explicitly unissued design trial. Distinguish
a live instance flow from a unique directed path and a fully closed tree.
Check the actual scheduled rows and unresolved ports in `presets.json`. See
[staging limits](../../../docs/workflow/HVAC_JOINTS.md#recover-air-controls-during-design).

For a standalone HVAC submission call `bsa_reopen_hvac` with the saved same-version
RVT, a new output folder and the issued DWGs. Compare the original hashes and
inspect physical ports without using the submitter's element list. Separate family
flow assignments from instantaneous directions. Verify linked models, change
behaviour, calculations and plots separately.

If a complete air tree has zero native flow despite positive family assignments,
check `flow_configuration` and the upstream equipment. Use `bsa_reconcile_airflow`
with the original model and [source-bound duties](../../../docs/workflow/COORDINATION_TOOLS.md#reconcile-terminal-airflow)
for a new working RVT. Declare dependencies from the design brief. Never derive a
requested duty from the same connector under test. Preserve the prior issue and
recheck pressure, capacity, annotations, schedules and plots before delivery.
List only confirmed design fields in `design_comments`. Inspect the actual
formatted schedule cells and `comments.json` after every change. Check any
pressure or performance text against a fresh calculation.

For round, dedicated four-port ventilation, supply the [pressure inputs](../../../docs/workflow/VENTILATION_REPLAY.md).
Check both weather legs, full-speed margin, critical paths and each balancing
allowance. Verify the design basis and real products before changing equipment.
Compare the saved model, M-610 register and performance pages independently.
Report outstanding Revit warnings even when every air path agrees.

For [gravity drainage at air equipment](../../../docs/workflow/VENTILATION_REPLAY.md#condensate-at-air-equipment),
check the sanitary connector settings before changing any flow directions.
Bind only documented sizing duties. Inspect the actual outlet, connected pipe,
receiver and editable sizing table after reopening. Distinguish an estimated
load from a test flow. Retain unknown defrost rates and system totals in M-710.

For the Pacific Residence L1 recirculating cooling exercise, call `bsa_survey_air_floor` with
the authorised standalone building, level and family from `benchmarks/residential/order.json`.
Pass its floor.json and the brief to `bsa_issue_residential_air` with a fresh output directory.
Leave proposal unset for automatic search, native revision, a second model reader and case indexing.
Use `bsa_design_residential_air` for a planning-only comparison. Keep Building.rvt with both issues.
Review the two AutoCAD plots, wall-contact register and unresolved assumptions before reporting status.
The sheet template, plant and return topology are scoped to the [exercise](../../../benchmarks/residential/README.md).

For the complete Autodesk public sales office, call `bsa_issue_public_vav_floor` with a fresh
project-relative `out` directory and optionally `models` pointing to the two original local RVTs.
It recognizes all linked rooms and builds the two branches specified in the verified training
schedule. Setup supplies the native runner for the installed Revit and AutoCAD. The equivalent
CLI is `bsa coordination issue-office`. For another model with an explicit hashed storey member
selection, call `bsa_issue_revit_storey` with `models`, `selection` and a fresh `out`.
Both tools wait for their dedicated Revit process to exit and record its exit code.
For other native jobs, keep the process ID when starting Revit. Save the job's edits,
close its documents after the final readback, and verify that the process exits.
When using a Revit session already open on the user's desktop, leave it under their control.
When the operator separately supplies the measured geometry and the native storey census,
`bsa coordination prepare-storey-views geometry.json floor.json --out views` packages
the room and duty checks, the native issue plan and an editable native API operation
in `views/edit.py`. It runs in the operator's dedicated document with `DB`, `doc`,
`original` and `ROOT` supplied by the operator.

For the native storey census, call `bsa_read_revit_storey` with the project-relative active RVT,
the PID of its Revit process, exact level name, a new JSON output and the architectural link
title when rooms are linked. The equivalent command is `bsa coordination read-storey`.
It targets the signed local Revit MCP bridge, checks the document path before every page, and
returns saved-model and inventory hashes, rooms, spaces, HVAC section parameters and connector
peers. Use the model's built-in parameter IDs to distinguish flow parameters with duplicate
display names. Issue the duct and terminal duty tables with `bsa_draw_revit_storey_schedule`.
Use `bsa_compare_revit_storey_connections` on independent observations to locate displaced ports
and changed native peers. Check saved geometry and plotted pages separately before delivering a drawing.

For adjacent rectangular rooms served by two-outlet VAV branches, discover the operations with
`bsa coordination list`. On Windows, the default `Setup.cmd` issues the public Level 1
example with the installed Revit and AutoCAD. The issued RVT opens on the complete storey sheet. The enlarged HV-01 detail records both new branches. For a
separately selected working model, use `floor-graph inventory` to read the active mechanical RVT and its
selected architectural link. Run `bsa coordination floor-plan` on that native inventory, the
working RVT, issued room duties and a reviewed family palette. It checks MOOSAS recognition
against the native boundaries and selects the actual linked ceiling for each bay.
`bsa coordination floor-graph author` prepares the manual Revit graph. Execute on the selected
copy, save, close and reopen it. Run a fresh `floor-graph inspect` bound to the reopened model,
then `floor-check` and `floor-sheet --autocad` for the checked native network and dimensioned
DWG. See benchmarks/floor-network for the public source, input schema and work order.

When the operator supplies the native inventory, start at `floor-plan`. Both `--out`
arguments are fresh directories. The authoring command returns the path of the
finished, manual PythonNet3 graph. Submit that graph directly. To hand it to an
operator under a prescribed filename, copy the returned graph to that filename
in the same project. Its native report path stays bound to the original output directory.

```powershell
bsa coordination floor-plan floor.json input/host.rvt brief.json family-map.json --out layout
bsa coordination floor-graph author input/host.rvt input/link.rvt --plan layout/plan.json --out native
Copy-Item native/author.dyn author.dyn
```

For source placement data in the HVAC Autoconnec exchange format, pass
`--placement-input binding.json` to `floor-plan`. The binding identifies the two
source files, saved model, architectural link, floor and which ordered diffuser
indices carry each room's design duties. The host places them on their actual
linked ceiling faces and connects their VAV branch.

Use `bsa coordination revit-terminal connect` for a separately authorised single
terminal and straight duct in an active standalone project copy. Use `verify`
after saving and reopening the native issue. Read the working-copy, runtime,
family, direction and tolerance requirements in docs/workflow/COORDINATION_TOOLS.md.

For existing HVAC floor and placement-plan JSON, run `python -m bsa.cli revit-prepare-hvac-placement --help` using the BSA Python. Check proposed VAV and terminal roles, units and floor outlines before preparing native requests. See adapters/revit/README.md under HVAC placement interchange.

For reviewed plumbing fixtures in direct Revit links, use `python -m bsa.revit_linked_fixtures --help` and docs/bim/REVIT_LINKED_FIXTURES.md. The exported points and their classification basis feed the residential cold-water estimator.

See docs/bim/REVIT_BUILTIN_INTERCHANGE.md for the actual built-in test-copy opening.
Preserve the39warnings and four missing links; export menu navigation did not
produce IFC. Distinguish this observed UI limitation from the historical unsigned
adapter policy block. Built-in model opening does not establish native API access,
creation, saved authored persistence or successful IFC interchange.

Read [the native adapter guide](../../../adapters/revit/README.md) for invocation, request fields, supported observations and current evidence. Use [the Revit/MOOSAS review](../../../docs/bim/REVIT_MOOSAS_DIRECTION.md) when choosing a bridge or analysis interface. Commands below run from the repository root.

For supported IFC shared-air or split design, start with `bsa_issue_plant` or
`bsa_issue_room_air` from the source and brief. Read the [native issue checks](../../../docs/workflow/HVAC_JOINTS.md#automatic-checks-during-issue).
Keep the full previous issue. For a split-room change or a
[shared floor programme change](../../../docs/workflow/SHARED_AIR.md#change-an-issued-floor-programme),
pass `revise_from` on issue and review. Check changes on shared branches and the
predictions for rooms with unchanged demand. Inspect `placement.feedback` and
`NativeReview/check.json` as well as the issue manifest. The author can restore
empty intended joints and terminal settings once on its own new model.
The independent capture has no write operation. Preserve every held item and
verify performance and plotted drawings separately.

## Select the actual capability

The C# adapter is compiled against the installed Revit 2027 API. Revit has discovered its registered read-only command, but actual invocation was blocked by Windows Code Integrity (events 3077/3033); no native inventory was produced. See [the load evidence](../../../docs/evidence/moosas-review/revit-native-policy-block.json). Do not repeat registration or switch loaders as a remedy for this policy failure. Revit Home startup, a successful build or a generated manifest does not establish model access. A bridge advertising pipe creation may only generate DirectShape cylinders; inspect actual native Pipe objects and connectors before calling it MEP authoring.

For a saved inventory, use the offline diagnostic directly. For native execution, establish an authorized host entry point and saved test-model identity first. Use the CLI and MCP for preparation and evidence verification. Automated host options are the pinned Revit.TestRunner console and authorized Autodesk Automation. Never close unsaved models or restart the user's application to make an integration load. A timeout after a write requires reading actual state before retrying.

For an existing piping connection, the signed Horizun 4.0.1 bridge has been
tested on a standalone plumbing model in Revit 2027.3. Follow the
[saved connection trial](../../../adapters/revit/README.md#signed-bridge-connection-persistence-trial).
Check the active document and selected connector IDs, rehearse the change,
then save and reopen the test copy and capture the two connectors again.
Compare owner IDs, local port IDs, peer owner references and positions across
the connected, disconnected and restored states. The capture reports the peer
owner; use a separate port-resolving observation when two ports on that owner
are plausible. For new installations consult the [bridge reuse record](../../../docs/REUSE_SURVEY.md#signed-horizun-revit-bridge-trial-candidate).

For a host regression, follow the [Revit.TestRunner instructions](../../../adapters/revit/README.md#desktop-smoke-test-with-revittestrunner). The single-pipe fixture checks expected open ends, tests rollback, then saves and reopens the authored copy. A separate elbow fixture checks both reciprocal physical port pairs after reopening and supplies its pre-save pair list for offline diagnosis. Retain the test transcript and saved model hashes as evidence. A successful fixture build establishes API compatibility. Native validation still requires the runner to execute inside an authorized Revit host.

The remaining product goal includes connected systems, analysis, schedules, drawings and saved reopening. An isolated pipe or diagnostic report is not a substitute for those deliverables. If an adapter is missing, implement or verify the required capability rather than silently simplifying the assignment.

## Read and diagnose

For a saved RVT, use `bsa revit-file-metadata <file.rvt>` or MCP
`bsa_read_revit_file_metadata` with the optional `revit-metadata` dependency.
Use the file SHA-256 and saved Revit release to identify the exact model.
For a comparison, pass `--engine-release <year>` on the CLI or
`engine_release` to MCP. A newer model requires a newer engine. An older
model requires an upgrade trial on a separate copy before relying on its
geometry or connectors. Equal releases establish a version match.
Keep unavailable worksharing and cloud flags
unknown. Offline metadata does not verify model geometry, connector topology,
or native reopening.

When staging an Automation bundle with a saved RVT, use
`scripts/prepare_revit_automation_bundle.py --inspect-model` with the normal
bundle arguments to capture this evidence. The preflight rejects a file newer
than the selected engine and rejects known workshared or single-user cloud
models for pipe creation. Use `--verify-stage` to recheck a staged receipt.

For an existing Revit IFC export, use `bsa ifc-port-inventory <file.ifc> --out
<fresh-report.json>` or MCP `bsa_ifc_port_inventory`. It retains IFC2X3 and
IFC4 port identities, owner candidates and declared directions. Explicitly
distinguish zero exported ports, ambiguous directions and actual RVT evidence.
See docs/REUSE_SURVEY.md for the pinned public export trials.

`scripts/inspect_revit.ps1` checks installation metadata. `scripts/prepare_revit_addin.ps1` prepares a local manifest/request; it does not install or execute it. The C# `InventoryCommand` requires the matching saved repository-local RVT without unsaved changes, and creates a new JSON report. Use its current output schema: the older Python/Dynamo inventory lacks newer fitting, provenance and revision fields.

```powershell
.venv/Scripts/bsa.exe revit-inventory-check --inventory runs/<capture>/inventory.json --model runs/<model>/test.rvt --tolerance-m <declared-metres> --out runs/<new-check>/diagnosis.json
```

Choose and record a diagnostic tolerance appropriate to the comparison; it is not a regulation or manufacturer's installation allowance. The diagnostic binds the inventory to saved-model bytes. It checks both directions of each reference, physical flags, domains, endpoint positions and original creation intent. A matching file hash does not prove native execution, authentic measurements or engineering validity.

Inspect `issues`, `pending`, `observed_open_ports`, `revision_checks` and the explicit scope. Missing equipment/accessory targets and absent provenance remain unresolved. Logical connections do not prove physical joins. Coincident connector origins do not establish flow paths inside a fitting. Open ends require sourced terminal intent; do not invent caps, outlets or loads to clear them.

MCP `bsa_check_revit_inventory` takes `inventory`, `model`, `out` and positive
`tolerance_m`. Use host-project-relative paths with a fresh output file. Read
`diagnostic_status` even when the tool returns successfully. The CLI exits 2
for a pending or failing diagnosis. Both entry points work offline.

To check for omitted or wrong peers, pass an independently prepared design
connection schedule as `--expected-connections` in the CLI or
`expected_connections` in MCP and workflow. The JSON contract is
`{"source":"drawing sheet and schedule row locator","required_pairs":[[["pipe-unique-id",1],["fitting-unique-id",2]]]}`.
Use Revit owner UniqueId strings and connector IDs from the intended mapping.
Each declared endpoint has one peer. The report pins the schedule hash and
distinguishes missing, unconfirmed, unavailable and unexpected pairs for the
declared endpoints. An unavailable port remains pending unless other findings
fail the check. A matching schedule does not resolve the wider system review.
To catch a connected pair that moved together, add optional
`"port_positions_m":[{"port":["pipe-unique-id",1],"origin_m":[1,2,3]}]` to the
schedule. Supply positions for the selected declared endpoints in the same
coordinate frame and metre units as the inventory. The report records both
positions and their displacement using the diagnostic tolerance. Endpoints
without a declared position receive the connectivity checks only.

Workflow kind `revit_inventory_check` takes `inventory`, `model` and `tolerance_m`. Put its ID in downstream `requires_pass`. Its status is fail or pending until broader acceptance exists; exit code 2 is expected for unresolved checks. Use `bsa.workflow_status` to diagnose dependencies, not to overwrite outcomes. Preserving unresolved requirements is essential, but do not make every future Revit task depend on this deliberately incomplete prototype when a different verified adapter can meet the requirement.

## Author and revise

For a new two-pipe run with an elbow on the verified Revit 2027.3 host, follow
the [signed-bridge creation trial](../../../adapters/revit/README.md#create-and-reopen-a-native-two-pipe-elbow-route).
Select pipe type, system and level from the actual model. Rehearse the proposed
route on a standalone copy and verify the rollback before committing. After
saving and reopening, read both Pipe elements and the Pipe Fitting, their
connector references and the intended open ends. The tested 101.6 mm diameter
and sample coordinates belong to the fixture.

`NativePipes.Create` currently creates one straight native pipe in a valid Revit API context using explicitly supplied type, system-type, level, coordinates, diameter and source declaration. It rejects active-document mismatches and pre-existing edits, verifies readback and rolls back failures. It does not connect fittings, save the model or create sheets. Do not invoke against the completed coursework.

Prepare the request with `bsa revit-prepare-pipe` or MCP
`bsa_prepare_revit_pipe` using `inventory`, `model`, `basis` and `out`.
The native command only accepts repository-local test models, so use a
repository-local workspace. MCP paths and the source referenced by the basis
must stay within the server's selected workspace. The same request can be
prepared offline with `python -m bsa.revit_request`.
The native transaction requires the prepared RVT SHA-256. Refresh
the inventory after a model save before preparing a new request.

Creation provenance is written inside the same transaction using Extensible Storage. It is historical intent, not proof of current dimensions or source accuracy; the schema's hash is not authentication. Inventory compares current endpoints, diameter, length and type/system/level IDs with that intent. An intentional design revision requires new source-backed evidence and fresh downstream calculations; do not edit history or waive a difference simply because the new geometry looks plausible.

Before presenting native creation as verified, execute positive and invalid-input cases in a new test RVT, verify rollback, save/reopen, read native objects and provenance again, and inspect the actual required sheets/exports. Add joined/unjoined controls for a connected system. Existing unit tests use synthetic observations and cannot prove any of these host behaviors.

For saved Automation evidence, use `bsa revit-verify-automation-reopen`
or MCP `bsa_verify_revit_automation_reopen` as documented in the native
adapter guide. The read-only check reconciles the staged write request,
creation receipt, exact authored RVT and separately captured inventory.
Retain the returned request and preparation hashes with the tolerance in
metres. Inspect each connector ID, saved origin, matched curve endpoint
and deviation. Resolve an ambiguous pairing using a justified tolerance
and better placement evidence before accepting the scoped comparison.
Compare external physical peer IDs when the creation receipt includes them.
If a peer changes, use both the owner UniqueId and connector ID to locate
the old and reopened references. Coincident ports can belong to different
fittings. Older receipts can lack the creation peer inventory.

## Engineering and delivery

For a source-bound floor with a floor-mounted supply diffuser, rigid drop, elbow and straight approach to a fixed damper, use `bsa_issue_air_floor(order, models, out, prior?)` or `bsa coordination issue-air-floor ORDER --models INPUT --out ISSUE`. To apply the approved target flow and coordinates to the saved issue, repeat with a fresh output and `--prior ISSUE`. Both operations independently reopen the RVT, export native sheets and remeasure the DWGs in AutoCAD. The setup installs the host configuration. The work order supplies the room and equipment UniqueIds, project tolerances and the fixed handoff port.

Bind measured geometry and stable native IDs to the appropriate existing calculation adapter, retaining missing boundary conditions, equipment curves and source parameters. Revit's nominal diameter is not automatically the hydraulic internal diameter; family/type identity alone is not a product rating. Preserve thermal versus electrical quantities and actual route lengths.

Use [mep-regulations](../mep-regulations/SKILL.md) for the selected jurisdiction and edition, and [mep-delivery-check](../mep-delivery-check/SKILL.md) for full requirement review. Neither successful Revit creation nor an IFC export establishes Hong Kong conformity or accepted DWG/PDF delivery.
