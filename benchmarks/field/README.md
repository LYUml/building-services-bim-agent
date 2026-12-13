# Apartment HVAC field study

## What the design covers

Start with a whole architectural building and a client brief. The source adapter converts
[Swiss Dwellings v3](https://zenodo.org/records/7788422) to metric polygons and heights.
Credit Matthias Standfest et al., Archilyse AG, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
IDs and apartment assignments come from the published geometry. Some heights are defaults.
These are measured-building derivatives, with no claim of a site survey by BSA.

The apartment service boundary supports heat-recovery ventilation with fresh supply and
separate background extract, room fan coils and paired changeover water connections.
It excludes public areas, hoods, risers, outdoor connections, coil internals and plant.
The assumed services zone, facade inference, thermal properties, weather and trial design
duty are specified in [brief.json](brief.json). Verify real elevations, opening permissions,
condensate drainage, acoustics, equipment curves and access before adoption.
The solver compares distribution layouts within this topology. The reported all-air
requirement is a sizing diagnostic. It does not constitute a second designed plant.
Pressure estimates are at design flow. The comparison index weights length plus 0.5 m
per turn by (bore / 75 mm)^0.6, then adds 0.2 per turn, 0.1 times both critical air
pressures in Pa and 0.001 times critical water pressure in Pa. It has no currency units.

## Reproduce a development issue

Run Setup.cmd, select a fresh project folder via the host environment BSA_PROJECT_ROOT
and use its Python and bsa executables. The archive is a research input and is optional.
Both development indices are included in the installation.

```powershell
python benchmarks/field/source.py $archive runs/field/dev --limit 55
bsa coordination design-building runs/field/dev/483.json benchmarks/field/brief.json --out runs/field/plan.json
python benchmarks/field/judge.py runs/field/dev/483.json benchmarks/field/brief.json runs/field/plan.json runs/field/review.json
bsa coordination issue-building runs/field/dev/483.json benchmarks/field/brief.json --proposal runs/field/plan.json --out runs/field/issue --autocad $accoreconsole
```

MCP tools `bsa_design_building` and `bsa_issue_building` take project-relative
`model`, `brief` and fresh `out` paths. The issue can use an exact `proposal`, or
compute the plan internally. With AutoCAD, reopen the DWG and inspect every plot.
Without it, set `native_sheet=false` for editable DXF only. A changed brief requires
a fresh plan. Use [task.txt](task.txt) for the neutral plan fields.
An IFC4 file contains spaces, architectural context, swept circular bores, indexed
interface markers and paired ports. Terminal symbols are coordination envelopes.
Readback validates IFC schema, shape generation, branch dimensions and endpoint relations.
Each A1 sheet pairs the actual XY ventilation plan and a translated water view.
A common water centreline represents stacked supply and return legs.
The thermal PDF is a design-day study. Research credit for the RC method goes to
the Department of Architecture and Building Systems of ETH Zürich.

## Frozen test protocol

1. Push a tested revision including this protocol, the source split, both indices,
   [prompt](task.txt), [client assumptions](brief.json), issuer, [judge](judge.py)
   and [independent calculation](reference.py). Record its 40-hex SHA. Use this exact
   clean checkout, fetched before identifying any test building. Changes require a
   fresh study. Never replace a selected building or fit the design to the test.
2. Development sites have SHA-256 of UTF-8 `bsa-site-v1/<site>` modulo 10 below 6.
   Also exclude site 210, the CSV format example. The others are held out,
   including all their repeated storeys. Require valid metric
   geometry, unique room and apartment keys, at least two residential storeys and
   a supply and extract use in each dwelling. Choose the smallest SHA-256 of
   `<revision>/<site>/<building>` in each 2–3, 4–5 and 6–8 dwelling stratum,
   excluding previously selected sites. Retain the whole building. No selection by
   design score, route length or solver success.
3. Each building gets two fresh, independently randomized anonymous slots. Each
   starts with byte-identical building.json, brief.json and prompt. No cross-run
   memory, outside source, project instructions, internet, feedback or answer keys.
   Same Codex model gpt-6.2-sol, medium effort, 1,500 s per run. The general
   Python stack in both includes pinned NumPy, SciPy, NetworkX, Shapely and fluids.
   Only one arm gets the installed BSA. Tool availability is observable to the
   model. The building is held out and scoring is label-blind, not double-blind.
4. Grade frozen JSON only, without solver imports. Count scope, interface,
   list, balance, route geometry, duty, dimension, pressure, coil, thermal and
   coincident-profile checks individually. See task.txt for the tolerances.
   Every check must pass for automatic acceptance. Retain the failed checks,
   exit codes and timeouts. A missing or unreadable submission scores zero.
   Ancillary option comparisons, transfers, access and readability require
   separate review. A complete numerical pass does not authorize construction.
5. Run the same issuer on both submitted files without manual fixes, even for a
   failed numeric score when the file is renderable. Reopening and plot review
   are separate evidence. Record wall time, model token counters, commands,
   infrastructure failures and interventions. Do not include operator time in
   model design time. Three paired buildings are descriptive evidence only.

```powershell
python benchmarks/field/blind.py sample $sha --archive $archive --out $study
python benchmarks/field/blind.py work $sha --out $study --codex $codex --stock $stockPython --bsa $installedPython
python benchmarks/field/blind.py grade $sha --out $study
```

Keep the archive, raw plans, model session traces, setup environments, local paths
and drawing outputs outside Git. Only publish redacted results and their hashes.
