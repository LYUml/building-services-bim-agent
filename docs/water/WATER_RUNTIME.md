# Check the WNTR runtime

```powershell
.venv/Scripts/python -X utf8 scripts/probe_water_runtime.py --out runs/new-water-runtime-probe.json
```

This probe tests the WNTR import in an isolated process with a 30-second timeout.
It records versions, process output and any explicit Application Control message.
A successful import still requires a separate EPANET run and numerical checks.

## Diagnose an import failure

In a Windows run on 2026-11-11, Application Control blocked WNTR 1.5.0 while
loading `_network_isolation`. The circulation worker produced no pipe flows.
Without flows, the dependent thermal check could not run. Changing pipe size
cannot resolve this import failure.

Record `application_control_block` only when the original worker log confirms
the diagnosis. The workflow verifies the log and its hash before carrying the
block into the recovery action. Retain the failed run and leave security settings
unchanged. Inspect the runtime on the intended host before repeating the analysis.

The [later regression](../evidence/regression-modular-20261111.json) passed all
11 EPANET tests in its recorded environment. A separate EPANET 2.2 water-loop
run passed 12 numerical checks. Both results apply to those runs only.
