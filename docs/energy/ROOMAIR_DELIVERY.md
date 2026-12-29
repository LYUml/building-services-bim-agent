# From a selected annual candidate to checked floor drawings

Use this workflow when you have a **single evaluated room-air candidate**,
its [original configuration](../../examples/optimization/roomair-config.json),
the normalized residential survey, the exact EPW and the original
EnergyPlus 25.2 installation. Keep the candidate directory intact. The
procedure also works for independently controlled heating groups. An
optimizer ranking alone cannot reproduce a candidate.

## Run

The [annual example](ROOMAIR_OPTIMIZATION.md#run-and-verify) creates
`baseline` under the selected project. From the repository in PowerShell,
with the same environment active and the same host variables, run

```powershell
$p = $env:BSA_PROJECT_ROOT
$case = Join-Path $p baseline
$dest = Join-Path $p floor-review
$inputs = @(
    'readback', 'dwelling', $case,
    '--config', 'examples/optimization/roomair-config.json',
    '--model', (Join-Path $p building.json),
    '--epw', (Join-Path $p Zurich.epw),
    '--energyplus', $env:BSA_TEST_ENERGYPLUS,
    '--to', 'ifc', 'dxf', 'gbxml',
    '--draw-from', 'ifc'
)
bsa @inputs --out $dest
bsa @inputs --verify $dest
```

For a selected trial replace `$case` with its own directory, for example
`C00110` under a completed study, and supply the configuration that
produced that study. Its hash, weather and engine are checked against
the recorded inputs. The candidate remains read-only. Choose a new
directory on every issue. Use the same options with `--verify`.

- `--to` needs at least one of `ifc`, `sketchup`, `blender`, `rhino` or
  `dxf`. The first engineering output supplies the drawing geometry unless
  you set `--draw-from`. The command reads that saved file a second time.
  See [format requirements](../bim/MODEL_EXCHANGE.md#source-and-target-choices).
- Also select `exchange`, `gbxml`, `moosas` or `moosas_rdf` when needed.
  The last three are space projections. The delivery includes every
  XML and GEO in a MOOSAS bundle. No energy or air model is inferred from
  a standalone space projection.
- Supply `--date YYYY-MM-DD` only for an agreed register date. The level
  and north basis come from the metric east/north/up survey. Building
  and level references must fit the current printable Latin register.
- A missing host or changed model stops the issue. Review any partial
  `models/conversion.json` in its own folder. A completed calculation with
  failed engineering screens stays visible in the report.
- The two Codex tools are `bsa_issue_dwelling_model` and
  `bsa_verify_dwelling_model`. Select a host project containing all input
  files, including the candidate and config. Pass project-relative
  `candidate`, `config`, `model`, `epw`, `targets` and `out` or `run_dir`.
  Optional fields are `draw_from` and `date`. EnergyPlus comes from MCP
  startup and Blender from the host environment.

## Read the files

```text
floor-review/
├── delivery.json               Status, limits, input hashes, totals and links
├── performance.json            Room capacities, setpoints, loads and comfort
├── installation.json           Manufacturer limits, sections and per-host holds
├── evidence.json               Exact file inventory and SHA-256 digests
├── floor-01/                   First served floor, original ID in delivery.json
│   ├── model.json              Portable rooms, architecture, services and ports
│   ├── duties.json             Independent design targets for supply terminals
│   ├── sheet.json              M-101 register and north basis
│   ├── circuits-ifc.json       Both flow paths remeasured after IFC reopen
│   ├── circuits-dxf.json       Separate check for each engineering output
│   ├── models/
│   │   ├── conversion.json     Projection limits and comparison results
│   │   ├── ifc/model.ifc       Selected native drawing source in this example
│   │   ├── dxf/model.dxf       Tagged exchange geometry in millimetres
│   │   └── gbxml/model.gbxml   Bounded rooms only
│   └── drawings/
│       ├── drawings.pdf        A3 plan, schedules and enlarged details
│       ├── plan.dxf            Editable plan and locked paper viewport
│       ├── schedule.json       Source IDs, drawing references and label issues
│       ├── terminal-points.csv Terminal positions and supply duties
│       └── duct-inlets.csv     Section sizes, positions and inlet velocity
└── floor-02/                   Next served floor if present
```

Keep render previews, redlines and alternative models **outside** this
tree. Whole-directory relocation is allowed within a permitted project.
Replaying checks file membership, repeats the annual simulation and
rebuilds the expected records. It verifies saved model geometry and
drawings even when someone has updated a changed file's hash.

## Engineering scope

The [survey mapping](../bim/MODEL_EXCHANGE.md#architectural-parts) preserves
the measured room perimeter and assigns the derived architectural pieces
to their survey sources. The thermal calculation has a separate simplified
area. Retain both. Each room has a return terminal R, indoor allocation U
and supply terminal S. BR carries air from R to U. BS carries it from U to S.
The outdoor type is recorded in the schedule without assumed placement.

`bsa.roomair.projection.audit` checks reciprocal port identities, normals,
flow, diameter and centre-to-face fit on both branches. It recomputes
pressure from the two measured clear lengths and rechecks throw from the
saved terminal coordinates on the original survey grid. A 0.00001 m
numerical tolerance is for transfer only. Clear height and nearest wall
or reservation gaps are measured on upright boxes and conservative
horizontal duct extents. No access distance is implied by a positive gap.

Inspect `failures`, `sensitivity_review`, `warnings`,
`alternate_speed_review_l_s`, `drawing_review` and the per-target omissions
even if the execution succeeded. `awake_discomfort_h` sums room-hours,
including unavailable comfort readings. HVAC electricity is part of facility
electricity. Installed cooling is thermal capacity. See the
[annual basis](ROOMAIR_OPTIMIZATION.md) for equipment and operating assumptions.

## Installation review

Check `installation.json` separately from annual performance. Each
engineering target is reopened. The report keeps the selected target's
section geometry, decisions and height margins for every target, disagreements,
and references with source digests. A hold appears on each affected floor's
plan, schedules and details. Read `delivery.installation` even if the
simulation passed. A review without a hold still needs field checks.

- For FDXM25/35/50/60F9 the [installation guide, p. 21](https://www.daikin.eu/content/dam/document-library/Installer-reference-guide/ac/split/fdxm-f3/FDXM-F3.FDXM-F9_Installer%20reference%20guide_4PEN550955-1D_English.pdf#page=21)
  requires 2,500 mm from the floor to the indoor unit underside. The
  upper bound is the lesser of the air axis and the modelled room height
  less the 200 mm body. An actual centred body has its base 100 mm below
  the axis. The full coordination box extends further.
- [Catalogue drawings 3D081343 and 3D081360, p. 168](https://www.daikin.co.uk/content/dam/global-assets/internet-denv/catalogues_brochures/commercial/100%20-%20Sky%20Air%20product%20catalogue%20for%20professionals.pdf#page=168)
  supply the casing size. The study checks a centred body and both possible
  300 mm service sides. Separately verify the actual hand, panel access,
  drain, supports, fire protection and overhead construction. There is no
  permission to use space beyond the surveyed room.
- [Titus TMRA submittal, p. 1](https://www.titus-hvac.com/file/264/TMRA-SUB.pdf#page=1)
  supplies the nominal cut and face sizes. Check the open face against
  room edges, other elements and project headroom assuming the ceiling
  follows the allocation underside. Confirm the real ceiling and plenum.
- The H-tap curve is an independent comparison at the design flow,
  restricted to the recorded samples and matched unit pair. The brief
  retains its own pressure budget. Both checks omit unresolved field losses.
  Unknown product data stays open.

Older `bsa.dwelling-evidence/1` sets replay with their exact file list.
Verification returns a new installation summary, with `legacy_drawings`
true and no saved installation report. Reissue in a fresh directory to
show the current holds on paper.

## Executed examples

The [two-room fixture](../../examples/optimization/dwelling.json) is a
synthetic negative control. Select that JSON as the survey during both
evaluation and delivery with the same Zurich EPW. The baseline reproduced
two failed comfort screens and 1,392 awake room-hours outside the screen.
The IFC floor plan, tables and both details replayed. The checks must
preserve both failures.

On the [seven-room public survey](ROOMAIR_OPTIMIZATION.md), Z003 and Z006
used 22.8 degrees C heating and the other five used 23 degrees C. All
cooling setpoints were 24.5 degrees C. The 8,760-hour run returned
13,546.59 kWh of facility electricity, including 7,626.04 kWh HVAC,
and 2,126 of 22,995 awake room-hours outside the comfort screen.
All seven rooms passed the configured primary and alternate air-speed
checks. The 16.45 kW installed cooling total is a thermal rating.

An earlier CLI issue from that verified candidate included nine formats on
two floors. MCP independently rechecked all 179 files. The two saved SKP
files provided 12 A3 pages with 35 tagged members, 56 ports and 28
joint pairs. The minimum free height was 2.16 m and the nearest return
allocation was 176 mm from a wall. The 254 mm project collars and short
ducts leave manufacturer transitions and actual pressure losses open.
Replaying the archived three-target issue preserved all 104 original
files. A fresh IFC, SketchUp and Blender issue yielded 105 files and
12 pages marked **HOLD / MOUNTING HEIGHT**. All three reopened hosts
found the same seven FDXM25F9 violations. The 2,600 mm room height
may be a survey default. The axis at 2,380 mm is already 120 mm low
even at the upper bound. A centred casing gives 2,280 mm, a deficit of
220 mm. The 2,720 mm minimum to accommodate the required base, body
and top gap excludes supports and other services. No additional height
has been established. Raising the whole box by 220 mm would take it to
2,820 mm.

With the assumed ceiling at 2,160 mm a fully open nominal 254 mm TMRA
leaves 2,102.85 mm, just 2.85 mm above the project target. Its face projects
25.75 mm beyond each side of the 520 mm allocation. A 254 mm round
connection needs a transition to the 200 mm high unit. The centred body
leaves 140 mm at each end for these unresolved connections.

Check the outdoor equipment, refrigerant safety, drainage, access, power,
ventilation, actual site geometry and native plots before any construction
decision. The original survey and weather are not included in the repository.
