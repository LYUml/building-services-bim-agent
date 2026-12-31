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

The office template uses one shortest path per exit and up to two layouts
per assignment. Supply keeps up to three layouts per feed count. For water
and power the template keeps every resulting layout on floors with at most
four rooms, with at most three candidate sources and two layouts per
assignment. On five- and six-room floors one feed cannot serve every room.
The study keeps up to 81 layouts for each of the two- and three-feed groups.
Either way each water or power plane contains at most 162 layouts. A better
route can exist outside this set.

The input review shows how many layouts survive each limit. Its `limits`
record gives upper bounds on the unscreened product, annual jobs, issued
models and hydraulic checks. For example, on the four-room test floor
the upper bound of 170,772,624 combinations falls to 77,004,048 after
service checks and 19,251,012 after coordination. The annual upper bound
of 162 falls to 42 distinct inputs. The engineering checks run on the
issued models, never once per combination. The reported work counts
describe one run. A separate native verification repeats the checks.

New profiles use the [smaller decision table](#compare-more-water-and-power-routes).
Verification regenerates the original sampling and shortlist settings
of older profiles. The default decision minimizes worst regret within
the admitted candidates. To change assumptions or use a small route
budget, copy the generated inputs outside the evidence folder and run
the explicit workflow below. For the original utility limit, set
`routing.layouts_per_source_count` to 2 in both `water` and `power`.
The workflow keeps explicit service limits unchanged.

## Check fixed connection locations first

If you have a services brief and an annual air problem, screen their
connection boxes before running EnergyPlus or generating routes. This
also works with the `brief.json` and `air.json` prepared by the office
profile. Keep the two studies in separate directories.

```powershell
$screen = @(
  'examples/routing-site/office.ifc',
  '--brief', 'examples/optimization/office-services.json',
  '--air', 'examples/optimization/office-annual-distribution.json',
  '--prepare-only'
)
bsa optimize-building @screen --out runs/connections
bsa optimize-building @screen --verify runs/connections
```

The MCP tools `bsa_optimize_building` and
`bsa_verify_building_optimization` take `model`, `brief`, `air` and
`prepare_only=true` with `out` or `run_dir`. Omit saved annual studies,
weather, lighting files and engine paths in this mode. Using
`--profile office --prepare-only` still prepares the office inputs.

The screen reopens the source IFC and measures room and obstacle solids.
It rebuilds each level from the declared positions, box sizes and duties.
The power network must cover every air zone. A transit space for water
requires no water terminal. For each combination of service levels the
screen tries one of the available sources per service, then one terminal
per service in each room that needs it. Each group keeps its largest
minimum separation. The tightest group bounds the whole combination.
The best bound across combinations is an upper limit for these assumed
connection boxes. All services must use their selected levels consistently
across rooms.

In `report.html`, expand a limiting group to see the service, endpoint
and box coordinates in the routing frame. `connection-limits.json` and
`connection-limits.csv` record the number of tuples checked and the
limiting pairs. An unavoidable overlap has a null bound and fails even
at a zero gap. The numerical tolerance is `1e-7` m. The site files hold
the source measurements, coordinate transform, box assumptions and
reachability checks. Verification rebuilds them and compares the saved
files byte for byte. The screen deliberately relaxes the interactions
between groups. Routes, extra feeds, fittings, lighting and access can
tighten the bound. A completed check never selects a design or certifies
the loads, cost, physical installation or regulatory compliance.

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

## Try one more lighting layout by room

For a study of independent opaque rooms, start with the files from
`--profile office --prepare-only`. Make a separate working copy of
`inputs/air.json`. In that copy add this object inside
`distribution.operation.lighting`. The two obstacle IDs below belong to
the four-room example. Replace them with the actual IDs from the routing
site only when ignoring their shadows is appropriate for the comparison.

```json
{
  "room_selection": {
    "method": "fewest_fixtures",
    "boundary": "independent_opaque_rooms",
    "ignore_shadows_from": ["COL2", "OB1"],
    "max_combinations": 24,
    "source": "Synthetic unshaded light boxes. Each room has opaque surfaces and no borrowed light."
  }
}
```

Use the explicit command above with the original IFC, the edited `--air`,
the prepared `--annual`, `--brief` and `--optics` files and the same weather
and IES inputs. The optics file must use
`replace_template_zone_lpd_from_ies_input_watts`. Keep the original
`policy.search.max_evaluations` and `operation.max_simulations` limits in
view. The added layout counts against both. Exceeding the separate
`max_combinations` limit of 1 to 100,000 room products stops the study.
The automatic profile keeps its original catalogue unless you opt in
through these explicit inputs.

The [IFC reader](../../src/bsa/_bim/model_adapters/ifc/optical_scope.py)
requires complete closed IFC4 space solids with matching identifiers.
The whole-file check blocks declared openings including unfilled voids,
doors, windows, curtain walls, virtual boundaries and indicators of
glazing or transparency. An empty signal list cannot establish the
existence or opacity of a physical wall. All measured obstacles still
constrain fixture placement. Every obstacle excluded from optical shadows
must be named. Omit the list on a site with no obstacles. Use a separate
lighting study for daylight, mutual transmission, shades or different
photometry and orientations.

The [selection step](../../src/bsa/_optimization/system_design/room_selection.py)
tests each distinct combination of original room grids. Observations
stay with their own room, dimensions, targets, simulation settings and
points. The procedure rejects failed measurements, enforces the optical
constraints and requires a common supply layout. It prefers fewer lamps,
then more compatible supply layouts, higher minimum point illuminance,
higher minimum uniformity, higher lowest room average and finally source
layout IDs. An original layout can win this step. At most one new layout,
`room_minimum`, joins the original catalogue. The annual and joint searches
can still reject it. Other room combinations have no annual performance
claim.

In a study with admitted annual alternatives, `room-selection.json` and
`ifc-boundary.json` at the building root reproduce the two checked records
under the annual study's `lighting/` directory. Paths in the room record
are relative to the annual study. It identifies each original scene, IES,
Radiance report, sensor table and zone W/m². The joint report separately
identifies the layout in the actual recommendation. The circuit calculation
rebuilds coincident loads. Adding individual room losses would omit the
cross term on a shared feeder.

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

## Compare more water and power routes

Add this optional member to the services brief. The original brief keeps
one CSV row per feasible combination. This mode produces a smaller table
with the same recommendation, per-feed decisions, scenario minima,
cost and energy frontier, and counts of ties at each optimum.

```json
{
  "coordination": {
    "method": "strict_dominance",
    "source": "Check all compatible choices and retain a smaller decision table with witnesses."
  }
}
```

This setting controls comparison after routing. To expand the catalogues,
change the water and power routing limits separately. For example, removing
`layouts_per_source_count` leaves the path and allocation limits in force.
The layer records in `summary.json` distinguish requested limits, tested
route sets, valid sets, and the numbers entering sizing. The annual record
distinguishes the candidate count, simulation ceiling, distinct simulations
and hourly profiles that reached the utility search.

The [comparison](../../src/bsa/_optimization/mep_design/dominance.py)
matches air and power pairs within identical water compatibility sets and
identical air and power feed counts. A substitute must have lower capital
and lower asset present value in **every** scenario. Electricity and both
peaks, on and off booster duty, must be no higher. Water choices must also
agree on feed count, volume, booster power and electricity. With nonnegative
tariffs the substitute stays cheaper under every price case when the other
systems are added. The maximum of the scenario regrets falls too. An
[example](../../tests/test_service_dominance.py) shows why a lower annual
energy total alone would be insufficient. The pump can raise the peak of
a lower-energy layout above its competitor's.

Close comparisons are kept when an advantage could fall inside a reporting
tie after rounding. The recorded guards are ten times the reporting
tolerance at conservative bounds on the corresponding totals. A budget
check compares the actual sum of installed costs against the exact limit.
When the meter values agree, `equal_electricity_count` counts affordable
members of the same replacement group with equal consumption, including
the retained row. These multiplicities apply to counts at the energy
minimum. Any strictly higher energy in that group must exceed the guard.

- `counts.eligible` includes the entire affordable product after clearance
  checks. `counts.retained` is the size of the CSV and chart. Each omitted
  combination has a cheaper replacement. Some retained rows can still be
  dominated. The frontier in `ranking.json` has its usual exact definition.
- `dominance.json` lists air and power pairs in traversal order. `support`
  identifies their ordered compatible water choices. Indexes start at zero.
  The joint number is the pair offset plus the water index plus one,
  counting combinations later rejected by budget. Each `witness` index
  points to a retained choice in the corresponding list. A retained choice
  points to itself. Compare service decisions and geometry across runs, as
  the joint number can change when the catalogue grows.
- `optimality.json` includes an independent full-product census of budget
  passes, objective minima and decisions by feed count. It uses direct
  hourly current sums and checks all compatible combinations in bounded
  blocks. The separate MILP retains every original binary choice. With at
  least 2,048 choices it skips HiGHS presolve on the wide assignment rows.
  Its witness can have the same energy as a cheaper ranked design. That
  witness is rebuilt from the full catalogue even when absent from the CSV.

### Four-room coordination check

On the [four-room IFC test geometry](../../tests/test_office_profile.py)
the office study evaluated 162 air and lighting combinations using 42
distinct annual simulations. The 94 admitted combinations shared 20 hourly
profiles. Holding these fixed and removing only the water and power limits
per source count increased compatible combinations from 35,156 to
19,251,012. The 1,540 retained rows preserved 14 frontier members and
6,696 ties at the minimum electricity use. The full 30,628-column binary
model checked eight objective values. The separate direct census also
matched all 18 groups of feed counts. The geometric and hydraulic replay
covered 20 issued models and 38 water trees.

The minimax choice still had one air feed, one direct water feed and two
power feeds, with 20.55 m of ducts, 21.94 m of water pipe and 13.90 m of
electrical runs. Metered imports including cable losses were 10,447.85
kWh/year and 6.844 kW coincident peak. The reference 20-year present cost
was 66,676.17 XTS. The expanded catalogue produced a second tie at the
minimum worst regret. This is a test using an example climate and rates.

In a linked repeat, the budget was set one floating-point step below the
minimum capital of 7,189.28 XTS. Both calculation and replay rejected all
19,251,012 combinations, issued no models and made no new annual or
hydraulic simulations. Peak process working set across both was about
378 MiB on the test host. The census holds at most 256 × 256 combinations
per numeric block. Total memory still depends on the numbers of distinct
service choices, pairs, supports and retained rows. Closely tied catalogues
can retain every row. Routine regression uses small products.

### Four-room lighting comparison

Using the same synthetic floor, the explicit room selection above tested
24 products of 3, 2, 2 and 2 distinct grids. Sixteen passed the optical
and supply checks. A separate reduction of the 1,026 raw RGB rows at
342 sampled positions across the original scenes found one minimum-count
product under the 500 lx room-average target. A new Radiance calculation
of that product reproduced the four rooms' rays, all three RGB passes
and illuminance tables byte for byte. The lowest room average was
543.50 lx, the lowest point was 370.80 lx and the lowest minimum-to-mean
ratio was 0.682. The IFC had four closed spaces and zero wall records.
The unshaded, opaque-room assumption excludes the shadows of column
`COL2` and obstacle `OB1`.

The exact study used limits of 216 evaluations and 56 annual jobs. Of
216 assignments, 141 reached the utility search on 30 hourly profiles.
The full product check covered 28,876,518 compatible choices. The separate
45,621-binary model checked the eight criteria. Two electrical routes tied
for lowest worst-case regret with the same air and water designs. The
deterministic selection kept `L00001`, `W2-L00001-03` and `E1-L00027-03`.

| Quantity | Original selection | With room selection |
| --- | ---: | ---: |
| Fixtures in room order | 3, 4, 4, 4 | 3, 4, 3, 3 |
| Installed lighting input (W) | 600 | 520 |
| Lighting (kWh/year) | 1,628.40 | 1,411.28 |
| PTAC electricity (kWh/year) | 6,763.12 | 6,838.94 |
| Cable losses (kWh/year) | 7.78 | 7.61 |
| Total import (kWh/year) | 10,447.85 | 10,306.37 |
| Coincident import peak (kW) | 6.844 | 6.809 |
| Installed cost (XTS) | 7,200.78 | 7,136.78 |
| Reference 20-year present cost (XTS) | 66,676.17 | 66,014.31 |

Lower lighting heat gains increased net PTAC electricity in the example
weather. Savings at the import meter were 141.48 kWh/year after the
thermal response and cable losses. These results cover the tested grid
options and generated service trees only.

### Test tighter service clearances

To check how much the joint design relies on one clearance assumption,
add `clearance_checks_m` to the services brief's `coordination` object.
For example, keep the design requirement at 35 mm and add five trials.

```json
{
  "clearance_m": 0.035,
  "coordination": {
    "method": "strict_dominance",
    "source": "Compare stricter cross-service gaps on the same study floor.",
    "clearance_checks_m": [0.04, 0.05, 0.051, 0.06, 0.061]
  }
}
```

Use one to sixteen distinct, finite values in metres, each greater than
`clearance_m`. The design requirement still controls the main ranking and
issued models. The [diagnostic](../../src/bsa/_optimization/mep_design/clearance_study.py)
uses the **original** service catalogues at every requested gap. Filtering
the CSV would miss a layout that lost to a cheaper route at the design
gap but still clears a tighter constraint. Supply ducts and lights count
as one group for separation from water and power. Fixture-to-duct and
obstacle clearances retain their own limits.

The report shows the design gap first and then the additional gaps in
ascending order. `clearance-study.csv` uses persistent air, water and
power IDs. A joint number can mean something different in a new search.
`clearance-study.json` records the original requests, feasible counts,
price minima, ties, alternatives by feed count and the closest marks in
each pair of services. Each trial recomputes regret against its own
feasible price minima. Each selected combination gets a direct box
distance check and a second hourly current and peak calculation. The
previous feasible choice is rechecked against the new gap even when the
trial has no solution.

**Additional trials are comparisons only.** To issue a different level,
put that value in `clearance_m`, remove `clearance_checks_m` and use
`--air-study` with the unchanged annual study in a new output directory.
Run `--verify` on that new study. New air routes, room loads, controls or
weather require a corresponding annual study.

For the four-room lighting example, separate 35, 50, 60 and 61 mm runs
and replays gave the following results. These are distances between
declared reservation boxes. The assumed gaps and prices are illustrative.

| Required (mm) | Eligible | Closest service pair | Minimum (mm) | Import (kWh/year) | Reference present cost (XTS) |
| ---: | ---: | --- | ---: | ---: | ---: |
| 35 | 28,876,518 | Air and power | 40 | 10,306.37 | 66,014.31 |
| 50 | 1,309,680 | Water and power | 50 | 10,306.85 | 66,090.47 |
| 60 | 16,350 | Air and power | 60 | 10,307.41 | 66,117.03 |
| 61 | 0 | No compatible air and power routes | — | — | — |

The 50 mm choice changed the air and power routes. The 60 mm choice
changed water and power again. The separate runs reopened 33 IFCs and
checked 54 water trees in total. Rebuilding every installed, maintenance,
replacement, removal, residual and utility entry with decimal arithmetic
matched all 2,772 cash-flow rows (33 designs, four scenarios and years
0 through 20) to within 0.000001 XTS. An independent reconstruction from the
saved stations, straight runs and lights covered 1,542,024 geometry
triples with 115,506,072 combinations of engineering selections. The
largest achievable gap in this fixed catalogue was 60 mm. The numerical
tolerance of `1e-7` m kept the 40 mm group at 40.00005 mm and excluded
it at 40.00011 mm. This tolerance addresses arithmetic roundoff only.

### Why moving only the runs cannot achieve 61 mm

The four-room office profile retained one terminal per room and service.
Each service independently preferred an available grid point near the
room centre. The air and power choices coincided in plan in all four
rooms. For the only remaining level combination, A/W2/E1, the air box
bottom is at elevation 3.10 m and the electrical box top at 3.04 m.
This leaves 60 mm. Each of the other three combinations has overlapping
terminal boxes. A different intermediate route cannot separate fixed
ends. The example IFC has no existing outlets. The issued
`IfcOutlet.POWEROUTLET` is labelled `Connection reserve only` and represents
a room load allowance. It gives no field location for a socket, cable
drop or final equipment connection.

An independent check across six screens enumerated 816 tuples in 92
source or room groups across 24 level combinations. Reopening 90 issued
IFCs and measuring 1,435 connection reservations found no design above
its bound. For the two-room floor the bound was 290 mm while the
11 issued designs had minimum connection separations of 40 to 60 mm.
The upper limit alone cannot establish an achievable separation.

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
- `combinations.csv`, `ranking.json` and `optimality.json` hold the decision
  table, Pareto set, minima and solver bounds. Check `summary.json` for
  tie counts and `dominance.json` for substitutions when enabled.
- In each issued directory inspect `combined.ifc`, `readback.json`,
  `sections.json`, `clearance.json`, `network.json`, section schedules,
  `quantities.csv`, `costs.json`, `cashflows.csv` and the EPANET evidence.
  Pipe bore, body diameter and clearance reserve are separate. Cable ports
  describe electrical service and carry no volumetric flow.

The output IFC is a coordination model with measured reference obstacles.
It preserves the source file separately. A feasible result covers the stated
tests only. Survey, access, structure, supports, fire, noise, electrical
safety, utility approval and construction detailing remain open.
