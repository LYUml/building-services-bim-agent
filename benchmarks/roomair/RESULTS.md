# What changed when the same designer could use BSA

On three residential buildings, the design checks passed for both arms. Both missed the same two rooms on the primary comfort screen. The difference was in time. BSA took 440.86 seconds across the three design sessions, compared with 598.33 seconds for stock Codex. This is a 26.3% reduction in this sample. Including the separately timed shared delivery jobs gives 760.63 and 841.00 seconds respectively, a 9.6% difference. Cold starts, downloads and ordering can affect these timings. Each arm ran once per building.

[Protocol](PROTOCOL.md) · [Task](task.txt) · [Brief and data sources](brief.json) · [Numerical evidence, file hashes and visual observations](evidence.json)

## Fixed study

The [frozen commit](https://github.com/LYUml/building-services-bim-agent/tree/9dc84b7d51d97e59786e207179401cfce0aa5251) predates the sample draw. The [Swiss Dwellings v3 dataset](https://zenodo.org/records/7788422) is by Matthias Standfest et al., Archilyse AG, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The test used normalized metric polygons with real internal partitions, doors and windows. Some heights can be defaults. Three held-out residential sites supplied eight storeys, 903 source elements and 137 source areas. The brief selects 42 habitable rooms. There was no existing as-built Revit model or surveyed HVAC installation.

Six independent ephemeral Codex CLI sessions used gpt-6.2-sol, identical settings, a 1,500 s design limit and the same two files per pair. The assisted sessions used the installed BSA design command. The stock Python environment had no BSA. Both arms used the same frozen native issue and EnergyPlus services afterward. This measures the value of design assistance only. The stock designer did not operate Autodesk directly.

The first pair's progress log disclosed a role once before grading. The judge used fixed tests. All six original plans were retained and checked by digest. A second random ordering hid solver identities for the 16 plots and six reports. Visual notes were locked before the mapping was used to compile results. The run was partially masked. The current runner suppresses the role in progress messages.

| Building / site | Floors | Rooms | Checks passed per arm | Design seconds BSA / stock | Local ducts m BSA / stock | Mean plan coverage both | Primary comfort both | Higher air speed both |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 5308 / 3432 | 2 | 8 | 51/51 | 96.94 / 155.05 | 2.400 / 2.408 | 100.0% | 8/8 | 6/8 |
| 3125 / 1194 | 2 | 14 | 87/87 | 136.44 / 178.34 | 4.200 / 4.200 | 98.2% | 14/14 | 11/14 |
| 324 / 158 | 4 | 20 | 123/123 | 207.48 / 264.94 | 6.020 / 6.400 | 99.2% | 18/20 | 17/20 |

- Both achieved 3/3 native deliveries and 2/3 combined passes under the project criteria. A length total of 12.620 m versus 13.008 m covers only the two short supply and return connections for each indoor unit. No refrigerant lines or trunk network were included.
- Revit reopened six RVTs, with 420 editable mechanical instances checked by rollback and 336 reciprocal physical connections checked at both ports. The independent reader compared room areas, element identities, selected pairs, directions, diameters, terminal duties and locations. All dedicated Revit jobs exited successfully.
- AutoCAD reopened 16 DWGs. The reader checked native export identity, positions, dimensions, labels and schedule correspondence. All 16 plotted plans and six reports (48 pages) passed legibility review. The 14-room reports have a sparse continuation block. The PDF reader warned about duplicate PageMode metadata in AutoCAD plots. Review covered the rendered content and the reopened native entities. Visual acceptance covers the printed scope only.
- The 18 EnergyPlus 25.2 weather years each had 8,760 hours, 12 monthly intervals, a reconciled annual meter and zero reported simulation warnings. See [completion checks](../../docs/energy/ENERGY_COMPLETION.md) for the engine-specific status handling. Total annual electricity of the served rooms was 87,547.64 kWh with BSA and 87,547.68 kWh with stock. This difference is negligible. It is a model estimate with the imposed Zurich reference climate.
- The project screen requires at least 80% of 3,285 awake hours in each room to meet both absolute PMV at most 0.5 and PPD at most 10%. The sum of heating and cooling unmet hours must stay within 120 hours per room per year. At 0.1 m/s relative air speed 40 of 42 rooms passed. At 0.2 m/s only 34 passed. Assumed local air speed needs site verification.

## Follow-up after the score was locked

The [four licensed source ports](../../src/bsa/spatial_review/upstream.json) entered BSA after the freeze. Applying the new review to all six deliveries confirmed measured enclosure coverage, zero unresolved BCF references and the same two primary comfort concerns on building 324. Eight additional air-speed concerns were raised per arm across the three buildings. These checks did not change the frozen scores. A separate development control with three added columns is described in [the reuse survey](../../docs/REUSE_SURVEY.md).

For building 324 the BSA issue is the original case-3/B-issue. Using the [follow-up code](https://github.com/LYUml/building-services-bim-agent/tree/bcc575308252e49d084ad2890d9bd971083464e4), issue a separate option with a new output directory. The equivalent MCP call uses `bsa_issue_room_air` with `refine_from` and no `proposal`.

```powershell
bsa coordination issue-room-air case-3/inputs/building.json case-3/inputs/brief.json --weather climate.epw --refine-from case-3/B-issue --out Targeted --revit $revit --runner $runner --autocad $autocad
```

A different randomization may place the assisted submission in A. Use its actual original directory. The command checks the prior proposal, building, brief, RVT, reopening record and annual result digests. It repeats both the original and the lower-SHGC runs, checks their EnergyPlus inputs, meters and per-room results, and verifies the selected glazing assignments in SQL. A separate control-temperature run isolates the heating setpoint effect. The targeted case keeps equipment, loads, airflow, locations and setpoints fixed. Six modelled panes in two rooms have a proposed SHGC of 0.31 instead of 0.45. Reopened room comments and M-002 and M-003 carry the conditional targets.

| Room | Awake comfort before | With target | Cooling unmet hours before | With target |
| --- | ---: | ---: | ---: | ---: |
| Z007 | 73.85% | 87.06% | 63.0 | 0.5 |
| Z012 | 73.97% | 87.15% | 62.5 | 0.5 |

The conditional case reached 20/20 primary room screens. It used 42,638.94 kWh/year versus 42,791.08 originally, a reduction of 152.13 kWh/year calculated before rounding. The uniform lower-SHGC option used 42,683.69 kWh/year. The higher air-speed case still flagged Z001, Z016 and Z018. The three topics remain in BCF. The proposed glazing needs product, daylight and constructability checks. It is a target in model comments and simulation surfaces, with no claim of an installed retrofit.

## Verification

From a checkout, run `python benchmarks/roomair/verify_evidence.py` to recompute the comparisons and match the anonymous visual records. To re-audit the original native files where locally available, supply `--paired $dir --targeted $targeted`. The second mode reruns the independent checks on the saved readbacks, exported CAD entities and annual SQL, without modifying the deliveries. Fresh trial executions will have different identities and timings. Follow the [protocol](PROTOCOL.md) to run those separately.

## Installation and limits

Both source candidates were tested with Setup.cmd in separate, empty dependency caches and app-data profiles on the same Windows machine with licensed Revit and AutoCAD. Python, pip, Git, Node and BSA were absent from the starting PATH. Each installation ran its own floor self-check. The follow-up MCP issue downloaded the pinned EnergyPlus archive on demand (SHA-256 4136901f7e1708f6536d84278e26ad88b414c7efc905febf6d49c2539a36f3cd), used the second installation, retained the original plan and reopened one additional RVT, four DWGs and an 11-page report. Both BSA archives are internal test candidates. The raw runs, installers, climate files and binaries remain outside source control.

A focused regression run passed 49 tests across room air, plant, MCP, native drawing documents, energy setup and completion, spatial coordination and IFC/BCF. Seven additional evidence tests protect the original score and reject changes to pair identity, reported comfort, visual acceptance, the original proposal link, connection count and yearly electricity.

The drawings show room-level recirculating ducted splits. Original ventilation and wet-area systems are assumed to remain. The architectural context uses reference geometry. Indoor units use editable connection envelopes and the outdoor unit is specified by model only. Catalogue checks use the declared Daikin nominal duty and Titus isothermal throw data, at the listed speeds and within their lookup ranges. Generic DX curves, reference climate and room-average comfort assumptions cannot establish local draft, acoustic performance, installed air balance, manufacturer operating limits, maintenance access, drainage, refrigerant safety or regulatory compliance. No construction release or general performance advantage follows from this study.
