# Regression checks

Use a clean checkout at a fixed commit. Confirm that `bsa.__file__` points to it.
Choose a new output directory under `runs` and keep the source unchanged during execution.

## Run the suite

```powershell
.venv/Scripts/python -X utf8 scripts/run_regression.py --out runs/regression-current
```

Default discovery covers `tests/test*.py`. Use `--pattern` for a subset.
Optional tests still need their own dependencies and host settings.

| File | What to check |
| --- | --- |
| `start.json` | Revision, local changes and source hashes |
| `progress.json` | Last test started or completed and running counts |
| `unittest.log` | Discovery output, stdout, stderr and tracebacks |
| `result.json` | Final counts, skipped cases, failures, elapsed time, log hash and source changes |

Check the process itself if progress stops. Missing final results mean the audit is incomplete.
Count successful tests from `addSuccess` events. One test can have several failed subtests.
Empty discovery, failures and persistent source changes prevent a passing result.
Report skipped tests separately.

## Diagnose a stalled test

```powershell
python -m bsa.check_runner run tests.test_catalogue_iteration tests.test_revit_revision --test-timeout 60 --out runs/pinned-diagnostic
python -m bsa.check_runner verify runs/pinned-diagnostic
```

The [durable runner](DURABLE_CHECKS.md) records test events in `progress.jsonl`.
The optional watchdog covers loading and resets on each test start.
On timeout it prints a Python stack and stops the worker. Inspect the last
started test and the log before attributing a failure to a solver or runtime.
Use `--all` on its own for full discovery.
