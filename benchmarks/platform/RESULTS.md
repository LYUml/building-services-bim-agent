# Platform retrofit comparison

**Withhold release.** The [protocol](PROTOCOL.md), both inputs, host tools and judges were frozen at `2022c9f5f43fa13527150e80cf36ab5b37b5e90e` before sampling. The clean 0.1.0b7 source archive SHA-256 is `c225b343b3a74574a0d8ff6a6936360ba15a82558d9dfb33b02bde5305b1f2f6`. Results from the [earlier attempt](../split-system/RESULTS.md) stand separately.

| Building and retrofit scope | Site | Windows | BSA | Stock | BSA / stock design seconds | Visual defect in both issues |
|---|---|---:|---:|---:|---:|---|
| 18235 commercial, one room | 11687 | 96 | 93.708279 | 93.708279 | 105.05 / 162.53 | Wall through Z001 in M-001 |
| 18263 mixed, two offices | 11706 | 56 | 86.839715 | 86.839715 | 106.58 / 157.80 | Right edge through outdoor ID in M-501 |
| 1793 housing, four rooms | 848 | 55 | 88.603639 | 88.603639 | 222.64 / 227.70 | Same section text conflict |

The sample is derived from the [Swiss Dwellings survey](https://zenodo.org/records/7788422). One source level per building was in scope. Six independent ephemeral Codex CLI 0.177.1 sessions ran gpt-6.2-sol at medium effort. Random assignment happened to put stock first in each pair. Both arms saw the same project and mechanical criteria. All augmented sessions successfully called design-room-air. The stock sessions used their own design calculations. The host operator was common to both arms. This measures design decisions under a supplied project objective. Neither original RVTs nor site measurements were available.

The [submissions](evidence.json) agreed on every choice. Both means were 89.717211 with zero strict wins. Time totals were 434.27 and 548.03 seconds across parallel pairs. A [direct MCP replay](replication.json) with the installed package found a lower unaided BSA score on housing. The original search reached its 350,000-state budget and returned 88.578430. The augmented session improved the rack and placement decisions to match stock. Do not attribute this improvement to the frozen solver alone.

## Acceptance record

* [Installation](installed.json) took about 488 seconds on this machine with fresh package files, redirected profiles, empty caches and no development tools on the initial PATH. Existing licensed Revit and AutoCAD were used. Setup.cmd delivered the reopened eight-room starter with 47 schedule members. Both plots were reviewed. The installed suite passed all 86 tests including native annual energy with the automatically installed OpenStudio and EnergyPlus. Empty, valid, invalid and incomplete measurement controls used synthetic records on a separate development case. Only the complete in-tolerance fixture passed the software check.
* Each arm passed 279 independent design checks at three set-outs. All six RVTs and twelve DWGs saved and reopened in their hosts. Each arm had 70 editable objects, 28 air edges and 42 service edges. Each dedicated Revit instance exited normally. The 18 annual runs covered 8,760 hours each. The proposed whole-facility electricity totals for the selected rooms were 2,153.563, 3,478.326 and 6,012.137 kWh per arm. Generic coil airflow-per-watt warnings remain. The forecast at an extra 10 Pa was 137.81 L/s per pair. Peak window levels were 37.03, 43.19 and 42.27 dBA. This screen omits reflection, other sources, exterior platform authorization, existing drains, product commissioning and measured comfort.
* All 66 performance report pages passed visual review. Six of twelve plots had linework through labels. A common drawing defect blocks all three full deliveries on both sides. Locked observations preceded unmasking. Editing these outputs or changing the grades is excluded. No field acceptance, construction approval or release.
* [Supplementary checks](sensitivity.json) kept decisions fixed after review. The nine sampled depth offsets from -20 through +20 mm passed. Filter allowances of 0, 5, 10, 15 and 20 Pa kept the screened operating point within project limits. The lowest predicted visible coverage at +20 Pa was 98.48%. The screen is conditional on the product curves and simplified geometry.

From the project root, run `python benchmarks/split-system/verify_evidence.py --evidence benchmarks/platform/evidence.json`. With the original private study directory append `--paired $paired` to replay all six readbacks. Use `python benchmarks/platform/sensitivity.py $paired $newFile` for the post-lock checks. The verifier rejected independent changes to the input digest, field flag, score, arm, check count, editability count, pipe length and visual outcome.


## How much improvement was available?

A separate [upper-bound check](ceiling.py) after unmasking reads only the inputs, the submitted decisions and the numerical judge. It reconstructs the fixed spans and 5 mm grid for both orientations. Convex hull planes bound the depth of each strip. Sorted reach intervals bound coverage, with visibility tested in enlarged rooms for concave plans. Relaxing column, outdoor-separation and minimum receiver-distance constraints can only increase the upper bound. Each remaining room contributes at most its maximum utility and at least its minimum acoustic energy per receiver. The calculation includes outward rounding and a one-millionth point allowance.

The [computed upper bounds](ceiling.json) leave no possible two-decimal improvement in either 18235 or 18263. The two-win criterion therefore cannot be met on these three inputs. On 1793, moving Z004 from 1.860 to 1.855 m would score 88.605514 under the polygonal clearance approximation. At the -20 mm trial the true nearest distance is 509.971579 mm. This falls below the project's 510 mm radius. A continuous circle check tightens the third upper bound to 88.603640. The submitted 1.860 m station retains 512.471579 mm. These computations describe the specified discrete choices, numerical precision and project objective. They imply no general design optimality or field accuracy.

Run `python benchmarks/platform/ceiling.py $paired $newFile` to reproduce both bounds on sealed records. The current source rejects the undersized shortcut. All three independent MCP design calls retained the original choices after that change. The original grades and visual failures are unchanged.

## Post-blind delivery check

This is a regression on seen cases. It does not add three new wins. [Follow-up evidence](follow-up.json) records a separate clean Setup.cmd run from `5e3e07f7eacb2058f76f06a5fc86ba9a6de1c87f`. The installation took 489.8 seconds, the two starter plots were inspected and 88 installed tests passed. The source archive SHA-256 was `da3a936cbed956d277c68e6a8fd39be97d4a885dbd0366e063f1df850829c35d`.

The installed bsa_issue_room_air MCP tool was called once per isolated project with the architecture, brief and fixed EPW, omitting both proposal and refine_from. The search completed on the retained candidates in each case. It reproduced the submitted choices without supplementary agent adjustment. Housing compared 1,063,888 candidate bounds across 12,858 expanded states. Three rebuilt RVTs, six reopened AutoCAD drawings, three eleven-page performance reports and nine annual simulations passed the scoped review. I checked the full plots and the label areas at higher magnification. All 28 plan and section tags passed the post-reopen font-box and identity check. Per-room air and service connectivity, editable counts and all three scenario electricity totals per building agreed with both original arms. All dedicated Revit exits were zero.

The separate continuous-clearance change at `ef73c0f` postdates that archive. It was first tested by re-solving the same inputs through MCP and replaying all three stored Revit readbacks through the updated compilation and audit functions. Service values and window sound were unchanged. The subsequent installation check below includes this change.

The field tool returned review on each blank template. The local inspection bundle includes blank room traverses at 84 points, 207 window positions and the original pre-repair sheets alongside the regenerated deliveries. Those printable sheets are supplementary review aids. No commissioning evidence is inferred. Generic coil warnings, ventilation assumptions, platform and penetration approval and downstream drainage still require engineering review.

Run `python benchmarks/platform/verify_followup.py` to compare both sets of evidence. With the local inspection archive add `--archive $zip` to check the archive, file hashes and design choices for all nine deliveries. Eight altered records were rejected, covering the tag count, building, score, site test status, plotted file, build, annual energy and attempted release flag.

## Installed continuous clearance check

The [second installation record](candidate-check.json) identifies the tested source at `d681858f42b358a4feee52c8f4d3316e515baef2`. The archive SHA-256 is `99ed46f5eafb5875547acb2fcb0a6a61e2f7c4aabca462cfe153b8672cec9e9d`. Setup.cmd completed in 482.1 seconds using fresh directories, profiles and caches on the existing Autodesk host machine. I checked both starter plots. The 89 selected tests passed with the installed interpreter, including the EnergyPlus run.

Three fresh calls to `bsa_issue_room_air` received the same architectural inputs, briefs and EPW without earlier proposals. All three scoped issues passed the post-blind checks. The reopened models contained 70 editable objects, 28 physical air connections and 42 service connections. Review covered all six plots, 28 labels and 33 report pages. Empty field templates remained pending at 84 indoor positions and 207 windows. The original two arms remain tied. Neither the repeated installations nor the drawings repaired after unmasking enter the release gate.

For the negative control the installed `bsa coordination issue-room-air` command received a copy of the housing decisions with the Z004 depth changed from 1.860 to 1.855 m. The command returned exit code 2 with a blocked access warning and created no issue directory. The independent check found 509.971579 mm against the required 510 mm. The retained setting provides 512.471579 mm.

From the repository root, verify the local archives together with the following command. Omit both options for the public records alone. The earlier inspection archive also remains verifiable with `--archive`. The checker identifies the bundle by its digest and checks the embedded records, inputs, drawings, reports and design decisions. For the newer bundle it reconstructs the shortened proposal and checks its digest. Twelve additional negative controls were rejected, including the wrong installation, altered depth, changed clearance and a fabricated rejection outcome.

~~~powershell
$p = Join-Path (bsa storage | ConvertFrom-Json).root "Archive/platform"
python benchmarks/platform/verify_followup.py --archive "$p/BSA-HVAC-Review.zip" --setup "$p/BSA-d681858-Setup.zip"
~~~
