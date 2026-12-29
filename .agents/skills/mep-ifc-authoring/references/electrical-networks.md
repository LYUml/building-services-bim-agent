# Electrical devices, cable envelopes and studies

## Coordinate devices and straight cables

For electrical devices already defined in the common electrical schema, prefer the
coordination adapter documented in `docs/bim/COORDINATION.md` instead of retyping
electrical values into a separate BIM project. It converts centre XY to minimum-corner
envelope origins, propagates circuit/power/PF/source properties and checks saved IFC
against DXF and calculations. Its companion geometry must explicitly supply dimensions
and elevation. None are inferred from electrical ratings.

For straight electrical cable envelopes read `docs/power/THREE_PHASE_IFC.md`. Workflow
`three_phase_ifc` inherits an exact passing `three_phase` study and accepts explicit
saved ifc/binding inputs. Circular extrusions have executed native correspondence and
tamper tests. The retained swept-disk fixture fails mandatory solid checks. Do not
equate placed cable ports/bus anchors with connected electrical equipment. Gate the
same-study schematic explicitly through `requires_pass`. Conductor selection, bends,
physical connectivity, protection and viewer acceptance remain separate.

## Recompute from saved geometry

For geometry-driven electrical input revision use `bsa.three_phase_ifc_project`
(`docs/power/THREE_PHASE_IFC.md`). Derive a new snapshot from saved straight cable
lengths, preserve baseline electrical data/source kinds, recheck the derived project
against native IFC, and optionally recompute. Do not describe tolerated baseline length
mismatch as baseline correspondence success or reuse its old numerical result. Use
workflow `three_phase_ifc_project` for registered derivation and a fresh solve.
Connected electrical installation remains pending.

For a model-driven study in a plan, declare `three_phase_ifc_project` with baseline
project, saved ifc and binding, and supply `--three-phase-python` at execution. It must
pass geometry and new numerical targets before consumers proceed.
`three_phase_regulations`, `three_phase_ifc` and `three_phase_drawing` inherit the
derived project/study pair. No replacement inputs. Require same-producer rule gates
before drawing. See `docs/power/THREE_PHASE_IFC.md` and the existing Hong Kong runner
`--ifc-driven`. Synthetic conditional passes do not prove full assignment or code
acceptance.

## Reconcile explicit links across revisions

For explicit saved electrical connection graphs use `bsa.three_phase_topology` or
workflow `three_phase_topology` (`docs/power/ELECTRICAL_IFC_TOPOLOGY.md`), reusing
actual IFC4 nested ports and relationships. The separate
`author_three_phase_topology_fixture.py` creates sourced synthetic common-node board
boxes only. Preserve full selected-system/port coverage, unique nesting ownership and
exact directed relationship counts. Positions alone do not prove links. Physical
terminals, internal busbars, individual conductors, protection and installation
acceptance remain pending.

For electrical model revisions, retain exact IFC and geometry-binding identity across
derived numerical producer, geometry/topology checks and drawing gates. Matching
coordinates/graph do not make separate revisions interchangeable. Identical byte copies
are supported. Altered bindings require a deliberate fresh producer/check chain. Current
delivery verifies `three_phase_model_bindings`, preserving pending physical and
engineering acceptance.

## Add and recheck obstacle boxes

Use `ifc_obstacles` for explicit source-linked metre-IFC4 obstacle boxes without
inventing water-route input data. It reuses `obstacle_boxes`, preserves original STEP
entity records and validates saved box solids. The combined model is a revision. Refresh
its electrical binding and numerical study before `three_phase_coordination`/drawing
gates. Preserve contact/overlap/coverage failures. No broad cable-joint waiver is added.
Read `docs/power/CABLE_COORDINATION.md` for tested scope and source assumptions.
