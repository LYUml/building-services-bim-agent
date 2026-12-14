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
