# Hong Kong A3 coordination register

Add `"sheet_style": "hk"` to a copy of the
[sheet register](../../examples/model-readback/sheet.json). Omit the field for
the existing template. Missing selections use the default. Empty, unknown or
path-like selections are errors. Use a fresh output folder for each drawing set.

```powershell
$job = Join-Path runs ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $job | Out-Null
$sheet = Get-Content examples/model-readback/sheet.json -Raw | ConvertFrom-Json
$sheet | Add-Member -NotePropertyName sheet_style -NotePropertyValue hk
$sheet | ConvertTo-Json | Set-Content "$job/hk.json" -Encoding ascii
bsa readback plan examples/model-readback/model.json --adapter exchange --frame office-local --brief examples/model-readback/duties.json --context examples/model-readback/floor-context.json --sheet "$job/hk.json" --details --out "$job/book"
bsa readback verify-plan examples/model-readback/model.json "$job/book" --adapter exchange --frame office-local --brief examples/model-readback/duties.json --context examples/model-readback/floor-context.json --sheet "$job/hk.json" --details
```

## Reference and scope

The Development Bureau's [CAD Standard for Works Projects, version 1.03.00](https://www.devb.gov.hk/filemanager/en/content_203/cswp%20v1.03.00.pdf)
informs these presentation choices.

| Reference (printed page) | Application in BSA |
| --- | --- |
| §7.1.2, p. 21 | English title-block sizes use a subset of 2, 2.5, 3.5 and 5 mm. A fitted value steps down only to a supported size. Overlong text fails instead of shrinking indefinitely. |
| §9.2, p. 25 | The register beneath the drawing title identifies the plot scale at A3. Unscaled schedules retain NTS. |
| §10, p. 27 | Landscape A3 measures 420 × 297 mm. |

The field hierarchy, preferred drawing number height of 5 mm, project height
of 3.5 mm and wording “PLOT SCALE” are BSA choices. The
[style definitions](../../src/bsa/_cad/sheet_templates/styles.py) do not
control engineering dimensions, duty values, holds or approval. Register
changes require replay against the same selected source. No project file
can supply executable configuration or a signature.

The profile covers the English register only. It does not certify CSWP fonts,
width factors, line weights, layer codes, symbols, bilingual notes, statutory
submission requirements or suitability for construction. Native DWG review
still requires AutoCAD reopening and visual plot inspection.

## Adding a regional style

1. Copy the `hk` entry in the packaged [styles.json](../../src/bsa/_cad/sheet_templates/styles.json)
   under a unique lowercase ASCII identifier. Supply a source, a supported
   scale heading and validated paper heights in millimetres. Keep the
   ordered size list within the available cells.
2. Register the identifier in the `sheet_style` enum in
   [plan-sheet-v1.json](../../contracts/plan-sheet-v1.json). Restart the
   process to reload the catalogue. Select the identifier in the register.
   Project documents cannot choose a resource path.
3. Run `python -m pytest tests/test_sheet_styles.py` and check the new
   region's plan, schedule and detail pages in PDF and DXF.

For a selected profile, the plan's `schedule.json` stores the identifier,
source and SHA-256 in `style_evidence`. Replay compares the effective profile
serialized as compact, key-sorted UTF-8 JSON, including the reference.
Whitespace and other valid profiles do not enter this digest. Omitting
`sheet_style` preserves the original schedule format.

Coordination books, glazing review and daylight plots retain an explicitly
selected register style. Automatically created dwelling floor registers
use the default. The fingerprint described above applies to model plans.
