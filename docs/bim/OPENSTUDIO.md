# OpenStudio model exchange

Read an existing `.osm` or build an editable envelope from a
[measured gbXML room](GBXML_ENVELOPE.md). Both paths use the pinned
OpenStudio 3.11.0 SDK in a separate process. The CLI does not launch a
desktop application. It stages only the input model, leaving any companion
workflow, measures and project programs untouched.

## Installation

Use `.\Setup.cmd --profile exchange --openstudio` on Windows.
It adds the pinned SDK to the exchange installation and checks an editable
room. See `model_exchange.openstudio` in `.bsa/setup-result.json`.
The `hvac` profile already includes the SDK. Add `--openstudio` for its
extra import check. This handoff needs no EnergyPlus executable or EPW.

## Make and verify an editable model

Start with the [two-office example](GBXML_ENVELOPE.md#try-it-with-the-two-offices).
After the room selection and transfer, run the following in the same checkout.

```powershell
$xml = 'runs/envelope/gbxml/model.xml'
bsa readback envelope $xml --frame office-local --out runs/openstudio
bsa readback envelope $xml --frame office-local --verify runs/openstudio
bsa convert runs/openstudio/model.osm --frame office-local --to ifc exchange --out runs/return-osm
bsa convert runs/openstudio/model.osm --frame office-local --to ifc exchange --verify runs/return-osm
```

In Codex call `bsa_create_openstudio_envelope` with `source`, `frame`, `out`.
Verify with `bsa_verify_openstudio_envelope`, replacing `out` with `run_dir`.
The two calls take the original XML as the source.

| Delivered item | What to review |
| --- | --- |
| `model.osm` | Editable SDK model with the actual space, zone, six gross surfaces, two subsurfaces and assigned constructions in this example |
| `source.json` | Source footprint, measured windows, XML metadata and declared material sources |
| `reopened.json`, `quality.json` | Neutral geometry, actual SDK coordinates, layer values, glass performance and property origins |
| `faces.csv` | Boundary type, wind and sun exposure, wall azimuth clockwise from +Y, gross area, net glass and remaining opaque area |
| `windows.csv` | Source mark, opening ID, actual parent, azimuth, clear area, U-factor, solar heat gain coefficient and visible transmittance |
| `layers.csv` | Outside-to-inside order by construction, mass properties, absorptances, layer resistance and areal heat capacity |
| `comparison.json`, `envelope.json` | Geometry checks, totals, translator details, source digest and delivered file inventory |

The example yields 84 m² of wall, 3.84 m² of glazing and 80.16 m² of opaque
wall. Its original east and west marks face 0° and 180° after the assembly
rotation. Check the actual coordinates and azimuth when interpreting labels.

The transfer keeps the imported geometry and thermal values. BSA adds the
frame, missing room number when supplied, input digest and provenance text.
It measures the saved OSM again and checks ordered layers, assignments,
exposures, window dimensions, hosts and optical properties. Verification
also repeats the XML translation in disposable storage and compares the
complete SDK records. Random handles are normalized by first occurrence,
preserving repeated references. Save edits in a separate working copy.
A modified issue must not pass replay as the original issue.

The result is a one-room envelope. It lacks weather, loads, schedules,
neighbouring shade and HVAC. The project Z coordinate is preserved. Check
the intended ground datum when adding an energy model. Reopening this
handoff alone does not calculate annual performance. For an isolated room,
[bind the saved layers to EnergyPlus](../simulation/THERMAL_ENVELOPE.md)
with a separate weather and operations study.

## Read another OSM

```powershell
bsa readback inspect project.osm --adapter openstudio --frame site --out runs/survey
bsa convert project.osm --frame site --to ifc exchange --out runs/site
```

Use the actual site frame. The reader applies the SDK's site transformation,
including space offsets and rotation and the building north angle, to every
surface and window. Each physical space appears once. Thermal zone
multipliers remain in `quality.json`. Multipliers do not create extra floors.
The room shell needs a flat floor, vertical walls and horizontal ceiling
patches. Stepped ceilings retain the measured volume without a single
neutral height. Review any conflicts with the SDK's area or volume overrides.

In a generic OSM the stable room UID is `osm-space-` plus its native handle
without braces. Keep `quality.json` for the mapping to space and zone names.
Ordinary fixed and operable openings are counted and retained there as
polygons. Use the explicit native subsurface name `A-GLAZ/<mark>` only
for a surveyed net glass face, with a unique mark and a single unframed,
unmultiplied rectangle fully inside one exterior or interior wall patch.
A frame, reversed winding or incorrect host fails the check.

BSA's tagged transfer retains the source room and pane IDs. Those files
support the same [model-based glazing review](GLAZING_SET.md) as other
readers. The standalone transfer check is specific to this profile.
Converting a generic OSM to IFC transfers measured rooms and qualifying
glass only. Keep the original for systems, schedules, shading and zone
relationships. See [upstream decisions and checks](../REUSE_SURVEY.md#openstudio-site-and-envelope-transfer).
