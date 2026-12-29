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
| Swiss Dwellings, seven served rooms | 12 | 2 | 2 | C00008 |
| Three heating groups, extra comfort constraint | 27 | 4 | 3 | C00003 |
| Individual heating, three temperatures, limited search | 36 of 2,187 | 17 | 6 | C00034 |
| Individual heating, two temperatures, exact search | 128 | 64 | 8 | C00110 |

Eight grids were exhausted. Only the 36-trial search stopped at its budget.
The nine studies have 435 evaluations, including overlaps. Baseline and
selected trials were recalculated during each run. Full replay subsequently
recalculated all 435 evaluations. The separate checker agreed on all nine
fronts.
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
accepts `integrated`, `swiss`, `robust`, `air-current`, `coupled-current` and
`annual-current` for the other examples. Supply the matching original survey
to include its room polygons. The integrated view reads the actual lighting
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

The generated `ternary.json` and `ternary-config.json` allow a full
cross-check of the 36-trial search. Use the same commands with
`$case = 'ternary'`. The heating groups, source inputs, options and
constraints match the limited search. Exact enumeration requires 2,187
annual simulations and about 44 GB of saved evidence on the example host.
Allow similar execution time for a full replay. Use `--workers` to set
the number of concurrent trials as described in the study guide.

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
