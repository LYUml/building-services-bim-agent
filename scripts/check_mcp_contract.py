"""Audit the actual SDK catalogue against source routes; executes no engineering."""

import argparse
import ast
import asyncio
import hashlib
import json
import sys
from pathlib import Path

from bsa.host_runtime import OPTIONS, PATH_ARGUMENTS
from bsa.mcp_worker import OPERATIONS

from bsa import mcp_server, workspace

# These tools execute in the protocol process. Only the two fixed catalogues
# are read-only and argument-free. All engineering routes use the worker.
DIRECT_TOOLS = {
    "bsa_list_coordination_tools": True,
    "bsa_list_drawing_references": True,
    "bsa_save_json": False,
}
HOST_FIELDS = (
    OPTIONS
    | {key.replace("-", "_") for key in PATH_ARGUMENTS}
    | {
        "execute_options",
        "command",
        "executable",
        "python",
    }
)


def worker_routes(node):
    operations = set()
    for call in ast.walk(node):
        if not isinstance(call, ast.Call):
            continue
        if not (
            isinstance(call.func, ast.Name)
            and call.func.id == "invoke"
            or isinstance(call.func, ast.Attribute)
            and call.func.attr == "invoke"
        ):
            continue
        if (
            not call.args
            or not isinstance(call.args[0], ast.Constant)
            or not isinstance(call.args[0].value, str)
        ):
            raise ValueError(f"Literal worker operation required in {node.name}")
        operations.add(call.args[0].value)
    return sorted(operations)


def declarations(groups):
    """Inspect the same trusted groups used to construct the server."""
    routes, resources, owners, uris = {}, {}, {}, {}
    for group in groups:
        source = Path(group.__file__)
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                    continue
                kind = decorator.func.attr
                if kind not in {"tool", "resource"}:
                    continue
                if node.name in owners:
                    raise ValueError(
                        f"Duplicate MCP declaration {node.name} in {owners[node.name]} and {group.__name__}"
                    )
                owners[node.name] = group.__name__
                if kind == "resource":
                    uri = ast.literal_eval(decorator.args[0])
                    if uri in uris:
                        raise ValueError(f"Duplicate MCP resource URI {uri}")
                    uris[uri] = node.name
                    resources[node.name] = worker_routes(node)
                else:
                    routes[node.name] = worker_routes(node)
    return routes, resources, owners, uris


async def audit():
    from bsa import mcp_tools

    source = Path(mcp_server.__file__)
    routes, resources, owners, uris = declarations(mcp_tools.GROUPS)
    sources = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(Path(mcp_tools.__file__).parent.glob("*.py"))
    }
    all_operations = set().union(*routes.values(), *resources.values())
    if all_operations != OPERATIONS:
        raise ValueError(
            f"MCP routes and fixed worker whitelist differ. "
            f"Unregistered routes {sorted(all_operations - OPERATIONS)}. "
            f"Unused workers {sorted(OPERATIONS - all_operations)}"
        )
    direct = {name for name, operations in routes.items() if not operations}
    if direct != DIRECT_TOOLS.keys():
        raise ValueError(
            f"Direct MCP tools differ from the reviewed set: {sorted(direct ^ DIRECT_TOOLS.keys())}"
        )
    server = mcp_server.create_server()
    tools = await server.list_tools()
    if [tool.name for tool in tools] != list(routes):
        raise ValueError("SDK tool catalogue differs from source declarations or registration order")
    listed = {str(r.uri): r.name for r in await server.list_resources()}
    listed.update({str(r.uriTemplate): r.name for r in await server.list_resource_templates()})
    if listed != uris:
        raise ValueError("SDK resource catalogue differs from source declarations")
    rows = []
    for tool in tools:
        schema = tool.inputSchema
        if schema.get("additionalProperties") is not False:
            raise ValueError("Tool permits unknown top-level fields")
        if HOST_FIELDS.intersection(schema.get("properties", {})):
            raise ValueError(f"{tool.name} accepts host runtime overrides")
        if tool.annotations is None or tool.annotations.destructiveHint is not False:
            raise ValueError("Tool mutation contract missing")
        if tool.name in DIRECT_TOOLS:
            read_only = DIRECT_TOOLS[tool.name]
            if tool.annotations.readOnlyHint is not read_only:
                raise ValueError(f"{tool.name} changed its reviewed mutation contract")
            if read_only and schema.get("properties"):
                raise ValueError(f"{tool.name} must remain an argument-free catalogue")
        try:
            await server.call_tool(tool.name, {"__bsa_contract_unknown__": True})
        except ValueError as exc:
            if "Unknown tool argument fields" not in str(exc):
                raise
        else:
            raise ValueError("Unknown field reached tool dispatch")
        rows.append(
            dict(
                name=tool.name,
                worker_operations=routes[tool.name],
                read_only=tool.annotations.readOnlyHint,
                description=tool.description,
                input_schema=schema,
            )
        )
    return dict(
        schema="bsa.mcp-contract-audit/1",
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        python=sys.version.split()[0],
        sdk_version=mcp_server.SDK_VERSION,
        tools=rows,
        tool_count=len(rows),
        worker_operation_count=len(OPERATIONS),
        registration_sources=sources,
        declaration_modules=owners,
        resource_worker_operations=resources,
        exact_route_coverage=True,
        unknown_fields_rejected=True,
        host_runtime_fields_excluded=True,
        direct_read_only_catalogues=sorted(name for name in direct if DIRECT_TOOLS[name]),
        direct_operation="bsa_save_json: fresh declarative JSON only; downstream validation required",
        scope="SDK catalogue, source routes and actual unknown-field rejection; no valid engineering calls, UI connection or native execution",
        design_accepted=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    out = Path(parser.parse_args().out).resolve()
    if not out.is_relative_to(workspace.ROOT / "runs") or out.exists():
        raise ValueError("Fresh repository runs output required")
    result = asyncio.run(audit())
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    print(json.dumps({k: v for k, v in result.items() if k != "tools"}, indent=2))
