# Inspect a project intake

`bsa project-start` stages copies of the original documents and records their
identities in `intake.json`. The host chooses the workspace and assigns document
roles. Treat a mandatory rubric as a supplement. Use references for context only.

| File or status | What to check |
| --- | --- |
| `sources` in `intake.json` | Compare the original and staged file hashes. A changed document invalidates the intake. |
| `plan.json` | Retain passages from every document, including reference material. |
| `source-roles.json` and `role-plan.json` | When references are present, verify their classification and use the returned `effective_plan`. |
| `needs_source_review` | Inspect extraction errors and original pages. Failed extraction can leave no plan. Hold interpretation until the source issues are resolved. |
| `needs_interpretation` | Check every requirement and open question. The [requirements inventory](REQUIREMENTS_MODULE.md) verifies coverage only. |
| `work-review.json` | Use for [work-plan review](WORK_PLAN_HANDOFF.md). An engineering handoff needs its own template. |

## Evidence

One two-document intake kept 14 required passages and 76 passages of context.
The [role record](../evidence/project-start-reference-roles.json) preserves the
original draft. [Page inspection](../evidence/project-start-source-review.json)
identified performance and fitting graphics that still needed transcription.
The [interpretation](../evidence/project-start-interpretation.json) retained
ten work packages. The later [engineering bindings](../evidence/project-start-engineering-binding.json)
used explicit source files and left manual tasks open.
