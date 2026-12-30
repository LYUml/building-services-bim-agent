# MOOSAS and SketchUp

Choose the format by the evidence you need to keep.

| Need | Target | File to keep |
| --- | --- | --- |
| Editable services and rooms in SketchUp | [`sketchup`](MODEL_EXCHANGE.md#sketchup) | `model.skp` plus the separate duty brief and architectural context |
| Measured room geometry with the built-in recognizer | [`moosas`](MODEL_EXCHANGE.md#moosas) | `model.moosas.json` and the entire `rooms` folder |
| One native model for MoosasPy | `moosas_rdf` | `model.ttl` |
| A standard room shell for another programme | [`gbxml`](MODEL_EXCHANGE.md#gbxml) | `model.gbxml` |

Both MOOSAS targets omit services. Keep the original network for air checks.
A room footprint cannot establish adjacency, exterior exposure, a window
height, a thermal construction or an operating schedule.

## Optional Windows runtime

Start with the [exchange installation](../../README.md) on 64-bit Windows
and use its Python 3.12 environment. The source model does not choose the
Python executable or the installation directory.

```powershell
.\.bsa\venv\Scripts\bsa.exe moosas install
.\.bsa\venv\Scripts\bsa.exe moosas status
.\.bsa\venv\Scripts\bsa.exe readback formats
```

Installation is optional. The built-in XML and GEO adapter works without
this download. The [release lock](../../src/bsa/_platform/moosas_runtime/release.json)
fixes the two upstream revisions, the embeddable Python distribution, package
filenames and SHA-256 digests. The installer downloads roughly 315 MB. It
builds the two source distributions from verified local inputs, installs the
wheels offline and checks Python imports in private staging. The installed
copy lives under `BSA_WORK_ROOT/Runtime/moosas-*`. Keep this directory intact.
Repeated installation verifies the existing tree. A modified installation
fails verification and is left in place for investigation.

For an offline installation, give `bsa moosas install --offline PATH` a
directory with `addon.zip`, `core.zip`, `py312.zip` and each file listed under
`distributions`. Use the exact archive bytes from the lock. The other two
dependencies are already inside the addon archive. The installer checks each
digest before extraction. The licenses and third-party binaries remain in
the local host. See [third-party notices](../../THIRD_PARTY.md).

`bsa_moosas_status` reports the integrity check and the installation probe.
`bsa_model_formats` only reports detected prerequisites. There is no MCP
installation operation. This setup does not change SketchUp, load Ruby or
activate an extension. At the pinned revisions the upstream SketchUp
`main_analysis` and `daylight_job` scripts reference interfaces unavailable in
the matching Python package. Use the [tested scope](../REUSE_SURVEY.md#native-moosas-runtime).

## Export, move and reopen a Turtle file

After activation of the BSA environment, run the following from the repository.
Each `--out` directory must be new. In Codex, select `moosas_rdf` in
`bsa_export_model_set` and `bsa_verify_model_set`. Always supply the actual
project frame.

```sh
bsa convert examples/model-readback/model.json --to moosas_rdf --frame office-local --brief examples/model-readback/duties.json --out runs/office-rdf
bsa convert examples/model-readback/model.json --to moosas_rdf --frame office-local --brief examples/model-readback/duties.json --verify runs/office-rdf
bsa convert runs/office-rdf/moosas_rdf/model.ttl --to ifc gbxml --frame office-local --out runs/recovered-rooms
```

You can use a supported `.skp`, `.blend`, `.3dm`, `.dxf`, `.ifc` or gbXML input in
the first two commands. The RDF file is self-contained. The other files in
the export directory let you audit and replay the original conversion.

The writer supplies measured floor, ceiling and side faces to the upstream
topology converter in a private job. It preserves the full footprint in the
native `boundaryWKT` property. The file has one BOT space per source room,
with stable project IDs and names. It sets the native geometry categories
and drops the private staging labels and empty thermal record. It records no
inferred thermal adjacency. Opening an existing file leaves it unchanged.
The public gbXML export remains a geometry-only ClosedShell exchange.

On reopening a file, MoosasPy reconstructs the native objects first. BSA
then checks each wall against the floor and ceiling, recomputes the closed
volume, compares the reported footprint, area and height, and counts any
glazing and skylights. In BSA-tagged files a disagreement beyond one
micrometre or one millionth of a square metre stops conversion. For a native
untagged Turtle input inspect `quantity_conflicts` and the measured and
reported values. Open shells, unresolved void classifications, stepped heights
and unsupported face patches are rejected. The input must be a trusted local
MOOSAS Turtle model. Preserve the original for all material and simulation metadata.

BSA-tagged [net glass](MODEL_EXCHANGE.md#net-glass) is a measured subset.
The writer sends a polygon to the native converter as an opening and retains
its ID and parent. The reader measures `MoosasGlazing.face` after reloading
and checks `parentFace`, the area and the number of faces. The room identity
carries no duplicate window dimensions. Ordinary native openings and roof
lights stay count-only. A study rejects unresolved openings.

## Study a single exposed room

Use a separate [MOOSAS study scenario](../simulation/MOOSAS_STUDY.md) for a
ground-floor room with explicit net glazing, static pressure boundaries,
weather and template. The study checks the native model, runs hourly energy,
Radiance and CONTAM, and exports a separate annual ideal-loads IDF. A
geometry transfer never runs the simulations implicitly.

## Return measured results to SketchUp

For [overcast and annual workplane maps](../simulation/DAYLIGHT_MAPS.md),
add `--map-to sketchup` to `bsa moosas daylight` or `bsa moosas daylight-year`.
Open the included offline viewer to inspect a value and find its persistent
group in the corresponding SKP. This path uses the standalone Radiance
engine and the SketchUp C API. It does not install a desktop extension.

## Implementation

```text
src/bsa/
├── _platform/
│   ├── moosas_runtime/      Pinned archives, installation and host verification
│   ├── moosas_cli.py        Host command routing
│   └── mcp_tools/moosas.py  Scoped tools for Codex
└── _bim/
    ├── readback/            Shared faces, shell measurements and projections
    └── model_adapters/
        ├── sketchup/        Standalone C API and saved geometry inspection
        ├── moosas/          Built-in XML and GEO exchange
        └── moosas_rdf/      Labelled surfaces and native Turtle readback
```

Use `BSA_TEST_MOOSAS_RUNTIME=1` for the optional native integration test and
`BSA_TEST_SKETCHUP=1` for direct SKP tests. These switches do not select a
different engine or suppress any checks.
