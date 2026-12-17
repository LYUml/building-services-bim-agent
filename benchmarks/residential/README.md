# Residential air distribution

This is a bounded preliminary coordination exercise for the primary L1 of Autodesk's
Pacific Continental Residence Sample, an installed Revit 2027 teaching project. A locally licensed
English metric mechanical template is required. The building and template are identified by their
SHA-256 in [order.json](order.json). They stay on the operator's machine. Use the same folder for
the two mechanical issues and Building.rvt to keep the link intact.

## Measured run on 12 December 2026

The [acceptance record](../../docs/evidence/residential-air.json) contains the hashes of both
saved states and AutoCAD prints, planning runs, host exits, false-positive checks and open items.
The values below are for the changed issue. Straight length sums the lengths of actual duct
curves. Revit computes supply and return pressures separately. The coverage proxy samples
room boundaries with a maximum spacing of 250 mm.

| Planning method | Timed planning (s) | Straight ducts (m) | Supply (Pa) | Return (Pa) | Largest gap (m) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stock Codex | 395.61 | 49.137 | 41.09 | 14.42 | 3.338 |
| Codex with BSA | 281.16 | 51.502 | 42.19 | 14.42 | 3.327 |
| Original automatic selection | — | 47.947 | 40.44 | 14.39 | 3.554 |
| Refined automatic selection, fresh install | — | 46.997 | 40.31 | 14.39 | 3.322 |

Only the first two rows are timed agent runs. The assisted session modified the suggested
plan, selecting a longer route. Its planning time was 29% lower in this single pair. Both
sessions used the same operating model and common drawing operator. A claim of general
superiority would require further tasks and repeats. The last row follows an improvement
made after examining the comparison. It is an in-sample retest. A second execution from the
clean package reproduced the refined layout. No previous project supplied the room duties.

The clean package at `18b57d0` ran Setup.cmd once in a new Windows profile for application
data, package caches and tools on PATH. It used the existing operating system and licensed
hosts. The standard installer demo on Golden Nugget produced two sheets for eight rooms.
The subsequent residential MCP survey took 27.81 s, the plan-only check 1.52 s and the full
automatic issue including planning and case re-extraction 117.91 s. The independent check
found the same 26 primary spaces, 14 supply assignments and one wall-mounted return.
No geometry example qualified for any of the eight zones. None of the derived cases has
been automatically promoted to reviewed status.

The frozen exercise estimates 7.65 kW thermal from area allowances. The moved terminal
increased from 29 to 34 L/s. Its native centre dimension grew from 2,075 to 2,325 mm,
and straight branch length from 1,695.6 to 1,945.6 mm. Each system changed from 435 to
440 L/s. Fifteen contacts with partitions require design review. Four architectural records
had no usable solid in the survey. Each M-101 print was checked visually for cropping,
legibility, title, schedule, section, schematic and the changed labels. AutoCAD PDF files
produced a duplicate PageMode warning in the parser. Their content and scale were readable.

After the packaged run, `839a5df` changed diagnostic order to identify both incorrect duties
before a schedule mismatch. The updated verifier passed all five stored observation pairs
and rejected both newly saved fault models. The negative cases retained a total of 435 L/s.
Their source issues were unchanged. An early probe required dismissal of a duplicate-material
dialog and a failed host script required closing an empty job window. The clean replay used
the API throughout, and every private Revit process exited.

## Repeat with Setup

Run Setup.cmd in a fresh source package on a Windows machine with the two hosts installed.
Run the following from that package in PowerShell. Use a fresh output path for each run.

```powershell
$python = ".\.bsa\venv\Scripts\python.exe"
$hosts = (Get-Content .bsa/setup-result.json -Raw | ConvertFrom-Json).floor_hosts
$order = "benchmarks/residential/order.json"
$brief = Get-Content $order -Raw | ConvertFrom-Json
$job = "runs/Residence"
New-Item -ItemType Directory $job -ErrorAction Stop
Copy-Item -LiteralPath (Join-Path (Split-Path $hosts.revit) "Samples/Pacific Continental Residence Sample.rvt") -Destination "$job/Source.rvt"
& $python -m bsa.cli coordination survey-air "$job/Source.rvt" --level $brief.level --family $brief.family --out "$job/input" --revit $hosts.revit --runner $hosts.runner
& $python -m bsa.cli coordination issue-residential "$job/input/floor.json" $order --out "$job/issue"
& $python benchmarks/residential/grade.py "$job/input/floor.json" "$job/issue"
```

The matching MCP calls are `bsa_survey_air_floor` and `bsa_issue_residential_air`. To review the
design alone use `bsa coordination design-air FLOOR BRIEF --out PLAN`. Supplying that plan with
`--proposal PLAN` runs the common operator for a planning comparison without creating a library case.
A normal automatic issue also reopens an independent copy in a second process. It indexes the result
under `issue/library/changed` for local inspection and search. A valid hash or complete physical path
does not qualify an example for design transfer. The central grille sits on the room boundary.

## Reading the evidence

* `plan.json` records load basis, nominal family parameters, eligible references, rejected routes,
  initial selection and subsequent local search. The objective weights total centreline length, trial
  pressure and maximum sampled boundary distance equally after normalisation. Check both issues.
  Local moves must preserve each direct zone's boundary coverage in both issues.
* `Air.rvt` and `Revised.rvt` contain the linked architecture, a native supply tree, a low central
  return, an editable dimension and sheet M-101 with the plan, section, schematic and live schedule.
  Text notes are refreshed by the explicit revision operation. Unrelated later edits made outside the
  operation do not automatically relabel text. This is a single-offset layout with a specified
  recirculation topology and an exercise-specific drawing frame.
* `base.json` and `changed.json` record the two closed and reopened states. `issue.json` binds
  the outputs, port paths, actual intersection volumes, section sums and nominal alternatives.
  `Performance.pdf` separates the host pressure calculation from the trial assumptions.
  Inspect both `*-reopen/plot.pdf` files from AutoCAD. The operator leaves visual sign-off separate.
* The independent grade imports no BSA modules. It derives duties from Revit areas, traverses
  reciprocal connections, checks a physical disconnection, an equal-total redistribution and a
  stale label in memory, and reads the DXF exported from each reopened DWG, plot and report.
  Scope excludes weather-based peak simulation, outdoor air, exhaust sizing, room transfer capacity,
  comfort, noise, costs, full access checks, opening construction and fire approval.

## Paired planning protocol

Use [the same prompt](work-order.md) and input copies in two fresh external directories.
`paired.py --work DIR --inventory FLOOR --python PY --codex EXE --arm stock` uses an isolated
Python with NumPy and Shapely and no BSA. Repeat with another directory, installed BSA Python
and `--arm bsa`. Both runs use the same model, no web, ephemeral workspace-write sessions and
a 1,500 s time limit. The BSA arm gets tool-discovery instructions. Copy only the data file
plan.json from each output into the project. Use each as `--proposal` and run grade.py as above.
Planning time excludes survey, common native authoring, plots, and operator grading. Neither an
independent stock drafting test nor a general performance estimate follows from this comparison.

## Clean MCP replay and failure fixtures

After building a source archive with `scripts/build_candidate.py`, use its ZIP path
and the SHA-256 from the build receipt. Retain the fresh test installation for replay.
Use the installed Python and the driver from this checkout. This uses the installed runtime,
host paths and local user profile. The operator invokes the three scoped tools through stdio
and compares the plan-only response with the automatic issue. No desktop automation is required.

```powershell
$installation = python benchmarks/whole-floor/clean_release.py $archive --sha256 $digest --keep-runtime | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "Installation check failed" }
$clean = $installation.installation
& "$clean/BSA/.bsa/venv/Scripts/python.exe" benchmarks/residential/replay.py $clean
```

For a separate negative test in the source workspace, use the already verified automatic issue
and the same Revit host and runner from the Setup instructions.

```powershell
& $python benchmarks/residential/faults.py "$job/issue" "$job/negative" $hosts.revit $hosts.runner
```

The fixture builder verifies hashes, copies the original design and creates two new files. It
disconnects one terminal in the first and redistributes 2 L/s between two bedrooms in the second.
Both files are saved, closed and reopened. The expected failures and observed IDs are in
`negative.json`. The original files are checked against their initial hashes after the run.
