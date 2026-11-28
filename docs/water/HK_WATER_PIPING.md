# Hong Kong air-conditioning water piping

The `hk-hvac-water-2026.11.08` pack implements selected conditions from [EMSD BEC 2024](https://www.emsd.gov.hk/beeo/en/pee/BEC_2024_ENG.pdf), clauses 6.9.1–6.9.3, printed pages 26–27 / PDF pages 32–33. The official PDF SHA256 matches the existing BEC source cache. Scope, edition and prescriptive-route selection need explicit sourced project decisions. These are air-conditioning water-piping checks, not general domestic water rules.

The pack separates the diameter bands, fixed/variable flow velocity limits, distributed friction limit and required variable-flow pump control alternatives. Small-pipe checks do not silently apply the large-pipe friction limit. Unsupported/missing input units, values, control evidence or source files cannot pass.

```powershell
.venv/Scripts/python -m bsa.water_pipe_regulations examples/regulations-hk-water/network.json --basis examples/regulations-hk-water/bases.json --pack regulations/hk/hvac-water-2026.11.08/pack.json --sources runs/hk-regulation-sources --out runs/new-water-rule-check
```

The adapter recomputes the original circular-tree network with the existing pinned `fluids` Darcy/Colebrook implementation. It derives each segment's velocity and distributed friction per metre, excluding fitting losses and elevation from that metric. It requires exact segment basis coverage and prohibits supplying replacement numeric velocity/friction values. Results retain input hashes, the fresh hydraulic report hash, bound facts and segment-level regulatory comparisons. Hydraulic pressure/velocity failures remain failures even when the selected regulatory comparisons pass.

`code_diameter` is a separately sourced classification in mm. It is not silently equated to the hydraulic internal bore used in network calculations; the agent must establish the actual project/product interpretation from evidence. `flow_mode` and, for the variable-flow large-pipe branch, `pump_control` also need sourced evidence. Supported control categories are `variable_speed` and `multiple_duty_fixed_speed_staged_by_demand`. This checks a declared control scheme, not installed pump operation. Density/viscosity, roughness, flows, route lengths and diameter evidence remain engineering inputs requiring review.

All examples are synthetic. `docs/evidence/hk-water-piping` retains a passing baseline, a high-flow failure and a low-pressure case where selected rules pass but hydraulics fail. Tests cover the exact diameter and numerical boundaries, both pump-control alternatives, invalid/missing data, source changes and attempts to override computed metrics.

Workflow kind `water_pipe_regulations` takes `project`, `basis`, `pack` and `sources`. A downstream `network` task can declare `requires_pass` on it; preflight requires identical network input bytes, including through intermediate prerequisites. Coverage review recognizes this scheduled adapter. Other network authoring/optimization consumers are not automatically bound to checked geometry or revised dimensions. Looped hydronic circuits, operating-point/control performance, 6.8 variable-flow applicability, complete HVAC clauses and full regulatory conformity remain pending. The updated planning catalog `regulations/hk/coverage-2026.11.09.json` lists this additional HVAC module; its predecessor remains unchanged for reproducible historical evidence.


## Workflow evidence

`docs/evidence/water-pipe-workflow` contains official-source positive and low-pressure synthetic plans and runs. The latter retains a failed rule-adapter task and skips its downstream network task. Each archive excludes the official PDF; restore the pinned source beside its plan before rerunning with `python -m bsa.workflow execute plan.json --out new-run` (see the CLI help for the execution subcommand). Input identity and native/visual acceptance remain separate: this milestone does not bind CAD/BIM authoring to water-rule results.


### Saved IFC producer

A `water_pipe_regulations` task may instead specify `depends_on` on an earlier `network_coordination` task, omitting `project`. It verifies the producer's saved artifact hashes and original model/binding identities, reopens and reconciles IFC ports/route length/internal diameter, then recomputes the derived hydraulic network for the rule checks. An unsuccessful producer blocks execution; replacement project inputs are rejected. This supports the existing circular-tree geometry subset, not arbitrary IFC or optimized-network producers. Code-diameter classification and pump-control evidence remain separate sourced inputs. Further CAD/plotting and modified downstream geometry still need their own correspondence checks.

`docs/evidence/ifc-water-regulations` retains an actual saved-IFC negative high-flow example and a separately staged synthetic 0.1 L/s positive example. The negative producer fails hydraulics and its regulatory task remains pending. The positive producer and scoped rules pass; complete engineering and legal acceptance remain unresolved.


### Regulation-aware finite selection

`python -m bsa.water_pipe_design examples/regulations-hk-water/network.json --catalogue examples/regulations-hk-water/catalogue.json --basis examples/regulations-hk-water/bases.json --classifications examples/regulations-hk-water/classifications.json --pack regulations/hk/hvac-water-2026.11.08/pack.json --sources runs/hk-regulation-sources --out runs/new-regulated-search` enumerates every allowed catalogue combination within the existing explicit search bound. Each option requires its own sourced code-diameter classification; hydraulic internal bore does not silently determine it. All candidates retain derived input files, fresh hydraulic calculations and rule comparisons. Selection minimises the supplied length-weighted material score only among candidates passing both hydraulic targets and scoped rules. It reruns the selected candidate and records artifact hashes. No qualifying candidate means no selection, including when official sources are missing.

The synthetic example retains D25 hydraulic/rule failure, D32 hydraulic success but rule review, and D40 passing both. Evidence is in `docs/evidence/water-regulated-design`. These are test sizes/material points, not product availability or costs. Route, demands and local K remain fixed assumptions; equipment control, fittings, installed geometry, other clauses and full acceptance remain unresolved. This standalone search does not yet author the selected IFC or integrate with a workflow task.


### Selected model revision

`bsa.regulated_water_model` connects the finite search to the existing straight-route IFC revision tools. Required CLI flags are `--network`, `--model`, `--binding`, `--catalogue`, `--geometry`, `--basis`, `--classifications`, `--pack`, `--sources`, `--out`. For the retained example use network/model/binding/catalogue/geometry from `examples/water-riser`, `riser-bases.json` and `riser-classifications.json` from `examples/regulations-hk-water`, and the HVAC water pack/cache above.

Geometry filtering retains rejected options. Remaining candidates undergo hydraulic and rule checks; the selected diameter revises a separate source model while preserving fixed endpoints and stable object/port identities. Saved IFC geometry is reopened and reconciled, then hydraulics and rules run again from its derived network. The final pressure budget must match the ranked candidate. No feasible candidate produces no selected model. Original inputs and baseline IFC remain retained.

Actual synthetic evidence is in `docs/evidence/regulated-water-model`: the four-size riser search selects D40, creates a new IFC and passes the scoped rechecks. Tests additionally verify that insufficient supply leaves no selected model. Scope remains supported straight circular pieces with supplied outside diameters and fixed route/K assumptions. Workflow registration is now available below. Product applicability, complete actual-project coordination, native plotted drawings and whole-project acceptance remain pending.


### Workflow selection through drawing

Use task kind `regulated_water_model` with `project` (network), `model`, `binding`, `catalogue`, `geometry`, `basis`, `classifications`, `pack` and `sources`. It registers the selected IFC and derived network as producer artifacts. Downstream IFC tasks use `depends_on`; a drawing can additionally require a passing `ifc_clash` task with `requires_pass`. Failed selection has no selected model and blocks dependent drawing tasks. Coverage review recognizes the selected rule pack; execution does not establish full compliance.

`docs/evidence/regulated-water-workflow` retains an actual synthetic three-task plan: selection/IFC revision, saved solid overlap and 50 mm clearance checks with explicitly sourced joint exceptions, then editable centreline DXF/schedule generation. All three tasks passed and workflow artifact integrity verified. The clearance and exceptions are synthetic test conditions, not regulatory limits. No native DWG or visual/plot acceptance is claimed. Restore the pinned PDF alongside the archived plan before rerunning `python -m bsa.workflow execute plan.json --out new-run`.


### Native schematic evidence

The selected workflow drawing was converted with `bsa.ifc_native`, `examples/water-riser/native-sheet.json` and the installed AutoCAD 2027 Core Console. `docs/evidence/regulated-water-native` retains the DWG/reopen logs, exported comparison DXF, actual PDF, render, native report and a separate hash-bound visual review. The native report's source DXF hash matches the workflow artifact. Saved DWG geometry/XDATA identity passed; the 1:50 reference expected at 50 mm measured 49.9957 mm on the A4 landscape PDF. Visual inspection found both segment labels legible, uncropped and nonoverlapping with the projection disclaimer visible.

This closes native save/reopen and visual plot checks for this synthetic centreline schematic only. It does not turn it into an installation drawing or establish real-product/full regulatory acceptance. The original automated report retains its pending visual flag; the subsequent visual-review record supplies separate evidence rather than rewriting historical results. Live user CAD documents were not manipulated; isolated Core Console sessions used generated copies with document-path guards.

### Independent unequal-flow tree

`examples/regulations-hk-water-branches` exercises three segments with distinct demands, lengths and elevations across 27 catalogue combinations. An actual official-source run selects D40/D25/D32 for trunk/A/B. Independent flow-area lower-bound checks and reordered-input tests confirm the selection and 1.2 L/s trunk sum. Evidence is retained in `docs/evidence/regulated-water-branches`. This verifies calculation/selection reuse; branch IFC authoring, looped hydronics, products and full acceptance are not established by this example.

### Saved connection topology

Native network reconciliation now verifies directed coincident links between route pieces and node-device ports, including coincident ports owned by the same junction. When the source model is supplied, the entire saved directed port-connection set must match it, without duplicate relationships. Duplicate device/port names and ambiguous inlet/outlet roles are rejected. Regression controls remove each saved riser connection while leaving geometry unchanged; each is rejected. This is explicit topology consistency, not detailed tee/reducer product geometry or acceptance of an arbitrary branched model.

### Branched saved-model adaptation

The unequal-flow example now includes an explicitly separate planar CHILLEDWATER IFC adaptation. Its skeleton derives geometry rather than duplicating numerical elevations. Actual regulatory selection revises three circular walls, preserves all six directed connections and rechecks saved native geometry and hydraulic results. CHILLEDWATER and CONDENSERWATER are now accepted IFC4 distribution-system categories and tested through native authoring/readback. The junction remains a declared placeholder envelope; this milestone does not establish detailed tee/reducer losses, return-loop topology, clash acceptance or native branch drawings. Historical domestic-water fixtures remain synthetic algorithm tests, not evidence of actual HVAC applicability.


### Finite junction face ports

Bindings can explicitly select `node_port_mode: same_elevation_connected_ports`. Node ports may occupy separate positions on the same device, but each route must connect to its actual coincident device port and share the node anchor elevation. Default mode retains coincident-node behavior. Saved IFC reconciliation checks the same geometry and full directed connection set. This abstracts a horizontal junction's internal loss into the already sourced aggregate K; it does not compute internal fitting friction or permit hidden elevation changes.

The branch example's `face-model.json` and `face-binding.json` place ports on the finite placeholder-junction/equipment faces. Derived lengths become 7.9/5.9/8.9 m; selection remains D40/D25/D32 with score 748.3. The earlier centre-port model fails actual solid/clearance tests. The face model has no solid intersections. Its 60 mm spherical exception policy fails 50 mm outside-region clearance; a separate explicitly synthetic 120 mm policy passes with nonempty outside-region checks. Both policies and failed/successful evidence remain in `docs/evidence/face-junction`. Increasing an actual project's clearance exception requires source justification: the synthetic passing policy is not a product or statutory approval. Detailed hollow tee/reducer geometry, installed access and full acceptance remain pending.


### Branch native drawing and clipping control

The saved face-port branch model now has a native DWG and visually reviewed XY schematic PDF. The initial 1:100 attempt passed reference-scale measurement but clipped text at the right boundary. It remains in `docs/evidence/branches-native/clipped.zip`. Native preflight now checks complete entity/text extents for straight diagrams as well as arcs/equipment, rejecting out-of-window labels before AutoCAD writes.

The separately regenerated 1:125 sheet uses an explicit larger window and 0.30 m model-space text (2.4 mm paper height). AutoCAD saved/reopened the DWG with geometry/XDATA identity checks; the expected 63.2 mm reference measured 63.2037 mm. The actual PDF/render was inspected: all three size/length callouts and projection disclaimer are legible and uncropped. Hash-bound visual evidence and native logs are retained. This remains a centreline schematic, not a detailed tee/equipment installation drawing or full regulatory acceptance.
