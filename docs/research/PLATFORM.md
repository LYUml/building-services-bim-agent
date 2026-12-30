# Tool selection and project data

[Reuse survey](../REUSE_SURVEY.md)

## Composing the researched drawing and engineering tools

The [engineering task catalogue and replay guide](../workflow/COORDINATION_TOOLS.md)
maps wall voids, fitting manufacture geometry, room recognition, sheet production,
quantity annotation, property edits, coordination issues and native Revit authoring
to the installed CLI and MCP entries. It includes links to source pins, measured
saved-file outputs and two independently graded comparisons with native Codex.

## BIM tool selection for service opening coordination

Earlier investigations covered general drawing engines, specialist Revit tools,
open-BIM authoring and downstream review. Their executed scope determines the
following reuse decisions.

| Engineering operation | Selected upstream and role | Scope of existing evidence |
| --- | --- | --- |
| Editable IFC wall/service coordination | IfcOpenShell feature, geometry, placement, unit and EXPRESS APIs. Manifold3D checks reopened material and gap | The [service opening issue](../bim/IFC_SERVICE_OPENINGS.md) composes these tools on metre and millimetre IFC4 models. Bonsai's documented opening workflow uses the same IFC feature concept. The executed author here is the Python API. [Bonsai opening authoring](https://docs-unstable.bonsaibim.org/guides/authoring/basic_modeling/opening.html) |
| Setting-out elevations and DWG | textalloc, ezdxf and guarded AutoCAD Core Console | Measured native DWG and plot for the new wall elevation. ACadSharp remains available for a separate independent DWG inventory. LibreDWG's recorded JSON inconsistency limits its role. |
| Information requirements and issues | IfcTester for issued IDS, bcf-client for BCF, isolated official IfcMCP for supported queries | Each has a separate saved-model workflow. The IfcMCP 0.9 geometry DLL was blocked in its recorded host trial. |
| More complex fitting bodies | Existing CadQuery and native IFC geometry workers. Dodo/OSE Piping and FreeCAD MCP remain candidates | OSE shoulder/socket geometry differs from a through-wall void. FreeCAD Part failed host admission in the recorded test. |
| Native RVT and building-services analysis | Signed Horizun for the verified two-pipe elbow. Hydro Designer for bounded cold-water calculations. HVAC-AI-Autoconnec for placement interchange. MOOSAS for space and analysis exchange | Use the host-specific adapters when their output is required. Their recorded capabilities cover different objects and engineering checks. |
| Other drawing and collaboration candidates | U-C4N for verified AutoCAD source/schedule operations, QCAD Professional for a possible licensed plot comparison, Speckle for prospective exchange | Existing independent DWG reopening and plot checks continue to apply. Speckle deployment and concurrent drawing editing are unverified. |

The new workflow reuses the existing geometry, drawing and native plotting
engines. Project-specific work binds the authorised pair, clearance basis,
coordinate frame, model revision and plotted mark. See the [pinned tool register](../../THIRD_PARTY.md).

For separate implementation readback, That Open's web-ifc 0.0.81 WASM kernel
parsed and sectioned both the synthetic issue and a buildingSMART wall/window
with an additional declared test service. Its distinct tessellation and void
subtraction expose cross-engine contour differences. Sections and exact pins
are in the [readback record](../evidence/web-ifc-openings.json).

IfcTester 0.8.5 executed the issued-pair IDS against the saved models, with
14 requirements on the synthetic pair and seven on the public-model issue.
The missing-opening control exercises the minimum occurrence of its exact GUID.

## NIST FDS command-line temperature probe

The Windows FDS 6.11.1 / Smokeview 6.11.2 upstream package is pinned by SHA-256
in the probe. It uses Python's ZIP reader to extract the selected FDS binary,
the bundled OpenMP library and the Intel MPI directory, then invokes the
bundled Intel MPI launcher locally with one process. It does not execute the
installer. Avoiding the alternate solver and development utilities reduced
the extracted runtime from 260,703,504 to 134,639,216 bytes per new run.
The native uniform and interpolation reruns reproduced their prior
temperature table hashes. Existing runs remain readable by the verifier.
The extraction list now pins ten solver, launcher and runtime-library files
individually and totals 132,120,432 bytes. The verifier checks those files
even when the saved report contains only the original solver and launcher
hash fields. Workflows reviewing saved probes include the runtime components
in their input inventory. The current native uniform run reproduced the
same temperature table, and stdio verification rejected a modified
`libfabric.dll` with the report and output files intact.
New reports expose all ten identities in `runtime_sha256`. Offline verification
can reconstruct that listing for older saved probe reports. The workflow
verifier checks that the expected evidence is present in its inventory.
Actual run and review controls rejected workflow manifests with the
`libfabric.dll` binding removed, even though the DLL bytes were still present.
NIST is the source of FDS and the case. Engine files and case bytes stay in
ignored local runs. [Release](https://github.com/firemodels/fds/releases/tag/FDS-6.11.1)
[NIST software notice](https://github.com/firemodels/fds/blob/FDS-6.11.1/LICENSE.md)

Download the published Windows package and the unchanged
[temperature case](https://github.com/firemodels/fds/blob/FDS-6.11.1/Verification/Miscellaneous/devc_interpolation_temperature.fds).
Run `bsa fds-temperature-probe --release <package.exe> --source <case.fds> --out <new-run>`.
The installed Python module and the original script delegate to the same
runner. MCP `bsa_run_fds_temperature_probe` accepts project-relative
`source` and `out`. Supply `--fds-release <package.exe>` at host startup.
Both interfaces ran the actual bundled engine and reproduced the same
line-table SHA-256 and numerical deviations. The stdio test also exercises
missing host configuration and rejects tool-supplied runtime overrides.

Recheck an existing run with `bsa fds-temperature-verify <run>` or
`bsa_verify_fds_temperature_probe` with a project-relative `out`. The
read-only check uses the saved case, pinned engine and launch identities,
console, native log and CSV files to reconstruct the report. It also
rechecks runs produced before the time-step summary was added. Two actual
saved runs passed, and a copy with the reported center-line error edited
to zero was rejected through stdio. Integrity checks do not authenticate
the origin of a complete set of self-consistent artifacts.
Both inputs must match the probe pins. It retains native outputs and their
hashes. Console and native completion markers, the release identity, and the
final simulation time are checked before the line table is read.
The verifier now reconciles all reported step/time pairs between the native
console and steps CSV. The baseline has 392 reporting samples and ends at
solver step 37,368. The CSV is a sampled record. Tests reject omitted
samples, a changed terminal step, reversed time and nonfinite step size.

The direct OpenMP launch with only the OpenMP DLL exited with Windows
0xC0000135. The bundled MPI run exited zero and reached 200 s. Independent
comparison to the linear 20–25 °C reference observed maximum absolute errors
of 0.9999545 °C on each outer line and 25 °C on the center line, whose column
contained zeros. Preserve this result for diagnosis. It does not establish
numeric acceptance or the behavior of other FDS cases. No generalized CFD,
experimental validation, or code compliance is claimed by the probe.
[Upstream reference table](https://github.com/firemodels/fds/blob/FDS-6.11.1/Verification/Miscellaneous/devc_interpolation.csv)

Two native controls used the pinned package and local one-rank launcher.
The bundled OpenMP binary with one thread and the unchanged input produced
the same line-table SHA-256 as the baseline. In a separate diagnostic copy,
only the center device's X coordinate changed from 0.50 to 0.49 m. Its
zero column changed to a profile with a 0.9999545 °C maximum absolute
deviation. Both outer profiles retained their prior maximum deviations.
This is evidence of sensitivity to sampling position in the tested build.
The cause in the solver and numerical acceptance remain unresolved.

The repository-authored `examples/fds/uniform_temperature.fds` provides a
second pinned input to the same CLI and MCP tools. Its closed uniform
22.5 °C field gives a point-temperature check with an independent constant
reference. Native output contains six samples at each of two devices.
Both match to the exported precision. The checker uses the saved sample
times, including 0.45 and 0.65 s in this release's output, and retains errors
for each device. This limited check establishes point-output behavior for one
case. The upstream interpolation deviations remain separate.

A workflow can consume saved probe evidence using kind
`fds_temperature_review` with a plan-relative `report` path ending in
`report.json`. The task pins the input deck, binaries, report and relevant
native outputs, then writes `probe-review.json`. Use the default pending
review for project CFD evidence. An explicit
`"check":"uniform_point_temperature"` lets the task pass a narrowly stated
benchmark requirement when the pinned uniform case reports zero discrepancy
at exported precision. An interpolation run cannot satisfy this check.
Actual saved outputs exercised both outcomes through MCP. The project-level
design status remained unaccepted and the separate manual review remained
pending. A changed upstream CSV invalidated the workflow's integrity check.

To run a pinned case directly in an interpreted plan, use task kind
`fds_temperature_probe` with a plan-relative `source` path. It accepts the
same optional uniform check as the saved review. Supply the Windows package
with `bsa workflow ... --fds-release <package.exe>` or the same flag on MCP
server startup. Without that host configuration the task remains pending
and produces no probe directory. The run pins the package in
`runtime_inputs`. Actual CLI and MCP workflow runs on the uniform case
passed the scoped check and retained a pending engineering review.
The ready-to-run [benchmark plan](../../examples/fds/plan.json) includes the
brief and input deck in the same directory. Copy all three files to a new
selected workspace, then run `bsa workflow plan.json --out probe-run
--fds-release <package.exe>`. An exit status of 2 is expected while the
manual engineering review is pending. Inspect the task-level result and run
`bsa workflow-verify probe-run`. The same plan executed through MCP from
a fresh external workspace with only those inputs and the pinned release.
Workflow verification also reconstructs the FDS report and task status.
A modified native case receipt remained invalid after refreshing its
recorded artifact hash. Recovery diagnosis distinguishes missing
`--fds-release` from a case whose bytes do not match a supported input.

## Saved IFC port inventory

The CLI `bsa ifc-port-inventory <file.ifc> --out <fresh-report.json>` and MCP
`bsa_ifc_port_inventory` share pinned IfcOpenShell 0.8.5 and its upstream port
ownership helper. They preserve IFC2X3 and IFC4 relationship endpoints and
directions, class counts and candidate owners. Only explicitly opposing
SOURCE/SINK declarations are reported as directed. There is no geometry,
internal fitting path or hydraulic proof.

Use `bsa ifc-port-bcf <file.ifc> --tolerance-m <m> --out <new.bcf>` or
`bsa_export_ifc_port_bcf` to hand measured gaps to a coordination reviewer.
To recheck a received standalone export against its exact source IFC and
original tolerance, use `bsa ifc-port-bcf-verify <file.ifc> <file.bcf> --tolerance-m <m>`
or the read-only MCP tool `bsa_verify_ifc_port_bcf`. To check a revision,
use `--baseline <previous.ifc>` on both CLI commands (MCP field `baseline`).
Supply the same optional `--max-port-shift-m` and `--alignment` settings
on export and verification. Baseline packages record the baseline hash,
shift limit and any alignment hash in the BCF project name.
The CLI export and MCP replay were tested on a saved IFC translated by
100 m and a second revision retaining local port displacement after
alignment. With a 5 mm shift limit, the pure translation produced zero
topics and the residual revision produced two movement topics. Replaying
either package with a whitespace edit to the alignment file was rejected,
confirming that replay checks the file bytes as well as the computed issues.
Revision exports include added and removed port GUIDs and changes to current
ports' owner or flow direction when the exports share port identities.
An offline trial changed one flow direction and replay confirmed one
attribute topic. A second trial swapped two peers while retaining the
relationship count and replay recovered four changed-pair topics.
When two revisions share no port GUIDs, the BCF includes a baseline identity
review topic without a viewpoint. A CLI round trip after regenerating all
port GUIDs retained the pending baseline review, even though both current
relationships were measurable and within the trial gap tolerance.
With an explicit shift limit, a shared port whose origin is missing from
either revision gets a movement-coverage topic. A CLI round trip with one
missing baseline placement retained that topic and a current-model viewpoint.
New exports record the port gap tolerance in the BCF project name, including
packages with zero issues. Verification returns the checked `tolerance_m` and
`archive_tolerance_bound`. A legacy project name can still be replayed, but
its receipt reports `archive_tolerance_bound: false`.
The receipt includes measured and unavailable relationship counts and the
scoped `ifc_review_status` with its reason. An archive with zero topics can
still have a pending IFC review when there are no measurable relationships.
Declared relationships with an unmeasurable gap receive individual topics.
A saved IFC trial with one missing port placement reproduced a pending
topic on export and replay, with a viewpoint at the surviving endpoint.
Connected ports without supported owner evidence get an individual topic
with the port GUID and its current origin when available. A saved IFC
trial removed an owner attachment while retaining the port placement and
connection, and CLI replay recovered the pending ownership finding.
Multiple relationships declaring the same unordered port pair fail the
IFC review and appear together in a BCF topic. A saved IFC trial added a
reversed relationship and replay detected the duplicate even though all
three recorded relationship distances were within tolerance.
A relationship whose endpoints have the same port GUID fails the IFC
review. CLI export and replay reproduced a dedicated self-connection
topic with a current-model viewpoint in a saved IFC trial.
The optional `bcf` extra reuses pinned IfcOpenShell BCF-XML tooling. It
writes open topics with source and port IDs, the measured gap and tolerance,
and a viewpoint selecting the exported owner products when available.
It reopens the archive and reconciles topic text and selections before
publication. CLI and MCP trials on the saved 20 mm gap produced one topic
and selected two products. The clean IFC produced an empty topic set.
Connected ports with conflicting owner claims also generate topics. The topic
records both attachment relationship IDs and owner claims. The saved IFC4
conflict produced one topic despite coincident origins. With the port placement
removed, the topic and its evidence still reopened without a viewpoint.
Unavailable relationships are counted separately. External viewer import and
model repair remain untested.

Set `export_bcf: true` on an `ifc_port_gap_review` task to retain
`port-issues.bcf` alongside `port-review.json`. The workflow verification
reconstructs the expected topics and selections from the saved IFC. CLI and
MCP workflow runs recorded the 20 mm gap as a failed check with a readable
BCF handoff. Replacing it with an unrelated empty archive and refreshing
its hashes still failed verification. With a baseline and shared port GUIDs,
the archive also includes changed peer pairs and movements exceeding an
explicit shift limit. A viewpoint uses current IFC positions. The movement
topic retains the baseline, raw current and aligned position when available.
Actual CLI and MCP workflow trials reopened one missing-pair topic and two
shift topics. Other baseline discrepancies remain in the JSON report.
Repeated CLI and MCP exports from the same IFC bytes preserve the BCF project
GUID and the GUID of each issue with the same title. Verification reconstructs
both identifiers from the IFC hash and issue titles. This stability is scoped
to one IFC snapshot. The test reopened both archives with pinned `bcf-client`
and compared the project and topic GUIDs.

Workflow verification also reconstructs the perspective camera from the
current IFC issue location and the pinned BCF library. It compares the
saved camera origin, direction, up vector, field of view and aspect ratio.
A one-metre edit to the camera origin was rejected through MCP after
refreshing the archive and receipt hashes.

Independent XML validation uses PowerShell 7 and .NET's XML Schema validator.
Download `extensions.xsd`, `markup.xsd`, `project.xsd`, `shared-types.xsd`,
`version.xsd` and `visinfo.xsd` from buildingSMART's pinned BCF 3.0 schema
directory. Keep them together and run
`./scripts/verify_bcf_schema.ps1 -Archive <generated.bcf> -SchemaDirectory <schemas>`.
The script validates the schema hashes and every XML member of the generated
package. Five actual exports passed, covering empty, unplaced conflict,
measured gap, missing pair and shifted ports. A control with the required
topic title deleted failed. The validator also resolves topic folders and
viewpoint references, checks their GUIDs, and rejects unreferenced viewpoint
files. All five archives passed this independent check. Controls with a
missing viewpoint, substituted viewpoint GUID and unreferenced viewpoint
all failed. This checks the XML structure and internal BCF references
for these archives.
Client-specific import and rendering remain untested.
[buildingSMART BCF XML 3.0 schemas](https://github.com/buildingSMART/BCF-XML/tree/5834466b2477ac700d7a61990b4e67ec1005cc68/Schemas)

Each port now retains the exact attachment relationship's GUID, class and
owner claim. When the coordinate review is requested, conflicting claims on
linked ports fail the combined review. Missing supported owner evidence keeps
it pending. On a saved IFC4 control, an injected legacy attachment claimed
a different owner than the existing nesting relationship. The CLI and MCP
workflow found the conflict although the exported port origins coincided.

Add `--baseline <previous.ifc>` in the CLI or `baseline` in MCP to compare
saved exports by port GUID. The report lists added and removed ports,
ownership or flow-label changes, and changes in endpoint-pair multiplicity.
Changing a relationship's own GUID or order does not create a lost
connection. With no shared port GUIDs, the report explicitly records the
identity coverage gap. A controlled copy of the public Revit export had one
port relation removed, another relation GUID replaced and one port reassigned.
The CLI and MCP reports matched and identified exactly the removed pair and
the changed owner. Physical continuity and remapping remain unresolved.

For two exports known to use a common model coordinate frame, supply
`--position-tolerance-m` in the CLI or `position_tolerance_m` in MCP.
IfcOpenShell resolves local placement chains and explicit length units.
The report flags shifts above the supplied tolerance and lists shared ports
with unavailable coordinates. An IFC4 saved fixture with both peers moved
20 mm retained the original pair and both movements were found by CLI and
MCP. The public Revit IFC2X3 export had no local placements on its 970 ports,
so none could be position-compared. This does not reconcile georeferencing
or prove material contact.

The same tolerance also checks origin separation for existing connections in
one saved IFC, without requiring a baseline. The report lists separated
relationships with endpoint IDs, the two origins and measured distance.
Relationships missing either position are listed as unavailable. A saved
IFC4 control with one peer translated 20 mm retained its relationship and
both CLI and MCP found the gap. All 485 relationships in the public Revit
IFC2X3 export were unavailable for this check.

Workflow kind `ifc_port_gap_review` takes plan-relative `source` and positive
`tolerance_m`. It records a scoped pass when all exported relationships are
measurable and within tolerance, a fail when any measured separation exceeds
it, or pending when coverage is incomplete or the relationship set is empty.
Use `requires_pass` for work that needs this particular check. Verification
reconstructs the report from the source IFC. Actual CLI and MCP trials
exercised the three states and rejected a changed report with a refreshed
artifact hash. This gate covers the exported origins and relations.
An optional plan-relative `baseline` also requires matching exported port
identities, owners, direction labels and endpoint pairs. Use this when both
exports are expected to preserve the same topology. No shared port identity
keeps the comparison pending. In a saved IFC trial, the surviving pair
passed its gap check after another pair was removed, but the combined review
failed and the MCP workflow verifier confirmed the recorded failure.
When both exports use the same model frame, the optional `max_port_shift_m`
sets a separate baseline movement limit. The CLI flag is
`--max-port-shift-m`, and MCP and workflow use the field name directly.
A control translated both peers 20 mm in the same model frame, resolving
each local frame separately. The connection gap check passed, while
the 5 mm movement check failed and the workflow replay verified that failure.
Missing aligned positions remain pending when the shift limit is requested.
When the origins differ by a known translation, the optional `alignment`
JSON records a source locator, `baseline_sha256`, `current_sha256`, and
`current_to_baseline_m` as three metre offsets added to current coordinates.
Pass it as `--alignment` in the CLI or `alignment` in MCP or the workflow.
No offset is inferred from the model. A controlled 100 m origin change
reconciled successfully, while a separate 20 mm movement still failed.
The workflow pins the alignment document. For a known horizontal rotation,
optionally declare `current_to_baseline_yaw_deg`. The checker applies the
right-handed rotation around model Z first and adds the translation second.
Translation-only files remain compatible. A native saved-IFC control with
a 90-degree frame change and translation reconciled through CLI and MCP.
An additional 20 mm movement still exceeded the 5 mm limit. Tilt, scaling,
reflection and georeferencing reconciliation remain outside this scope.

The Revit 2013 IFC2X3 community Duplex Plumbing export at commit
`31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08`, SHA-256
`abfaf5c0979b6b4b05182aec7ada8945374bdb414db76c763724d549b41b212b`,
had 498 products, 970 ports and 485 relations. Of these, 190 had explicit
opposing source and sink labels. Actual CLI and stdio reports matched.
[Community source](https://github.com/buildingsmart-community/Community-Sample-Test-Files/blob/31eb1dd0a0406fb9ebf0ebd823b48e1ec95afc08/IFC%202.3.0.1%20%28IFC%202x3%29/Duplex%20Apartment/Duplex_Plumbing_20121113.ifc)

The SketchUp IFC4 Infra-Plumbing sample at commit
`80d976a9b193a26a8e928c3e79bff67af1de68a8`, SHA-256
`f44c401de3bbc1b08d7717807b5add12a1c319f98b42a6c633a69fbcf61d83d1`,
had 26 distribution products and no exported ports. These are upstream
sample imports. They do not establish live Revit export or RVT authoring.
The source IFCs remain in ignored local runs and are not redistributed.
[Certification sample](https://github.com/buildingSMART/Certification-datasets/blob/80d976a9b193a26a8e928c3e79bff67af1de68a8/IFC%204.0.2.1%20%28IFC%204%20ADD2%20TC1%29/Simple-Scene/Infra-Plumbing.ifc)

## Autodesk Automation command-line candidates

The [APS Revit Automation CLI](https://github.com/autodesk-platform-services/aps-revit-automation-cli/tree/dcfdf26e4c2540e2d4f45dd6d2117b979795e0f6)
is MIT licensed (Autodesk Platform Services). In the inspected commit,
`YamlConfigService` requires `cloudWorksharedModel` and a folder URL.
`DesignAutomationService` fixes the Activity transfer filenames to
`revitmodel.json`, `toolinputs.json` and `result.json`. Our standalone fixture
Activity starts with `input.rvt` and a staged request and can return both a
saved RVT and a receipt. Direct use would change the model and evidence
contract. Retain this upstream as an option for a separate cloud-model workflow.

The [APS DA CLI](https://github.com/autodesk-platform-services/aps-da-cli/tree/438f18ee667f77c28f998b13cb71d3c797349fa3)
is MIT licensed (Autodesk). Its JSON configuration accommodates custom
Activity parameters and WorkItem arguments. The pinned `index.js` reads
credentials from that configuration and logs the submitted body, which can
contain signed transfer URLs. Its polling loop has no deadline and downloads
the APS report separately from the model output. These are integration gaps
for automated handling of private artifacts. Do not use it as an unattended
runner for those artifacts. The local staging and read-only evidence checks
remain applicable to separately authorized APS test runs.

Both source trees were checked out at the revisions linked above. With
Node 26.13.0 and npm 11.20.0, `npm ci --ignore-scripts` and
`node index.js --help` succeeded for the DA CLI. The install audit reported
10 dependency advisories (two critical) for that lockfile at the time of
the trial. No APS credentials were available in the host environment and
no WorkItem was submitted. Native Revit persistence remains unverified.

## Offline RVT metadata candidate

[rvt-rs v0.25.0](https://github.com/DrunkOnJava/rvt-rs/tree/e3a94048a851bf35deffeb5c6b99d54534910b55)
is Apache-2.0 licensed. The Windows x64 `rvt-0.25.0-cp38-abi3-win_amd64.whl`
matched the published [PyPI digest](https://pypi.org/project/rvt/0.25.0/#files)
`3de8f94129219b7456427fcaa2dad694da6e5f009ce55683aaa66fdd86e69126`.
It was installed to an ignored local trial directory with its bundled licence.
`RevitFile.version`, `metadata()` and `basic_file_info_json_strict()` executed
against two byte-identical copies of a Revit 2027 test sample. The reader
reported release 2027 and worksharing `Not enabled`. A synthetic text file
with an `.rvt` extension raised `OSError`. Pre/post hashes of all checked files
matched. No personal metadata was emitted or copied into evidence documents.

Use this candidate for scoped metadata preflight. Treat missing or unfamiliar
worksharing values as unresolved. A metadata read leaves native open, link
resolution, writable state, physical connectors and authored persistence
unverified. The converter, geometry reader and upstream MCP were not exercised.
Install the optional `revit-metadata` extra and use `bsa revit-file-metadata
<file.rvt>` or MCP `bsa_read_revit_file_metadata` with a project-relative `source`.
The tools return the model hash, saved release and optional worksharing and
single-user-cloud flags. The reader uses upstream redaction and emits only
these selected metadata fields.

The CLI and MCP also returned identical metadata for the two public projects in
the [pinned magnetar corpus](https://github.com/magnetar-io/revit-test-datasets/tree/fd755e18cec40ed016d06b082f420d796571fef1).
The downloaded bytes matched their Git LFS SHA-256 identities. Core Interior
reported Revit 2024 and Einhoven reported Revit 2023. Both reported worksharing
disabled. Three upstream tier-one metadata fixtures returned unknown sharing
flags. A real workshared project has yet to be exercised. Models remain local.

## Offline Revit inventory access

The main CLI and MCP tool reuse the existing saved-inventory diagnostic and
pinned MCP SDK. An external selected-workspace test uses synthetic evidence
through the actual CLI and stdio worker. It detects a 20 mm connector
displacement, compares the reports byte-for-byte, and rejects output reuse,
path escape and stale model bytes. No new dependency is required.

Pipe request preparation shares the existing generator across the main CLI
and MCP worker. A repository-local project test produces byte-identical
requests through both paths and verifies that the MCP basis cannot reference a
source outside the selected project. Preparation does not run Revit.
An offline .NET 10 probe also deserialized the CLI output using the compiled
adapter's actual PipeRequest type and checked the saved hash, endpoint and
diameter. That probe uses synthetic RVT bytes and does not open a model.

An optional expected-connection schedule uses the same extracted connector
references and confirmed pairs. Executed controls reject coincident wrong-peer
swaps and missing links, retain unavailable endpoints as pending, and detect
changes to the source schedule during workflow verification. The CLI and stdio
test agree on a displaced pair that is observed but cannot be confirmed.

Offline diagnosis and creation-request preparation reuse the shared streaming
SHA-256 reader for RVT identity checks. On the local 40,624,128-byte Autodesk
plumbing sample, both readers produced the same hash. Python tracemalloc peak
for a single hash fell from 40,633,039 to 272,004 bytes. This measures file
hashing only. A mutation control confirms diagnosis still rejects a model
changed before report publication.

The shared CLI digest now uses the same streaming reader for workflow input
and artifact manifests and verification. The public digest remains SHA-256 of
all file bytes. A local hash-only check on the same RVT again matched the
whole-file digest, with a Python allocation peak of 271,626 bytes. In a
small cached timing comparison, the RVT took about 14 ms per streaming hash
versus 20 ms previously, while the small project metadata file took about
0.11 ms versus 0.03 ms. These timings do not measure end-to-end workflows.

Autodesk documents that desktop Revit has no standalone Core Console. APS
Automation for Revit is the supported headless service and requires a separate
verified cloud setup. Native add-in loading and saved RVT execution remain
pending on this host.
[Autodesk Support](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Cannot-find-the-RevitCoreConsole-exe-program-in-Revit.html)

## Scoped native IFC triangle conversion (2026-11-18, remote recovery verified)

The public scripts/profile_native_ifc.py reuses the existing synthetic saved IFC
and shared Win32 counter snippet from profile_worker_transport.py. No new
measurement dependency/service. Three samples/path retain exact source hashes
and equivalent checked output; original six import/transport probes also pass
the shared-counter smoke. See workflow/NATIVE_IFC_RESOURCES.md for reproducible commands
and bounded Windows results. Measurement scripts do not expand design support.

Reuse the already pinned IfcOpenShell0.8.5 CGAL kernel only for one direct closed
Body tessellation consisting entirely of triangles, without openings; keep the
original OpenCascade path for swept/boolean/mapped/other geometry and conversion
RuntimeError fallback. No dependency, tessellation precision, bounds/volume
tolerance or source/topology check changes. A batch iterator retained the same
conversion cost; global hybrid-kernel conversion failed existing curved-profile
volume checks and was rejected. The guarded native three-piece fixture retained
checks and measured23.179→5.670seconds in the exploratory probe. The previously
timed-out first mixed-recovery test passed locally in173.59seconds under the
unchanged600second budget before the final regression additions. These timings
are Windows studies, not proof of Linux/full-suite acceptance. Final targeted
and head-specific CI results must be recorded separately. Final local checks:
35of36targeted cases pass, one native case skipped in that group then executed
separately with actual AutoCAD and passed;245architecture/module cases pass.
All three receipts independently verified. First mixed case183.301s in this
group. Retained synthetic native sheet21entities/19GUIDlinks,60mm reference
measured59.9863mm; actual PDF inspected separately, producer pending unchanged.
Matching full remote CI remains open. No new vendoring or
license terms. Existing IfcOpenShell attribution remains in THIRD_PARTY.md.

## Knowledge task ownership from existing validated inputs (2026-11-18)

Reuse knowledge.workflow.inputs for document, Git, saved-index and nested project
input closures. Capture path membership against the existing workflow hash map;
reuse the original checkpoint's workflow snapshot instead of creating a second
set of manifests/archives or a new dependency engine. Saved verification rebuilds
ownership; impact consumes the bound original set after sources change. Existing
SQLite runtime, shared/global gates and numerical reuse whitelist remain. Actual
four-role source study preserves independent lighting math/report bytes and all
review requirements. See workflow/KNOWLEDGE.md for evidence and remaining
conservative consumers; no new engine/dependency, vendored source or license.

## Repeated-source verification optimization (2026-11-18)

Keep the pinned external DIALux reader and original module verifier. Reuse the
fixed worker operation boundary, standard-library ContextVar/JSON and existing
method/source pins for a small bounded parsed-source memo. No new cache service,
solver or third-party engine is needed for this gap. First verifier extraction
remains independent of production, all facts/artifacts/math compared everytime;
no lighting result-cache eligibility. Actual off/on samples retain byte-identical
calculation/report and allreview gates. See workflow/AUDIT_REPLAY.md for measured scope,
limits, opt-out and evidence; upstream license/attribution stays unchanged.

## Executed thin lighting-source adapter (2026-11-18)

Reuse the surveyed clean pinned external DIALux toolkit summary reader; no code
vendoring, no new photometric engine or upstream guard changes. The new adapter
uses its fixed CLI through a host-owned toolkit root, existing pypdf7.0 page-copy
support, original-page/hash mapping and source replay. Reuse common identities,
quantity/input catalogue, workflow/MCP, checkpoint and knowledge adapters.
Actual186fixture source audit and10W allowance propagation now execute through
9SDKcalls,188commonentities,4ownedinputs and a40,960byte project index. Original
source workspaces stay read-only. Sparse-coordinate extraction remains rejected,
not silently replaced. See lighting/LIGHTING_SOURCE_AUDIT.md for executed scope and limits.
NOASSERTION upstream licensing remains; external user-provisioned runtime only.

## Typed parameter ownership reuse and lighting source survey (2026-11-18)

Reuse engineering_data.inputs mapping, stable IDs, quantity dimensions and
existing source validators for typed differences. Extract the read-only mapper
without a new parameter/units engine. Archive primary JSON/request bytes tied to
original module evidence; paginate explicit changes rather than enlarging every
MCP response. Common input-bundle schema/behaviour stays compatible.

The existing sibling DIALux Agent Toolkit is clean at
ade128b7ae446c6ea253776a5ead866280d6bf4a. Root license is NOASSERTION (no root
LICENSE found); treat it as an external user-provisioned CLI, no source vendored.
Actual report-read succeeds on a copied two-page native Summary with original
physical-page/hash mapping retained. Source workspace stays read-only. Existing
single-product and arrangement coordinate readers reject this sparse native
field case; keep both failed diagnostics, do not weaken upstream guards or call
unexecuted geometry correspondence verified. Source bindings, native PDF and
power/area basis are available for a scoped adapter; source listing alone is not
completed lighting integration. Private source data remains outside snapshots.

## MCP selective replay composition (2026-11-18)

Reuse the original workflow runner/provider selection, existing module result
paths/verifiers, artifact API and delivery review. Add2thin MCP worker operations
and optional execution checkpoint, keeping every previous tool (42total now).
Use bundle2 provenance outside canonical module folders rather than duplicate
cache data or a new execution engine. Extend delivery input reconstruction to
include checkpoint/method pins; retain disabled providers, explicit runtimes,
all original requirements and pending review. Actual foreign-output and Windows
link/junction checks guard the canonical target. ExistingMCP1.30.0/stdlib pins and
licenses remain; no new package installed or source vendored. Actual80source
control succeeds; observed small-case verification overhead exceeds saved work,
so report no acceleration. See workflow/CHANGE_IMPACT.md and selective-replay.json.

## Change impact and numerical reuse adapter (2026-11-18)

Actual gap: source/method changes must invalidate consumers while allowing a
verified independent numerical result to be reused. Reuse module result inputs,
provider verify_evidence, workflow artifacts/task gates/context, doctor exact
profile checks and common-data/report export. Existing HVAC refresh, drawing
revision and bounded recovery controllers remain; do not replace their native
or domain acceptance. Use a thin read-only checkpoint/impact layer plus stdlib
byte-preserving copy and original verifiers, not a new solver/build framework.
Actual air/electrical cases run; native/inherited/other-provider cache adoption
remains unsupported and original execution is preserved. No new dependency or
vendored engine. Record only existing upstream pin scope, not authentication of
all transitive installed code. See workflow/CHANGE_IMPACT.md and its executed evidence.

## Knowledge workflow and citation-quality correction (2026-11-18)

Reuse the existing40MCPtools, workflow task/gate validation, artifact audit and
delivery review. Add thin knowledge_index/knowledge_query task adapters around
the existing local index, not another service or engine. Reuse nested common-data
and provider verification for project-fact dependencies. Actual SDK corpus
execution exposed metadata-wide ADPI false matches: index passage text only,
retain metadata/conditions as attached information and explicit filters. A new
control prevents metadata terms from masquerading as page citations. Existing
indexes/failed probe logs are preserved; rebuild fresh rather than rehash. The
old-review-file guard also held during the actual probe; recovery reads the saved
workflow and writes a fresh review without repeating numerical/index execution.
See workflow/KNOWLEDGE.md and evidence/knowledge-workflow.json for actual controls/results.

## Local knowledge adapter executed (2026-11-18)

Actual gap: searchable cited passages must preserve publication version,
physical page, applicability/review gaps and separation from project facts.
Reuse documents.extract (pypdf7.0.0), immutable reference_library, source-pinned
rule caches, verified bundle2 inputs and existing host workspace/context controls.
Use stdlib SQLite FTS5 through a bounded thin adapter, not a new vector framework.
Official FTS5 and SQLite public-domain notices reviewed; no engine source/binary
vendored and no new package/service installed. Runtime fingerprint pins actual
SQLite/Python/binary per index. Shared file hashing now streams bytes while
preserving the old module_bridge reference API. Existing provider engines remain.
See workflow/KNOWLEDGE.md for actual corpus/query/control results and retained boundaries.
Cross-platform CI configuration is not yet a completed verification claim.

## Knowledge retrieval runtime preflight (2026-11-18)

Prefer the existing immutable reference library, document extraction/review and
source-pinned rule packs, with Python's existing SQLite engine for a first local
text index. The [official FTS5 documentation](https://www.sqlite.org/fts5.html)
was consulted. This host's sqlite3 reports3.53.1; an actual in-memory FTS5 table
creation, parameterized insert and literal MATCH query succeeds. No dependency
or external service installed. See evidence/knowledge-runtime-probe.json.
This proves runtime availability only, not an implemented knowledge base,
source/citation completeness, Chinese query quality or engineering applicability.
Keep reference knowledge, executable rules and project facts distinct; preserve
version/page/condition/review metadata and host workspace boundaries. Broader
source/license review and actual integration/control cases remain next work.

## Source parameter ownership (2026-11-18)

Actual gap: common computed quantities must not be treated as editable inputs.
Reuse existing module-request/source hashing, provider-specific project schemas,
air_load unit/classification records, electrical field semantics, common entity
IDs, explicit unit conversion, pinned JSON Schema and report/workflow/MCP routes.
Existing HVAC refresh and CAD/layout revision helpers remain authoritative for
their own bounded modifications; a second generic JSON edit engine is not added.
No new dependency/solver/upstream source. Original THIRD_PARTY notices retained.
Source parameter IDs and RFC6901-style pointers are thin binding glue; unknown
numeric coverage remains visible.74local regression/36minimal controls and an
actual six-call historical HVAC data replay execute; see workflow/ENGINEERING_INPUTS.md.
Knowledge applicability/authenticated citations and impact/reuse remain separate.

## Project identity and common-data workflow integration (2026-11-18)

Reuse stdlib UUID4 for persisted project identity, the existing module request,
source-plan/dependency machinery, classified allocation/electrical providers,
independent producer replay, common-data exporter and all40existing MCP tools.
No new native engine, orchestration framework, dependency or vendored upstream.
The workflow remains a thin fixed-kind adapter; documents still cannot choose
runtime commands. Identity is not derived from mutable engineering values or
folder names. Exact declared request/result and context/method pins are checked;
the known legacy allocation placeholder cannot masquerade as a common project.
Actual SDK five-call historical HVAC replay,64local regression controls and
27minimal-profile cases pass. Attribution/licenses remain in existing notices.
See workflow/ENGINEERING_DATA.md. Source-input editing and later phases remain unfinished.

## Common engineering data foundation (2026-11-18)

Actual gap: existing versioned domain payloads have no single shared identity,
semantic-unit view and report consumer. Reuse their trusted module runner and
independent provider verification, existing jsonschema4.26.0 pin, source reader,
workspace guards and stdlib hashing/HTML escaping. The reference library remains
the future knowledge-source boundary; do not replace it with an unverified RAG
framework. No new solver, dependency or upstream code is vendored. The small
explicit unit table is scoped conversion glue, not a general unit parser.
Existing THIRD_PARTY notices remain unchanged. Actual air/electrical controls,
fresh minimal environment and historical real HVAC input replay execute;
see workflow/ENGINEERING_DATA.md and its aggregate evidence. General data authoring,
workflow/MCP integration, knowledge and impact analysis remain unfinished.

## Lightweight planar HVAC profile

Reuse existing Shapely 2.2.0 / NumPy 2.5.4 pins in a spatial-only extra instead
of installing Matplotlib or IFC for planar allocation. No geometry engine
reimplementation or new upstream version; retain existing notices/licenses.
Fresh old/new profiles share identical common distribution versions. Actual
seven-stage native project replay passes in the smaller profile with equal
calculation rows/report text and identical viewed-page pixels. Measured installed
dependency reduction is 25,558,050 bytes; no runtime-memory claim follows.
See air/HVAC_LIGHT_PROFILE.md and its evidence. Full GIS/section extras remain intact.

## MCP candidate contract gate

Reuse the existing pinned MCP Python SDK 1.30.0 public list_tools/call_tool
interfaces, current fixed worker registry and stdlib AST inspection. No new
protocol engine, native implementation or dependency. Actual catalogue has
40 tools, all39 fixed operations have source routes, and40 unknown-field calls
reject before dispatch locally. This is a contract gate, not native acceptance.
See the [MCP contract check](../platform/MCP_SERVER.md#check-the-server-contract) for the current procedure.

## Candidate packaging and water import compatibility

Reuse existing Git archive to preserve source-relative adapters and resource
trees without shipping environments/history. No new archive engine or package
dependency. Two same-commit builds have identical hashes; extracted default
profile executes the electrical example. See workflow/SOURCE_CANDIDATE.md for limits.
WNTR1.5.0's actual clean Linux trace imports undeclared six; water now pins
six1.17.0 (MIT, Benjamin Peterson, https://github.com/benjaminp/six).
Corrected remote water job133969615769 passes its native smoke, tests and
workflows. Existing WNTR/EPANET engines and physical checks remain unchanged.

## Lazy recovery and explicit model QA profiles

Retained existing finite ranking, pump/fan solvers and native geometry validators.
The actual remote failure identified optional-domain import coupling; conditional
imports now reuse each engine only at its domain boundary. Existing source/method
pins, ranking and validation remain intact. Pure numerical MCP excludes IFC/
Manifold; coupled model QA still uses the existing declared clash extra. No new
engine/dependency or weakened checks. See
[executed dependency/import evidence](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/CI_RECOVERY_DEPENDENCIES.md).

## Self-contained rendering and core CI

Reused pinned pypdf7.0.0 public page/content APIs, actual Poppler rendering and
existing workflow inventory/SDK validators. The synthetic rectangular PDF is a
controlled producer fixture recorded before inventory, not an engineering or
native-CAD result. No new dependency/solver was added. New CI reuses existing
actions/checkout v4 and setup-python v5, pinned to resolved official source SHAs.
Existing notices remain applicable. See [CI profiles](../workflow/CI_PROFILES.md).

## Bounded-memory worker transport

Reused MCP1.30.0 and the existing fixed engineering worker/response contract.
The actual measured gap was native diagnostic buffering, not a numerical engine.
Python standard-library TemporaryFile/codecs now bound log reads and preserve
UTF-8 boundaries; a thin transport module separates IPC from MCP declarations.
No upstream solver, dependency or supported function was replaced or removed.
See [executed before/after measurements](https://github.com/LYUml/building-services-agent/blob/cd2990dd50c56033b2e9447820005a34cf222fe8/docs/RELEASE_CANDIDATE.md).

## Saved host path diagnosis

Reused the existing lightweight host_runtime.PATH_ARGUMENTS registry and Python
standard-library TOML/hash/path checks. No new config engine, subprocess, native
loader or dependency was added. The actual gap was a saved removed Poppler path
that package-only doctor could not see. Explicit read-only profile diagnosis now
finds it; no generic MCP validity or execution is inferred from file presence.
See [actual before/after evidence](../evidence/profile-path-doctor.json).

## Shared optical/native usability

Reused existing pinned Radiance6.0.2 build c1700d56cc, shared electrical/IFC
binding, native AutoCAD writer, artifact-page renderer and separate delivery
review. The actual gap was an obsolete Poppler host path and missing Radiance
startup flag; existing selective configuration refresh repaired it. No solver,
source model or dependency was changed. Existing Radiance/IFC/MCP notices and
pins remain retained. See [executed scope](../lighting/SHARED_LIGHTING_USABILITY.md).

## Public recovery usability

Reuse the existing pinned fluids1.3.1(MIT), laminar pump solver, catalogue
controller and MCP1.30.0(MIT) SDK runner. The public case derives from the
existing original analytic test fixture and adds no engine/dependency. A shared
catalogue input diagnostic now states the exact supported ranking objective;
ranking and candidate eligibility are unchanged. Actual CLI/MCP execution and
independent numerical comparisons are in
[public recovery evidence](../evidence/public-pump-recovery.json).

## Supporting evidence handoff integration

Reused existing source interpretation binding, workflow supporting-evidence
inventory and delivery validation. The gap was stale task IDs across adapters;
original thin mapping now retains split/overlapping relationships and source
provenance. No graph/review/engineering engine or dependency was added. Existing
upstream pins/notices remain unchanged. Actual installed execution and failure
controls are in [handoff evidence](../evidence/handoff-support-links.json).

## Installed review entry reuse

The actual gap was CLI discoverability of existing workflow verification,
dependency diagnosis and source-bound delivery review. Thin command dispatch
now reuses those unchanged implementations; existing electrical/fluids/IFC
adapters execute the public cross-domain trial. No upstream package, solver,
review engine or dependency was added. Existing pins and THIRD_PARTY notices
remain applicable. See [commands and actual evidence](../workflow/PROJECT_CLI.md).

## Native energy reuse and MCP transport

Existing pinned OpenStudio3.11.0, EnergyPlus25.2.0 and IfcOpenShell0.8.5
adapters were reused under their retained notices in THIRD_PARTY.md
without a replacement solver or new dependency. The gap was mixed native
stdout/JSON transport, repaired with Python standard-library private result
files. Existing upstream notices/licenses remain retained. Actual annual,
saved-IFC, PTAC and MCP execution evidence, exact engine pin and remaining
synthetic scope are in [native usability](../energy/NATIVE_ENERGY_USABILITY.md).

## Agent startup and drawing usability

All seven existing drawing schemas now compose into the same workflow task,
reusing existing configuration readers/compositors and native verification.
The new input collector binds DWG/IFC/supplementary sources and the already pinned
rectpack0.2.2(Apache-2.0)/textalloc1.2.4(MIT) runtime files. Host Graphviz remains
explicit and hash-bound; no graph, packing, label or IFC engine was rewritten.
One actual seven-native-sheet workflow and49related checks are recorded in
[seven-schema evidence](../evidence/seven-schema-drawing-workflow.json).

The same existing document/native/plot adapters now compose through project
task `drawing_document`. Fixed-field validation, method/runtime pins and native
reconstruction are workflow glue. No new drawing or geometry engine was added.
Actual clean CLI, clean MCP and current desktop MCP execution are recorded in
[general drawing workflow evidence](../evidence/general-drawing-workflow.json).

Reuses the existing ezdxf1.4.5(MIT), pypdf7.0.0(BSD-3-Clause), MCP1.30.0(MIT)
and guarded native drawing adapters. The drawing extra pins the previously
executed NumPy2.5.4(BSD-3-Clause), FontTools4.68.0(MIT), pyparsing3.3.3(MIT)
and typing_extensions4.16.0(PSF-2.0). No new solver, geometry engine or dependency
is introduced. The fixed worker whitelist is unchanged; imports are deferred
to the requested operation. Clean CLI/MCP native execution is recorded in
[usability evidence](../evidence/agent-usability.json).

## Retained-coursework appendix milestone

No new solver or CAD engine added. The actual alternative reuses the pinned
K-Select toolkit0.1.1/Apache-2.0 commit3eecd3710e976927c4b7c639900e833d12150453,
ezdxf1.4.5(MIT), Shapely2.2.0(BSD-3-Clause), fluids1.3.1(MIT), existing guarded
native revision/VAV/duct adapters and ReportLab4.4.9(BSD-3-Clause). PyMuPDF1.26.7
(AGPL-3.0 runtime) independently reads/render-checks reports; no runtime bundled.
OnlineDuctulator V1.0.8 is checked as a website, not imported/copied code.
48native exports,2352independent scalars,375native schedule fields and1280ratio
recomputations execute. Main engineering is preserved under user instruction.
See [executed evidence](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/evidence/coursework-supplementary-load-delivery.json).
