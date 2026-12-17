# Author a routed air network

Use `bsa coordination deliver-hvac` for a supported complete design with weather, annual simulation and a performance report. Use `author-air-network` to [design local recirculation from room loads](#start-with-room-loads) or to issue specified circuits with explicit devices, branches, duties and pressure allowances. No project Revit, AutoLISP or Python author is needed.

```powershell
bsa coordination author-air-network building.ifc circuits.json --out First
bsa coordination author-air-network building.ifc changed.json --out Changed
```

Use project-relative paths under the selected project. Setup supplies the host paths. The MCP equivalent is `bsa_author_air_network(model, design, out)`. Start the server with the licensed Revit, runner and AutoCAD paths. The destination must be new. Preserve the initial source, issue and the returned `receipt_sha256`. For a [linked terminal change](#change-a-terminal) keep this digest separately. Each issue is compiled afresh. Compare stable project marks and room identities across issues. Revit instance IDs are local to each issue.

## Deliver a simulated layout

For rooms identified from the original IFC, start with the [room load brief](#start-with-room-loads) and add [thermal, fan and simulation inputs](#run-annual-simulations-and-write-the-selected-controls-to-the-model). The [usual delivery command](COORDINATION_TOOLS.md#deliver-a-room-hvac-design) selects this workflow from `bsa.routed-layout/1`. Use the selected project as the working directory in this example. Keep each command's JSON response separately. The tool also accepts explicit work directories.

```powershell
$first = bsa coordination deliver-hvac building.ifc layout.json --weather study.epw --out First | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $first.status -ne 'delivered_for_review') { throw 'Check First-work' }
$first | ConvertTo-Json -Depth 40 | Set-Content -Encoding utf8 first-receipt.json
```

Inspect `First-work/check` and `First-work/readback.json`. Revit and AutoCAD reopen the staged RVT and every DWG before transfer. Read all plots and `Performance.pdf` in the delivery. The working issue names this same report `Air performance.pdf`. Check `review_items` for omitted outdoor paths or plant, occupied hours at capacity limits, warnings and failed thermal tests on each boundary. Keep the original IFC, weather and source of the design assumptions. The package remains subject to engineering and field review.

To change the loads, put **`$first.receipt_sha256`** in the [order](#re-select-the-room-system-after-a-load-change) as `previous_sha256`. Pass **`$first.manifest_sha256`** to the command as proof of the entire prior package. The MCP tool `bsa_deliver_hvac` uses the same distinction. Supply the order as `brief`, the delivery as `revise_from` and the manifest digest as the tool's `previous_sha256`.

```powershell
$second = bsa coordination deliver-hvac building.ifc change.json --weather study.epw --out Revised --revise-from First --previous-sha256 $first.manifest_sha256 | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $second.status -ne 'delivered_for_review') { throw 'Check Revised-work' }
$second | ConvertTo-Json -Depth 40 | Set-Content -Encoding utf8 revised-receipt.json
python "$checkout/benchmarks/independent-hvac/check_routed_package.py" building.ifc layout.json study.epw First First-work/check $first.manifest_sha256 --order change.json --changed Revised --last-capture Revised-work/check --last-token $second.manifest_sha256
```

For independent review set `$checkout` to the reviewer checkout and use its benchmark environment. Omit the four named options to check the first package alone. [Replay each simulation](#run-annual-simulations-and-write-the-selected-controls-to-the-model) using the corresponding issue digest. Preserve any failed work folder and the last verified delivery for rollback. For a design without annual simulation use the author and readback commands below.

## Start with room loads

When the design basis calls for **separate room recirculation**, use the same author with a `bsa.routed-layout/1` brief. It takes surveyed rooms and design conditions. Omit device coordinates, marks, circuits and duct sizes for individual runs. You can also [route balanced ventilation](#route-balanced-ventilation-from-the-room-brief) for selected rooms. For a central air system or a detailed fan and pipe study, use the appropriate workflow above or [specify the actual circuits](#prepare-the-design).

```powershell
bsa coordination survey-ifc-air building.ifc --out Survey
bsa coordination author-air-network building.ifc layout.json --out First
bsa coordination reopen-hvac First/Air.rvt --revit $revit --runner $runner --autocad $autocad --out FirstCheck --dwg First/M-101/Drawing.dwg --dwg First/M-601/Drawing.dwg
python "$checkout/benchmarks/independent-hvac/check_routed_air.py" building.ifc layout.json First FirstCheck
```

Pass every DWG in sheet order if the issue has more sheets. Use the original IFC and brief for the independent comparison. The following sample uses **assumptions for testing**. Replace the digest, room identity, use, load basis, clearances and product data. For a room from a wall section, replace the room entry with `{"cell":"F28-P002","use":"Coordination","basis":"Example assignment for a survey trial"}` using the actual survey key and project basis. Include the full group for paired openings and specify a separate load for each selected room.

```json
{
  "schema": "bsa.routed-layout/1",
  "ifc_sha256": "replace with original digest",
  "service": "local_recirculation_only",
  "source": "Illustrative sensible load, recirculation and coordination envelopes. No field or catalogue values.",
  "rooms": {"B": {"guid": "replace with space GUID", "use": "Study"}},
  "loads": {"B": {"sensible_w_m2": 32, "fixed_sensible_w": 32, "min_m3h": 55}},
  "cp_j_kgk": 1006, "delta_k": 10, "reserve_fraction": 0.1,
  "min_separation_m": 1.1, "max_plan_distance_m": 3.6, "min_run_m": 0.2, "run_k": 0.35,
  "clearance": {"free_m": 2.1, "clearance_m": 0.02, "opening_margin_m": 0.035, "opening_head_m": 0.05},
  "limits": {
    "rho": 1.2, "kinematic_viscosity": 0.0000151, "roughness_mm": 0.09,
    "sizes_mm": [125, 160, 200], "max_velocity_ms": 5, "max_pa_m": 1.2
  },
  "terminal": {"size": [0.36,0.36,0.22], "selection": "Test neck", "min_m3h": 40, "max_m3h": 170, "loss_pa": 8},
  "joint": {"size": [0.35,0.35,0.22], "selection": "Test fitting"},
  "units": [
    {"size": [0.48,0.52,0.22], "selection": "Study L", "max_m3h": 160, "sensible_w": 500, "available_pa": 32, "fixed_pa": 4, "reserve_pa": 5, "access_m": 0.23},
    {"size": [0.58,0.58,0.22], "selection": "Study H", "max_m3h": 400, "sensible_w": 1300, "available_pa": 54, "fixed_pa": 4, "reserve_pa": 5, "access_m": 0.23}
  ]
}
```

* BSA multiplies the surveyed area by the specified sensible load density and adds the fixed load. Capacity includes the fractional reserve. Design recirculation is the greater of the room minimum and 3,600 times the sensible watts divided by air density, specific heat and supply temperature difference. A terminal minimum or rounding up to 0.1 m³/h per outlet may raise the scheduled value. Check actual part-load temperature control. Each tree has its own pressure allowance, internal loss and protected margin. Apportion the losses correctly if one fan serves both directions.
* The search checks up to six equal supply and return pairs and 16 alternative cabinets. It tries room axes, offsets, branch locations and shared trunks. At the first feasible pair count it favours smaller capacity, fewer fittings, shorter straight runs, lower worst path pressure and shorter maximum plan distance, in that order. It makes no claim to cover every possible route. A failed search leaves a hold and the available trial record. Check `plan.json` under `room_layout` for rejected trials, selected equipment and issued duties.
* `max_plan_distance_m` limits the distance from any point in the room to the nearest supply centre. `min_separation_m` applies between every supply and return centre. Check throw, short circuiting, ventilation, latent loads, sound, fan curves, annual performance and actual airflow separately. The study cannot establish those conditions.
* `access_m` reserves the full end panel on one side of each cabinet, perpendicular to the connecting runs. Inspect the MA- solids in Revit and H-ACCESS on the plan. Confirm the actual access side, removal path and installation allowances before use. Where the short ducts cannot take a legible dimension, the drawing can show the distance between the two terminal connection faces. See the table for the individual duct lengths.
* Keep the original `layout.json`, generated `design.json` and receipt. Use a [linked order](#change-a-terminal) for a terminal change. The whole layout must still meet the selected equipment, room loads, separation, clearance and distance limits. An infeasible revision leaves the prior issue intact.

### Size from IFC perimeter evidence

If the building has no IfcSpace objects, check `enclosure_review` for each surveyed section. Use `cell`, `use` and `basis` for every room as described above. This optional study needs full-height prismatic contacts, a floor and a supported overhead limit. It preserves incomplete soffit status. Resolve missing, duplicate or partial room perimeter evidence before sizing. Inspect the void identities, `unassigned_openings` and every disputed wall. A cavity can communicate with the exterior at the cut even if it is inside the thermal envelope.

Add a `thermal` object to the brief and supply every use. For each load include `base_fraction` and `roof_fraction` between zero and one for exposure to the design temperature difference. Set `sensible_w_m2` and `fixed_sensible_w` to **non-occupant internal** gains only. Each unit also needs available `latent_w`, `cooling_w` (total) and `heating_w` at the design conditions. These are thermal capacities. Use consistent product limits and a traceable basis in `source`. The following fragment gives hypothetical inputs for a software check.

```json
{
  "thermal": {
    "source": "Illustrative conditions only. Verify the wall build-ups, occupancy, outdoor supply and design weather.",
    "hot_c": 33, "cool_c": 24, "cold_c": -7, "heat_c": 23,
    "wall": 0.55, "glass": 1.6, "base": 0.38, "roof": 0.32,
    "solar_glass_w_m2": 86, "ach": 0.7, "latent_heat": 2500000, "delta_w": 0.004,
    "window_fraction": 0.8, "door_fraction": 0.2,
    "uses": {
      "Study": {"m2_person": 20, "sensible_w_person": 70, "latent_w_person": 45, "lps_person": 5, "lps_m2": 0.3}
    }
  },
  "loads": {
    "B": {"sensible_w_m2": 11, "fixed_sensible_w": 0, "min_m3h": 55, "base_fraction": 1, "roof_fraction": 0}
  }
}
```

* Use W/(m² K) for the four U-values. The model applies wall U to opaque door and window area. Glass is a specified fraction of the gross rectangular void area at an exposed wall opening to the unbounded side. Provide a design solar gain per m² of glass. No orientation or shading simulation is implied.
* A includes exposed and declared external contacts. B also exposes all unresolved contacts. Other walls are adiabatic. These cases are sensitivity checks. Neither establishes the actual thermal boundary. Check disputed surfaces and any omitted fills before relying on the design.
* Infiltration uses `ach` in h⁻¹, `latent_heat` in J/kg and `delta_w` in kg water/kg dry air. Heating omits incidental gains. Population rounds up from area divided by `m2_person` unless a positive integer `people` overrides it in a room load. Outdoor air uses the sum of its area and person components. The report shows its treatment separately. The layout assumes room-neutral ventilation supplied independently and leaves ventilation delivery unverified.
* BSA uses the higher duty in each category and adds the requested equipment reserve. Recirculation follows the unreserved sensible cooling duty and room minimum. Confirm part-load control, heating airflow, coil performance and noise separately. For a change to four design occupants add `"people":4` to the **complete** B load in the change order below. Use `check_routed_change.py` to compare both native issues. The independent thermal verifier currently supports convex prismatic walls and rectangular openings.

### Select a fan with the room layout

Add `fan_control` at the top level and a `fan_options` mapping to **each** permitted unit. The options use the [full-speed fan format](#size-ducts-and-select-a-controlled-fan-together) and apply only to that cabinet. The following control and single unit fragment use invented test conditions. Keep the fields of any thermal study on the unit as well.

```json
{
  "fan_control": {
    "basis": "assumption", "source": "Control sensitivity only. Confirm controller and filter data.",
    "pressure_basis": "path_total_pa", "rho": 1.2,
    "control": "variable_speed_constant_volume",
    "added_filter_pa": 5, "minimum_retained_fraction": 0.94
  },
  "units": [{
    "selection": "Study cabinet", "size": [0.54, 0.55, 0.22], "sensible_w": 750,
    "max_m3h": 230, "fixed_pa": 4, "available_pa": 42, "reserve_pa": 5, "access_m": 0.23,
    "fan_options": {
      "Test": {
        "basis": "assumption", "source": "Illustrative drive in study cabinet",
        "curve": [[0,210],[0.064,58],[0.08,0]], "efficiency": 0.48,
        "minimum_speed_ratio": 0.2, "input_limit_w": 25
      }
    }
  }]
}
```

Each separate cabinet has one controlled fan between its return and supply circuits. BSA uses `fixed_pa`, `available_pa` and `reserve_pa` **per side**. Divide the combined clean allowance between the two sides. The common filter increment is added once. See the two critical paths on the duct schedules, their combined duty and electrical input on M-701 and the pressure and flow margins in the report.

The minimum is a project requirement on every terminal at clean speed with the added filter resistance. Provide a positive fraction through 1. For a fully specified circuit design the same field is optional per fan. A pending response, insufficient flow or excessive electrical input excludes that option if the minimum was specified. The solver tries alternatives in input-power order on each feasible pressure frontier. Review rejected options in `plan.json` under `fans` and layout holds under `room_layout.rooms`. Between room patterns with the same terminal count and cabinet capacity, lower loaded electrical input at reset precedes joint count and length. An infeasible room stops issue. No controls or limiting fraction are inferred for legacy room briefs.

The change order can select another cabinet, wheel, duct network and reset speed in a released room. Inspect the before and after rows and pre-reset margin. A larger duct resistance can reduce the *relative* loss of flow while increasing electricity and space use. Check both, especially when the computed margin is close to zero. The fan test excludes control transients, room pressure coupling and measurements. Fan electricity does not modify these steady room heat gains.

### Select radial supply outlets at design flow and with a loaded filter

For the fan-controlled room workflow add `supply_outlets` to the layout brief. The example uses hypothetical test limits and two illustrative assemblies for the same 360 by 360 by 220 mm envelope. Replace the limits and all ratings with traceable project inputs. The base `terminal` still supplies the return device, the shared envelope and the permitted scheduled volume range per pair.

```json
{
  "supply_outlets": {
    "source": "Example radial coverage and single outlet sound limits for a sensitivity study",
    "min_reach_fraction": 0.75,
    "max_overrun_m": 2.6,
    "max_nc": 27,
    "extra_m3h_per_outlet": [15],
    "options": {
      "Std": {
        "basis": "assumption",
        "source": "Illustrative standard throw assembly including plenum",
        "size": [0.36, 0.36, 0.22],
        "points": [[40, 5, 1, 12], [88, 8, 1.4, 17], [120, 12, 1.8, 20], [170, 18, 2.48, 25]]
      },
      "Long": {
        "basis": "assumption",
        "source": "Illustrative long throw assembly including plenum",
        "size": [0.36, 0.36, 0.22],
        "points": [[80, 6, 1.76, 17], [125, 10, 2.65, 21], [145, 14, 2.95, 23], [172, 20, 3.5, 29]]
      }
    }
  }
}
```

* Use one to sixteen interchangeable assemblies. Keys are unique product marks of up to 20 characters. Specify `catalogue`, `brief` or `assumption` with the actual evidence reference. Each row gives m³/h, assembly total loss in Pa, horizontal isothermal T50 in metres at 0.254 m/s and an NC upper bound. Supply increasing flows and nondecreasing ratings. Unknown NC or a pressure basis that omits the plenum needs resolution. No extrapolation. The solver interpolates pressure and throw and takes the enclosing upper NC bound between rows.
* Each supply takes the portion of the room closest to it. The assigned polygon must be visible from the outlet. Reach is T50 divided by the distance to the farthest point in that polygon. Overrun is the positive distance by which T50 exceeds the distance to the nearest edge, including a mid-plane between outlets. The two project limits apply at clean duty, with filter loading before speed correction and after reset. A pass is an isothermal geometric screen. Check the discharge pattern, wall effects, heating and cooling jets, draught, damper noise, room absorption and combined acoustic performance separately.
* The solver tries layouts and products at the required rounded duty. If none fit, optional `extra_m3h_per_outlet` lists up to six increasing positive allowances in steps of 0.1 m³/h. The solver tries each increment above the original duty before adding another supply and return pair. It rechecks both air paths, equipment, pressure, fan and spatial fit. An omitted list permits no additional supply from this option. Keep the original duty and review the energy cost of any increase.
* Read `room_layout.rooms` for rejected candidates and `room_layout.issued` for selected states in `plan.json`. Compare the reopened Revit comments and port volumes with the outlet register after the fan schedules in the M-700 series and the performance report. Controlled rows cover clean and reset duty. Loaded rows use each branch's computed flow at the clean speed. The independent review reconstructs the coverage areas from reopened native room boundaries and checks both schedules against the selection and hydraulic evidence. See the delivery receipt's `outlet_screen` for the scope and worst values. A `no_ratings` result leaves throw and acoustic screening outstanding. Without `supply_outlets` the ordinary placement checks give geometry and duty only.

### Check assigned area and wall setback

To apply a minimum **area** fraction as well as the throw-to-distance ratio, include the following optional object inside `supply_outlets`. These values are example study limits. Use the project basis.

```json
{
  "plan_limits": {
    "min_wall_m": 0.30,
    "min_coverage": 0.82
  }
}
```

The solver checks every local supply centre against the actual room boundary. The nearest cell edge can be between supplies, so read the wall setback separately. For each cell BSA calculates the area inside the outlet's T50 circle. Coverage is the sum of those areas divided by the whole room area. Each part of the room can count once. Throw into another outlet's cell receives no credit. The room must meet the limit at clean design flow, with the loaded filter before reset and again with the speed reset. The solver can align an inner pair with the cabinet on an even row to shorten the duct tree. It rechecks both air paths, spacing, fan and outlet performance.

Read `minimum_wall_m` and `minimum_room_coverage` in the receipt's `outlet_screen`. Compare the M-700 supply register with the M-800 coverage plans and performance report. The plans use model coordinates in millimetres. Each cross marks a local supply, the thin line separates assignments and diagonal hatching shows the gaps at **unchanged fan speed**. The schedule gives square metres, wall distance in metres and coverage before and after loading. Check the actual mounting, velocities, temperature and noise in service. Radial isothermal reach alone cannot verify occupied comfort.

For a linked change, read **Change in supply coverage** in the report and `review_items.supply_coverage_change` in the delivery result. The comparison includes released rooms and other rooms whose outlet records changed. Match supplies by room even when their number changes. Each duty shows the percentage of assigned area reached and the uncovered area in m² before and after revision. A change from 96% to 86% is a loss of 10 percentage points. `declined_rooms` flags a decrease in any duty for review even if the room still meets the project minimum. Review the gaps on the M-800 plan and the fan and outlet duties on the M-700 sheets. The minimum remains a separate acceptance check.

The independent change reader can reconstruct coverage for earlier sealed packages that lack the comparison table. It returns `printed=false` for these records. Compare the linked issues with their original capture directories. Keep their receipts unchanged.

### Route balanced ventilation from the room brief

For selected rooms with confirmed exterior contacts add `ventilation` to a [thermal](#size-from-ifc-perimeter-evidence) layout with [fan control](#select-a-fan-with-the-room-layout) and set `service` to `local_with_balanced_ventilation`. Keep `local_recirculation_only` when separate outdoor paths are outside the job. The following fields are an illustrative fragment. Use the selected room keys, project clearances and supported simultaneous equipment data. Supply all dimensions in metres, with size ordered along the wall, normal to the wall and vertical.

```json
{
  "rooms": ["A", "B"],
  "source": "Illustrative products and projected clearances for development only",
  "step_m": 0.14, "hood_clear_m": 1.75, "opening_clear_m": 0.09,
  "hood": {"selection":"Study louvre","size":[0.28,0.22,0.20],"min_m3h":15,"max_m3h":120,"loss_pa":8},
  "terminal": {"selection":"Study grille","size":[0.24,0.24,0.20],"min_m3h":15,"max_m3h":120,"loss_pa":8},
  "intake": {
    "selection":"Study neutral supply","size":[0.36,0.33,0.21],"access_m":0.20,
    "min_m3h":15,"max_m3h":120,"fixed_pa":4,"available_pa":40,"reserve_pa":5,
    "sensible_w":400,"latent_w":400,"cooling_w":750,"heating_w":1100,
    "fan_options":{"Small":{"basis":"assumption","source":"Illustrative small wheel","curve":[[0,210],[0.0125,58],[0.015625,0]],"efficiency":0.46,"minimum_speed_ratio":0.20,"input_limit_w":25}}
  },
  "extract": {
    "selection":"Study extract","size":[0.36,0.33,0.21],"access_m":0.20,
    "min_m3h":15,"max_m3h":120,"fixed_pa":4,"available_pa":40,"reserve_pa":5,
    "fan_options":{"Small":{"basis":"assumption","source":"Illustrative small wheel","curve":[[0,210],[0.0125,58],[0.015625,0]],"efficiency":0.46,"minimum_speed_ratio":0.20,"input_limit_w":25}}
  }
}
```

Include enough `fan_options` to cover the design range. The example curve only illustrates a low duty point. The selected supply and extract units each serve one straight path through a [normal wall crossing](#coordinate-a-duct-normal-to-a-rotated-wall). BSA rounds outdoor flow up to 0.1 m³/h per side, recomputes treatment at that flow and adds the loaded supply fan input to sensible cooling. No heat recovery or winter fan heat credit. The required capacities include `reserve_fraction`.

The room search samples each confirmed exterior contact at intervals up to `step_m`. It checks both directions, headroom, collars, both access zones, the local system, setbacks and pressure. `hood_clear_m` separates the projected outlines of opposing hoods across all selected rooms. `opening_clear_m` separates the proposed hood and crossing from surveyed door and window openings on the storey. `min_separation_m` also protects opposed room terminals. These plan checks do not establish acceptable re-entry, discharge class, regulatory compliance or actual outdoor delivery. Check other openings, contaminants, wind, external obstructions and manufacturer requirements separately.

Inspect `room_layout.rooms.<key>.facade_search` and `room_layout.issued.<key>.ventilation` in plan.json. Earlier rooms constrain later ones. The bounded search can reject an otherwise feasible design. Rooms outside the specified set remain without dedicated paths. The [load change](#re-select-the-room-system-after-a-load-change) releases the affected room's recirculation, intake and exhaust together. Inspect both duct systems, M-401, the fan schedule and the outdoor air tables in the report. Issue and reopen all DWGs in sheet order, including additional M-600 sheets.

### Connect a room unit to outdoor plant and a proposed air break

In a `bsa.routed-layout/1` brief with `thermal` and `fan_control`, add a `plant` map for rooms with a confirmed exposed wall and full soffit. Each entry covers the recirculating cabinet. Separate outside air equipment still needs its own design. This example uses assumed products and dimensions for development. Replace the ratings, compatible indoor selections, pipe data, acceptable lengths, slope and service spaces with evidence for the actual operating conditions.

```json
{
  "B": {
    "cooling_w":2600, "heating_w":2600, "compatible":["Study M","Study H"],
    "dx": {
      "basis":"assumption", "source":"Illustrative pair and port offsets", "selection":"Study outdoor",
      "size":[0.34,0.62,0.58], "access_m":0.28, "runs_m":[0.65,2.1,2.7,3.6], "minimum_m":2, "maximum_m":4.5,
      "L":{"offset_m":-0.21, "nominal_mm":9.52, "bore_mm":7.92, "od_mm":9.52, "insulation_mm":10},
      "G":{"offset_m":-0.04, "nominal_mm":15.88, "bore_mm":14.28, "od_mm":15.88, "insulation_mm":15}
    },
    "drain": {
      "basis":"assumption", "source":"Illustrative gravity outlet after trap", "selection":"Proposed air break",
      "size":[0.14,0.14,0.2], "access_m":0.09, "runs_m":[0.65,1.52,1.8], "grade":0.0125,
      "boundary":"trapped_outlet_to_proposed_air_break", "manning_n":0.011, "density_kg_m3":1000, "latent_j_kg":2450000,
      "C":{"offset_m":0.21, "nominal_mm":25, "bore_mm":24, "od_mm":32, "insulation_mm":6}
    }
  }
}
```

The selected face sets the pipe direction. Measure `offset_m` from its centre along the other positive local horizontal axis and optional `height_offset_m` vertically upwards. The search evaluates direct horizontal refrigerant lines and a gravity run on that same face. It checks each room option against the wall, other services and maintenance spaces before issue. The condensate upper estimate uses the selected indoor cooling rating as latent duty. A larger unit can move all three connectors and both external endpoints. A load revision rechecks the match and resizes the estimate.

For an explicit `bsa.routed-air/1` network, supply `passage` with `room` and `wall_guid` on each applicable group under `services.<unit>` to designate the single permitted crossing. Inspect M-101, M-401, M-501 onward, pipe schedules and the local pairing table after reopen. Wall reservations are proposals. Confirm structural and fire requirements, mounting, pipe selection, refrigerant charge, trap and downstream discharge separately. This route does not design offsets, risers or multiple indoor units on one refrigerant circuit.

#### Run room services across a partition

In the [room plant entry](#connect-a-room-unit-to-outdoor-plant-and-a-proposed-air-break) for the **origin**, add a list of **permitted** transit rooms. Give the actual project basis for this study. For example, to consider a path through either of two selected wall cells, add the following field to that cabinet's plant specification.

```json
"transit": {
  "rooms": ["Corridor", "Lobby"],
  "source": "Option study only. Access and wall penetrations require approval."
}
```

Omission keeps the direct external wall constraint. Every crossed room must have a verified section on the same level and both sides must identify the same partition. The final face must be exposed. The solver considers straight normal lines only. It checks the two insulated refrigerant lines and the falling drain separately through every room. Keep the exact cabinet port offsets, permissible lengths, grade and access requirements in the product data. List only routes that the project allows BSA to consider. Survey and permission to drill are separate decisions.

For a new design, BSA first checks whether the run still fails with adjacent equipment temporarily excluded from the search. The room layout, surveyed walls, approved passage list, local services and hood reservations still apply. Inspect `passage_trials[].origin_holds` in `layout-hold.json` for local conflicts such as a condensate pipe crossing a return terminal. This diagnostic cannot author a network. A locally blocked sample stops here.

When a neighbouring change could help, BSA tries a bounded set of single-pair cabinet positions next door. This preserves ventilation hood coordinates, rechecks local duties and tests supporting services and access. Inspect `room_layout.passage_trials` for rejected attempts and the accepted movement. A load revision only releases the named rooms. Verify the **issued** pipe lengths after the whole-floor wind and sound checks. The initial choices are screening results. No feasible sample ends the attempt with a hold. This does not establish that every possible layout is infeasible.

For an explicit network set `passage.room` to the source room and `passage.wall_guid` to the final exterior wall. For an indirect route also supply `passage.source` and an ordered `passage.via` array. Each step has the entered `room` and its entry partition's `wall_guid`. Check M-101, M-300 drain sections, M-400 openings, M-500 connections and the report's passage table. Reopen the rooms and pipe axes and compare each crossing with the original IFC, including wall depth, elevation, clear width and the order along the pipe. The table identifies the brief note by its first twelve SHA256 digits. Confirm access rights, seals, fire and acoustic separation, structural approval and downstream discharge independently.

### Screen outdoor sound and intake exposure during routing

For direct DX plant with separate outdoor intake and discharge, add `exterior` to the layout brief or routed network. Supply the EPW explicitly as `weather` to `bsa_author_air_network` or `--weather station.epw` to `bsa coordination author-air-network`. Pass it again for a revision and to both [independent](../../benchmarks/independent-hvac/check_routed_air.py) [audits](../../benchmarks/independent-hvac/check_routed_change.py). Keep the original digest in the brief. Missing weather, an incomplete non-leap year, missing directions, unknown powers and unresolved window coverage hold the study.

The following development inputs are hypothetical. Choose project limits and use the applicable sound **power** for each product at the simultaneous operating point. Enter a source and basis (`brief` or `assumption`). Use the actual station fingerprint.

```json
{
  "basis":"assumption", "source":"Trial powers and criteria for sensitivity only",
  "epw_sha256":"da3080bece54c41ab3021ed09eba7e268064bcbae64203a0f8ac81ca7ae340ec",
  "limit_dba":51, "reserve_db":1, "near_m":0.3, "directivity":2,
  "intake_gap_m":1, "max_aligned_h":300,
  "powers_dba":{"OA":{"Study louvre":41},"EA":{"Study louvre":41},"outdoor":{"Study outdoor":60}}
}
```

The bounded search checks complete pipe arrangements in routing order. A shorter arrangement can fail the combined sound budget or the intake checks. Inspect `service_design.attempts` for geometric conflicts and `exterior.options` for the resolved alternatives through the first feasible combination. The result is order dependent. The local face selection in `room_layout.rooms` precedes whole-network constraints. Read actual pipe totals from `room_layout.issued` and `pipe_checks`.

* At every surveyed window on all storeys, project the centre of each hood and outdoor unit to its closest point on the opening prism. Add the individual broadband intensities with the specified directivity. The nearest points can differ. Compare the upper estimate against the project limit less reserve. Distances inside the near field require separate review. Confirm indoor breakout, neighbours, reflections, barriers, installation and actual running levels separately.
* Check every extract and outdoor unit against every intake using plan circles enclosing the equipment. Test the smallest edge gap. For 8,760 station hours with simultaneous operation, count moving winds which carry a source downwind towards the intake within the sum of both plan radii. Apply bearing shifts of −10°, −5°, 0°, +5° and +10° and compare the maximum per pair against the brief. Elevation difference is reported separately. Calm hours contribute no direction. This sensitivity cannot establish local pressure, plume concentration, actual run hours, measured airflow or re-entry.
* The issue checks the selected position again from Revit and prints station identity, weather digest, receiver contributions, alternative copper lengths and hours in the performance report. The independent checker rebuilds prismatic filled openings from the raw IFC, reprojects alternative outdoor positions from the two pipe axes and checks the report against a separate wind sector calculation. Confirm equipment support, airflow evidence and site conditions before design approval.

#### Recover a rejected outdoor-air layout

For a room with plant and two or more terminal pairs, the layout also tries placing the unit at the first or last supply station along its long axis. The outlet locations stay fixed. Both trees are rebuilt with the original flows. For the same capacity the centred placement takes precedence. To restrict which end can be opened for servicing, add `"access_sides": [-1]` or `"access_sides": [1]` to the room unit in `units`. Signs are along local X. List both ends in preference order when the unit permits either. If omitted, the study assumes either end can open, positive first. Confirm with the product drawing. The reopened maintenance volume must match the selected end.

For `bsa.routed-layout/1` with `exterior`, each permitted set of direct runs must first clear the geometry. If complete routes fail the quantified exposure screen, BSA tries replacing the intake or discharge assembly, or both, in one room. On a load revision only released rooms are candidates. Submitted explicit routes and terminal edits never authorise moving unrelated openings. The shortlist checks whole sets of outdoor units together, prioritises fewer relocated hoods, lower fan power and wider separation. The final check rebuilds the combined network, lengths, wall cuts, pressure, access, windows and wind paths before annual simulation. A failed attempt cannot overwrite the earlier issue.

This is a bounded search. It uses up to 32 distinct rejected outdoor arrangements, up to 4,096 geometrically compatible pairs per room and at most 24 full network retries in total. It can miss alternatives requiring new mounting locations or changes in several rooms together. Inspect `facade-hold.json` in the working issue for an exhausted search. On success inspect `facade_recovery` in `plan.json` and the relocation table in the performance report. The table compares against the rejected route at the same copper lengths if available, otherwise the first complete rejected route. The earlier positions are calculated alternatives. Final positions are checked against reopened components. A few hours of margin on a station sensitivity screen give no evidence of safe site dispersion.

### Run annual simulations and write the selected controls to the model

With `thermal` and `fan_control` on a `bsa.routed-layout/1` study, add a `simulation` object. The following exercise assumes a common comparison climate and synthetic operation. Supply the actual station file and its SHA-256. Use the same file as any `exterior` study. Keep source notes with the project.

```json
{
  "station": "Zurich Affoltern comparison climate",
  "notes": "Exercise only. Constant fan duties with loaded filters. Verify room use, weather, plant and control modes.",
  "epw_sha256": "da3080bece54c41ab3021ed09eba7e268064bcbae64203a0f8ac81ca7ae340ec",
  "zone_timesteps_per_hour": 12,
  "shgc": 0.35, "light_w_m2": 4, "equipment_w_m2": 7, "gain_fraction_off": 0.30,
  "awake_hours": [9,10,11,12,13,14,15,16,17],
  "operating_hours": [6,7,8,9,10,11,12,13,14,15,16,17,18],
  "met": 1.1, "summer_clo": 0.6, "winter_clo": 1.0,
  "vr_ms": 0.1, "sensitivity_ms": 0.2,
  "pmv_limit": 0.5, "ppd_limit": 10, "comfort_fraction": 0.80, "unmet_h_limit": 120,
  "base_cooling_cop": 3, "base_heating_cop": 2.75, "filter": "loaded",
  "min_coil_c": 12, "max_coil_c": 45, "outdoor_w": 0.010,
  "targets": [
    {"summer": 23.5, "winter": 23.5},
    {"summer": 23.95, "winter": 23.5},
    {"summer": 23.95, "winter": 23.8}
  ]
}
```

```powershell
bsa coordination author-air-network building.ifc layout.json --weather study.epw --out First
bsa coordination author-air-network building.ifc load.json --revise-from First --weather study.epw --out Changed
```

The same arguments are available on `bsa_author_air_network`. A load change releases the named rooms. Other settings remain fixed. A direct terminal or ceiling change keeps all thermostat targets fixed. Each issue reruns the whole selected set. Provide the original layout or a bound order for subsequent edits. The compiled `design.json` contains the selected operating targets.

* Use whole exposed or adiabatic floor and roof caps. A floor exposed to air does not model ground conduction. Lighting and equipment must match the room area gain without fixed loads. The two wall cases retain surveyed orientation and equivalent centred glazing by wall. Confirm project north, shading, partitions and the seasonal assumptions separately.
* Times are hour-ending local standard time for all 365 days. The example has 3,285 occupied hours. The first target pair defines the baseline. Supply up to six pairs strictly within the heating and cooling setpoints in increments of 0.01 °C. May through September uses the summer settings. The other months use winter.
* EnergyPlus calculates zone demand. The controllers limit heating, sensible, latent and total cooling with the specified coil temperature bounds and paired outdoor capacity where provided. Full contact and saturation on wet cooling are assumptions. Fans run at their selected clean or loaded duty. Supply fan input warms the discharge. The separate intake, where present, aims for neutral air and dehumidifies towards `outdoor_w` in kg/kg dry air subject to temperature and capacity. The room unit takes the residual. Check the actual coil, defrost, cycling and condensate behaviour. Outdoor and local devices can run in different modes.
* The choice minimises worst-case room HVAC electricity among complete thermal passes at both assumed air speeds on both envelopes. Every occupied hour stays in the denominator. A missing PMV keeps a trial open. If no pair qualifies the initial targets remain and the failures stay visible. This comparison cannot resolve missing ventilation or heat rejection, establish field performance or predict the actual tariff. Grant no fresh air credit for infiltration.
* Inspect `initial-design.json`, `design.json`, `annual.json`, equipment comments, M-901 onwards and the annual report tables. `annual/` retains every candidate, the combined run before authoring and the replay after native reopen. Check `balance.json`, the hourly HVAC kWh in `hvac.csv`, the zone series in `eplusout.sql` and simulator warnings. Facility meters cover lighting and equipment. HVAC electricity is calculated separately from the coil energies, assumed COPs and fan input. The combined and replayed models, climate, hourly electricity and numerical results must match. A mismatch holds the draft.
* Reopen both RVTs with all DWGs in separate captures. Use the independent review environment with pythermalcomfort and the original inputs. Inspect all actual plots as well.

```powershell
python "$checkout/benchmarks/independent-hvac/check_routed_air.py" building.ifc layout.json First Check --weather study.epw
python "$checkout/benchmarks/independent-hvac/check_routed_change.py" building.ifc load.json First Check Changed RevisedCheck --weather study.epw
```

For a second engine run use the same reviewed EnergyPlus build from the reviewer installation and the receipt digest saved at issue. `replay_room_series.py` accepts only the self-contained room simulation object set. It writes to a fresh directory and compares every hourly SQL series for every trial and final case. Repeat with the second receipt and another directory.

```powershell
python "$checkout/benchmarks/independent-hvac/replay_room_series.py" First $firstReceipt study.epw $energyPlus FirstReplay
```

#### Check humidity and integral electric reheat

To compare latent control, add `humidity` inside `simulation` and supplement the targets. The following values are deliberately hypothetical. Obtain the allowable hours, equipment options and setpoints from the project. Never infer an integral heater from available compressor capacity.

```json
{
  "humidity": {
    "basis": "assumption",
    "source": "Exercise only. Verify humidity limit, integral coil rating and electrical supply.",
    "maximum_rh": 70, "allowance_h": 0,
    "integrated_w": {"Study L": 300}
  },
  "targets": [
    {"summer": 23.5, "winter": 23.5},
    {"summer": 23.95, "winter": 23.5},
    {"summer": 23.95, "winter": 23.5, "dry_rh": 61},
    {"summer": 23.95, "winter": 23.5, "dry_rh": 69}
  ]
}
```

Every room must meet the humidity test. It counts occupied hourly mean RH above `maximum_rh`, including hours outside the comfort model. Retain the starting sensible-only settings first. Each `dry_rh` target uses percent RH, below the project limit. Only selections listed in `integrated_w` are eligible. For other selections the same seasonal targets use sensible control alone. An empty map permits checking humidity without a drying trial.

The controller calculates the required humidity ratio using occupancy, infiltration and the separately routed supply. It can lower the leaving temperature for a wet coil subject to the original capacity and temperature limits. Only the stated integral resistance option may restore heat after cooling. The maximum temperature drop accounts for its W rating. The annual electrical estimate includes reheat at unity and any extra compressor work. Inspect M-901, the native unit comments, and the report's moisture tables. Check physical fit, actual performance, condensate collection, drainage capacity, controls and electrical service separately. This scope cannot establish site humidity or compliance.

#### Re-select the ventilation coil after annual review

When an intake has approved interchangeable coil options, add `intake_coils` to `simulation`. The following is a hypothetical exercise.

```json
{
  "intake_coils": {
    "basis": "assumption",
    "source": "Example only. Same cabinet, pressure loss, airflow, COP, access, mounting and fan. Check actual data before selection.",
    "same_assembly": true,
    "allowance_h": 0,
    "options": [
      {"code":"HX2", "sensible_w":700, "latent_w":600, "cooling_w":1200, "heating_w":1100}
    ]
  }
}
```

Provide one to three alternatives in preference order after the intake in `ventilation`. Each must preserve all four design ratings. Give each a distinct code of up to eight letters, digits, underscores or hyphens starting with a letter or digit. `Base` denotes the initial unit. Supply explicit project data for any physical change. A different pressure drop, port, fan, clearance, cabinet or efficiency requires a new assembly study.

BSA rounds the outdoor duty up to the scheduled flow, adds loaded supply fan heat to sensible cooling, then applies the project reserve. One coil must meet sensible, latent, total cooling and heating duties together. The initial coil may fall short when occupancy changes. If an approved replacement covers the design point, BSA keeps the initial trial for comparison and excludes it from selection. If no coil covers all four duties, the layout stops before native authoring. The dedicated condenser and drain still need to support the approved options.

BSA crosses the seasonal targets with each option. The occupied limit sums the fractional hours when coil outlet temperature misses the requested value by more than 0.01 °C in the simulation, including operation constrained by the coil temperature bounds. It does not establish measured humidity, air distribution or catalogue performance. An option must meet the project allowance on both envelope cases as well as the room conditions. Keep the first eligible assembly and choose its lowest worst-case room electricity. If all annual checks fail, the first setting meeting peak duties remains under review. Check the missing-path flags separately for rooms without an intake.

Compare `peak_eligible_coils` and `feasible_trials` in the room decision in `annual.json`. A mild weather file can make a thermally inadequate coil appear satisfactory in hourly results. The capacity table pairs reserved requirements with the selected coil ratings in W. Verify those ratings and the outlet duties with the supplier.

Inspect `design.json` under `controls`, the reopened intake comment, M-901, `annual.json` and the intake selection tables in the report for initial and selected coils, hours and peak duties. A linked load change keeps unreleased rooms at their earlier selection. Recheck the whole floor after a change.

#### Drain each intake independently

For a trapped outlet that can discharge through the intake's own confirmed exterior wall to an air break, add `intake_drain` under `ventilation`. Use a separate line for each intake. This exercise uses an assumed 720 mm casing width and authorised ports for geometry testing. Replace the values with the actual connection drawing, permitted runs and project drainage conditions. This workflow requires a clear room soffit.

```json
{
  "intake_drain": {
    "source":"Trial outlets only. Confirm pan, trap, access, air break and final drain.",
    "basis":"assumption",
    "selection":"Proposed air break", "size":[0.14,0.14,0.20], "access_m":0.09,
    "boundary":"trapped_outlet_to_proposed_air_break",
    "grade":0.0125, "manning_n":0.011, "density_kg_m3":1000, "latent_j_kg":2450000,
    "runs_m":[0.65,1.52,1.8],
    "C":{"nominal_mm":25,"bore_mm":24,"od_mm":32,"insulation_mm":6,
         "offsets_m":[0.14,0.29,-0.29]}
  }
}
```

Specify one to eight authorised offsets in order of preference. Measure along local X on the cabinet face towards the outdoor hood. Optional `height_offset_m` is relative to the cabinet centre. The layout checks the slope, opening, external receptor, access space and clashes for permitted runs. Inspect `intake_tap` in the room study for the chosen offset and rejected taps. The line must carry the full latent equivalent of the largest authorised intake cooling rating, including the annual coil options. Verify each device and air break on the service sheets and the saved pipe schedule.

Annual simulations meter dry-air mass flow times the humidity ratio reduction separately for each cooling device. The report compares the short-step peak with the proposed line's design and half-full flows. Review `wet_without_drain` on both boundaries. An indoor unit connection cannot serve as evidence for an intake. A dry weather run gives no drainage approval. The calculation assumes immediate runoff and omits pan storage, re-evaporation, pump behaviour, trap verification and downstream pipework.

#### Connect each neutral air unit to a dedicated condenser

Include `ventilation.intake_drain` and supply `ventilation.intake_dx` keyed by the ventilated rooms with approved direct connections. The example is a hypothetical case with a 720 mm wide unit, no shared refrigerant circuit and no lift. Obtain product-specific dimensions, rating corrections and line limits for the design conditions before adopting any inputs.

```json
{
  "intake_dx": {
    "Office": {
      "compatible": "Study neutral supply",
      "cooling_w": 1400, "heating_w": 1600, "net_at_runs": true,
      "service_side": -1,
      "dx": {
        "basis": "assumption",
        "source": "Illustrative net thermal output for both design conditions over all listed straight lengths. Verify ratings and charge.",
        "selection": "Study ventilation DX",
        "size": [0.34, 0.62, 0.58], "access_m": 0.28,
        "minimum_m": 2.0, "maximum_m": 6.0, "runs_m": [5.0, 5.5, 6.0],
        "L": {"nominal_mm": 9.52, "bore_mm": 7.92, "od_mm": 9.52, "insulation_mm": 10, "offset_m": 0.190},
        "G": {"nominal_mm": 15.88, "bore_mm": 14.28, "od_mm": 15.88, "insulation_mm": 15, "offset_m": 0.335}
      }
    }
  }
}
```

* Match `compatible` exactly to the intake selection. Supply the minimum net thermal output across the permitted runs after applicable line corrections. Set `net_at_runs` to true only with this interpretation and record its basis in `dx.source`. It remains a declaration. BSA compares both capacities with the maxima across all eligible coils, including alternatives for annual reselection. It cannot infer charge, line losses or compressor performance from pipe length.
* Set `service_side` to 1 or −1 along local X. The hood, gas and liquid connections and sloping drain use the face toward local negative Y. Measure offsets along X from the centre. Include this condenser in the outdoor sound power data when screening exterior exposure. The facade retry can translate a paired intake only while keeping its normal and its mounting depth relative to the hood. The final fit includes all systems.
* Check the intake pairing table, the M-401 openings, the service drawings from M-501 onwards and the selected intake coil on M-901. The delivery lists `missing_intake_dx` separately from missing local plant. A room with only an air break retains its incomplete split finding. The independent review expects both refrigerant lines at the same designated outdoor unit and a third, directional gravity branch to its own air break. Check actual support geometry, electrical provision, discharge consent, ratings, site air paths and commissioning separately.
* On a congested narrow floor the author can move the register to the right of the plan and try a larger drawing scale. It checks the same clearances at the plotted size, including leaders. Inspect the plotted sheets after reopening.

#### Replace a limiting outdoor unit after annual simulation

For an interchangeable product set add `reselection` inside each eligible local `plant` group. This example assumes an initial unit rated at 2,600 W for both modes. State the outdoor sound power for each option in `exterior.powers_dba.outdoor`. All values here are hypothetical.

```json
{
  "reselection": {
    "source": "Study net outputs after piping effects across the permitted lengths and design conditions. Confirm matched product data.",
    "basis": "assumption",
    "same_installation": true,
    "net_at_runs": true,
    "allowance_h": 0,
    "options": [
      {"selection": "Study DX-2700", "cooling_w": 2600, "heating_w": 2700},
      {"selection": "Study DX-2800", "cooling_w": 2600, "heating_w": 2800}
    ]
  }
}
```

* Confirm common cabinet, indoor compatibility, COP, connections, line constraints, access and acoustic power before permitting a change. Give one to three increasing options in preference order. Include their assumptions or brief references. The search cannot infer manufacturer approval.
* The first design uses the first permitted pair that covers both reserved room peaks at the permitted line lengths. A pair that fails either duty is excluded before routing. If no pair qualifies, review the cooling and heating requirements and the equipment data. For a load change, only released rooms can restart this search. Compare the product and basis in `initial-design.json` with the approved options in `layout.json`.
* After choosing seasonal controls and intake coils, the author compares the occupied local supply limitation with `allowance_h` on each envelope. This is simulated time away from the requested coil leaving temperature. Zone setpoint unmet time is a separate quantity. A saturated annual peak with available indoor capacity permits a trial. It cannot alone establish causation.
* Keep the first design, rebuild only from the permitted inputs and simulate the complete system at unchanged controls. Each step must improve the affected room's worst supply limitation. Stop on new thermal failures, increased occupied supply limitation or increased zone unmet time in either case, including protected rooms. A protected product stays fixed. A failed search leaves diagnostics in `capacity-hold.json` under the issue directory. Inspect `initial-design.json` and the earlier issue to recover.
* Check `annual.outdoor_changes` in the receipt and `capacity_trials` in `annual.json`. The M-500 series identifies the outdoor product and its net thermal ratings. The performance tables also show paired capacities, limited minutes, room unmet hours and room HVAC electricity at each step. Available paired power is capped by the indoor and outdoor limits. Review peak electrical demand, noise, operating conditions and commissioning separately.

### Plan a cooling test and review simultaneous readings

The room layout issue includes `air-test.json` and the station schedules in the performance PDF. The JSON keeps the native IDs, circuit ports, terminal and weather locations, flow targets, fan pressure rise and room sample points. Values in the traverse are blank. A missing 12-point set requires a site plan. Verify access, obstructions, test planes and representative locations before sampling. Reissue the map after any change, even if the marks look the same.

Use `bsa_check_routed_measurements` with the issued folder, its separately retained `receipt_sha256` and a fresh `out`. Omit `record` and `mapping` to generate the channel map. For an earlier room layout without a field plan, the reader can reconstruct it from the authenticated issue. Keep each log, map and review separate from the issued files.

```powershell
bsa coordination check-routed-measurements First --receipt-sha256 $receipt --out Stations
bsa coordination check-routed-measurements First --receipt-sha256 $receipt --record Cooling.csv --mapping CleanMap.json --out CoolingCheck
```

Complete a copy of `channel-map.json`. Keep the two fingerprints, target names and station IDs. Map the CSV column names and units. Include the ISO timestamp column, sampling interval and tolerance in seconds, instrument IDs, calibration due date, test conditions confirmation, source and evidence type (`instrument_export` or `synthetic`). Use a single test day. Use separate logs for `filter_state` values `clean` and `loaded` at their respective design reset speeds. Measure total pressure rise, including the velocity pressure difference where applicable. A single static pressure is insufficient.

The project screen compares simultaneous terminal and hood flows, end sums against unit readings, both sides of series fans and each room's supply against combined return and extract. Flow and balance tolerances are 10% of target. The total pressure rise tolerance of 5 Pa is a study choice. The cooling traverse reuses the split system project screen at four plan locations and 0.1, 0.6 and 1.1 m above finished floor. It applies the stored draft temperature and air speed criteria at each timestamp. Read `review.json` for the worst times and stations, missing channels and pending evidence. A missing reading is never zero. A synthetic run can detect failures but cannot close a field hold. With a log the CLI exits 2 for pending or failed checks. No screen authorises construction or automatic alteration of an installed system.

### Re-select the room system after a load change

For a changed use or internal gain, first establish the revised room load and recirculation requirement. Retain the first issue and receipt. Use a `bsa.routed-load-change/1` order **only when the room's whole local arrangement can be replaced**. Provide the new absolute load inputs for each affected room. Omit all positions, equipment choices and unaffected rooms. This example adds 210 W to room B in the preceding brief.

```json
{
  "schema": "bsa.routed-load-change/1",
  "previous_sha256": "replace with the retained issue digest",
  "source": "Example temporary increase in sensible load. Re-select the whole local assembly in room B.",
  "loads": {"B": {"sensible_w_m2": 32, "fixed_sensible_w": 242, "min_m3h": 55}}
}
```

```powershell
bsa coordination author-air-network building.ifc load.json --revise-from First --out Changed
bsa coordination reopen-hvac Changed/Air.rvt --revit $revit --runner $runner --autocad $autocad --out ChangedCheck --dwg Changed/M-101/Drawing.dwg --dwg Changed/M-601/Drawing.dwg
python "$checkout/benchmarks/independent-hvac/check_routed_change.py" building.ifc load.json First FirstCheck Changed ChangedCheck
```

Use the actual set of DWGs for each capture. An added branch can require more register sheets. With MCP, pass the order as `design` and the previous directory as `revise_from` to `bsa_author_air_network`.

The author reuses the original survey identities, ceiling limits, product options and pressure criteria. It may replace a prior terminal arrangement in the named rooms. It checks protected circuits and their displayed duties after reopening. A pinned item, unavailable capacity, failed layout or difference on an unaffected system stops issue. Examine `hold.json` and any `layout-hold.json`. To withdraw a change, send a new order against the latest successful receipt with the original load values. Keep all earlier directories intact.

Inspect `revision.json` for the prior capacity shortfall at the new design load, unit and terminal flow limits, updated air paths and device positions. The report compares selections, flows, straight lengths, fittings and calculated losses. This shortfall compares the prior envelope with the revised duty. Revisit product performance, ventilation, humidity, acoustic and annual conditions separately.

#### Keep existing services through a revised room

For the [simulated delivery](#deliver-a-simulated-layout) use the same room load order and both retained digests. To change occupancy, copy just the affected load entries from the first brief and change `people` to the new absolute count. The approved list of possible transit rooms, clear heights, unit data, pipe options and terminal criteria stay in the original brief. Recheck the basis for any change of use.

If other rooms already route services through a revised room, the layout search reserves the actual pipe strips, including the greater of the insulated section and connection envelope. It protects the receivers and access bays. Runs outside the scope of the order keep their selected horizontal lengths during the whole-floor search. This matters where a shorter local trial would move another room's equipment or increase exposure at an intake.

For one or two supply and return pairs, the first trials keep the cabinet plan centre and any existing ventilation hood positions. The two-pair option can connect opposite outlets directly to the two ends of a tee. Check the cabinet orientation and connection faces even when the movement reads zero. If the anchored local search fails, BSA can try another layout in the released room with the reservations still present. A subsequent whole-floor failure can still stop issue. A larger assembly uses the ordinary layout search. This search does not enumerate every possible route.

Inspect `room_layout.retained_service_runs` and the affected room's `retention` in `plan.json`. Compare the report table *Retained services in revised rooms* with the model, schedules and sections. The independent package check measures the protected runs in both captures and checks each reported direct tee against physical neighbours, connector normals, spool axes and duties. In `annual_change`, changes are revised minus previous under each envelope assumption. Read the two comfort counts separately. The system peak comes from coincident hourly totals. Check for newly failed protected rooms even when total electricity falls. Existing missing ventilation, plant and drainage stay on the review list until resolved.

#### Compare annual impacts and verify a reversal

For a load order with annual simulation, the first comparison uses the prior issued annual ledger and the newly sized system after control and capacity selection. A new thermal failure in a protected room or a new gap in outdoor air, plant or wet-coil drainage stops the job before drawing. Inspect `impact-hold.json` in the working issue for the previous digest, both boundary cases, changes and affected rooms or equipment. Earlier gaps remain review items. Missing reference data, a different weather record, changed control targets outside the order or an incompatible simulation also stop comparison. Existing operating limits and failed tests in the affected rooms remain visible in the annual checks.

After native replay, read *Effect of the room load order* in `Performance.pdf` and `annual_change` in `revision.json`. Positive changes in kWh, kW and unmet hours are increases. Positive comfort hour counts indicate more compliant occupied hours. Review protected and released rooms under both exposure assumptions. Keep the two assumed air speeds separate. The control trial tables later in the report use **the first trial of this same issue** as their reference. They answer a different question.

To test a complete reversal, copy the original absolute load entries of the changed rooms into a second load order, `undo.json`. Use `$second.receipt_sha256` for its `previous_sha256` and supply a new source note. To compare all three sealed issues, use the independent review environment with PyMuPDF, the three original captures and the retained manifest digests.

```powershell
$restored = bsa coordination deliver-hvac building.ifc undo.json --weather study.epw --out Restored --revise-from Revised --previous-sha256 $second.manifest_sha256 | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $restored.status -ne 'delivered_for_review') { throw 'Check Restored-work' }
$restored | ConvertTo-Json -Depth 40 | Set-Content -Encoding utf8 restored-receipt.json
python "$checkout/benchmarks/independent-hvac/check_routed_package.py" building.ifc layout.json study.epw First First-work/check $first.manifest_sha256 --order change.json --changed Revised --last-capture Revised-work/check --last-token $second.manifest_sha256 --reversal undo.json --restored Restored --restored-capture Restored-work/check --restored-token $restored.manifest_sha256
```

This optional restoration test is deliberately strict. Both orders need independent verification. The final design inputs except the accumulated source notes, physical system, displayed schedule values, issued annual inputs and outputs and rendered drawing pages must reproduce the first issue. New host IDs are expected. An alternative design can be feasible and still fail exact restoration. The reports retain their own histories. Keep the first accepted package available throughout.

## Prepare the design

Obtain the original IFC digest, floor identifiers, storey names and room GUIDs with [survey-ifc-air](IFC_ROOM_AIR.md). Keep the IFC unchanged. Use the survey coordinate system in metres with X east, Y north and Z up. Use the project brief or calculated demand and keep its provenance in `source`. Put the object below in the project, replacing the example data. The example shows the field structure only. A real source needs matching room positions, sizes, system duties and pressure limits. The small example recirculates air and provides no outdoor air.

```json
{
  "schema": "bsa.routed-air/1",
  "ifc_sha256": "replace with original digest",
  "source": "Illustrative coordination assumptions. Replace with the project basis.",
  "rooms": {"Room1": {"guid": "replace with space GUID", "use": "Office"}},
  "clearance": {"free_m": 2.1, "clearance_m": 0.02, "opening_margin_m": 0.035, "opening_head_m": 0.05},
  "limits": {
    "rho": 1.2, "kinematic_viscosity": 0.0000151, "roughness_mm": 0.09,
    "sizes_mm": [125, 160, 200], "max_velocity_ms": 5, "max_pa_m": 1.2
  },
  "nodes": {
    "Unit": {"kind": "AHU", "xyz": [4,4,2.6], "size": [0.8,0.8,0.4], "floor": "F123", "selection": "Study envelope"},
    "East": {"kind": "terminal", "xyz": [7,4,2.6], "size": [0.4,0.4,0.4], "floor": "F123", "selection": "Supply", "room": "Room1", "duty_m3h": 170, "loss_pa": 8, "label": [6.5,4.8,2.6]},
    "West": {"kind": "terminal", "xyz": [1,4,2.6], "size": [0.4,0.4,0.4], "floor": "F123", "selection": "Return", "room": "Room1", "duty_m3h": 170, "loss_pa": 5, "label": [0.5,4.8,2.6]}
  },
  "circuits": {
    "Deliver": {"unit": "Unit", "system": "S", "fixed_pa": 0, "available_pa": 22, "ducts": {"DA": {"a": "Unit", "b": "East", "k": 0.35}}},
    "Collect": {"unit": "Unit", "system": "E", "fixed_pa": 0, "available_pa": 18, "ducts": {"DB": {"a": "West", "b": "Unit", "k": 0.4}}}
  }
}
```

* `rooms` maps local room keys to selected IfcSpace GUIDs and the design use. Use complete simple outlines and a common base elevation on each storey. Short, unique source numbers are printed on both drawing types and used on Revit rooms. The key map is in `plan.json`. Check all unresolved source items, the other rooms and any ancillary ventilation separately.
* Mark each unit, joint, heater, terminal, hood and duct uniquely. Use short ASCII marks. Device `xyz` is the envelope centre. The three `size` values are local dimensions. Optional `angle` is a rotation in radians about the vertical axis. Supply `selection` for every component. Supply `room` and a proposed Revit note position `label` for each terminal. For a change, revise the actual source positions, effective cabinet sizes, available diameters, fan allowances and affected end duties. Account for transfer or other air paths separately.
* Each circuit contains a single tree rooted at one `AHU`. Use `S` for supply, `E` for return, `X` for separate extract, `OA` for intake and `EA` for discharge. The first three end at a `terminal`, the last two at a `hood`. Intermediate roles are `joint` and `heater`. Specify `duty_m3h` and `loss_pa` at each terminal and hood. One tree per unit and service is supported. Sum inlet and outlet quantities at each unit. The author checks the tree in the physical direction of flow from `a` to `b`. Choose compatible airstreams and check mixing and room balance independently.
* Provide a straight duct between neighbouring elements. The author derives centre ports on facing surfaces. For eccentric connections specify both `start` and `end` in survey metres. Use level or vertical spools normal to the faces. Allow space for the modelled collars. Put a joint at every bend and branch. These are editable coordination fittings with defined connectors and envelopes. Confirm detailed fitting geometry and installed resistance separately.
* Each `k` is the local loss coefficient on that run. `rho` is in kg/m³ and viscosity in m²/s. Per-run `sizes_mm` overrides the general list, e.g. a single fixed neck. Supply a consistent `fixed_pa` and `available_pa` for each tree. Split the pressure basis explicitly where the same fan serves several trees. Include applicable loaded losses and reserves. Pressure budget checks alone do not establish fan capacity. Balancing coefficients need actual device data.

### Protect fan pressure and recover a blocked diameter

Set an optional `reserve_pa` on each circuit. With `available_pa` of 52 and an explicit project reserve of 6 Pa, every path including fixed and terminal losses must fit within 46 Pa. Do not include the same 6 Pa in `fixed_pa`. A missing reserve defaults to zero. Specify the source of the budget and reserve in the design basis.

If a selected diameter blocks an opening or clashes with another run, the author tries smaller permitted sections at the conflict and can increase other sections to recover pressure. It checks the resulting network against the original geometry and duties. The search orders alternatives by straight duct surface and stops with a hold if the bounded search is exhausted. It cannot move a wall, change a fan curve or add a new route.

In `plan.json`, `section_recovery` records rejected sections, obstacle marks, changed diameters and surface area. When a reserve is specified, `no_reserve_comparison` repeats the calculation on the same project without the protected margin and records the reference pressure and area or explains why it was unavailable. Surface area excludes fittings and insulation. This comparison alone cannot establish installed cost or energy use.

### Coordinate a duct normal to a rotated wall

Use a level duct across the full wall thickness, normal to the surveyed faces. Both ends must extend more than 20 mm clear of the host. The proposed square side is the duct diameter plus twice `opening_margin_m`. The author retains at least 10 mm of solid material at both jambs, sill and head for geometric checks. A larger `opening_head_m` governs. These are modelling limits. Obtain the project requirements for the structure, sleeve, fire protection, insulation, weather seal and access separately. The IFC stays unchanged.

Check the H-PASS outlines in M-101 onwards against the new M-401 series. Each section reference applies on its own detail sheet. Use the duct and survey wall IDs, centre coordinates and depth in the register. The report compares the proposed opening size with dimensions from the reopened RVT. Look for `approval` set to `required` in the level's `air_openings`.

For example, to replay one floor with four openings, two duct schedules and one fan schedule, include all five sheets in order. Replace the filenames with those from your actual issue.

```powershell
bsa coordination reopen-hvac First/Air.rvt --revit $revit --runner $runner --autocad $autocad --out Fresh --dwg First/M-101/Drawing.dwg --dwg First/M-401/Drawing.dwg --dwg First/M-601/Drawing.dwg --dwg First/M-602/Drawing.dwg --dwg First/M-701/Drawing.dwg
python "$checkout/benchmarks/independent-hvac/check_routed_air.py" building.ifc circuits.json First Fresh
```

Inspect the actual plots. The independent check reconstructs crossings at convex prismatic IFC walls and checks the reopened solids, native dimensions, opening register and report. Resolve unsupported shapes or missing wall evidence before proceeding.

### Keep an unverified soffit edge clear

If an IFC wall section has no room register and the lowest structural soffit stops just short of the room wall, check `enclosure_review` in survey.json. A `vertical.soffit_edge` entry records one uncovered rectangular strip in unrotated IFC metres. The room stays under review. Keep the original room area. Resolve the junction before relying on enclosure, fire or thermal performance.

For an air coordination study only, the room entry may explicitly reserve the strip. Use the survey reference and actual project basis.

```json
{"cell":"F28-P004","use":"Coordination","basis":"Example only. Verify room use and slab edge on site.","soffit":"reserve_edge"}
```

The missing strip must touch the perimeter along its length and fit entirely inside the project setback. The author then adds the specified clearance **beyond** the strip. A 1 mm gap and a 20 mm clearance reserve 21 mm along a straight wall. A partial floor, interior hole, multiple soffits, intervening structure, additional ceiling, unresolved vertical geometry or larger gap prevents this use. A cell with a reserved soffit edge cannot host the indoor pipe crossing. Direct routes in other rooms must clear this reserve in design and after reopen. A normal cell without the option still needs full floor and soffit evidence.

Inspect SE- solids in Revit, H-EDGE on the plan, `soffit_edges` in the reopening evidence and the gap table in the report. Distances are measured in plan from the uncovered strip to the nearest modelled service or access zone at overlapping elevations. No allowance for unmodelled supports or installation deviations is implied. Use the same [native replay](#replay-the-native-files) to recover the strip independently from the IFC and the new Revit room boundaries.

### Reserve overhead space in a room

For a selected [ceiling-limited section](IFC_ROOM_AIR.md), BSA automatically excludes the interval from the surveyed ceiling surface up to the soffit. See `room_cells` in plan.json for the IFC source and `ceiling_reserves` for the actual clearance by room. The depth in M-801 and the report describes this exclusion. Verify the real ceiling construction, hangers, insulation and maintenance space separately. Revit stores the exclusion as a coordination solid.

A change may increase that depth while preserving the soffit. Use the original survey elevation and full precision from plan.json. For example, to reserve an extra 150 mm, add 0.150 to the previous depth in metres. A different soffit or relaxation of the source limit stops the issue. The [independent replay](#replay-the-native-files) checks the surface against the original IFC, the room outline and the reopened solid, schedule and report.

#### Lower a released system if a new restriction conflicts

Equipment stays fixed by default. For a [linked change](#change-a-terminal), add `max_drop_m` only for units whose installation allows the stated downward travel. Use a fresh output directory. The following illustrative order releases the whole recirculation assembly on one unit by up to 50 mm.

```json
{
  "schema": "bsa.routed-air-change/1",
  "previous_sha256": "replace with the previous receipt hash",
  "source": "Example ceiling revision with permission to lower Unit",
  "preserve_room_balance": true,
  "terminals": {},
  "ceiling_reserves": {
    "Room1": {
      "basis": "brief",
      "source": "Example overhead service reservation",
      "soffit_m": 3.20,
      "depth_m": 0.415
    }
  },
  "max_drop_m": {"Unit": 0.050}
}
```

Use `bsa_author_air_network` with `revise_from` or the matching CLI. Each eligible unit needs independent horizontal supply and return trees. The calculation sizes the new duties, finds the smallest whole-millimetre drop that clears the changed restrictions at those sizes and moves the connected devices, notes and connection faces together in the new design.json. A clear circuit stays put. Circuits with a protected joint, a requested position, a pinned item, pipe services, a riser or outside connections require separate resolution. The full design must still pass hydraulic, collision, free height and native checks. A failure leaves the preceding issue intact.

Read `lowering` in revision.json for each governing mark, gap before movement, travel allowance and achieved gap. The ceiling schedule uses the full design envelope. The report separately compares it with heights from the reopened model. The reader checks the planar family solids including collars and measures straight round ducts from their axis and diameter. These values exclude unmodelled insulation, hangers and installation tolerances. Check actual access, mounting, acoustic and product limits before accepting a change.

```powershell
bsa coordination author-air-network building.ifc overhead.json --revise-from First --out Lowered
bsa coordination reopen-hvac Lowered/Air.rvt --revit $revit --runner $runner --autocad $autocad --out LoweredCheck --dwg Lowered/M-101/Drawing.dwg --dwg Lowered/M-601/Drawing.dwg --dwg Lowered/M-801/Drawing.dwg
python "$checkout/benchmarks/independent-hvac/check_routed_change.py" building.ifc overhead.json First FirstCheck Lowered LoweredCheck
```

Use all issued DWGs in each capture. The last command requires the independent capture of the earlier issue as well.

Add `ceiling_reserves` to the routed design or [linked order](#change-a-terminal). Use the design room key. The following example sets aside 150 mm below an assumed horizontal soffit at survey elevation +5.700 m. The lower limit for the exclusion is +5.550 m. With a project clearance of 20 mm the top of the air service must stay at or below +5.530 m.

```json
{
  "ceiling_reserves": {
    "Room1": {
      "basis": "assumption",
      "source": "Example only. Confirm the soffit and service allowance.",
      "soffit_m": 5.7,
      "depth_m": 0.15
    }
  }
}
```

State the basis as `brief`, `survey` or `assumption` with a source reference. Use the same survey datum as the model. Each reserve covers one whole selected room. Supply one horizontal plane within the modelled room height and a positive depth of at least 3 mm for the native solid. Keep the required occupied height below it. For a ceiling-only instruction set `terminals` to `{}`. An order can add or replace a reserve. Unmentioned rooms keep their limits.

The design checks air devices and round ducts including trunks crossing the room. If a duct interferes, BSA can change permitted sections on the pressure paths and check the affected circuits again. A fixed equipment clash, insufficient headroom or an infeasible pressure budget stops the issue. Review hanger, maintenance and insulation allowances separately. Sloped or stepped soffits need their own survey and coordination.

Find the proposed exclusion under `CZ-` and the room key in Revit. It is a generic coordination solid. It represents space kept clear for other work. The separate readback checks the mark, volume and both face outlines and elevations. Compare the check in `native_review.ceiling_reserves`, the M-801 schedule, `Air performance.pdf` and, after a change, `ceiling_changes` in `revision.json`. The independent replay checks the measured room against the solid, the duct axes and diameters, device locations and design case sizes.

## Size ducts and select a controlled fan together

For one variable-speed fan on the supply and return of the two-port example above, add this top-level field to the same design. The values are fictitious software test data. Replace them with the project control basis and compatible fan curves. The cabinet, wheel envelope, ports and maintenance space must suit every allowed option.

```json
{
  "fans": {
    "Fan01": {
      "circuits": ["Collect", "Deliver"],
      "basis": "assumption", "source": "Example only. One controlled recirculation fan.",
      "pressure_basis": "path_total_pa", "rho": 1.2,
      "control": "variable_speed_constant_volume", "added_filter_pa": 5,
      "options": {
        "A": {
          "basis": "assumption", "source": "Fictitious curve for software testing",
          "curve": [[0,55],[0.06,35],[0.1,0]], "efficiency": 0.48,
          "minimum_speed_ratio": 0.3, "input_limit_w": 9
        }
      }
    }
  }
}
```

Assign every circuit once. A fan can serve a single tree or the equal-volume inlet and outlet of one two-port unit. For multiple independent fans around a mixing plenum, define a group per fan and justify the common pressure boundary. A fan spanning a mixing junction needs a separate analysis. Use the same density as the duct calculation and total pressure at the stated boundary. Do not use a static pressure curve without resolving the pressure basis.

* Give full-speed fan points in **m³/s and Pa** in order of increasing volume, with pressure constant or decreasing. Include the clean filter, casing and coil losses exactly once in the design. The extra filter loss is applied once per group at design flow. The clean and loaded controller points use ideal similarity with speed between the stated minimum and full speed. Pressure curves stay inside their tabulated interval. The overall electrical efficiency is held constant.
* The clean loss of each tree must fit its own allowance after its reserve. The combined fan must deliver the sum of clean losses, filter increment and all protected reserves within both curve and electrical limits. For each option the solver minimises additional straight surface on the available pressure frontiers. It compares feasible options by loaded input, clean input, added surface and option name. Review rejected options in `plan.json`. The method excludes dominated pressure and surface combinations. A hold can require a different control range, section or route.
* A terminal can provide a `loss_curve` such as `{"basis":"assumption","source":"Example only","points":[[150,6],[170,8],[190,10]]}`. Use **m³/h and Pa** for terminals. Enter the interpolated `loss_pa` at the starting duty. A change updates it for both instructed and automatically balanced terminals. Without a curve, `loss_pa` stays a design allowance. Check fixed equipment losses after every duty change.
* Review each selected option and both speeds on the reopened Revit equipment, fan schedule M-701 onwards and performance report. The independent replay below also solves each curve segment analytically from the reopened distribution and compares the three records. Verify control stability, motor limits, acoustic performance, branch balancing and measured volumes separately. A computed constant volume cannot establish actual airflow with a dirty filter.

### Check branch flow under filter loading

With `fans` present, both the initial and revised issues run a steady calculation after the last geometry and sizing change. Read the two filter tables in `Air performance.pdf` alongside M-701. The Revit schedule continues to show the intended controlled duties. The no-reset case is a sensitivity test.

1. Check the clean point and the predicted speed reset against every path, the selected fan curve and the power limit. A pressure or flow discrepancy stops the issue.
2. Hold the clean speed and balancing resistances fixed. The calculation solves for the new volume at each end, including weather openings. Every shared duct carries the sum of its downstream flows. Friction is recalculated at that volume. The filter increment, common loss, terminal allowances without curves and balancing losses scale with the square of their own flow ratios. Tabulated end losses use interpolation. Input power assumes constant overall efficiency.
3. Inspect `filter_response` in `plan.json` for the three states, pressure residuals, limiting end and retained fraction. The receipt lists the minimum fraction and input limit flag per fan. A missing intersection or a curve that cannot support lower flows leaves the sensitivity pending. Never infer a passing result from the reset column alone. See `filter_changes` in `revision.json` for branch effects, including changes at terminals whose design duty was retained.
4. The two trees of a series fan must pass equal total flow. Separate fans use fixed boundary pressures. Their individual tests cannot predict simultaneous room or mixed plenum pressures. Review the actual fan controls and damper settings and measure all connected branches together. The independent replay uses the reopened lengths and bores to check pressure equilibrium and the report tables on turbulent runs.

## Optional outdoor equipment and condensate

Use the same command or MCP tool. Add a top-level `services` mapping keyed by the air handler mark. Each entry can contain `dx`, `drain` or both. The following fragment assumes an **external** air handler centred at `[-2.55, 4.50, 4.7875]` with an unrotated `[2.50, 4.10, 1.90]` m casing. It illustrates a separate test condition. Replace the geometry, study assumptions, operating point and limits with project evidence.

```json
{
  "services": {
    "Unit": {
      "dx": {
        "basis": "assumption", "source": "Development example only. Verify with the selected equipment.",
        "target": "ODU-01", "selection": "Outdoor equipment envelope",
        "size": [0.55, 1.10, 1.20], "access_m": 0.35, "runs_m": [0.30, 2.40, 3.00],
        "minimum_m": 2.0, "maximum_m": 5.0,
        "L": {"mark": "CU-1", "tap_m": [-3.8, 4.31, 4.8], "nominal_mm": 9.52, "bore_mm": 7.92, "od_mm": 9.52, "insulation_mm": 10},
        "G": {"mark": "VP-1", "tap_m": [-3.8, 4.58, 4.8], "nominal_mm": 15.88, "bore_mm": 14.28, "od_mm": 15.88, "insulation_mm": 15}
      },
      "drain": {
        "basis": "assumption", "source": "Development example only. Verify cooling, water properties, trap and site disposal.",
        "target": "AB-01", "selection": "Proposed air break",
        "size": [0.16, 0.16, 0.20], "access_m": 0.20, "runs_m": [0.12, 1.25],
        "boundary": "trapped_outlet_to_proposed_air_break", "grade": 0.02,
        "manning_n": 0.011, "density_kg_m3": 1000, "latent_j_kg": 2450000, "cooling_kw_th": 12,
        "C": {"mark": "Waste-1", "tap_m": [-3.8, 5.7, 4.12], "nominal_mm": 25, "bore_mm": 24, "od_mm": 32, "insulation_mm": 6},
        "coil": {"stream": "all_supply", "dry_air_kg_m3": 1.18, "entering_kg_kg": 0.012, "leaving_kg_kg": 0.008}
      }
    }
  }
}
```

* Use `basis` of `brief` or `assumption` and a traceable `source` for each group. Specify the actual horizontal run choices in metres and the **survey coordinates** of the taps on one of the vertical casing faces. The target shares the unit's orientation. Its receiving face centres on the arriving pipe or on the midpoint of the two connections. This scope supports straight, level refrigerant pairs to the same unit and straight falling drains to a separate receiving point. It excludes bends, branches, wall penetrations, lift and downstream waste.
* BSA tests shorter runs first, checks both lines against the declared length interval, reserves the larger of the collar and insulated diameter, and checks equipment access in plan against other services and surveyed objects. It can revisit earlier choices when a later connection cannot fit. Check `service_design.attempts` for the tried lengths and rejected options. A search limit produces a hold. Confirm exterior status, bearing capacity, intake and discharge, product-specific clearances, acoustic receptors and installation details separately.
* The drain screen uses a fractional grade, the project's liquid density and heat of vaporisation, and half-full gravity capacity at the actual bore. It bounds condensate by assigning all stated cooling kW to latent cooling. If the entire supply crosses a dehumidifying coil, optional `coil` inputs give a second estimate from dry-air density at the stated volume, air volume per hour and the humidity ratio drop per kg of dry air. These are calculated duties. No field flow or equipment rating is inferred. A latent load exceeding the stated cooling duty blocks issue. A smaller load still requires sensible capacity verification.
* M-501 onward show each plant connection in survey coordinates, horizontal dimensions, section, sloping length, fall, access and sizing basis. The Revit pipe schedule carries service, dimensions and a duty note. A linked outlet edit recalculates the coil estimate and checks the existing pipe layout. Reissue from a complete design if the change also needs a different plant arrangement. Retain and review the earlier issue.

## Read the issue

The author derives duty from the leaves, selects sizes against velocity, friction and face limits and compares the losses on every path. Where needed it increases sizes to minimise added straight surface. The final network is checked again for clashes, new through-wall openings and clear height. Displaced and sloping runs, complex host geometry and oblique wall crossings require separate resolution. Approval of penetrations, slab and shaft coordination, access, insulation, supports and fire review remain open.

`design.json` retains the source values. `plan.json` records the derived service graph, selected geometry, opening requests, pressure changes and original IFC holds. `Air.rvt` is independently reopened. Check `NativeReview/check.json`, `physical-paths.json`, the editable Revit views and the itemized schedules. M-101 onwards show the floors. M-601 onwards give the reopened straight run quantities and circuit pressure calculations. Inspect every AutoCAD plot, room, dimension, arrow and label. A failed operation leaves diagnostics in its destination and no successful `routed-issue.json`. Reissue in a fresh directory after changing the authoritative source.

The automatic aligned dimensions include oblique straight runs. Each plan's `dimensioned_ducts_mm` in `routed-issue.json` gives the length by duct mark. The author checks native dimension scale, unmodified dimension text, length and both extension points against a single level run's reopened ports. A drawing with a correct number on a displaced pair of extension lines fails this check. Labels include the room and branch where space permits. Use the register for the full list. Review the plotted dimension placement and completeness separately. A failure during plotting or change comparison keeps the native model in `host/Unissued.rvt`.

The author splits shared room edges at junctions and issues each common segment once. It preserves the surveyed room outlines, checks the reopened lines after splitting and rejects overlapping interiors. Resolve ambiguous or very short geometry in the project source.

`Air performance.pdf` gives the model hash, calculated design-point losses, balancing duties and material trade-offs. It includes external services and previous-issue comparisons where applicable. The author reads the printed tables back and records the PDF hash and page count in `routed-issue.json`. Keep this file and the original report for subsequent changes. The pressure table in M-601 starts from the smallest permitted hydraulic sizes for the selected layout. The report reference instead uses a complete sizing run without the protected margin.

### Trace each air circuit and gravity connection

Both `bsa_author_air_network` and the routed branch of `bsa_deliver_hvac` issue schematics starting at M-201. Follow the arrow on each marked duct for airflow. Read the diameter and volume below it. Match the marks to the straight runs from M-601 onward and to the editable Revit elements. A repeated fitting between panels connects the same tree. Each circuit has one selected index endpoint. The path pressure gives the calculated loss. Trim indicates the additional balancing resistance required. Verify available pressure, damper authority and terminal measurements separately.

M-301 onward show direct gravity lines through identified wall openings. Follow the centreline from the indoor unit to the proposed air break. The aligned dimension measures the sloping distance between reopened ports. Use the horizontal run and fall in the table to check gradient. Review the wall cut, clearance below the unit and insulation against the floor plan, M-401 register and matching service detail from M-501 onward. The section covers the local service band only. Survey structure and downstream disposal before agreeing a penetration or trap.

The independent package check compares the reopened diagrams to physical routes and checks the drain axes, levels, schedule and unmodified dimensions. A missing continuation, reversed arrow, altered pressure or detached dimension requires investigation. Keep the plots for visual review.

### Replay the native files

Use `bsa_reopen_hvac` with the issued model and **all** DWGs, or run the following from a source checkout. Use a fresh output path and supply the paths to the licensed hosts and runner. Adjust the sheet list to the issue. The last command runs a separate read-only checker on the observed native data. It checks the selected circuits under turbulent flow. It does not grant blind comparison credit.

```powershell
bsa coordination reopen-hvac First/Air.rvt --revit $revit --runner $runner --autocad $autocad --out Check --dwg First/M-101/Drawing.dwg --dwg First/M-501/Drawing.dwg --dwg First/M-601/Drawing.dwg
python "$checkout/benchmarks/independent-hvac/check_routed_air.py" building.ifc circuits.json First Check
```

For a linked revision use its preserved full `design.json` as the checker input. Review the plotted PDFs at drawing scale alongside the report and reopen evidence.

This coordination package is for review. Building coverage, product performance, refrigeration and drainage approval, annual energy, comfort and field performance require further evidence. The [full HVAC delivery](SHARED_AIR.md) and independent acceptance gates still apply.

## Change a terminal

Save a change order in the project. Replace the sample hash, reason, mark, duty and survey coordinates with the actual instruction. Keep the original model and the entire previous issue. Use a baseline issued with a separate `receipt_sha256` and a byte-preserved `design.json`.

```json
{
  "schema": "bsa.routed-air-change/1",
  "previous_sha256": "digest returned when First was issued",
  "source": "Coordination example only. Increase East and move it along its run.",
  "preserve_room_balance": true,
  "terminals": {"East": {"xyz": [7.12,4,2.6], "duty_m3h": 190}}
}
```

```powershell
bsa coordination author-air-network building.ifc change.json --revise-from First --out Revised
```

In MCP use `bsa_author_air_network(model="building.ifc", design="change.json", revise_from="First", out="Revised")`. A terminal can change position, duty or both. Its note and any explicit branch end move with it. BSA preserves the existing supply minus return at each room and unit. Changing extract duties, transfer arrangements or the outdoor air ratio requires the full design.

For a room with several return terminals on the same unit, list any protected duties by mark in `"fixed_returns": ["RA3"]`. A position-only instruction can move a protected return. Keep its duty out of the order. An explicit revised return duty is also held at the requested value. BSA shares the remaining change in proportion to the other returns' prior duties, using the same air density. When one reaches the first or last volume on its `loss_curve`, the other adjustable returns take the remainder. With compatible inputs the algorithm apportions tenths of a cubic metre per hour for the printed totals. Review the unrounded values when source precision or limits prevent this.

For example, two returns at 192 and 240 m³/h balance a supply of 432 m³/h. A new supply of 540 m³/h would give 240 and 300 m³/h at the prior shares. If the second curve stops at 270 m³/h and the first covers 270 m³/h, the new schedule gives 270 to each. This is a design allocation. The supported pressure table interval alone cannot establish a product's approved range. A missing curve is recorded as unverified. Confirm limits, noise and the installed balance. Infeasible changes are held before publication. Review `automatic_returns` in the linked receipt and the return allocation table in `Air performance.pdf`.

For a lateral move the author can slide connected fittings and resize the adjoining runs. The original connection faces, straight axes, riser positions, equipment and other terminal locations stay fixed relative to their constraints. For example, a branch moving along a straight main can shift its tee, lengthening one adjacent run and shortening the other. Specify `"fixed_joints": ["T1", "T2"]` in the change order to protect particular fitting locations. Use actual joint marks. Conflicting moves, a reversed connection, a tilt or incompatible geometry stop issue. A new route, a new bend or an undersized collar requires an updated circuit design.

Check `moved_joints` in `revision.json` against the travel table in the performance report. Review supports, penetrations and access. For an independent comparison, retain the original order outside the issues and reopen both deliveries in fresh folders. Run this from the project with the source checkout location in `$checkout`.

```powershell
python "$checkout/benchmarks/independent-hvac/check_routed_change.py" building.ifc change.json First Check Revised RevisedCheck
```

The comparison checks every measured connector offset and run direction, terminal coordinates and flow instructions, room balance, protected joint positions and printed joint travel. It also replays both sets of air, drawing and pressure checks.

Inspect `change.json`, the revised `design.json` and `revision.json`. The comparison records manual and automatic edits, before and after positions, native flow and display values, changed duct sections and lengths, critical paths, calculated balancing pressures and unaffected circuits. The previous issue and native evidence are checked again before the new receipt is released. A failed change leaves the original in place and records a hold in the new directory. Review the new plots and keep the new receipt digest for the next instruction.

## Use a section when the IFC has no spaces

Run the [section survey](IFC_ROOM_AIR.md#check-a-section-for-air-coordination) on the original IFC. Select a `needs_use` cell individually. For `needs_group`, include **all** cells in `coordination.select_together` and check the [paired openings](#coordinate-both-leaves-of-a-wall). Inspect the evidence against the building and task. Replace each room entry in the design with the following form, using a real cell ID from that survey and a project-specific basis for the use.

```json
{"Room1": {"cell": "F123-C001", "use": "Office", "basis": "Assumed use for a routing study. Confirm with the client."}}
```

Keep local room and equipment keys stable across issues. The author repeats the survey against the locked IFC digest, checks the installed service envelopes and uses the local keys for derived rooms. It rejects mixed cell and space identities. Inspect `room_cells`, `unselected_cells` and `source_pending` in `plan.json`. The section evidence includes the cut, wall and opening identities, the supporting planes and the stated basis. The original IFC remains unchanged. Confirm every opening, occupancy, escape route and ceiling condition independently. The routed design still requires the circuit, component and pressure data above.

### Coordinate both leaves of a wall

Use the same author and change commands. Two unfilled cuts in opposing leaves may abut separate bounded cells. Supply a use and basis for each cell. Every cell must have terminals and must balance individually. Equal and opposite air deficits in adjoining rooms cannot establish a transfer path.

Inspect `reserved_openings` in plan.json for the source GUIDs, common height and cavity. The model keeps the two cuts in separate wall solids. Proposed ducts and pipes must clear both cuts and the cavity. The author probes each leaf. The [independent replay](#replay-the-native-files) uses separately reopened wall faces. In the report compare both jamb measurements and individual heights with the IFC. Confirm infill, fire separation, access and any actual air path separately.

On the floor plan an outlined X marks the reserved area. Where the local caption cannot fit, a leader points to the terminal. It may cross an architectural outline. The terminal table includes straight branch length in mm from reopened ports, including short runs with no space for dimension arrows. Above 24 terminals use the duct register. The register gives straight lengths in metres.
