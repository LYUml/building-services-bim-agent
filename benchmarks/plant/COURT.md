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
