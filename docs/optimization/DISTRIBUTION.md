# Optimize the supply system from a building

Start with the saved building, a [routing brief](../networks/SERVICE_ROUTES.md),
service requirements, equipment allowances and a [price book](COST.md).
The solver decides which feed points to use, which rooms they serve, where to
put terminals and where to branch. It then compares sizes and pressure
controls on those actual routes. Run an annual model to include interactions
with the conditioned spaces. The quicker duty-bin mode charges supply fans
only.

For a common layout with pipework and cables, use the
[coordinated building search](BUILDING.md). It retains all eligible annual
choices, including designs outside the original Pareto set.

## Run the small IFC study

Use the [HVAC environment](../../locks/hvac-mcp-windows-py312.txt). Choose a new
output under `runs` or in an explicit `BSA_PROJECT_ROOT`. From the repository root
the [office study](../../examples/optimization/office-distribution.json) runs
with the following PowerShell commands.

```powershell
$argsOffice = @(
  'examples/optimization/office-distribution.json',
  '--model', 'examples/routing-site/office.ifc'
)
bsa optimize @argsOffice --workers 4 --out runs/office-services
bsa optimize @argsOffice --verify runs/office-services
bsa reselect runs/office-services
```

The same operations are available to an agent using `bsa_optimize_design`,
`bsa_verify_optimization` and `bsa_reselect_design`. In an MCP session use paths
relative to the selected project. The host supplies executable paths.
Open `report.html`, select the baseline and the alternatives with different feed
counts, and inspect the routes, rejected points and price sensitivity. A click
on a plotted point or a typed candidate ID selects that observation. Add
`?lang=zh` to the local report URL for Chinese labels.

The three-room IFC has five measured obstacles. Three intersect the supply
band. The study serves 51 L/s across three rooms. It prices a connection at
each feed, run lengths between reserved faces, fittings, terminals, controls,
fans, proposed sleeves and fan operating electricity. Pressure budgets,
efficiencies, fitting losses and XTS prices are test assumptions. The
configuration states the excluded upstream scope.

## What was compared

A feed has one initial path. Room paths can share upstream segments. Each tee
has one inlet and two outlets. Every layout includes all target rooms exactly
once. Each supply tree is evaluated once per size schedule, fan and control
combination. A common schedule chooses a section at each segment's accumulated
flow. See [the graph limits](../networks/SERVICE_ROUTES.md).

The solver uses [prescribed withdrawals](../networks/NETWORKS.md) and
recalculates Darcy friction and local losses at the selected flows. Each
fitting K uses the velocity in the departing segment. The common pressure
command covers the critical path, upstream allowance and reserve. Fixed
pressure and pressure reset differ under partial load. The model assumes
balancing of excess terminal pressure and a declared total efficiency.
Flow, velocity, pressure and input-power failures stay in the ledger.

On the office example the default route shortlist gave 264 layouts,
3,168 combinations and 2,507 eligible designs. Raising
`routing.layouts_per_assignment` to 5,000 and
`policy.search.max_evaluations` to 100,000 retained 4,921 layouts and
59,052 combinations with 46,650 eligible. Independent full replay reproduced
the selection and 13 points on the wider objective front. The physical choice
matched the small study. Candidate IDs are local to one ledger.

| Office comparison, wider search | Feeds | Straight duct m | Fan kWh/year | 20-year XTS present cost |
|---|---:|---:|---:|---:|
| Shortest-axis reference C00001 | 2 | 13.35 | 81.859 | 1,300.17 |
| Selected C14373 | 1 | 14.60 | 85.786 | 1,099.98 |

The preference scores present cost plus two XTS per annual kWh. The tariff
slider instead finds least present cost over the original eligible records.
It first changes choice near 0.39135 XTS/kWh. The scenario optima and
minimax cost regret in `economics.json` use the same fixed eligibility.
A changed financial constraint requires rechecking eligibility.

## Add thermal operation and electric lighting

```powershell
$argsYear = @(
  'examples/optimization/office-annual-distribution.json',
  '--model', 'examples/routing-site/office.ifc',
  '--annual', 'examples/optimization/annual-config.json',
  '--epw', 'examples/annual-energy/USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw.gz',
  '--energyplus', $engine,
  '--optics', 'examples/optimization/office-layouts.json',
  '--ies', 'examples/lighting/synthetic-1000cd.ies',
  '--radiance-bin', $radiance
)
bsa optimize @argsYear --workers 8 --out runs/office-year
bsa optimize @argsYear --workers 8 --verify runs/office-year
```

Set `$engine` to the EnergyPlus 25.2 executable and `$radiance` to the
Radiance binary directory. Allow space for 1,088 separate annual folders.
This example evaluates 50,688 combinations. A GUID binds each room to an
[annual zone](../energy/ANNUAL_EVALUATOR.md). All rooms on one supply share
one fan command in 5 Pa steps. A common simulation is reused only for
identical thermal inputs, including each room's flow, pressure and efficiency.
Lighting grids with exactly the same installed W/m² in this simple annual
model share a thermal case. Their measured photometry, fixture counts,
obstacle checks and interference tests remain separate. Each room's hourly
fan meter is checked. The cost ledger charges facility electricity once.

In the run with eight lighting grids, 279 combinations passed and 30 were
nondominated, including ties. The shortest-axis reference fails a light
reservation. C06078 used one feed, 15.40 m of straight duct, a 130 Pa command
and 17 lights. Its annual electricity was 11,509.334 kWh and the 20-year
cost was 52,345.77 XTS. The least-electricity alternative C15053 used
11,504.196 kWh at 52,773.08 XTS. The selected design has a lowest room mean
of 734.66 lx under the synthetic IES and the stated grid assumptions.
Lighting calculations use the declared room surfaces and exclude duct
shadowing and daylight. These values apply to the test floor only.

## Reserve room units before routing

For a separate dwelling example use the licensed Swiss Dwellings inputs in a
selected local project. The two source files are not redistributed here.
The building digest pins the particular survey. Room identities and
[annual equipment assumptions](../energy/ROOMAIR_OPTIMIZATION.md) apply only
to that case.

```powershell
$argsHome = @(
  'examples/optimization/swiss-annual-distribution.json',
  '--model', $building, '--annual', 'examples/optimization/swiss-intake.json',
  '--epw', $weather, '--energyplus', $engine
)
bsa optimize @argsHome --workers 8 --out runs/home-year
bsa optimize @argsHome --workers 8 --verify runs/home-year
```

The routing scope is unit 130264 on storey 39204. The two bedrooms and
living room receive 10, 10 and 15 L/s of additional intake. The annual
comparison includes all seven modelled rooms. It retains 0.7 ACH background
infiltration, which may overlap actual ventilation. Test a different value
in its own study. The comfort constraints are design targets.

With `coordination: reserve`, the reference room equipment removes occupied
grid positions and forces new terminal choices. This can exclude some
possibilities if a different room layout would free that space. Every
simulated arrangement is checked against the actual proposed intake system.
The `check` mode retains the unmodified grid for comparison. In a wider
geometry-only trial all 6,192 original layouts interfered with the reference
equipment. Regenerating the grid retained 2,420 clear layouts in that trial.
Removing the permission to investigate above-door crossings disconnects all
three rooms. Proposed crossings remain subject to structural, fire, acoustic
and site review. A reservation does not create a physical hole.

## Protect service access

A clear physical route can still cover an access panel. For the example
with an unconfirmed indoor unit control side, add the following field to
`distribution.operation` in a copy of the dwelling problem and use a new
output directory.

```json
"service_access": {
  "source": "Test access to both sides pending field confirmation.",
  "requirement": "both",
  "zones": {}
}
```

The optional `either` setting requires at least one clear side in each
assessed room. For `specified` provide the full mapping from affected room
IDs to `left` or `right` in `zones`. Missing product profiles fail this
screen. See `service-access.json` for the individual opening and interfering
elements. The solver tests modelled access volumes on the routed storey.
Check the actual control side, ceiling and panel construction separately.
Historical runs without this request retain their original scope.

## Audit a selection

- `site.json` and `routes.json` hold building measurements, reservations,
  source allocations, path counts and geometric exclusions. Check
  `coverage.json` for both route completeness and candidate completeness.
  An exact sweep of a shortlist proves only the best generated choice under
  the recorded objectives. A changed grid can change the result.
- `search.json` records every evaluated combination and failure.
  `simulations.json` maps annual choices to original EnergyPlus evidence.
  `coordination.json` records the room equipment checks when used.
- Each issued comparison contains its own IFC, port duties, pressure and
  section records, quantities, yearly cash flows and scenario totals.
  Reopening checks every connection and reuses measured straight lengths to
  recalculate pressure, cost and eligibility. A clear dwelling issue adds
  `coordinated/combined.ifc` and a sleeve schedule.
- The study keeps verified source hashes, unit-labelled budgets and an
  inventory of the output files. Verification rebuilds the search, replays
  native simulations, reopens the saved models and compares the records.
  Neither a favourable rank nor an intact manifest constitutes approval.
