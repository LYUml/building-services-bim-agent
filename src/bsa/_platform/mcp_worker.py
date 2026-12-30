"""Fixed JSON-only worker for MCP calls; no protocol threads/native imports mix."""
import contextlib
import importlib
import json
import os
from pathlib import Path
import sys
from .source_refs import file_hash as digest
from .module_contract import read_json


def read_source_plan(plan):
    from . import workflow
    path=Path(plan).resolve();source=read_json(path);before=digest(path)
    documents=workflow.plan_documents(path.parent,source)
    if digest(path)!=before:raise ValueError('Plan changed during source reading')
    return dict(plan=source,plan_sha256=before,documents=documents,semantic_completeness='not_assessed',design_accepted=False)


# Fixed allowlist of trusted operations. Resolve only the
# selected module inside the worker, never import every optional native engine
# to initialize the protocol or perform an unrelated read.
OPERATIONS=frozenset('bsa.'+module+'.'+name for module,names in {
    'ifc_openings':'run inspect',
    'ifc_opening_sections':'check', 'ifc_opening_ids':'run',
    'coordination_tools':'rooms providers run_provider', 'hydro_estimate':'estimate', 'fitting_detail':'process',
    'revit_hvac_placement':'run','revit_terminal_link':'run',
    'revit_floor':'graph','revit_storey_mcp':'run','floor_branches':'plan','floor_network_check':'check','floor_network_sheet':'run',
    'terminal_product':'run', 'report_sheets':'fan lighting','storey_schedule':'run','storey_connections':'compare',
    'public_floor':'issue', 'storey_issue':'run',
    'air_survey':'survey',
    'spatial_review.review':'run read_bcf',
    'split_system.field':'run',
    'plant.bank_measurements':'run',
    'plant.routed_measurements':'run',
    'split_system.air_log':'run',
    'split_system.wind_option':'run',
    'split_system.ifc_survey':'run',
    'roomair.design':'run','roomair.issue':'run','roomair.transmittal':'run verify',
    'plant.design':'run','plant.issue':'run','plant.bank_review':'run',
    'field.design':'run',
    'field.issue':'run',
    'residential_design':'design',
    'residential_issue':'run',
    'air_design_review':'run', 'air_design_capture':'run', 'air_floor_issue':'run',
    'project_start':'start', 'engineering_handoff':'template run verify',
    'workflow':'execute', 'workflow_status':'diagnose', 'source_page':'run',
    'visual_transcription':'prepare', 'source_review':'run',
    'reference_library':'catalogue read', 'pump_catalogue_iteration':'run verify',
    'artifact_access':'index read render_page', 'delivery':'template assess',
    'recovery_controller':'run verify', 'hvac_package_access':'prepare run inspect',
    'mcp_worker':'read_source_plan',
    'network_analysis_access':'run_network run_fittings inspect list_requests read_request run_delivery inspect_delivery',
    'tag_delivery_access':'run inspect',
    'pressure_ledger_access':'run inspect list_gaps read_outlet',
    'drawing_access':'run inspect inspect_revision_readback',
    'revit_services':'run',
    'plant.reconcile':'run','plant.connect':'run','plant.routed_issue':'run','plant.routed_delivery':'run',
    'revit_connectivity':'run',
    'revit_automation_reopen':'verify',
    'revit_request':'prepare',
    'revit_route_schedule':'run',
    'revit_file_metadata':'inspect',
    'dwg_readback':'run',
    'fds_temperature':'run verify',
    'openfoam_history':'review_project verify_project',
    'openfoam_transient':'review_pressure_project verify_pressure_project',
    'ifc_port_inventory':'run',
    'model_exchange':'run verify',
    'moosas_runtime':'status',
    'moosas_study':'run verify',
    'moosas_daylight':'run verify',
    'daylight_year':'run verify',
    'design_search_workflow':'run verify',
    'building_design_workflow':'run verify',
    'optimization.decision':'reselect',
    'model_adapters.catalogue':'formats',
    'model_conversion':'run verify',
    'envelope_review':'run verify',
    'routing_review':'run verify',
    'coordination_book':'run verify',
    'plan_review':'run verify',
    'glazing_review':'run verify',
    'dwelling_delivery':'run verify',
    'dwelling_delivery.layout':'run verify',
    'ifc_port_bcf':'run verify_export',
    'delivery_archive':'verify_archive',
    'air_terminal_review':'review',
    'duct_flow_labels':'run',
    'three_phase_drawing':'verify_contacts',
    'changes.access':'checkpoint inspect',
    'knowledge.cases':'extract inspect verify',
    'knowledge.case_search':'find',
    'knowledge.case_quality':'audit',
    'knowledge.case_admission':'admit',
    'knowledge.case_samples':'sample',
}.items() for name in names.split())


def resolve(operation):
    if operation not in OPERATIONS:raise ValueError('Fixed registered engineering call required')
    module,name=operation.rsplit('.',1)
    return getattr(importlib.import_module(module),name)


def main(response_file=None):
    try:
        request=json.load(sys.stdin)
        if not isinstance(request,dict) or set(request)!={'operation','args','kwargs'} or request['operation'] not in OPERATIONS or not isinstance(request['args'],list) or not isinstance(request['kwargs'],dict):
            raise ValueError('Fixed registered engineering call required')
        if request['operation']=='bsa.workflow.execute':request['args']=[Path(p) for p in request['args']]
        options=request['kwargs'].get('execute_options',request['kwargs'])
        for key in ('energyplus','autocad','radiance_bin','ifcmcp_python','three_phase_python','graphviz','pdf2plot_python','honeybee_python'):
            if options.get(key) is not None:options[key]=Path(options[key])
        from .verification_scope import operation_scope
        with contextlib.redirect_stdout(sys.stderr),operation_scope(enabled=os.environ.get('BSA_DISABLE_AUDIT_MEMO')!='1'):
            value=resolve(request['operation'])(*request['args'],**request['kwargs'])
        result=dict(ok=True,value=value)
    except ModuleNotFoundError as exc:
        from .cli_errors import missing_dependency
        detail=missing_dependency(exc)
        result=dict(ok=False,error='ModuleNotFoundError: '+detail['message'],error_kind='missing_dependency',missing_module=detail['missing_module'],suggested_extra=detail['suggested_extra'])
    except Exception as exc:result=dict(ok=False,error=type(exc).__name__+': '+str(exc))
    encoded=json.dumps(result,ensure_ascii=False,allow_nan=False)
    if response_file is None:print(encoded)
    else:
        # This fresh private path is supplied by the parent, never by a document.
        # Native C/C++ stdout bypasses contextlib.redirect_stdout; keep results
        # on a dedicated channel instead of trying to parse mixed native logs.
        with Path(response_file).open('x',encoding='utf-8') as stream:stream.write(encoded)
    return 0 if result['ok'] else 2


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--response-file',type=Path)
    raise SystemExit(main(parser.parse_args().response_file))
