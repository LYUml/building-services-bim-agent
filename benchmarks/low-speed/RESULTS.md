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
