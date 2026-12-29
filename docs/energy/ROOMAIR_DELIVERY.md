# From a dwelling survey to checked floor drawings

| Starting point | Command | First schedule with `--book` |
| --- | --- | --- |
| Survey and room controls | `bsa readback layout` | Design duties, control settings and ratings |
| [Evaluated candidate](#run) and original inputs | `bsa readback dwelling` | Room performance after annual replay |

## Design before annual analysis

A normalized survey describes metric floor geometry, room identities,
openings and obstructions. The [example](../../examples/optimization/dwelling.json)
is synthetic. Keep its assumptions separate from measured project data.
Use an [exchange installation](../workflow/INSTALL.md#file-conversion-and-coordination-plans)
or the HVAC profile. In PowerShell from the installed source directory
the two-room setup example can be reproduced in a fresh directory.

```powershell
$receipt = Get-Content .bsa/setup-result.json -Raw | ConvertFrom-Json
$example = $receipt.model_exchange.room_layout
$bsa = '.\.bsa\venv\Scripts\bsa.exe'
$inputs = @('readback', 'layout', $example.survey, '--config', $example.config,
    '--to', 'ifc', 'exchange', '--draw-from', 'ifc', '--book')
& $bsa @inputs --out runs/room-study
& $bsa @inputs --verify runs/room-study
```

To draft from SketchUp include `sketchup` after `--to` and set
`--draw-from sketchup` on both calls. See the
[Windows host requirements](../bim/MODEL_EXCHANGE.md#sketchup).
Omit `--settings` to use the declared baseline or point it at a JSON file
of complete option IDs, for example
`{"equipment":"minimum","cooling":"base","heating":"warm"}` for the
installed example. For [partitioned controls](ROOMAIR_OPTIMIZATION.md#optional-cooling-groups)
replace the corresponding common key with `heating.GROUP` or `cooling.GROUP`
for every declared group. Each partition covers the served rooms exactly
once. Heating and cooling may use different groups.

For Codex use `bsa_issue_dwelling_layout` and `bsa_verify_dwelling_layout`.
Keep `model`, `config` and optional `settings` in the selected project.
Pass `targets`, optional `draw_from`, `date`, `book` and either `out` or
`run_dir`. No engine, candidate or weather input is accepted here.

Check `design.json` for the selected geometry and `loads.json` for raw,
required and rated thermal duties. The margin applies to required duty.
The sums cover all served rooms without diversity. The two records replace
the annual `performance.json` in the [file tree](#read-the-files).
`annual_simulated` stays false. The status of installation, air paths and
other fan speeds still needs review. Verification sizes and draws again
from the original inputs, including the controls. A matching inventory
alone is insufficient. A layout cannot be replayed as an annual candidate.

## Annual input

Use the following route when you have a **single evaluated room-air candidate**,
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
  Optional fields are `draw_from`, `date` and `book`. EnergyPlus comes from MCP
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

## Linked drawing book

For equipment selection, review of the indoor mounting and a section
through each room circuit, add `--book` on **both** commands or set
`book=true` on both Codex tools. Reuse the arguments under [Run](#run).

```powershell
$book = Join-Path $p section-review
bsa @inputs --book --out $book
bsa @inputs --book --verify $book
```

The original floor drawings remain in place. The optional files are

```text
section-review/
├── drawings.pdf                    Linked A3 issue including the floor drawings
└── book/
    ├── index.json                  Page positions, source files and checks
    ├── rooms.csv                   One record per room with drawing locations
    ├── equipment-01.{dxf,pdf,json} Equipment selection and annual performance
    ├── installation-01.*           Air duty, pressure and mounting
    ├── section-001.*               First room cut and location diagram
    └── section-002.*               Additional rooms in floor order
```

Open the combined PDF in a viewer that supports internal links. Each
schedule page holds up to eight rooms. Page numbers in the footer belong
to the drawing number. PDF positions in `rooms.csv` and `index.json` start
at one and refer to the combined file.

The annual M-001 schedule preserves the actual setpoint, including 24.75°C
in a [zoned control comparison](../../benchmarks/optimization/README.md#value-of-separate-controls).
For a previously drawn schedule, check the C SET and H SET columns against
`book/rooms.csv` before use. If a command was rounded to a different
temperature, issue a new book from the verified candidate into a fresh
directory. Confirm on site that the controller supports the required steps.

| Drawing | How to read it |
| --- | --- |
| M-001 | Start with the room index. Click the zone for M-002, the plan reference for the first enlarged plan, or the section number for the cut. Compare thermal duty, setpoints, annual coil energy and awake hours. Electrical totals cover all selected rooms. |
| M-002 | Read flow and pressure first. Use the indoor installation table for the decision by zone. The zone and section columns link back to M-001 and the section. Check the open diffuser separately. |
| M-101 onwards | Each floor begins with its plan. The other sheets carry device tags, tables, duty and detail references. If a detail is unavailable the index links to the plan. |
| M-301 onwards | Each longitudinal section runs from return to supply. Click the locator for the floor plan. Use the footer for the enlargement and both schedules. |

The measured cut uses the saved box and duct axes. Coordinates in the
section DXF are station and project elevation in millimetres. Station
zero is at the indoor unit. Each wall or opening is cut only over its
own interval. Hatching denotes cut material. Room limits without a wall
are dashed. The inset is a north-up locator. The main view uses equal
horizontal and vertical scales and omits the final closing dimension
to avoid contradictory rounded segments.

The heavy casing outline assumes a centred unit. The dashed allowances,
side-entry box, open face and required mounting height have different
meanings. Read the [installation review](#installation-review). See
`rooms.csv` for underlying survey, performance and measured path values,
air-axis coordinates, base margins and unresolved items. Review
`delivery.json` and `installation.json` for complete failure lists,
including differences between readers.

The title block, room locator, schedules and detail references use the
[ArchSD building services BIM guide](https://www.archsd.gov.hk/media/reports/practices-and-guidelines/BIM-guides/BIM_Guide_for_BS_Installation_Version_3.1_FINAL.pdf)
as a drafting reference. This example retains the survey datum. A3
replay checks the locked viewport, editable geometry, cached dimension
graphics, text and scale. It compares individual printed pages with
the combined PDF and reopens the bookmarks and destinations. Native
DWG plotting, field dimensions and design approval remain outstanding.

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

### Alternative ceiling unit

See the [independent AC026 study](LOW_STATIC.md) for a separate paired
product, conditional minimum clear duct lengths and a plasterboard
service opening check. Use its own configuration and run directory.
The original FDXM study and its installation holds remain available.

## Executed examples

In the seven-room low static pressure case, the design route reopened
nine formats and verified 232 files. With the same control IDs, the design
plan matched the annual candidate's `plan.json` byte for byte. Both floor
drawing sets, seven section PDFs and seven access PDFs were identical.
The first schedule in the design book shows peak design duties. Only the
candidate route reports simulated energy or occupied hours.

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

An independent run of `--book` used nine formats and the saved SketchUp
geometry. All 210 files replayed in a fresh MCP process. The 21-page A3
book contains two schedules, 12 floor pages and seven sections. A second
PDF reader checked the labels and destinations of all 63 internal links.
The seven editable section DXFs contained 42 dimensions. All seven
installation holds remain visible.

Check the outdoor equipment, refrigerant safety, drainage, access, power,
ventilation, actual site geometry and native plots before any construction
decision. The original survey and weather are not included in the repository.
