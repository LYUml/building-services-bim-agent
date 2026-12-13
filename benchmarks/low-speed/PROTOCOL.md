# Perimeter retrofit under reduced fan pressure

This prospective comparison follows the [operating trial](../operating/RESULTS.md) and [separate L curve study](../../docs/workflow/LOW_FAN.md). All prior outcomes stand. Freeze this protocol, [both arms' assignment](task.txt), [project criteria](brief.json), [sampling code](low_cases.py), [independent judge](judge.py), solver, four existing spatial checks, installed tools, simulation, physical and visual acceptance in one clean commit. Do not select cases until the revision is fixed. Keep all failures and do not substitute sites or change a submitted choice.

## Population

Use [Swiss Dwellings v3](https://zenodo.org/records/7788422), Matthias Standfest et al., Archilyse AG, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Derive metric survey polygons, room identities and proposed services. Retain the original digest and attribution. Exclude the development partition and 22 sites from previous work. The eligibility census uses source labels, geometry, windows and the original geometric pier screen without a mechanical calculation. The fine survey follows sampling. Within each stratum select the first independent site by the SHA256 of revision/site/building.

| Source configuration | Selected perimeter scope | Eligible buildings |
| --- | --- | ---: |
| Public office space in a residential building without commercial units | One level including a public office, two rooms | 1 |
| Commercial community room in a residential building | One level including a community room, four rooms | 1 |
| Multi-unit housing without commercial, office or community rooms | Four consecutive levels, eight or sixteen rooms | 5 |

The first two strata each have one eligible building. Their identities are determined by the criteria. All three types have a residential component. Site addresses, occupancy, local utilities, structural support, glazing performance and as-built services are unconfirmed. The task covers the named rooms and all window receptors only. Use common study weather and assumed design conditions for comparison. Do not infer performance across unrelated uses or climates.

## Task, quality and delivery

Each side receives identical survey and brief bytes, including the approved station options and product tables. Use 50 mm stations and 5 degree service axis increments within 30 degrees of normal. Both arms may choose any listed option. The judge independently recovers the wall location, orientation and space for service access from source geometry. Retain the [previous objective](../operating/PROTOCOL.md), project constraints and 5 mm indoor adjustment with signed 20 mm tolerance. The 15 reduced-flow points now use the least visible fraction across the rated speeds and two L network conditions at all three set-outs. Require valid L intersections with the H trim fixed. No extrapolation. The design setting remains H. Keep the whole-window bound across all levels and the original weights on reach, loss of coverage under filter loading, throw, service length and sound.

Use the [paired execution procedure](../split-system/PROTOCOL.md) with `--study low-speed`. Run Setup.cmd once in an empty profile and dependency cache on Windows with licensed Autodesk hosts. Run six independent, ephemeral Codex sessions with equal 1,500 second limits, model, effort, numerical libraries, no web and no score for speed. The augmented arm has the installed BSA designer. The stock Python has no BSA. The common downstream operator receives the submitted decisions, authors and reopens each native model, simulates and plots. This compares placement decisions under the same host tooling. It does not compare two independent CAD automation stacks.

Use the [independent native verifier](../split-system/verify.py), including the L pressure and DWG checks and the hourly wind cross-check. Review every anonymized plot and performance page and lock observations before accessing the arm mapping or session logs. Retain unmatched attempts. The wind, unverified reduced-speed controls, CFD, actual airflow, site sound, seasonal capacity corrections and downstream services receive no points. Report them separately from acceptance of the modelled H case.

Keep the [existing gate](../split-system/verify_evidence.py). Require the clean installer and three accepted BSA issues with zero session exit codes, at least two accepted pairs and at least two BSA wins rounded to two decimal places, a higher mean over accepted pairs and a higher mean overall. An invalid control cannot supply a win. Compare the magnitudes as well as the decision. A candidate remains on hold if the gate fails. After visual lock and reveal, run `python benchmarks/exposure/collect.py $trial $record` and `python benchmarks/split-system/verify_evidence.py --evidence $record --paired $dir`. Preserve the source package, native files, individual timers and logs outside the repository.
