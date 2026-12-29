---
name: building-services-design
description: Orchestrate building services assignments from a brief and source drawings to editable CAD/BIM, calculations, simulation and verified deliverables. Use for MEP project execution across electrical, HVAC, lighting and plumbing.
---

# building-services-design

Start with the user's requested deliverables and existing results. For a narrow
revision, follow the affected systems and their dependencies. Read only the
task references that apply. Keep the original sources and failed attempts.

## Establish design inputs

- Use [mep-requirements](../mep-requirements/SKILL.md) for a new brief. Record each
  obligation, its source, the proposed check and any missing facts. Follow
  [intake and handoff](references/intake.md) for page inspection, transcription,
  interpretation, requirement bindings and supporting evidence.
- Keep shared identities for spaces, systems, equipment and circuits. Preserve
  native IDs, units, reference frames and provenance through transformations.
  Distinguish measurements, assumptions and design targets. Keep thermal duty,
  electrical input and apparent power separate.
- Use [mep-regulations](../mep-regulations/SKILL.md) for the applicable jurisdiction.
  Pin editions, clauses, tables and applicability conditions. Keep unresolved
  regulatory obligations visible even when an individual check passes.

## Select the engineering method and host separately

Use `bsa coordination list` to find supported operations, inputs and CLI/MCP
entries. Check installed providers with `bsa coordination providers`. Prefer
typed BSA MCP operations, then reusable CLI commands or documented host APIs.
Choose a calculation by its physical assumptions. Choose model and drawing
adapters by the requested output and the evidence they can return.

| Task | Read when needed |
| --- | --- |
| Compare and optimize design and operation across disciplines | [Performance optimization](references/optimization.md) |
| Air or water networks, fans, pumps and terminal duties | [mep-network-analysis](../mep-network-analysis/SKILL.md) |
| Electrical design and drawing overlays | [mep-electrical](../mep-electrical/SKILL.md) |
| Thermal and energy analysis | [building-energy](../building-energy/SKILL.md) |
| Lighting and photometry | [mep-lighting-analysis](../mep-lighting-analysis/SKILL.md) |
| Model conversion, readback checks and A3 coordination plans | [Model exchange](../mep-ifc-authoring/references/model-exchange.md) |
| Native Revit models, host checks and revised connections | [mep-revit](../mep-revit/SKILL.md) |
| IFC geometry, service topology or metadata | [mep-ifc-authoring](../mep-ifc-authoring/SKILL.md) or [mep-ifc-mcp](../mep-ifc-mcp/SKILL.md) |
| Pump changes and electrical input, water, IFC, daylight and fire analysis | [Discipline workflows](references/discipline-workflows.md) |
| Room and floor layouts, case reuse, outlet revision, HVAC handover and field logs | [Room systems](references/room-systems.md) |
| Interpreted HVAC packages, settings, replay and ADPI | [HVAC packages](references/hvac-packages.md) |
| Duct layouts, VAV schedules, airflow labels and AutoCAD revisions | [Drawing revisions](references/duct-drawings.md) |
| Native network analysis, pressure gaps, fittings and clashes | [Network evidence](references/duct-networks.md) |

## Execute, inspect and revise

Keep project inputs, runs and deliverables in the selected project. Only the
host sets `BSA_PROJECT_ROOT` and executable paths. Never run generators in
completed historical projects. For Setup, missing capabilities, trusted
providers and source reuse, see [Host and providers](references/host.md).

Follow [workflow review](references/workflow-review.md) for saved evidence,
execution blockers and requirement-level delivery review. For failed pump or
fan selections with sourced alternatives, use [catalogue recovery](references/recovery.md).
Recompute affected results after changes. Verify unchanged evidence before reuse.

Use [mep-delivery-check](../mep-delivery-check/SKILL.md) on the actual handoff.
Verify native reopening where required. DWG delivery requires AutoCAD reopening
and visual review of the actual plot. Reserve computer use for visual inspection
or a necessary interactive host step and identify it in the acceptance record.
Return the requested files, verified scope and outstanding checks. Leave design
acceptance to the reviewer. For coursework, distinguish preparation of the
requested files from any separate permission to submit them.

For MCP-only access, read a skill at `bsa://skills/{name}` or a task page at
`bsa://skills/building-services-design/references/{topic}` using the linked
filename without `.md`. Resolve repository guides, examples and benchmarks
against the installed BSA source root. Keep sibling skills in the skills tree.
