---
name: mep-ifc-authoring
description: Create and revise source-linked IFC4 MEP envelopes, straight circular or rectangular duct walls, finite elbows and scoped tee assemblies with spaces, systems, ports, native geometry checks and scoped CAD drawings. Use for open BIM, model conversion, Revit readback, IFC, Blender, Rhino 3DM, DXF, gbXML, MOOSAS and air coordination drawings.
---

# IFC MEP authoring

Start from the requested change and the exact model revision. For a new model,
collect the source, units, origin, axes, dimensions, system IDs and port
directions. Mark assumptions separately. For a revision, retain the original
files, project UUID and the mapping between source IDs and IFC GUIDs.

## Choose a task

Read only the pages needed for this issue. For example, a wall opening needs
the authorised wall and service pair, while a duct reroute also needs the
affected pressure and clash checks.

| Task | Reference |
| --- | --- |
| Convert models, compare saved geometry and duties, or draw a coordination plan | [Model exchange](references/model-exchange.md) |
| Create IFC4, bind ports, inspect a saved model or check clashes | [Model and coordination](references/model-and-coordination.md) |
| Cut service openings, read MOOSAS rooms or produce concept facades and sections | [Spaces and openings](references/spaces-and-openings.md) |
| Place round walls, finite elbows or a single equal-bore tee | [Circular components](references/circular-components.md) |
| Revise rectangular straight ducts, verify bends or plot a route | [Rectangular routes](references/rectangular-routes.md) |
| Build tees, transitions or a local chain, including a rectangular-to-round STEP study | [Rectangular fittings](references/rectangular-fittings.md) |
| Convert a duct sheet to a backbone, integrate junctions or check caps and plenums | [Source networks](references/source-networks.md) |
| Export network outlines, GUID schedules or tagged sheets | [Network sheets](references/network-sheets.md) |
| Project pipe or duct segments, elbow routes or multiple views | [Route drawings](references/route-drawings.md) |
| Link PTAC, fan or pump results to the correct equipment | [Equipment properties](references/equipment-properties.md) |
| Convert a manufacturer solid, place ports or investigate a joint | [Product geometry](references/product-geometry.md) |
| Bind a three-phase study to device and cable geometry | [Electrical networks](references/electrical-networks.md) |
| Check cable bends, tangents and route drawings | [Cable routes](references/cable-routes.md) |

## Select a provider and verify the result

Use `bsa coordination list` and `bsa coordination providers` to check the task
and installed providers. For a supported common model, use `module_authoring`
with `ifcopenshell.bim-authoring` and pass its verified model to consumers.
Use [mep-revit](../mep-revit/SKILL.md) for native Revit work and
[mep-ifc-mcp](../mep-ifc-mcp/SKILL.md) for supported saved-model queries.

Reopen the actual output and compare geometry, ports, properties and identity
with the source. Keep logical connections separate from material contact,
clearance and performance. Recheck affected consumers on that same revision.
Use [mep-network-analysis](../mep-network-analysis/SKILL.md) for pressure and
[mep-electrical](../mep-electrical/SKILL.md) for electrical studies.

Follow [mep-delivery-check](../mep-delivery-check/SKILL.md) before release.
Record a model-specific viewer inspection for visual acceptance. For a DWG,
reopen in AutoCAD and inspect the actual plotted PDF. Report omitted geometry,
failed checks and outstanding engineering review.

For MCP access, read `bsa://skills/mep-ifc-authoring/references/{topic}` with
the linked filename minus `.md`. Resolve guides, scripts and examples against
the BSA source root. Keep project data in the host-selected workspace.
