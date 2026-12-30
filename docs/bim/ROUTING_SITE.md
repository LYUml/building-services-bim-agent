# Prepare a supply network from saved building geometry

Start with a building and a separate service brief. The building supplies
room boundaries, floor levels and obstructions. The brief supplies room
duties, eligible spaces, grid and clearance assumptions. Do not draw a
route first. The result is a set of possible connections for a network
search. Retain inaccessible rooms in the comparison.

## Try the three offices

Run [exchange setup](../workflow/INSTALL.md) in a fresh checkout. Select
unused output names and run from the repository root.

```sh
bsa readback routing-site examples/routing-site/office.ifc --adapter ifc --brief examples/routing-site/office-supply.json --out runs/office-site
bsa readback routing-site examples/routing-site/office.ifc --adapter ifc --brief examples/routing-site/office-supply.json --verify runs/office-site
```

Codex can invoke `bsa_create_routing_site(source, out, brief, adapter)`
and `bsa_verify_routing_site(source, run_dir, brief, adapter)`. Put copies of
the building and brief inside the active project. Give the tools relative
project paths. The caller's adapter and the brief must agree. Both calls
measure the original file. Replay checks every issued record and leaves
the saved folder untouched.

The [IFC](../../examples/routing-site/office.ifc) retains all entities of
the [synthetic thermal model](../evidence/thermal-binding/model.ifc).
Three [declared reservations](../../examples/routing-site/office-reservations.json)
were added using the [coordination brief](../../examples/routing-site/office-basis.md).
The two original fixtures remain in the inventory. At 2.65 m, two suspended
reservations and the light obstruct the supply layer. The low counter and
distribution board lie below its lower bound.

| Space | Measured floor area | Design intensity | Resulting duty |
| --- | ---: | ---: | ---: |
| Office | 48 m² | 0.5 L/s per m² | 24 L/s |
| East | 30 m² | 0.5 L/s per m² | 15 L/s |
| Annex | 24 m² | 0.5 L/s per m² | 12 L/s |

The saved synthetic spaces have open interfaces at X = 8 m and X = 13 m.
The 0.4 m grid yields 523 usable nodes and 966 edges, including passages
past the tall reservations. Three possible feed locations and six terminal
locations give 18 reachable pairs. A source is a vertical connection point.
Its box covers a connection allowance. Actual fan or plant size, outdoor
intake, service access, fittings and simultaneous routes still need checking.

## Read the evidence

| File | Review |
| --- | --- |
| `review.json` | Original file hashes, role counts, flow, height basis, inaccessible rooms and output hashes |
| `site.json` | Room and obstacle polygons, heights, all nodes and edges, candidate boxes, declared brief and reversible coordinate frame |
| `connections.csv` | Port position, room, alternative ID and eligible adjoining nodes. Each terminal in a room represents the same duty. Choose one before adding flows. |
| `crossings.csv` | One row per proposed crossing option. Check the wall and door references, entry and exit distances from node A, lateral allowance and head clearance. |
| `access.csv` | Reachability of each feed and terminal pair individually, both with and without the proposed penetrations |

An empty `failures` list only means each room has a path from some eligible
source. A successful invocation can also return a graph with failures.
Inspect the list before attempting design. The search must respect the
selected boxes, incident directions, blocked nodes and blocked edges,
pipe or duct outside dimensions, fitting lengths and mutual clearances.
Separate calculations are needed for pressure, energy and cost.

## Bind another building

Use the [office brief](../../examples/routing-site/office-supply.json) for
IFC and [saved model projections](MODEL_EXCHANGE.md). Retain the schema.
Set `model.sha256` to the SHA-256 of the actual input bytes. Record the
confirmed coordinate frame. Bind observed space IDs to service roles in
`model.kinds_by_uid`. Other represented spaces are excluded from routing.
Use a project source for each group of settings and classify it as
`design_target` or `assumption`. No executable, plug-in or alternate
workspace can be supplied by a brief.

* Use `service.by_kind_l_s` to prescribe room duties or
  `service.by_kind_l_s_m2` for intensity times measured area. The two
  alternatives are exclusive. `transit_kinds` carry no demand. Choose
  `source_kinds` among the served or transit kinds.
* Give the height above the common floor, maximum outside diameter
  including insulation, clear margin, grid step and axis choice in
  `layer`. All lengths are metres. `model` keeps the original axes.
  `source-major-axis` centres the grid on the largest eligible feed room
  and follows its long side. Use `to_model` to return to original coordinates.
* Specify maximum candidate counts and vertical connection boxes in
  `connections`. The first point favours a central position. Further
  options spread across the usable area. Counts can fall short if the
  room is constrained. Product dimensions, throw and access are separate
  checks.
* For `ifc`, measure single closed upright prisms and check saved room
  profiles against triangulated geometry. Project placements and SI
  conversion are applied before routing. Additional IFC elements including
  generic proxies are measured. Unsupported bodies stop compilation.
  `exchange`, `sketchup` and `blender` use the architectural parts and
  equipment boxes available in the BSA observation. Review the host reader
  limitations. Unmodelled beams or services cannot be inferred.
* The `swiss` reader selects a storey and home from a metric Swiss Dwellings
  extract. Use the [residential brief](../../examples/routing-site/swiss-supply.json)
  with the original [building input](../energy/ROOMAIR_OPTIMIZATION.md).
  No raw dwelling or weather files are distributed here.

## Check the crossing assumptions

Every straight segment must accommodate a swept square of half-width
`max_outer_diameter_m / 2 + clearance_m`. Both height and plan are
checked. Two free endpoints cannot bridge a thin obstruction. The layer is
limited to 50,000 grid positions. One unobstructed path is not proof of
space for an elbow or branch. The graph does not search all heights or
continuous routes.

| Crossing rule | Required evidence |
| --- | --- |
| `none` | Stay in a single room. |
| `open-boundary` | The union of the two rooms must cover the complete reserved strip, with no intervening obstacle. |
| `above-internal-door` | Both rooms and one door projection cover the strip. Exactly one wall crosses the layer. The entire wall cut fits within the door projection and clears the recorded door head. |

The last rule proposes a **new sleeve**. A door supplies a potential
location only. The symmetric projected width is a geometric limit at the
wall. Check structural and lintel constraints, fire and acoustic separation,
services and approval independently. Crossing edges can span several grid
steps. Their endpoints remain in clear rooms and there is no branch point
inside a wall.

For [Swiss Dwellings v3](https://zenodo.org/records/7788422), building 14870,
floor 39204, dwelling 130264, the sample serves two bedrooms and a living
room with a corridor feed. The targets are 10, 10 and 15 L/s. Room and
wall outlines are from the published geometry. Some heights may be defaults.
The assumed 2.34 m plane, 0.20 m diameter and 0.025 m clearance give 290
nodes and 517 edges, eight of which would need new penetrations. All 18
pairs have potential access under that assumption. With the crossings
removed the same 290 nodes and 509 edges yield **zero** connected pairs.
All three rooms are retained as unreachable. This is a three-room study
within one dwelling. Neither case demonstrates an installable system.

## Use the Python interface

```python
from pathlib import Path
from bsa import routing_site
from bsa.readback.codec import load_json

folder = Path("examples/routing-site")
building = folder / "office.ifc"
brief = load_json(folder / "office-supply.json")
site = routing_site.build(brief, model=building)
routing_site.verify(brief, model=building, site=site)
```

The graph is JSON. Each room has one outer `loops_m` ring followed by
holes, with unrepeated XYZ vertices. Edges are undirected. `wall_span_m`
is measured along the centre line from `a` to `b`. A source uses one of
`first_nodes` and a terminal uses one of `last_nodes`. Preserve selected
port exclusivity and their `keepout_nodes` and `keepout_edges` when
combining paths. These constraints are necessary for a candidate layout.
They do not certify system feasibility.

## Existing equipment and branches

Pass `occupied=existing_model` to both `routing_site.build` and
`routing_site.verify` to reserve the equipment already in that storey.
Use a neutral `bsa.readback.Model` in the **original survey coordinates**.
The frame, demand-room IDs, outlines, base elevations and heights must
match. Supply upright equipment or terminal boxes and horizontal round
runs at their coordination diameters. Unsupported assets fail explicitly.

The graph retains the original local axes and spacing. It tests each node,
the complete swept length of every edge and both types of connection box
against vertically overlapping objects. It then chooses new source and
terminal alternatives from the surviving locations. An identifier such as
`t001` belongs to that graph and can move when the candidates are rebuilt.
Save the unfiltered study separately.

`site["occupancy"]` lists the original counts and digest, occupied
reservation digest, blocked nodes and edges with responsible object IDs,
isolated nodes, and excluded connection box locations by type. The original
room surfaces and reserved volumes remain available under `rooms` and
`obstacles`. The filtered graph can still have no valid path. Check the
selected physical layout again with actual fittings, straight lengths and
service envelopes before using a candidate.

The CLI accepts the measured exchange JSON as `--occupied existing.json`
on creation and replay. The MCP tools accept the matching project-relative
`occupied` path. Both record the original file digest and write
`exclusions.csv` with one reservation per affected node, edge or box.
See [combined room-air coordination](ROOMAIR_COORDINATION.md) for how to
check the selected layout in IFC.

For power-only studies, give `service.by_kind_kw` instead of a flow map.
The report then carries `demand_kw` and the terminal schedule carries
`electrical_kw`. An electrical demand does not establish a conductor size,
diversity factor or circuit rating. The room-air coordinator requires L/s.
