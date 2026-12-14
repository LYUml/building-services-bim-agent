# Independent HVAC delivery study

**Release decision for `1b6d0f4`** — [neither party completed both issues on any building](RESULTS.md). No pair qualified for a performance comparison. Keep these sites out of subsequent draws.

## Floor study preparation

The [locked sample and identity investigation](DRAW.md) record the original three sites and the resolution of a root GUID collision before independent production.

See the [execution contract](RUN.md), [original commission](TASK.md), [sampling rules](pilots.py), [isolated operator](contest.py) and [host dispatch](transport.py). Candidate `1b6d0f4` was built with scripts/build_candidate.py. Running the unmodified Setup.cmd once under the empty profiles took 478 seconds including downloads and native work. The 4,049 installed files matched the archive. The 8-room example with 47 schedule entries and two AutoCAD drawings reopened. Both plots matched the previously reviewed images. Large margins and heavy plan strokes remain. Revit exited. The control had the same Python and 75 library versions and could not import the agent through its interpreter. This is installation evidence only.

## First issue and change handoff

The [first issue receipt](initial-lock.json) covers six independent submissions. All six contained PDFs, five contained DWGs and one contained an RVT. The counts refer to nonempty files in the actual submissions. They exclude working copies and diagnostic recoveries. The missing models already preclude the required three accepted BSA sites. Changes to later issues cannot repair the sealed first issues.

The operator retained all 18 turn records, including five refused host requests and four failed host executions. Nine programs returned successfully. Each submission and its operator log were hashed together. The receipt lists those hashes in lexical order to keep the assignments private. The first round was locked and verified before the change was opened. Each revision station received its original input, common change and a byte-for-byte copy of its own initial submission. Performance review and revision outcomes are separate.

## Release criteria

See the [independent measurements and materiality rules](REVIEW.md) for the two rounds and the [separate development checks](measurements.json). Run `python benchmarks/independent-hvac/quality.py ROOT DRAW_SHA REVIEW_SHA` only after locking every anonymous review. A comparison still needs a frozen release, eligible draw, independent execution, drawings and engineering evidence.

This protocol covers independent delivery. [Low-speed](../low-speed/RESULTS.md) remains a failed release attempt and a placement regression. Its shared authoring and energy pipeline cannot establish an advantage in autonomous delivery.

Before selecting projects, freeze a committed candidate with all four spatial integrations, package manifest, installer, original task, sealed change, professional reference pack, sampling code, execution limits, independent review code and scoring rules. Reproduce installation by running Setup.cmd once in a clean Windows profile with only the licensed hosts provided. Compare installed bytes with the frozen package. Resume development on a new revision after any failed trial. Never revise the frozen trial or replace a failed submission.

1. Sample three distinct real sites of different uses. Retain provider, model identity, attribution, modification terms, checksums and the prior-use exclusion list. Exclude historical projects, development runs, earlier tests, installations, knowledge libraries and alternate exports of a known building. Use aggregate metadata and geometry for eligibility. No trial designs on prospective sites.
2. Supply the original architecture and the same project brief to both arms. No preselected rooms, mount lists, design solutions or scoring formulas in those inputs. Match model, reasoning effort, resources, time, documentation and native API access. The control may implement its own tools. It must not use BSA. Neither arm may read the other workspace. Keep both arms out of the hidden change and grading workspace.
3. Require independent engineering, native authoring and performance reports by each arm. Retain the actual model, room identities, assumptions, calculation and simulation inputs, issues, corrections and unresolved data. Use a common **read-only** reviewer. A shared service may handle host access but must never supply a design, issue a drawing or repair the submission.
4. Lock the initial submissions before revealing the same change request to both arms. Check propagation from the authoritative sources to loads, ventilation, equipment, terminals, connected networks, sizes, room conditions, annotations, schedules and the re-simulated report. Verify unchanged work and any dependencies. Preserve both issues and a rollback path. Keep all errors and refusals.
5. Reopen RVT and DWG in the actual hosts in each round. Check physical and editable service components, routes, clearance, sources and terminals, measured dimensions, duty, pressure, commissioning status, schedule quantities, plot scale, labelling and report consistency. Perform anonymous visual review. Seal all independent results before revealing the mappings. Keep separate the observed, declared, simulated and unresolved conditions.
6. Retain the existing minimum of three accepted BSA deliveries, at least two valid pairs, at least two engineering wins and superior means across accepted pairs and overall. Require both rounds. Freeze additional, domain-specific materiality thresholds and disqualifying regressions before the draw. A rounded numerical edge alone, invalid opponent, incomplete host access or shorter runtime cannot establish an engineering win. Report quality, completeness, change integrity, trade-offs and elapsed time separately.

## Seasonal correction in the office development case

Use the same local ROOT, links-omitted.ifc, revised brief and weather as in the boundary check below. Keep the prior air-1 issue from commit `8faecd6` for the fixed comparison. Put the identical brief in season-run/brief.json. Follow the [shared air workflow](../../docs/workflow/SHARED_AIR.md) with `bsa_design_plant` to season-run/design.json and `bsa_issue_plant` from the original inputs to season-run/issued. Replay with `bsa_review_plant` and run `bsa_reopen_hvac` on Air.rvt and the three DWGs to season-run/independent. Run the checker in the independent annual environment.

```text
python benchmarks/independent-hvac/check_seasonal.py ROOT ROOT/season-run
python -B -m pytest -p no:cacheprovider -q tests/test_bank_season.py tests/test_shared_annual.py
```

The [record](seasonal-result.json) covers 17 offices. The independent check repeats the source, duty, selection, port, sheet, report, annual and control checks. The submitted design and issue searches agreed. Eight alternatives included one infeasible flow trial. Seven completed 8,760-hour trials and the reopened simulation passed the evidence checks. The original common reset failed service with 2,057.58 occupied hours unmet in the worst room. The fixed qualified option and the seasonal option each recorded 9.25 hours. Their lower comfort share across rooms and assumed velocities was 81.16%.

At the same duties, simulated HVAC electricity fell from 22,546.25 to 21,807.21 kWh. The peak rose by 0.0036 kW. Rooms 301, 302 and 303 gained 79, 103 and 103 comfortable occupied hours at 0.1 m/s and 32, 96 and 96 at 0.2 m/s. Room 304 lost one hour at the latter speed. The one-hour tolerance and 1% peak bound were chosen during development after examining the trade-offs. Wider requests in exploratory runs cost several hours in individual rooms. The 3.28% saving is below the separate study threshold. This comparison uses the same development building, an imposed climate and assumed speeds. No field or blind result follows.

Verified 204 objects, 400 ports, 200 physical connections, 42 terminal paths, 34 openings and 155.27 m of duct on the shared design. The two task Revit processes exited. Visually reviewed the revised M-601 and report pages 2 to 6 and 21. M-101 and M-501 rendered identically to the previous reviewed AutoCAD plots. The remaining report bodies matched after excluding the page footer. The existing AutoCAD PDF PageMode warning recurred. The prior 20-page issue and new 21-page issue both passed read-only replay.

## Missing IFC boundaries

This development fault test uses the existing [KIT example by IAI](https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples) and three [BIM4EEB Project demonstration buildings](https://doi.org/10.5281/zenodo.6685810), 2022, CC BY 4.0. The latter omit the internal apartment layouts for privacy. Keep all project files local. See the [record](wall-result.json), [independent check](check_wall_cells.py) and [workflow](../../docs/workflow/IFC_ROOM_AIR.md#when-the-export-omits-room-boundaries).

In a new project put AC20-Institute-Var-2.ifc at original.ifc, keep the three BIM4EEB filenames and use the changed annual brief and station.epw below. Run the commands from the repository with an absolute ROOT. The first command creates two local fault fixtures with IfcOpenShell. No original is modified.

```text
python benchmarks/independent-hvac/check_wall_cells.py ROOT --strip
python benchmarks/independent-hvac/check_wall_cells.py ROOT
python benchmarks/independent-hvac/check_wall_cells.py ROOT --issue ROOT/air-1
```

Before running the second command call `bsa_survey_ifc_air` on each of the six files with the output `verified/STEM`. Before the third, put the changed annual brief in air-1/brief.json. Use links-omitted.ifc and this brief with `bsa_design_plant` to air-1/design.json and `bsa_issue_plant` to air-1/issued. Give each the same weather, no proposal. Run `bsa_review_plant` and then `bsa_reopen_hvac` with Air.rvt and the three Drawing.dwg files in sheet order into air-1/independent. Include the independent comfort dependency specified in the annual exercise. The checker uses the **original** declarations to reconstruct the loads and checks the modified source hash against the issue.

Removed all 1,000 space boundary relationships. Four floors recovered 79 rooms covering 1,790.74 m². Checked all 326 room and wall pairs against the original wall identities and exposure flags, and 206 external windows against the original owners. Three roof rooms remained unresolved. Removing the space records too left the same 79 candidate outlines with zero confirmed rooms. The three privacy shells returned 7, 134 and 5 closed cells respectively in Finland, Italy and Poland. All stayed under review, with 57 and 56 unfilled wall opening holds in Italy and Poland.

The 17-office design and issue searches returned identical design and comparison records. Recomputed every completed trial, the selected system and the installed case from hourly outputs. The selected banks and networks, 45 occupants, 6,678 m³/h each way, 1,397 m³/h outdoor, 30.0492 Pa minimum spare and 22,546.253 kWh HVAC match the intact case. Verified 204 reopened objects, 400 physical ports, 42 terminal paths, 34 openings and no native warnings. Both dedicated Revit processes exited. The separate review checked 942 keyed sheet texts. The complete AutoCAD census contained 951 texts, including frame details. Only the source fingerprint changed on each sheet. Visually inspected M-101, M-501 and M-601 and the last report page, which now identifies the inference. The other 19 pages rendered identically to the reviewed original. AutoCAD plot PDFs still have duplicate PageMode entries. Geometry inference does not confirm airborne performance or construction details.

## Windows preflight and two-round records

The [development preflight](preflight.json) used the committed reader candidate. Build the archive from the specified commit, retain the build receipt and run [clean_release.py](../whole-floor/clean_release.py) once with the installed Autodesk hosts. In the following command SETUP is the folder containing BSA and clean-release.json. CONTROL is a new directory. Omit `--prepare` on repeat checks.

```text
python benchmarks/independent-hvac/parity.py SETUP ARCHIVE BUILD_RECEIPT CONTROL --prepare
python -B -m pytest -p no:cacheprovider -q tests/test_independent_hvac.py tests/test_reopen_hvac.py
```

All 4,031 packaged files matched. The eight-room setup example reopened with 47 schedule members and two sheets. Both plots rendered as in the previous check, including the large margins and heavy strokes. The installed MCP repeated the changed split inspection. The Revit API enumerated some ports in a different order. Both original hashes remain in the record. The independent reader sorts only unordered collections for its second fingerprint and preserves axes, coordinates and connections. All 40 objects, 80 ports and four DWGs matched.

Python, base executable and 75 library versions matched between separate environments. Only one imported BSA. In [isolation.py](isolation.py) call `initialize(new_directory)` once, then `reserve(new_directory)` for each new station. Before work call `inspect` with the vault sentinel and every retired sentinel. The operator probe reads one byte only from disposable test files to confirm access is denied. Use `session_command` with those same **directories** as barriers. Store command output privately. Require actual artifacts and inspect the trace for refusals and boundary violations. Call `retire` after copying out. Never place a checkout, installation or active station in the protected set. An elevated Windows deny can outlive its command. Removed test restrictions on the development checkout and installation and confirmed both readable again.

The four alternating sandbox probes found one, two, three and four unreadable sentinels. In preliminary Codex runs three of four turns declined a protected-path probe despite successful process exits. The final two Codex processes were asked only to inspect a local script and write their own import results. Both succeeded. Windows still requires root read access outside the protected trial folders in this configuration. No claim of machine-wide BSA exclusion follows. Disallow control access to any BSA implementation, audit commands and keep a breached or unverifiable attempt out of valid comparisons. Neither side should start Autodesk inside the sandbox. Use an operator to check and run each side's own host programs, without a shared authoring step.

Use [seals.py](seals.py) inside the private vault. Keep each returned digest outside its directory. `lock_contract` records installation, tests, resources, brief and a salted commitment to the change. After selection, `draw` assigns private per-case labels. `start` stages identical inputs. Copy only the applicable input and, for the second round, that station's previous submission. Preserve its returned files and the operator log, including an empty delivery or refusal. `finish` locks all six attempts before the second start can disclose the change. Pass the six initial and six revision evidence folders to `lock_review`. Each verdict must identify its sealed attempt with evidence per gate. `reveal` verifies the frozen inputs, both rounds and all reviews. A sealed review can record a failure. Seals protect the chain of evidence and still require independent substantive checking.

## Independent host readback

From the [native readback entry](../../docs/workflow/COORDINATION_TOOLS.md#reopen-a-standalone-hvac-submission) open each locked RVT with its DWGs in sheet order. Use a separate fresh destination for each submission. The host operator only sees the RVT and DWG paths. Keep all model and drawing digests from the initial lock outside the submission. Check those digests against the files and keep the operator output in the review workspace. Then run this separate check, which has no BSA imports.

```text
python benchmarks/independent-hvac/ports.py CAPTURE Air.rvt M-101/Drawing.dwg M-501/Drawing.dwg M-601/Drawing.dwg
```

Substitute the actual filenames in capture order. Add `--summary` for a trace digest and counts. Exit 2 indicates failed or outstanding physical checks. Save full traces for review. The examiner matches both ends, owner and port IDs, physical references, direction, system, size and origin. It checks curve endpoints and flow, follows each terminal to a serving unit, and compares both reversible lines and the gravity drain. This profile expects marked, balanced air trees, straight two-ended runs, terminal categories and dedicated point-to-point split connections. Use the words Gas, Liquid and Condensate in English system names for this profile. The 0.5 mm position, 0.05 mm section, 0.05 m³/h connection and 0.1 m³/h junction tolerances and 1% slope floor are study criteria. The AutoCAD census uses millimetre model space. Independently reconcile the task scope, expected equipment and routing, required slope, actual bores, drawings, submitted plots, calculations and reports. A fully omitted system cannot be discovered from a connector graph alone.

The [development captures](reopened-ports.json) used Revit 2027.3 and AutoCAD Core Console. All five dedicated review processes exited and there were no Revit warnings. For the split examples use M-001, M-101, M-102 and M-501. The JSON counts all model-space text including frame text.

| Reopened submission | Objects | Ports | Terminal paths | Supply and return each m³/h | DWGs | Linear dimensions | Physical result |
|---|---:|---:|---:|---:|---:|---:|---|
| Shared, 39 people | 160 | 312 | 34 | 5,940 | 3 | 18 | Pass |
| Shared, 45 people | 204 | 400 | 42 | 6,678 | 3 | 18 | Pass |
| Previous split revision | 40 | 80 | 8 | 2,937.6 | 4 | 14 | Four drain direction errors |
| Reissued split baseline | 40 | 80 | 8 | 2,512.8 | 4 | 14 | Pass |
| Reissued split revision | 40 | 80 | 8 | 2,937.6 | 4 | 14 | Pass |

For the [one-minute office exercise](office-change.json) replayed both designs and issues from the same original IFC and briefs, giving the changed design the new first issue as `revise_from`. Used both room-air reviews and `compare(before, after, 60)` in [the independent checker](check_office_change.py). Only generated file hashes changed in the numerical record. All eight drawings rendered identically to the reviewed plots, as did 44 of the 49 report pages. Visually checked the five pages carrying revised hashes. AutoCAD PDFs still give duplicate PageMode notices. Office 201 changes from three to seven occupants. Its air duty increases from 145 to 263 L/s, duct diameter from 254 to 355.6 mm and gas tube from 9.525 to 12.7 mm. Ten physical items change, thirty are retained and modelled annual facility electricity rises by 341.989 kWh. Actual refrigerant operation and downstream drainage after the proposed air break remain unverified.

### Clean installation before the reader change

For development revision `69d36baccd04d835f9c0db68ffbf86feb3e38152` built source archive SHA-256 `4385c9bf59ec9cfed2d762845a1d4232b74683f34ba6adc31d20cf54cda826d0`. Ran [clean_release.py](../whole-floor/clean_release.py) on Windows with Setup.cmd once in empty application profiles, no existing command-line dependencies on PATH and installed commercial hosts. All 4,026 unpacked files matched. Revit reopened the eight-room example with 47 schedule members and exited successfully. Reviewed both AutoCAD plots. The plan has substantial empty space and heavy lines. Replayed the two shared studies with the installed MCP. This installation predates the new readback command and cannot qualify a later release.

## Annual control in partitioned offices

This is a development regression on the same KIT floor used below. Start with the original and changed briefs under “Shared air in partitioned offices”. Apply `with_simulation` in [check_shared_air.py](check_shared_air.py) to each and write `annual-base/brief.json` and `annual-change/brief.json`. Only the occupancy of office 304 changes, from three to nine. Place the [Zurich Affoltern TMYx 2009–2023 EPW](https://climate.onebuilding.org/WMO_Region_6_Europe/CHE_Switzerland/ZH_Zurich/CHE_ZH_Zurich.Affoltern.066640_TMYx.2009-2023.zip) at `station.epw` alongside `institute.ifc`. The digest and imposed conditions are in [annual-settings.json](annual-settings.json). This comparison climate does not identify the site.

For each CASE call `bsa_design_plant` and `bsa_issue_plant` as below, adding weather `station.epw` to both. Omit proposal to repeat the full search. Compare design, plan and trial records. Replay `bsa_review_plant` or `bsa coordination review-plant` on model, brief and issue folder as in [the workflow](../../docs/workflow/SHARED_AIR.md). For a separate check install pythermalcomfort 4.8.1 in the checker environment with the IFC and report dependencies and run `python benchmarks/independent-hvac/check_shared_air.py PROJECT_ROOT --annual`. See [recalculation code](check_shared_annual.py) and [recorded results](shared-annual-result.json).

| Occupants | Worst occupied unmet h, first to installed | Minimum comfort hours at 0.1 / 0.2 m/s, installed | HVAC electricity kWh, first to installed | Inline heaters | Physical paths |
|---|---:|---:|---:|---:|---:|
| 39 | 1,727.83 → 9.25 | 3,002 / 2,666 | 16,963.275 → 17,983.034 | 2 | 34 |
| 45 | 2,057.58 → 9.25 | 2,991 / 2,666 | 18,943.444 → 22,546.253 | 8 | 42 |

Each issue checks four air units serving 17 offices over 8,760 hours with a five-minute zone step. Six completed trials and one installed simulation per issue were checked. See the changed search log for a rejected flow increase. Predictive reset and increased volume alone missed the comfort target. The accepted simulations use selective electric heat. The worst room clears the 2,628 h target by just 38 of 3,285 occupied hours under the second speed assumption. The occupancy revision costs an estimated 4,563.219 kWh per year. Supply increases from 5,940 to 6,678 m³/h, outdoor air from 1,073 to 1,397 m³/h and minimum spare pressure falls from 36.96 to 30.05 Pa. The speeds, electrical conversion, schedules and controls are assumptions. Confirm actual distribution, heater ratings, protection and commissioning separately.

Reopened both RVTs, checked 160 and 204 editable objects and 34 openings per issue. Changes reached offices 301–304 and preserved 94 northern objects. Reopened M-101, M-501 and M-601 in AutoCAD for both cases and checked 1,790 text items. Visually reviewed all six plots and 38 report pages separately from the machine receipts. No visible clipping or overlap found. AutoCAD PDFs produced duplicate PageMode notices. Both Revit jobs exited without host warnings. These development cases are excluded from sampling.

## Return air in partitioned offices

Run the shared-air exercise below in sibling folders `return-base` and `return`. For each brief use `with_return` from [check_shared_air.py](check_shared_air.py) on the corresponding original or increased-occupancy task before calling the two plant tools. This development assumption permits internal return between offices on the same unit, includes a mixing box in each unit and requires an outdoor share of at least 15%. Retain the higher fraction needed by any individual room. Use `python benchmarks/independent-hvac/check_shared_air.py PROJECT_ROOT --return-air` on the issued pair. The checker fixes the original briefs and recovers the air split from the terminals and room programme independently.

| Case | Total supply m3/h | Outdoor and relief each m3/h | Cooling kW thermal | Fans kW electric | Reopened paths |
|---|---:|---:|---:|---:|---:|
| 39 people | 5,940 | 1,073 | 44.26 | 1.530 | 34 |
| 45 people | 6,678 | 1,397 | 50.50 | 1.779 | 42 |

The [result](return-air-result.json) preserves 90 northern objects. The altered western unit delivers 654 m3/h through a 224 mm intake and discharges the same flow through a 355 mm relief duct after pressure correction. Reopened M-101 shows the two sizes at the respective hoods. M-501 retains fractional millimetres for the opening centres. Compared with the outdoor-only designs below, these are changes to simultaneous design duties. Annual electricity, measured flows and site approval are outside this comparison.

## Shared air in partitioned offices

Use a fresh project root with the known KIT AC20-Institute-Var-2.ifc named `institute.ifc`. See [the original source](https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples) and the checksum in [the read-only check](check_shared_air.py). Use one copy of [shared-air.json](shared-air.json) as `base/brief.json` and another as `changed/brief.json`. In the latter set only `room_program.rooms` to `{"a180167":{"source":"Revised brief","people":9}}`. This targets office 304. The named scope still selects all 17 offices from the raw floor and explicitly excludes five corridor and sanitary spaces.

For each CASE run `bsa_design_plant` with model `institute.ifc`, brief `CASE/brief.json` and out `CASE/design.json`. Then run `bsa_issue_plant` on the same two inputs with out `CASE/issued` and omit proposal. The CLI equivalents use the positional inputs and host flags below. From the repository run `python benchmarks/independent-hvac/check_shared_air.py PROJECT_ROOT`. It uses no BSA imports. It recovers room volumes and exterior surfaces from the IFC, checks thermal and air duties, walks physical connections, verifies fan and coil targets, checks the paired DWG schedule and opening register and compares the unaffected northern circuits. The checked evidence is in [shared-air-result.json](shared-air-result.json).

| Development case | People | Paired terminals | Supply m3/h | Cooling kW thermal | Fans kW electric | Objects | Proposed openings |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original | 39 | 17 | 5,940 | 66.22 | 1.573 | 156 | 34 |
| Increased occupancy | 45 | 21 | 6,678 | 74.32 | 1.819 | 188 | 34 |

The west unit changes from envelope B to C. The planner splits four pairs into eight, hands office 305 to the east bank and keeps all 90 northern objects consistent in mark, selection, duty, size and position. Each submission rebuilds native services from the formal source. Revit element identity is specific to each file. The checker compares the engineering marks across files. Retain the earlier folder for rollback.

The current path assumes aligned rectangular bays with an exterior end, general extract, known wall sections, external plant space and explicit authority to propose penetrations. It explores contiguous end-fed groups, discrete supply temperatures and fan envelopes. The ranking first minimises all-outdoor volume, then installed airflow range, design fan power, barrel area and length. Reported design conditions use coincident loads and a common temperature reset. The 50 mm head, 35 mm annulus and 2.1 m minimum headroom are test inputs. The lowest predicted face clearance is 2.109 m. The wall geometry is IFC reference material with proposed openings. Structural, fire, maintenance, actual fan and weather performance remain unverified. The increased case uses 5.90 times its minimum outdoor air. Compare return-air alternatives when authorised. Neither case enters the independent contest.

## Shared system development regression

Use the historical plant case 2 shell with the SHA-256 in [plant-final.json](../../docs/evidence/plant-final.json) and [the original brief](../plant/brief.json). In an empty project create folders named `550`, `385`, `reserve` and `330`, each with building.json and brief.json. Keep the 550 files byte-identical. For 385 and 330 set only `fan_budget_pa` to the indicated number. For reserve use 385 and add `fan_reserve_pa` of 15. These are imposed pressure budgets for testing.

For each folder run the following commands from the project root with its folder name in place of CASE. The equivalent tools are `bsa_design_plant` and `bsa_issue_plant`. Omit the proposal so both entries solve independently. Configure the host paths through Setup.

```text
bsa coordination design-plant CASE/building.json CASE/brief.json --out CASE/design.json
bsa coordination issue-plant CASE/building.json CASE/brief.json --out CASE/issued --revit REVIT_EXE --runner PYREVIT_RUNNER --autocad ACCORECONSOLE_EXE
python benchmarks/independent-hvac/check_pressure.py PROJECT_ROOT
```

Run the last command once from the repository. It reads all four folders without importing BSA. Both entries must reject 330 before writing files. The unit and terminal alone consume 330 Pa. The three successful cases retain 7,560 m3/h, the eight pairs, routes and extract side. The supply index falls from 404.93 Pa to 384.82 Pa with four bores changed, then to 369.87 Pa with nine. Added barrel areas are 1.280 and 2.729 m2 against baseline. Review the changed mains, shafts, intake and branches and confirm both sizes on every schedule. Inspect plot legibility separately. See [results](pressure.json).

The optional `fan_curves` object requires a nonempty `source`, `basis` equal to `design_path_pa` and separate `S` and `E` arrays of increasing flow and corresponding available pressure pairs in m3/s and Pa. Use compatible pressure definitions including unit losses. The usable limit is the lower of the curve and project budget less any explicit reserve. Extrapolation fails. No curves were provided for Berlin. These checks establish design-flow pressure targets. Actual fan speed, fittings, damper selection, shaft fire treatment, sound and measured air delivery remain open.

Visually reviewed six AutoCAD plots and 23 report pages including identical renderings. Matched revised runouts, weather leg, twin riser callouts and keyed supply / extract schedules. Kept all 30 slight off-axis warnings per model and the duplicate PageMode notices from AutoCAD plots. The receipts record host results before visual review. Both Revit and AutoCAD console processes exited.

## Model provenance findings

* RWTH explicitly describes DigitalHub as a fictional teaching project in [section 6.1.1](https://publications.rwth-aachen.de/record/851025/files/851025.pdf#page=125) and [a second dissertation](https://publications.rwth-aachen.de/record/1006494/files/1006494.pdf#page=158). Exclude it despite secondary listings calling it real.
* The Esplanades architecture is [already a BSA example](../../src/bsa/knowledge/case_samples.py). Tallinn and KIT have already been surveyed. Exclude all versions of those buildings.
* [Swiss Dwellings v3](https://zenodo.org/records/7788422) contains mixed-use and residential projects. The current holdout has 1,227 buildings at 556 sites after the previous 25 sites and development partition are excluded. Every remaining building has a residential component. A different room label alone does not establish a new building type.
* [Fischer et al., TU Wien](https://researchdata.tuwien.at/records/wzp90-dmf60) describe an architectural IFC4 derived from approved Vienna project drawings. [Depositor rights](https://api.datacite.org/dois/10.48436/wzp90-dmf60) identify CC BY 4.0. Confirm building type, actual construction and identity before consideration. The [separate route exports](https://researchdata.tuwien.at/records/n0mcf-ghs19) represent analysis results for the same project. Exclude them.
* [McArthur et al.](https://data.mendeley.com/datasets/d46d58z9hs/1) publish two sample buildings in multiple formats. The deposit specifies CC BY NC 3.0 and describes the IFC exports as visual references lacking the custom parameters. Keep outside the distributable study pool pending use and identity checks. [IFC architectural building models](https://zenodo.org/records/6397164) supplies insufficient real-building provenance.
