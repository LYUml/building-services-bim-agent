# Reduced-speed perimeter design comparison

**Hold the release.** BSA won one accepted pair. The [protocol](PROTOCOL.md) requires two strict wins, three accepted BSA issues and higher means. The arithmetic means over all three designs were **88.012910** for BSA and **88.007823** for stock Codex. Only two pairs passed delivery. See the [sealed results](evidence.json), [session and SQL audit](audit.json) and [regression checks](../../tests/test_low_speed_results.py).

| Survey | Selected rooms | Window receptors | Checks per arm | BSA | Stock | Delivery and decision |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 523, public offices | 2 | 175 | 654 | 91.390938 | 91.390938 | Both failed the Revit warning check |
| 2925, community room and adjacent rooms | 4 | 87 | 682 | 86.518806 | 86.503546 | Both accepted under the frozen protocol, BSA ahead |
| 1050, four residential levels | 8 | 160 | 1,950 | 86.128985 | 86.128985 | Both accepted, tie |

All three buildings include housing. Only the 14 named perimeter rooms are served. The 197.85 m² is the approximate simulated floor area. The building source is [Swiss Dwellings v3](https://zenodo.org/records/7788422) by Matthias Standfest and colleagues, Archilyse AG, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We converted the survey, chose the scope and proposed services. The first two strata each had one eligible building. The third had five. No replacement or repair was allowed. These conditions limit the generality of the result.

## What ran

* The prospective freeze was `0d3896daf12d235beb5870e195caeecd944b2f22`. Its unreleased 0.1.0b7 ZIP had SHA256 `b19c1f035849abc49c65df50ce76881de3bb03c4e747dee6ab49816c3b5970b2` and 3,929 verified committed files. Installed bytes matched all 72 files in plant, roomair, split_system and spatial_review, including the Pascal, BIMCraft, DDC and Text2BIM integrations.
* One Setup.cmd run used fresh Windows application profiles and dependency caches with Python, Git, Node, pip and BSA absent from PATH. The workstation retained licensed Autodesk hosts. The installer reported 114 MCP tools. We reopened the eight-room example with 47 members, reviewed its two plots, including wide margins and zero-flow rows, and confirmed the dedicated Revit exit.
* Six fresh Codex CLI 0.177.4 sessions used gpt-6.2-sol, medium effort, the same 1,500 s limit, no web, matched Python 3.12.16 and scientific packages. The control interpreter lacked BSA. The six prompt copies match the frozen text with Windows line endings. Both sides received the same per-building files. All sessions exited zero. Each augmented session ran the installed designer successfully once. Aggregate design times were 448.20 s and 799.49 s respectively with pairs in parallel. Time carried no points.
* The anonymous plans went unchanged through the same installed MCP operator. This compares decisions under shared authoring, plotting and analysis infrastructure. It does not measure independent CAD automation. Numeric results and visual observations were locked before unmasking. Each side reopened three RVTs, with 140 editable items, 56 air and 84 service connections, and 12 AutoCAD DWGs. All dedicated Revit sessions exited. We reviewed 24 plots and 96 report pages. Ten pairs of plots and 34 report pages matched other renders. All 76 distinct page renders were inspected. The 523 Z002 leader crosses a partition. Its endpoint remains traceable. AutoCAD emitted duplicate PageMode entries. The PDFs rendered successfully.
* The [subsequent field checks](field-reviews.json) used the still-empty templates and the installed MCP. All six remain at review. The receptor counts describe empty slots. No field flow, local velocity, sound or drain observation was provided.

## What the margin means

The decisions matched in 523 and 1050. In 2925 BSA used 11.38 m per refrigerant line across four circuits compared with 11.49 m. The mean worst low-speed plan coverage rose from 96.59% to 96.60%. The cooling sound upper bound rose from 43.665 to 43.692 dBA. Estimated axial headwind exposure fell from 170 to 168 unit-hours but cooling-mode exposure rose from 50 to 72. The annual HVAC meter was 4,355.39 kWh on either side. The small score difference cannot establish better installed comfort, lower energy bills or a general design advantage.

The [independent post-reveal calculation](ceiling.json) keeps the H trim when solving the two L intersections. For each terminal it bounds coverage with the shortest qualifying throw. It then allows optimistic combinations across terminals. For a fixed rack it credits every other room with its best utility and minimum sound at each window independently. The discrete relaxation ruled out a further 0.0001 point in 523 and 2925 within solver tolerances. The discrete check for 1050 did not close. The bound gives no release credit.

[Earlier development work](grid.json) retained all 2,769 original stations and offered 16,114 stations to 19 rooms. Three MCP replays on the development checkout chose 16 new positions. The score rose in each case. For 1322 the bound fell by about 0.34 dBA and each line grew by 0.46 m. These buildings were excluded from the new comparison.

## Remaining engineering findings

* In both 523 issues the same separation line produced a transaction notice and a saved warning. There was one offending element per model. Both issues remain failed even though the service geometry checks passed.
* Both 2925 reports retain the EnergyPlus zone-closure warning. Additional diagnostic output identified Z004 and the floor-area times height fallback. The original protocol did not reject this warning. Treat annual results as provisional.
* In 1050 the first floor Z002 passed the prescribed primary comfort test but failed the air-speed sensitivity. The plan and report retain a BCF action to measure local speed. A second sensitivity and a room-average prediction cannot establish field performance.
* Each primary run retained one flow-to-capacity warning per coil. The near-rating runs removed these warnings and changed annual consumption by −12.19, −24.76 and −40.57 kWh respectively. They do not establish certified performance at the model conditions. Supports, penetrations, discharge conditions, ventilation, downstream drainage and commissioning require project evidence.

## Replay

Use the [frozen protocol](PROTOCOL.md) for prospective work. Run the first two commands below on the public checkout. The remaining commands use the unchanged local run, including sealed logs and native files. Keep those outside the repository. Solver limits can leave a numerical bound open.

~~~powershell
python benchmarks/split-system/verify_evidence.py --evidence benchmarks/low-speed/evidence.json
python -m pytest tests/test_low_speed_results.py
python benchmarks/split-system/verify_evidence.py --evidence benchmarks/low-speed/evidence.json --paired "$trial/paired"
python benchmarks/operating/audit.py $trial "$trial/replay-audit.json"
python benchmarks/exposure/ceiling.py $trial "$trial/replay-ceiling.json"
~~~

## Automatic reissue after reveal

After the [source corrections](../../docs/REUSE_SURVEY.md#survey-orientation-thermal-enclosures-and-leaders-on-reopened-plans), we sent the unchanged survey, brief and weather to `bsa_issue_room_air` three times on a development checkout. No plan or previously issued geometry was supplied. [Independent verification](reissue.py) matched every sorted decision digest to the sealed session audit. The [reissued records](reissued.json) do not affect the blind result or release eligibility.

| Building | Checks | Editable items | Air / pipe links | DWGs | Report pages | HVAC kWh before / after | Missing field entries |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 523 | 654 | 20 | 8 / 12 | 2 | 15 | 2,669.95 / 2,669.84 | 190 |
| 2925 | 682 | 40 | 16 / 24 | 2 | 15 | 4,355.39 / 4,356.95 | 114 |
| 1050 | 1,950 | 80 | 32 / 48 | 8 | 18 | 9,232.63 / 9,232.63 | 211 |

All three RVTs reopened without host warnings. The dedicated processes exited. In 523 the new internal project plane rotates clockwise 0.2 degrees. All twelve saved separation lines matched the input WKT to within 0.00001 m in shared coordinates. The survey axes appear on the plan and report. All twelve DWGs reopened in AutoCAD. The exported leaders now clear architectural lines, including one previous crossing in 523 and two in 2925. We inspected both changed M-001 plots and the 15 changed report pages. The other ten plots and 33 report pages matched the previously inspected rasters. AutoCAD's duplicate PageMode metadata notice persists.

All four annual runs per building completed 8,760 hours, with matching zone areas and volumes and no enclosure fallback. The changes in simulated kWh reflect revised thermal faces. The three base runs still have 2, 4 and 8 coil flow-to-capacity warnings. The separate near-rating runs have none. In 1050 Z002, 3,109 of 3,285 awake hours meet the primary criteria at 0.1 m/s. At 0.2 m/s only 2,603 meet them, or 79.24% against the 80% project target. The BCF action remains open. All three empty field logs remain at review.

To reproduce in a new external directory, copy each original input pair into its own case directory and use the installed host paths. The local Revit, pyRevit runner and AutoCAD paths must refer to supported versions. The weather hash is fixed by the brief. Use a new output file for the final command. Native identifiers and file hashes can vary between issues.

~~~powershell
foreach ($name in 'case-1','case-2','case-3') {
    $case = Join-Path $fresh $name
    New-Item -ItemType Directory -Path $case -ErrorAction Stop | Out-Null
    Copy-Item "$trial/paired/$name/inputs/building.json","$trial/paired/$name/inputs/brief.json" -Destination $case
    bsa coordination issue-room-air "$case/building.json" "$case/brief.json" --weather "$trial/paired/climate.epw" --out "$case/issued" --revit $revit --runner $runner --autocad $autocad
    if ($LASTEXITCODE) { throw 'Issue failed' }
    bsa coordination check-split-measurements "$case/building.json" "$case/brief.json" "$case/issued" "$case/issued/field-template.json" --out "$case/field"
}
python benchmarks/low-speed/reissue.py $fresh "$fresh/audit.json"
python -m pytest tests/test_roomair_reopen.py tests/test_low_speed_results.py
~~~

## Installation and field sheets

The corrective commit `20af8a2878c4732acaf0278836333dfee300281f` passed a separate clean Windows rehearsal with one unmodified Setup.cmd invocation, empty application profiles and caches, and existing licensed hosts. Candidate SHA256 was `3ec9072784e91a4d4c07b2070b25634db816071a753ed48eb3704cef9e38d290` with 3,941 verified committed files. The 114-tool transport check passed. The eight-room installer example reopened with 47 schedule members and two AutoCAD sheets. Both plots were inspected. The wide sheet margins and existing zero-flow schedule entries remain. The example tests installation only. The job's Revit process exited.

The [field sheets](../../docs/workflow/SPLIT_MEASUREMENTS.md) were added after this rehearsal. Running the measurement command in a new directory against the above reissues produced 12, 9 and 17 pages respectively. Each sheet carries the source model and review hashes. All observations remain blank. These results have no blind-test credit.

The next candidate, `eacbe3d`, exited 1 during installation. Windows returned error 5 on the directory rename following EnergyPlus extraction. The precise holder of the lock is unknown. A controlled file handle reproduced three denials, followed by a successful move and byte check when released. The [fix](../../scripts/setup_energy.py) retries only Windows errors 5 and 32 with a finite delay, refuses an unexpected destination and retains all checksum checks. Re-extracting the failed run's archive into a new directory verified 7,957 files and returned EnergyPlus 25.2.0-cf7368216c. [Tests](../../tests/test_energy_setup.py) also cover a permanent lock, an unrelated error, interruption, subsequent modification and another installation appearing during a retry.

[The installation record](installation.json) retains all three attempts. The new candidate `ff88343a3b1f11726f4fc199c0d1c0bc67866c37` passed in a fresh directory with a single Setup.cmd run. The 3,943-file source ZIP has SHA256 `66689f23ec3efb32e41c9acd7bc22abb08265f346afcec78d41327b20d31aca3`. We compared all 76 files in the four design modules, Setup.cmd and the engine installer to the archive. The eight-room installation example reopened and the dedicated Revit exited. The two AutoCAD plot renders were identical to the inspected renders from the first rehearsal. The workstation retained the existing Autodesk applications.

Using only the original building and brief in each input folder, the installed `bsa_design_room_air` MCP reproduced the three automatic reissue plans byte for byte. It took 17.75, 16.41 and 114.77 seconds respectively. These are separate command times during the installation rehearsal. The three reissued RVTs, DWGs and reports above came from the corrective checkout. Only the installer example went through the native hosts in this last installation. The installed `bsa.exe` reproduced all three field reviews and PDF books from a newly extracted portable copy with no system Python on PATH.

### Verify the review package

Run `python benchmarks/low-speed/verify_package.py $extracted` from this checkout with pypdf available. Point `$extracted` at the directory containing `index.html`. The [verifier](verify_package.py) checks the pinned manifest, 101 file hashes and their links to the recorded reissue. It reads back the point positions, room and terminal references, window values and blank observations. Five isolated negative controls rejected an amended DWG, a rewritten manifest, a displaced point, an altered sound bound and a book from another building. The last three also failed direct field checks independently of the manifest. These checks do not re-run the hosts or grant release credit.

## Candidate sources for a future comparison

These are metadata checks only. No additional building was issued or scored. The office and community strata have no further independent sites under the frozen criteria. A future comparison would need its own prospective population, use-specific brief and independent eligibility checks. No source below is admitted on the basis of a filename.

| Source | Finding and decision |
| --- | --- |
| [RWTH DigitalHub](https://github.com/RWTH-E3D/DigitalHub/tree/36565d529b4dadeca625de2b793d7e16700171e9) | [The institute](https://publications.rwth-aachen.de/record/809124/) separates architecture from services. Reserve the architectural IFC only. Preserve the [MIT notice](https://github.com/RWTH-E3D/DigitalHub/blob/36565d529b4dadeca625de2b793d7e16700171e9/LICENSE). Confirm building provenance and survey coverage before admission. |
| [LivingBIM](https://zenodo.org/records/17934615) | Academic building, CC BY 4.0. The [published file list](https://zenodo.org/records/12764203/preview/L1_C106.zip?include_deleted=0) includes an IFC for an individual area. The v5 archive has the same published MD5 for that file collection. Full exterior context, linked floors and permission to use any separately supplied material remain to be checked. Never count individual rooms as distinct sites. |
| [BIM4EEB Finland](https://zenodo.org/records/6685810) | [Depositor metadata](https://api.datacite.org/dois/10.5281/zenodo.6685810) says apartment partitions are withheld. Exclude from occupied-room layout testing. |
| [West Riverside Hospital](https://huggingface.co/datasets/sylvainHellin/ifc-bench/blob/main/projects/west_riverside_hospital/model_card.md) | The public model card reports no IfcSpace objects. Exclude from direct space-based intake. |
| [SmartLivingEPC Tallinn](https://zenodo.org/records/15782433) | Already used for [IFC rejection testing](../../docs/REUSE_SURVEY.md). Prior use rules it out even if the source geometry is repaired. |
| [GNI](https://zenodo.org/records/19722012) | Student project provenance. A course design cannot be assumed to document an actual building. |
