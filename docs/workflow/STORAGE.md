# Work directories and cleanup

Run `bsa storage` to display the work root and the number of remaining scratch directories. This command only inspects the filesystem. The default root is `~/Desktop/BSA-Work`. A host can set `BSA_WORK_ROOT` to a dedicated absolute local path before starting BSA. Avoid junctions, cloud redirects and long paths on Windows.

### After moving a checkout

If the desktop points to another disk, select the **physical** work directory
before running Setup or the CLI. In PowerShell, for example, use
`$env:BSA_WORK_ROOT = 'E:\Work\BSA-Work'` with your own dedicated path.
Check `bsa storage` in the same shell. Setup saves this path in the project MCP
profile. Configure the same variable in the launching environment for future
CLI sessions. Do not pass a junction as the work root.

Install a fresh environment from the new source location. For a development
checkout, [refresh the project profile](../platform/CODEX_LOCAL_SETUP.md)
from that environment and verify it with `bsa doctor --mcp-config .codex/config.toml`.
Recheck the original project data location and optional executable paths.
Reconnect the project MCP server to load the changed profile. Keep prior
receipts and source archives intact.

| Location | Ownership and lifetime |
| --- | --- |
| Temp | Each CLI job, Setup invocation and MCP worker creates a separate short directory. Its temporary files and pip downloads are removed on normal exit, errors and keyboard interruption. |
| Runs | With no project selected, a fresh Setup chooses a separate subdirectory per installation for drawings and its MCP data. Preserve issued files and reports. |
| Tests | The clean-release benchmark creates a unique installation here when no output directory is given. It preserves the logs, issued files and verification evidence. |
| Archive | Retained studies, release checks and comparison records from a local migration. The optional path index stays on that computer. |
| Runtime | Tools still needed by archived studies and the private Python interpreter downloaded by Setup when Python 3.12 is unavailable. Keep it in place for dependent installations. Optional [MOOSAS](../bim/MOOSAS.md) hosts occupy a versioned `moosas-*` subdirectory. The installer preserves previous releases. |
| Explicit project or output | Project selection and caller-specified output paths take precedence. BSA never recursively retires a project directory. |

A host-launched MCP server uses its existing configuration until refreshed. Standalone developer scripts must opt in. For a local test, create disposable files inside `with work_area.scratch() as job` and pass `env={**os.environ, **work_area.environment(job)}` to child processes. Wait for them to exit before leaving the context. Keep evidence in a separate directory under `work_area.tests()`. Use `work_area.command()` only for a single-process CLI entry point. It temporarily changes process-wide environment variables.

### Historical paths

After a local migration, `bsa storage --resolve "<old absolute path>"` prints the
existing location of a file or directory from a historical record. This read-only
lookup uses the host's `Archive/locations.json` under the work root. It maps old
absolute directory names to paths relative to the work root. A more specific
directory takes priority. Missing files, symbolic links and junctions fail the lookup. Keep signed
records intact and check the artifact digest before relying on the moved file.

### Third-party tests

Run trusted upstream tests from the local CLI. The default job lives under `~/Desktop/BSA-Work/Temp`.

```powershell
bsa test-upstream revit-testrunner
bsa test-upstream pytest --source .\tools\trusted-checkout
```

The pytest command copies committed files from the checkout's HEAD and uses the current Python environment. Install its test dependencies there first. The offline [Revit.TestRunner tests](https://github.com/geberit/Revit.TestRunner/tree/6cd268d32e56f309d2a4c02a21ad452273827843) use the pinned commit from `tools/revit-testrunner-review` or a checkout supplied via `--source`. They require the .NET 10 SDK and locally cached NuGet dependencies. They skip the deliberately failing TryOutTest examples and do not launch Revit.

Both commands run in a private copy with a disposable profile, temp directory and package caches. BSA redirects two fixed Windows paths in the Revit.TestRunner copy and checks staged scripts and project files for known drive-root paths before launch. The job is cleaned on success, failure or keyboard interruption. Save any required evidence separately. A forced termination or file lock can leave a job behind.

This redirects paths for cooperative tools. It cannot block arbitrary file access, including runtime-generated absolute paths. For a new suite, use `with upstream_tests.isolated_test() as (job, env)`, stage its code under `job`, review fixed output paths and pass the staged directory as `cwd` and the supplied `env` to every child. Wait for every child before leaving the context.

### Clean installation checks

```powershell
python benchmarks/whole-floor/clean_release.py .\release.zip --sha256 $digest
```

After the native acceptances succeed, this default path retires the generated Python environments, web-ifc, EnergyPlus downloads, pyRevit runner and isolated test profile's BSA and Horizun runtime directories. The regular Setup installation remains usable. Failed checks keep their installation and logs. Use `--keep-runtime` for a follow-on comparison. An explicit fresh `--out` retains its installation by default for downstream replays. Add `--retire-runtime` at launch when this check is the last consumer. No flag can target an existing installation for removal.

In the default disposable installation only, the benchmark also rechecks the original ZIP digest and removes matching extracted source copies. Changed files, newly created files and the original ZIP remain. An explicit output directory keeps its source tree even with `--retire-runtime`.

### HVAC review packages

After a successful native floor issue, BSA discards the private mechanical input copy only if the source or previous issue is still intact. It keeps the issued RVT and its architectural link together. Set `BSA_KEEP_ENERGY_RAW=1` to retain the input copy as well.

With the default work directory, `bsa coordination deliver-hvac` and `bsa_deliver_hvac` verify the published package after host readback. They then retire byte-identical staging copies, including matching model copies created for reopening. They also retire unchanged generated AT families logged during model creation and identified in the reopened model. The published package, readback receipts, diagnostics, other files and failed attempts remain. The returned `cleanup` counts refer to staging files and their logical byte sizes. A changed package triggers a hold before cleanup.

Use an explicit `--work` or MCP work directory to retain staging for downstream tests. Setting `BSA_KEEP_ENERGY_RAW=1` also preserves staging. Standalone packaging and verification never remove the original issue. No process scans old projects for deletion.

### Simulation evidence

The independent room replay compares every hourly trace with the issued SQL. It retains `replay.json`, engine logs and diagnostics. Use `--keep-raw` on `replay_room_series.py` to keep all rerun files. The independent package checker accepts a retired reopen copy only with the original package digest, matching published model, readback receipt and host capture.

New BSA design-day, annual and room-air EnergyPlus calculations check the successful run's SQL digest before retiring unreferenced ESO and MTR streams and generated BND, MDD, MTD, RDD and SHD files. Inputs, SQL, diagnostic logs, reports and failure data remain. On Windows BSA requests transparent filesystem compression for large SQL and weather copies, including copies written into HVAC review packages. Set `BSA_KEEP_ENERGY_RAW=1` before running if another program needs raw streams or compression is undesirable. Verification of existing runs never invokes housekeeping.

If Autodesk still holds a temporary file, BSA retries briefly and removes other disposable files. Subsequent jobs retry only empty Autodesk lock files in explicitly retired job directories. An abrupt termination, a different open handle or a linked directory may leave files for manual inspection. No scheduled sweep or automatic cleanup by age is installed. BSA does not move older archives, erase shared application caches, change host permissions or relocate the native application's own storage.


## Optimization simulation retention

New optimization and distribution studies keep the baseline, selected design
and issued distribution alternatives in their original form. Shared annual
jobs used by these designs also stay unpacked. After selection and before
writing the study manifest, BSA packs the other indexed annual and room-air
jobs' SQL, EPW, IDF and OSM files into each candidate's `native.zip`.
It checks each member against the original SHA-256 inventory before removing
the loose files. Reports, logs, hourly tables, decisions and evidence hashes
remain accessible. An interrupted study without a manifest is incomplete.

Independent replay still needs these native observations and model inputs.
BSA reads one archived candidate per worker in private scratch space and
removes that copy on exit. Allow space for the full search before selection.
Verification never cleans an existing study. Failed simulations and studies
without a selection keep their diagnostics. Set `BSA_KEEP_ENERGY_RAW=1`
before starting a study for external tools that require loose native files.
