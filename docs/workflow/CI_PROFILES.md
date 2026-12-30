# CI profiles

The [core workflow](../../.github/workflows/core.yml) checks dependency boundaries and individual installation profiles.
The [domain workflow](../../.github/workflows/check.yml) runs discipline tests and full regression separately.
Use the job definitions for the exact packages, Python versions and commands.

| Question | Check |
| --- | --- |
| Has an import crossed a module boundary? | [Architecture](ARCHITECTURE.md) |
| Can the installation discover the expected tools? | [MCP contract](../platform/MCP_SERVER.md#check-the-server-contract) |
| Can a client render a recorded PDF? | The MCP integration job uses a public fixture and Poppler. It checks page shape, pixels, file hashes and rejection of invalid paths or stale records. |
| Did a numerical or host integration actually run? | Check the corresponding domain job, prerequisites, skipped tests and native logs. |
| Did the whole suite finish? | Check the [regression record](REGRESSION_RUNNER.md) and final process status. |

The [local setup and transport trial](../evidence/self-contained-core-ci.json)
covers the recorded environment. A PDF transport check cannot establish native
CAD delivery or visual acceptance.
