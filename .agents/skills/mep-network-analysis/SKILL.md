---
name: mep-network-analysis
description: Calculate source-linked air/water networks, fan/pump operating points and bounded fixture demand. Use for supported duct/pipe pressure and sizing, sourced curves, identical-appliance probability and wastewater DU studies.
---

# Network pressure analysis

Choose the calculation by topology, fluid, pressure convention and boundary
conditions. Record the source of each flow, dimension, fitting coefficient,
equipment curve and target. Keep measured inputs, design assumptions and
criteria distinct. Carry the actual equipment, port and route IDs into each
study.

## Choose a calculation

Read only the pages needed for the question. For example, use a prescribed-flow
tree to check a pressure budget. For a pumped return loop, use the water graph
and check pump and thermal targets independently.

| Task | Reference |
| --- | --- |
| Budget, size or reroute a filled circular tree with prescribed withdrawals | [Circular networks](references/circular-networks.md) |
| Check a saved tee, prescribe outlet flows or solve a split | [Tee pressure](references/tee-pressure.md) |
| Size cold water from a Revit Hydro inventory or evaluate fixture and stack demand | [Fixture demand](references/fixture-demand.md) |
| Analyse loops, parallel pipes, pressure-dependent demand or circulation duty | [Water networks](references/water-networks.md) |
| Check a pump curve, compare a catalogue or assess duty and standby | [Pumps](references/pumps.md) |
| Budget a level rectangular air tree or revise a bound route | [Rectangular networks](references/rectangular-networks.md) |
| Solve a fan operating point, screen curves or investigate selection failure | [Fan selection](references/fan-selection.md) |
| Check diffuser throw, VAV pressure stations or ADPI applicability | [Terminals](references/terminals.md) |
| Allocate loads, compare layouts or verify a revised duct schedule | [Duct schedules](references/duct-schedules.md) |
| Trace outlet paths, read the pressure ledger or identify missing losses | [Pressure evidence](references/pressure-evidence.md) |
| Check K, velocity references, fitting geometry and interpolation bounds | [Fitting tables](references/fitting-tables.md) |
| Verify chart readings, TCF fan vectors or OpenFOAM mesh evidence | [Source checks](references/source-checks.md) |

## Run and review

Check `bsa coordination providers` for installed providers. Use the selected
method's input contract. For a bound `module_analysis`, inherit the verified
`module_authoring` result and derive geometry from that revision. Use
[mep-ifc-authoring](../mep-ifc-authoring/SKILL.md) for model changes.

Keep total pressure in Pa, static head in metres of water and local velocity
references distinct. Preserve signed values, missing losses, rejected choices
and failed targets. A straight friction subtotal cannot establish fan duty.
A converged operating point still needs a capacity check. Keep hydraulic,
thermal and motor electrical power separate.

Rerun affected checks on the selected revision. Follow
[mep-regulations](../mep-regulations/SKILL.md) for applicability and
[mep-delivery-check](../mep-delivery-check/SKILL.md) for release evidence.
Report source gaps, physical assumptions and any unresolved design checks.

For MCP access, read `bsa://skills/mep-network-analysis/references/{topic}` with
the linked filename minus `.md`. Resolve guides, scripts and examples against
the BSA source root. Keep project data in the host-selected workspace.
