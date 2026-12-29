# Optimization acceptance examples

Run the [optimization studies](../../docs/optimization/STUDIES.md) with fresh
output directories. Run each a second time using `--verify`. Then use this
separate read-only calculation on the resulting local files, for example:

```powershell
python benchmarks/optimization/check.py runs/integrated examples/optimization/coupled.json
```

The checker uses the Python standard library without importing BSA. It checks
the problem digest, finite space coverage, decision membership, feasibility
flags, policy bounds, the front by all-pairs comparison and the weighted
choice. For the air example it checks the selected bores, reconstructs flow
velocities, bisects the implicit turbulent Darcy friction equation and walks
every terminal path from the saved exchange at each flow and loss assumption.
It calculates control power, operating energy and worst-case pressure margin.
For annual examples it sums the native hourly
facility meter in joules and checks its maximum hourly average power. It also
checks hourly end-use totals, residential temperatures, comfort aggregates
and optical sensor tables where applicable. Each dwelling exclusion is
checked against the zone rows, annual counts, equipment screens, recorded
warnings and policy. Use full solver replay as well.
The checker assumes trusted local run directories.

## Executed results

| Case | Evaluations | Feasible | Nondominated designs | Example selection |
| --- | ---: | ---: | ---: | --- |
| Air, nominal | 72 | 30 | 7 | C00046 |
| Air, three operating scenarios | 72 | 14 | 3 | C00023 |
| Three rooms, fixed ventilation and thermal options | 8 | 8 | 4 | C00002 |
| IFC, pressure and annual controls | 32 | 24 | 12 | C00010 |
| IFC, pressure, annual controls and optical layouts | 48 | 36 | 24 | C00014 |
| Same three rooms, five independently sized sections | 12,288 | 9,216 | 607 | C06044 |
| Swiss Dwellings, seven served rooms | 12 | 2 | 2 | C00008 |
| Three heating groups, extra comfort constraint | 27 | 4 | 3 | C00003 |
| Individual heating, three temperatures, limited search | 36 of 2,187 | 17 | 6 | C00034 |
| Individual heating, two temperatures, exact search | 128 | 64 | 8 | C00110 |
| AC026, two temperatures, exact search | 128 | 64 | 8 | C00110 |
| FDXM, three heating temperatures per room | 2,187 | 64 | 8 | C02103 |
| AC026, three heating temperatures per room | 2,187 | 64 | 8 | C02103 |
| AC026, common heating and cooling | 10 | 3 | 3 | C00004 |
| AC026, seven heating groups and shared cooling | 384 | 160 | 24 | C00111 |
| AC026, seven heating groups and two cooling groups | 3,200 | 800 | 53 | C00111 |
| AC026, new half-degree heating and cooling commands | 2,048 | 32 | 11 | C00111 |
| AC026, three heating groups with a 23.5°C option | 432 | 96 | 22 | C00028 |
| AC026, five separate cooling commands and one pair | 256 | 256 | 18 | C00004 |

Eighteen grids were exhausted. Only the 36-trial search stopped at its budget.
The nineteen studies have 23,555 logical evaluations, including overlaps.
Identical physical inputs can share calculations within a run. The joint
equipment comparison reuses two of these studies and adds no simulations.
Each run recalculated its baseline and selected trial. IDs apply only within
a study. The feasible and nondominated counts refer to the original study
constraints and objectives, before any additional preference or installation
checks in the viewer.
The search and replay used the local Windows host with IfcOpenShell 0.8.5,
fluids 1.3.1, OpenStudio 3.11.0, EnergyPlus 25.2.0 and Radiance 6 as applicable.
The example weights are illustrative. No installable system or field saving
is certified.

## Interpretation

* The nominal air selection has a worst-case pressure margin of −5.38 Pa
  in the stress study. The robust selection changes the north/south branch
  bores from 160/125 to 200/160 mm, retaining the 200 mm trunk and reset
  policy. Its smallest margin is 5.58 Pa. The cases are assumptions, not
  a distribution of field observations.
* In the combined optical example the three synthetic zones cover 102 m².
  Baseline C00001 used 12,838.40 kWh, compared with 11,511.37 kWh for C00014.
  Lighting dropped by 1,845.52 kWh, PTAC electricity rose by 514.66 kWh and
  intake fan electricity rose by 3.83 kWh. With lighting and thermostats held
  fixed, changing only the sizes from C00002 to C00014 **increased** annual
  use by about 2.65 kWh and reduced straight duct area by 2.12 m². Do not
  assign the combined electricity reduction to the ducts.
* C00014 and C00015 have the same three objective values. Both use 17 fixtures,
  but distributing them gave a sampled minimum of 531.74 lx versus 441.94 lx
  in the linear arrangement. Both passed the stated screens on 102 sensors.
  The ordering tie break selects C00014. Illuminance was a constraint, not
  an additional objective. No measurement or glare assessment is implied.
* Restarting from the selected C00014 IFC, fan control, duct sizes and lamp
  layout reproduced all 48 combinations, including metrics, failures and
  front membership by design. The updated baseline was selected and every
  incremental change was zero. This separate cycle and its full replay
  are excluded from the table. A three-worker replay of the original
  sequential run also recovered the same full ledger.
* With the same fixtures, geometry, grid and bounce counts, increasing
  ambient divisions from 256/512 to 2,048/4,096 changed individual values
  by at most 1.08% and room means by at most 0.31% relative to the higher
  sampling. All 306 sensor pairs were checked from raw RGB results. The
  simulated minima were 531.38 lx for the distributed layout and 441.04 lx
  for the linear layout. The checks did not change.
* The [Swiss Dwellings source and limits](../../docs/energy/ROOMAIR_OPTIMIZATION.md)
  cover two floors and seven served rooms. With the assumed Zurich weather,
  C00008 raised heating from 22.8 to 23°C. Annual electricity rose from
  13,431.34 to 13,584.33 kWh and awake discomfort fell from 2,232 to
  2,140 room-hours. The alternative C00004 at 22°C saved about 563 kWh but
  failed three room comfort checks. Oversizing alternatives retained the
  coil airflow warnings and were excluded by the stipulated warning policy.

## Five independently sized sections

The [expanded catalogue](../../docs/optimization/STUDIES.md) gives each of
five straight sections four diameter options on the same paths. Combining
1,024 IFC networks with two heating schedules, two cooling schedules and
three lighting layouts yields 12,288 decisions. A total of 768 networks
passed the pressure and velocity checks. There were 960 distinct annual
inputs and three Radiance layouts with 102 points each. The verification
reconstructed the assignment of every decision to its native results and
checked separate full runs for the baseline and C06044. All 48 earlier
combinations matched the expanded study by physical schedule.

| Design in this catalogue | Electricity (kWh) | Straight duct area (m²) | Fan pressure (Pa) | Sampled minimum (lx) |
| --- | ---: | ---: | ---: | ---: |
| C00001, original baseline | 12,838.40 | 8.899 | 126.17 | 1,170.80 |
| C04094, best under the original bundled sizes | 11,511.37 | 6.778 | 142.75 | 531.74 |
| C06044, original weights | 11,514.55 | 6.000 | 162.63 | 531.74 |
| C00008, energy first with added limits | 11,508.72 | 8.804 | 126.17 | 531.74 |

The weighted selection reduces annual electricity by 10.31% and straight
duct area by 32.57% relative to C00001. Lighting falls by 1,845.52 kWh
while PTAC and intake fan use rise by 513.26 and 8.41 kWh respectively.
Only the two mains and three branches are sized here. Their selected
diameters are 160/100 and 90/80/80 mm, in office, east room and annex order
for the branches. The model keeps 24, 15 and 12 L/s at the terminals.
Straight duct area excludes fittings, insulation, cost and embodied carbon.

Minimizing electricity alone would allow 10,153.30 kWh with 13,753.52
occupied zone-degree-hours of discomfort. The [energy-first decision](../../examples/optimization/energy-first.json)
limits this integral to 1 K·h and requires 500 lx at every sampled point.
This leaves 1,536 designs with a 35-design electricity and area front.
C00002 and C00008 tie at the lowest annual use. The latter reduces the
office branch from 140 to 125 mm. Its mains are 200/160 mm and all branches
are 125 mm. No feasible design attains both individual bounds at once.
Compared with C00008, C06044 saves 2.804 m² at an extra 5.83 kWh per year.
Both use 17 distributed lights and 20/24°C heating and cooling setpoints.
The two integrals below 0.001 K·h are close to numerical precision.

A separate direct study started from the selected C00008 IFC with diameters
fixed and all twelve lighting and thermostat combinations. Each agreed with
its counterpart in the larger catalogue. Repeating the decision recovered
the new baseline with zero incremental change. This check is outside the table.

### Which changes reduced electricity?

`bsa reselect runs/branches --compare-to C00001` compares the original
weighted choice C06044 with C00001. The lighting arrangement and five
duct diameters change. All 64 combinations pass the original checks.
An independent enumeration of the 720 orders matched the CLI, which
also matched the MCP worker. Results are signed changes in kWh, with
the effects of interactions [averaged across the orders](../../docs/optimization/SEARCH.md#averaging-over-design-change-orders).

| Changed settings | Lighting | PTAC | Intake fan | Total electricity |
| --- | ---: | ---: | ---: | ---: |
| Lighting layout | −1,845.52 | +515.57 | 0.00 | −1,329.95 |
| Five duct sizes, summed | 0.00 | −2.32 | +8.41 | +6.10 |
| Net change from C00001 | −1,845.52 | +513.26 | +8.41 | −1,323.85 |

Rounding individual entries can change a sum by 0.01 kWh. The duct
changes save 2.898 m² of straight surface. Their total electricity
effect is positive. The lighting change accounts for the overall
electricity saving in this model. The viewer can switch the decomposition
to a different metric or reference. It reports incomplete combinations
when a comparison lacks evidence.

### Conflicting requirements

In the five-section study, try the viewer's three-limit example or run
`bsa reselect runs/branches examples/optimization/energy-conflict.json`.
Every pair of limits is feasible. No design meets all three. Starting
with the 9,216 designs that passed the original checks, set aside just
one condition at a time.

| Omitted condition | Remaining designs | Best attainable value for the omitted condition | Witness |
| --- | ---: | ---: | --- |
| Occupied zone-degree-hours ≤ 1 K·h | 768 | 13,657.64 K·h | C07468 |
| Annual electricity ≤ 11,800 kWh | 768 | 12,838.40 kWh | C00001 |
| Minimum sampled illuminance ≥ 750 lx | 1,536 | 531.74 lx | C00002 |

These are illustrative limits on this catalogue. The witnesses explain
the missing selection. Every witness violates the original three-limit
request. With the distributed layout also locked, omitting the lock
alone still leaves the three-way conflict. The [diagnostic](../../docs/optimization/STUDIES.md#understand-a-decision-with-no-feasible-design)
preserves all limits and the fixed layout.

## Search budgets

The [budget comparison](../../docs/optimization/STUDIES.md#how-many-simulations-did-the-search-need)
used the same policies and baseline as each complete study. It replayed
adaptive choices on recorded observations without simulating new buildings.

| Catalogue | Trial budget | First weighted optimum | Reference front recovered | Chance of including an optimum under uniform sampling |
| --- | ---: | ---: | ---: | ---: |
| Air, three scenarios | 24 of 72 | 23 | 3 of 3 | 32.39% |
| Joint lighting and HVAC | 24 of 48 | 14 | 11 of 24 | 74.47% |
| Individual heating, two settings | 36 of 128 | 26 | 8 of 8 | 27.56% |

The uniform comparison includes the same mandatory baseline and allows
all tied optima. These fractions describe the specified catalogues only.
For the expanded three-room case, the original weighted optimum first
appeared after 127 logical trials. The first 48 recovered one of 607 front
designs. All 607 had been seen by trial 9,489. With the separate energy-first
priorities the first 48 trials found the optimum at trial 24 and recovered
five of 35 front designs. Each budget counts logical combinations, including
those sharing identical inputs.

## Zoned controls and a decision that weights alone miss

The follow-up fixes the equipment and 24.5°C cooling schedule. Each room
must pass at least 80% of the awake hours at both 0.1 and 0.2 m/s. The
original global baseline fails the higher-speed screen in Z001. Grouped
controls allow one thermostat choice for that bedroom, one for the three
other bedrooms and one for the living and dining rooms. Individual controls
retain the same room identities. Only the two-setting trial removes 22°C.
The three-setting search includes 22, 22.8 and 23°C. Its partial result
does not prove any bound on the unexplored designs.

| Two-setting trial | Rooms at 23°C, others at 22.8°C | Electricity (kWh) | Awake discomfort (room-hours) |
| --- | --- | ---: | ---: |
| C00001, fails additional limit | None | 13,431.34 | 2,232 |
| C00065, least electricity among feasible options | Z001 | 13,453.97 | 2,196 |
| C00097, capped discomfort | Z001, Z002 | 13,480.91 | 2,173 |
| C00110, original weights | Z001, Z002, Z004, Z005, Z007 | 13,546.59 | 2,126 |
| C00128, uniform heating | All seven | 13,584.33 | 2,140 |

In this binary grid the 64 trials retaining 22.8°C in Z001 all reached
78.45% in that room at the higher speed. The other 64 passed every screen.
The exact and limited searches shared 23 decisions with identical metrics
and failures. Their respective selections C00110 and C00034 had identical
native simulation inputs. Compared with uniform 23°C, C00110 used 37.74 kWh
less and avoided 14 outside-band room-hours. This comparison uses two
admissible configurations of the same building.

The original scales value one fewer discomfort room-hour at 5 kWh. Varying
this trade-off from zero upwards switches the weighted selection from
C00065 to C00066, C00098, C00106 and C00110 near 0.84116, 1.17160, 1.74082
and 1.74512 kWh per room-hour respectively. The narrow interval for C00106
does not imply field precision. C00070, C00097 and C00102 are on the front
but never first under positive weighted sums. Setting an example upper
bound of 2,175 room-hours left 42 feasible alternatives. Minimizing energy
then selected C00097. The 16.45 kW nominal cooling capacity was constant.

### Reproduce in a fresh project

Use the original [normalized survey and weather](../../docs/energy/ROOMAIR_OPTIMIZATION.md)
under `swiss-inputs` in the host-selected project. Set `$engine` to the
matching EnergyPlus 25.2 executable as shown in the study guide.

```powershell
$root = $env:BSA_PROJECT_ROOT
python benchmarks/optimization/zoned.py "$root/control"
foreach ($case in 'grouped','independent','binary') {
  $study = @("$root/control/$case.json", '--annual', "$root/control/$case-config.json",
             '--model', "$root/swiss-inputs/building.json", '--epw', "$root/swiss-inputs/Zurich.epw",
             '--energyplus', $engine)
  bsa optimize @study --out "$root/$case"
  bsa optimize @study --verify "$root/$case"
  python benchmarks/optimization/check.py "$root/$case" "$root/control/$case.json"
}
bsa reselect "$root/binary"
bsa reselect "$root/binary" examples/optimization/dwelling-decision.json
python benchmarks/optimization/compare.py "$root/compare.html" binary grouped independent --building "$root/swiss-inputs/building.json"
```

The offline Chinese viewer reads completed sibling directories. It also
accepts `integrated`, `branches`, `ternary`, `swiss`, `robust`, `air-current`,
`coupled-current` and `annual-current` for the other examples. Supply the
matching original survey to include its room polygons and the independent
mounting-height screen. On this survey every fixed-axis FDXM is on hold.
The original performance ranking remains available for study. The integrated view reads the actual lighting
points and fixtures. All diagrams are for comparison. The viewer embeds
local results and any supplied geometry. Keep it with the project. Export
the current decision to a file outside the completed run directory. Use
`bsa reselect` with that file for the authoritative calculation on its bound
ledger. The browser view uses floating-point arithmetic.

The reference selector changes the displayed differences only. In the
binary example choose C00128 to compare the selected zoned design with
uniform heating at 23°C. Under the original priorities the search budget
slider shows how many reference-front designs the adaptive search finds.
The dashed line is expected front coverage after the mandatory baseline
and uniform sampling without replacement. An incomplete study cannot
provide this reference.

Use the optional choice controls to fix existing diameters or setpoints.
Each option shows the count that would remain with the other restrictions
held fixed. Use the energy-first preset for the illustrative 1 K·h and
500 lx limits. It gives priority to electricity, then duct surface area.
The preset clears other user restrictions and zooms the chart to the front.
The plot toggle restores the full eligible range without changing the ranking.
Neither mode can waive exclusions
from the original calculation. Include the [height constraint](../../docs/optimization/STUDIES.md#check-mounting-height-before-using-a-performance-preference)
explicitly when assessing the installation of a dwelling plan.

The generated `ternary.json` and `ternary-config.json` allow a full
cross-check of the 36-trial search. Use the same commands with
`$case = 'ternary'`. The heating groups, source inputs, options and
constraints match the limited search. Exact enumeration requires 2,187
annual simulations and about 44 GB of saved evidence on the example host.
Allow similar execution time for a full replay. Use `--workers` to set
the number of concurrent trials as described in the study guide.

Append a local link fragment to open a preset, for example
`Performance.html#branches/energy` or
`Performance.html#seasonal-zones/comfort`. The first uses the
energy-first decision, the second minimizes primary discomfort under
the uniform design's electricity cap. The dwelling links also accept
`common`, `independent`, `higher`, `primary` and `both` for the three
air-speed objectives and two protection settings. The five-section
example has a `conflict` preset. Use `regret` for uncertain priorities.
These fixed entry points do not load arbitrary files or change any study.

### Matched equipment

With the same normalized building, EPW and engine as above, prepare a new
directory for the AC026 alternative. Use `low-static-full` in place of
`low-static` to match the three-temperature `ternary` run.

```powershell
python benchmarks/optimization/zoned.py "$root/alternate-control" --low-static
$case = 'low-static'
$study = @("$root/alternate-control/$case.json", '--annual', "$root/alternate-control/$case-config.json",
           '--model', "$root/swiss-inputs/building.json", '--epw', "$root/swiss-inputs/Zurich.epw",
           '--energyplus', $engine)
bsa optimize @study --out "$root/$case"
bsa optimize @study --verify "$root/$case"
python benchmarks/optimization/check.py "$root/$case" "$root/alternate-control/$case.json"
$pair = @('--alternative-roomair', "$root/$case", '--indoor-height-model', "$root/swiss-inputs/building.json")
bsa reselect "$root/binary" @pair
bsa reselect "$root/binary" examples/optimization/dwelling-regret.json @pair
bsa reselect "$root/binary" examples/optimization/dwelling-pressure.json @pair
python benchmarks/optimization/compare.py "$root/equipment.html" low-static binary --building "$root/swiss-inputs/building.json"
```

Of 256 system and control choices, 128 passed the performance policy.
The FDXM mounting constraint excluded 64 of those. The remaining 64 AC026
choices require site review. The illustrative weighted choice was AC026
C00110 at 13,535.31 kWh and 2,158 awake room-hours outside the primary
band or unavailable. Minimax regret chose AC026 C00106 at 13,512.60 kWh
and 2,170 room-hours. A 5 Pa reserve left no eligible choice. The calculated
minimum spare was 4.365 Pa at the assumed 25 Pa design point. See the
[comparison limits](../../docs/optimization/STUDIES.md#compare-equipment-and-controls-together)
before interpreting these results. The viewer links to separate original
runs and shows the paired study when both catalogues and the survey are supplied.

With three heating options in each room, the `ternary` and
`low-static-full` studies match on 2,187 settings per family. Their joint
ranking covers 4,374 combinations already counted in the source studies.
128 passed the original checks. The installation screen left 64 AC026
choices requiring field review. The weighted choice was AC026 C02103,
identified as C04206 in the joint ranking. The 5 Pa reserve again left no
eligible choice.

### Protecting individual rooms

Use the same `$pair` with
`bsa reselect "$root/binary" examples/optimization/dwelling-protect.json @pair`.
The viewer also exports the [per-room condition](../../docs/optimization/STUDIES.md#protect-each-room-against-a-reference-design).
For the joint and AC026 examples the displayed differences initially use
uniform heating at 23°C, C00128 in the AC026 study. Changing the display
reference leaves the protection reference fixed. All rooms keep the
original 80% minimum comfort fraction at both speeds.

| Added condition while minimizing electricity | Eligible | AC026 ID | Annual kWh | Primary outside or unavailable room-hours |
| --- | ---: | --- | ---: | ---: |
| Primary total at most 2,170 | 5 | C00106 | 13,512.60 | 2,170 |
| Every room at least as comfortable at 0.1 m/s | 4 | C00110 | 13,535.31 | 2,158 |
| Every room at least as comfortable at both speeds | 1 | C00128 | 13,573.06 | 2,170 |

In C00106, Z005 loses 13 comfortable hours, offset by gains of 4 and 9
in Z003 and Z006. C00110 saves 37.75 kWh relative to uniform heating and
reduces primary discomfort by 4 and 8 hours in Z003 and Z006. The other
five rooms retain their primary counts. At 0.2 m/s, Z003 and Z006 lose 19
and 24 comfortable hours. The stricter two-speed condition thus changes
the decision. The exported viewer conditions and read-only MCP decisions
agreed on all three rows.

### Heating and cooling together

Generate the separate AC026 studies once and run each in its own new
directory. The commands below use the original building, EPW and engine from
the [matched comparison](#matched-equipment). They can require several
hours and about 70 GB of local evidence. Reduce the worker count for hosts
with limited memory.

```powershell
python benchmarks/optimization/zoned.py "$root/seasonal-groups" --seasonal
foreach ($case in 'cooling-check','seasonal','seasonal-zones') {
  $study = @("$root/seasonal-groups/$case.json", '--annual', "$root/seasonal-groups/$case-config.json",
             '--model', "$root/swiss-inputs/building.json", '--epw', "$root/swiss-inputs/Zurich.epw",
             '--energyplus', $engine, '--workers', 8)
  bsa optimize @study --out "$root/$case"
  bsa optimize @study --verify "$root/$case"
  python benchmarks/optimization/check.py "$root/$case" "$root/seasonal-groups/$case.json"
}
python benchmarks/optimization/compare.py "$root/seasonal.html" seasonal-zones seasonal cooling-check --building "$root/swiss-inputs/building.json"
```

All three use 22.8 or 23°C heating. The initial ten trials used uniform
heating and uniform cooling at 24, 24.5, 24.75, 25 and 25.5°C. Three met
both speed checks. With heating at 23°C, moving cooling from 24.5 to 24°C
reduced primary outside or unavailable room-hours from 2,170 to 1,429
and increased electricity from 13,573.06 to 13,829.56 kWh. With cooling
at 25.5°C, Z005 and Z007 failed the primary comfort floor. Their performance
motivated the next group assignment.

* `seasonal` permits individual heating and one cooling setpoint chosen
  among the three temperatures that kept a feasible uniform trial. It
  covers 384 choices.
* `seasonal-zones` gives Z005 and Z007 a shared cooling control and the
  other five rooms a second control. Both groups can use any of the
  original **five** cooling temperatures, including the two excluded
  from the narrower test. With seven binary heating decisions, this
  gives 2⁷ × 5² = 3,200 choices. Other room partitions and intermediate
  controller settings remain outside this grid.

The independent checker reconstructs the setpoints from the variable
mapping, joins each room to the schedule and checks the number, minimum
and maximum of all 8,760 hourly native SQL values per room and mode.
The thermostat examples assume these setpoints can be implemented. Actual
controller resolution, sensor accuracy and deadbands require confirmation.

### Value of separate controls

The 384-choice example uses three cooling temperatures. To isolate the
value of separate setpoints with all five cooling temperatures available,
start from the 3,200-choice study and impose only equality of the recorded
option IDs. The viewer has controls to link the seven heating variables,
the two cooling variables, or both. The four comparison buttons minimize
primary outside or unavailable room-hours under the recorded electricity
of C00896. Ties use electricity. The reference uses 23°C heating and 24.5°C
cooling throughout. No installation costs enter this comparison.

```powershell
bsa reselect "$root/seasonal-zones" examples/optimization/dwelling-uniform-cooling.json --compare-to C00896 --indoor-height-model "$root/swiss-inputs/building.json"
python benchmarks/optimization/controls.py "$root"
```

The [independent check](controls.py) reads the actual zone schedules,
groups them by temperature and recomputes each selection. It needs all five
completed AC026 studies under the same parent, with `cooling-check`,
`seasonal`, `seasonal-zones`, `low-static` and `low-static-full` as
directory names. It also compares the input IDF, plan, zone rows, failures
and complete recorded metrics wherever control settings coincide.
Run the per-study checker and full engine replay as well.

The final grid gave 800 performance passes and 53 designs on the original
front. The original weights selected C00111 at 13,787.62 kWh and 1,433
primary room-hours. Imposing the C00896 electricity ceiling changes the
question. The four restricted catalogues overlap.

| Heating groups | Cooling groups | Choices | Original passes | Within cap | Selection | kWh | Primary room-hours | Higher-speed room-hours |
| ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| 1 | 1 | 10 | 3 | 2 | C00896 | 13,573.06 | 2,170 | 2,511 |
| 7 | 1 | 640 | 160 | 128 | C00878 | 13,535.31 | 2,158 | 2,554 |
| 1 | 2 | 50 | 15 | 11 | C01408 | 13,540.93 | 2,085 | 2,647 |
| 7 | 2 | 3,200 | 800 | 623 | C00743 | 13,565.14 | 1,866 | 2,762 |

C00743 uses 22.8°C heating in Z003, Z004 and Z006, with 23°C elsewhere.
Cooling is 24°C in Z005 and Z007 and 24.5°C elsewhere. Relative to C00896,
annual use fell by 7.92 kWh. Primary discomfort fell by 304 room-hours
(14.0%), including improvements of 135 and 175 hours in Z005 and Z007.
Z004 lost 18 comfortable hours. At 0.2 m/s the whole-building count rose
by 251 room-hours. The 7.92 kWh difference is a modeled comparison under
the given assumptions. Its size does not establish field savings.

The checker matched 650 pairs of actual temperature assignments across
the four comparisons with `seasonal-zones`. There are overlapping pairs.
All agreed on complete metrics, failures, score, eligibility, zone rows
and room plans. In 386 pairs the IDF bytes were identical. In 264 pairs
the shared thermostat and named room overrides differed. The checker
requires the exact expected constants and bindings for each zone and
compares the remaining IDF content after resolving these references.

### Balancing the two speed outcomes

Apply the same cap and minimize the two **separate** building totals.
Eight designs are nondominated. The lower bounds of 1,866 and 2,511
room-hours are attained by different designs. Define the loss at each
speed as the count above that speed's lower bound.

| Decision | Choice | kWh | Primary | Higher speed | Larger loss |
| --- | --- | ---: | ---: | ---: | ---: |
| Best primary total | C00743 | 13,565.14 | 1,866 | 2,762 | 251 |
| Smallest larger loss | C01390 | 13,504.95 | 2,062 | 2,681 | 196 |
| Best higher-speed total | C00896 | 13,573.06 | 2,170 | 2,511 | 304 |

For a weighted average, let `w` be the share on the higher speed. Comparing
every pair of lines gives C00743 below `w = 304 / 555` and C00896 above it.
They tie at the boundary (about 54.77%). The other six designs, including
the minimax regret choice, never win under positive weighted sums. The
independent rational bounds, CLI and MCP agreed. All 99 integer percent
positions in the viewer matched direct minimization.

C01390 raises Z004 heating to 23°C and raises cooling from 24.5 to 24.75°C
in the five-room group relative to C00743. Its primary and higher-speed
losses are 196 and 170 room-hours. Minimizing the worse **absolute** total
instead selects C00896. If each room can independently take either speed
for the full year, minimizing the worst total over 128 assignments gives
C00878 at 2,763 room-hours.

### Electricity needed to protect each room

With the cap and no primary room worse than C00896, four choices remain.
C00878 minimizes both energy and primary discomfort among them. With
protection in every room at both speeds, only C00896 remains.

To retain the aggregate gains of C00743, the viewer offers two further
comparisons. Each protects every room at 0.1 m/s against C00896, releases
the original electricity cap, and minimizes annual electricity. The
second bound applies to the sum of all rooms at the higher speed.

| Viewer link suffix | Primary limit | Higher-speed limit | Eligible | Choice | kWh above C00896 | Actual primary / higher-speed |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| `#seasonal-zones/protect-cost` | 1,866 | — | 37 | C00750 | 3.67 | 1,863 / 2,774 |
| `#seasonal-zones/protect-totals` | 1,866 | 2,762 | 4 | C00751 | 19.97 | 1,848 / 2,625 |

Restoring the C00896 cap makes both requests infeasible. With the other
requirements retained, the energy gap is the difference shown above.
These results are specific to the discrete grid. See [the commands and
reference decisions](../../docs/optimization/STUDIES.md#balance-the-two-speeds-or-protect-every-room).

### Air speed and comfort

Returning to the smaller `seasonal` example, 160 of 384 designs passed, including 24 on the original
front. In the viewer, cap electricity at the exact consumption of C00256
(23°C heating and 24.5°C cooling throughout, 13,573.06 kWh displayed).
Of 128 remaining choices, the following minimize the specified total,
then electricity. All totals include unavailable awake hours.

| Speed assumption | Choice | kWh | Room-hours at 0.1 m/s | At 0.2 m/s | Sum of room maxima |
| --- | --- | ---: | ---: | ---: | ---: |
| Primary, 0.1 m/s | C00238 | 13,535.31 | 2,158 | 2,554 | 2,763 |
| One common speed, worse total | C00256 | 13,573.06 | 2,170 | 2,511 | 2,775 |
| Independent speed in each room, worse total | C00238 | 13,535.31 | 2,158 | 2,554 | 2,763 |

The direction of the choice changes with the [speed assumption](../../docs/optimization/SEARCH.md#air-speed-scenarios).
Protecting each room individually against C00256 at the primary speed
leaves 36 choices before the cap and four with the cap. At both speeds
only C00256 remains, with or without the cap.
All eight decisions exported for this study were checked with the MCP
worker. For the derived comfort measures, an independent calculation
enumerated the 128 room speed assignments of the returned designs.

### Controller resolution and hourly speed

The [command checker](controller.py) reads the simulated temperatures in
each zone. First restrict the existing `seasonal-zones` results to grids
with origin 0°C. Keep the C00896 electricity cap, even if the reference
itself is unavailable. Choose the least primary discomfort and break ties
by electricity. For the last column, minimize the larger gap to the two
best comfort totals among the eligible trials for that row.

| Step | Combinations | Passed | Within cap | Primary choice | kWh | Primary | Higher speed | Minimax gap choice |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |
| All options | 3,200 | 800 | 623 | C00743 | 13,565.14 | 1,866 | 2,762 | C01390 |
| 0.1°C | 2,048 | 384 | 271 | C00743 | 13,565.14 | 1,866 | 2,762 | C00743 |
| 0.25°C | 25 | 15 | 11 | C01408 | 13,540.93 | 2,085 | 2,647 | C00896 |
| 0.5°C | 16 | 8 | 5 | C00896 | 13,573.06 | 2,170 | 2,511 | C00896 |
| 1°C | 4 | 2 | 1 | C02048 | 13,456.55 | 2,300 | 2,791 | C02048 |

The 0.1°C grid excludes 24.75°C. The 0.25°C and 0.5°C grids exclude
22.8°C. The 1°C grid also excludes 24.5°C. No temperatures are rounded.
The [half-degree filter](../../examples/optimization/dwelling-available.json)
uses the original commands. New setpoints need a separate run. From the
same survey, weather, equipment and engine, prepare these three studies.

* `half-degree` varies seven independent heat controls over 22.5 and 23°C
  and two cooling controls over 24 to 25.5°C in 0.5°C increments.
* `targeted` adds 23.5°C to the heat choices. It keeps Z007 independent,
  gives Z003 and Z006 a common command and groups the other four rooms.
  It keeps the same two cooling groups. This test changes both the heat
  grouping and available commands. Neither new grid contains the other.
* `room-cooling` gives the five remaining rooms separate 24.5 or 25°C
  options, keeping Z005 and Z007 together at 24 or 24.5°C. Z007 can heat
  to 23 or 23.5°C. Z003 and Z006 can heat together to 22.5 or 23°C.
  The other four rooms stay at 23°C. These [controller limits](../../docs/energy/ROOMAIR_OPTIMIZATION.md#restrict-commands-by-thermostat-group)
  give eight binary decisions. Tying the five cooling commands leaves
  16 combinations for a comparison with identical choices in all other
  respects. This also gives 16 matches with `targeted`.

```powershell
python benchmarks/optimization/zoned.py "$root/controller-study" --controller
python benchmarks/optimization/zoned.py "$root/targeted-inputs" --targeted
python benchmarks/optimization/zoned.py "$root/room-cooling-inputs" --room-cooling
foreach ($case in 'half-degree','targeted','room-cooling') {
    $src = if ($case -eq 'half-degree') { 'controller-study' } else { "$case-inputs" }
    $job = @("$root/$src/$case.json", '--annual', "$root/$src/$case-config.json",
             '--model', "$root/swiss-inputs/building.json", '--epw', "$root/swiss-inputs/Zurich.epw",
             '--energyplus', $engine, '--workers', 4)
    bsa optimize @job --out "$root/$case"
    bsa optimize @job --verify "$root/$case"
    python benchmarks/optimization/check.py "$root/$case" "$root/$src/$case.json"
}
python benchmarks/optimization/controller.py $root --room-cooling
python benchmarks/optimization/compare.py "$root/Controllers.html" seasonal-zones half-degree targeted room-cooling `
    --building "$root/swiss-inputs/building.json" `
    --hourly seasonal-zones --hourly half-degree --hourly targeted --hourly room-cooling
```

Each new study uses a separate brief with 23°C as its heat reference.
The checker compares resolved thermostat bindings, complete room schedules,
plans and results wherever the same temperatures were simulated. The
additional [hourly decisions](../../docs/optimization/STUDIES.md#test-independently-varying-speeds)
use the original SQL temperature and humidity histories. The viewer
reconstructs only eligible trials and the baseline for the requested
`--hourly` cases. The CLI and MCP check the full recorded catalogue.
For the common reference, 3,285 awake hours and an 80% target allow
657 deficits per room. Passing both constant-speed tests can still leave
more than 657 hours in which at least one of the two tests fails.
These are hypothetical command and comfort scenarios. Verify available
setpoints, minimum deadband, control granularity and measured air speeds
before applying them to a building.

### How much electricity does a stronger comfort guarantee need?

In `seasonal-zones`, the reference C00896 failed the added hourly test
in Z005 and Z007. It could withstand **110 hours** at the alternate speed
in each room, regardless of when they occur. With the same electricity
cap, C00743 protected **285 hours**. For unrestricted switching, Z004
and Z007 still exceeded the 657-hour limit. Z007 had 372 deficits at
0.1 m/s, 466 at 0.2 m/s and 159 shared hours. Their union had 679
hours, or 22 too many. None of the 800 original passes met the new
80% requirement. Even without the cap, the best worst-room score
was 79.36% (C00129).

To price the allowable duration, hold the original electricity cap and
choose the least electricity among designs that guarantee the requested
number of hours. Use primary discomfort for ties. The least expensive
design remains optimal until the requested duration exceeds its allowance.
The table gives all switches for integer durations from 0 through 3,285.

| Required allowance per room (h) | Selection | Electricity (kWh) | Primary (room-hours) |
| --- | --- | ---: | ---: |
| 0–17 | C02881 | 13,100.31 | 3,848 |
| 18–28 | C02882 | 13,115.01 | 3,831 |
| 29–34 | C02890 | 13,139.96 | 3,819 |
| 35–39 | C02761 | 13,150.64 | 3,691 |
| 40 | C02637 | 13,229.90 | 3,361 |
| 41–90 | C02113 | 13,274.80 | 2,646 |
| 91–110 | C02114 | 13,289.95 | 2,626 |
| 111–264 | C01989 | 13,354.07 | 2,318 |
| 265–271 | C01997 | 13,380.40 | 2,307 |
| 272–285 | C01998 | 13,396.70 | 2,293 |
| 286–3,285 | No feasible design | — | — |

At 285 hours, C01998 used 296.39 kWh more than the energy minimum and
176.36 kWh less than C00896. C00743 cost an additional 168.44 kWh over
C01998 for 427 fewer primary room-hours at the same allowance. These
differences result from the setpoints. The sensitivity calculation itself
leaves the original fan power and temperature histories fixed.

```powershell
bsa reselect "$root/seasonal-zones" examples/optimization/dwelling-hourly-cost.json
python benchmarks/optimization/speed_audit.py "$root/seasonal-zones" --viewer "$root/Controllers.html"
```

The [audit](speed_audit.py) reuses only the room-air PMV and PPD kernel.
It orders native measurements independently by field, room and calendar,
then sorts hourly increases and sums each prefix to check all 3,286 budgets
for each room. With `--viewer`, it compares every selectable trial and the
baseline. Run the full simulation and `check.py` checks separately.
To open a time limit directly, use `Controllers.html#seasonal-zones/hours-285`.

### New half-degree commands

The new grid yielded 32 original passes, including 21 under the annual
reference electricity. The best primary result under the cap was C00623.
It used 13,539.66 kWh with 1,825 and 2,826 room-hours of discomfort.
Against the reference this saved 33.40 kWh and 345 primary room-hours,
with 315 additional higher-speed room-hours. The minimax regret choice
C00751 used 13,481.94 kWh with 2,135 and 2,755 room-hours. Its largest
gap was 310 room-hours. Both heat Z003 and Z006 to 22.5°C and the other
rooms to 23°C. Only C00623 lowers Z005 and Z007 cooling to 24°C.
Neither the new grid nor the original one could guarantee 80% in every
room under unrestricted hourly switching.

The independent check of the four grids compared 188 pairs of matching
physical assignments, counting overlaps across pairs of studies.
For 152 pairs the input IDF files were identical. In the remaining
36 pairs, expanding the constant thermostat names produced identical
inputs. Room tables, plans, metrics, scores, failures and feasibility
agreed on every pair. The counts come from `controller.py --room-cooling`.

### Limiting the effect of a shared cooling command

In `targeted`, 96 of the 432 choices passed the original tests. Eighteen
also met the 80% threshold under arbitrary switching, and two remained
under the annual reference energy. The peak demand and annual electric
meter came from the original temperature simulations in each case.
The hourly speed check reused those histories.

| Objective under the new room threshold | Choice | kWh | Primary | Higher speed | Worst room |
| --- | --- | ---: | ---: | ---: | ---: |
| Minimize primary discomfort under the cap | C00236 | 13,417.12 | 2,204 | 2,874 | 81.31% |
| Reduce primary discomfort and minimize electricity | C00129 | 13,583.68 | 1,776 | 2,682 | 81.28% |
| Reduce both totals and minimize electricity | C00132 | 13,674.81 | 1,811 | 2,438 | 81.28% |

The last two rows remove the electricity cap. Each requested improvement
must reduce the corresponding fixed-speed total by at least one room-hour
relative to the uniform 23/24.5°C reference at 13,573.0646 kWh and
2,170 / 2,511 room-hours. The primary-only result used 10.62 kWh above
the cap. Requiring both totals to decrease took 101.74 kWh above it.
The 24.5°C and 25°C shared commands for five rooms put the annual meter
on opposite sides of the cap. This motivated the separate commands in
`room-cooling`.

```powershell
$e = 'examples/optimization'
bsa reselect "$root/room-cooling" "$e/dwelling-hourly-comfort.json" `
    --also "$e/dwelling-hourly-gains.json" --compare-to C00001
```

For the matched comparison, open
`Controllers.html#room-cooling/shared-five` and
`Controllers.html#room-cooling/hourly-comfort`. Both require a minimum
room fraction of 0.8 under adverse switching and the same electricity cap.
Only the equality restriction on the five cooling commands changes.

In `room-cooling`, all 256 passed the original tests. Sixty-four also
met the hourly floor and 42 kept the electricity cap. The two search
spaces differ. To isolate the effect of separating cooling commands,
compare the 16 tied choices with the full 256 within this study.

| Objective under the new room threshold | Choice | kWh | Primary | Higher speed | Worst room |
| --- | --- | ---: | ---: | ---: | ---: |
| Shared command, primary under cap | C00251 | 13,417.12 | 2,204 | 2,874 | 81.31% |
| Separate commands, primary under cap | C00131 | 13,561.99 | 1,814 | 2,672 | 81.28% |
| Reduce primary discomfort and minimize electricity | C00123 | 13,438.80 | 2,169 | 2,885 | 81.31% |
| Reduce both totals and minimize electricity | C00148 | 13,608.56 | 1,935 | 2,478 | 81.28% |

The shared case had two choices left. Separating the commands lowered
the best primary total under the cap by 390 room-hours at a cost of
144.87 kWh relative to C00251. Against the **uniform reference**, C00131
reduced primary discomfort by 356 room-hours (16.4%) and used 11.07 kWh
less (0.08%). Its higher-speed total rose by 161 room-hours. C00123
improved the primary total by just one room-hour. Both differences
warrant caution when applying simulated results to the field.

With both fixed-speed totals required to improve, the minimum was
**35.50 kWh above the reference**. Holding the five commands equal in
this grid requires 101.74 kWh above it. Compare the unrounded values
when calculating the difference of 66.25 kWh.

### How many common setpoints retain all three choices?

Use the three independent decisions below. In the viewer,
`Controllers.html#room-cooling/groups-comfort`, `groups-improve` and
`groups-gains` apply the same partition to each respective priority.
The individual decisions can also be loaded with the prefix
`hourly-` instead of `groups-`.

```powershell
$e = 'examples/optimization'
bsa reselect "$root/room-cooling" "$e/dwelling-hourly-comfort.json" `
    --also "$e/dwelling-hourly-improve.json" "$e/dwelling-hourly-gains.json"
```

| Choice | Z001 | Z004 | Z002, Z003 and Z006 | Z005 and Z007 |
| --- | ---: | ---: | ---: | ---: |
| C00131 | 25 | 24.5 | 24.5 | 24 |
| C00123 | 24.5 | 25 | 25 | 24 |
| C00148 | 25 | 25 | 24.5 | 24 |

Entries are cooling setpoints in °C. The last pair had its own shared
command throughout. Of the other five rooms, only Z002, Z003 and Z006
have identical temperatures in every row. Three distinct sequences
therefore require at least three groups among the five. These three
groups suffice. Adding the existing pair gives **four cooling command
groups** for all seven rooms. The three rows are alternative annual
settings. They do not describe a time schedule. Heating still varies
independently of these groups.

The viewer enumerates all partitions of the five rooms and counts the
partitions retaining each selected ID. We checked all 156 decisions
against CLI and MCP replay with `equal_choices` and against a separate
enumeration on the actual temperatures. Each priority had a unique
optimum. The only three-group partition retaining all three worked with
this additional entry in each of the decision files.

```json
{"equal_choices": [["cooling.Z002", "cooling.Z003", "cooling.Z006"]]}
```

| Groups among the five | Partitions | Keep C00131 | Keep C00123 | Keep C00148 | Keep all |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 0 | 0 | 0 | 0 |
| 2 | 15 | 1 | 1 | 1 | 0 |
| 3 | 25 | 7 | 7 | 4 | 1 |
| 4 | 10 | 6 | 6 | 4 | 3 |
| 5 | 1 | 1 | 1 | 1 | 1 |

This concerns command values. It leaves thermal zones, individual room
sensing, thermostatic response, capacity and ductwork unchanged. Check
controller compatibility, installed cost and real operation separately.

### Review drawings

The optical selection C00014 and robust air selection C00023 were reopened
from their IFC files and drawn with the existing [air sheet workflow](../../docs/bim/MODEL_EXCHANGE.md).
Both runs used the original `air.brief` object and frame. Plan replay checked
the editable DXF, schedules, indexed details and bound A3 PDFs. All seven
pages received a visual check. The thermal example had five duct inlet
sections, ten paired interfaces and 24, 15 and 12 L/s at its terminals.
The stress example had three duct inlets, six paired interfaces and 45
and 55 L/s. These drawings cover supply distribution only. Native DWG
plotting, equipment clearance and construction approval remain outside
the study.

To include these optional drawing links in the viewer, create each set
under `review/integrated` or `review/robust` beside the corresponding
study with `bsa readback plan ... --adapter ifc --details`. Use
`review/integrated-brief.json` or `review/robust-brief.json` for the
extracted brief. Run `bsa readback verify-plan` with matching inputs
and options. Then add `--sheets` when generating the viewer. The links
are suppressed if the interactive preference selects a different trial.

For `branches`, use the same convention with `review/branches`. To include
the second [energy-first decision](../../examples/optimization/energy-first.json),
take the IFC path from `selection_evidence.paths.model` relative to the study.
Use the same brief in `review/energy-first-brief.json`, issue and replay the
plan under `review/energy-first`, then add `--energy-first-sheet`. The viewer
checks both drawings against the corresponding measured models.
Each of the two independently sized selections was checked on four A3
pages and replayed from its own bound IFC with the plan verifier.

Link checked two-floor IFC, SketchUp and Blender deliveries from
[the dwelling workflow](../../docs/energy/ROOMAIR_DELIVERY.md) using
`--dwelling ternary dwelling-ternary`. The first name is the study and
the second a sibling directory containing the completed delivery. A
different assignment, room schedule, flow, pressure or mounting verdict
prevents the link. Supply `--building` with the original survey.
When a delivery includes `--book`, the viewer also checks the combined
PDF inventory, zone values, installation decisions and section references
before linking the equipment schedules, sections and room CSV.

For a different decision on the same annual study, pass the local candidate
ID as well. For example, `--dwelling seasonal-zones@C00743 comfort-book`
links a delivery made from `seasonal-zones/C00743`. Repeat `--dwelling` to
include several choices. The viewer shows links only for the exact source study and candidate
on screen. A study's default PDF cannot stand in for another candidate,
even with the same equipment and layout. Issue and verify each set from
its own evidence directory. A performance pass can still carry an
installation hold.

### Offline reading copy

For a smaller handoff, replace the HTML output with a new ZIP in the same
workspace and add `--reading-copy`. Supply the same study names and optional
drawing bindings you would use for the [comparison](#review-drawings).

```powershell
python benchmarks/optimization/compare.py "$root/Study.zip" seasonal-zones `
    --building "$root/swiss-inputs/building.json" `
    --dwelling seasonal-zones@C00743 comfort-book --reading-copy
```

Extract the full ZIP before opening `Performance.html`. The interactive
comparison includes the observations and any supplied survey outlines.
Only bound coordination PDFs, associated room CSVs and installation
records travel with it. A sibling PDF can be included with
`--summary-pdf "$root/Decision.pdf"`. Add `--full-html "$root/Full.html"`
to create the project view with original evidence links in the same pass.
The briefing is supplied by the
author and takes no part in scoring. Check the contents before sharing.
`inventory.json` lists the study digests and the hash of every other
file in the archive. To replay an exported decision, use the matching
original project with the native files and the BSA CLI or MCP worker.
