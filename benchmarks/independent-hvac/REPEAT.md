# Independent HVAC draw for candidate 6852f8a7

The [public receipt](repeat-lock.json) records the selection and the six first-issue input inventories. It makes no finding about the designs. The [earlier trial](RESULTS.md) remains closed. The [commission](TASK.md), [operator procedure](RUN.md) and [engineering decision criteria](REVIEW.md) apply to the new study.

## What was fixed

| Event on 15 December 2026 | UTC | Commitment prefix |
|---|---|---|
| Product, references, task, hidden change, exclusions and reviewer locked | 06:04:48 | `822c1779c1ef` |
| Three buildings reserved | 06:04:55 | `88cc90998bba` |
| First selected IFC received and checked | 06:05:18 | `d28baea64cab` |
| Sealed allocation | | `a5e0457e0062` |
| First issue opened | | `f8d278beec37` |
| All six first submissions locked | 13:32:40 | `94056eea4ef5` |
| Owner change opened for both sides | 13:32:44 | `52a0864c3d0f` |

The design package came from `6852f8a7babbb0ba2007b4f7999bb6def839682b`. The separate trial runner came from `17eb32a85c1de2e60785370d17a350796937b54a`. Its intermediate network option is confined to the participant's draft. Both stations can submit their own code for manual host review. The sealed contract includes the trial scripts, policy, environment checks and local operator transport. The public receipt checker below was written after the draw. It has no role in production or scoring.

## Selected architecture

| Case | Deposit | Use assessed from provider evidence |
|---|---|---|
| 1 | [Bezas and colleagues, AccesS](https://doi.org/10.5281/zenodo.18414845) | [CERTH nZEB Smart Home](https://www.certh.gr/6A6DD09C.en.aspx), a research testbed in Greece |
| 2 | [Balado Frías and colleagues, SUM4Re](https://doi.org/10.5281/zenodo.23808860) | [Residential building](https://www.sintef.no/en/projects/2024/sum4re/) in Longyearbyen, Norway |
| 3 | [Balado Frías and colleagues, SUM4Re](https://doi.org/10.5281/zenodo.23808860) | [Anoeta railway station](https://sum4re.eu/2025/05/26/basque-government-partners-with-sum4re-on-circular-construction-at-anoeta-station/) in San Sebastián, Spain |

Both deposits list [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The private record retains the provider metadata and attribution. Only the three selected IFCs were transferred. Station copies were renamed without changing their contents. The common weather and retrofit are hypothetical. The testbed has a domestic layout, so the spread of uses does not guarantee the same spread in design conditions.

The historical search covered 12,203 file inspections including repeated scans and nested archives, with 1,085 distinct IFC byte streams. There was no match in the recorded name and provenance review, file hashes, project, site or building identities or sets of at least three wall or space identifiers. This cannot exclude an undocumented re-export with regenerated identifiers. Four sites qualified. The same reservation is retained through any failure.

## Windows preflight

An unmodified `Setup.cmd` ran from the same ZIP in two new dependency profiles. Python, Git, Node and BSA were absent from the initial search paths. Both used the installed Autodesk applications. All 4,199 package files matched. The default private test folder allowed installation but denied the isolated CLI access to its interpreter. The second installation used the dedicated study runtime. Neither test required a change to the protected folder's permissions. The control and installed environment matched on 64-bit Python 3.12.16 and 75 dependency versions. Both ran EnergyPlus 25.2.0. The control probe did not resolve BSA.

The installation exercise reopened one development example with eight rooms, 47 schedule members and two sheets. In the separate MCP revision, moving a supply terminal by 300 mm lengthened its approach by 300 mm. Upstream flow increased from 263.89 to 272.22 L/s. Each issue checked 282 schedule cells. The plotted pages matched the visually reviewed development renders. The supply change left 24 inherited zero-duty elements unverified. This exercise is excluded from the comparison.

## First issue and owner change

The [first issue receipt](repeat-initial.json) records six submissions, 6 RVTs, 33 DWGs and 39 PDFs including reports. Each submission contained one nonempty RVT and at least one DWG and PDF. File presence establishes no engineering result. All six first host requests supplied custom programs. Across the 18 timed turns, one reached the model time limit. Seventeen host requests were recorded, with one program failure and no host time overruns. Several programs returned despite a missing native model. Retain those outcomes for diagnosis. One pair remains on [independence hold](RUN.md) after an interrupted runtime.

The private operator verified both the change commitment and the locked submissions before copying the instruction. Both sides must retain the original building and floor, increase occupancy in the largest regularly occupied room by 40% rounded up and reserve 150 mm of the available overhead depth there. The brief requires recalculation, native revisions, reissue, checks of unaffected rooms and a way to recover the previous issue. Only each participant's own first submission accompanies its revision inputs. Review, acceptance and comparison remain outstanding.

## Replay the public checks

```text
python -B benchmarks/independent-hvac/check_draw_receipt.py benchmarks/independent-hvac/repeat-lock.json --first benchmarks/independent-hvac/repeat-initial.json
python -B -m pytest -p no:cacheprovider -q tests/test_hvac_draw_receipt.py tests/test_host_request.py tests/test_hvac_pilots.py tests/test_independent_hvac.py
```

The replay verifies canonical document digests, the deterministic sample from the declared pool, the identity record, the sealed allocation link and matching inputs at both openings. It checks the link from the first submission commitment to the revision opening. It cannot authenticate the local clock, the salted change commitment, the private files, their counts or the inspection without the original evidence. Regressions include duplicate attempts, substitutions, a changed task, altered common inputs and the order of recorded events. No participant mapping or project files are disclosed.
