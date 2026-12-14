# Full floor trial decision

**Do not release candidate `1b6d0f4`.** Neither BSA nor stock Codex passed both issues on any of the three buildings. There were no eligible pairs. The paired engineering advantage is undefined. The overall score of zero follows from the rule for invalid pairs. It provides no evidence of a tie.

The [locked draw](DRAW.md), [procedure](RUN.md), [commission](TASK.md), [first issue](initial-lock.json) and [review rules](REVIEW.md) preceded the result. The owner change raised the occupancy of the largest regularly occupied room by 50%, rounded up, and reserved 100 mm of its overhead service space. Each entry received only its own first submission with the original inputs and common change.

## Delivery

The [aggregate receipt](delivery-totals.json) counts nonempty files in the sealed submissions. Time includes unsuccessful production and host attempts. It excludes operator access delays and independent review.

| Party | Issue | Accepted | RVT | DWG | PDF | Total minutes |
|---|---|---:|---:|---:|---:|---:|
| BSA | Initial | 0/3 | 0 | 20 | 28 | 242.1 |
| Stock | Initial | 0/3 | 1 | 21 | 24 | 257.9 |
| BSA | Change | 0/3 | 3 | 29 | 32 | 178.6 |
| Stock | Change | 0/3 | 3 | 24 | 27 | 187.0 |

All 94 submitted DWGs underwent AutoCAD reopen. Visual inspection included the plots and performance reports. Six change deliveries included an RVT, compared with just one first submission. Five of the seven submitted models exposed a warning-enumeration error in the frozen Revit reader. We retained those failures and inspected byte-identical copies with a corrected reader for diagnosis. No draft model received delivery credit. All dedicated Revit sessions exited.

## What failed

| Reopened change issues | BSA | Stock |
|---|---:|---:|
| Physical ports | 11,358 | 10,636 |
| Unconnected ports | 1,698 | 522 |
| Air terminal ports | 515 | 462 |
| Terminals reporting zero native flow | 456 | 372 |
| Unconnected terminal ports | 59 | 0 |
| Revit warnings | 262 | 110 |

On this sample, BSA had more open ports and more zero-flow terminals after the change. The systems and scope differed. A connected port did not establish a working supply path, and a positive flow readback did not establish a connected duct. A fitting repair closed six broken bends in one stock design while every terminal still reported zero. Another issue had positive gravity falls but unresolved receiving directions. Pressure losses for compact fittings remained conditional.

Independent hourly replay checked the energy ledgers, both comfort speeds and occupied unmet hours. Fan limitations, treatment of radiant surfaces and differences in room interpretation affected the results. No pair met the preconditions for a claim of lower electricity, better comfort or quieter operation. No site airflow measurements were supplied.

## Audit limits

The reviewer locked engineering findings for each round before completing the provenance check. The full review seal covers 12 issues and 198 gate decisions. The audit checked 36 production turns, 2,186 recorded commands and 571 Python file records including repeated files. It found use of installed BSA engineering modules on the augmented side and no observed shared production code between the parties. Both sides wrote their own native authoring scripts. Five host requests were refused, seven executions failed, 23 returned success and one turn requested no host execution. No budget overrun was recorded.

Execution probes denied access to the private archive and retired stations. The Windows sandbox allowed reads elsewhere. The provenance audit covers logged commands, script imports and available output evidence. It cannot account for every OS read. Operator supervision required examining source, paths and logs that could suggest party identity. Visual review used anonymous issue labels, with formal reveal after locking all decisions. Full reviewer blinding cannot be claimed. Host interventions included read-only window identification and closing dedicated stalled processes. No design fixes were supplied to either participant.

## Subsequent diagnosis of initial BSA submissions

The three initial production attempts all encountered a reachable AutoCAD save without a verified active drawing path. The operator denied those requests. Later attempts exposed separate failures. One fitting transaction failed and the retry encountered an import error. Another host process exited successfully but a downstream reader encountered an incomplete JSON receipt. A third project hit a buffer error followed by path and manifest inconsistencies. Draft files do not count toward first delivery. Both contestants had built project-specific native scripts.

These cases are retired from sampling. [Connection replays](../../docs/workflow/HVAC_JOINTS.md) use development copies only. They do not change any decision above or demonstrate first delivery from architecture.

## Reproduce the aggregate

Use the private study root and the pinned digest values from the receipt. Only aggregate statistics, source provenance, hashes and general failure descriptions are published. Keep project files and detailed reviews local.

```powershell
$p = "benchmarks/independent-hvac"
$receipt = Get-Content "$p/delivery-totals.json" -Raw | ConvertFrom-Json
python -B "$p/quality.py" $StudyRoot $receipt.draw $receipt.review
python -B "$p/delivery_totals.py" $StudyRoot $receipt.draw $receipt.review
python -B -m pytest -p no:cacheprovider -q tests/test_independent_hvac.py tests/test_reopen_hvac.py
```

The [aggregate reader](delivery_totals.py) rechecks the sealed submissions, review tree and capture hashes. It does not alter the frozen scoring code. Retain the three sites as seen projects. Future design work must demonstrate clean first delivery, physical and directional flow reconciliation, verified changes, and a new independent comparison before release.
