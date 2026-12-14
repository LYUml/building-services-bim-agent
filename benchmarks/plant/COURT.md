# Shared air around an office court

This synthetic regression starts with two rooms, walls, hosted windows and one exterior column. It exercises the normal design-day workflow. It has no blind comparison role. The office load assumptions and equipment are from the [shared air development brief](../independent-hvac/shared-air.json).

## Reproduce

Run from the repository after Setup. Use a new subdirectory in the project workspace selected by the host. Revit and AutoCAD must be installed. The corresponding MCP tools are `bsa_design_plant`, `bsa_issue_plant`, `bsa_review_plant` and `bsa_reopen_hvac`.

```powershell
$python = ".\.bsa\venv\Scripts\python.exe"
$bsa = ".\.bsa\venv\Scripts\bsa.exe"
$hosts = (Get-Content .\.bsa\setup-result.json -Raw | ConvertFrom-Json).floor_hosts
$d = Join-Path $env:BSA_PROJECT_ROOT "office-court"
& $python -B benchmarks/plant/check_court.py $d
& $bsa coordination design-plant "$d\Court.ifc" "$d\brief.json" --out "$d\proposal.json"
& $bsa coordination issue-plant "$d\Court.ifc" "$d\brief.json" --proposal "$d\proposal.json" --out "$d\issue" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad
& $bsa coordination review-plant "$d\Court.ifc" "$d\brief.json" "$d\issue"
& $bsa coordination reopen-hvac "$d\issue\Air.rvt" --out "$d\read" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad --dwg "$d\issue\M-101\Drawing.dwg" --dwg "$d\issue\M-501\Drawing.dwg"
& $python -B benchmarks/plant/check_court.py $d --check
```

## Observed through MCP

The two groups selected independently would put hood OA01E inside the space reserved for DOA02W. The column obstructs the second group's east option. BSA revisited the first group, changed its exterior side and rechecked both complete networks before issue. The change appears in the saved proposal, plan, wall openings, weather labels and the performance report. The rejected arrangement was never sent to Revit.

| Quantity | Rejected design | Selected design |
|---|---:|---:|
| Supply, m³/h | 720 | 720 |
| Design fan input, W | 163.570 | 163.749 |
| Straight duct area, m² | 11.148 | 12.141 |
| Straight duct length, m | 17.70 | 19.28 |

The separate native review recovered 26 elements, 24 physical connections, four terminal paths and 19.28 m of duct. Both supply and return measured 720 m³/h in the model. All 12 straight runs were checked with no nominal intersections. Host warnings and open ports were zero. All dedicated Revit processes exited.

AutoCAD reopened the floor plan M-101 and opening section M-501. Eight linear dimensions were present. The issue replay checked 142 drawing texts. The independent census included 148 text items. Inspected both plots and the report change page rendered from PDF. The room labels and paired duty rows were readable. The small schedule leaves unused space. The PDF reader warned of duplicate PageMode keys on the AutoCAD plots. No field, annual, structural, fire, wind or maintenance approval follows from this test.

## Faults in a disposable RVT

After the preceding checks, create one disposable copy. The script resolves the original Revit unique IDs from the first capture and refuses existing output. Run separate read-only reopen jobs for the original and the copy.

```powershell
& $python -B benchmarks/plant/check_court_faults.py $d --revit $hosts.revit --runner $hosts.runner
& $bsa coordination reopen-hvac "$d\issue\Air.rvt" --out "$d\trace" --revit $hosts.revit --runner $hosts.runner
& $bsa coordination reopen-hvac "$d\faults\Faults.rvt" --out "$d\diagnosis" --revit $hosts.revit --runner $hosts.runner
& $python -B benchmarks/plant/check_court_faults.py $d --check
```

| Deliberate edit | Observed in the reopened copy |
|---|---|
| Set S001A to zero | Revit returned zero at the physically connected terminal. |
| Disconnect E002A | E002A and BE002A had open ends. The equipment path was lost. |
| Copy MS002A upward by 50 mm | The pair MS002A and Offset overlapped. Both new ends were open. |

The original had 24 reciprocal pairs and four terminal paths at 360 m³/h each. The copy had 23 pairs, four open ports and two traceable paths, E001A and S002A. Revit propagated the changes to other ports. The 22 findings and 34 pending items include those consequences. They do not represent 56 independent mistakes. Each dedicated host exited with the original RVT hash unchanged.

For `bsa_reopen_hvac`, inspect `physical-paths.json` for element IDs, connector numbers, positions, path endpoints, flow residuals and reasons. A room can retain a physical path while failing the flow checks. Review both lists even when all paths are present. The 1 mm joint and 0.1 m³/h flow thresholds compare model readbacks. Field balancing requires independent observations. The service intersection check uses nominal straight profiles.

## Column change

Use the same host and environment variables as above. Both synthetic IFC cases have two 5.2 m by 4.4 m offices. Both briefs explicitly assume a wall U value of 0.42 W/(m² K). The second model adds a 480 mm square column in the first room. This is a separate development test.

```powershell
$study = Join-Path $env:BSA_PROJECT_ROOT "office-columns"
foreach ($case in @("open","column")) {
    $d = Join-Path $study $case
    & $python -B benchmarks/plant/check_court.py $d --study $case
    & $bsa coordination design-plant "$d\Court.ifc" "$d\brief.json" --out "$d\proposal.json"
    & $bsa coordination issue-plant "$d\Court.ifc" "$d\brief.json" --proposal "$d\proposal.json" --out "$d\issue" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad
    & $bsa coordination review-plant "$d\Court.ifc" "$d\brief.json" "$d\issue"
    & $bsa coordination reopen-hvac "$d\issue\Air.rvt" --out "$d\read" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad --dwg "$d\issue\M-101\Drawing.dwg" --dwg "$d\issue\M-501\Drawing.dwg"
}
& $python -B benchmarks/plant/check_columns.py $study
```

The MCP runs produced the following reopened results. The first single-outlet selection would intersect the added column. Four of eleven tested single OMNI10 layouts cleared the column in plan. Their best sampled visible coverage was 77.02% against an 82% brief. The selected pair of OMNI8 supplies reached 1,304 of 1,575 points (82.79%). This is the union of unobstructed paths within the interpolated isothermal throw. A separate calculation clipped each ray to the known column using the actual Revit terminal positions and flows. The full-height footprint leaves the grid. The room programme and load basis retain the original 22.88 m².

| Check | Open | With column |
|---|---:|---:|
| O1 supply branches, m³/h | 1 × 486 | 2 × 270 |
| O1 nominal branch diameter, mm | 254 | 203.2 |
| O1 supply / extract pressure, Pa | 317.48 / 207.63 | 316.20 / 212.26 |
| O2 supply, m³/h | 486 | 486 |
| Floor supply, m³/h | 972 | 1,026 |
| Estimated design fan input, W | 228.68 | 242.19 |
| Straight duct length, m | 24.08 | 27.09 |
| Terminal paths / physical connections | 4 / 24 | 6 / 32 |

Both issues had zero open ports, native warnings and detected straight duct intersections. The second network's performance and configuration were unchanged. Independent AutoCAD exports matched the terminal positions, tags, duties and nominal sizes. Checked M-101, M-501 and the report map visually. The diagonal hatching distinguishes the interior column from a diffuser. AutoCAD plots retain duplicate PageMode metadata warnings. All dedicated Revit processes exited.

This search uses up to four pairs in aligned rectangular bays, two selected catalogue ranges and a finite set of transverse offsets. It cannot establish a global optimum or prove that any single outlet would fail at every possible location. The 120 mm lattice, plan visibility and design-temperature checks do not measure occupied air speed, throw under actual thermal conditions, combined noise or comfort. The selected coverage is close to its threshold. Confirm placement tolerances, clearances, field performance and the additional fan input before adoption.
