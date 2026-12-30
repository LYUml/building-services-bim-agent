# Getting started

## Set up BSA

On Windows x64, follow the [installation guide](INSTALL.md) to choose a profile.
Use the exchange profile for model conversion and PDF drawings. Choose HVAC for the native floor workflow.
For development, install the extras you need in an active Python environment.

```powershell
python -m pip install -e ".[drawing,mcp,codex-setup]"
bsa doctor --extra drawing --extra mcp
```

To connect an assistant, [configure MCP](../platform/CODEX_LOCAL_SETUP.md).
Check the saved paths with `bsa doctor --extra drawing --extra mcp --mcp-config .codex/config.toml`.
Confirm that the client lists the tools. Run a task to check its specific engine.

## Choose a workflow

| Task | Guide |
| --- | --- |
| Turn a brief into a plan and check the results | [Project commands](PROJECT_CLI.md) |
| Convert a model, reopen it and draw a floor plan | [Drawing walkthrough](WALKTHROUGH.md) |
| Create and inspect native drawings | [CAD](../cad/GENERAL_DRAWING_WORKFLOW.md) |
| Size equipment and route air services | [Room systems](OCCUPIED_ROOMS.md), [shared air](SHARED_AIR.md), [service routes](ROUTED_AIR.md) |
| Connect electrical, air, water and IFC tasks | [Engineering handoff](ENGINEERING_HANDOFF.md) |
| Check illuminance and reconcile a lighting report | [Lighting](../lighting/SHARED_LIGHTING_USABILITY.md), [source audit](../lighting/LIGHTING_SOURCE_AUDIT.md) |
| Simulate annual loads and energy use | [Energy](../energy/NATIVE_ENERGY_USABILITY.md) |
| Compare layouts, equipment and control settings | [Optimization](../optimization/STUDIES.md) |
| Trace a revision and reuse verified results | [Change impact](CHANGE_IMPACT.md) |

## Start a project

Set `BSA_PROJECT_ROOT` in the host environment to the existing project directory.
Keep the original documents there and write each run to a new folder.
Use `bsa project-start` and read the returned `effective_plan` before preparing a handoff.

### Sample request

> Read the brief and drawings. List missing inputs. Keep measurements, assumptions
> and design targets separate. Run the supported calculations, update the model
> and check the saved drawings. Return the files and list anything still open.

Check the run status before repeating any calculation. Exit code 2 can mean that
interpretation or review is pending. Reopen native files and inspect their plots
before accepting a drawing. A matching file hash checks integrity only.
