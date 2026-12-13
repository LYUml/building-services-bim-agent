# Blind perimeter split study

## Scope and freeze

Compare the design decisions of fresh Codex sessions with and without an installed BSA. Freeze this specification, the exact [work order](task.txt), [brief](brief.json), [sampler](source_cases.py), tools, host adapters, [independent scoring](judge.py), [service checks](verify.py), visual procedure and release source together. Room and wall processing, Revit, AutoCAD, EnergyPlus and report compilation are common downstream services. Neither arm receives a predesigned layout or the other arm's work. The outcome concerns these retrofit decisions. It cannot measure stock Codex independently authoring a native model, whole-building approval or arbitrary RVT ingestion.

Use the original [Swiss Dwellings v3](https://zenodo.org/records/7788422) geometry archive by Matthias Standfest et al., Archilyse AG, CC BY 4.0. The field reader enforces the original ZIP digest. Keep the site split and exclude all previously used study sites and the three current development sites. Survey candidate counts before freeze using only source geometry and occupancy tags. No equipment, simulation or score selection. For each of commercial without residential units, mixed commercial and housing, and housing without commercial units, take one building on a distinct site by ascending SHA256 of revision/site/building. The commercial-only stratum has only one qualifying candidate. Building use is a source tag, not evidence of a different climate, unique room program or independently surveyed construction.

Retain the full normalized architectural input and its attribution. Target one retrofit floor per building with the largest eligible room group of two to five rooms (at least three for housing). Use residential rooms for housing and commercial rooms for the other two. The written sampler fixes room area, height, shape, windows and at least five facade options. Remaining rooms are outside the retrofit. No replacing inconvenient draws, omitting adverse results, or improving proposals after grading. Real submissions and detailed model records stay outside git.

## Equality of treatment

Use the clean candidate from git archive. Run Setup.cmd once in fresh user, cache and dependency directories with system-only initial PATH and the existing licensed Autodesk hosts. Use the installed BSA interpreter in the augmented arm and a separate interpreter without BSA for stock. Keep the same model, effort, project geometry, product tables, scoring equations and 1,500 second budget. The stock arm can use Python, NumPy, SciPy, Shapely, fluids and NetworkX. All design sessions are ephemeral, with no web, personal config or past run inputs. Use random A/B order within each pair. Operators must not open mapping, design logs or proposals until numerical and visual records are sealed. The models can see which commands are available. This is reviewer masking with a deterministic independent numerical judge.

The frozen downstream operator calls bsa_issue_room_air for each unchanged submission. Compare hashes before issuance and on readback. Missing or changed decisions fail. Keep failures, exceptions and timings. Reopen both native formats in their hosts. Verify editable air circuits, service endpoints, slope, sizes, location, window sound, DWG dimensions and schedules, the hourly SQL meter for each alternative, PDF values, BCF digest and blank measurement status. Redistribute anonymized PDFs for visual checks. Check legibility, cropped content, symbols, title, units, section geometry, labels, schedules and report pagination. Store observations before revealing A/B. No manual repair.

## Quality and candidate gate

1. A technical design must pass all project checks including terminal sizing, survey access, clearances, line and drain, trimmed and loaded operating point, nominal throw, and simultaneous same-floor receiver limit. Independent scoring uses the submitted decisions and the fixed survey, a separate bisection and fresh coverage grids. Credit zero for missing or invalid results. Preserve the raw component values.
2. Each full issue also requires native reopen, unmodified proposal, visual acceptance, zero Revit host warnings, no remaining mechanical envelope intersections, passing services, and no failed or indeterminate primary comfort or unmet-hours check. Report all remaining coordination advisories, low speed sensitivities and generic simulation warnings. These are design screens at the stated H setting. An incomplete field test, room boundary outside the retrofit, and an unverified reduced-speed setting must stay marked for review. Do not substitute chart values for a measured traverse.
3. Compare the published design objective, with equal building weights. The mean room score allocates 15 points to nominal visible reach, 35 to reach after filter loading, 15 to loaded throw relative to the farthest point and 15 to short liquid and gas routes. The other 20 reward headroom at the loudest simultaneous receiver. Use the exact fractions in task.txt. This is a project utility function. Its weights do not express code requirements. Timings, formatting and token counts give no advantage.
4. To recommend a candidate require the clean installer check, all three BSA full issues passing, a strictly higher mean and at least two strict BSA wins at two decimal places. Require comparable scores for at least two valid pairs and a higher mean on the valid pairs. Missing decisions or native failures cannot alone establish engineering superiority. Report ties and distinguish small numerical gains from practically important differences. Three cases cannot support a population claim.

## Reproduction

Use a clean checkout at the recorded revision and fresh absolute folders. Set the weather file to the exact EPW in brief.json. The main checkout supplies the benchmark runner. The candidate supplies design and host tools. Set the operator environment to an external BSA_PROJECT_ROOT for project calls. The paired native operator sets it to the study folder.

~~~powershell
python benchmarks/plant/blind.py sample $rev --study split-system --archive $archive --out $dir
Copy-Item -LiteralPath $weather -Destination "$dir/climate.epw"
python benchmarks/plant/blind.py work $rev --study split-system --out $dir --stock $stock --bsa $bsa --codex $codex
python benchmarks/plant/blind.py grade $rev --study split-system --out $dir
python benchmarks/plant/operator_native.py $package $dir
python benchmarks/split-system/verify.py $dir
python benchmarks/roomair/visual.py prepare $dir $review
# Inspect all anonymous plots and report pages and complete inspection.json
python benchmarks/roomair/visual.py lock $dir $review
python benchmarks/roomair/visual.py reveal $dir $result
~~~

For a project with an eligible survey use `bsa coordination design-room-air building.json brief.json --out plan.json` and `bsa coordination issue-room-air building.json brief.json --proposal plan.json --weather climate.epw --out issued --revit $revit --runner $runner --autocad $autocad`. The corresponding MCP tools are bsa_design_room_air and bsa_issue_room_air. For field data use a copy of issued/field-template.json and `bsa coordination check-split-measurements building.json brief.json issued measurements.json --record survey.pdf --out review`. Include the SHA256 of the original field report, instrument identification, calibration dates, unchanged sampling coordinates, measured quantities and downstream verification. The template alone must return review.
