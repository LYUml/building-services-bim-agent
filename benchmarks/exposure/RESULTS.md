# Three matched retrofit comparisons

**Hold the release.** All three cases passed the specified issue checks in both arms. All three tied. The frozen rule requires two strict BSA wins and higher overall and paired means. Neither a faster command nor a post-trial study earns a win.

The [protocol](PROTOCOL.md), [brief](brief.json), [work order](task.txt), independent checks, four spatial review integrations and installed code were frozen at `82d692816d5d4fe36a0ee852ab3c9a1e08f5b4a3` before sampling. The source archive SHA256 was `11a37a864260d84abb37c8c8a72dc8b34131ae4ede9ed0beeb96a89bc94adcbc`. The [original study](../split-system/RESULTS.md) and [platform study](../platform/RESULTS.md) retain their own decisions.

| Use, building and site | Floors / rooms | Windows | BSA | Stock | Design seconds BSA / stock | Checks each |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Commercial 18360, 11786 | 1 / 1 | 16 | 93.303554 | 93.303554 | 128.89 / 162.59 | 50 |
| Mixed 18507, 11860 | 3 / 9 | 87 | 84.903065 | 84.903065 | 552.09 / 599.98 | 380 |
| Housing 17151, 11277 | 3 / 12 | 42 | 85.165919 | 85.165919 | 412.92 / 318.53 | 497 |
| Equal building mean | | | **87.790846** | **87.790846** | | |

The 22 rooms cover 358.74 m². Geometry comes from [Swiss Dwellings v3](https://zenodo.org/records/7788422), Matthias Standfest et al., Archilyse AG, CC BY 4.0. Extraction retained source attribution and survey limitations. The commercial-only stratum had one eligible building with one office. The mixed group includes bedrooms, living and dining spaces and offices. Housing includes bedrooms and living rooms. This comparison covers selected perimeter rooms. No original architectural RVT, original HVAC system or site survey of equipment was supplied.

## Reproduction and separation

* Run the [existing commands](../split-system/PROTOCOL.md) with `--study exposure`. Use the locked source revision, exact archive and weather digest and fresh folders. The release ZIP was built from git with 3,867 verified tracked files. One unmodified Setup.cmd ran with blank local and roaming profiles, empty dependency caches and no prior Python, py, pip, Git, BSA or Node on PATH. This was profile isolation on an existing Windows workstation with licensed Revit and AutoCAD. The installed example reopened an eight-room floor and two DWGs with 47 scheduled members. Both plots were inspected. The dedicated Revit process exited. 105 installed regression tests passed.
* Six independent ephemeral Codex CLI 0.177.1 sessions ran gpt-6.2-sol with medium reasoning and 1,500 seconds per attempt. Python 3.12.16, NumPy, SciPy, Shapely, NetworkX and fluids versions matched. Stock had no installed BSA. Both arms received the same architectural survey, allowable wall stations, product data, brief and formulas. The same downstream operator, installed MCP tools and independent reader served both arms. This measures design decisions. It does not compare unaided native authoring or unrestricted brief interpretation.
* A/B was randomized per pair. All numerical checks preceded identity disclosure. The shuffled visual review covered 28 plot PDFs and 78 report pages. All 34 files were inspected before reveal. A supplemental text and line intersection scan flagged no clipped or intersecting label interiors. AutoCAD wrote a duplicate PageMode entry in its plot PDFs. They rendered correctly. The native receipts and untouched diagrams were retained. The locked inspection SHA256 is `47ff6d4b4a73e04f0ad47f0217108bef2099fcfaaf136df33e6495c593a6a6bb`.
* After reveal, the augmented logs showed a successful design-room-air call in every case. The stock processes solved their own choices. Across the three pairs the submitted equipment, wall stations, depths, spans, directions and setbacks match. Summed session time was 1,093.90 seconds for BSA and 1,081.10 for stock. Pairs ran concurrently. No overall speed advantage is claimed.
* [Autonomous replay](automatic.json) used the installed command in three empty directories with just the two locked inputs. All choices and all 927 design checks were reproduced in 3.41, 38.97 and 68.18 seconds. Two full plan files were byte-identical. The commercial submission contained only the requested decision fields, while the automatic output also retained calculated results. The rerun is outside the paired scores.

## Native and performance checks

Each arm reopened three RVTs, 14 AutoCAD DWGs and three reports. The readbacks verified 220 editable objects, 88 air and 132 service connections per arm. All dedicated Revit sessions exited. The service checks covered liquid and gas lines, falls to proposed air breaks, equipment schedules, operating points and all windows, including receivers above and below the selected levels. There were no host warnings, flagged mechanical envelope conflicts or primary comfort or unmet-hour failures. Both arms gave the following figures.

| Building | Liquid line total m | Drain projection m | Lowest loaded coverage | Peak receiver dBA | Facility kWh | HVAC kWh |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 18360 | 3.290 | 2.160 | 100.00% | o75 36.76 | 2,061.16 | 1,296.09 |
| 18507 | 25.265 | 20.495 | 94.49% | o573 44.53 | 19,052.48 | 10,850.86 |
| 17151 | 31.855 | 24.595 | 99.33% | o221 45.28 | 24,931.92 | 14,454.11 |

The gas runs use the same one-way lengths. The 55 dBA receiver threshold is a brief assumption. Sound combines independent point sources in three dimensions, with no measured background, reflections or vibration analysis. The H tap, filter perturbation and visible T50 coverage are calculations. Existing ventilation, access platforms, structural supports, downstream drainage and commissioning remain open. No field measurements from these sites were provided. On mixed level 50413 adjusted enclosure coverage reached 100% from 95.04% using a 0.1 mm tolerance. Preserve the original survey warning.

All three 8,760-hour scenarios per issue retained hourly evidence. The generic DX model flagged cooling airflow per capacity for every selected room at 0.145 m³/s and 2,350 W. The model reports 0.00006170 m³/s per W against its 0.00006041 upper rating. Annual electricity and comparisons are provisional. The largest occupied hours outside the 30–70% RH screen were 591, 610 and 607 respectively. The comfort model and project gates do not establish humidity control, actual field speeds, code compliance or construction readiness.

## Post-trial cooling sensitivity

The three [reissues](ratings.json) were created separately with the development MCP server and the existing licensed hosts. No prior proposal was supplied. Each plan matched the earlier automated command output byte for byte. All three retained the original airflows and scores. Native replay covered 927 design checks, three reopened RVTs, fourteen reopened DWGs and reports of 12, 15 and 16 pages. Visual inspection of the 57 printed pages found no label collisions or cut text. Every dedicated host exited. The release decision is unchanged.

The [additional sensitivity run](../../docs/workflow/SPLIT_RATING.md) used 2,430.624 W gross cooling with the estimated fan heat included. The original three annual scenarios were unchanged. A fourth run in each project preserved the weather, fan, COP, heating and control inputs. The original sizing warning remained visible for every room. The extra runs had zero airflow-per-capacity warnings. The commercial and mixed runs retained an unused construction warning. The facility electricity changes were −7.60, −66.12 and −84.63 kWh/year, respectively. These changes quantify model sensitivity. No building equipment or control was improved by changing this input.

For exact replay of the retained original readbacks, use `python benchmarks/exposure/verify_ratings.py $root`. Each case folder contains the unmodified building and brief, with the new issue in `issued`. For a fresh comparison, copy the original inputs and common weather to a new external project root. Call `bsa_issue_room_air` for each case with model, brief, weather and out. Omit the proposal and refinement fields. Use `--save` with a fresh results path when checking new native files, since their file digests may differ.

## Independent installation after the trial

The [installation record](installed.json) covers commit `ddf6b7712bf2fac364dfdd1d5e06fbc2dae09392`. The source ZIP SHA256 is `9e27e57f7613ddfb75881b38b8392ad583d7e75b487ef82c368c4f527e3c2154`. One Setup.cmd invocation started with blank roaming and local profiles and no Python, py, pip, Node, Git or BSA on PATH. The existing workstation supplied licensed Revit and AutoCAD. The starter issue reopened with eight rooms, 47 scheduled members and two legible plots. The installed interpreter passed 117 selected tests across 19 modules.

Three fresh calls to the installed MCP server received the frozen buildings, brief and weather without proposals. The 927 checks, three automatic plan hashes and four hourly simulation totals per building matched the development reissues. All three RVTs and 14 DWGs reopened. The dedicated Revit processes exited. Visual inspection covered all 14 plots and the changed report pages. Grayscale rendering at 0.65 scale matched on all plots and 36 of 43 report pages. Only file digests changed in the extracted text on the other seven pages. No scan flagged clipped or intersecting label interiors. The project measurements remain outstanding.

Run the verifier without arguments for the public records. The command below checks the installation and replays the raw native evidence and EnergyPlus databases. The two delivery archives contain six unaltered blind issues and three separate reproductions. Eleven negative controls in `tests/test_exposure_results.py` cover altered installation, inspection, field, design, energy and release claims. The original three ties still stand.

~~~powershell
$p = Join-Path (bsa storage | ConvertFrom-Json).root "Archive/exposure"
python benchmarks/exposure/verify_install.py --setup "$p/BSA-ddf6b77-Setup.zip" --installed "$p/BSA-HVAC-Installed.zip" --raw "$p/rating/installed/full"
~~~

The original blind review ZIP and a later low-speed study used the same filename.
For the separate blind archive check, supply `--review` with the ZIP matching
`archives.review` in [installed.json](installed.json). The command above checks
the source archive, installed deliveries and raw records only.

## Independent checks after reveal

The [published record](evidence.json) includes all simultaneous and individual outcomes. Rebuild it with [collect.py](collect.py) in the source checkout containing the post-trial tools, using the external folder containing paired, results.json, candidate.json, tools.json, clean and installer-plots.json. Replay the original submissions and native readbacks with the commands below. Without the paired folder the public verifier recomputes only the recorded gate.

~~~powershell
python benchmarks/exposure/collect.py $trial "$trial/rebuilt.json"
python benchmarks/split-system/verify_evidence.py --evidence benchmarks/exposure/evidence.json --paired "$trial/paired"
python benchmarks/exposure/ceiling.py $trial "$trial/bounds.json"
~~~

[The numerical bound](ceiling.json) is a diagnostic with no release credit. The [checker](ceiling.py) starts from independent, outward-rounded indoor and visibility bounds. It relaxes some service, column and external separation constraints to avoid excluding a better proposal. A continuous relaxation alone leaves room for improvement. A second test retains one discrete choice per room and bounds the permitted acoustic energy with chords of the exponential over intervals of mean room utility. All windows are included. Each interval returned a positive lower bound on the violation or was infeasible at a target 0.0001 point above the accepted result. Within the numerical precision and fixed candidate space, even the relaxed choices cannot change a two-decimal outcome. This says nothing about alternative technologies, objectives or the quality of an actual installation.
