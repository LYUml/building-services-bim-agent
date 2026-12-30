# Building Services Agent (BSA)

I built this becuz my BIM course made me draw BIM models by hand and I hated it.

BSA reads building models, compares mechanical, electrical and plumbing layouts,
and produces drawings. It reopens the models to check dimensions, connections and quantities.

[Quick start](#quick-start) · [Optimization](#design-optimization) · [Interfaces](#interfaces) · [Walkthrough](docs/workflow/WALKTHROUGH.md)

## Drawings

A duct fitting blocked panel B on unit U002 in the left-hand arrangement.
Adding 400 mm of straight duct let BSA route around it. Both access options now fit in the model.

| M-101 · Floor plan | M-102 · Outdoor air distribution |
| --- | --- |
| ![Six room units and the outdoor air route on the floor plan](docs/figures/showcase/plan.png) | ![Duct sizes, airflow rates and terminal locations](docs/figures/showcase/ducts.png) |
| **M-402 · Before · 7.80 m of straight duct** | **M-402 · After · 8.20 m of straight duct** |
| ![The hatched overlap blocks panel B in the left-hand arrangement](docs/figures/showcase/access-hold.png) | ![Both access arrangements clear the revised duct route](docs/figures/showcase/access.png) |

[Original A3 set](docs/figures/showcase/air-conflict.pdf) · [Revised A3 set](docs/figures/showcase/air-coordination.pdf) · [Wall section](docs/figures/showcase/opening.png) · [Coordination checks](docs/bim/ROOMAIR_COORDINATION.md#check-access-before-ranking-a-route)

BSA added the air systems to a floor from [Swiss Dwellings v3](https://zenodo.org/records/7788422)
by Matthias Standfest et al. and Archilyse AG ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
Wall openings and maintenance access still need site review.

Other drawing sets include [daylight maps](docs/evidence/model-readback/daylight.pdf) and [glazing details with thermal loads](docs/evidence/model-readback/thermal.pdf).

## Design optimization

### Which office layout costs less?

BSA combined supply air, lighting, cold water and power on a [three-zone test floor](examples/routing-site/office.ifc).
34,560 combinations passed the study checks. XTS is a test currency.

| Priority | Annual electricity (kWh) | 20-year present cost (XTS) |
| --- | ---: | ---: |
| Lowest cost | 11,544.54 | 68,302.58 |
| Cost and electricity | 11,531.26 | 68,323.31 |
| Lowest electricity use | 11,519.94 | 68,508.89 |

The middle option used 13.28 kWh less per year than the cheapest layout.
The extra cost was 20.73 XTS over 20 years. BSA reopened the IFC and checked
66 components and 46 port pairs. The search covered only the generated layouts.

[Selected IFC model](docs/figures/showcase/office-services.ifc) · [Results](docs/optimization/BUILDING.md#worked-office-result) · [Run the study](docs/optimization/BUILDING.md#run-from-ifc)

### Three more studies

- **[Duct routing](docs/optimization/DISTRIBUTION.md#what-was-compared)** · One feed instead of two added 1.25 m of straight duct and cut 20-year cost by 15.4%.
- **[Lighting](benchmarks/optimization/README.md#which-changes-reduced-electricity)** · The new layout cut lighting use by 1,845.52 kWh but raised air conditioning use by 515.57 kWh.
- **[Room controls](benchmarks/optimization/README.md#zoned-controls-and-a-decision-that-weights-alone-miss)** · Individual heating settings saved 37.74 kWh and avoided 14 room-hours of discomfort compared with a uniform 23°C.

## Quick start

From a local clone on Windows x64, run these commands in PowerShell with internet access.

```powershell
.\Setup.cmd --profile exchange
$setup = Get-Content .bsa/setup-result.json -Raw | ConvertFrom-Json
$setup.model_exchange.example_set
```

The last line prints the path to a sample PDF. This example runs without Revit or AutoCAD.

[Installation options](docs/workflow/INSTALL.md) · [Start a project](docs/workflow/START_USING.md) · [Convert a model](docs/workflow/WALKTHROUGH.md#model-exchange)

## Interfaces

```text
BSA
├── Call it
│   ├── MCP (stdio)     Codex and other local MCP clients
│   └── CLI             Scripts and CI
├── Run a workflow
│   ├── Inputs          Briefs, drawings and design criteria
│   ├── Engineering     HVAC, power, lighting, water and energy
│   ├── Optimization    Compare feasible designs and controls
│   └── Verification    Reopen models and check the results
└── Connect other tools
    ├── Model adapters  IFC, SketchUp, Rhino, Blender, gbXML
    ├── Host bridges    Revit and AutoCAD
    ├── Simulation      EnergyPlus, Radiance and EPANET
    └── Providers       Your own calculation engine
```

Use [MCP](docs/platform/MCP_SERVER.md) or the [CLI](docs/workflow/WALKTHROUGH.md) to call the same engineering code.
To add a file format, write a [model adapter](src/bsa/_bim/model_adapters/).
To use a different engine, implement a [contract](contracts/modules/) and [register a provider](src/bsa/providers/).

[Architecture](docs/workflow/ARCHITECTURE.md) · [Code map](docs/workflow/WALKTHROUGH.md#repository-tree) · [Supported workflows](docs/workflow/CANDIDATE_SUPPORT.md) · [Roadmap](docs/ROADMAP.md) · [Sources and licences](docs/REUSE_SURVEY.md)
