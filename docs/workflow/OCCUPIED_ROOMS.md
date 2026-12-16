# Occupancy and a separate balanced ventilation system

## Check indoor mounting height and any proposed ceiling space

New split proposals and deliveries check the FDXM-F9 installation independently of the walking clearance. The [manufacturer's installer reference guide](https://www.daikin.eu/content/dam/document-library/Installer-reference-guide/ac/split/fdxm-f3/FDXM-F3.FDXM-F9_Installer%20reference%20guide_4PEN550955-1D_English.pdf#page=21) specifies 2500 mm to the unit underside, a 200 mm casing and a minimum 240 mm ceiling space on page 21. Verify the actual casing and air connection datum against the selected product. The family represents an installation envelope. The model axis comes from the reopened unit. The estimate for a centred casing and the envelope bottom are separate. A base cannot be higher than the axis within the casing or the room ceiling less the casing height in this arrangement. A negative margin at this upper bound fails the proposed installation. Otherwise the product still requires review.

Use `ifc.ceiling_study` to test a proposed overhead alternative. Supply exact material names and a reserve in metres by selected IfcSpace GlobalId. Unlisted rooms in this scenario have no additional reserve. This example uses the largest occupied space in the AccesS development study. Replace the GUID and values for another project.

```json
{
  "ceiling_study": {
    "basis": "assumption",
    "source": "Reserve the top 150 mm of the named layer over the largest occupied space. Check actual use and obstructions.",
    "air_layers": ["Air Insulation"],
    "reserved_m": {"1F8oBIUbz1LwYG6clvlyFD": 0.15}
  }
}
```

Measure from the swept solid reference frame in world metres. Require closed horizontal slabs covering the room once with a consistent layer schedule and a single candidate layer per slab. Adjacent slabs contribute only their common vertical interval. Ambiguity, holes, offsets inconsistent with the mesh or missing evidence keep the alternative unresolved. The assumed reserve reduces this interval from the top. It does not change the thermal volume or authorise installing equipment inside a material layer. Survey existing equipment, access hatches, fire stopping, drainage and structure separately.

Inspect `ceiling_screen` in the building snapshot, `indoor_height` in the plan and issue receipt, the M-0xx checks and the performance report. Match each BCF viewpoint to the actual indoor unit. Use `bsa_deliver_hvac` and `bsa_review_room_air` or the CLI. Supply fresh output names and the digest recorded separately for the prior delivery. The last command is a separate development check for downward IFC slab stacks, installed FDXM pairs and the subsequent host capture.

```text
bsa coordination survey-ifc-air model.ifc --brief revised.json --out changed-survey
bsa coordination deliver-hvac model.ifc revised.json --weather station.epw --revise-from prior --previous-sha256 PRIOR_TRANSMITTAL_SHA256 --out revised --revit REVIT --runner RUNNER --autocad ACCORECONSOLE
bsa coordination review-room-air model.ifc revised.json revised --out checked
python benchmarks/independent-hvac/check_indoor_height.py model.ifc revised revised-work/check
```

Keep the failed and revised issues separate. The review package can carry failed equipment. Its creation is never an installation approval.

## Separate sanitary exhaust with split systems

For an IFC floor with `balanced_ventilation`, keep the WC names in the explicitly excluded thermal scope and add `sanitary_exhaust` under `split`. Each compartment receives its own mechanical extract. A proposed transfer opening draws from a bordering occupied room. A duct can leave through the WC facade or cross one named transit room in a straight line. Both sides must identify the same physical partition. Known rated, load-bearing and protected partitions cannot be used. Verify that the source has complete fire, structure, acoustic, service and ownership information before accepting any opening.

The following values reproduce the AccesS development assumption. Replace the names, flow basis, restrictions, free area and pressure with sourced project data.

```json
{
  "sanitary_exhaust": {
    "source": "Study. Separate WC extracts and transfer grilles. Verify free area, pressure, acoustics and fire.",
    "basis": "assumption",
    "labels": [
      "WC 1",
      "WC 2",
      "WC 3"
    ],
    "makeup_uses": [
      "CONTROL",
      "LIVING_ROOM"
    ],
    "through_labels": [
      "Hall Ground floor",
      "Control Room West",
      "Control Room East",
      "Living Room"
    ],
    "protected_guids": [],
    "per_fixture_lps": 10,
    "per_compartment_lps": 10,
    "transfer_pa": 5,
    "transfer_ms": 1,
    "free_fraction": 0.4,
    "opening_m": 0.2,
    "centre_heights_m": [
      0.4,
      2.32
    ],
    "edge_margin_m": 0.1,
    "minimum_direct_lps": 5,
    "minimum_throw_m": 1
  }
}
```

The flow basis uses mapped toilet pans and urinals or a per-compartment fallback when none are identified. Check the IFC inventory against the architectural brief. No stair or door leakage allowance is assumed. Retain the donor intake and subtract all of its transfers from its direct exhaust. The daily fan schedule, clean pressure and efficiency apply to every branch. Include the transfer pressure once in the WC path. The annual zone model retains the total outside air, intake heat and electrical demand of the source room. It cannot establish actual transfer flow, odour control, pressure balance, WC loads or delivered comfort.

```text
bsa coordination survey-ifc-air model.ifc --brief wet.json --out scope-wet
bsa coordination design-room-air model.ifc wet.json --weather station.epw --revise-from prior --out proposal-wet.json
bsa coordination deliver-hvac model.ifc wet.json --weather station.epw --revise-from prior --previous-sha256 PRIOR_TRANSMITTAL_SHA256 --out issued-wet --revit REVIT --runner RUNNER --autocad ACCORECONSOLE
bsa coordination review-room-air model.ifc wet.json issued-wet --out checked-wet
python benchmarks/independent-hvac/check_sanitary.py issued-wet model.ifc
```

Omit both revision options for a first issue. The independent command covers the fixed IFC4 development study with no typed sanitary fixtures. It requires the separate review environment. The ventilation plans start at M-301. Match each WX terminal to its fan and discharge, check the TG free area and the IP duct opening against the internal wall elevation, then check the reopened measurements and report. A proposed transfer is a clear wall aperture with a grille duty. It has no duct connector or approved product. The Revit wall survey is a reference solid. Recheck doors, lintels and site conditions separately. A hold retains the prior issue for comparison and rollback.

## Check the effect on existing ventilation

On `--revise-from`, BSA reads the preceding verified room branches. When the first feasible result changes an installation, it samples the finer wall positions across all ventilation rooms. A branch must satisfy current fan, pressure, access, room and opening checks. The joint comparison limits spacing, section conflicts and coincident window power, including any hood travel. It keeps the first feasible sound and total length as upper bounds. It minimises same-flow edits, then total edits and changes to the outdoor cuts. Within ties it penalises normalised duct length and surface area equally, with a small preference for lower peak sound. The minimum applies to the sampled straight branches at fixed cooling installation and transfer assignment.

Review `ventilation.retention` in `revision.json` and the report page on retained openings. A matching cut means the same parent space and wall, position, depth, axis and size. The fan, weather hood and airflow direction may change. Verify each reassigned opening and its support. Keep all prior and rejected records, including the longer option if it was considered.

For the fixed development case, retain the original package, the independently issued first feasible solution from commit `3a947e06` and the revised package. Both new issues must be revisions of the same original. Run `python benchmarks/independent-hvac/check_ventilation_revision.py prior first-feasible issued-wet`. This compares native equipment coordinates, directional port paths, flows, runs and wall measurements with DWG rows and the issued report. Review the rejected option separately in the design record.

## Several matched pairs in one room

If one pair cannot carry the load or cover the space at reduced speed, allow the designer to try more outlets. Set the following fields inside `split` for a scoped IFC brief with measured windows, permitted stations and the supported fan curves. The example uses a 20 mm installation allowance. Replace this value and the operating assumption with the project conditions.

```json
{
  "all_storeys": true,
  "whole_window": true,
  "setout_tolerance_m": 0.02,
  "low_tap_reach": true,
  "low_fan_network": true,
  "parallel_service": {
    "basis": "assumption",
    "source": "Study identical units in one mixed room with synchronised cycling. Confirm controls on site.",
    "max_units_per_room": 2
  }
}
```

Use `bsa_design_room_air`, `bsa_deliver_hvac` and `bsa_review_room_air` over MCP or the [delivery commands](COORDINATION_TOOLS.md). Omit any siting seed. The limit accepts two to eight pairs and stays fixed across revisions for stable circuit numbers. The solver starts with the first count that can meet all four thermal duties. It splits the long axis into connected equal-area sectors for outlet coverage. Supply points must stay in their sectors at both set-out limits. Return paths and equipment use the actual walls. The count search prefers fewer failed speed and filter checks, then fewer units. The joint clearance and sound calculation uses retained candidates at those counts. It can exhaust these choices without ruling out a different subdivision or system.

Use `plan.json` to trace each circuit in `service_zones` to its real room. Check `floors` for count trials. Each pair has a separate native supply, return, outdoor unit, two refrigerant lines and a gravity branch to a proposed air break. Plan rows show circuit load shares. The performance report gives room totals. Read people and ventilation once per room. Control, comfort and unmet hours belong to the thermal room. The annual comparison uses an equivalent heat pump at summed flow and capacity, identical fan pressure, common COP and simultaneous cycling. Check staging, air mixing, local velocities, combined indoor noise and controls separately.

For revisions, use the preceding package with its separate manifest hash. Compare the room totals and individual circuits in `revision.json`. Retention requires unchanged equipment, both air paths and three pipe runs. A review package can include rejected changes, simulation warnings and pending site checks. Retain the previous package for rollback.

## Winter selection and preheat

The split route screens the four supported FDXM and RXM pairs when the UK selection digest matches. Each circuit must meet total, sensible and latent cooling duties and the factored heating load. The chart uses indoor entering dry bulb and outdoor wet bulb. The selection compares the heating requirement to the lower of the nominal duty and the interpolated net output. The annual heat pump model retains the nominal rating.

Supply `split.winter_duty` when a coincident wet bulb is available. Use `basis` of `project` or `assumption`, a descriptive `source` and `wet_bulb_c` no higher than `loads.cold_c`. Use the design dry bulb only as an upper bound on wet bulb when the latter is unknown. A failure at that favourable condition can force a change. A surviving pair still requires review.

The interpolation window covers indoor 20 to 25 °C and outdoor wet bulb −15 to 6 °C. The report flags missing or out-of-range data and keeps nominal selection provisional. Inspect `winter_duty.circuits` in `issue.json`, the winter output table in the report and the linked indoor and outdoor units in BCF. Confirm actual air volume, defrost and corrections for line length and lift. The reference chart assumes a 5 m line and no lift. To revise an earlier nominal issue, retain its transmittal and reissue from the same original IFC with `--revise-from`.

### Weather sensitivity

Delivery also compares straight heat loss and reference output for scheduled operating hours at outdoor dry bulb up to 6 °C. Review `winter_weather` in `issue.json`. The coldest margin, hours below the unfactored load, hours colder than the design day, hours below reserve within the design envelope, missing weather and points outside the chart have separate fields. Compare the dynamic results in the annual report. A steady loss screen cannot predict startup or room temperature.

To test a conservative alternative, specify the following object as `split.winter_duty` and pass the same project `--weather` to design and issue. The first IFC capacity screen still uses the favourable bound. The design resolves the weather condition before choosing the equipment. Reuse the original weather file for revisions.

```json
{
  "method": "minimum_coincident_epw",
  "basis": "assumption",
  "source": "Compare all hourly records at the specified winter design dry bulb, including unoccupied hours."
}
```

This study takes the minimum wet bulb among **exact** dry bulb matches. It requires a complete dew point and station pressure for every matching hour. The report shows how many matches fall inside the operating period. Keep weather assumptions separate from project design data, manufacturer corrections and site measurements.

## Follow each occupied hour through a control decision and revision

The annual total can hide a change in which hours pass. On a scheduled split study, run `deliver-hvac` with the prior folder and its receipt using `--revise-from` and `--previous-sha256`. Use the same source IFC and apply the programme change to the new brief. The review records the controls in `plan.json`, the issue comparison in `revision.json` and the hourly classifications in the relevant `annual.json` files.

* Open **Occupied hours across the revision** in the performance report. Check gains and losses separately at both air speeds. Dates are local month-day and hour ending. Hour 1 ends at 01 on 1 January. Slab and wall cases are separate sensitivities.
* Open **Occupied hours across control trials** to identify the reference and trial numbers. A fan change uses the selected thermostat. A finer water trial uses an air reference at the same time step. Stable means classifications were unchanged. Temperatures and loads can still change.
* Under `occupied_states`, each room has one character per occupied hour in chronological order at each speed. P passes both PMV and PPD, C and W are cold and warm failures, and ? is unavailable. A PC transition at 4833 means a previously passing hour became cold on 21 July at hour ending 09. Invalid hours stay in the denominator. Reconstruct the conditions from hourly zone air temperature, mean radiant temperature and relative humidity in the referenced SQL.

As a conservative control choice, BSA holds optional changes that lose passing hours outside the proposed work. It drops affected fan trims and simulates the remaining settings again. A loss in a retained room enters the revision findings. This does not establish causation or modify the project's acceptance limits. Different occupied schedules or thermal comfort criteria need a common basis before comparison.

Use `bsa coordination review-room-air model.ifc changed.json issued-change --out check-change` for a fresh review. Keep the original folder for the two-issue replay. The separate reader for the fixed AccesS development assignment is `python benchmarks/independent-hvac/check_split_change.py PREVIOUS CURRENT`. It uses the review environment and both issue folders. Its occupancy, climate and product checks have a limited scope.

## Check a possible slab on grade

Run `bsa coordination survey-ifc-air` with a split brief. For a selected base room, inspect `ground_screen` in `survey.json`. It compares the whole room footprint with a closed slab's horizontal top and underside, the IFC site surface and the material layer depths. A modelled gap can indicate an unresolved bedding layer or void. Verify grade and the assembly separately. No site measurement is inferred.

For a scheduled split study, add an `ifc.ground_study` object to the brief if a separate coupled-floor sensitivity is authorised. This example uses an assumed equivalent core and edge. Replace the insulation name with a material in the project and record the source of the assumptions.

```json
{
  "basis": "assumption",
  "source": "Terrain-grade slab. Assume outer insulation, equivalent core and edge, Kiva default soil.",
  "max_gap_m": 0.02,
  "insulation_names": [
    "Example outer insulation"
  ],
  "core_w_mk": 1.4,
  "core_kg_m3": 2100,
  "core_j_kgk": 880,
  "insulation_kg_m3": 23,
  "insulation_j_kgk": 1200
}
```

The gap limit is an absolute modelling allowance in metres, capped at 0.05 for this study. It grants no construction tolerance. The represented solid must account for the layer thicknesses. The run groups contiguous insulation layers on one side, ignores zero-thickness membranes in the resistance calculation and assumes insulation below the equivalent core. It derives the insulation conductivity from the same nominal resistance as the exposed case, after deducting 0.17 m² K/W for films and the core resistance. This value is a model input, never a product rating. Kiva uses the exposed lengths from the surveyed room edges, one foundation per thermal room and its default soil properties. The assumed edge has the same construction as the equivalent core. The comparison changes floor mass and exposure together. It cannot isolate a soil effect.

`deliver-hvac` checks this additional case after equipment and controls have been selected. It keeps the original sizing basis, operating hours and outdoor conditions. Review the two-speed comfort counts, unmet time, minimum occupied floor temperature and electricity on the ground comparison page. Inspect `ground_review` in `issue.json` and `energy/ground` for the simulation files. Missing evidence holds the comparison across all affected rooms. The BCF identifies unresolved or adverse results on the installed circuits. Review all assumptions even when the sensitivity meets both comfort tests. The result cannot justify an energy saving or override a failed primary run.

Use `review-room-air` with the original IFC for source replay. For the fixed AccesS development task use `python benchmarks/independent-hvac/check_ground.py <delivery-folder> <original.ifc>` with the independent review dependencies. The reader checks the IFC triangles, construction, weather, unaffected inputs, SQL, report and Revit identifiers in the BCF. Its occupant rules apply to the tested room uses and hours only.

## Screen local water heat for a cold room

A split project can request a water emitter comparison through `control_study.radiant` in the original brief. Use `deliver-hvac` and `review-room-air` as for the air system. This study requires scheduled availability and an explicit effective COP. It runs after the installed controls are chosen. The following values are development assumptions.

```json
{
  "source": "Development. Independent water emitter and ideal hot loop. Verify product output and plant before design.",
  "basis": "assumption",
  "supply_c": 45,
  "fallback_supply_c": [47, 55],
  "drop_k": 5,
  "source_w": 1800,
  "loop_l": 8,
  "pump_pa": 15000,
  "pump_efficiency": 0.25,
  "motor_efficiency": 0.45,
  "floor_share": 0.6,
  "options": [
    {"rated_w": 1000, "radiant_fraction": 0.5},
    {"rated_w": 1000, "radiant_fraction": 0.7}
  ]
}
```

Specify one to four different rated outputs and radiation fractions. The study takes each room where cold hours could explain a shortfall or unmet heating dominates. Each trial adds a single hot water emitter in just that room. It runs before the split unit for heating. Cooling priority stays with the split. All air settings and the comparison weather remain fixed. Do not combine separate trial improvements into one forecast.

Omit `fallback_supply_c` to allow only the original supply temperature. Otherwise give up to four higher values in increasing order, at most 80 °C. BSA tests each rating in order and stops at the first usable one. It rejects temperature crosses and unsupported flows before running the engine. If every point fails, the issued air system keeps its own review and the failed proposals stay in `control_study.radiant.sizing` in `plan.json`.

In this example the engine rates a 1,000 W emitter at 18 °C entering air. The calculated rating air outlet reaches 47.53 °C. Both the 45 °C and 47 °C proposals have a temperature cross. With the authorized 55 °C setting the full-flow estimate at 23 °C entering air is about 851 W. A room with a 1,029 W design duty would still need about 178 W before reserve. This dry-air estimate only screens the proposal. The annual run retains the engine's air properties and controls.

The EnergyPlus water baseboard represents a generic heat emitter. Rated mean water temperature is the supply setting less half the drop. Flow uses 4,180 J/(kg K) and 990 kg/m³. Input pump power uses design volume flow times pressure divided by overall efficiency. The model uses intermittent variable pumping with linear part-load input. Direct radiation to people is zero. The stated floor share applies to the radiant portion only. The rest is distributed to opaque wall area in proportion to net area. These assumed fractions require product and geometry checks. The model cannot establish local radiant asymmetry.

The insulated loop uses an ideal thermal source. The assumed heat pump electricity is the hourly source heat divided by project heating COP. The pump and all air fans enter separately. The engine's electric meter includes pump input and excludes the heat production represented by district heat. The air-side heat response differs from water delivery during thermal storage. See `Control/<index>/annual.json` for these separate quantities, the 8,760 electrical values, unmet hours, comfort and coil steps. The report compares against the installed air settings. The proposal records all rejected cases and affected rooms.

Check each receiver against its assigned radiation each hour. The sum of absolute differences must stay within 0.001 J plus one part per million of radiant output. A mismatch blocks credit even if a full-year sum would cancel. The loop also checks whether output is consistent with source energy, pump input and at most the full change in stored water energy between the model's shutdown limits. The latter is a loose annual bound. Inspect any overlap of cooling and water output at HVAC step resolution. Use the same timestep for both designs when comparing annual results.

These independent equipment trials cannot change the issued air design. Any numerical pass still needs matching equipment curves, plant and routing space, pump selection, pipe sizing and losses, controls, access, noise, electrical service, coordinated native installation and a fresh whole-system study. Use `python benchmarks/independent-hvac/check_radiant.py <delivery-folder>` for the retired floor with the fixed comparison brief.

### Check the peak against the water loop

Compare the two water tables in `Performance.pdf` with the sizing record and each trial's `results.<mode>.output`. The full-year peak, peak during occupancy and highest hourly average answer different questions. A cold start can exceed the rating. At each heating step BSA adds the reported convective and radiant rates and compares them with water mass flow times specific heat at the inlet times temperature drop. The engine converts volume flow at 60 °C using 983.2 kg/m³. This differs from the design estimate above.

The SQL minute field rounds some short steps. Use joules divided by the direct heat rate for active seconds. Dividing joules by rounded minutes can overstate the peak. Missing readings, duplicate times, inconsistent hourly totals or an unexplained water balance prevent verification. Historical studies without the new readings retain their original scope.

### When the surface energy does not balance

If either coil case fails the hourly radiation check, BSA repeats the affected option at one minute. It first reruns the same selected air system at one minute. The weather, capacity points and every model input except the timestep must match. It then tests both coil cases for each affected option. This happens once per option. A project already running at one minute keeps the unresolved finding.

Check `control_study.radiant.refinement` in `plan.json`. The reference index points to the minute air case. Each repeat points back to its own failed trial. The PDF identifies each reference and flags rejected numbers. A finer step may change comfort or cycling in other zones. Repeat the complete whole-floor review even if the emitter heat now balances. Neither the minute reference nor its equipment trials can replace the selected design. Previous issues without a retry record retain their original review scope.

## Set clean outdoor fan pressure from the installed paths

For a split control study with `split.balanced_ventilation`, add `ventilation_pressure` under `control_study` when the brief permits variable pressure at constant airflow. Give the approved range and adjustment resolution. This example is a development assumption only.

```json
{
  "source": "Control clean pressure at design flow. Keep balancing allowance after weather hood travel. Verify the controllers.",
  "basis": "assumption",
  "minimum_pa": 75,
  "trim_pa": 2,
  "step_pa": 1
}
```

The room programme sets the original pressure and the upper limit. A room's single pressure applies to its supply, relief and any separate WC exhaust paths supplied by that room. The longest geometric path need not govern. The solver takes the greatest pressure loss including hood travel, adds the retained balancing allowance, applies the lower limit and rounds up to the requested step. The design flow, filter loading, fan reserve and equipment remain fixed. The original supply fan heat stays in peak sizing. Annual simulation uses the selected operating pressure. No sound reduction is credited.

The controller runs after heating and siting decisions. It protects rooms already missing a comfort or unmet time limit under either coil assumption. It reruns both annual cases and restores the original fan pressure in rooms where comfort or unmet hours deteriorate. It repeats the combined calculation until the affected set is stable. It drops the remaining reductions on a building-level penalty such as a higher HVAC peak, a new warning, a conflicting outdoor layout or a lack of annual HVAC electricity improvement in either case. All unresolved rooms stay open for review. Additional studies of the slab and walls run after selection.

Use `deliver-hvac` with the original model and brief. See `plan.json` under `control_study.ventilation_pressure`, the original and trial SQL files in `Control`, the Revit room control notes, the M-3xx schedules and the report page titled “Outdoor fan pressure and balancing”. Check `services.json` for measured geometry and recalculated branch duties. Confirm fan control range, pressure, grille duties and balancing on site. No estimate of actual damper opening is provided.

For the fixed development schedule, run `python benchmarks/independent-hvac/check_fan_pressure.py <delivery-folder>` and `python benchmarks/independent-hvac/check_sanitary.py <delivery-folder> <original.ifc>`. The first independently evaluates the annual results and reports any outstanding failures. The second includes the physical air paths and drawing audit. Retain the original `check_schedule.py` acceptance gate for complete designs.

## How sensitive is occupied comfort to the interior walls?

Use `ifc.partition_study` in a scheduled split brief for an additional annual run of the selected design. Match each material name in the IFC exactly. The following numbers are development assumptions for the AccesS example. Use project evidence for other buildings.

```json
{
  "basis": "assumption",
  "source": "Opaque wall at doors. Verify board grades, conductivity and heat capacity.",
  "properties": {
    "Finishing Coating": {"w_mk": 0.24, "j_kgk": 840, "source": "Assume board conductivity for the thin gypsum finish. SAP 10.0 p137 for heat capacity."},
    "FIBRAN gyps SUPER": {"w_mk": 0.24, "j_kgk": 840, "source": "Gyproc FireLine board proxy and SAP 10.0 p137."},
    "FIBRAN GEO B-570": {"w_mk": 0.033, "j_kgk": 1450, "source": "B-570 declared at 10 C and SAP 10.0 p137 mineral wool assumption."}
  }
}
```

`survey-ifc-air` uses physical internal space boundaries, the wall's transverse layer usage and typed material density in kg/m³. A wall must cover the full room height and all contacts along the thermal face must have the same symmetric thermal assembly. The calculation uses gross host area across openings. It omits thermal bridges and stud paths. In a symmetric stack of at least four layers, an outer finish below 3 mm is combined with the adjoining layer on both sides. This approximation preserves resistance, mass and heat capacity per square metre. Other thin layers, uncertain units, gaps, overlaps, asymmetric or mixed constructions keep the default mass on that face. No eligible face holds the study.

`deliver-hvac` changes only eligible interior wall constructions in `energy/partition`. Adiabatic exposure, ceilings, floors, controls, weather and equipment stay fixed. A simultaneous ground study runs separately against the same primary design. Results cannot be added together. The report shows both speed tests and identifies the wall numbers retaining default mass. Look up full face tags, wall GUIDs and unresolved reasons in `issue.json` under `partition_review`. See `inputs/building.json` under `partition_screen` for the original usage, material, layer and density STEP IDs. The BCF selects affected circuits for incomplete faces and failed comfort or unmet time tests. These comparisons cannot approve a design or establish savings.

Use `review-room-air` with the original IFC. For the fixed development task also run `python benchmarks/independent-hvac/check_partitions.py <delivery-folder> <original.ifc>` in the independent review environment. It checks gross wall coverage from the original geometry, the thermal balance of the layers, hourly results, reported values and BCF selections.

## What to review before changing the layout

If a selected room fails `paired_capacity`, see its `capacity_gap` in `scope.json`. Compare the margin-adjusted thermal watts with each available pair. The minimum count assumes identical units. It does not establish that the units fit or that every fan setting covers the room.

After delivery read the `distribution` records in `issue.json` and the performance report alongside the M-0 series plan. The first percentage in the filter row is high-speed coverage with filter resistance. The second is the lower coverage across both low-speed filter states. Each uses the worst of the installed and two specified offset positions. A dash means a low-speed operating point could not be verified. The BCF file locates flagged devices. Occupied comfort at assumed air speeds cannot establish measured coverage.

## Check proposed service moves against retained work

In a controlled split study, `deliver-hvac` compares exposure to opposing wind at each eligible facade position. It keeps the original equipment, terminal type and fan duty. A move must improve primary exposure, protect both coil cases and preserve coverage, line lengths and peak sound. On a revision it keeps the protected circuits in their existing positions. Station wind provides a screening condition only. Check recirculation, support and service access on site.

In `plan.json`, follow `control_study.siting.coordination`. A blocked proposal identifies the other circuit, both reserved parts, the common height interval in metres, the plan intersection bounds and the area. Indoor includes terminal access. Services include both refrigerant lines and condensate. These are design reservations. The conflict table in the performance report describes discarded positions, including attempts later adjusted. Use the equipment schedule and reopened model for the selected installation.

When a circuit with only one eligible position blocks an improvement, BSA checks shorter indoor positions on the same surveyed axis. It keeps the outdoor platform, handedness and air span. The 5 mm increments must satisfy the installation range and product minimum line length at the specified set-out allowance. The entire service strip and indoor access must clear the other reservations. Numerical contact within 0.00000001 m in plan counts as touching. This allowance only handles coordinate roundoff.

At most 24 geometrically clear depths per blocked option enter the full equipment, drain, fan and throw checks. The first eligible position returns to the floor search. Recovery at this point alone does not select a design. Where there is dedicated ventilation the joint layout must also clear outdoor air paths and protect the combined window level at nominal and adverse hood positions. A failure removes just that combination. The remaining circuits may still work in a different combination. After eight rejected layouts BSA retains the original positions and records the retry limit. A bounded search can miss other solutions.

For a linked parallel split issue on the AccesS development floor run the following independent check with the separate reader environment. Supply the readback folder that contains `reopen.json` and `services.json`.

```text
python benchmarks/independent-hvac/check_wind_fit.py ISSUED ISSUED-work/check
```

The reader reconstructs the circuit reservations, inspects the reopened unit and pipe locations, counts active exposure in both coil cases and compares the conflict table with the proposal. It checks service crossings at minimum length and recovered options. Other refusal causes or failed ventilation combinations require separate review.

## When a room has no clear exterior route

The default split survey keeps each pipe route within the served room. To test crossing one selected neighbour, add an explicit permission or design assumption to `split`. Use the room classification labels in the brief and the maximum distance from the outside wall's inner face to the indoor unit centre. This example permits a study over a control room only.

```json
{
  "all_storeys": true,
  "whole_window": true,
  "adjacent_service": {
    "basis": "assumption",
    "source": "Test a control room crossing subject to access, structural and fire review.",
    "via_uses": ["CONTROL"],
    "max_depth_m": 12
  }
}
```

Run the survey and delivery commands below. The alternative applies when no direct survey axes survive. Check `direct_axes` and `adjacent_axes` in the scope. The search covers straight runs normal to the exterior wall, with a single constant-section internal partition and the same room height and level. The three service lines share the route. The solver reserves room for other units and their lines. It ranks one indoor arrangement per exterior station and setback. A failed search leaves other routes unresolved.

In `services.json` inspect `partition` for the source wall, neighbouring room, surveyed location and reopened opening dimensions. Compare the M-5 series plan and section, the internal opening schedule in the performance report and the corresponding BCF topic. Revit probes measure a proposed cut in new reference solids. The source building remains unchanged. The measurements give no authority to cut an existing wall. Verify access, acoustic separation, fire compartments, insulation and service supports. A gravity line to a proposed air break still needs a downstream receptor.

## Proposed sleeves near windows

In a raw IFC split study, leave `split.window_head_study` absent to reserve the full plan width of observed windows. To study a possible opening above a window supply a source, basis and positive clearance. This example is a development assumption. Establish an appropriate allowance for the project and retain the other split inputs.

```json
{
  "all_storeys": true,
  "whole_window": true,
  "window_head_study": {
    "source": "Geometry sensitivity only. Obtain a lintel survey and engineering approval.",
    "basis": "assumption",
    "min_gap_m": 0.020
  }
}
```

Run the existing survey and delivery commands in the designated project. Give each command a fresh output path.

```text
bsa coordination survey-ifc-air model.ifc --brief brief.json --out survey
bsa coordination deliver-hvac model.ifc brief.json --weather station.epw --out issue
```

Check `scope.json` for room duties and any `facade_conflicts`. The grid excludes intersections with surveyed structural and shading envelopes. Further checks apply to the actual sleeve, condenser and receptor. The cooling noise review includes nearest points on surveyed windows on every level. Review the gap from each opening head to the lower reserved cut in `services.json`, the M-5 series sheet and the report. The clearance includes drain fall and the specified set-out allowance. A geometrically clear band still requires structural, fire, support, opening movement, discharge and access review.

The annual comparison retains the original equipment selection. If the nearby net catalogue sensible duty with model fan heat would put the sensitivity outlet at or below its dew point, BSA tests the matched cooling bypass factor at the engine inlet. It preserves total duty and airflow. Check `cooling_basis.rooms` in `energy/annual.json` for both states and the report for any correction. The transfer remains a modelling assumption. An invalid primary outlet, infeasible wet-coil balance or severe simulation error stops delivery.

## Occupancy inputs

For a room-air design, include `room_program` in the project brief. Supply the project sources for all inputs. This example uses development assumptions. Obtain the actual design rates and survey the existing outdoor supply and exhaust system before applying the calculation.

```json
{
  "room_program": {
    "basis": "assumption",
    "source": "Development scenario only. Existing balanced ventilation assumed.",
    "uses": {
      "OFFICE_SPACE": {
        "m2_person": 12,
        "sensible_w_person": 70,
        "latent_w_person": 45,
        "outdoor": {
          "method": "Sum",
          "lps_person": 5,
          "lps_m2": 0.3,
          "fixed_lps": 0,
          "ach": 0,
          "fan_pa": 100,
          "fan_efficiency": 0.5
        }
      }
    },
    "rooms": {}
  }
}
```

1. Set `basis` to `brief`, `survey` or `assumption`. Define a profile for each use. By default the use comes from the surveyed room kind. Each room takes the ceiling of its net area divided by the specified area per person. To change one room, add an entry under `rooms` keyed by its original room ID, for example `{"use":"OFFICE_SPACE","people":5,"source":"Revised seating plan, room 14"}`. Use a positive integer count. Keep the actual reference with each override.
2. Set `loads.internal_w_m2` to the sum of the lighting and equipment densities in `simulation`. Set `loads.latent_w_m2` to zero. The calculation adds explicit occupant gains and outdoor-air duty. The sum or maximum of the four flow terms applies per room. Fan pressure and total efficiency are per fan. Supply fan heat enters the sensible cooling duty. Heating sizing takes no credit for people or fan heat.
3. Run [design and issue](SPLIT_REVISION.md) with the project weather. The simulation applies full people gains during the specified occupied hours. By default the ventilation schedule follows occupancy and the heat pump can cycle throughout the day. Read the source, counts and fan kWh in Performance.pdf. Check room comments in the reopened RVT and L/s on the overview sheets. The two ventilation fans are included in the annual meter. The split unit recirculates room air.
4. Keep the first issue and run with `revise_from` after a change. Verify changes in equipment size, capacity, operating point, physical routing and schedules individually. Adjacent zones can show small numerical or physical changes. Check the review issues and hourly outputs before accepting a revision.

This mode does not size outdoor-air ducts or approve an existing installation. Field flows, controls, intake quality, balance, operating hours, pressure and fan performance all need evidence. A missing use profile stops the run. Omitting the entire block retains the earlier aggregate load model.

## Scheduled operation

For explicit daily air system hours, set both arrays inside `simulation` with the project room programme. Use distinct integer hour endings in local standard time. Every occupied hour must have air service. The following development example permits operation from 05:00 to 18:00 and occupancy from 08:00 to 17:00 every day. The end time is exclusive. Keep the source of the daily pattern with the brief.

```json
{
  "operating_hours": [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18],
  "awake_hours": [9, 10, 11, 12, 13, 14, 15, 16, 17]
}
```

The scheduled split study enables ventilation throughout the operating period and permits room heat pumps to cycle on demand. People gains follow occupancy. Lighting and plug loads follow the specified background fraction outside occupied hours. The reader checks the two schedules and thermostat settings hour by hour, including actual simulated outdoor flow, fan power, occupant gains and shutdown of the recirculation fan and coils. It counts occupied heating and cooling deviations against the room limit. Check unoccupied and full-year deviations separately in the report. Earlier studies without an operating schedule retain their full-year unmet test.

Read the local hours in the Revit room comments and overview drawings. The scheduled study displays the lower occupied pass rate across both air speeds. A failure at either speed requires review even when there are no occupied heating or cooling deviations. A change in daily hours holds a revision for comparison on a consistent basis. Before accepting energy differences, rerun both alternatives with the same schedules, timestep and weather.

## Fixed effective COP for a split study

When a brief imposes a fixed electricity calculation, put the following object inside `simulation` and replace the example with the project's conditions. Without this object the split workflow reports the EnergyPlus electricity meters. Keep the input for the comparisons and subsequent revisions identical.

```json
{
  "electricity_basis": {
    "method": "constant_effective_cop",
    "heating_cop": 2.75,
    "cooling_cop": 3.0,
    "source": "Development comparison only. See the common HVAC task conditions."
  }
}
```

For each hour BSA divides delivered heating and cooling by their respective effective COPs and adds the fan meters once. The split study verifies zero supplemental heat and uses no water pump. The calculation includes both balanced ventilation fans with the room programme. Check the scope separately if the installation has backup heat, pumps or active humidity control.

Read `energy/annual.json`. Within each case `hourly_hvac_kwh` contains 8,760 entries. The first is the hour ending at 01:00 on 1 January. `hvac_peak_hour_kw` is the maximum coincident hourly average power and `peak_hour_ending` gives the first such hour. Site totals and `peak_hour_kw` include lights and equipment. The report compares the fixed calculation against the same simulation's DX electricity in `engine_electricity`. The DX curves still affect coil output and comfort. A change of calculation method cannot establish savings.

## Trace the issued room systems

The standard split delivery creates editable schematic sheets starting with M-201. Follow the return terminal through the indoor unit to the supply terminal. Each row gives the plan and section references for that circuit. The schedule uses the reopened flows, labelled diameter, balancing pressure, loaded airflow and room total. The liquid and gas lines can reverse. Follow the condensate arrow to the proposed air break. Inspect the actual invert levels in the sections and confirm the downstream drain.

Count recirculation once per indoor unit. Count dedicated outdoor air and exhaust once per thermal room. The first circuit shows the separate pair, including the clean and loaded pressure requirements. Other circuits refer back to that diagram. A project without dedicated air in this scope needs separate ventilation evidence. A diagram alone cannot establish operating flow.

The performance report lists the same paths under **Connected room systems**. `issue.json` maps circuit marks to drawings in `system_schematics`. The normal room review rebuilds the register from reopened physical connections and duties, checks the plan and section references and verifies the plotted DWG evidence. The development [independent reader](../../benchmarks/independent-hvac/check_split_schematic.py) also compares the native port graph with the arrows, paths, labels and report for the direct ducted IFC study.

### Check changed air branches and outdoor equipment

On room plans and enlarged installation plans, check each straight horizontal supply and return duct against its two reopened ports. The model and drawing use metres and millimetres respectively. Both drawn widths and both lengths must agree within 0.2 mm at model scale. A correct schedule alone cannot establish the size. Open, hidden, curved, missing or duplicated outlines stop the issue. This check assumes one straight branch and one terminal outline on each service layer per circuit. Routed trunk systems use their own checks.

For a crowded ventilation plan BSA first keeps a clear existing layout. If ordering dimensions before or after the labels fails, it tries positions for both together. Labels must remain nearest to their intended symbols. The fallback can move an annotation but cannot move equipment or suppress a dimension. An unresolved sheet stays on hold.

For a development pair with dedicated air, parallel split circuits, installation details, schematics and a near-rating case, run the independent check on the two issued folders.

```text
python -B benchmarks/independent-hvac/check_split_change.py FIRST CHANGED
```

The check recomputes room loads from the saved survey and brief, follows the second Revit capture, reads the actual DWG exports, and compares occupied gains and outdoor air in both annual simulations. It measures wall-to-hood dimensions from surveyed wall intersections and checks the label bounds. Review the plots at issue size and examine the comfort and energy results separately. A consistent change can still fail the design requirements.

## Diagnose occupied failures and test startup

With scheduled operation, `comfort_hours` records each room's cold, warm and unavailable occupied hours under each air speed. A missed hour with a valid negative PMV counts as cold even when the failure is due to PPD. Each count retains the same denominator. The performance report shows the worst valid failed hour, hours with both heating and cooling, low humidity and cold hours with radiant temperature below air temperature. These are diagnostic observations. They cannot identify a physical cause on their own.

To test morning recovery with occupied heating held fixed, use scheduled operation and the project electricity calculation above. Add a top-level `control_study` like this example.

```json
{
  "control_study": {
    "source": "Development trial. Preheat only before occupied time. Check thermostat capability on site.",
    "heating_c": [],
    "max_extra_kwh": 80,
    "preheat": {
      "hours_ending": [6, 7, 8],
      "heating_c": [23.9],
      "max_extra_peak_kw": 0.1
    }
  }
}
```

The example enables preheat from 05:00 to 08:00 and keeps 23 C heating and 24 C cooling during occupancy. The startup period must be within enabled hours and end at first occupancy. BSA tests only rooms with sufficient cold failures to account for the shortfall or excessive heating deviations. Unavailable data preclude automatic preheat in the affected room. Peak heating duty includes the higher temperature in both envelope and outdoor loads. The same product must still cover the required duty.

Inspect the pre-occupancy review page and the original and trial SQL. The energy allowance is for annual electricity and the peak allowance applies to coincident hourly HVAC power. Both rating assumptions must pass. An applied setting appears in the room comments and plan schedule. Hourly readback checks both thermostat settings. On failure keep the original, review the linked topics and inspect `Control` for the reason. A successful control trial leaves site, product and native checks in force.

When the brief allows intermediate settings, add `"refine_step_c": 0.2` inside `preheat` and record that permission in the source. With the example above BSA first tries 23.9 C and also checks 23.2, 23.4, 23.6 and 23.8 C. Steps run upwards from the normal heating setpoint, below the highest explicit choice. Omit the field to allow only the named settings. The six-choice limit includes intermediate points and occupied alternatives.

Check `startup` in each case of `Control/<trial>/annual.json` and `energy/annual.json`. A mixed hour has positive heating and cooling coil energy in the same simulated room. The recorded hour numbers start at 1 on 1 January. An increase in either the preheat count or full-year count in any room under either capacity assumption prevents automatic selection. This is a BSA design safeguard.

For new preheat studies, read the time-step comparison in the report and the room records under `coil_steps` in the same files. A split hour has heating and cooling in separate HVAC steps. An overlap hour has at least one step with both. Each event includes the first mode and both hourly totals in joules. The overlap columns sum thermal kWh for shared steps only. An increase in overlap hours, steps or either overlap energy also blocks adoption. These results describe the simulated equivalent heat pump. Check actual cycling and control sequences against field logs.

To reproduce the independent comparison, run `python benchmarks/independent-hvac/check_coil_steps.py <delivery-folder>`. It reads the complete trial and installed SQL files, groups each coil by local hour, reconciles the energy totals and checks the selected case, report and rejection records. Earlier packages without detailed coil outputs support hourly review only.

The startup page also lists mornings when heating in the last preheat hour precedes cooling in the first occupied hour. Gains can change sharply at occupancy. This count is advisory. The heat and cool columns are thermal output. Read the electricity and peak changes on the pre-occupancy review page.

## Automatic control review

When the task allows specific alternative heating setpoints, add the following block at the top level of the split brief. Replace the example with project values, including a source and an electricity allowance for the entire model. Check the controller and permitted deadband. Without this input, the original heating setting remains fixed.

```json
{
  "control_study": {
    "source": "Development assumption. Verify controller increments and operating limits.",
    "heating_c": [23.1, 23.2, 23.5],
    "max_extra_kwh": 30
  }
}
```

Use `bsa_issue_room_air` over MCP or run the commands below. The design-only command produces the initial proposal. The issue command simulates, checks and amends the authoritative plan before creating native components. Supply `--revise-from issued` and a fresh output path on a later issue. Keep the standalone glazing refinement option separate from this study.

~~~powershell
bsa coordination issue-room-air building.json brief.json --weather climate.epw --out issued --revit $revit --runner $runner --autocad $autocad
bsa coordination review-room-air building.json brief.json issued --out reviewed
~~~

* The control study checks primary and near-rating cooling assumptions with the same proposed split equipment, fan pressure and site weather. It tries each permitted alternative once across the rooms that fail at either speed in either calculation. All other rooms retain the task's heating setpoint. Up to six alternatives are supported, with precision up to 0.01 C. No field capability is inferred from the permitted precision.
* The search stops immediately when there is no comfort issue. Each trial checks equipment duty first. A required equipment change disqualifies the control-only option. Completed trials must meet both comfort tests with complete data in every room, preserve in-band hours and avoid additional heating or cooling unmet hours, new simulation warnings or exceeding either annual allowance. Choose the lowest total electricity in the primary calculation, then in the rating sensitivity.
* If all common settings fail, each affected room can nominate a locally passing setting from those trials. BSA tries one combination when rooms need different settings. A room with glass, unmet cooling and a high simulated PMV tail can instead nominate solar control when no heating trial works for it and the brief permits it. Test the whole combination again in both annual cases, including unaffected rooms. If any room has no authorised candidate or the combined run fails, keep the original design and review the outstanding issues.
* Inspect `Control/original.json`, `Control/<index>/annual.json`, the associated EnergyPlus inputs and SQL outputs, `plan.json` and `issue.json`. Each attempted setting records its own reasons. Preserve the full folder. To roll back, remove the optional control study in a fresh brief and reissue from the original source model. The original proposal remains bound to its original brief hash.
* Compare room comments on the reopened model, heating duty and proposed temperature on M-001 and the control decision in Performance.pdf. The heating setting is a proposed operating condition in the room properties. Verify actual thermostats and commissioning separately. The reopened simulation must reproduce the selected comparison. The independent `bsa_review_room_air` command rechecks saved trials, hourly setpoints, primary and rating results and service evidence without authoring.

For an authorised solar study include `"solar_control": {"basis": "assumption", "source": "Allow a conditional solar study pending facade and daylight review."}` inside `control_study`. Use `project` and cite the project authority when available. Supply a lower `simulation.variant_shgc` than `simulation.shgc`. The study varies the whole-window coefficient only on the affected rooms, holding thermal transmittance and visible transmittance fixed in the input. Retain the original peak design load. Compare the selected proposal against the initial case in the control table. Check the SHGC proposal in the room comments, overview drawings and individual room responses. The proposal requires verification of products, daylight and permission to change the facade. A brief with fixed glazing or heating conditions must retain those values.
