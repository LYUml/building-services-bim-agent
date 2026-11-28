# HVAC drawing and report package

Host `--module-provider TASK=PROVIDER` and `--disable-module-provider PROVIDER`
options now propagate through this package into the existing workflow selection
and gates. Invalid provider/task combinations reject before package output.
The selected providers and disabled IDs are retained in package.json. The same
options are available on hvac_project run;see HVAC_PROJECT.md for actual native
execution evidence and limitations.

When ADPI review succeeds as a preparation stage,the package now passes its
record into the report. HTML/PDF retain the same reconstructed applicability,
unknowns and scoped source notes instead of leaving them only in adpi-review.json.
This is reporting integration;the screen and underlying design values are
unchanged. See HVAC_REPORT.md for source/replay and paragraph-extraction guards.

ADPI settings may include fact_evidence source/hash/locator/note records as
described in ADPI_BASIS.md. The package protects and rechecks every supporting
document;the same reader is used by project configurations. Late source changes
reject the package rather than retaining a previously screened result. Evidence
does not set applicability facts or accept ADPI automatically.

Optional `--system-paths-native-task native-sheet` now runs the existing
whole-source-tree postprocessor after workflow completion in the same invocation.
It inherits the exact new native-sheet/schedule/source ancestry and adds
system-paths/index.html,system-paths.json and its saved-native junction review.
The package index links the study and records its section/outlet counts. Invalid
task selection rejects before output creation;stage failures remain in
stage_errors and make the package incomplete. The source/method pins are rechecked
after later report/PDF stages. Omitting the option is recorded as null,not passed.
Nominal untrimmed centreline estimates do not accept physical straight lengths,
fitting/equipment/terminal losses,full pressure,fan duty or the original assignment.
See DUCT_SYSTEM_PATHS.md.

Actual seven-stage execution with this option produced a fresh AutoCAD-saved/
independently reopened drawing,its plot and a22-page numerical report. Stage
errors are empty;nine original unresolved tasks and all34 requirement records
remain. The new study binds the exact new workflow and covers47 source sections,
48 nodes and20 original VAV leaf paths. The report renderer checked388 numerical
rows. All22 rendered report pages at1200px and the native plot at2400px are
pixel-identical to hash-verified previously reviewed renders;actual first/last
pages,the plot and the new package index were inspected again. Five targeted
package/source-path controls pass;mocked controls are not native execution
evidence. Aggregate evidence is in ../evidence/hvac-package-system-paths.json.

Actual execution of the six-stage junction-review option retains nine unresolved
tasks and full acceptance pending. The47-section saved native layout identifies
15 unequal tees,ten bends,two multi-branch nodes and20 terminal boundaries. All
package artifact,workflow and junction-source pins pass. All22 report pages at
1200px and the native plot at2400px are pixel-identical to the previously inspected
package; the new review changes no design dimensions. Aggregate evidence is in
../evidence/duct-junction-review.json; private source geometry remains local.

Optional `--junction-review-native-task native-sheet` inherits that declared
native sheet's exact sizing/tree/binding ancestry to list connection requirements
and nominal-size changes. It adds junction-review.json and an index count table;
missing physical fittings, VAV ports and construction/pressure facts remain
pending. Invalid task selection rejects before output creation; review errors
remain in stage_errors. See DUCT_JUNCTION_REVIEW.md.

Optional `--plan-clearance settings.json` adds a saved-native nominal-width obstacle
review through the same package invocation. Read DUCT_PLAN_CLEARANCE.md for exact
settings and coverage declarations. The stage inherits the selected native sheet
and original sizing/binding; replacement inputs are rejected. Its JSON and package
index retain tested planar-target results and missing obstacle coverage, without
establishing physical/three-dimensional or full design acceptance. Source pins are
checked before/after packaging; errors stay visible as stage errors.

Run a reviewed, source-linked HVAC plan through the existing workflow, dependency diagnosis, pending delivery review, numerical HTML report and PDF renderer in one invocation:

```powershell
.venv/Scripts/python -m pip install -e '.[reports,network,spatial]'
.venv/Scripts/python -m bsa.hvac_package runs/project/plan.json --out runs/project-package --font C:/Windows/Fonts/arial.ttf --autocad 'C:/Program Files/Autodesk/AutoCAD 2027/accoreconsole.exe'
```

The output must be a new directory separate from all inputs. Supply an installed TrueType font explicitly; it is not redistributed. AutoCAD is optional at invocation, but required native tasks remain pending without it. See ../cad/DUCT_SHEET.md and HVAC_REPORT.md for the underlying contracts. A raw assignment document must first undergo requirements intake and engineering interpretation; this command does not invent a plan from prose.

Open `index.html` for links to the native drawing, plotted sheet, report, workflow evidence, diagnosis and pending delivery review. `package.json` records stage errors, unresolved execution tasks and artifact hashes. A failed numerical producer prevents report preparation; PDF export failures retain the readable report and explicit error. The wrapper rechecks workflow integrity after reporting. Full source, engineering, visual and requirement acceptance remain separate, and `design_accepted` is always false. CLI exit 2 deliberately indicates that acceptance remains outstanding, including when all preparation stages succeed.

## Executed evidence

On 2026-11-10 the private coursework plan executed allocation for 80 terminals, catalogue lookup, sizing of 47 duct sections, a bound single-line sheet update, and fresh AutoCAD save/reopen/A1 plotting. The package contains a 22-page report with 387 complete numerical rows checked after PDF extraction and 34 requirement records. All artifact hashes and workflow integrity passed. Rendered report pages and the drawing were pixel-identical to the previously inspected renders. Nine execution tasks remain unresolved; this is a prepared design study, not a submission-ready or approved engineering design. Private files are excluded from Git.

The integration test executes a synthetic plan through the same wrapper, checks the report and pending review, rejects reuse of an output directory, and verifies that an invalid allocation is retained as failed without producing a misleading PDF report. Existing pinned engines and reporting components are reused; no additional solver or dependency is introduced.

## Saved terminal connection review

Add `--terminal-review <settings.json>` to automatically inspect the fresh native drawing after execution. Settings contain exactly `native_task` (the declared native sheet task ID) and `layers`, with distinct nonempty `supply`, `vav`, `terminal` and `flex` layer names. The package pins the settings bytes and inherits all geometry/calculation sources through the verified task ancestry (../cad/AIR_TERMINAL_DRAWING.md). No source replacements are accepted.

Passing evidence appears in `terminal-review.json` and the package index. Missing or failed native ancestry or geometric mismatch is retained in `stage_errors`, makes package status `incomplete`, and blocks the design-report HTML and PDF. The package retains the native artifacts and upstream workflow evidence. An AutoCAD 2027 Core Console run using the synthetic `--displaced-endpoint-control` reported `terminal_review_gate: blocked` with the saved line handle and 0.25 m offset, and produced neither design report. Omitting the option records a null configuration and the inspector returns `not_configured`. Full acceptance requires independent engineering review.

Each verified flex route records the coordinates of both actual line endpoints
in metres in `saved_vav_endpoint_m` and `saved_terminal_endpoint_m`.
The fields follow the verified VAV-to-terminal assignment even when the
underlying CAD line was drawn in reverse. To compare releases, match by terminal
ID and use a common drawing coordinate frame. Compare the endpoint coordinates,
symbol centres and saved planar length separately.
For rigid duct nodes shared by multiple sections, `rigid_node_maximum_gaps_m`
records the largest separation among the saved incident endpoints at each node.

Actual private package replay checks 80 terminals and retains nine unresolved engineering tasks. Its 22 PDF report pages and drawing match inspected renders. A second run without AutoCAD retains the missing-native review error and incomplete package status. Six focused report/package/geometry tests pass. No new dependency or solver was introduced.

## ADPI scope review

Add `--adpi-settings <settings.json>` using the source-pinned schema in
ADPI_BASIS.md. The package inherits its new terminal lookup and includes
adpi-review.json plus an index summary of applicability and missing facts. Settings
and original source hashes are retained and rechecked. Pending/inapplicable review
is preserved as such; preparation success cannot establish ADPI acceptance. Omission
is recorded as an empty ADPI configuration, not a passed check. Review execution
errors remain stage_errors and make package status incomplete.

Actual private course-source-backed replay passes native drawing and terminal
connection preparation, retains pending applicability across 640 cases and produces
a 22-page report. Changed pages 1/16/17 were inspected; the rest and the native plot
match previously inspected renders. Eleven focused report/ADPI/summary tests pass.

## Optional diffuser operating points

Use `--terminal-performance <source-pinned-settings.json>` to execute the
existing diffuser operating-point adapter on the freshly generated lookup.
Exactly one declared terminal_throw task is required. Settings,manufacturer
document,performance table and adapter method are protected before execution
and checked again after later stages. A stage failure is retained in stage_errors
and no success link is added. The index links the separate pressure/NC HTML;
the existing report PDF is unchanged. Source conditions,static/total separation,
uninterpolated NC and full fan/acoustic limitations remain in
[TERMINAL_PERFORMANCE.md](TERMINAL_PERFORMANCE.md).
Inspect a saved configured package with
`bsa delivery inspect-hvac-package <configuration.json> <package-directory>`
or MCP `bsa_inspect_hvac_project`. Both read the same saved evidence and report
`terminal_review_gate`. The CLI prints verified package JSON and exits 2 for
an incomplete package. A zero exit confirms inspection of a package awaiting
review; `design_accepted` remains false.
