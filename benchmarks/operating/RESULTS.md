# Whole-window and part-load comparison

**Release held.** Three accepted pairs, three ties and zero strict wins. BSA and stock Codex both averaged 87.705584. The [frozen protocol](PROTOCOL.md) requires two wins and higher means. The original [decision](evidence.json), [diagnostics](audit.json) and [numerical bound](ceiling.json) remain separate. No post-trial repair counts toward the result.

| Survey building | Use | Active levels | Rooms | Windows | BSA | Stock | Checks per arm | Installed command exit in BSA session |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1322 | Single residential unit | 1 | 3 | 5 | 89.3005 | 89.3005 | 184 | 1 |
| 18276 | Offices and housing | 4 | 8 | 50 | 87.9778 | 87.9778 | 896 | 1 |
| 1958 | Multi-unit residential | 4 | 8 | 97 | 85.8385 | 85.8385 | 1,319 | 0 |

## What the comparison measures

* The frozen revision was `2a07a91563d387d01c366196a64224925184d48b`. The source ZIP had SHA256 `fd4384dc890f9c251563a88d2bb095f1a3892217b10b3d72bb1fcc57e9eff272` and 3,898 verified committed members. One Setup.cmd run used fresh profiles, dependency caches and a system PATH without Python, Git, Node or BSA. The Windows workstation retained licensed Revit and AutoCAD. The eight-room installer example reopened with 47 schedule members, two visually reviewed plots and a clean Revit exit.
* Three unseen sites from [Swiss Dwellings v3](https://zenodo.org/records/7788422) by Matthias Standfest et al., Archilyse AG, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We derived survey geometry, selected perimeter rooms and proposed services. The 317.13 m² sample covers three configurations and two uses. The mixed stratum had one eligible site. No sites were replaced.
* Six fresh Codex CLI 0.177.4 sessions used gpt-6.2-sol, medium effort, matched Python and numerical packages and 1,500 seconds each. All prompts have the same digest. Each pair had identical survey, allowable stations, catalogue, weather, brief and equations. The stock interpreters lacked BSA and generated independent code. BSA sessions called the installed designer once each. **Two calls returned exit 1 without diagnostic output.** Those sessions completed proposals through their own code. The six session exits were zero. These results cannot establish that the installer alone completed all three designs. Total session times were 1,631.10 s and 1,678.97 s, respectively, with pairs running concurrently.
* Each submission went unchanged to the same native authoring, simulation and reading tools. This compares design choices. Stock did not have to implement the Revit, AutoCAD or reporting integrations. All 19 choice objects match after JSON parsing in each pair. Input preparation, fixed equipment choices, prescribed routes and the shared operator constrain what the test can distinguish.

## What reopened

Per arm the checks found 190 editable objects, 76 physical air connections and 114 service connections in three RVTs. All dedicated Revit processes exited. The 18 DWGs per arm reopened in AutoCAD. Visual review covered 36 plots and 90 performance pages. All 42 reviews were locked before revealing identities. The paired plot rasters matched exactly. For each pair, 2 report pages had different renders, including simulation and file identifiers. The review lock SHA256 is `03aef6b576b11634210725471dca7aca5b07e89f0b55c229cfc9925bcd804c3e`.

| Building | Liquid m | Drain plan m | Worst loaded coverage | Worst low tap | Critical window | Centre peak dBA | Common sample peak dBA | Whole-window bound dBA |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| 1322 | 6.760 | 4.570 | 98.36% | 94.77% | o53 | 40.37 | 41.45 | 41.56 |
| 18276 | 20.675 | 18.835 | 99.92% | 97.23% | o428 | 41.71 | 42.75 | 42.75 |
| 1958 | 20.345 | 15.505 | 100.00% | 98.97% | o600 | 42.88 | 44.56 | 45.21 |

Both arms used FDXM25F9, RXM25R9 and TMS20 in every selected room. Gas runs matched liquid lengths. The proposed drains fall at 2% to local air breaks. The loaded fan estimate was 95.03% of the 145 L/s design flow. The visible plan fraction at a catalogue throw cannot demonstrate occupied-zone velocity. The whole-window value sums the highest contribution from each source independently. No field measurements were provided for these buildings.

| Building | Facility kWh | HVAC kWh | Original warnings | Near-rating change kWh | Remaining warnings |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1322 | 7,953.13 | 5,315.16 | 4 | −24.65 | 1 |
| 18276 | 16,770.11 | 8,950.74 | 9 | −54.12 | 1 |
| 1958 | 15,756.88 | 9,024.76 | 9 | −36.85 | 1 |

All six base runs and sensitivity runs covered 8,760 hours. [Audit](audit.py) checks EnergyPlus SQL meters and the changed coil inputs. The alternate capacity basis removes the 19 flow-per-watt warnings per arm. One non-convex receiver warning and two unused-construction messages remain across the three cases. The weather, loads and envelopes were controlled assumptions. The differences do not establish energy savings. Building-wide ventilation, actual fan curves, field acoustics, downstream drains, support, fire protection and the 3.625 mm dry plenum allowance need separate confirmation.

## Diagnostic after reveal

The [independent bound](../exposure/ceiling.py) takes the longest available clean, filter-loaded and low-speed throws at each span, even if different products would be needed. It relaxes access constraints and computes distances to the original window solids. A total of 5,181,844 indoor positions and directions survived the initial relaxed envelope. The continuous bounds alone are loose. The integer chord check excluded improvements of 0.0001 points in all three cases within solver tolerances. None could change the winner at two decimals. This is a numerical result for this finite objective only. It gives no release credit or evidence of a global optimum for the building.

Use the [protocol](PROTOCOL.md) for the original runs at the frozen revision. The following post-reveal commands use the current analysis code. The first uses only public data. The others require the local sealed records and fresh output paths. Keep the source archive, design workspaces, console traces, model files and SQL databases outside the repository.

```powershell
python benchmarks/split-system/verify_evidence.py --evidence benchmarks/operating/evidence.json
python benchmarks/split-system/verify_evidence.py --evidence benchmarks/operating/evidence.json --paired "$trial/paired"
python benchmarks/operating/audit.py $trial "$trial/replay-audit.json"
python benchmarks/exposure/ceiling.py $trial "$trial/replay-ceiling.json"
```

## Engineering follow-up outside the blind comparison

After release was held, we profiled the failed invocations' inputs and improved the [search bound](../../src/bsa/split_system/shadows.py). In three empty project folders we ran `bsa coordination design-room-air building.json brief.json --out plan.json` once each with the development code. We supplied only the two frozen inputs and compared the choices with both locked plans after exit. The [automatic replay](automatic.json) retained all choices and passed all 2,399 independent checks in 22.828, 39.750 and 20.344 s respectively. The original installed command separately completed the first case in 493.953 s with a byte-identical full plan. Timings are local observations under concurrent load. The blank nonzero exits inside the paired sessions alone do not identify their cause. No credit was added.

### Fresh install and automatic native delivery

The [reissue record](standalone.json) covers commit `011aab4319ce43c066e08715875b7b640c144be5`. The SHA256 of its source ZIP was `e05dfb7725081959ac410fe3a4d1bf164bb26b948ecde94f775762ad6a06be48`. The same empty-profile setup procedure passed with 3,909 source members. All 68 files across the installed split, room air, plant and spatial review packages matched the archive. Both example plots were checked. The imported example leaves wide margins and contains existing zero-flow entries.

| Building | Original installed design s | Updated design s | Updated installed MCP issue s | Field observations pending |
| --- | ---: | ---: | ---: | ---: |
| 1322 | 493.953 | 22.828 | 93.627 | 26 |
| 18276 | 824.531 | 39.750 | 157.990 | 101 |
| 1958 | 54.218 | 20.344 | 140.530 | 148 |

Start the installed MCP with the hosts recorded by Setup.cmd and a fresh project root. Place the original building.json and brief.json in each case folder and the original climate.epw in the project root. Call `bsa_issue_room_air` with model, brief, weather and a new output folder. Omit proposal and refine_from. Run `bsa_check_split_measurements` against its blank field-template.json. Each reissue produced the same full plan bytes as the two command runs, retained the same three annual scenarios, passed the independent design and native checks and exited Revit. The 18 plotted sheets and 39 of 45 performance pages matched the original reviewed rasters. We inspected the six remaining pages directly. AutoCAD again emitted duplicate PageMode dictionary entries in its plot PDFs. The files rendered correctly. All three blank field submissions remained under review.
