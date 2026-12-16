"""Audit the actual SDK catalogue against source routes; executes no engineering."""
import argparse
import ast
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from bsa import mcp_server,workspace
from bsa.mcp_worker import OPERATIONS


# These tools execute in the protocol process. Only the two fixed catalogues
# are read-only and argument-free. All engineering routes use the worker.
DIRECT_TOOLS = {
    'bsa_list_coordination_tools': True,
    'bsa_list_drawing_references': True,
    'bsa_save_json': False,
}


async def audit():
    source=Path(mcp_server.__file__)
    tree=ast.parse(source.read_text(encoding='utf-8'))
    routes = {}
    resources = {}
    all_operations = set()
    for node in ast.walk(tree):
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
        decorators=[d.func.attr for d in node.decorator_list
                    if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute)]
        operations=sorted({call.args[0].value for call in ast.walk(node)
            if isinstance(call,ast.Call) and isinstance(call.func,ast.Name)
            and call.func.id=='invoke' and call.args and isinstance(call.args[0],ast.Constant)})
        if 'tool' in decorators or 'resource' in decorators:
            all_operations.update(operations)
        if 'resource' in decorators:
            resources[node.name] = operations
        if 'tool' in decorators:routes[node.name]=operations
    if all_operations != OPERATIONS:
        raise ValueError(
            f'MCP routes and fixed worker whitelist differ. '
            f'Unregistered routes {sorted(all_operations - OPERATIONS)}. '
            f'Unused workers {sorted(OPERATIONS - all_operations)}'
        )
    direct = {name for name, operations in routes.items() if not operations}
    if direct != DIRECT_TOOLS.keys():
        raise ValueError(f'Direct MCP tools differ from the reviewed set: {sorted(direct ^ DIRECT_TOOLS.keys())}')
    server=mcp_server.create_server()
    tools=await server.list_tools()
    if {tool.name for tool in tools}!=set(routes):raise ValueError('SDK tool catalogue differs from source declarations')
    rows=[]
    for tool in tools:
        schema=tool.inputSchema
        if schema.get('additionalProperties') is not False:raise ValueError('Tool permits unknown top-level fields')
        forbidden={'autocad','energyplus','radiance_bin','pdftoppm','report_font','execute_options','command','executable','python'}
        if forbidden.intersection(schema.get('properties',{})):raise ValueError('Tool accepts host executable override')
        if tool.annotations is None or tool.annotations.destructiveHint is not False:raise ValueError('Tool mutation contract missing')
        if tool.name in DIRECT_TOOLS:
            read_only = DIRECT_TOOLS[tool.name]
            if tool.annotations.readOnlyHint is not read_only:
                raise ValueError(f'{tool.name} changed its reviewed mutation contract')
            if read_only and schema.get('properties'):
                raise ValueError(f'{tool.name} must remain an argument-free catalogue')
        try:
            await server.call_tool(tool.name,{'__bsa_contract_unknown__':True})
        except ValueError as exc:
            if 'Unknown tool argument fields' not in str(exc):raise
        else:raise ValueError('Unknown field reached tool dispatch')
        rows.append(dict(name=tool.name,worker_operations=routes[tool.name],
            read_only=tool.annotations.readOnlyHint,description=tool.description,
            input_schema=schema))
    return dict(schema='bsa.mcp-contract-audit/1',source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        python=sys.version.split()[0],sdk_version=mcp_server.SDK_VERSION,
        tools=rows,tool_count=len(rows),worker_operation_count=len(OPERATIONS),
        resource_worker_operations=resources,
        exact_route_coverage=True,unknown_fields_rejected=True,host_runtime_fields_excluded=True,
        direct_read_only_catalogues=sorted(name for name in direct if DIRECT_TOOLS[name]),
        direct_operation='bsa_save_json: fresh declarative JSON only; downstream validation required',
        scope='SDK catalogue, source routes and actual unknown-field rejection; no valid engineering calls, UI connection or native execution',
        design_accepted=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',required=True)
    out=Path(parser.parse_args().out).resolve()
    if not out.is_relative_to(workspace.ROOT/'runs') or out.exists():raise ValueError('Fresh repository runs output required')
    result=asyncio.run(audit());out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k!='tools'},indent=2))
