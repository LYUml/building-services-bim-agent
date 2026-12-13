# Paired rooftop air design protocol

Freeze the executable, common prompt, brief, source code for selection, independent referee
and host operator at the same clean Git revision. Do not inspect designs from the holdout
before both submissions are captured. The architectural source is a public open shell.
The experiment tests an entire air side under a prescribed fabrication topology and design method.
It does not test unconstrained HVAC synthesis, arbitrary as-built room plans, or stock CAD authoring.

## Buildings

* [Geofabrik Berlin](https://download.geofabrik.de/europe/germany/berlin.html), 2026-12-12
  snapshot with SHA-256 in source.py. © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
  ODbL 1.0. The separate derived geometries retain attribution and the same terms.
  [Berlin building heights](https://daten.berlin.de/datensaetze/gebaudehohen-umweltatlas-wfs-d918088d)
  by Senatsverwaltung für Stadtentwicklung, Bauen und Wohnen Berlin, dl-de-zero 2.0.
  Archive WFS responses outside Git. WFS revisions may change. Keep locked input hashes.
* Only pooled coverage and development records examined before freeze. Development IDs have
  SHA-256 of the decimal way ID modulo five equal to zero. Rank other candidates by the frozen
  revision, target use and ID. Require separate buildings at least 500 m apart. First seek
  a matching building tag, then a commercial shell with a corresponding city use. Require
  single closed plates, 145–460 m², near rectangular, no small edges, at least 0.82 intersection
  over union with a flat-roof city building and two or three city storeys. The city's storey count
  takes priority. Each trial uses the real polygon and roof height, with a repeated plate and
  evenly spaced storeys. The target fit-out is office, retail or light industrial. No process loads.
  Exact eligibility and exclusion logging are in source.py. No substitution after seeing performance.
* No reliable existing room plans in this mapped sample. The brief strips out partitions and proposes a
  new plant, penetrations and shafts. No verified existing mechanical room, structural capacity, survey,
  access route or permissions. Keep the public model data separate from the software licence.

## Execution and acceptance

Use a fresh Setup.cmd installation and a stock Python of the same minor release with the shared math
libraries but no BSA. Research-only sampling uses osmium 4.4.0 and pyproj 3.8.0. From a clean checkout
set the paths for the study, PBF, benchmark Python, clean BSA Python, control Python and installed Codex.

```powershell
$revision = git rev-parse HEAD
& $benchmarkPython benchmarks/plant/blind.py sample $revision --out $study --archive $pbf
& $benchmarkPython benchmarks/plant/blind.py work $revision --out $study --bsa $bsaPython --stock $controlPython --codex $codex
& $benchmarkPython benchmarks/plant/blind.py grade $revision --out $study
```

Randomise order independently in each pair. Six ephemeral Codex jobs use the same model and prompt,
isolated working directories, shell policy and 1500 second deadline per submission. No evaluator feedback.
Pair order and traces are withheld from grading. Report exit status, design wall time and token usage
when present. Three pairs may share a machine, so times measure this run only.
If sampling is interrupted before a manifest exists, resume using the same source cache, same revision
and same ordering in a fresh directory. A runtime failure is preserved. Never run submitted source.

The independent Python referee uses edge clipping, iterative Colebrook and separate length,
energy and psychrometric calculations. Check loads to 0.5 W, exact terminal duties and selected bores,
pressure to 0.35 Pa, three feasible distinct shafts, run lengths to 0.05 m, heat recovery to 0.0005,
fan power to 0.01 kW and coil loads to the tolerances in judge.py. Report each check and each building,
including all misses. Compare route length and pressure on passing designs only. Shorter routes alone
do not establish a better design. No significance claim on three buildings.

Only the numeric spec, source identity and input hashes drive the common host operator. The operator
independently recalculates design conditions for issue, without changing chosen stations, sizes or flows.
A deficient submitted calculation stays failed even if the common report is correct.
From the installed MCP server, call bsa_issue_plant with the relative building, brief, submitted plan and fresh
output for each anonymous submission. Alternatively use this CLI with a project root and explicit host paths.

```powershell
& $bsa coordination issue-plant $model $brief --proposal $plan --out $issue --revit $revit --runner $runner --autocad $core
```

Record exit, warnings, edit rollback, both physical ends, full path, direction, size, system and design flow,
the native schedule and terminal annotations after reopening. Every floor DWG must reopen in AutoCAD
and plot unchanged with passing scale and visual checks. Re-read the PDF and verify registered duties,
file identities and paths. Keep anonymous native outcomes before reporting the arm mapping. A building
passes the scoped trial only when all independent checks and native gates pass. Preserve failed attempts
and manual interventions. Review of actual products, fire strategy and local compliance remains mandatory.

## Prospective replication after the first referee error

The first lock, `ea9865f`, is retained in Git. Its initial grader used the nominal left
strip edge, missing some western facade where large UTM coordinates left a small origin
residual. Its automatic operator also required closer centring than one supplemental model
provided. A mapped industrial use conflicted with the municipal record on one of the three
original cases. Preserve these attempts, including both sets of scores. They are development
evidence once recalculated. No reuse of these sites for a new blind comparison.

For the replication, exclude all development IDs and **every** previously queried way in
previous-sites.json before ranking. Compute the local frame near the origin and recentre
on the actual extrema. Both source systems must support the use. A general commercial tag
may be refined by a specific municipal use. Try office, retail and industrial in that order.
Only if a class has no eligible match, use an education facility converted to open learning space.
Retain exactly the first three eligible, different use classes. The earlier terms, operating
limits, installed host path and equal prompt still apply. The independent reference now
accounts for total floor area and exterior length on every storey and includes both extreme
edges. Cross-check the model-space dimensions from the native AutoCAD export against the
actual outline to 0.1 mm, terminal boxes and text against physical RVT ports, mass continuity
at every fitting, all schedule fields, all PDF hash references and all source identities.
Use `python benchmarks/plant/operator_native.py $package $study` after grade. No repair
of a submitted spec. Keep the same rejection for a failed proposal even if an independent
product replay later succeeds.

## Prospective station-search validation

The second freeze `4f1a9ce` revealed an independent command failure on a recessed
workshop plate. Keep all six answers, grades and operator outcomes at that revision.
The replacement solver must also work when the developer invokes the installed
`bsa_design_plant` command alone, with no interactive retries or edited specification.
Use a fresh freeze, archive, isolated setup, and the unchanged sampling, brief, prompt,
deadlines, numerical judge and native operator above. Exclude both previous sampling
sets in previous-sites.json. A failed answer or missed native check stays failed.

After anonymous grading, run the installed design tool on each original input, and
compare all its chosen station coordinates, shaft, flows and bores to the submitted
specification after unblinding. A byte-identical spec in the same model can share the
recorded native issue. If it differs, issue the direct plan separately. Record direct
results independently from the paired scores. Do not treat a program replay as
additional blind evidence. Report length on jointly valid designs, along with maximum
geometric reach and fan duty. Treat terminal reach as a constraint pending actual
diffuser selection and throw verification.
