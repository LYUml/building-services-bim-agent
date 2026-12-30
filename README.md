# Building Services Agent (BSA)

I built this becuz my BIM course made me draw BIM models by hand and I hated it.

BSA reads project briefs and building models, sizes equipment and produces drawings for HVAC, lighting, power and water systems.
It reopens saved models to check geometry, connections and quantities.

![M-101. Supply and extract ducts serving both wings of the KIT office floor](docs/figures/showcase/air-distribution.png)

**M-101 · Air distribution** — Four air handling units serve 17 offices through 17 pairs of supply and extract terminals.
The [nine A1 sheets](docs/figures/showcase/mechanical.pdf) include duct schematics, wall openings, condensate drains and controls. For design review only.

Building model from [KIT IFC Examples](https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples), Institute for Automation and Applied Informatics (IAI) / Karlsruhe Institute of Technology (KIT).

## Optimization

BSA compares layouts, equipment sizes and control settings across building systems.
It filters out designs that violate your constraints and ranks the remaining options by energy use, comfort and life cycle cost.

## Quick start

Run in PowerShell from a Windows x64 checkout with internet access. This example runs without Revit or AutoCAD.

```powershell
.\Setup.cmd --profile exchange
$setup = Get-Content .bsa/setup-result.json -Raw | ConvertFrom-Json
$setup.model_exchange.example_set
```

The last line prints the path to a sample PDF. See [Getting started](docs/workflow/START_USING.md) for other workflows.

## Repository tree

MCP clients and command-line scripts call the same engineering modules.
The [architecture guide](docs/workflow/ARCHITECTURE.md) shows how to connect another application or calculation engine.

```text
building-services-bim-agent/
├── .agents/skills/                     What Codex reads
│   ├── building-services-design/       Start here and choose a workflow
│   ├── mep-requirements/               Turn source passages into a plan
│   ├── mep-regulations/                Bind checks to source clauses
│   ├── mep-ifc-authoring/              Build and reopen IFC geometry
│   ├── mep-ifc-mcp/                    Work with IFC through MCP
│   ├── mep-revit/                      Work with Revit
│   ├── mep-network-analysis/           Check ducts, pipes, fans and pumps
│   ├── mep-electrical/                 Check circuits and distribution
│   ├── mep-lighting-analysis/          Evaluate lighting
│   ├── building-energy/                Run energy studies
│   └── mep-delivery-check/             Review evidence before delivery
├── src/bsa/                            Python implementation
│   ├── _platform/                      Command line, MCP and host settings
│   │   ├── cli.py                      Scripts and CI
│   │   ├── mcp_server.py               Local MCP clients over stdio
│   │   └── mcp_tools/                  Tool definitions and input checks
│   ├── _workflow/                      Plan validation, execution and review
│   │   ├── exchange_session.py         Source checks and each model conversion
│   │   ├── model_conversion.py         Select rooms, export formats and replay
│   │   ├── exchange_options.py         Bind assumptions to selected writers
│   │   ├── envelope_review.py          Compare saved OSM to a fresh import
│   │   ├── daylight_cases.py           Shared model and evidence checks
│   │   ├── result_maps/                Result export and independent readback
│   │   ├── moosas_daylight.py          Overcast comparisons and drawings
│   │   ├── daylight_year.py            Annual comparison and independent replay
│   │   ├── glazing_review/             Glazing drawings and study replay
│   │   ├── coordination_book/          Reopen a floor and issue linked sheets
│   │   └── dwelling_delivery/          Checked residential deliverables
│   │       ├── layout.py               Survey and design controls
│   │       ├── inputs.py               Verified annual candidate
│   │       ├── study.py                Common rooms and source evidence
│   │       ├── issue.py                Issue and independent replay
│   │       ├── floors.py               Reopen each saved floor model
│   │       └── book.py                 Linked A3 sheets and room index
│   ├── _air/                           Rooms, terminals and air distribution
│   │   ├── unit_selection/             Setpoints, capacities and winter checks
│   │   ├── air_coverage.py             Air throw and room coverage
│   │   └── air_coordination/           Clearances, openings and access panels
│   ├── _networks/                      Network sizing, pressure and routing
│   ├── _optimization/                  Design and control alternatives
│   │   ├── optimization/               Search, constraints and trade-offs
│   │   ├── system_design/              Air routes, controls and annual loads
│   │   ├── mep_design/                 Joint air, water and electrical layouts
│   │   └── lifecycle/                  Discounted costs
│   ├── _water/                         Water systems and drainage
│   ├── _power/                         Electrical calculations and drawings
│   ├── _lighting/                      Lighting calculations
│   │   ├── daylight_analysis/          Sensor coverage and sensitivity
│   │   └── annual_daylight/            Occupancy, hourly metrics and grids
│   ├── _energy/                        Thermal models and energy studies
│   ├── _simulation/                    Simulation runs and result checks
│   │   ├── moosas_case/                Thermal, daylight and airflow studies
│   │   ├── moosas_light/               Optical mesh checks and Radiance traces
│   │   └── moosas_sun/                 Solar inputs and matrix reconstruction
│   ├── _bim/                           Model authoring and readback
│   │   ├── model_adapters/             Connect a new file format
│   │   │   ├── revit.py                Saved host observations and linked rooms
│   │   │   ├── ifc/                    Objects, service ports and rooms
│   │   │   ├── blender/                Static scenes and native mesh inspection
│   │   │   ├── sketchup/               SKP faces, centrelines and connectors
│   │   │   │   ├── maps/               Saved workplane faces and display checks
│   │   │   │   ├── paths.py            Native instance paths and transforms
│   │   │   │   └── survey.py           Repeated rooms and attached glass
│   │   │   ├── dxf/                    Tagged CAD entities and room outlines
│   │   │   ├── rhino/                  3DM points, curves and solid extrusions
│   │   │   ├── gbxml/                  Room shells and optional 7.03 envelope
│   │   │   │   └── envelope/           Surfaces, openings and layer properties
│   │   │   ├── osm/                    OpenStudio site geometry and layers
│   │   │   ├── moosas/                 Recognized XML and GEO room pairs
│   │   │   ├── moosas_rdf/             Turtle models and measured shells
│   │   │   └── exchange.py             Portable observation JSON
│   │   ├── routing_site/               Obstacles, routes and connections
│   │   └── readback/                   Shared model, ports and comparison
│   │       ├── room_selection.py       Coordinate-preserving room extracts
│   │       ├── result_grid.py          Coverage, sensors and measured readings
│   │       └── glazing.py              Measured panes and host walls
│   ├── _cad/                           Drawings, sheets and native CAD checks
│   │   ├── sheet_templates/            Paper layout, title block and checks
│   │   ├── model_plan/                 MVAC geometry, labels and symbols
│   │   ├── model_details/              Key plans, duct tags and centre spacing
│   │   ├── model_schedules/            Plan references, A3 tables and CSVs
│   │   ├── coordination_sheets/        Duct plans, sections and access
│   │   ├── glazing_sheets/             Wall elevations and analysis sheets
│   │   ├── daylight_sheets/            Workplane maps and sampling checks
│   │   ├── result_viewer/              Offline workplane review and printing
│   │   └── dwelling_sheets/            Room sections, access plans and air duty
│   ├── roomair/                        Survey-based indoor systems
│   │   ├── thermal_loads.py            Room, envelope and outdoor air loads
│   │   ├── air_path.py                 Terminal duty, fan pressure and throw
│   │   ├── selection.py                Equipment and placement for one room
│   │   ├── optimization/               Sizing, annual replay and room comfort
│   │   ├── products/                   Paired ratings and product limits
│   │   ├── placement.py                Search space and room layout ranking
│   │   ├── projection/                 Building, circuits and model checks
│   │   ├── installation/               Catalogue limits and measured sections
│   │   ├── architecture.py             Measured walls, openings and context
│   │   └── circuits.py                 Device allocations and branch geometry
│   ├── plant/                          Shared air systems and plant
│   ├── split_system/                   Indoor and outdoor units
│   ├── engineering_data/               Project identity and shared results
│   ├── knowledge/                      Source indexing and retrieval
│   ├── changes/                        Change impact and selective reruns
│   └── providers/                      Register a different calculation engine
├── contracts/                          Input and output schemas for providers
├── adapters/                           Host bridges, including Revit
├── examples/                           Input files and runnable plans
├── benchmarks/                         Reference cases and expected results
├── tests/                              Regression and integration checks
├── docs/                               Setup, engineering scope and evidence
└── Setup.cmd                           Windows setup
```
