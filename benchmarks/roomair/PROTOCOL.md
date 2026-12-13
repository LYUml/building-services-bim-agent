# Partitioned dwelling HVAC study

## Locked scope

A design-only, paired test of the same Codex model with and without BSA design tools. The design input is the same normalized building and brief. Geometry preparation and downstream execution are common services. This measures the incremental value of design tools. It does not test independent stock operation of the proprietary hosts or ingestion of arbitrary architectural RVT files.

Use a clean tracked commit containing this protocol, the exact task, brief, sampler, judge, MCP tools and host adapter. Use unmodified Setup.cmd from its source candidate in clean user, dependency and cache directories. EnergyPlus restores on first room issue from the verified 25.2 Windows archive. Revit 2027, AutoCAD Core Console and a valid host licence are local requirements. Save the original command records and archive hash. Inputs and native job files stay outside source control.

Swiss Dwellings v3 by Matthias Standfest et al., Archilyse AG, [record](https://zenodo.org/records/7788422), CC BY 4.0. Use its original geometry archive at the MD5 in the field extractor. Exclude every development site from the earlier site split plus sites 392, 11262, 1003 and 210. Geometry-only preflight revealed 6, 4 and 3 eligible buildings, respectively. Draw one from each band of 7 to 10, 11 to 14 and 15 to 20 occupied rooms, using a new site each time. Eligibility requires 2 to 4 storeys, multiple homes, openings, at least one irregular room and bounded floor and room dimensions. See sample.py for exact limits. Rank by SHA-256 of frozen revision, site and building. No replacement after sampling. These are real residential geometries with possible default heights. Neither the HVAC nor the imposed comparison climate is measured.

## Acceptance and masking

- Each pair receives the exact task in task.txt, identical bytes of the two inputs, isolated writable projects, a new ephemeral Codex CLI session, the same model and reasoning setting, disabled web search, no user configuration and a 1500 s design limit. Use a Python environment without BSA for stock. Check the installed entry points and package availability in each. Random A/B order per pair. Do not examine prompts in execution logs, arm mappings or source-identifying plan extras before recording anonymous results and the visual review.
- The independent judge has no BSA imports. Three checks cover input identity, review status and completeness. Six per room cover matching ID and all loads, the chosen pair and operating point, clearances, pressure and rated throw, measured coverage and ratio, and project limits. One failed check precludes an all-pass design. Record duct metres, area coverage, pressure and design time separately. No weighted winner or claim of statistical significance.
- Apply the same frozen native issuer to every available unchanged submission. Discrepancies between the input and the physical design or reported values can prevent issue. Preserve error logs. Retain missed project thresholds in the report. For issuance require RVT close and reopen with all room areas, duct and family IDs, rollback edits and reciprocal physical connections, DWG reopens and plot scale, editable entities and independent visual review of every plotted plan. Preserve warning lists and require examination before interpretation. Check PDF pages, named units, energy totals and input and output hashes.
- Run three complete weather years per issue, each with hourly, monthly and annual checks. Use the EPW named in brief.json with verified bytes. Compare the proposed control with the reference and lower SHGC independently. The proposed case must meet the brief in each room. The speed and solar cases are sensitivities. Missing evidence, out-of-range predictions and visual concerns remain explicit. The scope excludes equipment certification and construction release.

## Execution

In a PowerShell session with a host-selected project directory, invoke the installed tools directly for one project.

```powershell
bsa coordination design-room-air building.json brief.json --out plan.json
bsa coordination issue-room-air building.json brief.json --out issued --proposal plan.json --weather climate.epw --revit $revit --runner $runner --autocad $autocad
```

The corresponding server tools are bsa_design_room_air and bsa_issue_room_air. Configure all three host paths on the server. Use project-relative paths. Omitting proposal runs automatic design. The weather file is caller-supplied data, never executable input. For the paired trial set $rev to the frozen full commit, $dir to an unused absolute study root, $stock and $bsa to isolated Python executables, and $package to the clean candidate installation.

```powershell
python benchmarks/plant/blind.py sample $rev --study roomair --out $dir --archive $swiss
Copy-Item -LiteralPath $epw -Destination (Join-Path $dir climate.epw)
python benchmarks/plant/blind.py work $rev --study roomair --out $dir --stock $stock --bsa $bsa --codex $codex
python benchmarks/plant/blind.py grade $rev --study roomair --out $dir
python benchmarks/plant/operator_native.py $package $dir
```

Retain frozen.json, anonymous.json, each native receipt and sheet review before opening mapping.json. Any diagnostic reruns must use separate directories and leave original grades unchanged.


## Post-run verification

The following supplementary commands were added after design freeze. They neither submit designs nor update the grade. The original runner exposed arm names in a progress message. The current runner keeps that metadata in the private metrics logs. Use the extra shuffle for plotted files even if CLI output is hidden.

```powershell
python benchmarks/roomair/readback.py $dir
python benchmarks/roomair/visual.py prepare $dir $review
```

Review every numbered sheet and report in the new review folder. In inspection.json record a Boolean acceptance and a short observation per file. Keep the order file hidden from the reviewer. Then run the following commands.

```powershell
python benchmarks/roomair/visual.py lock $dir $review
python benchmarks/roomair/visual.py reveal $dir $result
```

The readback checks the extracted DWG entity positions, schedule fields, reported load context, duct adjacency, SQL totals, report and model file hashes. Visual acceptance concerns title, key, symbols, dimensions, schedule readability, clipping and report pagination. A limited pass requires all original design checks, native delivery, visual acceptance, and no failed or indeterminate primary comfort checks. The sensitivity experiments and subsequent coordination review remain separate. The comparison cannot support a finding of regulatory compliance.
