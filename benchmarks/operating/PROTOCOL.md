# Window exposure and part-load distribution

This is a prospective trial following the [three ties](../exposure/RESULTS.md). Use the [same independent operator, masking and time limits](../split-system/PROTOCOL.md). Freeze [both input specifications](task.txt), [equipment and scenarios](brief.json), [sample frame](operating_cases.py), [independent calculation](judge.py), native and visual checks, installer, four spatial integrations and all design code in one clean commit before drawing. Use that exact revision in all commands. Do not repair submissions or replace cases. Retain earlier trials and adverse outcomes.

## Source population

The [Swiss Dwellings v3](https://zenodo.org/records/7788422) archive by Matthias Standfest et al., Archilyse AG, CC BY 4.0, provides the normalized architectural survey. Keep the original digest, attribution, site partition and all surveyed windows. Exclude 19 past sites, including the three from the exposure trial. Only geometric and source-label screening is allowed before selection. Do not evaluate design feasibility, loads, comfort or score for sampling.

| Source typology | Selected scope | Eligible buildings |
| --- | --- | ---: |
| One residential apartment ID, one unit ID, one residential level, no commercial unit | One level with two or three rooms | 4 |
| Commercial and residential | Four consecutive levels with both uses represented, eight rooms | 1 |
| Multi-unit residential, no commercial unit, at least eight residential levels and 16 apartments and units | Four consecutive levels, eight or sixteen rooms | 6 |

These are three building configurations across two uses. The survey does not establish detached ownership, actual occupancy or as-built services. Only the commercial and residential case has a unique eligible building. No generalization to other uses, climates or complete buildings is warranted.

The sampler checks the original apartment and unit IDs, limits tower source size to 200 through 2,000 records, and applies the fixed [geometry filters](operating_cases.py) before any design. Require exterior windows, at least five facade options, two to four eligible rooms per active floor and valid partitions. Prefer the largest eligible adjacent group and then the lowest. Within each stratum take the first unused site ordered by SHA256 of revision/site/building. Keep the architectural record for unserved rooms. Use the same weather and project assumptions, independent of the address.

## Engineering comparison

Both arms receive exactly the model and the brief with identical terminal, fan and equipment data. Use a fresh Windows install from git archive and a separate stock interpreter with matching numerical package versions. Use the same ephemeral Codex model and effort with 1,500 seconds per submission. The common downstream operator cannot change either layout. This compares engineering decisions, with identical authoring and simulation for both arms.

Retain the [exposure](../exposure/PROTOCOL.md) geometry, simultaneous acoustic sum, critical clearance, trim, line length, drain, H-tap and annual checks. Extend the acoustic limit to the complete survey window volumes. Sum the largest incident energy from each outdoor unit independently at each window, including storey height and window orientation. This is a conservative bound. Also report centre levels and the common point closest to the loudest contributor on each window. The bound and design flows are predictions. No measured field acceptance is available.

Use the exact [project objective](task.txt). Each room has 15 points for design reach, 20 for reach with the loaded filter, 15 for the shortest catalogue throw across the cooling taps, 15 for loaded throw relative to the farthest vertex and 15 for short service runs. Use the least favourable result for each reach across the three installation positions. Add up to 20 points per building for headroom below the upper sound limit. No timing or formatting credit. Report low-flow advisories even when the design operating point passes.

Use the [gate](../split-system/verify_evidence.py) with the same strict conditions as the exposure trial. Require the clean installer and all three BSA issues to pass. Require at least two fully accepted pairs, two strict BSA engineering wins at two decimal places, a higher mean on accepted pairs and a higher overall mean. An absent, failed or unreviewed control cannot earn a win. Freeze before selecting. Review every anonymous plot and performance page and lock the ratings before revealing. The release decision is limited to this scope.

Use the commands from the [split protocol](../split-system/PROTOCOL.md) with `--study operating`. After reveal, run `python benchmarks/exposure/collect.py $trial $record` and `python benchmarks/split-system/verify_evidence.py --evidence $record --paired $dir` from the frozen checkout. Retain raw models, A/B assignments, run logs and review files outside the source distribution.
