# Shared air for a named IFC floor

Use the original IFC, a project brief and the weather file identified in that brief. The supported layout has aligned rectangular rooms, traceable boundaries and exterior access at the ends of the room groups. This service designs proposed supply and return networks on the selected floor. For open shells with shafts and repeated storeys see [rooftop air](ROOFTOP_HVAC.md).

## Project inputs

Start with the structure of [the development brief](../../benchmarks/independent-hvac/shared-air.json). Replace the room selection, uses, loads, product envelopes, curves and installation allowances with the project's evidence. Inspect exclusions and the extracted room schedule before adoption. A named-floor brief without `simulation` runs the design-day workflow.

* Omit `return_air` for outdoor-only service. Recirculation needs a basis, source, eligible uses, minimum outdoor fraction and a mixing box. BSA applies the highest room fraction across each served group. The [development exercise](../../benchmarks/independent-hvac/check_shared_air.py) shows both return permission and an occupied-hours simulation.
* A `simulation` section requires a project EPW with a matching digest. The [example settings](../../benchmarks/independent-hvac/annual-settings.json) use a comparison climate. Set the hours ending in local standard time. Occupied hours must be within operating hours. Base and check air speeds are separate assumptions. Electricity estimates use the two specified COPs. Lighting plus equipment must reproduce the area gains in `loads`. The specified people provide the additional sensible and latent gains.
* `shared_air.coil_bypass` enables an ideal bypass around a saturated cooling coil. Check casing losses, dehumidification and turndown. Keep this option disabled for unsupported equipment.
* Only supply `shared_air.electric_trim` when permitted. Include its source, basis, size in metres across, along and above the duct axis, pressure allowance, watts per heater, minimum air speed, straight diameters on each side and maximum discharge temperature. Confirm actual product performance, supply voltage, electrical protection, controls, service space, fire provisions and approvals separately.

## Execution

Start the MCP service with the normal project root and native hosts. All tool paths are project relative. For an annual case, call `bsa_design_plant` with `model`, `brief`, `weather` and a new JSON `out`. The design is accompanied by a sibling study directory. Then call `bsa_issue_plant` with the same inputs and a new output directory. The issue repeats the design search. A supplied `proposal` must reproduce the selected plan. For direct issue, omit the proposal and the preliminary design call. If the project changes, issue into a fresh folder from the original model and the amended brief. Preserve the old folder for comparison.

The CLI uses the paths configured by Setup. In PowerShell, from the installed directory with `BSA_PROJECT_ROOT` pointing to a new project, run

```powershell
$project = $env:BSA_PROJECT_ROOT
$bsa = ".\.bsa\venv\Scripts\bsa.exe"
$hosts = (Get-Content .\.bsa\setup-result.json -Raw | ConvertFrom-Json).floor_hosts
& $bsa coordination design-plant "$project\building.ifc" "$project\brief.json" --weather "$project\station.epw" --out "$project\design.json"
& $bsa coordination issue-plant "$project\building.ifc" "$project\brief.json" --weather "$project\station.epw" --proposal "$project\design.json" --out "$project\issued" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad
& $bsa coordination review-plant "$project\building.ifc" "$project\brief.json" "$project\issued"
```

## When a direct split cannot serve the floor

A named IFC floor can start with a split brief and also permit shared air. Keep a single IFC scope, room programme, set of load conditions and annual comparison. Put `operating_hours` and `zone_timesteps_per_hour` alongside the existing settings in `simulation`. State whether the outdoor air is supplied separately in the split study and centrally in the alternative. Specify the shared plant, installation allowances, controls and any recirculation permission as in the [project inputs](#project-inputs). The following Python snippet constructs a study brief from two already checked input dictionaries.

```python
from copy import deepcopy

project = deepcopy(split_brief)
for key in ("operating_hours", "zone_timesteps_per_hour"):
    project["simulation"][key] = shared_brief["simulation"][key]
project["shared_alternative"] = {
    "basis": "assumption",
    "source": "Study permits shared supply and extract if direct facade installations cannot serve all offices.",
    "shared_air": deepcopy(shared_brief["shared_air"]),
}
```

Replace the illustrative permission with the project basis. A shared alternative needs at least one selected room without a direct installation axis and no other design holds. Drawing capacity is informational. Larger scopes use [paired sheets](IFC_ROOM_AIR.md#more-than-six-installations-on-a-level). The alternative retains that note in its screening history. Unresolved scope, geometry or paired equipment capacity stays on review. This screening covers the supported straight facade route. It does not prove that remote condensers, risers or multi-split systems are infeasible.

Run `bsa_survey_ifc_air` to inspect the primary split screen. To try both through the normal workflow, use `bsa_design_room_air` with the project EPW in `weather`, or go directly to `bsa_issue_room_air` with the same inputs. The corresponding CLI commands are

```powershell
& $bsa coordination design-room-air "$project\building.ifc" "$project\brief.json" --weather "$project\station.epw" --out "$project\choice.json"
& $bsa coordination issue-room-air "$project\building.ifc" "$project\brief.json" --weather "$project\station.epw" --out "$project\issued" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad
```

The shared result identifies `system_choice` and its review tool. Run `bsa_review_plant` or `coordination review-plant` using the original combined brief. A change to that issue can use `revise_from` on issue and review. Do not use a former split issue as the baseline of a shared system. Keep the full project inputs for replay.

See `plan.json` under `scope.system_choice` and the report pages titled *System selection and room duties*. BSA compares original space identities, people, internal gains and outdoor requirements. It removes the split ventilation heating and cooling terms from the zone loads and checks proposed outdoor delivery to each room. The shared plant accounts for treatment and fan power at its own operating conditions. Installed duties are reconciled again after reopening. This is an installation feasibility decision. There is no split annual simulation to compare when the facade screen fails.

### Office study

On the previously seen KIT 1. Obergeschoss, the scope covered 17 offices with five non-office spaces excluded explicitly. Thirteen offices had no direct candidate. A proposed shared service retained all 17, with four AHUs and 19 supply and return pairs. The first simulation had 1,712.42 occupied unmet hours in the worst room. Reset and increased flow alone did not resolve the shortfall. Local heat reduced this to 31.17 hours but the minimum check-speed comfort fraction remained 56.38%. Selective control achieved 91.29% at 0.10 m/s and 81.55% at 0.20 m/s at the worst rooms. These are study inputs. Neither speed was measured. The first estimate of 17,487.41 kWh rose to 18,503.56 kWh to satisfy the service requirements.

The MCP design and direct issue regenerated the same proposal. The reopened year confirmed the selected result. The independent read found 344 physical ports, 38 terminal paths, 124 schedule flow values and no open ports, zero-duty assignments, straight overlaps or warnings. The review reconstructed 34 opening references, three AutoCAD sheets, 868 drawing texts and 21 report pages. All plots and the two system comparison pages were inspected visually. The PDF parser flagged duplicate PageMode metadata. This development check covers air distribution with illustrative central plant. No refrigerant or drain connection was certified.

## Change an issued floor programme

For an occupancy or room-use change, retain the whole native issue including `inputs/brief.json`. Use the same IFC, floor selection, EPW and simulation conditions. The first native issue may use the older sibling `brief.json` only when its digest matches. Never point outputs into the previous issue. Pass `revise_from` to the normal `bsa_issue_plant` and `bsa_review_plant` MCP calls, or use these commands with the installed paths above.

```powershell
& $bsa coordination issue-plant "$project\building.ifc" "$project\changed.json" --weather "$project\station.epw" --revise-from "$project\issued" --out "$project\revised" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad
& $bsa coordination review-plant "$project\building.ifc" "$project\changed.json" "$project\revised" --revise-from "$project\issued"
```

The [revision reader](../../src/bsa/plant/bank_revision.py) checks the saved native receipts, selection, simulations and published results before reusing the prior design. It matches spaces by IFC GlobalId, accounts for every supply and extract branch and compares the paths through shared mains. Generated element IDs can change. The comparison separates changed demand, effects on the rest of a shared network and retained installations. A room with unchanged demand triggers review for lower occupied comfort at either speed, more unmet hours, worse reach or clear height, or a higher terminal NC bound. The assessment uses predicted comfort and catalogue noise bounds. It cannot establish measured air delivery or room sound levels.

When the ordinary qualified options harm unchanged rooms, the [controller](../../src/bsa/plant/bank_response.py) tries the old branch flows as lower bounds and sizes the system again. The next check uses occupied hourly PMV and PPD at both specified speeds. A bank with excess warm hours in winter and excess cool hours in summer can try a five or ten percentage point reduction of the winter upper request within the specified heating and cooling band. One further trial couples the five point change to a ten point reduction of winter branch trim where seasonal trim already exists. These are search increments. The room limits stay fixed. Every trial runs the whole year and floor. A cheaper candidate with regressions is ineligible. Without a qualifying result the job preserves the previous issue and returns a hold before new native authoring.

Review `study/comparison.json` for the trials, `revision.json` for per-room outlet routes, model dimensions, pressure changes and performance, M-601 for operating settings and the performance report for the selected controls. The author checks the native comments after saving, then replays the year using the reopened installation. A review without the preceding issue reports `previous_required`. Passing replay does not close the visual, product or site checks. Revert by retaining the previous folder and reconciling any intervening conditions before adoption.

### Development replay

The development floor was the 17 selected offices in KIT's AC20-Institute-Var-2 IFC, 2. Obergeschoss. The two MCP issues started from the same IFC and comparison weather. In the amended brief the only change to the programme was to increase the people in room 301 from three to five. No project-specific Revit or AutoCAD author was used.

| Model or simulation result | Previous issue | Changed programme |
| --- | ---: | ---: |
| 301 design cooling, thermal W | 1,618 | 1,848 |
| 301 minimum outdoor air, L/s | 22.392 | 32.392 |
| 301 supply, L/s | 170 | 170 |
| 301 occupied comfort, base speed | 97.90% | 97.38% |
| 301 occupied comfort, check speed | 90.20% | 89.77% |
| Whole scope supply, m³/h | 6,678 | 6,678 |
| Simulated annual HVAC electricity, kWh | 21,807.21 | 21,362.08 |
| Peak hourly mean demand, kW | 16.586 | 16.583 |
| Worst occupied hours outside temperature limits | 9.25 | 9.25 |

In the first development attempt, downsizing AH01W to 1,944 m³/h met the absolute limits but reduced performance in 302, 303 and 304. Holding the prior flow floors alone still reduced comfort in all three rooms. A second attempt stopped on a missing control record in a room with central control only. The reader now checks central requests independently of in-line heat. During plot review the installation page also needed a specific link to the selected settings, since a separate seasonal alternative was rejected. These failures remain part of development.

Of eleven complete annual alternatives, three passed both the operating limits and the unchanged-room checks. The lowest electricity of those three retained AH01W at 2,484 m³/h and 383.5 Pa supply, 252.0 Pa extract. It used 187.75 kWh more than the smaller system that had harmed the adjacent rooms. The upper request for October to April moved from 90% to 85% of the 23 to 24 °C band. Three local heat settings changed from 23.15 to 23.05 °C during those months. All three neighbouring rooms improved at both assumed speeds. Thirteen rooms retained their original services. The higher-occupancy room lost some comfort but stayed within both design criteria. The two annual totals reflect different occupancy and operating settings. They cannot be used as a like-for-like efficiency claim.

The twelfth annual run used the reopened installation. Revit readback found 400 physical ports, 42 complete terminal paths and 142 flow schedule entries across ducts and terminals. The independent native check found no open end, active terminal with zero assigned duty, overlapping straight run or Revit warning. AutoCAD reopened M-101, M-501 and M-601. The review covered the plots, 943 drawing texts, 34 opening references and the 24-page report. The receipt leaves sign-off with the reviewer. The comparison climate, assumed controls and catalogue envelopes limit this exercise to software regression.

After correcting the report cross-reference, a second issue from the inputs reproduced the proposal, search record, room comparison and three drawing instructions exactly. The 204 tagged items agreed after removing generated unique IDs, sorting unordered records and rounding numeric attributes to six decimal places. All 42 terminal labels agreed. All three native plot PDFs rendered identically at one point per pixel. Report pages 5 and 7 changed their instructions. Page 24 recorded new file hashes. The plot parser warned about repeated PageMode metadata. No plotted text fell outside a sheet. The visual check did not establish product approval or field performance.

## What changes automatically

If the preferred room groups put two service routes in conflict, the planner retries the retained networks in local rank order. It can revisit an earlier group and change its exterior end. It checks each partial assembly and stops before authoring when no retained combination works. This search covers the aligned bays and the alternatives in the proposal. It does not explore arbitrary riser positions or certify insulation and maintenance clearances.

For an automatic change, compare `route_correction.before` with `route_correction.after` in plan.json. The performance report includes a routing change page with the initial obstruction, affected groups and the cost in duct length, surface and fan input. Positive fan input differences are design watts, separate from annual electricity. Inspect the selected marks and openings in the issued drawings. See the [two-office court exercise](../../benchmarks/plant/COURT.md).

The initial design selects room volumes, diffuser quantities, layout, groups, AHUs and duct sizes. The annual search starts with a common discharge selected from the simultaneous load predictions. A failed room can trigger warmest-room control and a new volume trial. Replanning checks the outlet catalogue, predicted coverage, capacity, route and wall openings again. If the combined flow revision is infeasible, the heating branches can be tried separately. For permitted terminal heat the search tries 15% then 70% of the existing setpoint band, and the upper setpoint for residual cold rooms. The simulator drives one discharge temperature and humidity per bank. Only an installed heater can raise an individual branch temperature.

Both assumed speeds, occupied room shortfalls, air balance, saturation and coil limits enter the decision. Prefer lower estimated HVAC electricity among qualifying trials. This bounded search can miss a feasible alternative. See `study/comparison.json` for rejections and `study/original.json` for rollback. A hold preserves the study and stops before authoring. CLI returns 2. Fix missing evidence or revise the design constraints before issuing into a new directory.

### Seasonal requests

For a qualified fixed design with lighter clothing in May through September, the solver reads occupied hours from the simulation. At both assumed speeds together it looks for more warm than cold failures in October through April and the opposite in May through September. A room needs an active heater and a fixed request strictly inside the 15% to 85% interval. One extra simulation tests those two fractions of the existing heating to cooling band. This changes the branch heat request only. The thermostat limits, plant, people, air volumes and operating hours stay fixed.

The study rejects a saving of 0.1 kWh or less, a peak increase above 1%, a lower worst comfort share at either speed, any new occupied unmet duration or a failed service check. Within the affected systems one occupied comfort hour may be lost per room and speed. See the individual deltas, including losses, in the seasonal report. On other systems the hour counts must stay fixed and the annual local heat difference must stay within 0.1 kWh per room. A rejected trial retains the qualifying fixed design. These are search choices developed on the office example. Use the project limits for equipment approval and obtain field evidence before adopting the settings.

## Readback

Check the [family placement record](IFC_ROOM_AIR.md#before-routing-in-revit) before interpreting the saved service network. A placement failure can produce a diagnostic receipt without an RVT.

Read `Air.rvt`, M-101, M-501, M-601 and `Performance.pdf` together. M-601 accompanies the annual workflow. It identifies terminal heaters, assumed duties and simulated operating results. `annual/` uses flows and pressure requirements from the reopened installation. Keep the original model, brief, calculation files, AutoCAD exports, plots and receipts.

Check seasonal requests in the reopened Revit room records and the operating targets on M-601. The room evidence describes a proposed control sequence. There is no connection to an installed building automation system. The annual readback checks occupied hours at each speed, heating and cooling shortfalls separately, minimum outdoor supply and local electricity in every room, including the rooms served by other units. Any changed comfort count between the selected simulation and the reopened simulation stops issue. Replay retains the earlier search when reviewing an archived pre-seasonal issue.

Call `bsa_review_plant` with `model`, `brief` and `issued` to replay the saved evidence. It reconstructs the design and searches, checks the model and drawing hashes, revisits ports, room data and openings, rebuilds the simulator input, reads hourly SQL and checks drawing texts and report text. It does not run a new host session or simulation. Reopen changed files in their native applications and obtain fresh readbacks. Review plots visually before acceptance.

Predicted airflow at reference density does not establish local air movement. PMV and PPD depend on the stated speed, clothing, activity and schedules. Verify field distribution, velocities, sound, outdoor recirculation, drainage and equipment maps before adoption. Report the limits of the simulated scope.
