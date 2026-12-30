# Check support for a workflow

| Scope | What counts as evidence |
| --- | --- |
| Installation | Run the selected profile and inspect its setup result. A wheel can omit resources included in the source archive. |
| CLI or MCP | Inspect the available commands or query the server catalogue. An available command still needs its declared engine. |
| File exchange | Reopen the saved file and compare objects, quantities and connections with the input. |
| Native delivery | Use the licensed host to reopen the file. Inspect the plotted drawing and confirm its scale. |
| Engineering review | Check assumptions, equipment limits, applicable rules and outstanding items against the project sources. |

## Coverage records

- The [CI profiles](CI_PROFILES.md) separate core tests from optional solver and host checks.
- The [architecture audit](ARCHITECTURE_ACCEPTANCE.md) records a particular candidate.
  Its [regression result](../evidence/architecture-full-regression.json) includes skipped tests.
- The [project revision check](REAL_PROJECT_REVISION.md) covers changes to duct sizing and drawing schedules.
- The [MCP contract test](../platform/MCP_SERVER.md#check-the-server-contract) checks declared routes and input rejection.
  Use the live catalogue for the installed tool set.

Saved GRD and DIALux reports are parsed locally. This does not establish interactive
control of the originating software. Check host licences, runtime paths, plotting
and font configuration separately.
