# Building Services BIM Agent

I built this becuz my BIM course made me draw BIM models by hand and I hated it.

## Capabilities

- Reads the project brief and drawings, then flags missing dimensions and design assumptions.
- Runs building services calculations for HVAC, electrical, lighting, water and energy.
- Creates editable models and sheets, tracks revisions and checks the drawings against the calculations.

## Inputs and outputs

### Inputs

- Project brief and design criteria
- Reference floor plans or an existing building model
- Equipment specifications and calculation inputs for the selected system

### Outputs

Depending on the workflow, BSA produces:

- Editable BIM models (RVT or IFC) or CAD drawings (DWG)
- Drawing sheets for review (PDF)
- Calculation results and equipment schedules
- Verification records with outstanding review items

## Architecture

[Module map and refactoring notes](docs/platform/MODULARITY.md) · [Codex design skill](.agents/skills/building-services-design/SKILL.md) · [MCP tool groups](src/bsa/_platform/mcp_tools/__init__.py)

```text
building-services-bim-agent/
├── .agents/skills/    Task instructions for the AI host
├── src/bsa/
│   ├── _platform/     CLI and MCP entry points
│   ├── _workflow/     Project workflows and delivery checks
│   ├── _cad/          Drawing authoring
│   ├── _bim/          BIM authoring and checks on reopened models
│   └── _networks/     Duct and pipe network calculations
├── benchmarks/        Reference cases and checks for expected results
├── contracts/         Shared engineering data schemas
└── adapters/          Integrations with Revit and external tools
```

The CLI, MCP tools and floor-network benchmark share one HVAC design review. It traces physical connections in a reopened Revit model and checks each diffuser's airflow against the room brief. BSA maintains selected algorithms in the repository, including the NetworkX code used to trace port connections.

[Supported workflows](docs/workflow/CANDIDATE_SUPPORT.md) · [HVAC review criteria](.agents/skills/mep-delivery-check/references/air-design.md) · [Upstream source records](docs/REUSE_SURVEY.md)

## Installation

1. On Windows x64, download the release asset ending in `-source.zip` from [GitHub Releases](https://github.com/LYUml/building-services-bim-agent/releases).
2. Extract it into a writable folder and run `Setup.cmd` with internet access. For tools only, run `.\Setup.cmd --skip-floor` in PowerShell.
3. To run the included HVAC floor example, use activated Revit 2027 and AutoCAD with Core Console. Setup records the model and sheet paths in `.bsa/setup-result.json`.

For the current development tree, clone this repository and run
`.\Setup.cmd --profile cad --skip-floor` for the lighter drawing and MCP setup.
Use a Git clone or the named release asset to retain source references.
If your desktop is redirected, [select a physical work directory](docs/workflow/STORAGE.md#after-moving-a-checkout) first.

[Installation options](docs/workflow/INSTALL.md) · [Start your own project](docs/workflow/START_USING.md)
