# Choose a coordinated building services design

`bsa optimize-building` compares physical layouts, equipment choices and
operation together. It takes an IFC and a design basis. It returns a
recommended design, alternatives under other priorities, a browser report
and native IFCs with schedules. Its current scope is a common floor of
thermally modelled rooms with ventilation supply trees, optional electric
lighting, cold water branches and single-phase radial power.

## Prepare a small office automatically

Use the office profile for one to six measured, axis-aligned rectangular
IfcSpace solids on one level. Adjacent boxes must share a complete face.
The default study uses the example Chicago weather. Supply a site EPW
with `--epw` when available. The Windows host can use the provisioned
EnergyPlus and Radiance paths. MCP accepts `profile="office"` and
`prepare_only=true` for the input review.

```powershell
bsa optimize-building examples/routing-site/office.ifc --profile office --prepare-only --out runs/office-inputs
bsa optimize-building examples/routing-site/office.ifc --profile office --workers 4 --out runs/auto-office
bsa optimize-building examples/routing-site/office.ifc --profile office --workers 4 --verify runs/auto-office
```

Review `inputs/profile.json` and the four generated input files. The
[profile](../../src/bsa/_optimization/mep_design/office.py) uses the
example schedules, opaque envelope without windows, area-scaled PTAC,
0.5 L/s per square metre intake and 0.1 L/s simultaneous water per room.
Connected kW includes the larger coil input, room fan, plugs and largest
lighting option, rounded up to 0.1 kW. Each room's lighting W/m² uses its
own fixture count and the synthetic IES input watts. All are study
assumptions. The measured model supplies obstacles, room dimensions and
coordinates. Check north and weather suitability separately.

The route generator limits paths per exit, layouts per assignment and
layouts per source count. The default decision minimizes worst regret
within those candidates. To change assumptions, copy the generated inputs
outside the evidence folder and run the explicit workflow below.

## Run from IFC

Use the Windows HVAC installation with the pinned water extra, EnergyPlus
25.2 and Radiance. Set `$engine` and `$radiance` to the executable and binary
directory on the host. Use a new output directory. This example runs 1,088
annual simulations and retains all the SQL evidence. Allow storage for the
full study. Run the verification against the same inputs.

```powershell
$joint = @(
  'examples/routing-site/office.ifc',
  '--brief', 'examples/optimization/office-services.json',
  '--air', 'examples/optimization/office-annual-distribution.json',
  '--annual', 'examples/optimization/annual-config.json',
  '--epw', 'examples/annual-energy/USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw.gz',
  '--energyplus', $engine,
  '--optics', 'examples/optimization/office-layouts.json',
  '--ies', 'examples/lighting/synthetic-1000cd.ies',
  '--radiance-bin', $radiance,
  '--workers', 8
)
bsa optimize-building @joint --out runs/building
bsa optimize-building @joint --verify runs/building
```

An agent can call `bsa_optimize_building` and
`bsa_verify_building_optimization`. Use project-relative input paths.
Executable paths come from the host. The verification operation takes
`run_dir` in place of `out`.

Already ran the [annual office study](DISTRIBUTION.md#add-thermal-operation-and-electric-lighting)?
Use it for new service duties, prices or priorities without copying the
simulation data.

```powershell
$linked = @(
  'examples/routing-site/office.ifc',
  '--brief', 'examples/optimization/office-services.json',
  '--air-study', 'runs/office-year'
)
bsa optimize-building @linked --out runs/linked
bsa optimize-building @linked --verify runs/linked
```

An embedded replay verifies the annual study and the joint search together.
A linked replay checks the inventory and the recorded assignment of every
evaluated air design to an annual trial. It regenerates the route catalogue
and checks the IFC room identities, airflow, units, baseline and option sets.
For each eligible design it reconstructs the fan commands and thermostats.
Only identical lighting loads in every room can share a thermal trial.
The workflow checks each distinct admitted trial against its original SQL,
including its completion evidence, facility peak, end uses, occupied
discomfort, unmet hours and limits. It then reads the circuit meters and
recomputes the joint search. The search stores compact pressure results and
rebuilds full flow records for every issued alternative before IFC readback.

For studies with optical layouts, both modes regenerate each luminaire and
sensor grid. They recalculate room watts from the IES input and check
the recorded placement commands, rays, direct and total light samples,
illuminance tables, thresholds and numerical convergence. The workflow
checks each light's reserved box against the room, obstacles, other
luminaires and the particular supply route. One shared annual trial can
therefore correspond to both rejected and admitted lighting layouts.
The linked check reads the archived files locally and never executes logged
commands. Its illuminance results have the scope of the original room
model. Duct shadows and glare remain outside that model.

This checks consistency of the supplied records. A linked run has no
independent copy of the original unbound template or the solver executable.
Use the original `bsa optimize --verify` command separately to rerun the
linked native simulations. Keep the source study intact throughout.

## Set the design basis

The [annual problem](../../examples/optimization/office-annual-distribution.json)
binds the IFC digest, room identities, selected routing layer, occupancy
targets, fan options and optical constraints. The
[additional services brief](../../examples/optimization/office-services.json)
declares water and power duties by room kind, allowed supply locations,
discrete routing layers, section schedules, clearances and extra unit rates.
Each service generates its own source allocations, terminal positions,
branch trees and routed alternatives. The three services share a coordinate
frame and the same observed spaces. The solver considers every eligible
annual alternative, including options dominated on energy and cost before
the other networks are added.

1. Check approach and connection volumes, measured obstacles and the
   thermal room mapping. The example permits crossing a thermal zone
   boundary where there is no represented wall. Each service uses one
   horizontal plane per design. A source reserves a service interface.
   Riser shafts, vertical drops, plant rooms, supply infrastructure and
   terminal devices beyond those interfaces need separate design.
2. Set simultaneous withdrawals, operating hours and available head.
   Water uses fixed withdrawals, prescribed entry and local losses and
   Darcy–Weisbach pipe losses. Limits cover inlet flow, velocity and
   residual head. The optional upstream booster has a specified head
   increment and wire-to-water efficiency at this duty. For every issued
   tree, EPANET 2.2 independently solves steady flows and pressures with
   a fixed-head source. Real pump curves, demand diversity, storage,
   transient and water quality checks remain open.
3. Set electrical load allowances, nominal voltage, common power factor,
   conductor data, correction factors, protection and permissible voltage
   drop. Every shared section carries the sum of its downstream design
   loads. Each cable includes its path inside intermediate junctions to
   the centre. The source and terminal boxes bound the measured route.
   The hourly load of each room includes its PTAC, lighting and plug
   equipment. An allowance exceeded in any hour rejects the design.
   The hourly model uses average real power at nominal voltage. Subhourly
   peaks, harmonics, fault current, earthing, protection coordination and
   actual cable ratings require project data.
4. Check prices, service lives and [discounting assumptions](COST.md).
   Water and power asset rates extend the original price book under
   separate identifiers. Each tariff scenario adds a water charge and
   real water escalation. Set `policy.capital_budget` for a hard limit
   on installed cost or use `null` for an uncapped study.

## What is optimized

For each hour, import equals the EnergyPlus facility meter plus cable losses
and any upstream water boost. The facility meter already includes the
ventilation fan. The fan and pump have separate upstream supplies. The
zonal power trees serve the room loads only. The solver computes each
shared section's loss from the square of the **sum** of simultaneous
currents times the declared loop resistance. A second calculation evaluates
the hourly currents directly. Demand charges use the largest coincident
hourly import. Cable heat is outside the thermal simulation.

The cost measure includes installed work, maintenance, replacement, removal,
remaining value, water, electricity and demand charges within the stated
scope. Use `policy.criterion` to choose a recommendation.

| Criterion | Decision |
| --- | --- |
| `weighted` | Minimize reference present cost plus `electricity_weight` times annual kWh. Set the weight to zero for pure cost. |
| `minimax_regret` | Minimize the largest difference from that price scenario's best eligible present cost. |
| `capital` | Minimize installed cost. |
| `electricity` | Minimize annual electrical imports. |

The weight has units of present currency per annual kWh. It expresses
additional priority for energy conservation. The energy bill is already
in the cost measure. Constraints on performance and feasible connections
remain in force under every choice. Ties are ordered by reference cost,
energy, installed cost and stable service identifiers.

The [price comparison](../../src/bsa/_optimization/lifecycle/choice.py) used
for both duct studies and joint designs keeps all minimizers under each
price case, then measures each alternative's worst shortfall in present
currency. Every eligible combination must cover every case. A design
dominated in reference cost and annual energy can still win on initial cost
or worst shortfall. The [joint ranking tests](../../tests/test_joint_ranking.py)
check this against a full opportunity-loss matrix. The counts in
`summary.json` include values close to each winner within absolute tolerance
1e−7 or relative tolerance 1e−12. These reporting tolerances do not affect
dominance, price minima or selection.

The three-dimensional clearance test compares the complete reserved
volumes for ducts, pipes, cables, fittings, terminals, sources and lights.
Identical box extents within a discipline share one distance test. A clash
excludes every pair of layouts that owns the conflicting boxes. Marks are
kept separately for the issue records. The search intersects the three
pairwise compatibility tables. A second formulation in
SciPy's HiGHS mixed-integer solver selects one air and power pair and one
compatible water system. It bounds peak demand inside and outside the pump
schedule, imposes the same budget and checks all reported objectives and
price minima against dual bounds. The solver stores a sparse constraint
for each distinct set of compatible water layouts. If numerical tolerance
admits an over-budget solution, the workflow adds a binary exclusion and
solves again. With that water system or a costlier one, no pair that
already exceeds the budget may be selected. The proof records the excluded
price thresholds in `capital_cuts` when needed. The two methods share the
clearance tables. Direct distance checks on the reloaded IFC verify each issued
geometry. A zero solver gap applies only to the supplied finite catalogues.
The routing example uses bounded paths, discretized placement and a limit
per assignment. The procedure can therefore miss a better arrangement
outside the generated set.

## Worked office result

The supplied IFC is a three-zone test floor with five obstacles. The study
uses Chicago weather and synthetic photometry and rates. XTS denotes an
illustrative test currency. No prices are quotations.

| Step | Observed result |
| --- | ---: |
| Air, lighting and operating choices | 50,688 |
| Passed annual, lighting and network checks | 279 |
| Distinct hourly load profiles among these | 22 |
| Water choices retained | 1,200 of 1,440 |
| Power choices retained | 864 of 912 |
| Possible triples of retained choices | 289,267,200 |
| Compatible triples of physical layouts | 720 |
| Eligible combinations of layouts and equipment | 34,560 |
| Nondominated combinations with ties | 84 |

| Priority | Example ID | Installed XTS | Annual kWh | 20-year XTS | Worst regret XTS |
| --- | --- | ---: | ---: | ---: | ---: |
| Reference cost or capital | J0006768 | 5,802.91 | 11,544.54 | 68,302.58 | 121.86 |
| Weight 2 or minimum worst regret | J0006753 | 5,881.58 | 11,531.26 | 68,323.31 | 61.48 |
| Annual electricity | J0003263 | 6,097.48 | 11,519.94 | 68,508.89 | 309.14 |

The reference recommendation under weight 2 has 11 other tied solutions.
Its air, water and power systems each use a single feed. Its 17 lights,
15.40 m of straight ducts, 20.45 m of pipe and 30.47 m of routed cable
come from measured geometry. Annual import includes 21.93 kWh of cable
loss and the original 29.99 kWh supply fan use. The water duty is 0.39 L/s
for two hours every day, or 1,024.92 m³ in the test year. No boost was
needed. Minimum clearance between service groups was 45 mm against the
study's 35 mm target. Reopening the selected IFC checked 66 component
bodies and 46 port pairs. All eight objective checks had zero gap in
this set. The full annual and linked searches were verified separately.

## Review the evidence

Open `report.html` offline. Change the objective, tariff or source counts
to see the alternatives. The table and plot use the recorded choices.
Only alternatives listed in `summary.json` under `issued` have native
geometry and independent hydraulic replay.

- `sources.json`, `brief.json` and `price-book.json` establish the boundary.
- `air.json`, `power.json`, `water.json`, per-layer sites and route lists
  retain decisions and first-stage rejections.
- `combinations.csv`, `ranking.json` and `optimality.json` hold feasible
  choices, the Pareto set, minima, ties and solver bounds.
- In each issued directory inspect `combined.ifc`, `readback.json`,
  `sections.json`, `clearance.json`, `network.json`, section schedules,
  `quantities.csv`, `costs.json`, `cashflows.csv` and the EPANET evidence.
  Pipe bore, body diameter and clearance reserve are separate. Cable ports
  describe electrical service and carry no volumetric flow.

The output IFC is a coordination model with measured reference obstacles.
It preserves the source file separately. A feasible result covers the stated
tests only. Survey, access, structure, supports, fire, noise, electrical
safety, utility approval and construction detailing remain open.
