# Host and provider selection

## Discovery and startup

Use `bsa coordination list` to find the task, project inputs, CLI and MCP entry.
Use `bsa coordination providers` for the installed analysis and exchange providers.
The [coordination guide](../../../../docs/workflow/COORDINATION_TOOLS.md) includes
source-backed examples, native file checks and the supported scope of each task.

For local Codex startup use docs/platform/CODEX_LOCAL_SETUP.md. Keep development data
in repository runs and coursework in the explicitly selected host project.
Use explicit --refresh for changed host runtime paths. Preserve user controls
and unspecified runtimes, then repeat actual startup/task checks. Do not edit
old backups or rehash engineering receipts for a changed engine.
A configured/listed tool is not an accepted engineering capability. Do not
change global trust/approval settings or restart user applications for setup.

For a local MCP-capable host, use the existing engineering tools exposed
by bsa.mcp_server per docs/platform/MCP_SERVER.md. Fix BSA_PROJECT_ROOT and native runtime
paths at process startup. Calls cannot choose executables or change roots. Read
source issues, save fresh declarative JSON only, fill exact interpretation and
verify actual results. Protocol success and listed tools do not imply acceptance.

For a filesystem-independent MCP client, use bsa_reference_catalogue and its
returned immutable resource URIs per bsa://reference-guide / docs/platform/REFERENCE_LIBRARY.md.
Retain commit/path/SHA citations. Read adapter scope and validate new project
inputs. Synthetic reference values are never measured facts or code applicability.

For long host validation, retain bsa.check_runner receipts per docs/workflow/DURABLE_CHECKS.md.
Inspect actual process/session for live state. Verify terminal evidence after
completion. Test success is separate from engineering acceptance, skipped checks
and domain runtime/source verification. Never rehash old receipts to clear drift.

## Workspace and source protection

Keep general tool source/skills/tests in this repository and actual coursework data/runs/deliverables in the user-selected project directory. See docs/workflow/PROJECT_WORKSPACE.md. Use explicit host BSA_PROJECT_ROOT for supported external paths, never a document-selected root. Do not silently fall back to tool-repository coursework outputs when an adapter remains unmigrated. Preserve old runs and source originals.

## Provider selection and exchange

Host --module-provider TASK=PROVIDER can select bsa.electrical-path-rules or bsa.hvac-water-rules on the corresponding direct rule task without changing the plan. Read docs/power/ELECTRICAL_RULE_PROVIDER.md or docs/networks/RULE_PROVIDER.md. Preserve exact inherited producer/source and host disable checks. Cross-domain choices reject. This does not establish a second jurisdiction or interchangeable engine.

For surface or IFC room recognition, use BSA's packaged MOOSAS provider. Select
the provider with --module-provider when replacing a workflow step. The default
HVAC Setup installs its geometry dependencies. Supply --moosas-upstream and
--moosas-deps together only for a comparison with a separate source checkout.
Do not infer annual performance from matching spatial/thermal inputs: current
annual attempts can fail OpenStudio import under host Application Control.

Use examples/modular/README.md for the source-only public native-IFC to spatial
exchange to thermal-preparation workflow. module_exchange may inherit an earlier
supported saved-IFC producer via depends_on and a binding-only request template. Replacement IFC sources are forbidden. Actual saved source hashes enter the
materialized request and producer evidence remains pinned. This prepares inputs,
not a completed engineering design or simulation.

For the first executed modular boundary, use bsa.modules with versioned request/
result and common box-space contracts in docs/platform/MODULES.md. Select the trusted
MOOSAS provider and pass upstream/dependency locations as host arguments, never
document commands. Preserve disabled/unavailable/failed results and verify_result
source/artifact checks. Native IfcOpenShell provider switching now matches two
saved-project payloads. Existing workflow module_exchange tasks now support
requires_pass gating, host provider overrides and disabled-provider propagation. See docs/platform/MODULES.md. module_thermal_project now inherits box geometry through
explicit GUID mapping/orientation into a geometry-free annual template.
annual_energy may depend on that preparation with no replacement project.
Preparation is not simulation. Actual inherited native execution and broader
analysis/design consumers remain pending.
Shared extraction is not independent geometry validation. Spatial exchange does not complete
the modular multi-discipline goal or establish simulation readiness.

## Extending a missing operation

Before implementing a missing capability, consult docs/REUSE_SURVEY.md and test an appropriate pinned upstream CLI/library/MCP. Reuse the existing engine and add only necessary provenance/binding/workflow glue. Record actual execution and licensing separately from advertised capability. OSE/FreeCAD's native Part import was blocked by host application control (docs/cad/OSE_FREECAD_TRIAL.md). Do not route production fitting work to that unexecuted probe or bypass host policy.

Read docs/ROADMAP.md, docs/workflow/MODULAR_ARCHITECTURE.md and docs/workflow/MOOSAS_MODULE_MAP.md for
the user-authorized modular priority. Keep public contracts/orchestration separate
from application, performance and jurisdiction providers. Prefer direct pinned
MOOSAS geometry/space/exchange/analysis reuse where compatible. Preserve existing
verified domain adapters and failed upstream trials. Develop the real exchange
contract/provider vertical slice before more course-specific helpers. Contract
plans do not prove implemented replacement or complete engineering acceptance.
