# Module responsibilities

| Module | Owns | Keep outside |
| --- | --- | --- |
| Requirements | Source passages, obligations, review items | Executable commands |
| Engineering data | Object IDs, SI units, spaces, systems, ports and source references | Host application handles and private paths |
| Design | System topology, sizing and performance calculations | File formats and sheet layout |
| Optimization | Candidate selection, constraints and ranking | Discipline calculations and application APIs |
| Model adapters | Native objects, connections, export and readback | Design criteria |
| Performance providers | Geometry exchange, engine inputs and results | Acceptance of the installed system |
| Jurisdiction providers | Rule editions, applicability and assessments | Model geometry |
| Workflow | Task order, dependencies and registered providers | Solvers and project-specific design rules |
| Delivery | Editable files, evidence and review status | Unrecorded approvals |

See the [dependency rules](ARCHITECTURE.md) for the import checks and exceptions.

## Provider contracts

Use a [versioned contract](../platform/MODULES.md) for each capability.
Identify the provider and version, project, scenario, source and output hashes,
units and coordinate frame. Preserve source locators and distinguish measurements,
manufacturer data, assumptions and design targets. Keep thermal loads, electrical
power and apparent power in separate fields.

The host selects trusted runtime paths and providers. Record the engine revision,
licence and runtime requirements. If a provider is disabled or unavailable, report
that state to dependent tasks and allow independent work to continue.
Reject unsupported versions and leave unknown inputs unresolved.

Keep execution diagnostics and raw results separate from acceptance by requirement.
Preserve previous task statuses when adapting a legacy workflow.

For geometry exchange see the [MOOSAS module map](MOOSAS_MODULE_MAP.md).
The [architecture acceptance record](ARCHITECTURE_ACCEPTANCE.md) identifies the
specific revisions and host configurations tested.
