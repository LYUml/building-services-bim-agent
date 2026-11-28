# Straight electrical IFC correspondence investigation

Historical swept-disk investigation, 2026-11-10: **not a verified swept-disk integration**. The straight cable fixture passes saved IFC schema validation, but all eight actual cable/settings cases fail the mandatory Manifold solid check. No geometry correspondence, connected electrical installation or engineering acceptance is claimed. The adapter is not registered as a workflow task.

The author reuses pinned IfcOpenShell 0.8.5 (LGPL-3.0-or-later), its official API and ShapeBuilder swept-disk implementation, plus the existing Manifold 3.5.4 (Apache-2.0) checker. No replacement geometry engine is implemented. Existing upstream license attribution remains applicable. Official references: [ShapeBuilder](https://docs.ifcopenshell.org/autoapi/ifcopenshell/util/shape_builder/index.html), [IFC4 IfcCableSegment](https://standards.buildingsmart.org/IFC/RELEASE/IFC4/ADD2/HTML/schema/ifcelectricaldomain/lexical/ifccablesegment.htm), and [geometry settings](https://docs.ifcopenshell.org/ifcopenshell/geometry_settings.html). Online documentation describes newer versions too; installed versions and executed outcomes are recorded separately.

Reproduce with new output names:

```powershell
.venv/Scripts/python scripts/author_three_phase_ifc_fixture.py examples/three-phase-network/project.json --geometry examples/three-phase-network/cable-geometry.json --out runs/new-cable-fixture
.venv/Scripts/python scripts/probe_cable_mesh.py --ifc runs/new-cable-fixture/cables.ifc --out runs/new-cable-probe.json
.venv/Scripts/python -m bsa.three_phase_ifc examples/three-phase-network/project.json --ifc runs/new-cable-fixture/cables.ifc --binding runs/new-cable-fixture/binding.json --out runs/new-cable-binding
```

The last command for the default swept-disk fixture raises a solid-validation error; it must not be advertised as a successful command. The read-only probe completes even when all geometry cases fail: its process success means diagnosis completed, not geometry passed. Inspect each `accepted` field. It neither edits IFC nor repairs triangles.

[Executed diagnostic evidence](../evidence/pandapower/cable-mesh-probe.json) retains the original IFC hash, runtime versions, all cable GUIDs, edge/triangle statistics and failures under default settings, `reorient-shells`, `unify-shapes`, and `no-clean-triangulation`. These documented upstream options were exercised independently; none resolved the failure. Closed undirected edge counts and a plausible volume are insufficient to override orientation/solid rejection.

The fixture uses synthetic 40 m and 25 m straight paths and a 10 mm envelope radius. This radius is not conductor area, cable selection or manufacturer data. Ports are not externally connected; bus anchors are analysis correspondence references, not authored boards. The draft reader compares saved Axis, Body directrix, placed ports, system membership, world bounds/centroid/volume and project lengths. It rejects unsupported bends rather than approximating them by chords. Because native solid validation fails first, later checks are not yet positively validated. Length derivation into a new numerical study, revision invalidation, workflow gating, viewer review and real installation topology remain future work.

Next investigate the upstream swept-disk tessellation with a minimal reproducer, or evaluate the existing analytic extrusion path for genuinely straight cable bodies. Preserve this failing swept-disk case; do not relax tolerances or silently flip faces to obtain a pass.

## Verified straight extrusion correspondence

Follow-up 2026-11-10: the explicit `--body-kind extrusion` fixture reuses upstream ShapeBuilder.extrude with an IfcCircleProfileDef. It does not modify or repair the failing swept-disk output. Saved native circular extrusions pass all eight mesh/settings cases and the read-only correspondence check. [Actual extrusion probe](../evidence/pandapower/cable-extrusion-probe.json) and [saved-model binding](../evidence/pandapower/cable-extrusion-binding.json) record executed outcomes and input hashes.

Use a new output directory and add `--body-kind extrusion` to the author command above, then pass that directory's IFC/binding to the reader. The default remains the historical swept-disk reproducer. Both representations stay supported by the reader; swept-disk must still pass the same mandatory solid check.

The reader requires an unoffset solid circular extrusion profile, a proper rigid frame, perpendicular normalized extrusion direction and positive depth. It compares the actual extrusion end centres with the independent Axis, native mesh properties and placed ports. Ten actual saved-file tests pass, covering baseline and inclined/translated fixtures, displaced Body/port, changed calculation length/units/source bytes/model hash, oblique extrusion and hollow-profile rejection. Two mesh-diagnostic tests passed separately. No checks or tolerances were weakened.

This verifies straight cable geometry correspondence, not physical connectivity, authored distribution boards, cable selection, protection, bends, layout coordination, viewer acceptance or full regulatory coverage. The declared geometry source is hash/locator-bound; arbitrary source text is not automatically interpreted as a dimensional specification. Numerical calculations still consume their existing declared lengths, now checked against the saved IFC. Derivation of a fresh numerical project and workflow registration remain pending.

## Registered workflow and native execution

Workflow kind `three_phase_ifc` now inherits the exact passing `three_phase` producer via `depends_on`, with explicit saved `ifc` and `binding` paths. Replacement project settings are forbidden. Source geometry, model, binding and geometry helper code enter integrity tracking; saved numerical artifacts are checked before inspection. A drawing can require this task through `requires_pass`. Direct/transitive geometry or rule gates must use the drawing's exact numerical producer, and altered check artifacts block CAD invocation.

Reproduce from the synthetic example with new paths (do not author generated IFC into examples):

```powershell
Copy-Item -LiteralPath examples/three-phase-network -Destination runs/new-ifc-source -Recurse
.venv/Scripts/python scripts/author_three_phase_ifc_fixture.py runs/new-ifc-source/project.json --geometry runs/new-ifc-source/cable-geometry.json --body-kind extrusion --out runs/new-ifc-source/cable-fixture
Copy-Item -LiteralPath runs/new-ifc-source/ifc-plan.json.in -Destination runs/new-ifc-source/ifc-plan.json
.venv/Scripts/python -m bsa.workflow execute runs/new-ifc-source/ifc-plan.json --out runs/new-ifc-workflow --three-phase-python tools/pandapower-runtime/Scripts/python.exe --graphviz tools/freecad-1.1.4/FreeCAD_1.1.4-Windows-x86_64-py311/bin/dot.exe --autocad 'C:/Program Files/Autodesk/AutoCAD 2027/accoreconsole.exe'
```

The actual run in `runs/three-phase-ifc-native-workflow-v1` passed numerical study, saved IFC correspondence and native drawing tasks. DWG was independently reopened; the actual A4 PDF was rendered and visually inspected. Its 50 mm reference measured 49.995667 mm. The [retained execution/page evidence](../evidence/pandapower/cable-ifc-workflow.json) records this scope. A duplicate /PageMode PDF warning is retained; PDF conformance is not claimed. Full manual review remains pending and the workflow process consequently exits nonzero. The IFC is an external saved input; this workflow does not generate an installation model automatically.

Forty-two related tests pass: five new workflow cases plus saved geometry, existing three-phase rule/drawing gates, workflow and delivery regressions. New cases cover actual numerical/IFC execution, missing runtime, changed geometry, changed check artifact and direct/transitive unrelated-study gates. Skills route this operation while retaining physical installation, local-code and engineering limitations. Prior standalone-only notes above describe the earlier milestone.

## IFC-driven numerical project derivation

`bsa.three_phase_ifc_project` now snapshots original inputs and derives a separate electrical project from actual saved IFC straight-path lengths. It reuses the existing IfcOpenShell/Manifold inspection and pinned pandapower bridge; no geometry or power-flow engine is rebuilt. Only old numerical lengths may differ during extraction. Body/Axis agreement, native accepted solid, placed ports, classification/system identity and bus anchors remain mandatory. Extraction reports `geometry_correspondence_pass: false` when the old lengths differ; no failed baseline is relabelled as passed.

```powershell
.venv/Scripts/python -m bsa.three_phase_ifc_project examples/three-phase-network/project.json --ifc runs/three-phase-cable-extrusion-v1/cables.ifc --binding runs/three-phase-cable-extrusion-v1/binding.json --out runs/new-model-driven-project --python tools/pandapower-runtime/Scripts/python.exe
```

Outputs include immutable baseline/source/model copies, `route-lengths.json`, the new `project.json`, a fresh mandatory `derived-ifc-check.json`, optional `study/`, and `derivation.json`. Existing output paths are rejected. Original loads, impedances, current limits and supply data are preserved. Each line receives a distinct `length_source`; original general/current-limit sources remain. IFC, binding, geometry basis and extraction record become hash-bound project sources. Source kind follows the declared original geometry basis, so synthetic assumptions do not become measured installation facts. Repeated derivation creates new source IDs and retains prior source records.

Actual control execution in `runs/three-phase-ifc-recalculated-v2` replaced deliberately stale 80 m / 50 m numerical lengths with saved 40 m / 25 m geometry and reran upstream power flow. Load-B phase voltages changed from approximately [230.508, 230.356, 230.382] V to [230.723, 230.648, 230.664] V. [Retained evidence](../evidence/pandapower/ifc-derived-recalculation.json) records both native results and hashes. Seven derivation tests pass, including actual changed numerical results, failed-current-target preservation, immutable sources, snapshot tampering, invalid length-source references and repeated derivation; 28 related geometry/workflow/numerical tests also pass.

Omitting `--python` generates validated inputs but leaves numerical status pending. A numerical target failure remains fail, and the CLI exits 2; geometry success cannot clear it. This standalone derivation is not yet a registered workflow producer. A later workflow must consume the new project and fresh study together, not reuse the old study. Cable bends, alternate routing, equipment sizing, connected electrical BIM, code acceptance and full assignment completion remain pending.

## IFC-derived workflow producer

Workflow kind `three_phase_ifc_project` now registers the snapshot/derive/recompute operation. Its exact fields are `id`, `kind`, `project`, `ifc`, `binding`, with optional `requires_pass` and `description`. The baseline project and saved model/binding are explicit inputs; the numerical runtime stays an explicit `--three-phase-python` CLI option. Missing runtime leaves the producer pending without generating a project. Failed new numerical targets retain fail and block dependent rules/drawings.

The producer writes its new `project.json` and `study/` under its own task directory. `three_phase_regulations`, `three_phase_ifc` and `three_phase_drawing` inherit these two paths together through `depends_on`; they cannot substitute an old project or study. All producer files, including snapshots, geometry checks and fresh numerical results, are pinned before downstream use. Existing exact-producer rule/geometry gates still apply directly and transitively.

The existing Hong Kong three-scenario runner now supports `--ifc-driven`:

```powershell
.venv/Scripts/python scripts/run_hk_three_phase_demo.py --ifc-driven --source runs/hk-three-phase-sources/emsd-bec-2024.pdf --python tools/pandapower-runtime/Scripts/python.exe --graphviz tools/freecad-1.1.4/FreeCAD_1.1.4-Windows-x86_64-py311/bin/dot.exe --autocad 'C:/Program Files/Autodesk/AutoCAD 2027/accoreconsole.exe' --out runs/new-hk-ifc-suite
```

The runner authors only synthetic fixture geometry, stages deliberately stale numerical lengths, then executes derivation, fresh study, the selected official-source-backed Hong Kong rule and native drawing. Actual execution in `runs/hk-ifc-driven-native-suite-v1` passed the positive technical tasks and independently reopened DWG. Its actual rendered PDF was visually inspected: three bus boxes, two 40/25 m labels, phase values and scope notes are readable with no observed clipping; the 50 mm reference measures 49.995667 mm. Exceeded-rule and missing-basis scenarios generate no drawing directory. Full manual review remains pending; geometry-driven success does not establish real protective-device ratings or whole-project conformity. Duplicate /PageMode warnings remain recorded, without PDF conformance claims.

[Workflow/page evidence](../evidence/pandapower/ifc-derived-workflow.json) retains the actual scenarios, input/result correspondence, plot hashes and review scope. Six new tests cover executed scenarios, changed derived project bytes before rules, failed new current targets, missing runtime, rejected replacement inputs/runtime options and a fresh geometry consumer using the derived project. Prior standalone-only notes describe historical milestones. Connected installation authoring, physical cable topology, bends, sizing/protection and independent real-assignment completion remain unresolved.

The non-self-contained IFC plan example is now explicitly named ifc-plan.json.in: instantiate it as ifc-plan.json only after its generated model/binding exist in a staged run directory. Clean-checkout source/plan validation remains mandatory; no missing generated inputs are waived. The Hong Kong runner already stages complete executable plans.

Final related regression: 62 tests pass with zero failures/errors, including clean-checkout executable example checks. The renamed template was additionally staged with generated model/binding inputs and validated as a four-task plan with 14 source inputs. This is a scoped regression result, not a claim that every repository/native-runtime test passes.

For explicit saved cable-to-board relationship checking, see ELECTRICAL_IFC_TOPOLOGY.md and workflow three_phase_topology. It can gate the same derived numerical producer and drawing while preserving the distinction between a logical common-node bus graph and unverified physical electrical installation.

Supported 90-degree circular cable envelopes now extend the earlier straight-only scope: see CABLE_QUARTER_BENDS.md. The existing registered reader/derived producer uses true arc length with independent Body/Axis/native-solid and end-port-normal checks. General bends and complete electrical installation remain unsupported.
