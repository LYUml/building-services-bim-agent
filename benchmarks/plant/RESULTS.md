# Rooftop air systems on three unseen buildings

Paired run on 13 December 2026. [Frozen program and protocol](https://github.com/LYUml/building-services-bim-agent/tree/5a8ff2be7458ca5919043dca9af2c5c6a7e6fc8e/benchmarks/plant)
and [per-answer records](../../docs/evidence/plant-final.json). The task was an open-plan
refurbishment with a new packaged heat pump, balanced heat recovery, outdoor air,
general extract, rooftop weather connections and two shafts. No installation approval.

## Same task, separate design runs

Two isolated Codex sessions per building received only the [task](task.txt), [brief](brief.json)
and the same building JSON. Both used the same model and common numerical libraries.
One had the installed BSA command. Neither saw grading feedback. The operator took the
locked station positions, common shaft, flow and bore choices without adjustment.
Both arms used that same MCP operator after grading. This compares design decisions
and how they survive native issue. Stock Codex did not have to implement a Revit add-in.

| Building | Designer | Design checks | Seconds | Output tokens | Duct m | Supply / extract Pa | RVT / DWG / PDF pages |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Office | Codex + BSA | 19/19 | 117.27 | 5017 | 19.96 | 389.8 / 284.8 | 1 / 2 / 6 |
| Office | Stock Codex | 19/19 | 217.88 | 9712 | 33.72 | 390.9 / 285.9 | 1 / 2 / 6 |
| Industrial | Codex + BSA | 23/23 | 158.14 | 4775 | 47.54 | 404.9 / 299.9 | 1 / 2 / 7 |
| Industrial | Stock Codex | 23/23 | 290.56 | 13347 | 56.53 | 406.1 / 301.1 | 1 / 2 / 7 |
| Education | Codex + BSA | 23/23 | 138.75 | 6089 | 64.90 | 407.2 / 302.2 | 1 / 2 / 7 |
| Education | Stock Codex | 23/23 | 257.73 | 11436 | 84.09 | 408.4 / 303.4 | 1 / 2 / 7 |

| Designer | Checks | Joint pass | Design s | Output tokens | Traced terminals | DWGs | Report pages |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Codex + BSA | 65/65 | 3/3 | 414.16 | 15881 | 40 | 6 | 20 |
| Stock Codex | 65/65 | 3/3 | 766.17 | 34495 | 40 | 6 | 20 |

Time sums design sessions only. Three pairs could share the machine. Drawing and report
times are separate in the record. Duct metres are barrel lengths between connector
faces, including weather legs and risers. One joint pass requires every design check,
a reopened and editable RVT, reopened AutoCAD drawings with visual review and a verified
report. The footprint, brief and answer hashes were checked before issue. The operator
recalculated the report from reopened duct measurements and project assumptions.
No score credit is given for a calculation fixed only by reporting.

Both groups passed all 65 checks and all three native gates. The assisted runs
used 45.9% less cumulative design time and 54.0% fewer output tokens. Their
ducts totalled 132.4019 m against 174.3304 m for stock, a 24.1% reduction.
Cumulative native operator times were 164.19 and 163.05 seconds respectively.
The order was randomised independently, but in this sample stock happened to go
first in all three pairs. Hardware contention and warm caches are possible
confounders. This sample cannot establish a general speed advantage.

| Building | BSA reach m | Stock reach m | BSA fans kW | Stock fans kW | Peak cooling kW thermal |
| --- | ---: | ---: | ---: | ---: | ---: |
| Office | 6.59 | 5.35 | 2.2125 | 2.2196 | 84.08 |
| Industrial | 4.60 | 3.75 | 2.3875 | 2.3952 | 86.97 |
| School | 7.07 | 5.65 | 3.8762 | 3.8893 | 143.89 |

All three BSA layouts put the most distant point of a half-strip farther from its
outlet. The distance limit was 8.50 m in the common brief. This is a plan-distance
test. Neither diffuser throw nor comfort is established. Total peak fan input
differed by only 0.028 kW (0.33%). The peak cooling result is common to both
groups at the same outdoor-air duty. Shorter duct runs imply no annual saving here.

## Standalone MCP check

The installed MCP server generated three proposals from the same six input files.
The direct calls evaluated 65, 75 and 75 feasible layouts respectively. All three
selected specs matched the assisted handoffs exactly, including shaft location,
stations, individual airflows and every bore. The files differed in other fields.
For example, the office handoff used different alternative shaft coordinates and
listed the extract path in airflow order. The product pressure calculation stores
the two paths weather-end first. The extra trace check walks in physical airflow
order for both streams.

We issued the three original direct files separately through the installed MCP,
with no edits to proposals or hosts. They passed 65/65 again and reopened with
199 editable MEP elements, 98 ducts, 40 terminal paths, 6 drawings and 20 report
pages across the three buildings. These repeats are excluded from the paired
totals. The 50 mm calibration bars measured 49.996 mm. No discrepancy was found
in the two overall model-space dimensions at the reported precision.

Three layers of evidence are retained. The independent design referee checks
the submitted values. The native operator verifies physical Revit ports and
editable data, then reopens DWGs through AutoCAD Core Console and reads the
PDF report. The supplemental readback checks model-space dimensions, printed
scale, terminal data and point locations, fitting balance and page bounds. A
separate terminal walk uses the reopened connector records in flow direction.
Manual visual inspection used the actual plotted PDFs. Autodesk's PDF output
caused duplicate PageMode dictionary warnings. Revit reported nearly orthogonal
geometry. The evidence retains the warnings and input coordinates.

## Building inputs

| OpenStreetMap way | City classification | Storeys | Footprint intersection over union |
| --- | --- | ---: | ---: |
| [111874285](https://www.openstreetmap.org/way/111874285) | Office building | 2 | 83.90% |
| [193392039](https://www.openstreetmap.org/way/193392039) | Other commercial or industrial building | 2 | 90.89% |
| [105542853](https://www.openstreetmap.org/way/105542853) | General education school | 2 | 99.34% |

© [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0,
[Geofabrik Berlin](https://download.geofabrik.de/europe/germany/berlin.html), 12 December 2026.
[Berlin Environmental Atlas](https://daten.berlin.de/datensaetze/gebaudehohen-umweltatlas-wfs-d918088d),
dl-de-zero 2.0. See the [sampling protocol](PROTOCOL.md). Selection excluded all 84 sites from the first two trials.
The frozen selection queried municipal records for 129 candidate sites. The first eligible matches were
an office, an industrial facility and a school. Education was the prespecified fallback
after the retail class returned no eligible site. These are existing building
outlines, use classes, floor counts and roof heights. The same plate repeats on every
floor with equal floor spacing. All are proposed open spaces. No surveyed partitions,
as-built services, structural capacity, shaft permission or equipment schedule was supplied.
The office has the lowest overlap. The industrial site has a generic municipal commercial or industrial use and an OSM industrial tag. The education brief assumes a new open learning space without classrooms. All nominal gains and weather
values are brief assumptions. Check fire compartmentation, access, control sequences,
product data, throw, noise and ventilation criteria separately. The report covers
coincident thermal design points and fan electricity. Annual energy, compressor power
and local code compliance remain unverified.

## Repeat the checks

The freeze was exported and installed in an empty directory with Setup.cmd. Python,
pip, py, Git, Node and BSA were absent from the test PATH. Existing Autodesk applications
remained available. The install's eight-room check reopened the floor with 47 schedule
members and two sheets. [Operating instructions](../../docs/workflow/ROOFTOP_HVAC.md).
Run the [paired protocol](PROTOCOL.md) at the freeze for design and native jobs.
After issue, this additional check follows each observed connector in air direction
and compares the ordered duct register and pressure balance. Run it from the reporting
revision against each original folder. It reads saved observations and cannot replace
the native reopen, or establish the state of a model edited since the issue.

```powershell
python benchmarks/plant/trace_control.py $issue $brief
```

The development building passed 16 traces. Broken connectivity, changed riser flow,
reversed exhaust path and wrong balance in disposable records all failed. Separate
saved native mutations caught physical disconnection and false text at S11, and a
swap of 1810 and 1795 m³/h at constant 12115 m³/h. Earlier development needed one
Windows accessibility acknowledgement of a near-axis wall warning. The batch handler
records these warnings. The scored jobs received no manual host edits.

## Earlier attempts and open-plate regression

The [previous paired lock](../../docs/evidence/plant-replication.json) was
`4f1a9cefa8a965957d6458cf5f171749e708da28`. It excluded all 41 sites screened by
the first trial. Every one of its six submissions passed independent design and native
checks. The 69 checks per arm, 14 reviewed DWGs, 6 reopened models, 96 terminal paths
and 44 report pages are separate from the later validation above.

| Previous building | Codex + BSA m | Stock m | Direct BSA under previous lock | Later direct replay m | Farthest point m |
| --- | ---: | ---: | --- | ---: | ---: |
| Office 94366781 | 79.6840 | 85.7241 | 90.1983 m | 81.3459 | 5.37 |
| Shop 32553278 | 32.4232 | 28.7050 | 32.4232 m | 20.7748 | 6.90 |
| Workshop 420042134 | 60.5140 | 65.3062 | Failed containment | 56.6829 | 5.31 |

Codex with BSA used 629.25 s and 27,335 output tokens, stock 889.32 s and 40,571.
The assisted office specification differed from the command result. The shop used
the same specification. In the workshop the assisted command failed and the agent
produced a separate solution. The later independent MCP replay used only the two
inputs on each case at `5a8ff2b`. The corrected code passed 69/69, reissued all
three RVTs, seven DWGs and 22 report pages with 158.8036 m of ducts. Shorter shop
runs increased the distance to the farthest point. No diffuser throw claim follows.

The original [residential field study](../field/RESULTS.md) is a separate system and
length convention. After integrating the routing and transfer algorithms the same
14 apartments passed 503/503 checks and used 324.88 m including both water legs,
compared with 408.37 m in the old assisted submissions and 366.19 m in stock.
Turns increased from 16 to 17 relative to the former assisted runs. The transfer
ledger was audited separately. The initial assumed-door shortfall was 543.681 m³/h.
Conditional on confirming 13 inferred passages, 5 door grilles and one partition
grille, projected residuals are zero. All 14 unit drawings reopened and were
reviewed. This does not confirm the feasibility of cutting doors or partitions.

The [first trial](../../docs/evidence/plant-pilot.json) had a facade clipping error in its
referee and one disputed use class. Its raw and recalculated outcomes remain separate.
Two supplementary industrial proposals failed the old origin tolerance. Both then
issued unchanged in development, with six more reviewed DWGs in total. Those replays,
the residential tests and all 84 previously screened IDs were
excluded from this comparison.
