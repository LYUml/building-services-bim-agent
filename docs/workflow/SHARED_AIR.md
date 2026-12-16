# Shared air for a named IFC floor

Use the original IFC, a project brief and the weather file identified in that brief. The supported layout has aligned rectangular rooms, traceable boundaries and exterior access at the ends of the room groups. This service designs proposed supply and return networks on the selected floor. For open shells with shafts and repeated storeys see [rooftop air](ROOFTOP_HVAC.md).

## Project inputs

Start with the structure of [the development brief](../../benchmarks/independent-hvac/shared-air.json). Replace the room selection, uses, loads, product envelopes, curves and installation allowances with the project's evidence. Inspect exclusions and the extracted room schedule before adoption. A named-floor brief without `simulation` runs the design-day workflow.

* Omit `return_air` for outdoor-only service. Recirculation needs a basis, source, eligible uses, minimum outdoor fraction and a mixing box. BSA applies the highest room fraction across each served group. The [development exercise](../../benchmarks/independent-hvac/check_shared_air.py) shows both return permission and an occupied-hours simulation.
* A `simulation` section requires a project EPW with a matching digest. The [example settings](../../benchmarks/independent-hvac/annual-settings.json) use a comparison climate. Set the hours ending in local standard time. Occupied hours must be within operating hours. Base and check air speeds are separate assumptions. Electricity estimates use the two specified COPs. Lighting plus equipment must reproduce the area gains in `loads`. The specified people provide the additional sensible and latent gains.
* `shared_air.coil_bypass` enables an ideal bypass around a saturated cooling coil. Check casing losses, dehumidification and turndown. Keep this option disabled for unsupported equipment.
* Only supply `shared_air.electric_trim` when permitted. Include its source, basis, size in metres across, along and above the duct axis, pressure allowance, watts per heater, minimum air speed, straight diameters on each side and maximum discharge temperature. Confirm actual product performance, supply voltage, electrical protection, controls, service space, fire provisions and approvals separately.

## Separate exhaust survey

To survey additional compartments through `survey-ifc-air` or `bsa_survey_ifc_air`, set `shared_air.separate_exhaust.policy` as below. The rule also applies under `shared_alternative.shared_air`. Supply a task-specific rate and an explicit fallback. These figures belong to a development exercise.

```json
{
  "basis": "assumption",
  "source": "Exercise only. Confirm fixtures, doors, air quantities and fire strategy.",
  "extract_labels": ["WC"],
  "makeup_priority": ["Flur"],
  "protected_guids": [],
  "per_fixture_lps": 10,
  "per_compartment_lps": 10,
  "max_free_height_m": 0.16,
  "transfer_ms": 1.5
}
```

Both uses must be outside the primary conditioned room schedule. Use source labels and list every additionally restricted space or door GUID. Doors with declared fire, smoke, acoustic, fire exit or external status are screened out. Missing property data still need review. `scope.json` lists the fixture evidence, donor, actual door, proposed net grille area, flow and remaining approvals. Each source supplies the sum of its transfers. No return air credit is given for sanitary exhaust. A policy alone does not author any fan or permit issue.

### Issue separate makeup and exhaust

For the same `deliver-hvac` or `bsa_deliver_hvac` run, add a sibling `system` beside `policy` inside `shared_air.separate_exhaust`. The following inputs illustrate a design study. Replace these assumptions with the project's constraints.

```json
{
  "basis": "assumption",
  "source": "Development exercise. Check fan curves, transfer resistance, loss, frost and weather protection.",
  "control": "constant_volume",
  "operation": "shared_schedule",
  "makeup_condition": "unconditioned",
  "fan_offsets_m": [4.5, 6.5],
  "hood_offset_m": 2,
  "room_offset_m": 1,
  "centre_m": 2.4,
  "access_m": 0.42,
  "terminal_size_m": 0.28,
  "grille_pa": 8,
  "hood_pa": 8,
  "transfer_pa": 4,
  "filter_pa": 16,
  "duct_mm": [80, 100, 125, 160],
  "fans": [
    {"id": "F1", "size_m": 0.32, "efficiency": 0.39, "curve": [[0, 85], [0.02, 45]], "casing_lwa": 54, "hood_lwa": 53},
    {"id": "F2", "size_m": 0.44, "efficiency": 0.43, "curve": [[0, 130], [0.04, 80]], "casing_lwa": 57, "hood_lwa": 56}
  ]
}
```

Enter fan limits as pairs of m³/s and Pa, overall efficiency as a fraction and sound power levels in dB(A). The terminal and fan offsets refer to the inner face of the wall. The hood offset starts at the fan. The centre height starts at the room floor. Each donor needs one supply from outdoors and each compartment needs an independent outlet to outdoors. Both require a straight perpendicular run through an accessible exterior wall aligned with a model axis. The layout checks access, obstructions, spacing between outdoor intakes and discharges, and coordination with the main plant. Review rejected routes in the study when a bank cannot be placed.

The transfer loss is charged once on the exhaust path. The clean and loaded points use the matching supply or exhaust allowance and preserve the project fan reserve. Check the physical supply and exhaust paths in the reopened RVT, the terminal and duct schedules, the transfer proposals on M-301 and the electricity breakdown in the performance report. Revise from the previous sealed package to compare the fan, flow, duct, penetration and transfer requirements. For commissioning, collect both fan duties and the door flow and pressure difference in the issued field book.

Only the separate fan electricity enters the annual estimate on the shared schedule. The unconditioned spaces have no thermal or comfort result. Verify outdoor air suitability, heating and freeze protection, door modifications, support, weather exposure, recirculation, sound and measured balance before adopting the proposal. A transfer proposal on a drawing does not establish an installed door grille.

## Filter resistance and controlled flow

For a constant-volume control study, supply `shared_air.filter_loading`. Use the clean duty for `unit_pa` and document the maximum controllable pressure curve for each fan in the selected unit. The following example is a development assumption.

```json
{
  "basis": "assumption",
  "source": "Development stress test at fixed design volume on both air streams",
  "control": "constant_volume",
  "added_pa": {"S": 5, "E": 5}
}
```

Declare both increases in Pa at full flow. Specify zero on an unaffected side. At least one increase must be positive. The basis may also be `brief` or `catalogue` with a traceable source. Confirm that pressure, control range, fan efficiency and system losses have the same reference. The model assumes the controller can maintain each design flow within that envelope. A fixed-speed system needs its own fan and system curve intersection.

Sizing keeps `fan_reserve_pa` available at the higher loss, revises main or weather duct diameters, and retries other permitted equipment or partitions where necessary. The loaded circuit is solved again from the reopened duties and sizes. The test checks each path, fan power, fan heat, peak coil and reheat duty. At constant volume the model retains the diffuser flow, throw, balancing loss and noise rating. Fan noise, control response and air distribution still need evidence. Annual simulation remains on the clean duty. The report shows both peak points. The schematic gives the clean pressure, loaded pressure and available limit after reserve. With no `filter_loading` there is no loaded result.

### Compare pressure margin and material

For a reviewed shared-air design with a filter increment, `bsa_deliver_hvac` now tests one more option before native issue. The aim is to retain as much spare pressure on each loaded side as one further increment on that side. This is a search target. It changes neither the specified dirty filter nor the project reserve. An increment of zero requests no extra margin on that side. A plant without controlled volume and the declared loss has no such comparison.

If the permitted bores cannot meet the extra target, the design now calculates an attainable limit for each fan. It evaluates the whole tree at the specified flows, including branches that might become critical. The requested extra pressure stays visible next to the calculated margin. `pressure_study.search_pa` records the smaller of that request and the hydraulic limit. The design then minimises added barrel area to reach those values. The search cannot trade away any of the original reserve. An unchanged maximum on one fan no longer stops work on the others.

The trial holds occupied flows, runouts, fan selection, controller, centres and the largest allowed main diameter in each group. It selects catalogue sizes on the common tree to minimise added straight surface. It rebuilds openings and checks the service clearances, internal crossings, separate ventilation, exterior units, refrigerant and drainage. A conflict or lack of sizes retains the reviewed parent with a reason in `study/comparison.json` under `pressure_study`. A valid trial has a separate proposal hash and annual run in `study/resize`. Automatic selection requires all service gates, a reduction exceeding 0.1 kWh at the clean duty, no increase in peak hourly demand, no room with more occupied unmet hours and no reduction in comfortable hours at either assumed air speed in any room.

Read **Fan margin and duct material** in the performance report alongside the indexed paths, fan duties and annual balance. Compare the straight duct surface separately from electricity. The area excludes fittings and insulation and does not establish cost. No filter replacement schedule, measured air movement or measured savings can be inferred from this comparison. Reopening reruns the selected duty. Review of a sealed package reproduces the selection policy recorded with that issue, including prior issues with no margin study.

### Full-floor pressure and control replay

Use project-relative paths in MCP arguments. For CLI use from another directory, set `BSA_PROJECT_ROOT` to the external project and pass absolute paths for the IFC, brief, EPW, prior issue and outputs. CLI paths otherwise resolve from the shell's working directory.

Use the two briefs and the [KIT floor procedure](#reduce-a-coincident-cooling-and-reheat-peak) below with separate new outputs. Supply the new first manifest and its folder to the change. Retain both original input digests and an immutable copy of each readback. The following two simulations use the same operating hours, loads and weather for each parent and trial. They measure the effect of the bores separately from the subsequent preconditioning control.

| Brief | Parent | Parent area m² | Proposed area m² | Clean fans before and after W | Lower annual electricity kWh | Lower peak kW |
|---|---|---:|---:|---:|---:|---:|
| Original | selective | 127.43 | 142.07 | 1,616.02 to 1,540.91 | 322.72 | 0.0524 |
| Two desks added | lower | 127.86 | 142.73 | 1,626.53 to 1,549.58 | 331.46 | 0.0542 |

Each trial increased 26 diameters and took the minimum spare pressure after the mandatory 20 Pa filter allowance and 30 Pa reserve from 0.099 to 19.093 Pa. AH02W/E and AH03E/E were 0.907 and 0.060 Pa short of the optional 20 Pa respectively. The pressure calculation uses the stated common resistance. The larger discharge ducts on both branches carried 0.546 m/s at their outside air quantities. Confirm hood free area, installed pressure loss, wind and exhaust re-entry separately. Duct velocity by itself cannot predict the discharge jet.

Both complete transfers were reopened. The first and changed issues contained nine DWGs each, 2,941 and 2,942 editable entities, 424 Revit ports and 136 displayed air quantities. The 17 conditioned offices and the separate ventilation were retained. The new programme raised room 207 from four people to six. Its two pairs changed from OMNI8 to OMNI10 and from 230 to 240 L/s in total. Occupied unmet hours fell from 31.17 to zero. Comfortable hours at the two assumed air speeds changed from 3,137 to 3,126 and from 2,807 to 3,000. Coverage fell from 99.55% to 98.09%. The unchanged-room check protected the other 16 offices.

After preconditioning and native replay the two annual estimates were **19,527.677 and 19,671.353 kWh**. Peaks were 18.9617 and 19.0903 kW. Against the preceding BSA issues with the same briefs and preconditioning, the savings were 322.707 and 331.445 kWh. No office lost a comfortable hour at either speed for the same brief. The difference from the table includes the subsequent control and host replay. Fabrication cost, net benefit after installation and field performance remain open.

## Local condensate connections

For an exterior handler with a trapped outlet on either side of the cabinet, set `condensate` inside `shared_air`. For switching from a split study it belongs under `shared_alternative.shared_air`. Without an authorised connection, the review receipt lists the missing disposal design. The following values are illustrative assumptions for a study.

```json
{
  "condensate": {
    "basis": "assumption",
    "source": "Assumed service platform, trapped side tapping and accessible local air break. Confirm against the installation drawings and survey.",
    "boundary": "trapped_outlet_to_proposed_air_break",
    "tap_above_base_m": 0.19,
    "runs_m": [0.9, 1.2],
    "receiver_access_m": 0.32,
    "grade": 0.02,
    "density_kg_m3": 1000,
    "manning_n": 0.011
  }
}
```

Use the normal `bsa_deliver_hvac` input, unchanged model and matching weather. The design searches the allowed straight runs in both directions, checks clearances against the surveyed elements, air systems and neighbouring drains, and can retry another group layout. The branch must fall continuously at the design grade with a study minimum of 1%. Check local requirements separately. The design bound converts the whole specified coil rating to latent duty with the project latent heat and water density. Half-full uniform flow uses the 20 mm bore. Annual runs compare this bound with the largest **hourly average** condensate flow and report the simulated mass for the year.

M-101 locates the branches. M-502 and subsequent drain sheets show the editable pipe and air-break marks, inverts, grades and duties. Revisions preserve the preceding issue and report changes in pipe layout separately from changes in simulated duty. Check the actual pan, pressure seal, supports, insulation, freeze protection, working space, platform and downstream waste connection on site. The receipt identifies the separate heat rejection design still required for packaged studies.

For the development check, pass the delivered directory, its separate `work/check` directory and the digest from the delivery response to [check_shared_condensate.py](../../benchmarks/independent-hvac/check_shared_condensate.py). It expects the specific case of local drains with no refrigerant lines. Its output retains the failed full-system result even when all local branches match.

## Paired outdoor units

Use the same `bsa_deliver_hvac` call when a shared-air design permits external heat pumps. The [development input fragment](../../benchmarks/independent-hvac/paired-air.json) shows the four entries inside `shared_air`. In a room-air brief these entries belong under `shared_alternative.shared_air`. Replace the entire unit list and its matching coil register together. Keep the load, occupancy and weather evidence in the original brief. Use a new destination on each attempt.

This scope has straight, horizontal external liquid and gas lines, one reversible unit per handler, an internal expansion valve and a separate electric reheat element in the handler. It assumes a continuous exterior platform and aligned tapping points. A local gravity drain is required for every handler. The solver can place the heat pump on either side of a handler and change the drain outlet to keep the runs apart. It checks the specified service envelopes, sight of open sky over the condenser, other services and the projected IFC obstacles. The IFC projection cannot establish site access, load capacity, supports, actual pressure rating, unmodelled obstructions or local approval.

* Give `heat_rejection` a basis, source and `paired_erq_on_open_platform` boundary. Use metres for external runs, tapping height from the casing base, vertical pipe pitch, additional internal liquid-line length, clearances, plan separation from intake and relief hoods, and near-field exclusion. The largest permitted external run plus the internal length must be within the product limit. The interface at each end and the absence of field bends need confirmation. Verify the internal gas route and final refrigerant charge with the supplier.
* Provide rated heat exchanger cooling and heating capacities, volume in litres and design pressure in MPa for each unit ID in `coils`. The [product screen](../../src/bsa/plant/bank_erq.py) checks both ratings against one valve class. Provide separate assumed availability fractions for cooling and heating. The design and simulation limits in `units` must fit both the heat pump and the coil after this allowance. Confirm the selected system at the actual weather, return-air state, duty, lift and length. The nominal test points and the assumed limits serve different purposes.
* Give each handler a `resistance_reheat_kw` allowance. The peak and annual checks apply this limit independently. The annual meter adds central and local electric reheat at unity efficiency and uses the study COPs for the main coils. Effective COPs include heat pump auxiliaries by assumption. Supply and return fan power is separate.
* When a first run exceeds a coil limit and the brief allows `coil_bypass`, BSA can retry with limited preconditioning outside occupancy. It recalculates coil bypass fraction, humidity, enthalpy, reheat, discharge and actual zone inputs at each step. Both occupied air speeds and all comfort, capacity, saturation and unchanged-room checks still apply. Inspect `component_peaks`, `limited_h`, the trial register and the short-step performance page. Retain the original study if a change fails.
* `window_limit_dba` applies to the concurrent nominal outdoor heat pump sound field at the centres of all recorded windows across all levels. Review other sound sources, directivity, wind and exhaust recapture separately. No commissioning evidence is inferred. The report lists nominal outdoor airflow and the modelled receiver result.

Check the side elevations, dimensions, equipment and line register on M-701 onwards, the air and drain views, annual meter and proposed study boundary. The [independent development reader](../../benchmarks/independent-hvac/check_shared_dx.py) uses the original aligned KIT IFC opening voids, the brief, the immutable transfer, its separate host readback folder and the manifest digest returned by the delivery call.

```text
python benchmarks/independent-hvac/check_shared_dx.py building.ifc brief.json DELIVERY WORK/check MANIFEST_SHA256
```

A passing trace here covers the measured file contents. Site airflow, OEM confirmation, all-source noise, approvals and independent release testing remain open.

### Concurrent outdoor sound

To include the air handlers and weather openings in the location search, put the [sound budget](../../benchmarks/independent-hvac/outdoor-sound.json) at `heat_rejection.outdoor_sound` within the shared-air inputs above. Retain the separate heat pump limit. Replace the example limits with the project brief and provide a source, basis and three independent A-weighted sound power levels in dB re 1 pW for each unit type. Use `casing` for the casing alone and `intake` and `relief` for sound radiated outdoors at the respective free openings. Avoid double counting a combined rating. A ducted fan level needs a separate path calculation before use. Choose `catalogue`, `design_limit` or `assumption` as appropriate. Obtain applicable supplier evidence and confirm the operating point before relying on these values.

The example assigns 65 dBA to each of the three sources as a procurement ceiling. It allows 55 dBA at a window with a 2 dB reserve. BSA sums simultaneous source energies at every recorded window centre, deducts the fixed sources from the available budget and reselects outdoor locations. It stops if a source violates the near-field exclusion or the available locations cannot meet both budgets. Without the block only the heat pump check is performed.

Review the M-401 series, the concurrent sound report page and `heat_rejection.combined` in `performance.json`. Use the receiver ID to find the coordinates and every individual contribution. The normal review call rechecks the source positions from the native readback. The study assumes nominal cooling, hemispherical spreading and no shielding. Verify spectra, directivity, reflections, ambient sound and any other noise sources separately. The reserve is a design allowance. Actual operation, window conditions and regulatory compliance remain open.

### Station wind and make-up air

With a simulation, the regular delivery and review commands use the project's EPW, its north frame and the reopened connections. Read **Station weather and fan margin** alongside M-201 onwards. Round duct speed uses the air duty divided by the bore area. The pressure test applies half the air density times the square of the station speed with an assumed adverse pressure coefficient difference of one, independently at each fan. **INTO** counts scheduled hours above the remaining margin. **OVER** counts the subset also exceeding the reserve. The loaded duty includes the specified filter test when present. This sensitivity leaves the annual air duties and electricity calculation unchanged. Confirm local wind profiles, pressure coefficients, grille free area, resistance, fan control and delivered air separately.

**Intakes downwind of exhaust and outdoor plant** shows the largest count for each source. The full matrix is in `performance.json` under `weather_review.pairs`. The comparison projects each pair of plan bounding circles across the wind and requires the intake to be downwind. EPW records the direction wind comes from. Exhaust uses scheduled operation. Outdoor heat rejection uses simulated cooling at the corresponding coil. A numerical zero of 0.000001 W excludes mixing roundoff in the operating mask alone. Missing or calm winds are excluded from the directional counts. A dash means no moving sample or overlapping plan footprints. Hours can overlap across pairs. This simple screen omits barriers, height differences, the discharge jet and temperature effects. A lower count indicates less frequent alignment in this weather series. Local re-entry, contaminant levels, recirculation and installed performance still require evidence.

When there is separate make-up air and a combined outdoor sound study, the design checks same-wall translations of one straight make-up circuit. It retains the original fan, flows, sections, lengths, pressure drops, drains and DX locations. The candidate must reduce the sum of aligned source-hours at nominal bearings without increasing the count for any active source at offsets of −10°, −5°, 0°, +5° and +10°. The existing project noise limits and reserve still apply. A further study limit caps any receiver increase at 0.01 dB. Both the offsets and the incremental limit are selection rules for this study.

The best eligible move goes through the coordinated route checks and an annual run. The original proposal remains available under `study` and a failed annual service check retains it. Missing wind observations prevent the move. Check `intake_study` in `study/comparison.json` for the parent, reasons, changes and per-source counts. Compare the moved circuit on M-301 against the same Revit marks. A mismatch after native reopen stops delivery. Historical transfers replay the recorded workflow.

In the KIT development example the two issues both retained the 90 mm make-up move. At six desks in room 207, the revised controls and terminals delivered a simulated 240 L/s against the earlier 230 L/s. Occupied hours outside the temperature band in this room fell from 31.17 to zero. The worst remaining room had six such hours. Hours meeting both comfort criteria changed from 3,137 to 3,126 at an assumed 0.10 m/s and from 2,807 to 3,000 at 0.20 m/s. The coverage fraction fell from 99.55% to 98.09%. Annual HVAC electricity for the studied scope rose from 19,527.68 to 19,671.35 kWh and the peak hourly average rose from 18.962 to 19.090 kW. Retain both comfort cases until occupied-zone air speeds are measured.

## Shared air measurement plan

New shared issues include M-201 onwards, a report page and `air-test.json`. Read the branches in takeoff order from the handler. Each schematic panel shows up to seven taps on each side, with native marks, diameters in mm, design L/s and required balancing losses in Pa. Use the floor plan for locations. An in-line heater may split a branch into two ducts. The pressure loss is a design requirement. Obtain damper selections and settings from the actual product curves.

Use `bsa_deliver_hvac` to make a sealed package. Keep the returned manifest digest separately. Under the configured project root, export the channel map to a new directory outside that package. The command also writes a pending `review.json`.

```powershell
bsa coordination check-shared-measurements Issue --manifest-sha256 $digest --out Stations
```

Copy `Stations/channel-map.json` for the survey. Keep the template digest, `target` and `station_id` for each reading. Match the raw UTF-8 CSV headers with `time_column` and each unique `column`. Set each input `unit` to match the instrument. Flow supports `L/s`, `m3/h`, `m3/s` and `cfm`. Use `Pa` or `kPa` for pressure, `m/s` or `ft/min` for speed, and `degC` or `degF` for temperature. Keep at least two simultaneous rows with increasing ISO dates and times on one test day. Record `interval_s`, `tolerance_s`, `instruments` and `calibration_due` (ISO date). Leave missing readings blank. Set `conditions_confirmed` only after checking the stations, fan pressure basis, stable design cooling operation and clean filters.

```powershell
bsa coordination check-shared-measurements Issue --manifest-sha256 $digest --out Review --record Survey.csv --mapping Survey.json
```

The corresponding MCP tool is `bsa_check_shared_measurements(issued, manifest_sha256, out, record?, mapping?)`. Use a fresh map after a change. Keep raw logs, calibration certificates and reviews outside the transfer. Both calls verify the sealed package before and after processing.

The initial map has `filter_state` set to `clean`. For a [loaded study](#filter-resistance-and-controlled-flow), keep two maps and two separate records. Set `filter_state` to `loaded` on the second map and confirm the corresponding filter condition before marking the test conditions confirmed. The reviewer then uses the loaded pressure target and checks pressure margin at the instantaneous fan volume. Each review covers only its stated condition.

For each sample, check terminal duty, room and system balance, outside and relief air, fan static pressure and cabinet flow. The tool interpolates both fans at their observed volumes, applies the project cap and reserve and flags unsupported operating points. The room outdoor share assumes full mixing. The cooling screen needs a control temperature plus simultaneous dry bulb and speed at four interior positions at 0.1, 0.6 and 1.1 m above the floor. See the criteria in `air-test.json`. Confirm representativeness, instrument uncertainty, leakage, access and mixing separately.

Read `checks`, `failures`, `pending` and `log` in the returned review. A recorded failure takes priority over missing evidence. Missing channels, gaps or unconfirmed conditions prevent `within_screen`. With a log, the CLI returns 2 for `pending` or `fail`. A numerical pass leaves site verification and construction approval open. No observation changes the design or replaces its history.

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

Replace the illustrative permission with the project basis. A shared alternative needs a physical reason to switch. A selected room can lack a direct installation axis. Where every room has a route, BSA also checks whether the underside of every listed indoor unit would sit too low on the proposed axis. Unresolved scope, geometry or paired equipment capacity stays on review. Drawing capacity is informational. Larger scopes use [paired sheets](IFC_ROOM_AIR.md#more-than-six-installations-on-a-level).

The mounting test applies to the four supported FDXM-F9 sizes. It takes the lower of the air axis and the room ceiling less the 200 mm casing. A result below the 2,500 mm minimum in the [installer guide](https://www.daikin.eu/content/dam/document-library/Installer-reference-guide/ac/split/fdxm-f3/FDXM-F3.FDXM-F9_Installer%20reference%20guide_4PEN550955-1D_English.pdf#page=21) rules out that position. Check the room GUID, height and deficit in `scope.system_choice.height_failures` and the report. A nonnegative result still requires installation checks. A mounting conflict with a separate ground, partition, ceiling, sanitary exhaust or controls study requires reconciliation before switching. Keep remote condensers, risers and other installation methods open for separate evaluation.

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

## Reduce a coincident cooling and reheat peak

After a simulated overload has led to an unoccupied capacity limit, the normal shared-air design and issue commands can try one additional control. This requires a paired heat-rejection design, explicit permission for coil bypass, an uninterrupted recovery hour before occupancy and a qualifying annual simulation. The sum of hourly cooling electricity, heating electricity, central and local resistance heat, fans and auxiliary ventilation must peak in the first operating hour. Only handlers with both cooling and central reheat in that hour are candidates.

At each step during the first unoccupied hour, calculate how much air must still cross the coil to meet the requested discharge temperature and keep the supply moisture at or below the design room humidity ratio. Include the fan heat and the change in moist air heat capacity. Keep the original operation when the new request exceeds installed reheat. Other hours retain the original control. The model assumes ideal face and bypass modulation. Confirm stable coil operation, casing losses, condensation, recovery and controller response with the supplier.

Read `prestart_study` in `study/comparison.json`. The study preserves the preceding design by name, the trial, the two coincident peaks, every room's largest absolute occupied temperature and humidity difference and any holds. Keep the previous option unless the new peak falls by at least 0.1 kW and 1%, with no increase in annual electricity or peak condensate load on any branch. Check the heating and cooling shortfalls separately and require no lost comfort hours at either speed in any room. The search also limits the absolute occupied differences to 0.01 K and 0.01 percentage points RH. These are internal comparison settings. Equipment limits and the original project checks still apply.

On a selected design, check the RVT room comments, M-601 and the performance page **Preconditioning and peak electricity**. M-502 shows the resulting drain peaks and annual water quantities. Distinguish the number of hours touched from the sum of active time. Inspect the proposed operating hour in local simulation time. The percentage reduction between control options gives no evidence of a change in the actual utility bill or measured site demand.

### Reproduce the full office and desk change exercise

Use the same source IFC and weather as the four-office study below in a new project directory. Use the independent reader environment with pythermalcomfort 4.8.1. The extra desks go in the same office on the first office floor. The other office groups and separate sanitary ventilation stay in scope.

```powershell
$suite = (Resolve-Path benchmarks/independent-hvac).Path
$env:BSA_PROJECT_ROOT = $project
$ifc = "$project/institute.ifc"
$epw = "$project/station.epw"
& $python "$suite/coil_brief.py" $ifc --level 1
& $python "$suite/coil_brief.py" $ifc --level 1 --desks
$a = "$project/air-1-all.json"
$b = "$project/air-1-desks.json"
$first = & $bsa coordination deliver-hvac $ifc $a --weather $epw --out "$project/Office" | ConvertFrom-Json
& $bsa coordination review-plant $ifc $a "$project/Office"
& $python "$suite/check_prestart.py" $ifc $a "$project/Office" "$project/Office-work/check" $first.manifest_sha256
$next = & $bsa coordination deliver-hvac $ifc $b --weather $epw --out "$project/Desks" --revise-from "$project/Office" --previous-sha256 $first.manifest_sha256 | ConvertFrom-Json
& $bsa coordination review-plant $ifc $b "$project/Desks" --revise-from "$project/Office"
& $python "$suite/check_prestart.py" $ifc $b "$project/Desks" "$project/Desks-work/check" $next.manifest_sha256
& $python "$suite/check_service_revision.py" $ifc "$project/Office" "$project/Desks" --captures "$project/Office-work/check" "$project/Desks-work/check" --published $first.manifest_sha256 $next.manifest_sha256
```

Review both sets of native plots. The development reader expects this task and a selected control. For an earlier capture without room remarks, use a new `bsa_reopen_hvac` read of the same sealed RVT and pass its output folder as `--room-capture`. A missing read cannot verify these settings.

## Recover a cooling coil mixing fault

When the project allows coil bypass, set `shared_air.coil_bypass` to `true`. After an annual saturation failure BSA tests one additional control sequence, following any start-up trial. During dehumidification the trial requests full coil contact if the predicted bypass mixture falls below the dew point at the target humidity ratio and that dew point remains within the available pre-fan temperature. It recomputes trim heat and coil duty. Supersaturation at the inlet or outlet, excessive capacity demand or other unresolved service failures can still block issue.

Inspect the rejected and revised control sequences under `study`. The report gives the original and final hours on hold, the duration of requests before start-up limits and the number of hourly samples affected. The request can occur before a hold would be counted. The room remarks in Revit and the operating notes on M-601 identify the proposed action. Confirm bypass control, cooling capability, fan heat and leaving conditions with the supplier.

### Reproduce the KIT development change

Use a fresh project folder with the [KIT example IFC](https://www.ifcwiki.org/images/9/98/AC20-Institute-Var-2.ifc) named `institute.ifc` and the weather file identified in [annual-settings.json](../../benchmarks/independent-hvac/annual-settings.json) named `station.epw`. Credit the Institute for Automation and Applied Informatics, Karlsruhe Institute of Technology. The exercise covers four end offices, with other spaces explicitly excluded. The second task adds two occupants in the largest office. The task builder only writes the two input files. For the read-only checks use the [independent review environment](../../benchmarks/independent-hvac/README.md).

```powershell
$suite = "benchmarks/independent-hvac"
$ifc = "$project/institute.ifc"
$epw = "$project/station.epw"
$a = "$project/office-four.json"
$b = "$project/office-change-order.json"
$env:BSA_PROJECT_ROOT = $project
& $python "$suite/coil_brief.py" $ifc
$first = & $bsa coordination deliver-hvac $ifc $a --weather $epw --out "$project/Initial" | ConvertFrom-Json
& $bsa coordination review-plant $ifc $a "$project/Initial"
& $python "$suite/check_coil_contact.py" $ifc $a "$project/Initial" "$project/Initial-work/check" $first.manifest_sha256
$next = & $bsa coordination deliver-hvac $ifc $b --weather $epw --out "$project/Changed" --revise-from "$project/Initial" --previous-sha256 $first.manifest_sha256 | ConvertFrom-Json
& $bsa coordination review-plant $ifc $b "$project/Changed" --revise-from "$project/Initial"
& $python "$suite/check_coil_contact.py" $ifc $b "$project/Changed" "$project/Changed-work/check" $next.manifest_sha256 --previous "$project/Initial" --previous-sha256 $first.manifest_sha256
```

The corresponding MCP tools are `bsa_deliver_hvac` and `bsa_review_plant`. Preserve each delivery digest before running the next step. Inspect each AutoCAD plot separately. The study check requires the rejected bypass case, the intermediate contact trial, the additional comfort correction and the final replay using reopened duct lengths. The two air speeds are sensitivity inputs. The example gives no field or construction approval.

## Protect other rooms after a service boundary moves

A change in duty can move a room to another unit and reduce reach or clear height in an unchanged room. The issue process now tests the prior service groups early in that case. It uses original space GUIDs, resizes the supply and return branches and checks the installed heating capacity at both winter load points. With explicit permission for electric heat, the solver can put heaters into previously unheated neighbouring branches. It can try separate seasonal settings when the simulated comfort votes change sign. The annual checks still apply to every room. A failed trial stays in the comparison. The original issue is the rollback point.

By default the solver runs the whole floor in one EnergyPlus model. For independent air systems, you can set `simulation.thermal_domains` to `independent_air_handlers` in **both** briefs before the first run. This option requires the generated zone models to have adiabatic interior partitions, independent air connections, world coordinates and no potential shadow across groups. A conservative check at each exposed face rejects another group's vertices in its outer half-space. A new coupling, shading object or unknown model object blocks the separate run. Keep a coupled floor together. Changing the simulation basis requires a new paired study.

The independent option stores an input model, weather, completion record and SQL for each air handler under every trial and under `annual`. Each simulation covers all 8,760 hours. Floor electricity is added hour by hour before taking the peak. The root proof identifies each unit proof. The reviewer rebuilds the grouping and the engine inputs and reads the SQL again. A missing room, changed group, incomplete year or unexplained comfort loss is a hold.

For the combined split and shared brief, follow the first issue example above. Keep the two issue directories and place the independent native observations beside them. In PowerShell use

```powershell
& $bsa coordination issue-room-air "$project\building.ifc" "$project\changed.json" --weather "$project\station.epw" --revise-from "$project\issued" --out "$project\revised" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad
foreach ($name in @("issued", "revised")) {
    $folder = Join-Path $project $name
    & $bsa coordination reopen-hvac "$folder\Air.rvt" --dwg "$folder\M-101\Drawing.dwg" --dwg "$folder\M-501\Drawing.dwg" --dwg "$folder\M-601\Drawing.dwg" --out "$folder-verify" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad
}
& $bsa coordination review-plant "$project\building.ifc" "$project\changed.json" "$project\revised" --revise-from "$project\issued"
```

### Office occupancy regression

The KIT first upper floor study above was repeated at 60 zone steps per hour. The additional change concerned only office 204, from three to nine occupants. The original whole-floor solver produced one fewer hour inside the 0.20 m/s comfort limit in four rooms of another air system in the targeted trial. These crossings near PPD 10% remain recorded. With the separate, explicitly declared basis, the three unchanged units reproduced identical IDF inputs and hourly SQL values across the two final issues. Reopened flow and fan values have floating-point differences. This exercise assumes adiabatic interiors and no inter-unit effects.

| Reopened check | Initial | Targeted seasonal change |
|---|---:|---:|
| Office 204 outdoor requirement, L/s | 22.656 | 52.656 |
| Office 204 supply, L/s | 120 | 160 |
| Office 204 supply and return pairs | 1 | 2 |
| Office 204 compliant occupied hours at 0.10 and 0.20 m/s | 2994 / 3130 | 2978 / 3103 |
| Floor supply / outside air, m³/h | 6318 / 1114 | 6462 / 1406 |
| Fan input at design, kW electrical | 1.635 | 1.685 |
| Cooling coil total, kW thermal | 46.966 | 49.096 |
| Minimum pressure reserve, Pa | 36.96 | 33.65 |
| Estimated annual HVAC electricity, kWh | 18491.87 | 21419.91 |
| Highest concurrent hourly average, kW electrical | 14.087 | 15.394 |
| Physical ports / terminal paths / flow cells | 344 / 38 / 124 | 372 / 40 / 133 |
| DWG texts / performance pages | 868 / 21 | 905 / 24 |

Both issues ran from the source IFC through `bsa_issue_room_air`, `bsa_reopen_hvac` and `bsa_review_plant`. No project authoring scripts or manual model edits were needed. All six AutoCAD plots were visually inspected. The PDF reader reported duplicate PageMode metadata. The changed room retained its NC bound and clear height but estimated reach fell from 86.94% to 85.47%. Of the 16 rooms with unchanged requirements, three received new terminal heat and 13 retained their systems. None lost comfort hours, clear height or coverage under the paired study. The study does not establish product ratings or measured airflow. The five excluded spaces, condenser and drainage design remain outside this office regression.

With the private KIT files and the separate review environment, run `python benchmarks/independent-hvac/check_service_revision.py MODEL INITIAL CHANGED`. The checker reads the original rooms, branch pressure and thermal duties, native connector paths, displayed flows, openings, sheet cells and the independent hourly electricity and comfort calculations. It requires the sibling `-verify` folders above. It is specific to this development brief and does not score a blind entry.

### Check the energy cost of a recovered design

The targeted design above is the first qualifying seasonal change. The current search then tries up to two more options. First, for newly heated branches with simulated heat consumption, it lowers the winter request to the occupied heating setpoint. Second, for a recirculating unit with several rooms, it identifies the rooms setting the highest required outdoor air fraction. When only changed rooms govern this fraction, the solver increases their supply floor by one project flow increment and reselects terminals, ducts, plant and balancing. It only simulates this second change if the whole floor requires less outside air and no room changes service group. No room outdoor air requirement is reduced.

Each candidate needs a complete annual run, both comfort checks and unchanged-room protection. A failed option does not displace the last qualifying one. Read `revision_trials.refinement` in `study/comparison.json` for the trial parent, winter adjustments, proposed flow floors, outdoor air totals and any rejection. Each plan retains the installed settings. The solver compares estimated annual HVAC electricity among the eligible alternatives examined. The search has no global optimality guarantee.

| KIT office change with nine occupants in office 204 | First qualifying | Reduced winter request | Revised air fraction |
|---|---:|---:|---:|
| Office supply, L/s | 160 | 160 | 170 |
| Total floor outside air, m³/h | 1406 | 1406 | 1381 |
| Annual HVAC electricity, kWh | 21419.91 | 21240.26 | 21102.01 |
| Worst occupied unmet hours | 33.47 | 33.47 | 33.47 |
| Other rooms with a regression | 0 | 0 | 0 |

The last option was issued from the original IFC and changed brief. Independent review after native reopen found 1.699 kW fan input, 49.239 kW thermal cooling, 31.74 Pa minimum reserve, 6,498 m³/h supply, a peak hourly average of 15.372 kW and 2,977 / 3,091 comfortable hours in the changed office. Against the first qualifying change this saved 317.90 kWh and improved estimated coverage to 90.65%, with 1 and 12 fewer comfortable hours at the two speeds, slightly higher fan power and less pressure margin. Against the three-person initial issue the nine-person case still used 2,610.14 kWh more. The separate whole-floor comparison ended on hold after 14 options including an infeasible flow change. It issued no new native model.

## Change an issued floor programme

For an occupancy or room-use change, retain the whole native issue including `inputs/brief.json`. Use the same IFC, floor selection, EPW and simulation conditions. The first native issue may use the older sibling `brief.json` only when its digest matches. Never point outputs into the previous issue. Pass `revise_from` to the normal `bsa_issue_plant` and `bsa_review_plant` MCP calls, or use these commands with the installed paths above.

```powershell
& $bsa coordination issue-plant "$project\building.ifc" "$project\changed.json" --weather "$project\station.epw" --revise-from "$project\issued" --out "$project\revised" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad
& $bsa coordination review-plant "$project\building.ifc" "$project\changed.json" "$project\revised" --revise-from "$project\issued"
```

The [revision reader](../../src/bsa/plant/bank_revision.py) checks the saved native receipts, selection, simulations and published results before reusing the prior design. It matches spaces by IFC GlobalId, accounts for every supply and extract branch and compares the paths through shared mains. Generated element IDs can change. The comparison separates changed demand, effects on the rest of a shared network and retained installations. A room with unchanged demand triggers review for lower occupied comfort at either speed, more unmet hours, worse reach or clear height, or a higher terminal NC bound. The assessment uses predicted comfort and catalogue noise bounds. It cannot establish measured air delivery or room sound levels.

When the ordinary qualified options harm unchanged rooms, the [controller](../../src/bsa/plant/bank_response.py) tries the old branch flows as lower bounds and sizes the system again. The next check uses occupied hourly PMV and PPD at both specified speeds. A bank with excess warm hours in winter and excess cool hours in summer can try a five or ten percentage point reduction of the winter upper request within the specified heating and cooling band. One further trial couples the five point change to a ten point reduction of winter branch trim where seasonal trim already exists. These are search increments. The room limits stay fixed. Every trial runs the whole year and floor. A cheaper candidate with regressions is ineligible. Without a qualifying result the job preserves the previous issue and returns a hold before new native authoring.

Review `study/comparison.json` for the trials, `revision.json` for per-room outlet routes, model dimensions, pressure changes and performance, M-601 for operating settings and the performance report for the selected controls. The author checks the native comments after saving, then replays the year using the reopened installation. A review without the preceding issue reports `previous_required`. Passing replay does not close the visual, product or site checks. Revert by retaining the previous folder and reconciling any intervening conditions before adoption.

If no combination can serve a band with a common reset, the revision path can now start without a successful unconstrained layout. It needs a verified prior issue, unchanged room identities and permission for electric branch heat. It identifies the new loads from the amended brief, retries the prior service boundaries with the prior flows as minimums and checks each branch duty at peak and design conditions. The first feasible geometry is the original annual trial. Inspect the rejected common reset in `study/original.json` under `route_recovery`, the `revision_trials` in `study/comparison.json` and each reopened duty. A passed startup trial can still lose to a higher-energy alternative if it harms unchanged rooms. The previous issue remains available for rollback.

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
