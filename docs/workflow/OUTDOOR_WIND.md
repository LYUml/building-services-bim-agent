# Check and relocate outdoor units

The [split issue](IFC_ROOM_AIR.md) uses the reopened liquid and gas connections, simulated operating hours and the original weather file. Inspect the M-500 series, the wind page of Performance.pdf and the wind section of services.json. The status stays under review. For surveyed commissioning readings see [field measurements](SPLIT_MEASUREMENTS.md).

## Check positions before native authoring

[Deliver HVAC](COORDINATION_TOOLS.md#deliver-a-room-hvac-design) and the room-air issue command perform this step for an automatic split design with a control study, a true-north survey, service bays, positive installation tolerance and one simultaneous all-storey receiver group. No extra command is needed. A fixed proposal or glazing amendment retains its own authority. On revision the search locks retained, terminal-only and duty-only positions.

After selecting controls, the design reads the hourly heating and cooling coil energy from the primary and near-rating EnergyPlus runs. The weather, simulation hashes, room identities and thermal sums must agree. Incomplete station wind data leave the installation in place for review. A room move must reduce the primary hours of operation facing an axial wind component of at least 5 m/s. Neither run may gain cooling, heating, total axial or opposing hours in any moved room. The count across machines is in unit-hours. Two simultaneous machines count twice.

The search varies the service bay and the side of the indoor run. It keeps equipment, terminal model, nominal flow, duct size, fan pressure, run span, indoor depth and outdoor setback. It checks liquid, gas and drain lengths, each tested fan speed, set-out tolerance and low-speed network coverage. The joint solver checks installation conflicts and the simultaneous peak sound level over the window survey. A move may change the critical window. Inspect the individual contributions in services.json. No credit is claimed for reduced electricity or a change in actual on-site airflow.

Review the initial design in Control/original.json, the decision and rejection counts in plan.json under control_study.siting, the final services and the Outdoor equipment siting page. The delivery receipt includes outdoor_siting with the changed room keys, peak window levels and both unit-hour comparisons. The read-only review repeats the selection and checks bearings inferred from the connected liquid and gas lines, both annual calculations and the report table. Preserve the first delivery and its separate digest when revising.

For a new controlled split design only, an optional `--siting-seed choices.json` or MCP `siting_seed` accepts adjustable positions. Copy exactly the building, input_sha256, construction_approved (false) and choices fields from a design for the same prepared survey and brief. Do not supply a seed with a revision, a fixed proposal or a shared system. Keep this file in the selected project. The delivery checks its digest again before handoff. Normal automatic design needs no seed.

## Compare a proposal

Keep the original issued directory intact under the host-selected project root. Use a simultaneous all-storey window survey, installation tolerance and the base hourly simulation with no solar changes. The original proposal must meet the hard project constraints. Use an unused directory for each result.

~~~powershell
bsa coordination optimize-outdoor-wind building.json brief.json issued --protect-modes --out option
bsa coordination issue-room-air building.json brief.json --proposal option/plan.json --weather climate.epw --out option/issued --revit $revit --runner $runner --autocad $autocad
~~~

The equivalent MCP calls are `bsa_optimize_outdoor_wind` with model, brief, issued, out and `protect_modes=true`, then `bsa_issue_room_air` with the new proposal. Inspect wind-option.json before reissuing. Both searches prevent a higher annual axial count at any outdoor unit. The switch also prevents a higher count for either coil mode at each unit. Without it, a reduction in heating exposure may conceal a cooling increase. Among feasible positions the solver minimizes summed axial unit-hours, then uses the usual service and noise objective. Check search_complete, the score bound, changed mode counts, window levels, clean and loaded coverage and both refrigerant and drain lengths. Keep the original if the tradeoff is unacceptable. Never replace a verified issue with an unissued plan.

## Read the hours

* The outlet direction assumes that the straight connected pair enters the rear face. Confirm the grille orientation. Coordinates require +X east and +Y north. An unavailable axis is reported separately. The weather file and SQL must match the original run. Unknown wind observations are counted separately and stop optimization.
* An active hour has positive simulated cooling or heating coil output. For meteorological wind **from** bearing B, the component against an outlet facing A is speed times cos(B − A). Against counts active hours with speed at least 5 m/s and positive opposing component. Axial additionally requires that component to reach 5 m/s. A coincident duty hour counts once per unit in the annual total and once in each active mode. Concurrent units contribute separately.
* Daikin [4P519439-12W p.28](https://www.daikin.eu/content/dam/document-library/Installer-reference-guide/ac/split/rxa-a9/RXA-A9.RXM-R9.ARXM-R9_Installer%20reference%20guide_4PEN519439-12W_English.pdf#page=28) and [4P519439-14P p.26](https://www.daikin.eu/content/dam/document-library/Installer-reference-guide/ac/split/RXF-B.ARXF-A.ARXM-R.RXM-R_Installer%20reference%20guide_4PEN519439-14P_English.pdf#page=26) discuss opposing wind from 18 km/h. BSA defines the two hourly diagnostics. No annual limit, derating, recirculation fraction or energy saving is inferred.
* Station wind cannot resolve local wakes, shelter, building height or turbulence. Simulated coil duty cannot establish continuous outdoor fan operation. Confirm site wind, service clearances, supports, liquid and gas routing, drainage, sound and any baffle requirements with the installer. The drawings propose local air breaks. Downstream drainage needs separate verification.

## Reopened comparison outside blind scoring

[The five distinct reissues](../../benchmarks/operating/wind.json) use the [three original inputs](../../benchmarks/operating/RESULTS.md). Pipe length is for each refrigerant line. Sound is the whole-window cooling upper bound. All exposure counts are modelled unit-hours.

| Building | Option | Against | Axial | Cooling | Heating | dBA | Pipe m | Drain plan m |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1322 | Original | 361 | 162 | 51 | 111 | 41.56 | 6.760 | 4.570 |
| 1322 | Annual | 396 | 79 | 39 | 40 | 47.23 | 8.660 | 7.070 |
| 1322 | By mode | 398 | 84 | 15 | 69 | 43.61 | 8.440 | 6.250 |
| 18276 | Original | 1198 | 68 | 57 | 11 | 42.75 | 20.675 | 18.835 |
| 18276 | Both options | 762 | 0 | 0 | 0 | 43.78 | 20.470 | 16.830 |
| 1958 | Original | 947 | 513 | 113 | 400 | 45.21 | 20.345 | 15.505 |
| 1958 | Annual | 945 | 439 | 151 | 288 | 45.65 | 18.935 | 15.295 |
| 1958 | By mode | 949 | 497 | 113 | 384 | 45.78 | 17.965 | 15.525 |

The 1322 and 1958 protected options increased the broader opposing count. Every alternative had a higher window sound bound and a lower score under the original objective. The 18276 options produced identical plan bytes and shared one reissue. Simulated annual facility electricity was unchanged to the recorded precision. The original annual warnings remain relevant.

The [clean install](../../benchmarks/operating/installed_wind.json) of f0eb367 used fresh Windows profiles and caches with the same licensed hosts. Setup.cmd ran once. We inspected both example plots and checked 70 installed source members against the archive. The installed MCP regenerated the three protected plans from the earlier reopened issues. Every proposal matched byte for byte and all comparison records matched after JSON parsing. The installer check and new options have no blind-test credit.

With the original source folders and separate reissues under case-1 to case-3, run `python benchmarks/operating/verify_wind.py sources options checks.json` for each output set. The verifier processes each available issued folder, checks its sealed survey and proposal, recomputes hourly exposures from station vectors and SQL dates and checks the reopened AutoCAD text and report. Confirm the expected case IDs in the result. Visual review covered 28 plots and 79 report pages across the five reissues, including 21 pages matching previously reviewed renders. The AutoCAD PDF reader reported duplicate PageMode keys. The source files were kept intact. No dedicated Revit session remained open.
