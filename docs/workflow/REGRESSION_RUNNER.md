# Retained unittest regression runs

```powershell
.venv/Scripts/python -X utf8 scripts/run_regression.py --out runs/regression-current
```

The default uses the existing stdlib unittest discovery over tests/test*.py.
It does not filter known native failures,enable optional tests,change numerical
criteria,repair packages or alter host policy. Output must be a new directory
under this repository's ignored runs folder. Optional --pattern selects a
narrower filename pattern;such a run is not a full-suite result.

start.json retains revision,tracked changes and SHA256 of tracked files plus
untracked Python/application/test and JSON-contract source. progress.json is an
atomic snapshot of test starts/completions and result counts. unittest.log
captures discovery/test stdout,stderr and verbose results. result.json retains
individual failure/error/skip records,elapsed time,log hash and source changes.
Atomic JSON replacement retries a temporary Windows sharing/access error for a
bounded interval;it does not change permissions or hide persistent IO failures.

passed counts actual unittest addSuccess events. Failure/error events may include
multiple subtests within one invocation;they are not subtracted from invocation
count to invent a pass total. Expected failures and unexpected successes remain
separate. Empty discovery,failed tests or persistent before/after source changes
cannot produce regression_pass=true. A complete result still does not establish
engineering acceptance or prove that skipped capabilities work.

Source hashes detect persistent before/after changes,not every transient change,
runtime dependency byte or executed code path. Freeze development during a full
run and inspect failure traces before assigning a cause. A progress file alone
does not prove that a process remains live;poll the actual execution handle.
If a run terminates without result.json,it has not completed this audit protocol.

Executed runner controls:11 existing module tests pass;an empty pattern is
non-green;a temporary3-test counter probe produces1pass,1skip and2failed-subtest
events without a negative or inflated pass count. Transient/persistent replacement
controls verify bounded retry and preservation of the previous JSON when
replacement cannot complete. These validate reporting only,not a new full
regression. The fresh full run is documented in [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/REGRESSION_MODULAR_20261111.md):
1,136 invocations,1,019 passes,1 failure,13 errors,103 skips;source unchanged.
It is not green. [historical record](https://github.com/LYUml/building-services-agent/blob/9a2563c8015ed5211e51c0a5ccf8ce3d34e2d866/docs/REGRESSION_20261111.md) preserves the previous complete audit.

## Diagnostic watchdog for long full-suite checks

The first all-extras full-regression jobs remained in their test phase for
approximately an hour without a terminal result. Their stdout is a retained
execution log, so job state alone cannot distinguish a slow suite from a
particular test that never returns. The existing jobs were not cancelled or
restarted on that observation.

The durable check runner now also records loading, per-test started/finished and
completed events in progress.jsonl. That file is hashed into new receipts and
retained in CI artifacts. Historical four-artifact receipts remain verifiable
within their original source/interpreter scope. Success still requires a real
tests.json, matching source snapshot, actual process return and observed counts.

The optional host argument `--test-timeout SECONDS` uses CPython's existing
faulthandler watchdog. CI selects 600 seconds, reset at each test start and also
covering initial loading. It emits the real Python stack and exits the worker
if the budget expires. It is not an engineering/solver threshold, test skip or
passing result. Missing final test counts yield worker_incomplete and a failed
check receipt. Default CLI behavior remains unchanged without this argument.
This cannot recover an interrupted test or certify all remaining tests ran.

The failure step prints bounded execution/progress tails; artifacts preserve the
full recorded files. The diagnostic job therefore can identify the last started
test even if a native call stalls. It does not retroactively change older live
jobs or prove why they are slow. Inspect the new actual result before diagnosing.

For a local run that must continue during development, use a separate checkout
at the recorded commit. Confirm that `bsa.__file__` resolves inside that checkout
before starting, especially when using Python from an existing editable install.
Run against synthetic fixtures in that checkout and keep the output under its
`runs` directory. Do not update the checkout while the run is active. This
keeps source-bound recovery tests from correctly rejecting concurrent method edits.

```powershell
python -m bsa.check_runner run tests.test_catalogue_iteration tests.test_revit_revision --test-timeout 60 --out runs/pinned-diagnostic
python -m bsa.check_runner verify runs/pinned-diagnostic
```

Both commands ran in a detached checkout of `5001f64`. The verifier reconciled
14 passing tests, their progress records and the selected source hashes.

Local evidence: 13 check-runner controls pass. A real controlled child sleeps
beyond a one-second watchdog: it exits unsuccessfully with a traceback, retains
loading/started events, and creates no completed test result. Invalid budgets
reject before creating outputs. A normal four-test electrical run under a
30-second watchdog passes with independently verified counts, progress hash and
unchanged sources. Production engines and engineering criteria are unchanged.

## Runtime diagnostics and full regression recovery

Current follow-up: all six domain jobs at 4e5e028 completed successfully,
including the corrected native water smoke/workflows and IFC coordination.
Five core/profile jobs at a6236c3 also passed. Full-regression job 133969615693
is still executing at this checkpoint; no full-suite pass is asserted. The
diagnosis and local results below retain their original historical scope.

Observed remote commit: `68d59697ac27eb892768566e3fe5c0cca5c7f3e6`.
Core run 44057101878 passed all four jobs: Windows core, Ubuntu core,
pure pump-network and coupled MCP integration. Domain run 44057101944 passed
energy, lighting and network; water, IFC and electrical failed.

The electrical job ran broad discovery in a minimal dev environment, producing
414 errors including missing optional packages. Its 19 electrical tests passed.
Electrical checks now explicitly select those tests; full discovery remains in
a separate job installing all declared Python extras. This does not increase
the default user installation. The durable runner accepts fixed `--all`
discovery, rejects mixed selectors and stops before test bodies on load errors.
The full job retains its execution log and integrity receipts as an artifact.

IFC coordination fixtures previously wrote outside the selected workspace.
Two fixtures now use owned runs; no production workspace guard was relaxed.
Four local coordination checks pass. Remote correction remains unverified.

Water failed inside the Linux worker with insufficient retained detail.
The cause remains unresolved. EPANET failure results now include an 8 KiB
diagnostic tail and total byte count, using a shared 64 KiB chunk reader.
Application-control classification still scans the entire log, including
markers crossing chunk boundaries. Failure never becomes a hydraulic result.
The CI water job runs a native smoke case before tests to expose the real trace.
Windows native EPANET smoke remains successful; this proves no Linux result.

Local checks for this change:

- Core command: 71 pass, zero skips, in the existing core-plus-network environment.
  This is not a new clean minimal installation claim.
- Durable-runner suite: 11 pass, including discovery preflight and zero-body failure.
- Runtime diagnostics, policy recovery and coordination group: 9 pass.
- Durable diagnostic execution: 3 pass with successful receipt verification.
- Full-profile collection: 1,841 collected instances, no load errors, zero test
  bodies executed. This is collection evidence, not a full-suite pass.

No release, course design change or user acceptance is asserted. Next remote
results must resolve water diagnostics and establish the full-profile baseline.

### Follow-up: diagnosed missing water dependency

At commit `5f9deae`, water job 133968878210 now exposes the actual startup
trace: WNTR 1.5.0 imports `six` in `wntr/epanet/io.py`, but does not declare it
in installed Requires-Dist metadata. The clean Ubuntu environment therefore
raises `ModuleNotFoundError: No module named 'six'` before hydraulic execution.
The water extra now explicitly pins `six==1.17.0`, matching the existing
successful Windows runtime. This repairs dependency declaration; corrected
Linux hydraulic execution still requires remote evidence. Electrical job
133968878643 passed its full selected workflow at the same commit.

An isolated setuptools wheel build succeeded: 1,024,095 bytes, 351 entries.
It contains Python package files and metadata, without repository resource
trees. It is an audit artifact, not an accepted standalone distribution:
resource resolution and clean wheel execution still require work. An initial
non-isolated attempt failed because the development environment has no
setuptools backend; the isolated build supplied its declared build dependency.
