# Find distribution layouts on a building grid

[service_routes.generate](../../src/bsa/_networks/service_routes/catalogue.py)
takes a level orthogonal routing site and a routing policy. A supply connection
is one discharge point. A room has one prescribed service demand and can have
several possible terminal positions. The generator selects one position and
one source for every room. A source can serve a group or a single room.
These are alternative connection designs, with no installed plant inferred.

### Quantity carried by a branch

The site brief accepts exactly one of `service.by_kind_l_s`,
`service.by_kind_l_s_m2` or `service.by_kind_kw`. The last option assigns
connected electrical kW at each zone service point. Space demand, terminal
records, straight runs and tree totals then have an `electrical_kw` field.
Volumetric systems retain `flow_l_s`. The separate calculation for each
service must supply its own fluid properties or voltage, power factor,
conductor data and protection assumptions. Route generation checks the
connected demand sum and geometry only.

## Graph and physical allowances

Use the grid in its declared metre frame. Its edges describe admissible
centreline corridors at the specified **maximum outer diameter** including
any insulation. Each special crossing has its own opening, wall and interval.
Possible crossings remain requests to investigate. Reusing a door projection
does not prove there is already an opening above the door.

For each assignment, paths must have the same first leg at a shared source.
They may branch once or repeatedly. A rejoin, four-way joint, route through
an active terminal, unserved room or intersection between different systems
is excluded. Inactive port alternatives do not obstruct a design. The
`topology` field records sets of downstream rooms at every tee, so an extra
bend never counts as another branching structure.

Collapse collinear waypoints but retain their original IDs in `via`. For
straight lengths, deduct the actual connection reserve at each source and
terminal. Deduct half the routing envelope diameter along each arm at a joint.
Reserve those rectangular volumes in plan at the common routing elevation.
Check minimum face-to-face lengths, wall positions relative to fittings,
opening width, occupied nodes and edge reservations. Check all pairs of
service footprints including different systems. Adjacent faces of connected
items may touch. A tee allowance represents a coordination space. Its shape,
product size, access, fire-stopping and installation sequence require review.
The axis length includes the connection allowances. Only the net straight
length is priced as a straight.

## Which alternatives are covered

Both modes need `source`, `min_sources`, `max_sources`,
`max_rooms_per_source`, `min_straight_m`, `bend_penalty_m` and
`opening_penalty_m`. The two penalties order route generation in metres.
They do not enter pressure or pricing.

* `mode: all` requires null `paths_per_exit` and `layouts_per_assignment`.
  Enumerate every simple route between candidate connections on a small
  grid, then combine them and check every permissible assignment. A work
  limit raises an error before any claim of completeness.
* `mode: shortlist` accepts a positive number of alternatives per first
  leg and per assignment. The directed search state retains the previous
  edge so turn cost is additive. Run NetworkX's simple-path iterator per
  first leg, consuming at most eight times the requested number of results.
  Reject repeated physical nodes. Interleave branching patterns in order
  of total axis length plus opening and turn penalties when the assignment
  limit binds. Infeasibility here applies only to the generated options.

`path_counts`, `family_exclusions` and `allocations` distinguish path,
tree and forest counts. A tree can participate in many forests. Keep
`exhaustive_on_grid` separate from exhaustion of a later equipment or
control catalogue. Even exhaustive coverage here is restricted to one
grid, level, duty definition, set of candidate positions, two-outlet
splits and declared spatial allowances. Loops, changing elevation and
moving structure are outside this generator.

The [small-floor test](../../tests/test_service_routes.py) independently
enumerates all 1,024 subsets of ten links. All nine admissible forests match.
It also checks the effect of obstructing an edge, reading a wall backwards
and restricting the number of sources.
