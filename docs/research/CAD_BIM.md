# CAD and BIM adapters

[Reuse survey](../REUSE_SURVEY.md)

## CAD readback and Revit integration shortlist

ACadSharp 3.8.35 (MIT) was executed as an isolated .NET 10 read-only
probe using the NuGet package with SHA-256
`020013744e7415e6d7e244d1b2376be25614b83c2596a0ec3a9056237db759d4`.
The release tag resolves to `90c6f871ff6f37a66170316ebd7a736c1b1ca828`.
Using `DwgReader.Read(path).Entities` and grouping by concrete entity type,
the probe matched modelspace counts from archived AutoCAD DXF exports for the
5-entity drawing-intake fixture, the 75-entity HVAC drawing and a private
synthetic/coursework-derived review input. Source DWG hashes remained unchanged.
Counts alone leave coordinates, annotation visibility and preservation during
writing unverified. The next candidate role is an isolated independent DWG
reader of explicit handles and geometry alongside native reopening and plot
review. Production dependencies are unchanged.
[ACadSharp release](https://github.com/DomCR/ACadSharp/releases/tag/v3.8.35)

A follow-up read the same saved DWG directly and compared it to its native
AutoCAD DXF export by hexadecimal handle. All 4,609 modelspace handles,
entity types and layers agreed. Detailed checks covered 1,111 LINE endpoint
pairs, 422 TEXT values, insertion points and heights, and 20 CIRCLE centres
and radii. The maximum coordinate or dimension difference was
`2.92e-11 mm`, below the probe threshold of `1e-6 mm`. The source DWG hash
was checked before and after. A further read compared 146 ARC records and
2,909 LWPOLYLINE records with 11,729 vertices by handle. Arc centres, radii,
angles and normals and polyline closure, elevation, constant width, vertices,
widths and bulges matched. Maximum coordinate or width difference was
`1.46e-11 mm`, maximum wrapped angle difference was `1.34e-15 rad`,
and maximum bulge difference was `1.39e-17`. As a revision control,
the same independent reader compared the original DWG with a separate
AutoCAD-saved three-label revision. All modelspace handles, types and
layers matched. Text content remained identical. The three approved insert
points matched the revision recipe. Supported geometry, including the
arcs and polylines, remained within the existing `1e-7` drawing-unit
tolerance. Some coordinates differed at floating-point serialization
precision. Layout content and writing with ACadSharp remain unverified.

The optional read-only worker in `adapters/acadsharp` reproduces these
inventories. Build with .NET 10 and locked NuGet restore, then invoke its DLL
with one saved DWG path. Standard output contains JSON only on success.
Unsupported modelspace types retain identity with null geometry. The reader
does not start AutoCAD, write a drawing or accept a design. Its output matched
the saved DXF inventories for all three inputs, and a missing source returned
exit code 2 without a JSON receipt. The upstream MIT notice is retained
at `third_party/licenses/acadsharp-3.8.35.txt`.

Set `BSA_ACADSHARP_DOTNET` and `BSA_ACADSHARP_WORKER` to the absolute
paths of the host .NET executable and the built `Bsa.DwgReadback.dll`.
Use `bsa dwg-readback <input.dwg> --out <fresh.json>` or MCP
`bsa_read_dwg_inventory` with project-relative `source` and `out`.
Both return a compact summary and write the full inventory to a fresh file.
The installed CLI and stdio MCP emitted byte-identical reports for the
synthetic DWG. A second call to the same output path was refused.
For cross-checking, pass `--reference-dxf` on the CLI or `reference_dxf`
to MCP with a saved reference export. The report pins both files, checks
handle/type/layer correspondence and compares supported geometry. A mismatch
retains the report and returns CLI exit code 2. An actual displaced-endpoint
control identified the changed LINE by handle. The isolated native revision
matched its reference on all 4,609 handles, including 4,608 geometry records.

Horizun Revit MCP (Apache-2.0, inspected repository head
`d1c94a0f7bbf5875199f2ebd1bfcc618d3049b6f`) is a candidate reference for typed
MEP operations and connector readback. Revit.TestRunner (MIT, head
`6cd268d32e56f309d2a4c02a21ad452273827843`) is a reference for running regression
assertions in Revit's API context. RevitLookup (MIT, head
`766aa41a3821b64befc0b81e3c6b164725b26e87`) is a reference for inspecting Revit
database objects. These candidates were surveyed via their upstream repositories.
Their local execution and compatibility with the host deployment policy remain
unverified. Continue with the existing typed adapter and separately verified
saved RVT evidence.
[Horizun Revit MCP](https://github.com/HorizunGroup/horizun-revit-mcp) ·
[Revit.TestRunner](https://github.com/geberit/Revit.TestRunner) ·
[RevitLookup](https://github.com/lookup-foundation/RevitLookup)

The pinned Horizun source was also checked locally. Its single-element
command calls native `Pipe.Create` and `Duct.Create`. The routing command
creates native runs and elbow fittings, regenerates, and checks actual
connector relationships with `IsConnectedTo`. Its transaction wrapper can
roll back a committed child transaction while the enclosing group is
still open. This is a useful pattern for our adapter, which currently
measures the pipe before transaction commit and separately verifies saved
reopening. A future native trial should test post-commit readback inside
the reversible group, including a forced mismatch and rollback. The upstream
implementation and its numerical tolerances were not imported or run.
[Native route source](https://github.com/HorizunGroup/horizun-revit-mcp/blob/d1c94a0f7bbf5875199f2ebd1bfcc618d3049b6f/src/Horizun.Revit/Commands/MepRoutingRoute.cs) ·
[Transaction wrapper](https://github.com/HorizunGroup/horizun-revit-mcp/blob/d1c94a0f7bbf5875199f2ebd1bfcc618d3049b6f/src/Horizun.Revit/Commands/MepRoutingCommand.cs)

The pinned Geberit Revit.TestRunner source built locally for `Release2027`
with `SkipAddinInstall=true` (17 warnings, zero errors). The unfiltered
offline suite returned 21 passes and four deliberate failure demonstrations.
Excluding the two `TryOutTest` demonstration fixtures gave 19 passes.
The console client produces NUnit XML but runs native tests through an
installed add-in in a licensed desktop Revit session. It may start and close
its own Revit process. No add-in was installed and no session was launched.
The useful target is a dedicated authorized Revit host for create, rollback,
save and fresh reopen tests. Local signing and native execution remain open.
[Pinned TestRunner usage](https://github.com/geberit/Revit.TestRunner/blob/6cd268d32e56f309d2a4c02a21ad452273827843/documentation/Documentation.md)

### Signed Horizun Revit bridge trial candidate

The [v4.0.1 release](https://github.com/HorizunGroup/horizun-revit-mcp/releases/tag/v4.0.1)
reports source commit `f0384484ea994c93e16dddf9e023dc18b76cbc67` in its
Revit 2027 live report. The downloaded Windows installer matched both the
release asset digest and `SHA256SUMS.txt`
(`4ea0677a0997d511f67870afe73cd41197ce09ede02e92da0e5cb69ff3848edc`).
Windows `Get-AuthenticodeSignature` returned `Valid` for the installer
with publisher `HORIZUN GROUP S.A.S.`. The installer was not executed.

The publisher's Revit 2027 report records 612 passing probes, including
coincident unjoined pipes remaining separate, a joined elbow with both
connections read back, and rejection of an elbow across distant endpoints.
On an authorized host, use the bridge as an optional native Revit backend.
Start with `horizun_health` and an isolated fixture. Bind the expected
document and connector peers to the BSA test, then check both connector
identity and coordinate drift after saving and reopening. The local signature
check covers the installer. Local add-in admission, tool execution, and saved
RVT round-trip remain unverified.

The pinned upstream MCP server built in isolation with locked packages using
.NET SDK 10.0.403. On the installed .NET 8.0.33 runtime, a real stdio client
initialized version 4.0.1 and enumerated 113 default tools, including
`horizun_health` and `horizun_connect_mep`. The default catalogue did not
expose `horizun_open_document` or `horizun_save_document`. The health call
returned an error reporting no reachable Revit add-in. This verifies the
server transport only. Check the tool catalogue on the authorized test host
before relying on it for document lifecycle operations.

In the pinned contract, `horizun_connect_mep` belongs to the `mep` pack.
Open, save and document-session tools belong to `administration`. The
[upstream permission model](https://github.com/HorizunGroup/horizun-revit-mcp/blob/f0384484ea994c93e16dddf9e023dc18b76cbc67/docs/security-model.md)
requires the owner to enable `full_write` for session and file operations.
Tool-pack selection limits exposure and does not grant that permission.
Keep the default permission profile for the initial health and readback
trial. Treat native connection and document lifecycle as separate host gates,
and verify the file identity before each authorized change.
In a local stdio comparison, `HORIZUN_TOOL_PACKS=mep` exposed 61 tools and
`mep,administration` exposed 63. Both exposed the health and MEP connection
tools. Neither exposed open, save or document session with the existing
permission profile. Only the child process environment was varied.

## LibreDWG and QCAD command-line evaluation

- [GNU LibreDWG 0.14](https://github.com/LibreDWG/libredwg/releases/tag/0.14)
  (GPL-3.0-or-later) was run as an external Windows CLI. The official x64 ZIP
  matched the release SHA-256 `1ad7e15344d20b3426c3435b078d82fb84b35062815946b2cca9c5fc9810fea8`.
  `dwgread -O JSON` produced valid JSON for the tracked synthetic DWG but
  emitted invalid JSON for an isolated real revision while returning exit 0.
  `dwg2dxf` also returned exit 0 despite diagnostics on associative objects.
  Its DXF matched 4,609 modelspace handles and all supported geometry fields
  against the AutoCAD reopened export. This evidence supports optional external
  cross-checking. Retain ACadSharp for the existing CLI/MCP integration since
  it produced a structured report on the same input. LibreDWG outputs and
  binaries remain in ignored directories.
- [QCAD Professional command-line tools](https://www.qcad.org/en/products/qcad-command-line-tools)
  include DWG-to-PDF and DWG-to-SVG export. This is a candidate for a separate
  rendering comparison with explicit font substitutions and a licensed host.
  Local execution and native plot equivalence remain unverified.

### Learning from engineering runs

For a repeated revision of one project, retain reviewed layer meanings, schedule
column meanings and their evidence alongside the accepted issue. Re-match the
new drawing and check geometry, identity and current design inputs before reuse.
Measure second-issue time, cumulative cost and errors in the delivered native
drawing. See [terminal layout revision](../air/TERMINAL_LAYOUT_REVISION.md).

For cross-project improvement, [Voyager](https://github.com/MineDojo/Voyager)
provides a research precedent for storing and retrieving executable skills
after environment feedback. Its evaluated domain is Minecraft. For BSA, a
candidate drafting procedure would need a supported drawing representation,
a native reopen check, a plot review and fresh validation on a separate
project. [GEPA](https://github.com/gepa-ai/gepa) proposes changes to textual
parameters using execution traces and evaluator feedback. A potential BSA
trial is to optimize tool descriptions on released development traces, then
compare tool choice, native deliverables and total cost on untouched cases.
Keep blinded grading material out of candidate generation. Both projects were
reviewed as design candidates; neither is an installed BSA dependency or an
executed CAD integration.

### Revit Hydro Designer residential cold-water estimator

BSA executes the unmodified MIT M2/M3/M4 calculation in a temporary project and checks its selections against project inputs. The fixed version, original license and exact blob fingerprints ship with the adapter in `src/bsa/_water/hydro_vendor`. The two-room control exercises the public CLI. Separate controls reproduce and reject undersized tanks, water meters, pipes and room mismatches. See [operating scope and inputs](../water/HYDRO_COLD_WATER.md).

### HVAC-AI-Autoconnec placement interchange

Reviewed the [fixed public source tree](https://github.com/SurajCCtech/HVAC-AI-Autoconnec/tree/7ece1f83fb8e3de0dde3bfb565f825edca978a3f)
for the floor, placement, and connection contracts. The tree contains the
export, AI, placement and connection services, WPF windows and a manifest.
No license file, registered `AutoConnectCommand` implementation or matching
DLL was found in the pinned tree. The Windows project references Revit 2026
and a build step copies the add-in into the Revit 2026 profile. BSA uses
interoperability with the published data fields and ships its own reader.
Upstream installation, build, AI calls, moves and duct writes were unexecuted.
The independent adapter reuses pinned Shapely 2.2.0 (BSD-3-Clause), the existing
Revit saved-file metadata reader and the signed Horizun point-family request
contract. See the [scope matrix and actual trial](../../adapters/revit/README.md#hvac-placement-interchange).

### Agent selection in two synthetic project tasks

Fresh Sol sessions received project inputs and requested outputs without tool names. In Windows workspace-write mode one ran the cold-water CLI and selected a 2,000 L tank against a 1,500 L requirement at 0.342 L/s. The other ran the HVAC placement CLI and flagged the return terminal 1.524 m beyond the outline, while accepting the supply terminal and VAV positions. The failed placement check returned exit 2 and produced its review as designed. The earlier cold-water run needed a temporary-directory workaround. After the staging fix a new session used the normal CLI successfully. The [independent output checks](../evidence/hydro-hvac-tool-adoption.json) cover input preservation and the two expected results. These trials did not measure comparative drafting performance.
## Native sales-office floor

The Level 1 supply branch workflow composes the pinned MOOSAS surface recognizer with the
Revit 2027.3 native Dynamo PythonNet3 host, linked ceiling references, Autodesk family and MEP
creation APIs, and the existing ezdxf and AutoCAD plotting path. The native model preflight found
the actual discharge, diffuser neck and routing types in the selected sample. An unqualified
native flex creation selected 304.8 mm and inserted eight reducers across four outlets.
Sizing from the terminal connector before connection gave 152.4 mm throughout the four branches
and removed the redundant reducers. [Native evidence](../evidence/native-sales-floor.json).

## Maintained Windows drawing modules

Beta.4 records a maintenance disposition for each of 88 origins. Nine contribute source under BSA maintenance and two interfaces have local implementations. Source manifests cover the installed CAD, chart, product and family modules. The English DIALux summary reader was independently written from native report fields. [Decisions and source manifests](../research/DRAWING_UPSTREAM_AUDIT.md)
