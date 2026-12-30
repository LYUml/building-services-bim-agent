# Install the prerelease

See [work directories and cleanup](STORAGE.md) for the desktop work area, disposable installation checks and retained evidence.

On Windows x64, download the named `building-services-agent-…-source.zip` asset from the selected
[release assets](https://github.com/LYUml/building-services-bim-agent/releases). Extract
it into a writable folder and double-click **Setup.cmd**. Keep that folder in place.
The first run needs internet access for the pinned drawing engines, Python packages and the public Autodesk
sample. Setup reuses a compatible Python 3.12 or downloads and verifies a private
copy under `Runtime/Python` in the BSA work directory. By default this is
`~/Desktop/BSA-Work`. Set `BSA_WORK_ROOT` before running Setup to select another
local work directory. Keep the runtime in place while an installation uses it.
The archive includes the room engine
and immutable reference library. You can install it on a PC without Git.

```powershell
.\Setup.cmd
.\Setup.cmd --profile hvac --project-root "C:\Projects\My building" --autocad "C:\Program Files\Autodesk\AutoCAD 2027\accoreconsole.exe"
```

## File conversion and coordination plans

For a current checkout or source archive containing this profile, run
`.\Setup.cmd --profile exchange`. Add `--project-root` to install the Codex
configuration and skills in an existing project. Setup keeps the test files in
its own example directory. It does not invoke the Revit or AutoCAD floor
job or require a Rhino installation. EnergyPlus is optional for this profile.

For [OpenStudio model exchange](../bim/OPENSTUDIO.md), run
`.\Setup.cmd --profile exchange --openstudio`. This installs the pinned
SDK and checks an editable OSM from measured gbXML geometry. In the setup
receipt, look under `model_exchange.openstudio` for the XML, OSM and checks.
The `hvac` profile includes the SDK. Add the same switch to run the example.

| Profile | Local example check | Other requirements |
| --- | --- | --- |
| `cad` | Editable DXF | Native CAD work requires a configured host |
| `exchange` | DXF, six reopened formats, an IFC plan and a two-room A3 book | For .blend install Blender separately |
| `hvac` (default) | Exchange checks and the eligible native floor example | Use `--skip-floor` to skip the native job |

Open `.bsa/setup-result.json` and follow `model_exchange.example_set` for the
plan and schedule pages in a single PDF. The other paths include `model_exchange.example_pdf`,
`model_exchange.example_dxf` and `model_exchange.model_set`. The example
uses synthetic inputs. The IFC, DXF, Rhino 3DM and JSON files retain the
service observations. The MOOSAS and gbXML outputs cover rooms only.
Review `model_exchange.sample_air_checks` separately from the conversion
results. Run `.\.bsa\venv\Scripts\bsa.exe readback formats` to inspect the
available adapters. See [model exchange](../bim/MODEL_EXCHANGE.md) for the
supported file types and the [Codex task page](../../.agents/skills/mep-ifc-authoring/references/model-exchange.md).

The `exchange` profile includes the pinned network dependencies for
pressure checks. Open `model_exchange.room_layout.example_set` for the
ten-page [design example](../energy/ROOMAIR_DELIVERY.md#design-before-annual-analysis).
The same receipt contains the synthetic survey, options and IFC paths.
Setup checks the saved files again without an EPW or annual solver.

For **annual RoomAir** on Windows x64, select one of these options.

```powershell
.\Setup.cmd --profile exchange --energyplus auto
.\Setup.cmd --profile exchange --energyplus "C:\EnergyPlusV25-2-0\energyplus.exe"
```

`auto` verifies the pinned EnergyPlus 25.2.0 distribution and restores
it under the source directory. The alternative takes the absolute path
to a trusted existing installation. Setup checks the hashes of
`energyplus.exe`, `energyplusapi.dll`, `ExpandObjects.exe` and `Energy+.idd`
and records them in `annual_engine`. Keep the engine in place for MCP.
Only the automatic route verifies the full distribution archive.
Neither option installs OpenStudio under `exchange`. On Windows the
default `hvac` profile includes OpenStudio and uses `auto` unless an
existing path is supplied. The separate Ubuntu MOOSAS study uses its own
[optional engine](../simulation/MOOSAS_STUDY.md#optional-ubuntu-simulation).

## Native HVAC profile

The HVAC profile installs the room engine, drawing tools, MCP server, project skills and a
private, pinned pyRevit runner. With an activated Revit 2027 and AutoCAD Core Console,
Setup checks the installed Golden Nugget sample pair by SHA-256. When present, it issues the
Hofgebäude ground floor with its eight rooms and primary-option ventilation system. On
installations without that exact pair it downloads and issues the public Sales Office example.
The dedicated sessions close after reopening the outputs. Find the paths in `.bsa/setup-result.json`.

If the rooms and labels occupy a small part of the selected floor, the air-floor command can
place a larger detailed plan beside a full-floor key plan. The rectangle in the key plan
locates the detail. The schedule still covers the complete selected system. In
`air-issue.json`, check `sheet_identity.viewports` for native identities and the plan's
`cad[].viewports` for AutoCAD scale denominators and the measured locator. A revision
retains the existing views. If the change would take a label or leader beyond the crop,
create a new layout from the source instead of accepting a clipped drawing.

The standard Windows profile uses the vendor installer for the signed live Revit MCP bridge.
When both application-data roots are redirected, Setup extracts the same signed 2027 release into
that profile, verifies the vendor payload hashes and registers the add-in there. It reads the
installer with a pinned console utility. [Installer reader source](https://github.com/jrathlev/InnoUnpacker-Windows-GUI/tree/aa211ee002394ce74dcffa2c35aac22454deaf06/innounp-2)

Open `floor_model` with its architectural link beside it. `floor_dwg` and `floor_plot`
identify the editable plan and its full-size AutoCAD plot. `floor_evidence` lists each
sheet, schedule, drawing hash and native readback. For the Golden Nugget floor, use
`bsa_issue_air_floor` with the prior issue to apply the work order to the existing diffuser,
connected ducts, plan note and schedule. [Revision commands](../../benchmarks/issued-revision/README.md)

The Sales Office example issues all 16 rooms and two new VAV branches. The saved-model
review checks the branch duty, physical ports, clearance and critical pressure before
export. The enlarged Sales 010 and 011 detail carries the setting-out dimensions,
equipment marks and primary supply interfaces.

Use `--skip-floor` to skip the native floor example, `--profile cad` for the drawing profile, and
`--revit` for an existing Revit 2027 executable outside its usual location.
All profiles install the manufacturer-report and vector-chart dependencies. BSA includes the GRD verifier, DIALux room-summary reader, CAD inventory/editor, fan-curve calibration, view packing and label placement code.
[Floor workflow and host settings](COORDINATION_TOOLS.md)
The HVAC profile also installs a private CadQuery worker and a hash-verified Node/web-ifc reader, plus IFC, IDS and BCF packages. These are larger downloads on first setup. Install additional simulation engines separately. Check the selected profile with `bsa doctor` and confirm each engine with a model run.
Only one detected AutoCAD installation is selected automatically. With multiple
installations, pass `--autocad` explicitly. No detected AutoCAD means native DWG
execution remains unavailable; a successful MCP setup does not claim otherwise.
For independent DWG readback, build the optional worker as described in
[Drawing document](../cad/DRAWING_DOCUMENT.md), then pass both `--dwg-dotnet`
and `--dwg-worker` with absolute paths to `Setup.cmd`. Setup checks the paths
and writes them into the selected project's MCP profile.

Setup creates `.bsa/venv`, verifies pinned direct dependencies, runs the existing
MCP contract audit and a real stdio handshake plus read-only catalogue call.
It writes receipts in `.bsa`, then installs/refreshes only the known BSA entry in
the selected project's `.codex/config.toml`, preserving unrelated settings and
making backups. An unfamiliar launcher is rejected for manual reconciliation.
It also installs all 11 bundled skills into the selected project's
`.agents/skills`. Each receives the actual source/Python/project context so its
documentation and commands remain usable outside the source repository.
`.agents/bsa-skills.json` records managed hashes: unchanged managed skills can
be updated; edited or unrelated conflicting skills cause an early error before
dependency installation or configuration changes. Unrelated skills are retained.
In the source repository itself the original skills are used without rewriting.
Generated skills and their ownership file contain local paths; keep them local.
Open that project in Codex and review normal project trust; other MCP hosts can
reuse the saved command, args, cwd and environment. Host UI connection is a
separate check. Never select an archived workspace.

Current release archives include committed-file identities and the reference bytes.
Setup verifies them locally. Git checkouts use their own history. Rerunning setup reuses its isolated environment and
refreshes pinned dependencies; logs and historical engineering runs are retained.
No existing `.venv` is changed. To start over, extract into a fresh folder rather
than deleting user data. Do not move an installed Python virtual environment.

The source ZIP includes the runtime, contracts, samples and project skills.
Native checks cover the declared two-room work order. Inspect the plot and
apply the project's engineering criteria before issuing a drawing.
The [beta.3 installation and native acceptance record](../evidence/windows-floor-release-beta3.json)
identifies the tested download, model, plots, room areas and measured branch flows.
## Check the installation

Run the [lightweight HVAC workflow](../air/HVAC_LIGHT_PROFILE.md) for a smaller
set of dependencies. The [MCP server](../platform/MCP_SERVER.md) uses the same
engineering code. A connected client still needs the relevant host software
and licences. Native DWG checks require reopening the file in AutoCAD and
inspecting the plotted sheet.

See [workflow support](CANDIDATE_SUPPORT.md) for platform coverage and version-specific results.

## Historical CAD evidence in source archives

Source archives omit the historical CAD artifacts marked `export-ignore` in
`.gitattributes`. The Git checkout preserves those artifacts and their original
receipt hashes. Executable tests use the separate synthetic regression fixtures.
