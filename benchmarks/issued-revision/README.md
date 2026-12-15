# Golden Nugget ground-floor revision

This trial uses the installed Revit 2027 Golden Nugget mechanical and architectural samples. The floor order pins both original files. Its 50 L/s target and 300 mm offset are exercise design instructions. The surveyed initial duty, mounting datum, branch and native identities come from the source model. The issue covers the common model and the primary HVAC option on HG_EG_FBOK. The secondary option is retained in the RVT.

Run the following in a newly extracted release on a Windows machine with the two licensed Autodesk hosts. Setup discovers the sample pair by hash, installs the open dependencies and issues the initial floor. Preserve that issue for comparison.

```powershell
.\Setup.cmd
$setup = Get-Content .bsa/setup-result.json -Raw | ConvertFrom-Json
$projectPython = $setup.python
$revisedFloor = Join-Path (Resolve-Path runs) 'HG EG coordinated issue'
& $projectPython -m bsa.cli coordination issue-air-floor $setup.floor_order --models $setup.floor_original_models --prior $setup.floor_issue --out $revisedFloor
```

`air-issue.json` identifies the issued RVT and each DWG and plot. `initial-review.json` and `final-review.json` report the observed design findings. The correction moves the existing outlet, drop and elbow along the straight approach to the fixed damper. The two independently reopened sheets retain the original sheet, plan and text-note identities. The native schedule shared fields and the leader are refreshed from the changed model.

### Read the airflow checks

The work order identifies the discharge port in `handoff.port`. Its optional `handoff.inlet` declares the matching supply inlet of that two-port accessory. Read the two identifiers from the model before using this option. With no inlet the audit stops at the discharge. An upstream change cannot get credit across an unknown passage.

Read `duty_review` in `air-issue.json` and the paired observations in `modified-duties.json` and `reopened-duties.json`. The ordered change requires positive terminal and branch readings at the requested value, the same increase or decrease on upstream ducts, unchanged unrelated duties and reciprocal connections of the right direction and size. A junction with all adjacent sections observed must balance within the project tolerance. An external reference limits the trace. A junction with incomplete evidence stays pending.

`status` covers the ordered branch and sheet checks. `whole_system_accepted` remains false. The sample already contains 18 zero-flow ducts and six zero-flow terminals outside the ordered path. Each is listed under `unverified_existing`. The source gives no operating requirement for these members in this exercise. A duty lost during the edit is a failure. The setup record exposes this distinction under `floor_duty_review` and links to the observations in `floor_duty_evidence`.

For the isolated comparison, `paired.py` takes the original RVT pair, neutral floor inventory, Codex executable and separate stock or installed Python. Both arms receive the same prompt, hashes, native API seats and one native-error retry. `native_operator.py` takes a reviewed edit SHA or a finished RVT for a fresh independent reopen. `grade.py` checks the original work order against that readback and exports each DWG through AutoCAD for independent inspection.

For the clean-release test, run `benchmarks/whole-floor/clean_release.py ZIP --sha256 DIGEST --out CLEAN` from the test checkout. Then run `benchmarks/issued-revision/installed_mcp.py CLEAN`. The second command loads the installed server configuration and runs the revision with the same isolated Windows profiles. To replay a fixed Codex submission, add `--submission ARM` to run its two project-relative operations in its own fresh workspace.
