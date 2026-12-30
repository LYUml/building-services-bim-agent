# From a room survey to gbXML

Use the default [room transfer](MODEL_EXCHANGE.md#gbxml) for measured shells.
For a single isolated study with net glass and known construction inputs,
supply a separate [envelope file](../../examples/model-readback/office-pair-envelope.json).
The output contains the actual wall, roof, slab and window polygons. You can
open it independently of the project or export the room to another format.

## Try it with the two offices

The [portable observation](../../examples/model-readback/office-pair.json)
works with the exchange setup. If the signed SketchUp C API is available,
substitute `office-pair.skp`. The first room is rotated in its parent assembly.
The marks named east and west in local coordinates actually face north and
south with project +Y north.

```powershell
$demo = 'examples/model-readback'
$source = "$demo/office-pair.json"
$scenario = "$demo/office-pair-envelope.json"
$room = 'skp-room-74.75.72'
bsa convert $source --frame office-local --rooms $room --to gbxml ifc --target-options $scenario --out runs/envelope
bsa convert $source --frame office-local --rooms $room --to gbxml ifc --target-options $scenario --verify runs/envelope
$xml = 'runs/envelope/gbxml/model.xml'
bsa convert $xml --frame office-local --to exchange ifc --out runs/return
bsa convert $xml --frame office-local --to exchange ifc --verify runs/return
```

In Codex, use `bsa_model_formats` to inspect `formats.gbxml.target_options`.
Pass the same `rooms`, `targets` and `target_options` path to
`bsa_export_model_set` and `bsa_verify_model_set`. Options can only configure
an already selected writer. This example leaves IFC unchanged. The host
checks the project path, frame, room selection and every property before
creating the output folder.

| File under `runs/envelope` | What to check |
| --- | --- |
| `room-selection.json` | Excluded room and panes, source inventory and warnings |
| `target-options.json` | Snapshot of the assumptions, bound to the original file digest in `conversion.json` |
| `gbxml/model.xml` | gbXML 7.03, one zone, six gross surfaces, two absolute unframed openings |
| `gbxml/reopened.json` | Neutral room outline and measured net glass, in the source frame |
| `gbxml/reopened-quality.json` | Recovered declarations under the room's `native` entry, including layer order, origins and optical values |
| `gbxml/comparison.json` | Geometry differences, omitted systems, glazing area, layer resistance and heat capacity |

A verified result still says `spaces_only`. A room projection can carry glass
and layer properties while omitting services, neighbouring rooms and loads.
Keep the XML and the assumptions with the job. The portable geometry alone
cannot restore the construction choices.

## Measurement and design inputs

The example has 48 m² of floor area, a measured height of 3 m, a volume of
144 m³ and two 1.6 by 1.2 m panes. Gross walls total 84 m². Subtracting
3.84 m² of clear glass gives 80.16 m² of opaque wall. The example treats
the glass as the full unframed openings. Verify frame and mullion details
before using a building survey this way.

The [outer document](../../src/bsa/_workflow/exchange_options.py) fixes the
coordinate frame and maps target names to typed property sets. The
[room envelope profile](../../src/bsa/_bim/room_envelope.py)
requires all of the following.

- Select one uniform-height room without shafts. Each clear pane must sit
  strictly inside one wall. Supply exactly the measured pane IDs, with no
  geometry overrides.
- State the basis, +Y north and the isolated ground-floor exposure. The
  declared project ground must coincide with the surveyed floor. Here it
  is at Z = +3 m. The second office is omitted by assumption. Never treat a
  real upper floor as ground contact just because its neighbour was excluded.
- For slab, roof and exterior wall, give the source and one to ten massive
  layers in outside-to-inside order. Each layer records thickness in m,
  conductivity in W/(m·K), density in kg/m³, specific heat in J/(kg·K),
  roughness and three absorptances. Resistance in this report sums thickness
  divided by conductivity. It excludes surface films and thermal bridges.
- For each fixed or operable pane declare the source, U-factor in W/(m²·K),
  solar heat gain coefficient and visible transmittance. Fractions use
  values from 0 to 1, with zero excluded in this profile.

The synthetic material set follows the MOOSAS 1.3.5 office example's
`annual.idf`, using the `CN/GB55015-2021/3A/Office` template.
The ground slab uses 50 mm of insulation and 200 mm of concrete. The wall
and roof use the example's 100 mm opaque layer. Simple glazing has U = 2.4,
SHGC = 0.60 and visible transmittance = 0.744. These values are study
assumptions. The dataset supplies no product approval or compliance basis.

## What survives a transfer

The reader checks a complete `BSA-RoomEnvelope-1` before promoting windows
to measured glass. It compares outward gross loops with the closed shell,
resolves every host and layer reference, measures four corners per opening,
and rejects changed units, duplicate links, overlapping panes and unexpected
overrides. Imported untagged gbXML remains a shell observation. A generic
opening alone does not establish a net glass measurement.

The normal 6.01 file remains `model.gbxml`. The optional 7.03 file uses
`model.xml` so OpenStudio 3.11.0 can run its built-in validator. See
[upstream checks](../REUSE_SURVEY.md#gbxml-room-envelope).
To obtain an editable OSM and compare the assigned SDK properties, use
[the OpenStudio import](OPENSTUDIO.md#make-and-verify-an-editable-model).
This is a geometric and material handoff. There are no schedules, weather,
shading surfaces or HVAC controls in the file.

To [repeat the five-sheet study](MODEL_EXCHANGE.md#continue-from-the-saved-ifc),
set `$model = $xml` in that procedure. MOOSAS reads the measured panes and
uses the separately chosen [study template](../../examples/model-readback/office-pair-study.json).
Changing the XML material values alone does not change that template.
To run with the actual layer order and per-window declarations, follow
[the model-bound EnergyPlus example](../simulation/THERMAL_ENVELOPE.md).
