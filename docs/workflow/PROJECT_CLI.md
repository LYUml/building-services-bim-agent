# Project commands

Select an existing project directory with `BSA_PROJECT_ROOT` before starting an external project.
Keep the inputs, plan and fresh output folders inside that [workspace](PROJECT_WORKSPACE.md).
The commands below use paths relative to a development checkout.

## Read the brief

```powershell
bsa project-start path/to/brief.pdf --supplement path/to/rubric.md --reference path/to/guide.pdf --out runs/new-project
```

Use `--supplement` for extra requirements and `--reference` for context.
[Check the intake](PROJECT_START.md) and resolve any source review issues before continuing.

## Prepare the engineering handoff

Resolve the returned path relative to the intake folder. Create a fresh template next to the plan.

```powershell
$intake = Get-Content runs/new-project/intake.json -Raw | ConvertFrom-Json
$plan = Join-Path runs/new-project $intake.effective_plan
bsa handoff-template $plan --out runs/new-project/interpretation.json
```

Inspect the original pages. Bind each requirement to the tasks, inputs and
acceptance criteria in the [engineering review](ENGINEERING_HANDOFF.md).
Preserve unresolved inputs. An empty template cannot execute.

```powershell
bsa handoff $plan runs/new-project/interpretation.json --target runs/new-project/engineering-plan.json --out runs/new-engineering-run
bsa handoff-verify runs/new-engineering-run
```

Read `status`, `stages` and `stage_errors`. Intake and handoff can return 2 while
interpretation or review is pending. Successful verification checks correspondence
with the source plan. It leaves engineering acceptance open.

### Host settings

`handoff` accepts host runtime paths for `--energyplus`, `--autocad`,
`--radiance-bin`, `--ifcmcp-python`, `--three-phase-python`, `--graphviz`,
`--pdf2plot-python` and `--honeybee-python`. It also forwards existing
`--module-provider TASK=PROVIDER` and `--disable-module-provider PROVIDER`
selections through existing validators. A document cannot choose executables.
Unsupported provider bindings and missing runtime checks remain adapter errors.

Both `bsa workflow` and `bsa handoff` also accept `--moosas-upstream` and
`--moosas-deps` as explicit trusted host directories. They forward these to the
existing isolated adapter. The host controls both import paths.

```powershell
bsa workflow examples/modular-plan.json --out runs/new-moosas-workflow --module-provider spaces=moosas.box-space-exchange --moosas-upstream tools/moosas-review --moosas-deps tools/moosas-exchange-deps
```

In the [provider comparison](../evidence/shared-cli-moosas.json), native IFC
and MOOSAS produced matching space and thermal inputs. Host policy blocked
OpenStudio before annual simulation.

## Check saved results

```powershell
bsa workflow-verify runs/my-project/workflow
bsa workflow-status runs/my-project/engineering-plan.json runs/my-project/workflow
bsa delivery template runs/my-project/engineering-plan.json runs/my-project/workflow --out runs/my-project/review.json
# Inspect actual source requirements and artifacts before recording observations.
bsa delivery audit runs/my-project/engineering-plan.json runs/my-project/workflow --review runs/my-project/review.json --out runs/my-project/audit
```

Use the plan and workflow directory returned by execution.
A handoff stores its workflow inside the handoff output. Use new paths for
reviews and audits outside the workflow directory, within the selected workspace.
These checks leave the original results unchanged.

| Command | What success means |
| --- | --- |
| `workflow-verify` | The evidence is intact. Manual work may remain. |
| `workflow-status` | All execution tasks passed. Exit code 2 can indicate incomplete work. |
| `delivery template` | BSA created a review template with pending items. |
| `delivery audit` | Review records are complete for the requested scope. Pending or failed reviews return 2. |

The JSON retains `design_accepted: false`. See [delivery review](DELIVERY_REVIEW.md) for the inspection criteria.

## AutoCAD source and drawing commands

```powershell
$env:BSA_PROJECT_ROOT='C:/ABSOLUTE/COURSEWORK'
bsa autocad-source run --source C:/ABSOLUTE/COURSEWORK/source.dwg --out C:/ABSOLUTE/COURSEWORK/fresh-intake --autocad "C:/Program Files/Autodesk/AutoCAD 2027/accoreconsole.exe"
bsa autocad-source verify C:/ABSOLUTE/COURSEWORK/fresh-intake
bsa autocad-sheet run --source C:/ABSOLUTE/COURSEWORK/source.dxf --project C:/ABSOLUTE/COURSEWORK/ducts.json --binding C:/ABSOLUTE/COURSEWORK/binding.json --out C:/ABSOLUTE/COURSEWORK/fresh-sheet
bsa autocad-sheet verify C:/ABSOLUTE/COURSEWORK/fresh-sheet
```

Optional sheet flags are --allocation-project, --original-plan, and the paired
--native-settings/--autocad. Document content cannot
select workspaces or runtimes. Source bindings must already be reviewed.
Setup and exact dependency/upstream pins remain in [source intake](../cad/AUTOCAD_SOURCE_PROVIDER.md)
and [schedule binding](../cad/AUTOCAD_SCHEDULE_PROVIDER.md). Success returns 0 for scoped execution or
integrity, failed design limits return 2 before writing, and invalid inputs or
changed evidence exit 2. No invocation means whole-design acceptance.

## Verification records

- The [template check](../evidence/handoff-template.json) covers source preservation.
- The [project handoff](../evidence/project-cli.json) and [CLI review](../evidence/review-cli.json) retained manual tasks. The [AutoCAD command trial](../evidence/autocad-shared-entry.json) covered the installed entry without a native plot.
