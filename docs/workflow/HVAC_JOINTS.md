# Physical HVAC joints

## Scope

`bsa_issue_plant` and `bsa_issue_room_air` check the two actual Revit ends on direct links during authoring and after reopening. On a standalone project with documented missing junctions, `bsa_connect_hvac` creates only the requested links and fittings in a fresh copy. The issuer and repair writer share [face checks](../../src/bsa/plant/_physical.py). A separate Revit process inventories all MEP elements in the saved copy. The [read-only comparison](../../src/bsa/plant/joint_check.py) cannot create or reconnect elements. Use `bsa_reopen_hvac` alone when judging a submission.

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
