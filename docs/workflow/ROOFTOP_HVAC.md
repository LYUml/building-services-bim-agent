# Rooftop HVAC from an architectural shell

Use this service for a conditioned open-plan building with repeated floor plates, a proposed roof plant
and paired vertical ducts. Each terminal pair has its own thermal duty and airflow. The independent
supply and general extract streams pass through a packaged heat-recovery unit. Outdoor intake and
discharge have their own duct systems. The issue contains a native RVT, A1 DWGs with plot PDFs,
a performance PDF and machine-readable readback records.

## Input

The design command expects a **metric architectural JSON** and a separate
[project brief](../../benchmarks/plant/brief.json). The trial numbers in that brief are assumed
design conditions. Replace them with the actual criteria before using them in another project.
Neither an RVT nor a DWG filename can be substituted for this JSON. Use an architectural survey
or a checked geometry export. Detailed room-by-room apartment layouts use
`bsa coordination design-building` with their own residential schema.

Example for testing the command, with metres and a synthetic 18 by 12 m plate

```json
{
  "building": "Plate",
  "use": "office",
  "source": "Synthetic geometry for command testing",
  "attribution": "Example only",
  "outline": [[-9,-6],[9,-6],[9,6],[-9,6],[-9,-6]],
  "storeys": 3,
  "height_m": 12,
  "survey": {"rotation_deg": 0}
}
```

Close the ring, align its long side to X and centre its bounding box at the origin.
Supply the angle of local X counterclockwise from projected east in degrees. The plot uses it to draw grid north.
Preserve the transformation and survey identifiers. Height is the total to the roof slab
before adding the plant. Use the same plate and equal floor spacing only when justified.
The current solver checks 2–6 storeys, a 9–32 m longitudinal plate with transverse width
of at least 9 m, 3–7 m floor spacing and additional fit constraints. Large, divided,
non-repeating or deeply recessed floors require another design. Give each use its
sensible and latent gains in W/m² and its minimum outdoor air in L/s per m².

## Operation

Run Setup.cmd in the BSA package. For native delivery use installed licensed Revit with
English metric templates and AutoCAD Core Console. With the project root selected by the host,
call the two MCP tools with project-relative paths. Use a new output location at each issue.

```json
{"model":"building.json","brief":"brief.json","out":"design.json"}
```

`bsa_design_plant` calculates per-zone duties, compares complete networks and writes the
first file. Pass that file as the proposal to `bsa_issue_plant`.

```json
{"model":"building.json","brief":"brief.json","proposal":"design.json","out":"delivery"}
```

Omit the proposal to design and issue in one operation. The server operator selects the
three native executables. The model and brief cannot select a program or a workspace.
For a command-line run in Windows PowerShell, start in the package directory with
`BSA_PROJECT_ROOT` pointing to a new project folder containing those two inputs.

```powershell
$project = $env:BSA_PROJECT_ROOT
$hosts = (Get-Content -LiteralPath .bsa/setup-result.json -Raw | ConvertFrom-Json).floor_hosts
$bsa = Resolve-Path .bsa/venv/Scripts/bsa.exe
& $bsa coordination design-plant "$project/building.json" "$project/brief.json" --out "$project/design.json"
& $bsa coordination issue-plant "$project/building.json" "$project/brief.json" --proposal "$project/design.json" --out "$project/delivery" --revit $hosts.revit --runner $hosts.runner --autocad $hosts.autocad
```

## What to check

* The selected `spec` controls shaft location, shared station coordinates, individual flows and
  diameters. Each change to the brief needs a newly calculated proposal. A stale proposal fails
  the input hash check. The issue uses the submitted spec and recalculates technical quantities.
* Open Air.rvt. Inspect the Air Distribution plans and Duct Schedule. S and E indicate supply
  and general extract. V, M and B designate risers, mains and runouts. DOA and DEA are
  the intake and relief ducts. Air terminals have an instance parameter named Design airflow.
  Their connected duct flows are native system calculations. Changing a parameter manually can
  invalidate the labels and the other issued files. Recalculate and reissue to keep the set together.
* The duct pressure budget uses Darcy friction, the specified per-run K and unit and terminal
  allowances. Balance values specify additional drop to the critical path at design duty.
  Confirm actual fitting loss coefficients, damper authority, filters, frost control and fan curves.
  Length measures duct barrels between faces. Warnings and element identifiers are in reopened.json.
* Read each M-series PDF against its model floor. AutoCAD reopens the DWG, compares a native export
  and plots a calibrated reference. Review text, dimensions, clearances and title block visually.
  The issue receipt intentionally leaves that judgement pending.
* Performance.pdf reports steady peak thermal capacity, ideal air treatment, a recovery bypass
  condition and electrical fan input. The envelope, duty profiles, access and proposed openings
  need evidence. Equipment families describe envelopes and physical connections.
  Resolve structural, fire, acoustic, electrical, control, drainage, product selection and code
  requirements before construction. Annual simulation and full plant electricity need additional
  weather, operating schedules and product curves.

The synthetic example above produced twelve zones and three shaft options on the
reference installation. Check that the airflow sum is 11380 m³/h with that example
and the exact trial brief. A different brief or shell may legitimately give a different result.

See the [paired study](../../benchmarks/plant/PROTOCOL.md) for the common method and
[reuse survey](../REUSE_SURVEY.md) for source attribution and executed controls.
