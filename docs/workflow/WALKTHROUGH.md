# From a model to a checked drawing

Run `.\Setup.cmd --profile exchange` from a Windows checkout. Activate its environment
with `.\.bsa\venv\Scripts\Activate.ps1` in PowerShell.
Use new output directories for this synthetic office.

## Model exchange

The first command writes the selected formats. The second reopens the files
and checks them against the same brief and floor context.

```powershell
bsa convert examples/model-readback/model.json --to ifc dxf rhino gbxml moosas --frame office-local --brief examples/model-readback/duties.json --context examples/model-readback/floor-context.json --out runs/office
bsa convert examples/model-readback/model.json --to ifc dxf rhino gbxml moosas --frame office-local --brief examples/model-readback/duties.json --context examples/model-readback/floor-context.json --verify runs/office
```

## Draw from the saved IFC

Use the exported IFC and its saved floor context for both commands.
The verification step checks the saved drawing set.

```powershell
bsa readback plan runs/office/ifc/model.ifc --adapter ifc --frame office-local --brief examples/model-readback/duties.json --context runs/office/floor-context.json --sheet examples/model-readback/sheet.json --schedules --out runs/office-drawings
bsa readback verify-plan runs/office/ifc/model.ifc runs/office-drawings --adapter ifc --frame office-local --brief examples/model-readback/duties.json --context runs/office/floor-context.json --sheet examples/model-readback/sheet.json --schedules
```

Open `runs/office-drawings/drawings.pdf` for the A3 plan and schedules.
The DXF files are editable. The CSVs retain unrounded readings.
For other formats and drawing options see [model exchange](../bim/MODEL_EXCHANGE.md).
