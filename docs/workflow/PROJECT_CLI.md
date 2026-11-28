# Shared project command entry

## Check and review saved results through the installed entry

```powershell
bsa workflow-verify runs/my-project/workflow
bsa workflow-status runs/my-project/engineering-plan.json runs/my-project/workflow
bsa delivery template runs/my-project/engineering-plan.json runs/my-project/workflow --out runs/my-project/review.json
# Inspect actual source requirements and artifacts before recording observations.
bsa delivery audit runs/my-project/engineering-plan.json runs/my-project/workflow --review runs/my-project/review.json --out runs/my-project/audit
```

Use the actual interpreted plan and workflow directory returned by execution;
the paths above illustrate their roles. A handoff execution stores its workflow
inside the handoff output. Reviews and audits require fresh paths outside the
workflow directory in the host-selected workspace. These commands reuse the
existing validators and never rerun calculations or native CAD.

`workflow-verify` exits0 for intact evidence, even when manual tasks remain
pending. `workflow-status` exits0 only when all execution tasks pass; exit2
also covers intact but incomplete execution. Delivery template exits0 for
successful pending-template creation, not acceptance. Audit exits2 for pending
or failed review and0 for complete scoped review records. JSON always preserves
`design_accepted: false`. Malformed records fail without a Python traceback.
The original workflow and task statuses are unchanged by these commands.

An actual installed-entry run retained five source requirements, executed four
independent synthetic disciplines and left the final manual task pending.
All26workflow files were preserved through inspection/review. Forty related
tests passed, including artifact drift, malformed records, output exclusion
and overwrite rejection. Method changes correctly invalidate old evidence;
the final actual execution used fresh paths rather than editing old receipts.
See [execution receipt](../evidence/review-cli.json) and
[review semantics](DELIVERY_REVIEW.md). This is a host-authored public example,
not automatic semantic interpretation or a physically integrated installation.

Electrical `run`, workflow intake/execution and delivery review outputs enforce
the shared host workspace selection. An unselected `--review` is rejected before
project execution. Known read-only history remains excluded even under a broad
parent workspace. See [isolation checks](PROJECT_WORKSPACE.md).

The installed entry also offers `bsa doctor --extra drawing --extra mcp` and
`bsa drawing run/inspect`. These reuse the existing dependency declarations and
MCP drawing dispatch. See [current installation and execution](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/AGENT_USABILITY.md)
and the root README for runnable commands. Missing native drawing prerequisites
reject before output creation. Doctor is a direct-dependency/path check only.
Optional `--mcp-config PATH` also checks explicitly saved BSA command/cwd/runtime
paths without executing them; see [profile checks](../platform/CODEX_LOCAL_SETUP.md).

The installed `bsa` command now exposes the existing source intake and reviewed
engineering handoff alongside the original electrical and workflow commands.
No new interpretation service, numerical engine or external dependency is added.

```powershell
bsa project-start path/to/brief.pdf --supplement path/to/rubric.md --reference path/to/guide.pdf --out runs/new-project
bsa handoff-template runs/new-project/plan.json --out runs/new-project/interpretation.json
# The host AI inspects the original pages, extraction issues and resulting plan,
# then writes the explicit engineering-handoff review described below.
bsa handoff runs/new-project/plan.json runs/new-project/interpretation.json --target runs/new-project/engineering-plan.json --out runs/new-engineering-run
bsa handoff-verify runs/new-engineering-run
```

Use the `effective_plan` returned by intake (possibly `role-plan.json`) rather
than assuming `plan.json`. See [engineering interpretation](ENGINEERING_HANDOFF.md)
for the exact review contract. The intake work-review template belongs to the
older work-plan review interface; it is not an engineering-handoff review.
Use `handoff-template` to create the exact engineering review format. It pins the
validated source plan and includes every original requirement binding and generic
interpretation-note ID. Task lists, acceptance criteria and notes are deliberately
empty; unchanged templates cannot execute. Inspect the original quotes in the
source plan and its documents before filling them. Ordinary input gaps remain in
the original plan and are retained by handoff; the empty extra-gap list does not
clear them. Output must be a fresh sibling of the source plan. Existing engineering
plans cannot be replaced through this interpretation route.
The template/source-preservation controls and a fresh four-domain replay are
recorded in [template evidence](../evidence/handoff-template.json); nineteen related
tests pass. This does not add autonomous semantic interpretation.
Interpretation remains a host AI task requiring complete source inspection and
explicit input/acceptance bindings. These commands do not infer a design from
keywords or fill missing survey/product/regulatory facts.

For an external project, select `BSA_PROJECT_ROOT` in the host environment first;
keep sources, configurations and generated work there. Existing source/path
guards apply. Fresh plans and output folders are required. Original commands
remain available, including `bsa workflow` for an already interpreted plan.

`handoff` accepts host runtime paths for `--energyplus`, `--autocad`,
`--radiance-bin`, `--ifcmcp-python`, `--three-phase-python`, `--graphviz`,
`--pdf2plot-python` and `--honeybee-python`. It also forwards existing
`--module-provider TASK=PROVIDER` and `--disable-module-provider PROVIDER`
selections through existing validators. A document cannot choose executables.
Unsupported provider bindings and missing runtime checks remain adapter errors.

Both `bsa workflow` and `bsa handoff` also accept `--moosas-upstream` and
`--moosas-deps` as explicit trusted host directories. They forward these to the
existing isolated adapter; briefs/plans do not choose import paths. For example:

```powershell
bsa workflow examples/modular-plan.json --out runs/new-moosas-workflow --module-provider spaces=moosas.box-space-exchange --moosas-upstream tools/moosas-review --moosas-deps tools/moosas-exchange-deps
```

The same unchanged public source plan was actually executed with both native
IFC and MOOSAS providers through this entry. The three-space payloads and the
derived thermal project match exactly. Disabled and unconfigured MOOSAS controls
retain unavailable exchange and do not create thermal inputs. Annual analysis was
also attempted with installed EnergyPlus on both paths; host Application Control
blocks OpenStudio import before simulation, with explicit retained failure logs.
No annual result or security-policy change is claimed. Twenty related tests pass.
See [replacement evidence](../evidence/shared-cli-moosas.json). This remains a
synthetic box-space case, not complete MEP or simulation acceptance.

Intake and handoff return exit 2 while interpretation or engineering acceptance
is pending. Inspect JSON `status`, `stages` and `stage_errors`; code 2 does not
necessarily indicate a process crash. `handoff-verify` returns 0 only for intact
correspondence, and still reports `design_accepted=false`. It is not a design
approval or semantic completeness test.

Executed public synthetic trial: electrical, air, water and IFC tasks pass while
manual review remains pending; all five original requirements survive and the
independent handoff reconstruction passes. A disabled source-inventory trial
stops before workflow execution and produces no workflow directory. Seventeen
related CLI/intake/handoff/workflow tests pass. See
[aggregate evidence](../evidence/project-cli.json). This is unified access to scoped
existing tools; full integrated design, native delivery and arbitrary brief
interpretation remain unfinished. Existing upstream attribution is unchanged.

## AutoCAD source and drawing commands

The shared command now exposes the existing pinned upstream-backed adapters:

```powershell
$env:BSA_PROJECT_ROOT='C:/ABSOLUTE/COURSEWORK'
bsa autocad-source run --source C:/ABSOLUTE/COURSEWORK/source.dwg --out C:/ABSOLUTE/COURSEWORK/fresh-intake --autocad "C:/Program Files/Autodesk/AutoCAD 2027/accoreconsole.exe"
bsa autocad-source verify C:/ABSOLUTE/COURSEWORK/fresh-intake
bsa autocad-sheet run --source C:/ABSOLUTE/COURSEWORK/source.dxf --project C:/ABSOLUTE/COURSEWORK/ducts.json --binding C:/ABSOLUTE/COURSEWORK/binding.json --out C:/ABSOLUTE/COURSEWORK/fresh-sheet
bsa autocad-sheet verify C:/ABSOLUTE/COURSEWORK/fresh-sheet
```

Optional sheet flags are --allocation-project, --original-plan, and the paired
--native-settings/--autocad. All are host arguments; document content cannot
select workspaces or runtimes. Source bindings must already be reviewed.
Setup and exact dependency/upstream pins remain in ../cad/AUTOCAD_SOURCE_PROVIDER.md
and ../cad/AUTOCAD_SCHEDULE_PROVIDER.md. Success returns 0 for scoped execution or
integrity, failed design limits return 2 before writing, and invalid inputs or
changed evidence exit 2. No invocation means whole-design acceptance.

Actual installed Windows entry runs the backend and verifier on a synthetic
fixture. A fresh real 47-section coursework run also writes/recalculates through
the installed command and independently verifies. This new CLI trial did not
request native output; the preceding native/visual replay retains its own evidence.
An initial shell invocation produced an argument-parsing error; direct repeated
installed-entry calls and captured subprocess execution succeeded. The cause is
unestablished, no launcher fix is claimed, and actual installed-entry coverage is
retained. See ../evidence/autocad-shared-entry.json.
