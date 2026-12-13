# Independent HVAC delivery study

## Release criteria under development

This is the scope for the next comparison. No cases are drawn and no benchmark result is claimed here. [Low-speed](../low-speed/RESULTS.md) remains a failed release attempt and a placement regression. Its shared authoring and energy pipeline cannot establish an advantage in autonomous delivery.

Before selecting projects, freeze a committed candidate with all four spatial integrations, package manifest, installer, original task, sealed change, professional reference pack, sampling code, execution limits, independent review code and scoring rules. Reproduce installation by running Setup.cmd once in a clean Windows profile with only the licensed hosts provided. Compare installed bytes with the frozen package. Resume development on a new revision after any failed trial. Never revise the frozen trial or replace a failed submission.

1. Sample three distinct real sites of different uses. Retain provider, model identity, attribution, modification terms, checksums and the prior-use exclusion list. Exclude historical projects, development runs, earlier tests, installations, knowledge libraries and alternate exports of a known building. Use aggregate metadata and geometry for eligibility. No trial designs on prospective sites.
2. Supply the original architecture and the same project brief to both arms. No preselected rooms, mount lists, design solutions or scoring formulas in those inputs. Match model, reasoning effort, resources, time, documentation and native API access. The control may implement its own tools. It must not use BSA. Neither arm may read the other workspace. Keep both arms out of the hidden change and grading workspace.
3. Require independent engineering, native authoring and performance reports by each arm. Retain the actual model, room identities, assumptions, calculation and simulation inputs, issues, corrections and unresolved data. Use a common **read-only** reviewer. A shared service may handle host access but must never supply a design, issue a drawing or repair the submission.
4. Lock the initial submissions before revealing the same change request to both arms. Check propagation from the authoritative sources to loads, ventilation, equipment, terminals, connected networks, sizes, room conditions, annotations, schedules and the re-simulated report. Verify unchanged work and any dependencies. Preserve both issues and a rollback path. Keep all errors and refusals.
5. Reopen RVT and DWG in the actual hosts in each round. Check physical and editable service components, routes, clearance, sources and terminals, measured dimensions, duty, pressure, commissioning status, schedule quantities, plot scale, labelling and report consistency. Perform anonymous visual review. Seal all independent results before revealing the mappings. Keep separate the observed, declared, simulated and unresolved conditions.
6. Retain the existing minimum of three accepted BSA deliveries, at least two valid pairs, at least two engineering wins and superior means across accepted pairs and overall. Require both rounds. Freeze additional, domain-specific materiality thresholds and disqualifying regressions before the draw. A rounded numerical edge alone, invalid opponent, incomplete host access or shorter runtime cannot establish an engineering win. Report quality, completeness, change integrity, trade-offs and elapsed time separately.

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
