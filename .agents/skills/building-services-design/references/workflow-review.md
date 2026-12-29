# Workflow execution and delivery review

## Execute a reviewed plan

Use docs/workflow/WORKFLOWS.md and the `bsa.workflow` module to execute the source-linked plan. Supply engine paths explicitly through CLI arguments, never executable commands from a requirement document. Tasks may use only registered adapters. Review workflow.json for every task's narrow execution scope and pending requirement acceptance. Aggregate tool success is not full design approval. Missing engines remain pending rather than being simulated by fabricated results.

For one invocation of an already reviewed plan, use `python -m bsa.cli workflow <plan.json> --out runs/<new-run>` with explicit engine flags as needed. This reuses the existing executor and source-bound dependency diagnosis, saving `workflow.json`, `index.html` and `diagnosis.json`. Read the diagnosis before recovery. It does not interpret a raw brief, auto-repair tasks or replace delivery review. Retain missing-engine/manual-review exit 2 and design acceptance false.

## Inspect failed or pending work

When execution leaves failed or pending tasks, run `python -m bsa.workflow_status <plan.json> <run-directory>` before planning recovery. It verifies source/run correspondence and artifact integrity, maps requirements to evidence, and traces declared dependencies to upstream action tasks. Inspect each root task's recorded scope and actual evidence. The dependency graph does not diagnose an engineering cause. Fix the source, adapter or missing runtime as supported by that evidence, then execute into a new run directory while preserving failed attempts. An exit code of 2 with valid JSON means execution remains unresolved. An error without JSON means the evidence could not be validated. Do not treat the command as a resume operation or edit recorded statuses to clear blockers. Passing tasks still need complete requirement review.

Use diagnosis.json `actions` as a source-bound, deduplicated recovery queue. Each root includes its recorded scope, evidence, input blockers, affected tasks and full affected requirement records. Resolve actual source/runtime/adapter issues, then execute a new run. This queue does not infer engineering causes, select repairs, resume tasks or approve requirements. Keep independent manual-review roots visible. Add --review <new-file-outside-run.json> to the unified workflow command to prepare the pending full-requirement review in the same invocation.

Use workflow_status recovery_schedule for conditional cross-discipline recovery
waves (docs/workflow/RECOVERY_SCHEDULE.md). Only ready_tasks are current inspection/action
roots. Later waves require fresh execution and diagnosis. Preserve the separate
engineering_actions queue even when execution passes or the schedule is empty.
The schedule does not authorise parameter changes or manual acceptance.

## Read and review artifacts

Inspect saved results with bsa_artifact_index and bsa_read_artifact per
docs/workflow/MCP_ARTIFACTS.md. Bind reads to the returned workflow hash and exact recorded
path. Interpret actual calculations/model content and preserve pending reviews.
Byte integrity does not establish native geometry or engineering acceptance.

For recorded PDF output, use bsa_render_artifact_page after bsa_artifact_index
per docs/workflow/MCP_ARTIFACTS.md. Actually inspect every required page, retain
workflow/PDF/image hashes and separate scoped observations. A rendered image
does not establish native reopening, print scale or full design acceptance.

For MCP delivery review, use bsa_delivery_template and bsa_assess_delivery per
docs/workflow/MCP_DELIVERY.md. Read the artifact index requirement/evidence matrix and
actual saved artifacts first. Save explicit observations in a fresh review. Unexamined obligations stay pending. Never treat one Boolean flag or a reviewer
assertion as whole-requirement engineering approval.

Record delivery reviews separately using docs/workflow/DELIVERY_REVIEW.md and `bsa.delivery`. Pin the exact source plan/run report, preserve every requirement and attach actual artifact/image hashes. The host agent may record observations after inspecting evidence. Absent data remains pending. A complete review record is not automatic proof of semantic engineering completeness or professional acceptance.

After a fresh HVAC execution, use docs/workflow/COURSEWORK_SCOPE.md to review the actual
preliminary load and per-terminal turndown independently. Record examined
subrequirements in a separate source-bound delivery review, identifying the host
AI reviewer and assumptions. Preserve every original quote and other obligations. Do not leave verified arithmetic perpetually pending merely because ADPI or
installation requires different evidence. A scoped manual review never rewrites
workflow execution or clears downstream prerequisites.

## Separate requested outputs from research

For real briefs, keep mandatory coursework outputs separate from optional research
and the full reusable-agent capability backlog. Preserve every original requirement
and additional user-selected jurisdiction checks. A preliminary single-line task
does not implicitly require complete 3D installation authoring. It still needs its
actual source, calculation,ADPI,diagram and scoped regulatory evidence.
