# Independent floor comparison

Use the frozen candidate for the installed product. Keep the evaluator, task, change, metadata, exclusion register, resource pack, prompts and execution rules under a separate freeze. A change to the test harness never upgrades the installed design code.

## Selecting fresh sites

The [first draw](trial-lock.json) and the [second draw](repeat-lock.json) are closed. The current [sampler](next_pilots.py) checks the six original fingerprints including each site's original building, project, wall and space identifiers. All six must be present in the private exclusion file. A regenerated export still needs a separate name and provenance review. Mark the three previously selected SUM4Re and AccesS identities below as `prior`. Keep their original mappings for receipt replay.

| Additional site identity | Published evidence and limits |
|---|---|
| cras-feup | [Abreu and colleagues](https://doi.org/10.5281/zenodo.7948116) provide the as-built model of the CRAS laboratory space at FEUP. [The operator](https://www.inesctec.pt/en/laboratories/robotics-and-autonomous-systems-laboratory) describes its robotics function. Confirm the extent of the represented building and the storey. Do not assume campus-wide coverage or general office duties. |
| rame | [Garcia-Leon and colleagues](https://doi.org/10.5281/zenodo.10937432) provide the heritage model. Their [survey](https://isprs-archives.copernicus.org/articles/XLVIII-M-2-2023/637/2023/index.html) identifies the Rame Tower at Los Alcázares. The study grants no permission for an intervention on the monument. Establish occupiable space and permitted installation assumptions explicitly. |

All four versioned deposits currently specify [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Retrieve only the published metadata before freeze. Use the full InvenioRDM records for 7948116, 10937432, 23808860 and 18414845. Check continuing rights, authors, public file availability and deposit hashes. Record all six identities in the site history. Document the same provenance and archive checks as below. Record an uncertain identity as `uncertain` and wait for enough independently documented sites before freezing. A listing covers provenance only. If the three currently unreserved sites qualify, the ordering alone varies. This would be a small purposive study.

If the selected model cannot support a complete engineering claim, retain the scope failure. Never infer that an entire storey was covered from an incomplete scan, or that a previous use proves current occupancy. Provide the unchanged original model and shared task to both designers. Keep the site register, labels and source review private from them.

## Historical second draw

The [second draw](REPEAT.md) used the versioned [SUM4Re LiDAR deposit](https://doi.org/10.5281/zenodo.23808860) by Balado Frías and colleagues and [AccesS BIM and monitoring deposit](https://doi.org/10.5281/zenodo.18414845) by Bezas and colleagues. Both deposit records list [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Preserve original attribution, licence, version, files and a separate description of any changes with the private record. Verify continuing availability and any component-specific restrictions. Download only selected IFCs after reservation. No monitoring, personal, scan or unrelated data enter the exercise.

| Site identity | Published use and identity check |
|---|---|
| anoeta | Transport. [The Spanish pilot lead](https://sum4re.eu/2025/10/17/some-news-from-moyua/) identifies the train station in San Sebastián. |
| jolastokieta | Industrial. The same pilot lead distinguishes the former factory from the train station. Use this site-specific identification over the conflicting summary label. |
| longyearbyen | Housing. [SINTEF](https://www.sintef.no/en/projects/2024/sum4re/) describes the Norwegian residential building. |
| certh-nzeb | Research testbed. [CERTH](https://www.certh.gr/6A6DD09C.en.aspx) describes its working demonstration facility. Check earlier D²EPC exports for the same site. Its domestic layout may resemble housing. |

The use is the facility function described by the pilot owner. Do not infer room loads or occupancy from this label. This is a small comparison with a geographically concentrated pool. The two Spanish sites can both be selected. The Dutch donor and target are excluded because their uses have not been established here.

## Reservation procedure

The December development check revalidated the four published metadata records and replayed the original reservation and initial commitment with `check_draw_receipt.py`. The cumulative history contained 1,090 different IFC byte streams across 25,699 inspections, including repeated scans, nested archives and all six earlier trial fingerprints. The only inaccessible folder was in the old host access probe. The operator receipt identifies it as the isolation test. A corrupt nested ZIP proved to be a 16-byte test fixture. Neither the private histories nor any models belong in the public repository. No fresh site was drawn or transferred for this check.

1. Before locking, store the full versioned deposit metadata objects at `records/RECORD_NUMBER.json` in the private rules directory. Use the exact objects returned by the provider. Check mapped sites, aliases and re-exports against development, earlier trials, references and installer content. Keep a private `site-history.json` keyed by all identities in the active sampler. For every site record a status of `unused`, `prior` or `uncertain` and a non-empty `evidence` note. Only unused sites qualify. Generate `prior.json` with `pilots.inventory` from the previously used raw IFCs, including unpacked archives. A manual provenance check is essential when all identifiers have been regenerated.
2. Include the sampler and the complete review and operator software, protocol, scoring rules, execution parameters and histories in the criteria for `seals.lock_contract`. Seal the verified candidate, original task, hidden change and common references. Record the freeze digest before reservation. Do not repeat a lock to change the result. The random salt in the change commitment supplies entropy to the freeze. The least SHA-256 over the protocol label, freeze and each eligible ordered triple determines the three slots. All uses and sites must differ.
3. Run the first command below exactly once. Keep its digest and the named selection in `sites.json` before any transfer. Place just the three deposited IFCs in a new private folder under their exact original names. The second command checks provider sizes and MD5s, computes SHA-256, compares original roots and wall or space identifiers against each other and the frozen history and locks the evidence to the blind draw. Stop on a conflict or unexplained mismatch. Retain the sample and all failures. Missing rooms or difficult geometry do not justify replacing buildings. Keep the station inputs and survey evidence separate.

```text
python -B next_pilots.py ROOT FREEZE
python -B next_pilots.py ROOT FREEZE --register RESERVATION FOLDER
```

The development check validated both provider metadata objects and all four published file identities without transferring or selecting an IFC. Synthetic tests cover the exclusion of a known site, an unavailable sampler, tampered rights and embargo metadata, substitutions, duplicate reservations, old project identifiers and altered receipts. The operator's raster export also processed 31 first-issue and 35 changed pages of the separate KIT development case. Automatic identity screening is only a precheck. A reviewer must still look for visible clues.

## Historical RETIME selection

Use the publicly available RETIME pilot exports provided by [Guilherme Tassari](https://doi.org/10.5281/zenodo.22125339). See the [project reporting and data management plan](https://cordis.europa.eu/project/id/101147113/results), in particular deliverable D7.4 page 39. Check the deposit metadata and public access before use. No separate redistribution licence is recorded in the deposit metadata examined here. Limit use to private local analysis, withhold models, coordinates, detailed project results, proprietary literature and derivative drawings from public snapshots. Keep only provenance, checksums, aggregate metrics and failures in public records.

Use metadata only until the freeze. Take one education, one social services and one residential building and require three different cities. Only one combination qualifies in the pinned four-file catalogue. This is a small purposive comparison with a single provider. It cannot estimate population performance. Preserve the original filenames, sizes and provider MD5, then calculate SHA-256. Commit the three filenames before transfer. Do not discard buildings due to missing rooms, complexity, poor design results or a failed host run.

Exclude all earlier projects and their re-exports. Check the development checkout, benchmark history, knowledge references, installer and private development runs. In addition to provider and place, compare file bytes, project, site and building GUIDs and overlapping sets of wall or space identifiers. Halt for investigation on any shared root identifier or three matching members. These are conservative identity checks. A model regenerated with new GUIDs still needs a provenance check. Keep all holds. Do not replace a sample.

## Keeping the control usable

For a new trial use a separate study runtime directory outside the candidate installation. Prepare it before the freeze. Keep the control and its sibling `-cpython` directory together for both rounds and all replays.

```text
python -B parity.py INSTALL ARCHIVE RECEIPT CONTROL --prepare
python -B parity.py INSTALL ARCHIVE RECEIPT CONTROL
```

The second command verifies the actual base interpreter paths, Python distribution, packages and control imports. Preserve its output with the private preflight. The standalone interpreter copy includes the runtime licence and excludes bytecode caches. A custom import hook, an unexpected base package, a link, a reused target or a different file digest stops preparation or verification. Reserve enough space for this copy. The activated virtual environment alone still relies on the Python installation named in its configuration.

The independent Windows preparation exercise used the ZIP from `6852f8a7` and a separate new control. It verified 2,818 base files, matched 75 distribution versions and confirmed no control import of BSA. The file inventory digest was `8e7e4a9f89d831f7a7b790bfd93c8db578da97e143219039f7301c7c801ffda7`. During the already frozen exercise an earlier shared base became unavailable during a timed turn. Its absence affected four logged commands. The operator restored the same base and rechecked the libraries and barriers without replacing the attempt or extending the turn. Retain an independence hold on that pair. The new preparation procedure applies to future studies.

### Preserve the CLI used by both sides

Before a new freeze, keep a private local snapshot of the installed Windows desktop CLI in a fresh subdirectory of the host test area outside all stations. Set `$tests` to the Tests directory reported by `bsa storage` and choose a new study folder. From the repository root run

```powershell
$cli = (Get-Command codex.exe).Source
$bundle = Join-Path $tests "study-cli"
python benchmarks/independent-hvac/cli_bundle.py $cli $bundle
```

Include both printed fields (`codex` and `cli_bundle`) in the private `run.json`. Use the copied `codex.exe` for all visibility probes, production turns and anonymous reads. Keep the local executables out of repositories, candidate packages and public receipts. Check both station profiles before the draw. The six executable hashes cover the CLI and neighbouring helpers. They do not pin a remote model service, the launcher application or the Windows installation.

Each production turn checks those files before the sandbox probe and after process exit. It records the dispatch and writes a separate timed process receipt before indexing the deliverables. A missing turn receipt after a dispatch prevents an automatic retry. Preserve the interruption and partial files, count the turn, withhold any unsealed native request and record time uncertainty separately. Do not silently replace a binary or confer an advantage for a failed launch.

## Common conditions

Use [the task](TASK.md) and privately committed change without any supplied space lists, preferred routes or proposed installation points. Use the same reference pack with the weather file, source-labelled cooling, fan and terminal data, indicative study equipment envelopes and operating conditions. No raw manufacturer manuals are republished. The weather is imposed across projects. These are hypothetical retrofit conditions with no representation of actual operating conditions. Engineering acceptance concerns this defined design study. It cannot certify a building for construction or establish site performance.

Run separate ephemeral Codex CLI sessions with the same frozen executable, gpt-6.2-sol and medium effort. Match Python and the control distribution set via parity.py. The augmented entry alone has the committed installed BSA and may use its own SDK, CLI and source. It must actually use the installed system for material engineering work. Disable web, plugins, memories, agent delegation and computer use in both. The control may write code freely within the dedicated job. Neither party gets any shared authoring, design or repair code. Use a fresh private study with isolation.py. Test the denial of the vault and every retired station before each turn. The Windows sandbox allows global read access outside the protected directories. Limit authorized reads to the station, its own allowed installation, normal runtime dependencies and the common licensed API and engine paths. Retain CLI logs, review executed commands, imported files, intervention records and input digests. Any leak or unresolved provenance makes a pair ineligible.

Run cases in numeric order. For each case run label A then B. For the revision reverse the slot order. Use one station at a time. Use up to three production turns per entry in each round. Allow 1,800 seconds of model execution per turn. Allow up to 1,200 seconds of host program time per turn, including launch and exit. A host overrun is a failed attempt and still requires safe shutdown. Include the whole elapsed production and native execution time. Record independent verification and manual access wait separately. If a turn exits with a failure, preserve what exists and use the remaining turns for diagnosis. Never give extra design time based on results. A refusal, timeout or partial issue remains in the record.

Run only the submitted programs after inspection. Use a neutral operator to transport host code. The operator may provide the pyRevitRunner journal, pass native API handles, check path ownership, return unedited results and close the dedicated process. Each entry authors its own models, drawings, analysis and checks. No production work in the other station, no review hints and no repair by the operator. Keep pre-existing sessions untouched. The participant must explicitly account for any failed deliveries. Lock all six initial attempts before disclosing the same change to either entry. Retain each side's own initial sources for the change. Do not permit one side to inspect the other's results.

## Native host requests

Both entries may continue sending their own operator-reviewed `host.py`. The optional array form of `request-host.txt` lets either side request its own Python file in `draft` and lets the installed entry request its permitted delivery executable directly. There is no station-provided BIM author. The command, engineering brief, design scope and decisions belong to the contestant. Do not give either participant a prepared project brief, room register, solution, example command with filled project inputs or the other entry's code.

For every request the operator uses `contest.prepare_command(log, draw_hash)`. This checks the frozen station software, host files, arm, input, request, draft, submission and previous issue. A plain description requires the original `host.py` hash from the turn. The returned argument list excludes the executable. It neither runs software nor approves a request. Inspect the actual programs and files as before. Use the same station interpreter, working directory, environment, neutral transport and host limit. Record any refusal and elapsed time using `record_native` and return the unedited output. Do not pass commands to a shell. A Python request is `["python","-B","draft/job.py"]`. Only reviewed programs may run. The separate operator is still responsible for safety, timing and confirming exit of the job's hosts.

An installed contestant may also request `coordination author-air-network` with its own circuit design under `draft`, the original architecture and a fresh destination under `draft`. This consumes the same host allowance. The intermediate air model provides no separate credit and cannot satisfy the full issue requirement.

The installed CLI form starts with `["bsa","coordination","deliver-hvac", ...]`. The exact original model and a contestant-authored brief in draft are required. The supplied weather, fresh working area in draft and separate handoff under submission must be explicit. Revisions must point to the locked previous package and give the matching receipt. The operator can only append verified executable paths from the frozen configuration. The interpreter runs in isolated mode for the installed entry point. No such production path is available to the control. Both contestants can still write and request their own implementation within the same limits.

For a new lock, verify the frozen study includes the station and request validators, launcher, isolation, seal and visual review sources. Use the frozen harness when collecting requests. Run `python -B -m pytest -q tests/test_host_request.py tests/test_independent_hvac.py tests/test_hvac_pilots.py` to exercise the transport rules on disposable files. This check does not run a contest.

### Check a private Revit launch

For a new freeze, keep Revit process caches below the station's own `scratch` directory. The launcher overrides inherited temp paths for that child process only. A native launcher may otherwise leave Autodesk coordinate-system directory junctions in a submitted draft. The seal rejects such links. Preserve a failed inventory, refuse the unsealed request and record the incident. Do not remove failed attempts, waive the link test or change an active trial's software.

Inspect `transport-result.json` for **each** launch, including when the surrounding host program returned zero. Require a confirmed exit with code zero and `script_returned_without_documents`. A timeout leaves an unconfirmed result. Check the actual process and close only the task's private host after protecting its work. These checks cover transport only. They do not verify authored geometry, schedules or any engineering gate. The test launcher runs an empty-document inspection under a dedicated Revit process when `BSA_TEST_REVIT` and `BSA_TEST_PYREVIT` specify the host and pinned runner. Use `python -m pytest tests/test_hvac_transport.py` with a new test folder in the host work area.

## Anonymous plot and report review

The previous selection above documents a retired trial. Exclude those sites and their other exports from future draws. Keep the original scores and rules. The current `seals.lock_contract` includes the exact visual review source in every new freeze. Keep a separate operator, reviewer and identity key. Do not give the reviewer station access, filenames, native file metadata, execution logs, the alias map or the operator study.

After both round seals the operator runs the following from the frozen harness, using PyMuPDF 1.26.7 and new private directories outside the study.

```text
python visual_review.py prepare ROOT DRAW_SHA REVISION_SHA PREVIEW
python visual_review.py dispatch ROOT PREVIEW_SHA PREVIEW INSPECTION.json PACKET
python visual_review.py lock ROOT PACKET_SHA PACKET FEEDBACK
```

Keep the first digest as PREVIEW_SHA. The operator alone inspects PREVIEW. Work in a copy of `ROOT/private/screen-template.json` named `INSPECTION.json`. For every rendered page keep the relative name and SHA-256. After inspecting the image, replace `pending` with `clear` if it is safe to distribute, `identity` for a possible entrant disclosure or `obscured` for loss of engineering content. Both holds require a nonempty `finding` with location and reason. Check logos, paths, links, author credits, vector lettering, raster images and every mask. Retain legitimate architecture and common product references. A shared project name alone does not identify its designer. Any uncertainty about a party remains a hold.

Run `dispatch` once after inspection. Keep its digest as PACKET_SHA. A held page withholds that document in full. The private records preserve the reason and source binding. Never alter an original or distribute a partial document. The separate reader receives only PACKET. Each delivered image is a byte copy of an inspected image. The six random aliases pair initial and revised pages without revealing production slots. The PNGs omit source metadata. Narrow masks cover recognized tool labels and provenance hashes. Styles and rasterized identities can remain recognizable.

Have a separate reader return `FEEDBACK/<alias>/<phase>/findings.json` for all twelve issues. Set `card` to the exact corresponding `pages.json` object, `identity_observed` to a boolean and `notes` to an object keyed by every PNG name. Each note has a nonempty `finding` and a `status` of `pass`, `fail` or `pending`. When there is a possible participant disclosure set `identity_observed` to true. Include `identity_findings` keyed by the affected PNG names with a brief description and location of each clue. Record the observation without guessing the entrant. A flag blocks independence. Return empty notes for an empty issue. Review geometry, labels, legends, readability, consistency and limitations. An unavailable or incomplete document stays unresolved.

Run `lock` and retain its digest separately. Pass that digest to `seals.lock_review(..., visual=digest)` when combining observed results with private evidence. The lock binds the private screen, both round seals, page hashes and judgments to their exact attempts. It prevents an all-pass decision with missing or unresolved observations. The operator must still verify plot and report coverage against native and source records. Replay older sealed trials only with their own frozen harnesses.

## Independent review

Use a fresh anonymous review record per issue. Keep execution identity and tool provenance separate from engineering review. Use native Revit and AutoCAD reopen, read-only port capture, visual review of all plots and the independent performance checks in [REVIEW.md](REVIEW.md). Trace every segment through two-port bends, including each gravity fall. Record unverified fittings and branches. A passive bidirectional pipe does not relax the directional requirements at a condensate source and receiver. Keep net vertical drops and check local slope independently. No shared production or issue corrections in the review.

Apply the existing materiality rules without change. Preserve all failures and unresolved items, both rounds and the audit record before interpreting the labels. Any unresolved ability to blind or verify identities must be reported. A failed or incomparable trial has no release authority.
