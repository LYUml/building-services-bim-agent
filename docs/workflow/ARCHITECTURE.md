# BSA dependency rules

Start with the [repository tree](../../README.md#repository-tree). The names
in saved plans, Skills, CLI and MCP use the same Python package. A file in
`src/bsa/_air` can be imported as `bsa.<name>`. Never import it a second
time as `bsa._air.<name>`. Python can then construct two different classes
or registries from one file.

## Connect another application

| What changes | Where to work |
| --- | --- |
| A different application supplies the same engineering inputs | Register a [model format](../../src/bsa/_bim/model_adapters/) or place native host calls in a [bridge](../../adapters/). Preserve object IDs, units, coordinate frames and source evidence. Reuse the existing calculation. |
| A different engine implements an existing capability | Implement its [contract](../../contracts/modules/) and register the [provider](../../src/bsa/providers/__init__.py). The host selects the implementation. |
| A new task needs its own plan inputs and results | Add validation rules and an execution handler in the matching discipline files. Add a receipt check when evidence needs replay. Test both valid and rejected inputs. |
| Codex needs access to a new operation | Expose it in the relevant [MCP tool group](../../src/bsa/_platform/mcp_tools/) and link the procedure from the appropriate Skill. |

A workflow task has three stages. Follow
`ifc_port_gap_review` from [input checks](../../src/bsa/_workflow/workflow_validation/diagnostics.py)
to [execution](../../src/bsa/_workflow/workflow_execution/ifc_checks.py) and
[verification](../../src/bsa/_workflow/workflow_verification/diagnostics.py).
A passing integrity check alone cannot approve a design.

Use `bsa.workflow.validate_plan` and `bsa.workflow.verify` for complete checks.
`workflow_checks` connects them. A duct chain validates its source workflow.
Replaying a reused calculation validates its current plan. Each operation
receives the other check as a function, so neither needs the execution registry.

## Run a check without a host

From the source checkout use Python 3.12 and the standard library.

```sh
python -B -S -m unittest discover -s tests -p test_architecture_gate.py -v
python -I -S -B scripts/check_architecture.py --report runs/architecture
```

Open `runs/architecture/index.html` locally. Select a domain pair, filter by
import timing or rule, and search a symbol, module or path. The page embeds
the inventory and needs no server. The CI job in
[core.yml](../../.github/workflows/core.yml) publishes the same report.

| File | What to inspect |
| --- | --- |
| `summary.md` | Counts, failures and a short cycle with file and line numbers for every group |
| `summary.json` | Machine-readable totals, graph sizes and failures |
| `imports.json` | Every source, role, import, symbol, guard, origin and location, including standard and external libraries |
| `domain.dot` | Distinct file dependencies between physical domains |
| `load.dot`, `runtime.dot`, `package.dot` | Edges in cyclic components. Dashed edges only appear inside functions |

Use `--rev <commit>` to read an immutable source tree against the current
rules and lock. It never checks out files. `--base <commit>` also compares
the current lock with the earlier lock or, on first introduction, the
earlier sources. CI uses the pull request base or the previous push.
Exit codes are 0 for a match, 1 for dependency findings and 2 when the
inventory cannot be verified.

## Where work belongs

Choose the narrowest role that can own the job. The [role map](../../scripts/bsa_architecture/directions.py)
resolves a public module by its domain, package and responsibility. A new
unclassified module defaults to engineering. Review the role when adding
an adapter or moving an entry point.

| Importer | Allowed internal targets |
| --- | --- |
| Foundation | Foundation |
| Engineering calculations and shared records | Foundation, engineering |
| Host and exchange adapters | Foundation, engineering, adapters |
| Drawing templates | Foundation, engineering, drawings |
| Reports | Foundation, engineering, drawings, reports |
| Optimization | Foundation, engineering, optimization |
| Workflow | Any role except the CLI and MCP interface |
| CLI and MCP | All roles |

Read the host once, transfer measured coordinates and explicit design
inputs to the engineering routine, then pass its results to the chosen
renderer or solver. Preserve units, source references and assumptions
when crossing a boundary. A host-specific IFC writer and a PDF plan can
consume the same domain record. The workflow decides which to run.
For example, `system_design.pressure` and `system_design.takeoff` are
calculations while `system_design.thermal_input` coordinates host inputs.
A workflow may call an optimizer with prepared inputs. Optimizers must
not reach back into the host or delivery code.

Use `bsa.project_inputs` for project input errors, relative paths and JSON
references. It has a standard-library-only boundary, including local and
type imports. A consumer can pass an input path or a JSON value without
loading a project, a host, or a workflow. For captured evidence the
dependency order is `issue_files` to `source_refs` to `workspace`. Each
may also call the lower-level path helpers directly. These four boundaries
are checked independently of the [lock](../../locks/architecture.json).

The same rules cover recognized SDKs. IFC, Blender, OpenStudio, Rhino and
Windows automation libraries require an adapter-capable role. DXF and
PDF dependencies require a drawing-capable role. The MCP SDK belongs
in the interface. The role map lists the exact libraries.

## Reducing inherited cycles

File imports must stay acyclic, including imports inside functions.
The checker enforces this even without a Git parent. The package graph
also counts opposite directions between different files in two packages.
Its remaining edges are tracked separately.

The [lock](../../locks/architecture.json) records a specific rule, importer
and target for every remaining obligation. One import can have several
obligations. Deleting one dependency cannot justify adding another.
The gate rejects new cyclic edges, including a new shortcut inside an
existing strongly connected component, new participants, reversed
directions, physical imports, extra computed dispatch sites and unresolved
explicit BSA imports. Moving a closing edge into a function while keeping
its runtime cycle also fails. The tests exercise both accepted and
rejected changes through the same analysis and command exit codes as CI.

1. Find the cycle path and identify which helper or input creates the
   return path. Move genuinely shared computation into a lower module or
   have the workflow supply the data explicitly.
2. Keep the public API and run its numerical, replay and delivery tests.
3. Run `python -I -S -B scripts/check_architecture.py --tighten`. The
   operation refuses new findings and only removes resolved entries.
   Review the lock diff together with the source changes.
4. Run the normal check with `--base HEAD` before committing. A stale
   lock fails so that a resolved edge cannot silently reappear later.

### Measured starting point

The scan of `233f7f4b` covers 1,346 Python files including the root
initializer. There are 5,276 loading, 2,000 function-local and 5 type-only
internal references. Multiple symbols can represent one graph edge.

| Explicit graph | Edges | Cyclic groups | Members | Largest group |
| --- | ---: | ---: | ---: | ---: |
| Loading | 4,079 | 1 | 4 | 4 |
| Loading and function bodies | 5,618 | 20 | 298 | 124 |
| Public packages | 2,536 | 9 | 102 | 66 |

The first lock contains 4 loading, 928 runtime and 299 package cycle edges,
319 reversed directions, 392 SDK references by module pair, 8 imports by
physical folder and 2 computed import sites. These totals overlap.
The initial loading cycle links `plant.room_intake_drain`, `room_outdoor`,
`routed_sleeves` and `service_passage`. A cyclic group describes static
coupling. It does not by itself establish an import failure.

### Plant geometry and public import paths

The first extraction takes the loading graph from four members to zero.
The runtime graph drops from 298 to 296 members, including a reduction
from 107 to 105 in the plant and room systems group. The package graph
is unchanged. The lock retires all four loading edges, 18 runtime edges
and all eight physical imports. No delayed import replaces a loading edge.

| Module under `bsa.plant` | Responsibility |
| --- | --- |
| `wall_geometry` | Resolve surveyed external contacts and partitions. Check wall thickness, elevation and jambs. Keep approval open. |
| `route_geometry` | Reserve rotated equipment, ducts, external hoods and maintainable access against obstacles. |
| `sleeve_geometry` | Convert insulated outside dimensions in mm and gravity fall to clearances and proposed cuts in m. |
| `passage_geometry` | Check the ordered room and wall sequence for an individual service. |
| `service_passage` | Find possible paths and coordinate room changes. |
| `routed_sleeves` | Review the complete group against adjacent openings, access and previous services. |
| `routed_context` | Prepare the surveyed building context for those checks. |

The previous geometry entry points remain available. Three rotated
intake cases and seven crossing angles reproduced the original serialized
plans and cut records byte for byte. The geometric fixture does not
establish acceptance in Revit. The local routed-air test requiring a
dedicated licensed host was skipped.

Run `python -B -m unittest discover -s tests -p test_module_isolation.py -v`
with the pinned spatial dependencies. Each calculation runs in a fresh
process that records attempted SDK imports, including caught failures,
and checks exactly which BSA modules loaded. The duct section calculation
also runs with Python site packages disabled.

### Room loads and equipment selection

A room, its service circuits and its thermal zone may have different
identifiers. Pass the zone key with a split circuit. The shared temperature
functions use the original zone overrides and retain the higher preheat
setpoint when sizing. Keep the catalogue rating for annual simulation.

| Calculation | Independent entry | Quantity or evidence |
| --- | --- | --- |
| Design load | `roomair.thermal_loads.duty` | W by thermal component. Mechanical outdoor air and background infiltration have distinct rates. |
| Unit choice | `unit_selection.capacity.choose` | Cooling, sensible, latent and heating W with the specified margin. |
| Winter check | `unit_selection.winter.conditions` and `point` | Indoor dry bulb and outdoor wet bulb in C. A missing coincident wet bulb permits a favourable screening bound only. |
| Reopened installation | `unit_selection.verification.study` | Pair and L/s checked against the selected duty. Pipe length and lift in m remain subject to field corrections. |
| Air delivery | `roomair.air_path.hydraulic_path` and `performance` | Full clear duct length in m, external pressure in Pa, terminal, coverage and sight lines. |
| Placement | `roomair.selection.solve` | Geometry, product limits and candidate ranking for one room. |

The original `roomair.design`, `roomair.capacity`, `split_system.rating`
and `split_system.winter` entries remain available. The unit selector runs
with the standard library, independent of the annual engine, model and
drawing libraries. The split layout, plant and optimization paths reuse
the calculations instead of importing the room design workflow.

Measured against `f824b92c`, the explicit runtime graph fell from 20
groups and 296 members to 19 and 283. The plant and room group fell from
105 to 94. This removes direct design/layout, design/program,
capacity/winter, winter/weather and terminal/performance cycles. At that
revision, control, survey and workflow cycles remained. The load graph
remained acyclic. A comparison of 9,844 serialized selection and chart
results matched the previous code. Four seven-room annual intake cases
also reproduced their saved results with EnergyPlus 25.2.

### Room use and outdoor air

For design duties, start at `roomair.thermal_loads.duty`. Its import
boundary contains the following calculations plus their package initializers.

- `roomair.room_use` selects a sourced use profile, applies any room-specific
  headcount, and computes sensible and latent gains in W and fresh air in L/s.
  The [OpenStudio adaptation](../../src/bsa/roomair/ventilation-source.json)
  retains the original licence and pinned upstream file hashes.
- `roomair.outdoor_loads` separates background infiltration from mechanical
  intake and accounts for fan heat at design conditions.
- `roomair.occupancy_schedule` checks hour-ending values and preserves the
  distinction between equipment operating hours and occupied hours.
- `unit_selection.temperatures` resolves per-room temperature settings.

The `roomair.program` and `roomair.intake` entry points re-export the
corresponding functions. The calculation imports no readback or drawing
package. Profile validation, schedule validation and the checks against
double-counting outdoor air still run at their previous entry points.
A standard-library-only process exercises the separate design and operating
pressures, an overnight schedule, fan heat and room preheat.

### Reusable optimization kernel

Use `bsa.design_search_workflow.run` and `.verify` for file-based studies.
These replace the internal `bsa.optimization.study.run` and `.verify` calls.
The workflow supplies the evaluator and HTML renderer. Air trials use
`SupplyExchange` for IFC access. Coupled trials also receive annual model
services, including the same project preparation for shared and direct jobs.
Workers receive these services explicitly. CLI and MCP commands are unchanged.

The import closure of `optimization.search`, `policy`, `regret`, `tradeoffs`
and `design_inputs` is limited to those five modules, the two package
initializers and the Python standard library. The independent check in
`solver.py` stops at the first outside dependency, even for local and
type imports, or a helper classified as engineering. Computed imports
detected by the scanner also fail. Evaluators may consume both the kernel
and discipline calculations. Pass metrics into the solver.

The rule cannot be waived through the lock. The architecture job checks
the expected module set and exercises bypass attempts. Push and pull
request jobs compare the lock against their event base. For a manual
run or an initial branch push with no base, CI uses the first parent
when available. Changes to the checker, tests and workflow itself still
require code review.

At `a8133787`, moving the shared facade sleeve geometry and proposed
maintenance envelope into `split_system.sleeve_envelope` removed the
facade/transit cycle. Runtime groups fell from 19 to 18 and participating
files from 283 to 281. Load cycles stayed at zero. The original
`facade.sleeve` and `facade.reservation` interfaces remain available.

### Source review and service topology

Document extraction calls `visual_evidence.apply` to validate the rendered
pages and their receipts. Only `visual_transcription.prepare` creates a
sidecar and starts a draft. The draft reads the same verified plan sources
directly. New evidence pins both the validator and the public entry file.
Previously issued hashes must remain unchanged. Re-review any earlier
transcription whose implementation pins no longer match.

`plant.service_topology` owns service names and the directed design walk.
Native verification and routed design use the same function. The original
`issue_audit` names remain available. Compared with `845547bb`, the two
largest runtime groups went from 124 and 94 files to 93 and 87. Splitting
groups raised the count from 18 to 19 while total membership fell from
281 to 245. The lock retired 161 entries.

In the solver only, imports of `importlib` and explicit references to
`__import__` are rejected even before assignment to another name.
Other code retains its normal loader rules. This AST check cannot prove
the absence of reflective access through computed strings or generated
code. It is a dependency check, not a Python sandbox.

### Air-system evidence and annual data

Use `bsa.issue_files` for exclusive JSON writes and streaming SHA-256.
`plant.review_evidence` binds the previously captured files without importing
the native author. Both original plant interfaces still export the same calls.
`roomair.hourly_meters` owns the six meter names and validates SQL time
indices. `roomair.control_checks` compares comfort and unmet hours in both
rating modes without choosing equipment or running the simulation.

Against `2df14e0f`, runtime membership fell from 245 to 235 and the
plant cluster from 87 to 77. The 19 runtime groups include the separate
workflow cluster of 93. The lock retired 77 edges. Fourteen targeted suites
passed 368 tests with two dedicated-host Revit tests skipped.

### Independent equipment and survey checks

Use `split_system.room_labels` for the three raw IFC names and Unicode
normalization. Room classification still belongs to `room_scope`.
`split_system.mounting` evaluates the proposed indoor axis, product data
and shared-system eligibility. For example, a hypothetical 2.70 m room
gives a 2,480 mm upper bound for the specified FDXM installation and a
20 mm shortfall. It remains unverified on site. A full drawing table
alone cannot justify a different system.

The checks for air components in `scripts/bsa_architecture/air.py` use the
same closed import traversal as the solver, with separate boundaries.
The mounting calculation may read the pinned product data. The meter
reader may use NumPy and the coverage calculation may also use Shapely.
A dependency allowed for one component cannot be borrowed by another.
Parent initializers, delayed imports, type references and intermediate
modules are checked even when the lock matches. Negative fixtures include
an otherwise permitted engineering detour and a hidden IFC import.

Against `b07252cb`, runtime membership fell from 235 to 232 and the
plant group from 77 to 74. The remaining groups include indirect paths
through room validation, routing and revision planning. Eight targeted
suites passed 180 tests. The 20 architecture tests also passed.

### One room, several service circuits

`split_system.service_zones` owns equal-area connected coverage regions,
stable circuit keys and the mapping back to a thermal room. It counts
occupants and outdoor air once and refuses to combine unequal fan duties.
`siting.select` reconstructs one choice. `siting.retain` rebinds the old
coordinates and checks them under the current limits. `siting_search`
generates and prunes station alternatives. The `layout` and `parallel`
workflows choose groups of candidates. Their old public imports remain
available. Historical SQL lookup now uses the same root and file checks
as issue replay through `issue_files.locate`.

From `e932ba1f` the main plant group fell from 74 to 63 members.
A field-measurement loop became separate, leaving 20 runtime groups
across 225 files. The lock retired 44 entries. Nine cases with different
internal loads reproduced the same candidate and search data. Two
circuits in a single room reproduced the same service allocation and
aggregate thermal inputs. The focused suites passed 499 tests including
the public Swiss survey cases. They did not start a new annual simulation.

### Gravity branches and service envelopes

`plant.drain_hydraulics` owns the study gradient and SI half-full
Manning calculation. Both the split equipment check and the reopened
port inventory consume these values. `plant.service_clearance` measures
the diffuser, duct and unit extents, checks installed spacing and tests
proposals against occupied space. `plant.gravity_branch` selects outlets,
reserves receiver access and checks the design load against the annual
peak. These calculations run without a drawing, a Revit inventory or a
simulation. The existing `bank_drain`, `bank_space`, `bank_dx` and
`condensate` entry points still expose the same functions.

From `5e3be5db`, the plant group shrank from 63 to 48 files.
Two smaller loops became separate, leaving 22 runtime groups in
217 files. The lock retired 40 entries. The controlled DX and drain
fixtures reproduced byte-identical result dictionaries in sorted JSON.

### Directed air systems

The plant package exposes three separate tasks for a design tool.

* `design_fields` checks the shape of input dictionaries, component marks,
  numbers and coordinates. It runs with only the standard library.
* `air_circuit.circuit` sizes a single directed tree and gives the fan
  selector its diameter choices. `fan_curve.speed_ratio` uses the same
  Wenta pressure margin for design and readback. Its flow is in m3/s.
* `routed_air.size_network` combines trees, checks total duty in m3/h and
  calls `routed_fans` for a joint fan selection. `service_topology` traces
  both terminal branches and equipment paths from one adjacency rule.
  `air_tables` uses these branches for the subsequent schedule check.

The original import paths still resolve. Seven modules need the network
compiler, down from 21. The two-way imports between the compiler and
fan selector and between ERQ and exterior checks are gone. The lock
retired four more entries. Relative to `8fb96e37`, 20 runtime groups
remain across 213 files. Both the two-tree example and its controlled
fan variant returned identical data before and after the move. The focused
regressions also exercised both capped-coil weather cases with EnergyPlus
25.2 and reopened the SketchUp office selection through IFC. The two
licensed Revit checks remain outstanding.

### Per-handler records, wind and first-hour control

`plant.bank_history.profiles` opens the verified floor database once
or each assigned handler database once in read-only mode. Weather and
meter lookup share the same handler label check. The hourly reader
detaches the data before closing SQLite. `wind_exposure` and
`intake_checks` evaluate supplied time masks and recheck the selected
position. `bank_startup` generates the coil dispatch statements.
`prestart_control` checks the permitted hour and measured limits.
`bank_result` compares both the aggregate and each occupied room, since
a worse room need not move a system minimum.

Against `7d4f6d00`, the 48-file group split into a 31-file plant group
and nine routing files. Runtime membership fell from 207 to 199 files
in 20 groups. The lock retired 42 entries. Reapplying the new control
boundary to the parent catches the old local import of the trial runner.
The wind fixture, control text and legend matched their earlier outputs.
The history tests reject an invalid handler path and a missing database,
check a write attempt and confirm the connection closes.

### Shared-air simulation and replay

`plant.bank_annual.run` and `replay` select a floor or independent
handlers using one declared domain policy. `bank_domains` checks thermal
separation and combines simultaneous loads. Each case goes to
`bank_case.run` or `bank_case.replay`. Input checks, EMS names and units,
SQL balances and issue paths belong to `bank_requirements`,
`bank_meters`, `bank_balance` and `bank_evidence`, respectively. No
annual handler needs the native drawing review to open a saved case.

The weather and SQL readers use the same 8,760 hour endings from
`roomair.simulation_time`. `roomair.annual_checks` serves both the
residential and shared-air models. Replaying a handler now reconstructs
completion from the recorded process status, engine build, native logs,
end report and SQL flags. The EnergyPlus completion result is independent
of the room and equipment acceptance decision. Source hashes are checked
again after reading the performance data.

Three controlled IDFs were byte-identical across the move. The synthetic
three-room case using the pinned Zurich comparison year reproduced
3,917.392 kWh of HVAC electricity. Two independently evaluated copies
on separate floors reproduced 7,839.964 kWh. Both kept the original
failure findings. Replaying a contradictory exit code with an updated
manifest now stops before acceptance. These fixtures exercise the model
and evidence path only.

Against `dd627267` the handler dispatch and issue review ceased calling
back into each other. The main plant group fell from 31 files to 29.
Runtime membership fell from 158 to 156, retiring seven lock entries.

### Room routing and service verification

`plant.room_layout` accepts a brief and surveyed room profiles. It coordinates
the initial search and checks the issued layout. For local changes,
`room_reselection` releases the affected rooms and retains the other service
identities through `service_topology.members`. Neither operation provides
rules to the lower-level search.

| Task | Entry point under `bsa.plant` |
| --- | --- |
| Calculate airflow in m3/h and reserve in W | `room_thermal.requirement` |
| Check annual schedule and rating fields before constructing geometry | `envelope_inputs.validate` |
| Rank one room, then check placed duty and clearance | `room_candidate.local`, `room_clearance.check` |
| Test either end of a rotated cabinet in metres | `route_geometry.access` |
| Authorize transit and check ordered wall identities | `passage_rules.permitted`, `passage_rules.validate` |
| Find possible crossings and offset a terminal pair | `passage_geometry.shortlist`, `passage_offsets.displaced` |
| Derive wall taps and verify the returned inventory and flow directions | `room_connections.connections_at_wall`, `pipe_receipt.trace` |

`service_passage.initial` owns any retry with a neighbouring room. Each
candidate must still pass the pipe and sleeve checks. A proposed crossing
requires approval. Existing callers can still use the original functions
in `room_layout`, `room_plant`, `room_reselection`, `routed_envelope`,
`service_passage` and `split_system.audit`.

Against `e68fab75`, all nine members of the room routing cycle left the
runtime graph's cyclic components. The lock lost 21 entries. Full serialized
records matched across seven passage angles, four facade orientations and
one two-room load change. The isolation tests cover a rotated cabinet
with one blocked end, a repeated wall and reversed drain flow.

### Shared-air route and change records

`plant.bank_prediction.services` binds trial exhaust and condensate duties to
a proposed installation. Both trials and returned systems pass through
`bank_snapshot.details`. It keys rooms by source GUID, checks duty in L/s
against both sets of terminal branches in m3/h, and recovers the ordered
physical paths with `service_topology.handler_paths`. The pressure solver
starts at an outdoor hood. The independent traversal starts at a terminal,
follows its actual joint and heater connections to the unit, and adds the
corresponding outdoor leg. The two paths must agree on every duct in order
and cover the entire network.

`bank_changes.compare` distinguishes changed loads, physical work, control
changes and effects on retained rooms. The snapshot and change rules run
with the standard library alone. `bank_revision` retains the public functions,
prior-issue evidence checks and reporting. Planned routes remain provisional
until independently confirmed in the delivered model.

The regression includes mixed return air, terminal heat and both together.
Corrupt paths, disconnected runs, missing terminal assignments and swapped
hoods are rejected. A three-room annual replay preserved the original
heating shortfall, room duties and change hold.

### Plan a shared floor without reloading the survey

Use `plant.banks.inputs` at the file boundary. For a floor already in
memory, pass the scoped model, brief and input digests to
`plant.bank_plan.plan`. The original `banks.plan` resolves to that function.
The calculation has four distinct steps.

1. `bank_branches` checks room duty, throw, coverage and ceiling clearance
   against the supported assemblies. `split_system.terminal_catalogue`
   holds the ceiling data and `split_system.rating_curve` interpolates
   within the published range. A branch rating uses NumPy and Shapely.
2. `bank_graph` evaluates the supply and extract paths. `bank_routes`
   checks candidate combinations and service clearance across the floor.
3. `bank_equivalence` reconciles room identities, outdoor-air duty and
   mounting constraints when switching from a split system.
4. `bank_recovery` reinstates an eligible baseline and reselects the
   branches. Annual trials and acceptance remain in `bank_feedback`,
   `bank_response` and `bank_energy`.

The split preserved the serialized results for eleven floor cases including
a ten-room rejection, mixed return air, terminal heating and separate
extract. In the isolation test the OMNI8 rating at 226.5 cfm is interpolated
between 209 and 244 cfm. Noise uses the next published upper bound.
The test also rejects 280 cfm, above the 279 cfm upper limit.

## Direct ventilation

`plant.ventilation_inputs` checks fan and filter declarations.
`split_system.ventilation_duty` computes both the clean operating point
and the margin at the specified dirty-filter resistance using the same
balance loss. Both run with the standard library. Wall cuts and spacing
belong to `split_system.ventilation_geometry` (Shapely).
`sanitary_inputs` checks the separate transfer assumptions.

At fixed flow, `ventilation_pressure.reprice` recomputes the selected
fans on a copy of the issued routes. Its regression case retains both
openings and 42 L/s per path. Each clean fan falls from 8.4 W at 100 Pa
to 7.476 W at 89 Pa with 50% efficiency. Non-finite flow, pressure
margin or balance loss invalidates the decision. This example checks
the calculation only. Comfort and annual criteria still apply.

## Room controls and water emitters

`roomair.controls` coordinates trials. Both air and water studies use
the following interfaces.

- `control_prediction.prediction` checks each selected pair against the
  changed room duty. Parallel circuits use `split_system.service_zones`
  and Shapely. The room ordering helper no longer enters IFC survey code.
- `control_result.assess`, `compact` and `choose` use only the standard
  library and `control_checks`. A cheaper alternative with a new warning
  still fails. Hourly and same-step comparisons remain separate checks.
- `control_evidence` enforces project paths, rejects ambiguous JSON, and
  checks the recorded model and weather hashes for water trials. Annual
  SQL replay remains the responsibility of the study workflow.

`radiant_proposal` allocates heat to the floor and net wall areas before
IDF generation. `emitter` and `emitter_steps` independently use
`water_properties` for the rating and measured heat balance. The table
and its EnergyPlus attribution are recorded in `roomair/emitter.json`.
The fixed properties for nominal design flow retain their original basis.

## Validate a room brief before reading geometry

Use `bsa.roomair.design_brief.validate(brief)` on the project brief as
supplied. This entry point requires only Python's standard library.
`roomair.design.validate` remains the same callable for existing clients
that also need the model planner.

```text
roomair.design_brief
|-- product_specs     pair identity, source, duties and ordered throw data
|   `-- samsung       AC026 tables and published source hashes
|-- control_options   approved setpoints, preheat, solar and water options
|-- electricity_basis effective COP and fan electricity accounting
|-- simulation_time   supported calculation interval
|-- unit_selection.winter
|-- split_system.sanitary_inputs
`-- split_system.ventilation_duty
```

The checked brief cannot supply decisions from an earlier trial. Geometry,
service clearance and installed duty are verified later against the selected
rooms. `products.samsung_data` re-exports the same tables used by the input
checks. `products.slim` still owns the physical product checks.

## Commissioning measurements

`split_system.field_checks` owns the project tolerances, the twelve
station requirement, and the checks for calibration, missing samples and
residuals. `coincident` compares only values from one timestamp.
Both use the standard library. `field_stations` adds Shapely to place
the traverse. `air_samples` adds NumPy for level aggregation and binds
channel quantities to station IDs before a shared or routed review.
The acoustic port retains its attribution in `split_system/upstream.json`.

A missing row stays missing. A time gap or an unmapped station remains
visible. JSON booleans cannot stand in for coordinates or measured
values. Matching the numerical criteria never grants construction approval.

### Native observations, geometry and issue evidence

`plant.connect` and `plant.reconcile` supply the same inventory reader to
`plant.service_capture`. It decodes the bytes it hashed. Neither edit operation
has to import the other to inspect a detached copy. `plant.issue_audit` runs the
host and records the decision. `plant.native_checks` compares the design against
observed ports, duties, routes and rooms. `roomair.room_boundaries` checks
the surveyed rings and split linework, and `plant.maintenance_bays` checks the
observed access geometry. The existing frame, layout and audit functions remain
available at their original import paths.

`plant.review_evidence` can check the saved review with Python alone. Each
derived report must belong to the same capture, and the host exit, checked runs,
air and condensate routes, ports, pairs, scheduled terminals and placement
counters must agree. An updated file digest alone cannot resolve a discrepancy.
The regression substitutes a synthetic reader process, runs the normal report
writer and then changes individual facts and recomputes the file digests.
This checks consistency of a saved observation. It does not rerun Revit or
certify a design. A legacy issue predating the native review remains distinct
from a new issue with an incomplete record.

### Installed air decisions and hydronic comparisons

`roomair.radiant_trials` validates the installed air index, the exact list of
provisional water trials and any matched one-minute repeats before reporting
or accepting a replay. Each repeat keeps its room, option and proposal and
must point to an original with a failed receiver balance. A study recorded
before paired retries can still contain just its original water trials.
`roomair.radiant_refinement` uses the same trigger rule as this check.

The water reports use the shared trial order and `roomair.case_report` labels.
The emitter table verifies each row in order on its own page, even when several
pages have the same heading. Report callbacks carry all drawing operations.
Both the trial records and the table callbacks run with the standard library
alone. Neither can import a solver or PDF library through an intermediate
module. A passed numerical comparison still carries its installation hold.

### Room geometry after host readback

`split_system.ifc_survey.survey` reads the source file. The geometry and
thermal checks below work on its metric records. They require Shapely and
the Python standard library. The original IFC imports remain available.

- `split_system.space_boundaries` checks physical wall segments, virtual
  contacts, returns, exclusions and storey-specific holds. Explicit surfaces
  and ordinary physical links each go through a single partition check.
- `split_system.opening_policy` indexes approved glazing assignments once per
  model. A glazed door stays a door. Its assumed glazed share affects the
  thermal model only.
- `split_system.survey_rooms` binds the room list, element identities and
  glazing to the source and project decision. It checks the measured window
  area, heat-load total and outdoor edge allocation. The latter uses the
  existing unallocated-area tolerance of 0.0001 square metres per opening.
- `roomair.survey` prepares the same rings and load inputs for split systems
  and shared air. Hosts must supply the actual geometry and identity evidence
  required by the selected workflow.

The IFC reader records even an explicit zero-degree section rotation. A cut at
zero keeps its identifiers, geometry and door incidence. A missing true north
still stops intake. A wall enclosure without a declared room remains a review
item until its use and vertical limits are established.

## Scope and blind spots

- The analyzer reads `DOMAINS` from the root initializer. It resolves
  relative imports, subpackages, aliases and explicit re-exports without
  importing BSA. A symbol resolves to the named module or package initializer
  unless a matching child module exists. It cannot prove symbol existence.
- The scanner follows direct assignments to `importlib.import_module` and
  `__import__`, including common literal attribute lookups, relative levels
  and literal child lists. A computed module, package for a relative call
  or child list under BSA needs review. A local argument can shadow a loader.
  A possible loader in either branch of an ordinary `if` remains visible.
- Loading includes module and class bodies, decorators, defaults and
  conditional branches. Local includes functions, methods and lambdas.
  Simple `typing.TYPE_CHECKING` guards and their inverses are tracked
  separately. Type-only imports still obey directions. Conditional code
  outside those guards is counted conservatively.
- The file graph covers explicit imports. It does not add an edge for
  every implicit parent initializer, execute plugin discovery, evaluate
  generated code, follow arbitrary callbacks, mutable containers or
  reflective names, or inspect dependencies inside a third-party library.
  The binding analysis is lexical and does not model all exception paths,
  loop iterations, wildcard exports or late global rebinding. Computed targets in the
  worker registry and provider selection require separate review.
- The package graph collapses to the first public name under `bsa` and
  removes within-package edges. Opposite dependencies across different
  files can form a package cycle even if no single file can reach itself.
  Numerical checks, host reopen tests and drawing review remain separate.
