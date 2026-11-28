# Separate tool source from project data

Common workflow module request discovery,and the MOOSAS surface/direct-IFC
recognition worker/providers now support the explicit host workspace. Upstream
checkout/dependency locations remain repository-local trusted runtime arguments.
The worker pins workspace.py;source/output separation and unselected-sibling
guards remain. Twenty-three related tests pass. A separate actual temporary
external-project trial with pinned official BEC source bytes verifies recognition,
selected LPD checks,disabled gates and rejection after removing host selection.
Its temporary files were removed after checks;only aggregate evidence remains in
../evidence/external-moosas-recognition-workflow.json. No coursework was used in that
trial,and other adapters' remaining repository-only restrictions still apply.

General agent source,skills and software tests live in this repository.
Actual coursework inputs,runs and deliverables live in the user-selected
project directory. Existing historical repository runs remain preserved.

For the supported intake/common-module/HVAC project calculation path,set an explicit
host workspace before invoking the installed agent from the project directory:

```powershell
$env:BSA_PROJECT_ROOT = 'C:/Projects/MyCoursework'
& 'C:/Tools/building-services-agent/.venv/Scripts/python.exe' -m bsa.project_start ./brief.pdf --out ./agent-work/project
```

The host root must be an existing absolute directory,not a volume root.
Documents cannot set this environment option. Source code and method pins remain
in the tool repository;project data pins may also point inside the selected
workspace. Unselected external siblings reject in the common module runner.
Verification of external module results requires the same explicit host root.
Unconfigured operation retains the earlier repository-local default.

This currently supports project_start,workflow_draft,work_plan_review,the common
module runner and requirements bindings used by the existing HVAC project calculation
workflow. Other domain adapters with their own repository-only guards have not
all been migrated;do not claim universal external-workspace support or silently
fall back to generating private coursework inside the tool repository.

The actual coursework project was copied into its own directory with32source
files hash-checked. Original coursework files and historical tool-repository
runs remain unchanged. New requirements inventory and engineering workflow
execute with the coursework directory as cwd and output location. Four stages
pass;remaining engineering/native tasks are pending. Independent Decimal audit
also checks80terminal minimum flows against the supplied40%factor. This accepts
only the conditional arithmetic,not room loads,geometry,throw,ADPI or installation.
Private project sources/results remain outside commits to this tool repository.
See ../evidence/project-workspace.json.

Saved-native duct_schedule_check and duct_junction_review now also accept explicitly selected host project workspaces;their equation/geometry engines remain unchanged. Existing output-separation and source checks remain. See ../air/DUCT_SCHEDULE_CHECK.md.

The repeatable `hvac_project` configuration wrapper also accepts this explicit
workspace for configuration, sources and output. Its complete method inventory
continues to pin installed tool source. Twelve wrapper/workspace tests pass,
including absent host selection, unselected sibling paths and mutated inputs.
An actual private coursework configuration was created and loaded with328pins;
this trial did not execute the HVAC package or establish design acceptance.

## Workspace isolation and clean-source startup

The normal electrical CLI, workflow execution/intake and delivery-review writers
now require permitted input/output workspaces before producing files. The CLI
also rejects an unselected review path before executing any project task.
Development outputs use the repository `runs` tree. External project operations
require explicit host `BSA_PROJECT_ROOT`; a document cannot set it.

The completed `historical project` context is excluded from engine workspaces, including
descendants and a selection of its parent directory. The known Desktop location
remains protected when the tool source is installed in another directory.
MCP's shared path boundary checks the same rule, including its direct JSON writer.
Historical context can still be read with ordinary read-only file tools; it is
not selected for generators or configuration. These checks do not change Windows
permissions or act as a sandbox for arbitrary Python programs.

Default startup no longer depends on an existing ignored `runs` directory.
The installer and an unconfigured default server initialize only their owned
development data directory. Missing external projects remain errors; protected
resolved data directories cannot be configured. The installer reports
`data_root_created` separately from whether configuration bytes changed.

### Executed verification

- New controls reject unselected electrical, intake, workflow and review outputs
  before creating them; a positive explicitly selected external project produces
  real calculations and editable DXF while preserving its source.
- Synthetic history fixtures test exact/descendant selection, broad parent
  selection and the actual MCP JSON writer. The real history path is queried
  only; no test files or generators are run there.
-32legacy test modules now put their internal scratch data in the permitted
  development tree. Existing external host-selection controls stay external.
  Across these modules,202tests complete:190pass and12skip. Skips do not prove
  optional-engine availability. No engineering formulas or source criteria changed.
- After adding delivery/bootstrap checks,67targeted tests pass; final focused
  history/setup/external-project checks run20tests successfully.
- An independent copy of the public source, initially without `runs`, `.codex`
  or an environment, installs into a new virtual environment. Source identity
  is checked rather than accidentally importing the original editable checkout.
  The installed setup initializes data, doctor/pip checks pass, and the actual
  installed CLI saves/reopens an AutoCAD drawing and retains both requirements
  with a separate pending review. Its PDF pixels match the inspected fixture.
- The fresh MCP process discovers40tools, independently inspects that native
  drawing and rejects a path outside its selected data root. All343current
  product Python files match the isolated source copy; final setup is idempotent.

See [executed receipt](../evidence/workspace-isolation.json). This establishes
the listed entry-point behavior and a synthetic native workflow, not full agent,
physical engineering or statutory acceptance. HVAC project remains unchanged awaiting
user review; the broader agent goal remains active.
