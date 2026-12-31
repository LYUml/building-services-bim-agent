# Coordinate room circuits and outdoor air on one storey

A [routing study](ROUTING_SITE.md) supplies room duties and the maximum
outside diameter. A room-air selection supplies indoor units, their two
terminals and both short ducts per room. The outdoor supply solver must
return a neutral model in the **original survey frame**. The preliminary
search and the measured IFC review use the same geometric reservations.

## API

```python
from bsa import readback, routing_site
from bsa.roomair import coordination

raw = routing_site.build(route_brief, model=building)
fixed = coordination.occupancy(survey, config, candidate, plan, raw)
filtered = routing_site.build(route_brief, model=building, occupied=fixed.floor.model)
routing_site.verify(route_brief, model=building, occupied=fixed.floor.model, site=filtered)

# Select and size a network in the filtered graph before this step.
supply = readback.read(supply_json)
preliminary = coordination.interferences(fixed, supply)
review = coordination.issue(fixed, supply, folder)
again = coordination.issue(fixed, supply, folder, verify=True)
assert again == review
```

`survey` is the normalized building dictionary read from `building`.
`config`, `candidate` and `plan` belong to the same room-air evaluation.
When annual selection changes the heat pump or location, recompute
`occupancy` for the actual plan and check again. Keep the original route
study, the filtered study and the energy evidence separately. The optional
[mechanical intake](../energy/ROOMAIR_INTAKE.md) is bound by zone and
delivered L/s. Fan pressure, annual electricity, cost and system feasibility
are separate from geometric separation.

`filter_site(fixed, raw)` reuses a measured graph and returns the same
filtered data and its exclusion report. Prefer `routing_site.verify` with
the original building when accepting external input. Reservation caches
belong to the occupied floor. They store individual immutable elements
and envelopes, independently of pressure or operating cost.

## Evidence

Use a new folder. Verification opens the existing files read-only. An
invalid frame, stale thermal duty, unknown room, changed supply duty or
broken connection is an error. A recorded overlap is a valid result with
a nonempty `failures` list. Always inspect that list.

| File | What to inspect |
| --- | --- |
| `combined.ifc` | Reopened IFC4 with original room circuits and proposed supply. Existing walls retain survey opening cuts. Proposed sleeves remain uncut. |
| `combined.json` | Portable exchange for the same model. The served rooms retain the annual zone numbers. Transit spaces are included separately. |
| `duties.json` | Independent supply and recirculation branch schedules for the BSA air reader. |
| `clearance.csv` | Each pair of supply and room-air objects with plan gap, vertical gap, resultant distance, criterion and outcome. |
| `sleeves.csv` | Wall and door IDs, measured entry and exit coordinates, depth on the duct axis, horizontal reserve, clearance above the opening and review status. |
| `coordination.json` | Hashes of the five other files, transfer differences, measured connections, room duties, placement, pressure, clearance and scope. |

Straight horizontal runs reserve the full declared cross section in plan
and height. Supply uses the specified maximum outside diameter even where
the connector carries a smaller airflow bore. Room branches use their
original declared diameters. Elbows and tees reserve an upright square
prism between the port faces. These are conservative coordination volumes.
Equipment boxes include the allowances in the selected plan. The supply
connection box does not establish the space needed for a fan or outdoor
intake. A connection above a door is conditional on separate structural,
fire, acoustic and services review.

## Reproduced checks

The repository's two-room regression compares the same straight supply
between two different source locations. One case clears the occupied
equipment by 66.08 mm against an assumed 25 mm criterion. The other
intersects three reservations. Both keep the 150 mm modeled wall and
report the single proposed penetration. Run
`python -m pytest tests/test_roomair_coordination.py` after exchange setup.

The external [Swiss Dwellings](https://zenodo.org/records/7788422) check
used building 14870, storey 39204. Only three rooms of unit 130264 receive
the proposed 35 L/s. The combined level contains six room circuits across
the surveyed floor and one additional corridor space. The seventh thermal
room lies on another level. Each of the following trials reconciled 106
original survey references with 169 architectural parts. The results are
geometric examples from the route study.

| Layout | Ports | Tested pairs | Interferences | Nearest gap (mm) | Proposed sleeves |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single source before masking | 72 | 390 | 7 | 0 | 3 |
| Single source after masking | 80 | 510 | 0 | 202.15 | 3 |
| Two sources after masking | 84 | 600 | 0 | 202.15 | 4 |
| Three sources after masking | 80 | 570 | 0 | 202.15 | 4 |

All four IFC files reopened, passed the checked EXPRESS rules and retained
the expected model objects, port pairs and flows. A second calculation
rebuilt equipment from tessellated IFC bodies and checked the declared
reservations with 3D solids for all 2,070 pairs. All classifications agreed.
The sample still requires confirmation of ceiling and plenum heights,
supports, service access, equipment details and every proposed wall opening.

## Check access before ranking a route

```python
from bsa.roomair.coordination import service_access

result = service_access(occ, supply_model)
print(result["conflicts"], result["zones"])
```

Use the same occupancy and supply model as `interferences`. The check
caches panel geometry and individual supply envelopes per occupancy.
Results are separate from the six issued files. Each zone has an
`assessed` flag and a list of `clear_hands`. Choose either a conservative
`both_hands_clear` policy or a documented site hand in each room. A true
`any_hand_each_room` alone does not establish which hand can be installed.
Unknown service provisions remain unresolved. The check does not choose
a connection hand or impose a manufacturer-independent access allowance.

The [AC026 study](../energy/LOW_STATIC.md) assumes a plasterboard ceiling
with less than 0.5 m inside height for this screen. The
[installation manual, page 7](https://wellair.dk/wp-content/uploads/2024/04/cac-slim-duct-installationsmanual.pdf#page=7)
distinguishes this case from a deeper ceiling and removable tiles.
[Page 10](https://wellair.dk/wp-content/uploads/2024/04/cac-slim-duct-installationsmanual.pdf#page=10)
identifies the product geometry. The screen tests the 440 by 1,000 mm
A panel and the 440 by 500 mm B panel on each side separately. Face the
supply terminal from the indoor unit to identify left and right.
The vertical screen extends from the allocation underside to the assumed
centred casing top. Positive vertical overlap and more than 0.01 square mm
of common plan area flag an obstruction. There is no extra access buffer.
The ceiling construction and actual service hand both remain unverified.

The original single, double and triple source examples in the annual study
cleared 510, 600 and 570 cross-system pairs. All three still blocked the
left B panel in Z002 with fitting reserve `J-n012_006`. The right option
remained open. A separate single-source routing changed measured supply
straight lengths from 7.80 to 8.20 m and cleared both options for all six
units. Reopening this alternative yielded 88 ports and 630 tested pairs.
Both single-source examples had the same nearest physical gap of 202.15 mm.
Joint allowances are separate from straight lengths. No field acceptance
follows from the model check.

## Reopen the six files and draw a coordination book

Use the exchange or HVAC Setup profile. Select the original coordination
folder containing `combined.ifc`, `combined.json`, `duties.json`,
`coordination.json`, `clearance.csv` and `sleeves.csv`. Keep the drawings
in a separate directory. The example commands assume a project under
`runs`. For an external project set `BSA_PROJECT_ROOT` and use the
appropriate project paths.

```sh
bsa readback coordination runs/selected/coordinated --sheet examples/routing-site/swiss-coordination-sheet.json --solids --out runs/air-book
bsa readback coordination runs/selected/coordinated --sheet examples/routing-site/swiss-coordination-sheet.json --solids --verify runs/air-book
```

The [example register](../../examples/routing-site/swiss-coordination-sheet.json)
applies only to frame `swiss-14870-39204`. For another project, supply its
own register or omit `--sheet`. The drawing number is a short prefix.
Use the same options for verification. The optional `--solids` switch uses
the pinned clash extra supplied by the exchange profile. The typed tools
are `bsa_create_coordination_book(source, out, sheet, solids)` and
`bsa_verify_coordination_book(source, run_dir, sheet, solids)`.

| Sheet | Review task |
| --- | --- |
| M-001 | Select a sheet. Check the source digest, failed checks and unverified requirements. |
| M-101 | Compare the measured building and service locations. Select a room to open its access review. |
| M-102 | Trace the airflow and distinguish the bore from the outside reserve. Select a dashed opening box for its section. A range of passage numbers links to the index. |
| M-201 onwards | Read straight lengths between faces and locate the measured terminals. |
| M-301 onwards | Check the measured gross wall and door projection at each proposed cut in plan and section. |
| M-401 onwards | Compare the two panel arrangements, room-edge margins and obstruction marks for a unit. |

The A3 PDF set is `drawings.pdf`. Each page has an editable DXF, its
own vector PDF and a source drawing document. Use `ducts.csv` for the two
end coordinates of every outdoor-air segment and `access.csv` for the
individual panel outcomes. `review.json` binds these files to the original
six hashes. It records the IFC evidence, independent native axis checks
on both plans, measured opening geometry, service volumes and holds.

The coordination reader checks a measured floor with five-member room
circuits, horizontal supply runs, port-bounded fittings and single feeds
per tree. It checks the entire allocation against the independent flow
schedule. At each wall it measures the intersections again and independently
searches the largest centred strip covered by the door projection. It
never assumes that the wall above a door is open. The current A3 layout
fits up to nine room circuits, six outside-air terminals and eighteen
sheets per issue. It stops if the labels cannot fit.

A successful replay can return **HOLD**. It means the evidence agrees
and a conflict or missing service provision remains. **REVIEW** still
requires site confirmation. A source and its hashes are supplied together.
This check alone cannot establish source authenticity, an annual optimum,
commercial availability, fabrication fit or native DWG acceptance.

### Measured cross-check

Eight storey packages covered 4,380 cross-system pairs. The optional
solid check reconstructed boxes from the native IFC triangulation and
the declared square prisms from native placements. Every gap classification
agreed, including the seven overlaps in the control. The largest observed
distance difference was below 1e-12 m. An unobstructed and an obstructed
single-source case were issued and verified through CLI and MCP. Independent rendering
matched every bound page to the corresponding individual plot. The
obstructed case retained the Z002 panel finding. The six source files
were unchanged. The 13-page example has 59 links, including three direct
jumps from openings to sections. All 104 printed cross-references across
four sets opened the correct sheets. Run `tests/test_coordination_book.py` for synthetic tests
including changed IFC, duty, opening, schedule, DXF and PDF evidence.

### Drawing references

The layout follows conventions reviewed in the
[Montana State University Renne Library mechanical plan, M101](https://www.montana.edu/pdc/documents_old/bid/18-2093%20Renne%20Library%20134%20Remodel%20Bid%20Documents%20Full%20Set%2024X36.pdf#page=10)
and the [University of Florida M201 plan](https://procurement.ufl.edu/wp-content/uploads/2018/05/ITB18KO-131_Addendum_1.pdf#page=16).
The building underlay, duct outlines, air quantities, detail references
and keyed notes are drawn from the project measurements. The
[Hong Kong ArchSD building services general specification](https://www.archsd.gov.hk/media/publications-publicity/general-specification-for-building-serivces/BSGS%202022%20Edition_wCorr%20GSBS03-2022%20%28Oct24%29.pdf#page=57)
informed the review of scales, levels and clearances. These references do
not establish regulatory compliance for a Swiss dwelling.
