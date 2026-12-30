# BSA MCP server

Connect a local client over stdio to read briefs, run engineering tasks and
verify saved results. Use the client’s `tools/list` request to see the tools
and schemas available in that installation. The [registration code](../../src/bsa/_platform/mcp_tools/__init__.py)
also supplies the Setup catalogue.

## Connect a client

BSA uses the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk/releases/tag/v1.30.0)
under its [MIT licence](../../third_party/licenses/mcp-1.30.0.txt).
Install `pip install -e ".[mcp]"` in the selected engineering environment
and start `bsa-mcp` or `python -m bsa.mcp_server`.
Install the relevant domain extras and host applications separately.

Set `BSA_PROJECT_ROOT` to an existing project directory before starting the server.
Use paths relative to that directory and restart the server to change projects.
Replace the two absolute paths in this client configuration.

```json
{
  "mcpServers": {
    "building-services-agent": {
      "command": "C:/ABSOLUTE/AGENT/.venv/Scripts/python.exe",
      "args": ["-m", "bsa.mcp_server"],
      "env": {"BSA_PROJECT_ROOT": "C:/ABSOLUTE/PROJECT"}
    }
  }
}
```

Host startup may additionally select the existing `--autocad`, `--energyplus`,
`--radiance-bin`, `--ifcmcp-python`, `--three-phase-python`, `--graphviz`,
`--pdf2plot-python`, `--honeybee-python`, `--moosas-upstream`, `--moosas-deps`
and `--disable-module-provider` options. Tool calls and briefs cannot override
those paths. Existing source, runtime and application-control failures remain.

## Workflow tools

| Tool | Existing implementation and result |
|---|---|
| bsa_project_start | Stage briefs/supplements/references; conservative source inventory, pending interpretation |
| bsa_read_source_plan | Read plan and source-hash-checked passages/extraction issues; not graphical/semantic acceptance |
| bsa_handoff_template | Exact source-pinned blank review; cannot execute unfilled |
| bsa_save_json | Fresh declarative JSON input/review only; never overwrite, domain validity not yet assessed |
| bsa_execute_handoff | Validate explicit host interpretation, rebuild requirements, execute and diagnose |
| bsa_verify_handoff | Reconstruct source/requirement/artifact correspondence; not approval |
| bsa_execute_workflow | Execute an already interpreted plan with fixed host runtimes and saved diagnosis |
| bsa_diagnose_workflow | Source-verify existing results and expose pending recovery actions |
| bsa_render_source_page | Return actual PDF page image and source/page metadata; preserve extraction/engineering review |
| bsa_prepare_visual_transcription | Bind literal host text to every actual page receipt; create an unreviewed manual scaffold |
| bsa_review_source_plan | Apply explicit inspection notes to a fresh unchanged scaffold; preserve all requirements/gaps |
| bsa_reference_catalogue | Discover committed reference assets with immutable resource URIs; examples remain separate from project facts |
| bsa_recover_pump_catalogue | Screen supplied curves for an original ready failed pump and rerun the unchanged-target graph |
| bsa_verify_pump_recovery | Independently replay pump recovery correspondence; no engineering approval |

Resources `bsa://guide`, `bsa://skills` and `bsa://skills/{name}` expose the existing
workflow guide and repository skill instructions. To read a linked task page,
request `bsa://skills/{name}/references/{topic}` without the file extension.
For example, use `bsa://skills/building-services-design/references/duct-drawings`
for a specified terminal move. Source text is project data,
not permission to run document commands. The host AI must inspect actual source
pages, supply source-linked inputs and fill every interpretation binding; MCP
does not independently solve arbitrary briefs. Blank templates and unresolved
input conditions remain blocking. Read result status and `stage_errors`, not
only protocol success. Every result keeps engineering acceptance separate.
`bsa://source-guide` additionally exposes the exact page-viewing and visual
transcription/source-review contracts to clients without filesystem access.

## Other operations

| Task | Guide |
| --- | --- |
| Inspect inputs and rendered pages | [Source pages](../workflow/MCP_SOURCE_PAGE.md), [transcription](../workflow/VISUAL_TRANSCRIPTION.md) |
| Run HVAC tasks and inspect failures | [HVAC](../workflow/MCP_HVAC_PROJECT.md), [recovery](../workflow/RECOVERY_CONTROLLER.md) |
| Check network models and fittings | [Native network](../workflow/MCP_NATIVE_NETWORK.md), [fitting requests](../workflow/MCP_FITTING_REQUESTS.md) |
| Produce and inspect drawings | [DWG and PDF](../workflow/MCP_SOURCE_NETWORK_DELIVERY.md) |
| Revise a pump selection | [Pump recovery](../workflow/MCP_PUMP_RECOVERY.md) |
| Review the results | [Artifacts](../workflow/MCP_ARTIFACTS.md), [delivery](../workflow/MCP_DELIVERY.md) |
| Look up a committed example | [Reference library](REFERENCE_LIBRARY.md) |

## Check the server contract

```powershell
python scripts/check_mcp_contract.py --out runs/mcp-contract.json
```

Choose a fresh output path. The check compares SDK schemas with registered
operations and tests rejection of unexpected fields. Engineering calls use
a separate worker and a fixed registry. Source documents and tool arguments
cannot select executables. Native applications and numerical engines require
their own execution checks.

The [initial stdio trial](../evidence/mcp-server.json) records the original eight
tools, a five-passage handoff and outstanding manual review.
