# Golden Nugget ground-floor revision

This trial uses the installed Revit 2027 Golden Nugget mechanical and architectural samples. The floor order pins both original files. Its 50 L/s target and 300 mm offset are exercise design instructions. The surveyed initial duty, mounting datum, branch and native identities come from the source model. The issue covers the common model and the primary HVAC option on HG_EG_FBOK. The secondary option is retained in the RVT.

Run the following in a newly extracted release on a Windows machine with the two licensed Autodesk hosts. Setup discovers the sample pair by hash, installs the open dependencies and issues the initial floor. Preserve that issue for comparison.

```powershell
.\Setup.cmd
$setup = Get-Content .bsa/setup-result.json -Raw | ConvertFrom-Json
$projectPython = $setup.python
$env:BSA_PROJECT_ROOT = Split-Path $setup.floor_issue
$revisedFloor = Join-Path $env:BSA_PROJECT_ROOT 'HG EG coordinated issue'
& $projectPython -m bsa.cli coordination issue-air-floor $setup.floor_order --models $setup.floor_original_models --prior $setup.floor_issue --out $revisedFloor
```

`air-issue.json` identifies the issued RVT and each DWG and plot. `initial-review.json` and `final-review.json` report the observed design findings. The correction moves the existing outlet, drop and elbow along the straight approach to the fixed damper. The two independently reopened sheets retain the original sheet, plan and text-note identities. The native schedule shared fields and the leader are refreshed from the changed model.

### Check the annotations on both issues

The floor operation plans editable labels from room boundaries, family footprints and measured anchors. It opens a provisional DWG in AutoCAD and uses the returned plan curves to choose clear positions in the Revit model. Compare `provisional-plan.json`, `label-review.json` and `issue-plan.json` to see the moves. The provisional export is diagnostic. Use the final DWGs listed in `air-issue.json` for review.

The final check reads the saved sheets, editable text and terminal leader. The terminal label and leader must stay in the specified room. A cramped room may have a room number outside it with a leader back to its anchor. Inspect the plotted plan and schedule at print scale, including the leader targets, hatches, symbols and any unsupported curves. Missing space or a failed readback stops issue.

### Restore an unloaded branch before moving it

[The second order](offset-branch.json) uses the same original models. It specifies two development duties. Neither represents a survey of the existing use. Run in a fresh project with the installed hosts. The first command checks the original source, corrects the specified zero and issues the model. The second revises that issue.

```powershell
$env:BSA_PROJECT_ROOT = Split-Path $setup.floor_issue
$order = Resolve-Path benchmarks/issued-revision/offset-branch.json
$initial = Join-Path $env:BSA_PROJECT_ROOT 'Offset initial'
$change = Join-Path $env:BSA_PROJECT_ROOT 'Offset moved'
& $projectPython -m bsa.cli coordination issue-air-floor $order --models $setup.floor_original_models --out $initial
& $projectPython -m bsa.cli coordination issue-air-floor $order --models $setup.floor_original_models --prior $initial --out $change
```

The same operation is available as `bsa_issue_air_floor` with project-relative inputs. Each new issue retains the exact work order under `order.json`. Do not edit a saved issue in place. Pass a new order for a different instruction. The correction follows an unbranched rigid run with two-port elbows, transitions and unions. The nearest aligned horizontal length absorbs the displacement. The run ends at the specified accessory. No side takeoff, flex run, sloped move, reversal, room boundary crossing or unrelated translation is permitted. Check clearances and obstructions separately.

Opposed normals remain the default. A project can specify `supply_path.existing_round_rim_mm` and `rim_basis` for an existing circular joint. The sum of the centre offset, radius difference and maximum rim displacement due to rotation must fit inside this limit. The limit cannot exceed 0.5 mm or the project position tolerance. New deviations fail. Existing deviations cannot increase beyond 0.001 mm of numerical allowance. Read the affected port IDs from `existing_rim_mm` in the path record. This modelling allowance does not establish installation fit.

### Trace a change to the supply equipment

For a cross-storey check set `supply_path.equipment.uid` to the equipment UniqueId and `port` to the required native outlet. Declare the paired ports on the handoff and each additional two-port accessory in `supply_path.passages`. The [sample order](golden-nugget.json) uses one further passage. Identify each passage from the actual family. The reader discovers ducts and branches by their physical connectors. It stops on an undeclared passage, an ambiguous inlet, a cycle, a missing peer or a different equipment outlet.

`reopened-duties.json` records the physical path under `upstream.path`. The floor summary still counts only floor members. The separate upstream check can resolve a junction that lacks a neighbour in the floor inventory. It requires the same duty change all the way to the specified equipment, with unchanged side flows. Connector sections are compared in their observed coordinate frames.

The first schedule sheet shows the checked flow, the limits of the check and any existing unloaded members. The revision updates the same native text notes. Inspect the schedule, plan leader and plotted DWG together. A reported Revit critical pressure applies to the terminal's system. It need not be the pressure loss along this branch. Compare it to a sourced fan operating point separately. If the system reading is unavailable the note retains the uncertainty. Without `supply_path` the equipment trace remains unverified.

### Read the airflow checks

The work order identifies the discharge port in `handoff.port`. Its optional `handoff.inlet` declares the matching supply inlet of that two-port accessory. Read the two identifiers from the model before using this option. With no inlet the audit stops at the discharge. An upstream change cannot get credit across an unknown passage.

Read `duty_review` in `air-issue.json` and the paired observations in `modified-duties.json` and `reopened-duties.json`. The ordered change requires positive terminal and branch readings at the requested value, the same increase or decrease on upstream ducts, unchanged unrelated duties and reciprocal connections of the right direction and size. A junction with all adjacent sections observed must balance within the project tolerance. An external reference limits the trace. A junction with incomplete evidence stays pending.

`status` covers the ordered branch and sheet checks. `whole_system_accepted` remains false. The sample already contains 18 zero-flow ducts and six zero-flow terminals outside the ordered path. Each is listed under `unverified_existing`. The source gives no operating requirement for these members in this exercise. A duty lost during the edit is a failure. The setup record exposes this distinction under `floor_duty_review` and links to the observations in `floor_duty_evidence`.

For the isolated comparison, `paired.py` takes the original RVT pair, neutral floor inventory, Codex executable and separate stock or installed Python. Both arms receive the same prompt, hashes, native API seats and one native-error retry. `native_operator.py` takes a reviewed edit SHA or a finished RVT for a fresh independent reopen. `grade.py` checks the original work order against that readback and exports each DWG through AutoCAD for independent inspection.

For the clean-release test, run `benchmarks/whole-floor/clean_release.py ZIP --sha256 DIGEST --out CLEAN` from the test checkout. Then run `benchmarks/issued-revision/installed_mcp.py CLEAN`. The second command loads the installed server configuration and runs the revision with the same isolated Windows profiles. To replay a fixed Codex submission, add `--submission ARM` to run its two project-relative operations in its own fresh workspace.
