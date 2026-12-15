# Physical HVAC joints

## Scope

`bsa_issue_plant` and `bsa_issue_room_air` check the two actual Revit ends on direct links during authoring and after reopening. On a standalone project with documented missing junctions, `bsa_connect_hvac` creates only the requested links and fittings in a fresh copy. The issuer and repair writer share [face checks](../../src/bsa/plant/_physical.py). A separate Revit process inventories all MEP elements in the saved copy. The [read-only comparison](../../src/bsa/plant/joint_check.py) cannot create or reconnect elements. Use `bsa_reopen_hvac` alone when judging a submission.

For an independently routed air layout, [author-air-network](ROUTED_AIR.md) compiles the original IFC and a project network into a new native model and drawings. Use the room and duct marks to compare revisions. This path covers specified round air services and keeps performance and wider coordination checks open.

## Automatic checks during issue

Use the normal [room air](IFC_ROOM_AIR.md) or [shared air](SHARED_AIR.md) command on a supported source model. No project authoring script, prior RVT, joint list or repair flag is needed. Both use the same [native author](../../src/bsa/plant/native.py). Supply the weather file named by the simulation brief. Keep outputs separate from every earlier issue.

```powershell
bsa coordination issue-room-air building.ifc brief.json --weather station.epw --out initial --revit $revit --runner $runner --autocad $autocad
bsa coordination issue-room-air building.ifc changed.json --weather station.epw --revise-from initial --out revised --revit $revit --runner $runner --autocad $autocad
bsa coordination issue-plant building.ifc shared.json --weather station.epw --out shared --revit $revit --runner $runner --autocad $autocad
```

1. The generated design specifies each run, both owners, connector positions, size, service and branch duty. Before saving, [the writer](../../src/bsa/plant/_feedback.py) checks every direct joint and the live parameter on each preset terminal. It can join two matching empty faces or restore a writable instance duty on a generated terminal in one transaction. The checks run again after regeneration and commit. Ambiguous faces, occupied ports, conflicting drivers, wrong geometry and protected elements stop the job. There is no nearest-neighbour fallback or change to the specified air demand.
2. The author reopens its own saved candidate. A separate Revit process then reads `host/Unissued.rvt` without changing any elements. The [comparison](../../src/bsa/plant/issue_audit.py) requires full coverage of the design and the observed inventory, opposing reciprocal faces, sizes and lengths, positive duties, direction, every terminal path to the intended unit, condensate continuity and grades, displayed schedule cells and the straight-run interference screen. A mismatch withholds `Air.rvt`. A failed issue may retain diagnostic files. Only an issue with its final manifest is ready for further review.
3. Inspect `reopened.json` under `placement.feedback` for actual corrections and `NativeReview/check.json` for the independent inventory. `issue.json` binds the check to the model, design and both readbacks. Preserve all of these for replay. A new split issue with `revise_from` rechecks the preceding evidence again before delivery. Use a fresh directory and retain the previous issue for rollback.
4. Check performance, literature limits, actual service space, clearance outside the straight runs and the AutoCAD plots independently. A verified connection record says nothing about field delivery or product approval. A split revision with pending wind, cooling rating or low fan evidence stays on hold.

### Development checks

With the dedicated Revit host paths set in `BSA_TEST_REVIT` and `BSA_TEST_PYREVIT`, run the following from the installed development checkout.

```powershell
python -B -m pytest -p no:cacheprovider -q tests/test_plant_feedback.py tests/test_plant_placement.py
```

Both host tests ran in the 43 passing cases. In a three-storey fixture the test disconnected one terminal and assigned zero flow to a different one before saving. The writer restored the pair and raised the duty from 0 to the specified 710 m³/h in one transaction. Independent readback found 224 ports, 112 physical pairs, 24 directed traces, 56 duct and 24 terminal flow cells, zero open ports and zero warnings. Moving one family target 2 mm in the negative test stopped the job before the first duct and produced no issued RVT.

The KIT Institute shared-air development replay used the source IFC, named floor brief and weather through `bsa_issue_plant`. The independent Revit capture contained 400 ports in 200 pairs, all 42 terminal paths and 142 matching schedule flows. No corrections, open ports, zero assignments on active terminals, straight-run overlaps or Revit warnings were observed. A further `bsa_reopen_hvac` read the same RVT. The read-only `bsa_review_plant` replay covered 204 elements, 34 openings, 942 drawing texts, eight simulation cases and 21 report pages. AutoCAD reopened M-101, M-501 and M-601. The operator inspected all three plots. The selected simulation predicted 21,807.21 kWh of annual electricity for the specified scope and at most 9.25 occupied hours outside the temperature limits in any room. Field air delivery and equipment approval remain open.

The split regression used four offices on a different KIT storey. The operator supplied the same IFC and EPW in both calls to `bsa_issue_room_air`, changing only the assumed headcount in room 201 from three to seven in the second brief. Both rounds used the built-in author. There was no manual model intervention. The second call passed `revise_from` and preserved the original manifest and checked files.

| Reopened design or model result | First issue | Changed occupancy |
|---|---:|---:|
| Room 201 cooling duty, W | 2,135 | 3,056 |
| Required outdoor air, L/s | 22.39 | 42.39 |
| Supply and return, L/s each | 145 | 263 |
| Branch diameter, mm | 254 | 355.6 |
| Indoor and outdoor units | FDXM35F9 / RXM35R9 | FDXM50F9 / RXM50R |
| Outlet | OMNI24 | TMS24 |
| Liquid and gas line, m each | 3.42 | 3.19 |
| Condensate fall, mm | 57.8 | 41.2 |
| Room 201 occupied comfort compliance | 90.75% | 90.05% |
| Four-room annual model electricity, kWh | 10,534.83 | 10,876.82 |

The other three installations were retained. No degradation was found in their replayed coverage, loaded air, comfort or unmet hours. Both revisions had 40 reciprocal pairs, eight directed terminal paths, four condensate routes, 16 matching airflow cells, zero open ports, zero assigned-but-zero active terminal flows, zero straight overlaps and zero Revit warnings. Both went through fresh AutoCAD reopen and visual plot inspection on M-001, M-101, M-102 and M-501. The printed M-501 note bounding box previously overlapped a divider by 0.07 mm. After repositioning, the printed clearance on the initial issue was 6.95 mm.

The air quantities are design and model values. The annual result is simulated. Existing balanced outdoor air requires site confirmation. The change disposition holds for wind and discharge evidence and the cooling rating basis. These are development runs on seen architecture. None counts as a new comparison or a construction approval.

## Run in a project workspace

Start with a same-release local RVT, the host paths provisioned at setup and a fresh folder under the explicitly selected project root. Preserve the original RVT for rollback. The following example assumes the user has selected the project root in the host environment.

```powershell
$root = $env:BSA_PROJECT_ROOT
$hosts = (Get-Content .\.bsa\setup-result.json -Raw | ConvertFrom-Json).floor_hosts
& .\.bsa\venv\Scripts\bsa.exe coordination connect-hvac "$root\design\Source.rvt" "$root\design\Intent.json" --out "$root\connections" --revit $hosts.revit --runner $hosts.runner
```

The MCP call takes `model`, `intent` and `out` as workspace paths. An illustrative row follows. Substitute the actual hash, mark pair, shared coordinates, classification and type from the project. The reference must identify the design authority for the connection. Never infer connectivity from proximity.

```json
{
  "schema": "bsa.hvac-joints/1",
  "basis": "Example routing drawing, junction E7",
  "model_sha256": "<lowercase SHA-256 of the source RVT>",
  "joints": [
    {
      "id": "E7",
      "members": ["Supply-04", "Supply-05"],
      "point_m": [1, 2, 3],
      "classification": "SupplyAir",
      "system_type": "Supply Air"
    }
  ]
}
```

- Each mark must be unique. Supply two owners or three for a tee. Coordinates select one free end per owner within 0.1 mm. The ends must coincide within 0.001 mm. At least one straight run must supply the exact system type. Pinned, grouped, ambiguous, incompatible or occupied ends cannot be used.
- Supported service classifications are `SupplyAir`, `ReturnAir`, `ExhaustAir`, `OtherAir`, `OtherPipe` and `Sanitary`. A service type such as refrigerant liquid remains distinct from the gas line even when both have the same broad classification.
- Revit routing preferences govern stock fittings. A tee requires a unique through pair. A change in profile area along one axis needs a transition. The direct connection path is for opposed, matching device faces only. The sanitary face screen allows a small angular difference at a sloping pipe. Check actual gravity fall and receptor direction separately.
- A documented equal-diameter perpendicular round bend may carry `round_elbow` with `basis`, `radius_mm` (centreline), `tail_mm` per end and `minimum_straight_mm`. The positive inside radius and 3 mm numeric geometry floor are modelling restrictions. Obtain actual allowable radii, joints, clearance, pressure losses and fabrication limits from the project. The generated constant-section Revit family has a swept body and connectors on its end faces. Its dimensions are fixed for that profile and orientation.
- For two competing air bends only, add `max_pullback_mm` and `offset_angles_deg` to both specifications. The solver tries common permitted angles (5° through 85°) in descending order so that pullback is limited. The solver preserves the outer fixed ends, section and specified radii. It computes tangent length as radius times the tangent of half the turn angle, then adds the tail. It checks the straight lengths and nominal barrel intersections before authoring. Both bends and their intervening run commit together. No offset permission applies to gravity or refrigerant pipes.

## Review the evidence

Inspect `Intent.json` and `plan.json` together. The first retains the source. The second records the chosen ports, resolved angles and face positions, or the straight needed and available at a held end. The writer splits failed commit groups until the failing work is isolated. `work/edit.json` preserves failure events, generated identities and any automatic transitions. `before` and `after` contain independent whole-model captures, overlaps and continuity findings. `connections.json` identifies changes to native flow displays and verifies the endpoints against the planned faces. It rejects one-sided references, wrong owners, unexplained fittings, off-axis cuts and changed design assignments.

`connect.json` records the input and output hashes. Exit code 2 and `review` withhold the output when a request is unresolved. A working file may exist for diagnosis. Discard that candidate and rerun the corrected design from its source to roll back. Exit code 0 and `connected` promote `Connected.rvt` for the requested scope only. Check the full network for other open ends, lost duties, altered pressure requirements, changed schedules, actual interferences and unresolved warnings. A straight-run witness omits fittings, plant, insulation, supports, architecture and linked files. Recalculate the affected circuits and reissue documentation before use. No result here approves construction.

## Recover missing duct transition marks

Use [reopen-hvac](COORDINATION_TOOLS.md#reopen-a-standalone-hvac-submission) or `bsa_reopen_hvac` to inventory blank duct fittings. Where any exist, `unmarked-fittings.json` records proposed marks, the physical port and adjacent mark on each side, the sections in mm, shared coordinates in metres and the reasons for withholding other names. The inspection leaves the model unchanged.

During [reconcile-airflow](COORDINATION_TOOLS.md#reconcile-terminal-airflow), including staged work, BSA recomputes the list from the exact input after any approved joint edits. It names a native two-port transition only when there is a change in section, one identified service, two uniquely marked neighbours and a reciprocal joint on each side. The faces must agree in position, section and orientation. A duct fitting supplies the parent mark when paired with a rigid duct. Between two rigid ducts the first mark in case-insensitive order supplies it. Parent port 3 of `J-5` gives `J-5-T3`. An occupied mark, ambiguous service or unproved part stays pending. Existing names are preserved.

Compare `fitting-marks.json`, `work/edits.json` and `reconcile.json` with the before and after captures. Reopening must recover the same neighbours, owner identities, ports, sections and marks. A mismatch withholds the candidate. Mark recovery alone cannot resolve an open end, establish equipment capacity, confirm a flow or approve a shop detail. Verify affected tags, other schedules and externally issued sheets separately.

## Recover air controls during design

Use `bsa_reconcile_airflow(model, duties, out, stage_presets=True)` or add `--stage-presets` to the [reconciliation command](COORDINATION_TOOLS.md#reconcile-terminal-airflow) when a project schedule covers the full active air inventory but routing is still in progress. Use the SHA-256 of the exact working RVT. Keep the source model and the schedule. The flag requests an editable development copy at `work/Candidate.rvt`. The command deliberately returns `review` (CLI exit code 2), including for a closed test model. It cannot issue a final RVT, drawing or performance report. Check that `presets.json` and its matching receipt hash exist before interpreting a run. The default issue checks remain strict.

Start with the regular `bsa.air-duties/1` terminal definition. This mode excludes downstream pressure, drainage and comment revisions. Only include this optional object if the source explicitly identifies passive devices without MEP connectors or approves converting fixed equipment quantities to calculated totals.

```json
{
  "stage_controls": {
    "basis": "Identify the approved terminal schedule and equipment control decision",
    "passive_transfers": ["Transfer-01"],
    "calculate_from_terminals": ["Fan-01"]
  }
}
```

Every active terminal needs one declared equipment mark and service. A compatible equipment face must exist even where a physical path is missing. Crossed roots, one-way references, mixed services, ambiguous families and inconsistent terminal sums stop the edit. Only listed loadable equipment families with all their instances in scope, no associated flow controls and matching existing preset totals can change. A passive transfer mark must identify exactly one terminal without any service connectors. Its free area, pressure difference, attenuation and actual airflow remain unverified.

A family reload may consolidate Revit system instances. The comparison permits only a complete consolidation onto a surviving system of that same physical component, with unchanged service types, geometry and physical references. It rejects a shared logical ID across separate components. Inspect `components.json` before the change and `presets.json` afterward. Read the assigned duty, live model quantity and directed equipment path separately. A local reading can agree while another branch is open. Check every reported disagreement on a closed tree and every unverified terminal. Revit calculations do not substitute for site measurements.

The connection and airflow edits can run in a single call. Pass `intent` to `bsa_reconcile_airflow` with the model, duties and output folder. Bind both JSON files to the original model. The first operation runs the physical connection workflow above, then a separate process checks the reviewed model before any family changes. Use this command in the same shell as the connection example.

```powershell
& .\.bsa\venv\Scripts\bsa.exe coordination reconcile-airflow "$root\design\Source.rvt" "$root\design\Duties.json" --intent "$root\design\Intent.json" --out "$root\staging" --stage-presets --revit $hosts.revit --runner $hosts.runner
& .\.bsa\venv\Scripts\python.exe benchmarks\plant\check_staging.py "$root\staging"
```

In normal mode omit `--stage-presets` and the `stage_controls` block. An incomplete joint revision stops before any airflow edit. Staging may proceed on a partial result only if there are verified joints and no audit faults. Check `connections/connect.json`, the matching capture, joint audit and new working file. Any unexpected change prevents handoff. Preserve each source and output directory to compare revisions. To undo a trial, return to the original and its matching schedules.

If needed the writer adds an itemized native terminal airflow table, using the same Revit fields as the plant issuer. Reopen and inspect the formatted cells alongside the instance, assigned and live flows. Stale design text still needs a separate revision. The [independent development check](../../benchmarks/plant/check_staging.py) requires explicit L/s for each terminal and a source checkout. It reads the saved evidence without BSA imports, tests each reference in both directions and follows each terminal to its specified equipment. It compares the actual sets of traced and closed terminals as well as their counts. It cannot approve an incomplete model or substitute for an independent host reopen.

## Interacting round bends

A trial offset can consume the same straight as a second pair. The [offset search](../../src/bsa/plant/joint_offsets.py) groups these decisions by shared runs. It considers only the permitted angles and travel distances declared on both bends. It reserves the actual takeouts and remaining straight at both ends. If two alternatives need the same bend, it tries moving only one pair and retaining the normal turn next to it. A reversed duct, a short straight or a detected straight overlap rejects that combination. The first feasible set in deterministic search order wins. The search is bounded at 1,024 combinations per group. A limit or an exhausted search leaves an explicit hold in `offset_search`. Normal bends still require sufficient length in the final plan.

Inspect `plan.json` for the number of alternatives tried, rejection reasons, first witness and selected junction IDs. Interacting moves share a transaction. Reopened verification rejects a partially installed group and checks all edited straights without exemptions. This procedure makes no optimality, loss, insulation or installation claim.

### Chain replays

Ran the combined MCP operation again from the original two development RVTs and matching duties. Compared with the residential rectangular-turn case, the new residential trial specified a common geometry rule for equal-diameter perpendicular round air bends. It used 0.75 diameter radius, 5 mm tails, 10 mm minimum straight and permitted 45°, 30°, 15°, 10° or 5° offsets with at most 150 mm pullback. The school retained its trial sections and added a 60° choice alongside 45°. These are inputs to geometric development tests. They do not supply product or performance evidence.

| Quantity | School | Residential |
|---|---:|---:|
| Verified joints | 390 → 392 of 405 | 395 → 422 of 429 |
| Open service ports | 30 → 26 | 68 → 14 |
| Straight overlap witnesses | 102 → 100 | 44 → 16 |
| Unique paths to the specified equipment | 309 → 311 | 67 → 87 |
| Terminals on closed trees | 307 → 309 of 351 | 64 → 80 of 94 |
| Closed ports / duty discrepancies | 3,812 / 0 | 1,172 / 0 |
| Reopened air schedule matches | 351 | 94 |
| Remaining nonpositive air ports | 88 | 11 |
| Revit warnings after the airflow change | 82 | 47 |

On the school model, two three-bend groups could each retain one ordinary elbow after changing the adjacent pair. The residential search admitted eight groups of four interacting bends. One group succeeded on the ninth try. Another exhausted 24 combinations against a refrigerant liquid line and was held. Six residential joints were held at planning, one during placement. Both models retained every previously closed terminal in the [independent audit](../../benchmarks/plant/check_staging.py). The 56 other active terminals, 23 passive transfers and incomplete networks still block issue. No final drawing or performance result is claimed.

The private `reconcile.json` SHA-256 digests in table order are `306516870ddf0b2aead51f42565fad25951dc98c1db66270f6bf00ec88b3a4ef` and `b2afc35d0b645736abdb9a0b7729f1f9936e972d5f7388657aaaf8631dd19866`.

## Native rectangular turns

The [reopen check](COORDINATION_TOOLS.md#reopen-a-standalone-hvac-submission) compares the physical outline of each rectangular connection. At a direct duct-to-device joint, a 400 by 150 mm end and a 150 by 400 mm end require transverse width axes and opposing face normals. With parallel width axes those dimensions conflict. The check applies again after the model is saved. A change of local axis names provides no permission to rotate equipment or resize an existing opening.

For a 90° rectangular duct bend add `rectangular_elbow` to the joint row in place of `round_elbow`. Use a project-specific `basis`, `radius_mm` to the centreline, `tail_mm` per end and `minimum_straight_mm`. The section must be constant. The solver checks both local width axes so it can distinguish a horizontal turn from a turn about the other section axis. It rejects twisted sections and nonpositive inside radii. The solid represents the nominal duct envelope. Allow separately for wall thickness, insulation, fabrication tolerance, joint hardware and access.

To permit movement along the two outer runs add a positive `max_translation_mm` to **both** bends. For two right angles on one intervening duct the solver preserves both outer end faces. It translates the middle run parallel to itself by the smallest amount needed for the new fittings. A U turn lengthens both outer runs. An S turn borrows available length from the longer side. Insufficient residual length or a detected straight overlap blocks the move. The two fittings and changed run share a subtransaction. Inspect `offset.faces`, `pullback_mm` and `extension_mm` in the plan. A straight overlap screen cannot exclude clashes at corners or with other trades.

The native writer sweeps a rectangular profile, creates connectors on the actual end faces and checks their roll and section before connecting. A new Revit process checks the opposing axes, width, height, positions, reciprocal references and every retained original element. Use the same `bsa_connect_hvac` or combined reconciliation entry as above.

### Residential comparison

Started again from the same development RVT and design duties as the residential control below. The trial specified a centreline radius of 0.60 times the in-plane dimension, 10 mm tails, 15 mm remaining straight and at most 120 mm translation. These are geometry trials only. The source set-out table had already identified the lack of space. Product and loss data, service access and clearances are unverified. The trial used 400 × 150 mm and 400 × 100 mm ducts. Of 40 turns, 14 fit without translation, 24 in pairs with 55 mm translation and two remained on hold. The full call produced the following results.

| Reopened quantity | Earlier control | Rectangular turns |
|---|---:|---:|
| Verified joints out of 429 | 361 | 395 |
| Open service ports | 136 | 68 |
| Straight overlap witnesses | 78 | 44 |
| Revit warnings after the airflow edit | 47 | 47 |
| Verified terminal schedule values out of 94 | 94 | 94 |
| Unique paths to designated equipment | 45 | 67 |
| Terminals on closed trees | 42 | 64 |
| Closed air ports / disagreements | 516 / 0 | 756 / 0 |
| Air ports with missing or nonpositive duty | 187 | 73 |

The [independent check](../../benchmarks/plant/check_staging.py) agreed on every active terminal. The 22 additions preserved all prior closed paths. Four original turns already worked with stock routing, so the net gain was 34 joints. Airflow regeneration cleared 53 missing-output warnings. The remaining 47 include 27 condensate calculation warnings and 20 sketch-axis warnings. The private receipt SHA-256 is `f4fba6afdcf18e491bde101a02fbc1ba23c29f9c81795f9eaa148bbbe737d629`. All job hosts exited. The case remains under review.

## Terminal control replays

Two development replays started from unchanged copies of the earlier change submissions and their design records. Each used one `bsa_reconcile_airflow` call with the design joints, explicit duties and staging enabled. The joint and schedule inputs were prepared for these cases. The operation requires no additional host script. This measures recovery of an existing issue. It does not test autonomous generation from an architectural model.

| After independent Revit reopen | School | Residential |
|---|---:|---:|
| Verified joints / requested | 390 / 405 | 361 / 429 |
| Equipment with balanced scheduled volumes | 82 | 27 |
| Active terminals at zero before control revision | 351 | 42 |
| Positive instance, preset, port and schedule matches | 351 / 351 | 94 / 94 |
| Unique directional paths to the specified equipment | 309 | 45 |
| Terminals on closed, fully checked trees | 307 | 42 |
| Ports on these trees / duty discrepancies | 3,780 / 0 | 516 / 0 |
| Active terminals outside closed trees | 44 | 52 |
| Passive transfers without service ports | 0 | 23 |
| Remaining open ports, all services | 30 | 136 |
| Air ports with nonpositive model flow | 102 | 187 |
| Revit warnings before → after control revision | 82 → 82 | 80 → 47 |
| Remaining straight overlap witnesses | 102 | 78 |

The school gained an itemized schedule. Its 23 terminal families were processed, and Revit consolidated 31 numbered system identities affecting 769 ports. Incomplete components fell from 41 to 29. The residential run preserved the existing table and changed the approved controls on 27 pieces of equipment across 13 families. Its 91 incomplete components remained incomplete. Positive model values alone cannot clear physical gaps.

The first path comparison found 323 school and 53 residential routes reported by the design tool. In each disputed path an intermediate fitting offered more than one direction back toward the equipment, even though only one equipment port was reachable. After the change, the design and independent checks agreed on all terminal identities and totals in the table. The 14 and 8 ambiguous paths are pending. The read-only check consumes the separate native captures and cannot modify or approve the candidate. Neither run promoted an RVT or issued sheets. No results from this development work change the sealed trial.

The SHA-256 digests of the final private `reconcile.json` receipts are `cf84eaa266e47a630a37fac9be1acad9c3b5df2c6411ce4dbab32ccaaf24ab4e` for the school and `f83d49c2a302e24b62d75a7abfec77ec64f0f589e7719664c0fd7efe387a7b45` for the residence.

## Development replays

Run the offline contract, fault and rollback cases with `python -B -m pytest -p no:cacheprovider -q tests/test_hvac_joints.py`. The dedicated `tests/test_plant_placement.py` test also accepts host paths through `BSA_TEST_REVIT` and `BSA_TEST_PYREVIT`. A displaced terminal stopped the live negative control before routing.

On Revit 2027.3, both default MCP issue paths ran from existing KIT Institute IFC, brief and EPW fixtures, without project-specific authoring scripts. A subsequent `bsa_reopen_hvac` used a different process. The two cases are selected design scopes in the same building.

| Default issue | Reopened ports | Traced terminals | Native drawings | Performance pages |
| --- | ---: | ---: | ---: | ---: |
| Room units, 4 rooms | 80 | 8/8 | 4 | 24 |
| Shared air, 17 zones | 400 | 42/42 | 3 | 21 |

Both had zero open ports, continuity faults, straight overlap witnesses and native warnings. All seven AutoCAD plot exports were viewed. Layout, dimensions, schedules and primary geometry were visible. The parser flagged duplicate PageMode metadata. Report checks included page bounds and embedded model and drawing hashes. This is a model and output regression. Installation conditions, measurements and the full building remain outside this result.

The two cases below used development copies of retired submissions from the [independent study](../../benchmarks/independent-hvac/RESULTS.md). Stored design networks and junction registers were mapped to the JSON contract. Model creation from raw architecture was not part of those repairs. The branch geometry assumptions are private design trials.

| MCP connection replay | Verified / requested | Open ports before → after | Straight overlaps | Revit warnings | Positive duty paths to equipment |
| --- | ---: | ---: | ---: | ---: | ---: |
| School | 390 / 405 | 810 → 30 | 541 → 102 | 82 → 82 | 0 → 0 |
| Residential | 361 / 429 | 888 → 136 | 331 → 78 | 153 → 80 | 0 → 13 |

The school stock control failed all 405 elbows. Using the trial radii installed 348. Allowing 42 paired offsets installed 390, leaving 13 length holds and two failed size-changing turns. All 351 air terminals still read zero. The residential run verified 138 device links, 193 bends and 30 tees including 20 additional automatic transitions. It used 16 paired offsets. There were 21 preflight and 47 native holds. Terminals with a positive assignment but zero readback increased from 35 to 42. This regression blocks an airflow claim. Neither run promoted a model. The per-joint audits had no unexpected changes outside the permitted edits and reported calculated display changes separately.

The two private `connect.json` SHA-256 digests in table order are `8c34e9003bf2bb322e9e472edc7e4fb97649d786585a237aa59c05086e7427a8` and `dc45b327416966a71052288592f28700d7b5cc3be07333cab197e299fec66df4`. Source files, generated models and detailed project logs remain outside the repository. The earlier scores are unchanged.
