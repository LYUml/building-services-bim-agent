# Duct network evidence and fittings

## Network analysis and pressure gaps

For an already source-bound native network, use the four native-network MCP
run/inspect tools per docs/workflow/MCP_NATIVE_NETWORK.md. Inspect source/native ancestry
and the actual saved record. Retain all missing losses, construction assumptions
and incomplete fan/design acceptance. This does not interpret arbitrary briefs.

For per-outlet pressure gaps use the run/inspect pressure-ledger tools then
bounded gap/outlet reads per docs/workflow/MCP_PRESSURE_LEDGER.md. Bind inspected hashes,
retain signed/null values and global gaps, and never rank hydraulic criticality
from affected-outlet coverage. No complete fan duty follows from partial sums.

For a reviewed single-source HVAC package that needs whole-tree path coverage,
pass --system-paths-native-task with the exact declared duct_sheet_native task ID
to bsa.hvac_package. It executes the new native workflow first, then runs the
source-bound nominal path postprocessor and includes its report/errors in the
package. Read docs/air/HVAC_PACKAGE.md. Omitted checks are not passed. Review failures
remain explicit. The stage retains full pressure/fan/physical acceptance pending.

After a completed passing native-sheet workflow, use bsa.duct_system_paths with
the exact source plan, workflow, native task and a new output directory to inspect
the entire original supply tree. Read docs/air/DUCT_SYSTEM_PATHS.md. Preserve every
original requirement and leaf boundary. Do not infer downstream diffuser/flexible
connections. Its untrimmed source-centreline friction baseline is not a physical
straight loss, complete pressure bound or fan duty. Keep parallel paths separate
and retain unresolved finite fittings, trim, products, boundaries and acceptance.

## Fitting selection and coordination

For fitting details after inspection, use bsa_list_native_fitting_requests and
bsa_read_native_fitting_request per docs/workflow/MCP_FITTING_REQUESTS.md. Bind the exact
record SHA and full directed path. These saved-byte reads do not refresh source
or native/physical verification. Preserve null coefficients and missing evidence.

For pending duct_fitting_data, read the source-bound diagnosis action's
engineering_data_requests and data-requests.json (docs/air/DUCT_FITTING_DATA.md).
Preserve every native path, its saved construction/source classification and
available reference pressures. Keep original upstream assignment requirements
and states distinct from current local affected-task links: the original context
does not mean all requirements depend on that fitting or are now accepted.
Resolve actual source/support/physical-review needs, then execute a new study. Never invent coefficients/products or replace pending acceptance with a queue.

Before applying a fitting example to a real supply layout, run
bsa.duct_junction_review on the exact passing native-sheet workflow, or include
--junction-review-native-task in the HVAC package. See docs/air/DUCT_JUNCTION_REVIEW.md.
Use its source-bound node incidents, nominal sizes, angles and centreline lengths
to identify unequal tees, bends, transitions and multi-branch gaps. These are
connection requirements, not manufactured fitting dimensions or available trim
lengths. Preserve missing end stations, installation roll/elevation, products and
loss data. Do not replace unequal branches with the equal-section tee fixture.

For source-backed equal-section elbows with explicit alternative radii, use
bsa.elbow_radius_selection per docs/air/ELBOW_RADIUS_SELECTION.md. Preserve original
candidates/source constraints, verify native outputs and run separate coordination.
No feasible radius combination means no authoring. Geometric fit is not installation approval.

For a selected source elbow backbone with failed native clash evidence, use
bsa.duct_coordination_diagnosis per docs/bim/DUCT_COORDINATION_DIAGNOSIS.md. Inspect
unique pairs and unresolved source-node actions. Linked contacts and source
adjacency never automatically waive raw failures or prove installation fit.

For unequal source tees after a verified elbow selection, use source_tee_candidates
per docs/air/SOURCE_TEE_CANDIDATES.md with explicit construction/method choices. Keep
both-end blocked nodes and unattempted multi-branch obligations. Local native
assemblies do not repair/trim/accept the original network until a verified merge.

## Native delivery and plot review

For already verified source-native network analysis, source_network_delivery
composes projection, automatic review layout and real native DWG/PDF delivery
per docs/air/SOURCE_NETWORK_DELIVERY.md. Use the explicit host project/runtime,
independently verify original native contours and saved PDF scale, then inspect
the actual page. Preserve separate visual and complete engineering acceptance.

For composed source-native delivery through an AI client, use
bsa_run_native_network_delivery then bsa_inspect_native_network_delivery per
docs/workflow/MCP_SOURCE_NETWORK_DELIVERY.md. AutoCAD comes only from host startup.
Use the returned PDF project_path with existing source-page rendering, bind
its SHA and actually inspect the page. Preserve engineering pending states.

For tagged source-native delivery with an existing verified schedule, use
bsa_run_tagged_network_delivery then bsa_inspect_tagged_network_delivery per
docs/workflow/MCP_TAGGED_NETWORK_DELIVERY.md. Render and inspect the exact returned PDF. Source/native/tag consistency never clears full engineering acceptance.
