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
choice. For the air example it reconstructs flow velocities, bisects the
implicit turbulent Darcy friction equation and walks every terminal path
from the saved exchange. For annual examples it sums the native hourly
facility meter in joules and checks its maximum hourly average power. It also
checks the hourly end-use balance or residential zone aggregates and the
optical sensor tables where applicable. This is a second calculation, not a
replacement for full solver replay. It assumes trusted local run directories.

## Executed results

| Case | Evaluations | Feasible | Nondominated designs | Example selection |
| --- | ---: | ---: | ---: | --- |
| Air, nominal | 72 | 30 | 7 | C00046 |
| Air, three operating scenarios | 72 | 14 | 3 | C00023 |
| Three rooms, fixed ventilation and thermal options | 8 | 8 | 4 | C00002 |
| IFC, pressure and annual controls | 32 | 24 | 12 | C00010 |
| IFC, pressure, annual controls and optical layouts | 48 | 36 | 24 | C00014 |
| Swiss Dwellings, seven served rooms | 12 | 2 | 2 | C00008 |

All six finite grids were exhausted, including the two adaptive searches.
Baseline and selected trials were recalculated during each run. Full replay
recomputed every trial. The independent check above agreed on all six fronts.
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
* The [Swiss Dwellings source and limits](../../docs/energy/ROOMAIR_OPTIMIZATION.md)
  cover two floors and seven served rooms. With the assumed Zurich weather,
  C00008 raised heating from 22.8 to 23°C. Annual electricity rose from
  13,431.34 to 13,584.33 kWh and awake discomfort fell from 2,232 to
  2,140 room-hours. The alternative C00004 at 22°C saved about 563 kWh but
  failed three room comfort checks. Oversizing alternatives retained the
  coil airflow warnings and were excluded by the stipulated warning policy.
