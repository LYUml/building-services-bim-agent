---
name: mep-revit
description: Develop and validate native Revit MEP adapters, inspect saved pipe and fitting inventories, and diagnose model revisions. Use for RVT-specific workflows; native creation and saved reopening are still awaiting host verification.
---

# Revit MEP integration

See docs/bim/REVIT_BUILTIN_INTERCHANGE.md for the actual built-in test-copy opening.
Preserve the39warnings and four missing links; export menu navigation did not
produce IFC. Distinguish this observed UI limitation from the historical unsigned
adapter policy block. Built-in model opening does not establish native API access,
creation, saved authored persistence or successful IFC interchange.

Read [the native adapter guide](../../../adapters/revit/README.md) for invocation, request fields, supported observations and current evidence. Use [the Revit/MOOSAS review](../../../docs/bim/REVIT_MOOSAS_DIRECTION.md) when choosing a bridge or analysis interface. Commands below run from the repository root.

## Select the actual capability

The C# adapter is compiled against the installed Revit 2027 API. Revit has discovered its registered read-only command, but actual invocation was blocked by Windows Code Integrity (events 3077/3033); no native inventory was produced. See [the load evidence](../../../docs/evidence/moosas-review/revit-native-policy-block.json). Do not repeat registration or switch loaders as a remedy for this policy failure. Revit Home startup, a successful build or a generated manifest does not establish model access. A bridge advertising pipe creation may only generate DirectShape cylinders; inspect actual native Pipe objects and connectors before calling it MEP authoring.

For a saved inventory, use the offline diagnostic directly. For native execution, establish an authorized host entry point and saved test-model identity first. Use the CLI and MCP for preparation and evidence verification. Automated host options are the pinned Revit.TestRunner console and authorized Autodesk Automation. Never close unsaved models or restart the user's application to make an integration load. A timeout after a write requires reading actual state before retrying.

For a signed third-party bridge trial, see the [Horizun release evidence](../../../docs/REUSE_SURVEY.md#signed-horizun-revit-bridge-trial-candidate). The upstream installer registers add-ins for each detected supported Revit year and scans both user and machine manifest locations. Use a dedicated test host for installation and verify the loaded version and exact fixture path with `horizun_health` before any write. Preserve the planned peer pairs and positions independently of the bridge reply. Check coincident unjoined pipes, a wrong peer, and displaced endpoints alongside the positive case. Capture native connector identities and positions again after reopening the saved fixture. Upstream probe results and a valid installer signature establish candidate eligibility only.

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

Bind measured geometry and stable native IDs to the appropriate existing calculation adapter, retaining missing boundary conditions, equipment curves and source parameters. Revit's nominal diameter is not automatically the hydraulic internal diameter; family/type identity alone is not a product rating. Preserve thermal versus electrical quantities and actual route lengths.

Use [mep-regulations](../mep-regulations/SKILL.md) for the selected jurisdiction and edition, and [mep-delivery-check](../mep-delivery-check/SKILL.md) for full requirement review. Neither successful Revit creation nor an IFC export establishes Hong Kong conformity or accepted DWG/PDF delivery.
