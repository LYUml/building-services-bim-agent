"""Discover task-level drawing tools and invoke existing model and geometry providers."""
import argparse
import json
from importlib import import_module
from pathlib import Path
from pkgutil import iter_modules

from . import workspace


def catalogue():
    rows = [
        ('optimize design and control','bsa optimize --out','bsa_optimize_design','decision policy and model, annual catalogue and weather as applicable','evaluated candidates, hard failures, Pareto alternatives and replayed selection'),
        ('recalculate design alternatives','bsa optimize --verify','bsa_verify_optimization','original study inputs and saved directory','artifact checks, recalculated performance and decision replay'),
        ('change optimization priorities','bsa reselect','bsa_reselect_design','saved study and decision file','choice among existing admissible trials under revised objectives and extra limits'),
        ('index an authorized BIM case','bsa knowledge case-extract','bsa_extract_model_case','RVT and optional linked architecture or IFC, project key and source rights','private room, network and native sheet records'),
        ('index a community example','bsa knowledge case-sample','bsa_load_public_model_case','pinned public sample key','local case and original model digest'),
        ('find reference rooms','bsa knowledge case-find','bsa_find_model_cases','case library, target case and room UID or number','cross-project references with differences and exclusions'),
        ('inspect case evidence','bsa knowledge case-inspect','bsa_inspect_model_case','case and section','room, sheet, terminal or network records'),
        ('verify source integrity','bsa knowledge case-verify','bsa_verify_model_case','case directory','original and extracted file hashes'),
        ('audit a model case','bsa knowledge case-audit','bsa_audit_model_case','case directory','attribution and reasons for unresolved room associations'),
        ('admit reviewed air design','bsa knowledge case-admit','bsa_admit_air_case','saved native capture, air brief and local attribution','only the passing rooms with replayable engineering evidence'),
        ('issue or revise a connected air floor','bsa coordination issue-air-floor','bsa_issue_air_floor','floor order, source RVTs and optional prior issue','saved native correction, refreshed plan and schedules, reopened RVT and DWGs'),
        ('reopened supply-air design review','bsa coordination review-air-design','bsa_review_air_design','project duty and access brief and native case directories','per-terminal duty, physical paths, placement, route and pressure comparison'),
        ('native design review observation','bsa coordination capture-air-design','bsa_capture_air_design','saved mechanical RVT and architectural link','private reopened physical port, room, ceiling-top and native length observations'),
        ('whole public sales floor and new VAV branches','bsa coordination issue-office','bsa_issue_public_vav_floor','source sales model and architectural link, or the pinned public archive','native VAV branches, storey plan, room areas, schedules and reopened drawings'),
        ('model-bound editable storey issue','bsa coordination issue-storey','bsa_issue_revit_storey','mechanical RVT, local links and checked storey member selection','reopened native plans, schedules and titled DWGs'),
        ('lighting report to editable results sheet','bsa coordination lighting-sheet','bsa_draw_lighting_results','saved DIALux report, two physical pages and room/scene header','editable room dimensions, named surfaces, illuminance, uniformity and power density'),
        ('manufacturer fan performance drawing','bsa coordination fan-curves','bsa_draw_fan_curves','TCF M300 catalogue PDF','six calibrated speed curves, CSV and editable log-scale fan sheet'),
        ('wall openings','bsa ifc-openings run','bsa_author_ifc_openings','issued IFC4 + requests CSV','revised IFC4, schedule, dimensioned wall sheets'),
        ('independent wall sections','bsa ifc-openings sections','bsa_section_ifc_openings','issued IFC4, requests, revised issue and tolerance','web-ifc cross-sections and contour residuals'),
        ('issued IFC properties','bsa ifc-openings ids','bsa_audit_opening_ids','opening issue and requested properties','buildingSMART IDS and IfcTester audit'),
        ('IFC property editing and projection','bsa workflow','bsa_execute_workflow','ifc_metadata task with an issued pump property patch','IfcMCP inventory, revised IFC, source-derived pipe elevations'),
        ('duct fitting details','bsa coordination fitting','bsa_make_fitting_detail','local fitting dimensions, section offset and source','hollow CadQuery STEP/BRep and dimensioned collar elevations'),
        ('room boundaries','bsa coordination rooms','bsa_recognise_room_boundaries','source-bound surface or IFC room recognition request','MOOSAS polygons in source coordinates, areas and heights'),
        ('base drawings and coordinated equipment','bsa workflow','bsa_execute_workflow','base_overlay task, selected CAD and devices','layered DXF, optional DWG and fixed-scale PDF'),
        ('independent DWG inventory','bsa dwg-readback','bsa_read_dwg_inventory','saved DWG and optional reference DXF','ACadSharp entity identities, supported geometry and difference report'),
        ('sheet layouts, labels and system schematics','bsa drawing run','bsa_draw_document','drawing-layout, drawing-labels or drawing-graph recipe','packed views, allocated callouts or editable topology drawing'),
        ('airflow annotation','bsa delivery verify-duct-flow-labels','bsa_verify_duct_flow_labels','saved DXF, flow source and layer binding','tag-to-centreline and flow audit'),
        ('diffuser product schedules','bsa coordination terminal-product','bsa_verify_terminal_product','selection.json and the corresponding native manufacturer PDFs','issued A4 HV-02 editable DXF, fixed plot window, seven native report checks per mark and source-indexed selection table'),
        ('IFC port issues','bsa ifc-port-bcf','bsa_export_ifc_port_bcf','saved IFC and positional tolerance','BCF 3 archive, components and camera views'),
        ('air terminal placement','bsa revit-prepare-hvac-placement','bsa_review_revit_hvac_placement','floor export, point proposals and optional RVT/type mapping','placement review and model-bound native rehearsal'),
        ('native Revit air terminal and duct','bsa coordination revit-terminal','bsa_connect_revit_terminal','reviewed working RVT, placement and approved straight duct basis','native family, duct and reciprocal connector readback'),
        ('whole-storey native MCP inventory','bsa coordination read-storey','bsa_read_revit_storey','active RVT path, its Revit PID, level name and optional architectural link title','native room and space census, section parameters, duct and terminal connections'),
        ('whole-storey duct and terminal schedule','bsa coordination storey-schedule','bsa_draw_revit_storey_schedule','native storey inventory and the corresponding saved RVT','editable sheets with native sections, duties, hydraulic diameters and velocities'),
        ('whole-storey HVAC connection changes','bsa coordination storey-connections','bsa_compare_revit_storey_connections','two complete native storey observations and a connector-position tolerance in mm','added or missing peers, moved ports, pre-existing offsets and references outside the selected floor'),
        ('native floor inventory and VAV branches','bsa coordination floor-graph','bsa_prepare_native_floor_graph','working RVT, selected architectural link, optional reviewed branch plan','manual native Dynamo graph and saved room, host-face and connector readback'),
        ('linked rooms to two-outlet VAV branches','bsa coordination floor-plan','bsa_plan_native_floor_branches','native floor inventory, issued room duties and native family mapping','MOOSAS boundary checks and source-bound device and route plan'),
        ('reopened native floor verification','bsa coordination floor-check','bsa_check_native_floor','original native inventory, reopened inventory, source duties and saved RVT','preserved elements, reciprocal HVAC topology, linked ceiling support, sizes and flow reconciliation'),
        ('native duct sizes and flows to DWG','bsa coordination floor-sheet','bsa_draw_native_floor_sheet','original and reopened floor records, issued duties and saved RVT','editable 1:50 HVAC plan, native duct and diffuser schedule and measured AutoCAD plot'),
        ('native electrical connections','bsa delivery verify-three-phase-contacts','bsa_verify_three_phase_contacts','saved schematic, network and electrical study','bus and circuit contact report'),
        ('residential water sizing','bsa hydro-cold-water','bsa_estimate_residential_water','reviewed fixture inventory, criteria and catalogue','tank, meter and branch diameters'),
        ('source network drawings','bsa workflow','bsa_run_tagged_network_delivery','verified network issue and model-linked schedule','native drawing, traceable labels and component schedule'),
        ('engineering providers','bsa coordination module','bsa_run_coordination_provider','registered provider ID and bsa.module-request/1','source-bound result and reusable artifacts'),
    ]
    rows.append(('architectural survey for air design','bsa coordination survey-air','bsa_survey_air_floor',
                 'standalone RVT, level and equipment family','primary room boundaries, exclusions, obstacles and actual ports'))
    rows.append(('IFC rooms and facade openings','bsa coordination survey-ifc-air','bsa_survey_ifc_air',
                 'architectural IFC and optional brief with a named storey and uses or explicit GUID schedule','metric rooms, voids, scope evidence, design loads and unresolved geometry'))
    rows.append(('outdoor wind option','bsa coordination optimize-outdoor-wind','bsa_optimize_outdoor_wind',
                 'model, brief and reopened issue with hourly duty','separate siting proposal and comparison for reissue'))
    rows.append(('instrument air log','bsa coordination review-air-log','bsa_review_air_log',
                 'timestamped CSV, channel map and optional issued model','same-time supply and return, timing gaps and cooling traverse excursions'))
    rows.append(('split commissioning','bsa coordination check-split-measurements','bsa_check_split_measurements',
                 'issued model and linked field evidence','field sheets, point readings, supply and return balance, static, drainage and window checks'))
    rows.append(('routed air commissioning','bsa coordination check-routed-measurements','bsa_check_routed_measurements',
                 'room layout issue and retained receipt with optional CSV and channel map','native stations, simultaneous fan and room balance, cooling traverse and missing evidence'))
    rows.append(('shared air commissioning','bsa coordination check-shared-measurements','bsa_check_shared_measurements',
                 'sealed shared issue, retained digest and optional CSV and map at one filter condition','station map, simultaneous fan and branch balance, room outdoor estimates and cooling traverses'))
    rows.append(('room installation review','bsa coordination review-room-air','bsa_review_room_air',
                 'survey, brief and unchanged native issue folder','room claims, reservation overlaps, comfort risks and reopened BCF'))
    rows.append(('read coordination topics','bsa coordination read-bcf','bsa_read_bcf',
                 'BCF with optional Revit readback or IFC','linked issues, descriptions and unresolved references'))
    rows.append(('partitioned room design','bsa coordination design-room-air','bsa_design_room_air',
                 'IFC or surveyed rooms, openings and product brief','room loads, paired units, duct and throw checks'))
    rows.append(('author routed air circuits','bsa coordination author-air-network','bsa_author_air_network',
                 'original IFC and local recirculation load brief bsa.routed-layout/1, bsa.routed-air/1 circuits or a change against a prior issue','sized round air circuits, optional fan selection with loaded filters and predicted branch flows before and after a speed reset, external DX pairs and gravity drains, reviewed native RVT, plans, registers, linked changes and source holds'))
    rows.append(('room HVAC delivery','bsa coordination deliver-hvac','bsa_deliver_hvac',
                 'IFC or surveyed rooms, room-air or bsa.routed-layout/1 simulation brief, EPW and optional previous package with receipt','native design and simulation, local issue, fresh RVT and DWG comparison and outstanding reviews'))
    rows.append(('partitioned room issue','bsa coordination issue-room-air','bsa_issue_room_air',
                 'IFC or surveyed rooms, product brief, EPW and optional proposal','native room circuits, DWGs, hourly checks and performance report'))
    rows.append(('shared air design','bsa coordination design-plant','bsa_design_plant',
                 'open shell or named IFC floor, brief and optional simulation EPW','loads, air networks, pressure, common control and revisions'))
    rows.append(('native air system issue','bsa coordination issue-plant','bsa_issue_plant',
                 'shell or named IFC floor, brief, optional proposal and simulation EPW','reopened editable RVT, DWGs, performance report and audit'))
    rows.append(('native HVAC joint installation','bsa coordination connect-hvac','bsa_connect_hvac',
                 'standalone RVT and hash-bound joint design','identified native connections, fit holds and reopened unaffected-port audit'))
    rows.append(('native terminal flow correction','bsa coordination reconcile-airflow','bsa_reconcile_airflow',
                 'standalone RVT and hash-bound terminal duties','editable airflows, optional ventilation pressure and gravity drainage, independent port checks, report and DWG registers'))
    rows.append(('local HVAC review package','bsa coordination package-hvac','bsa_package_hvac',
                 'source model, issued shared air or split project and previous directory for changes','one RVT, DWGs, plots, performance report and checksum-bound replay evidence'))
    rows.append(('local HVAC receipt verification','bsa coordination verify-hvac-package','bsa_verify_hvac_package',
                 'local review directory and separate manifest SHA-256','checked package contents with outstanding reviews'))
    rows.append(('native HVAC readback','bsa coordination reopen-hvac','bsa_reopen_hvac',
                 'standalone RVT and optional DWGs','Revit port inventory, terminal paths, air duties, named condensate routes and local falls, straight service overlaps and AutoCAD exports from private copies'))
    rows.append(('shared air issue review','bsa coordination review-plant','bsa_review_plant',
                 'original IFC, brief and unchanged issue directory','read-only route, drawing, annual trial and decision replay'))
    rows.append(('dwelling IFC and mechanical sheets','bsa coordination issue-building','bsa_issue_building',
                 'metric geometry, brief and optional existing plan','IFC port readback, performance PDF, editable sheets and optional DWG inspection'))
    rows.append(('whole dwelling design days and distribution','bsa coordination design-building','bsa_design_building',
                 'metric floor polygons and design-day brief','unit alternatives, room loads, ventilation, transfer and water routes'))
    rows.append(('residential design with supply and central return','bsa coordination design-air','bsa_design_residential_air',
                 'survey, residential brief, optional case library','ranked data-only plan, loads, losses and limitations'))
    rows.append(('issue and revise residential air service','bsa coordination issue-residential','bsa_issue_residential_air',
                 'survey with Building.rvt, brief and optional plan','two reopened issues, AutoCAD plots and performance evidence'))
    return [dict(task=t,cli=c,mcp=m,inputs=i,outputs=o) for t,c,m,i,o in rows]


def providers():
    from . import providers as installed
    rows=[]
    for info in iter_modules(installed.__path__):
        provider=import_module('.'+info.name,installed.__name__)
        if hasattr(provider,'DESCRIPTION') and installed.get_provider(provider.DESCRIPTION['id']) is provider:
            rows.append(dict(**provider.DESCRIPTION,capability=provider.CAPABILITY,payload=provider.PAYLOAD))
    return sorted(rows,key=lambda row:row['id'])


def run_provider(request,provider,out,*,runtime=None,disabled=False):
    from . import modules
    if not workspace.allowed(request) or not workspace.intake_output(out):
        raise ValueError('Use a source-bound project module request and a fresh project output')
    result=modules.run(request,provider,out,runtime=runtime,disabled=disabled)
    modules.verify_result(Path(out)/'result.json')
    return result


def rooms(request, out, *, upstream=None, deps=None, disabled=()):
    from . import module_contract
    request = Path(request).resolve()
    if not workspace.allowed(request) or not workspace.intake_output(out):
        raise ValueError('Use a project room request and a fresh project output')
    cap = module_contract.read_json(request)['capability']
    providers={'spatial.surface-room-recognition':'moosas.surface-room-recognition', 'spatial.ifc-room-recognition':'moosas.ifc-room-recognition'}
    if cap not in providers:
        raise ValueError('Expected a supported MOOSAS recognition request')
    return run_provider(request,providers[cap],out,runtime={'upstream':upstream,'deps':deps},disabled=providers[cap] in disabled)


def configure(sub):
    group = sub.add_parser('coordination',help='Discover and run engineering drawing, room and fitting tools')
    commands = group.add_subparsers(dest='operation',required=True)
    survey=commands.add_parser('survey-air',help='Read an architectural RVT and check each primary enclosure')
    survey.add_argument('model',type=Path)
    for key in ('level','family'):survey.add_argument('--'+key,required=True)
    for key in ('out','revit','runner'):survey.add_argument('--'+key,type=Path,required=True)
    ifc_air=commands.add_parser('survey-ifc-air',help='Survey an IFC building for partitioned HVAC design')
    ifc_air.add_argument('model',type=Path)
    ifc_air.add_argument('--brief',type=Path)
    ifc_air.add_argument('--out',type=Path,required=True)
    log=commands.add_parser('review-air-log',help='Check instrument CSV data and optionally bind it to a reopened issue')
    for key in ('record','mapping'):log.add_argument(key,type=Path)
    log.add_argument('--issued',type=Path)
    log.add_argument('--out',required=True,type=Path)
    field=commands.add_parser('check-split-measurements',help='Check cooling measurements or print blank field sheets from a reopened split issue')
    for key in ('model','brief','issued','measurements'):field.add_argument(key,type=Path)
    field.add_argument('--out',required=True,type=Path)
    field.add_argument('--record',type=Path)
    field.add_argument('--mapping',type=Path,help='Replay the original instrument CSV against its issued channel map')
    shared=commands.add_parser('check-shared-measurements',help='Map channels or review simultaneous instrument readings against a sealed shared-air issue')
    shared.add_argument('issued',type=Path)
    shared.add_argument('--manifest-sha256',required=True)
    shared.add_argument('--out',type=Path,required=True)
    shared.add_argument('--record',type=Path)
    shared.add_argument('--mapping',type=Path)
    test=commands.add_parser('check-routed-measurements',help='Prepare a station map or check a simultaneous cooling log against an issued room layout')
    test.add_argument('issued',type=Path)
    test.add_argument('--receipt-sha256',required=True)
    test.add_argument('--out',type=Path,required=True)
    test.add_argument('--record',type=Path)
    test.add_argument('--mapping',type=Path)
    wind=commands.add_parser('optimize-outdoor-wind',help='Compare wind exposure at alternative condenser positions')
    for key in ('model','brief','issued'):wind.add_argument(key,type=Path)
    wind.add_argument('--out',required=True,type=Path)
    wind.add_argument('--protect-modes',action='store_true',help='Prevent an exposure increase in either heating or cooling at each unit')
    review=commands.add_parser('review-room-air',help='Audit an unchanged issue for room coverage, clashes and performance risks')
    for key in ('model','brief','issued'):review.add_argument(key,type=Path)
    review.add_argument('--out',type=Path,required=True)
    reader=commands.add_parser('read-bcf',help='Read referenced BCF selections and resolve IFC or Revit identities')
    reader.add_argument('archive',type=Path)
    for key in ('out','receipt','ifc'):reader.add_argument('--'+key,type=Path,required=key=='out')
    connect=commands.add_parser('connect-hvac',help='Install designed physical joints in a fresh RVT copy and independently reopen')
    for key in ('model','intent'):connect.add_argument(key,type=Path)
    for key in ('out','revit','runner'):connect.add_argument('--'+key,type=Path,required=True)
    reconcile=commands.add_parser('reconcile-airflow',help='Bind terminal flows, identify verified unmarked duct transitions and independently reopen the new RVT')
    for key in ('model','duties'):reconcile.add_argument(key,type=Path)
    for key in ('out','revit','runner'):reconcile.add_argument('--'+key,type=Path,required=True)
    reconcile.add_argument('--autocad',type=Path,help='Issue native registers for ventilation pressure and condensate drainage')
    reconcile.add_argument('--stage-presets',action='store_true',help='Set all terminal presets on a working copy only, including incomplete systems. Always returns review.')
    reconcile.add_argument('--intent',type=Path,help='First install and independently verify joint corrections bound to the same input model')
    routed=commands.add_parser('author-air-network',help='Design local recirculation from bsa.routed-layout/1 or its bsa.routed-load-change/1 revision, or compile bsa.routed-air/1 circuits with optional DX pairs and drains, reopen the sized network and DWGs for review')
    for key in ('model','design'):routed.add_argument(key,type=Path)
    routed.add_argument('--weather',type=Path,help='Referenced EPW for exterior exposure or annual room control trials and native replay')
    routed.add_argument('--revise-from',type=Path,help='Prior routed issue. Supply a bsa.routed-air-change/1 order as the design.')
    for key in ('out','revit','runner','autocad'):routed.add_argument('--'+key,type=Path,required=key=='out')
    deliver=commands.add_parser('deliver-hvac',help='Design, simulate, issue and reopen a private HVAC review package using the hosts found by Setup')
    for key in ('model','brief'):deliver.add_argument(key,type=Path)
    for key in ('weather','out','work','revit','runner','autocad','revise-from'):
        deliver.add_argument('--'+key,type=Path,required=key in ('weather','out'))
    deliver.add_argument('--previous-sha256',help='Manifest SHA-256 saved separately when issuing the previous package')
    deliver.add_argument('--siting-seed',type=Path,help='Start a new controlled split design with source-bound, adjustable service bay choices')
    package=commands.add_parser('package-hvac',help='Recheck a shared-air or split issue and copy one set of native files and evidence for private project review')
    package.add_argument('model',type=Path)
    package.add_argument('issued',type=Path)
    package.add_argument('--out',type=Path,required=True)
    package.add_argument('--revise-from',type=Path)
    verify_package=commands.add_parser('verify-hvac-package',help='Check a local HVAC package against the digest saved at issue')
    verify_package.add_argument('package',type=Path)
    verify_package.add_argument('--manifest-sha256',required=True)
    inspect_hvac=commands.add_parser('reopen-hvac',help='Trace air paths, inspect unmarked fittings, joint flows and straight overlaps in a private RVT copy with optional DWGs')
    inspect_hvac.add_argument('model',type=Path)
    for key in ('out','revit','runner','autocad'):inspect_hvac.add_argument('--'+key,type=Path,required=key!='autocad')
    inspect_hvac.add_argument('--dwg',type=Path,action='append',default=[])
    review_plant=commands.add_parser('review-plant',help='Recheck a shared IFC issue using its existing native receipts and simulation files')
    for key in ('model','brief','issued'):review_plant.add_argument(key,type=Path)
    review_plant.add_argument('--revise-from',type=Path,help='Replay the preceding shared issue and verify the change')
    for operation in ('design-plant','issue-plant','design-room-air','issue-room-air'):
        plant=commands.add_parser(operation,help='Partitioned rooms with independent ducted splits' if 'room-air' in operation else 'Shared supply and extract from an open-floor shell or named IFC floor with a shared_air brief')
        for key in ('model','brief'):plant.add_argument(key,type=Path)
        plant.add_argument('--out',required=True,type=Path)
        if operation in ('design-plant','issue-plant','design-room-air'):
            plant.add_argument('--weather',type=Path,help='Project EPW for a named IFC shared air simulation brief')
        if operation=='issue-plant':
            plant.add_argument('--revise-from',type=Path,help='Recalculate and compare a prior shared IFC issue for the same simulation conditions')
        if operation in ('design-room-air','issue-room-air'):
            plant.add_argument('--revise-from',type=Path,help='Replan changed inputs while retaining compliant installations from this split issue')
        if operation=='issue-room-air':
            plant.add_argument('--weather',type=Path,required=True)
            plant.add_argument('--refine-from',type=Path)
        if operation in ('issue-plant','issue-room-air'):
            for key in ('proposal','revit','runner','autocad'):plant.add_argument('--'+key,type=Path,required=key!='proposal')
    drawings=commands.add_parser('issue-building',help='Create a dwelling IFC, design-day report and apartment drawings')
    for key in ('model','brief'):drawings.add_argument(key,type=Path)
    for key in ('out','proposal','autocad'):drawings.add_argument('--'+key,type=Path,required=key=='out')
    field=commands.add_parser('design-building',help='Size apartment ventilation and hydronic branches across residential storeys')
    for key in ('model','brief'):field.add_argument(key,type=Path)
    field.add_argument('--out',type=Path,required=True)
    design=commands.add_parser('design-air',help='Compare residential supply layouts with a central return')
    for key in ('inventory','brief'):design.add_argument(key,type=Path)
    design.add_argument('--out',type=Path,required=True,help='New plan.json file')
    design.add_argument('--library',type=Path)
    home=commands.add_parser('issue-residential',help='Design, issue and revise a residential cooling tree')
    for key in ('inventory','brief'):home.add_argument(key,type=Path)
    home.add_argument('--out',type=Path,required=True)
    for key in ('proposal','revit','runner','autocad'):home.add_argument('--'+key,type=Path)
    issued=commands.add_parser('issue-air-floor',help='Issue a mechanical floor or apply the work order to the previous saved issue')
    issued.add_argument('order',type=Path)
    for name in ('models','out'):issued.add_argument('--'+name,type=Path,required=True)
    for name in ('prior','revit','runner','autocad'):issued.add_argument('--'+name,type=Path)
    review=commands.add_parser('review-air-design',help='Evaluate saved HVAC layouts against a source-bound work order')
    review.add_argument('brief',type=Path)
    review.add_argument('cases',nargs='+',type=Path)
    capture=commands.add_parser('capture-air-design',help='Independently reopen a private copy of a mechanical RVT for review')
    for name in ('model','link'):capture.add_argument(name,type=Path)
    for name in ('out','revit','runner'):capture.add_argument('--'+name,type=Path,required=True)
    commands.add_parser('list',help='List task, CLI, MCP tool and file exchange for each operation')
    commands.add_parser('providers',help='List the registered engineering providers with their capabilities and payload contracts')
    commands.add_parser('upstreams',help='List upstreams, source maintenance boundaries, BSA entries and evidence')
    prep=commands.add_parser('prepare-storey-views',help='Prepare editable native views for an operator from measured geometry and native member census')
    prep.add_argument('geometry',type=Path)
    prep.add_argument('inventory',type=Path)
    prep.add_argument('--out',type=Path,required=True)
    for name in ('issue-office','issue-storey'):
        issue=commands.add_parser(name,help='Issue and reopen native storey drawings using the configured local hosts')
        issue.add_argument('--models',required=name=='issue-storey',type=Path)
        if name == 'issue-office':
            options = issue.add_mutually_exclusive_group()
            options.add_argument('--library',type=Path)
            options.add_argument('--without-cases',action='store_true')
        if name=='issue-storey':issue.add_argument('--selection',required=True,type=Path)
        for option in ('out','revit','runner','autocad'):issue.add_argument('--'+option,required=True,type=Path)
    read_storey=commands.add_parser('read-storey',help='Read the whole native storey through the Revit MCP bridge')
    read_storey.add_argument('model',type=Path)
    read_storey.add_argument('--pid',type=int,required=True)
    read_storey.add_argument('--level',required=True)
    read_storey.add_argument('--architecture',help='Exact loaded architectural document title')
    read_storey.add_argument('--out',type=Path,required=True)
    read_storey.add_argument('--horizun',type=Path)
    schedules=commands.add_parser('storey-schedule',help='Draw measured duct and air terminal schedules for one storey')
    schedules.add_argument('inventory',type=Path)
    schedules.add_argument('model',type=Path)
    schedules.add_argument('--out',type=Path,required=True)
    schedules.add_argument('--autocad',type=Path)
    contacts=commands.add_parser('storey-connections',help='Compare native HVAC peers and positions on a whole storey')
    contacts.add_argument('before',type=Path)
    contacts.add_argument('after',type=Path)
    contacts.add_argument('--tolerance-mm',type=float,default=.1)
    for name in ('lighting-sheet', 'fan-curves'):
        report = commands.add_parser(name, help='Issue an editable sheet from a saved native report')
        report.add_argument('pdf', type=Path)
        report.add_argument('--out', type=Path, required=True)
        report.add_argument('--autocad', type=Path, help='AutoCAD Core Console for DWG reopen and plot')
        if name == 'lighting-sheet':
            report.add_argument('--pages', type=int, nargs=2, required=True)
            report.add_argument('--header', required=True, help='Room and light scene as printed in the report')
    product=commands.add_parser('terminal-product',help='Verify native K-Select PDFs and draw a diffuser product schedule')
    product.add_argument('schedule',type=Path)
    product.add_argument('--out',type=Path,required=True)
    product.add_argument('--kselect-python', type=Path, help=argparse.SUPPRESS)
    product.add_argument('--autocad',type=Path,help='AutoCAD Core Console for native save, reopen and plot')
    module=commands.add_parser('module',help='Run a source-bound request with a selected registered provider and verify its result')
    module.add_argument('request',type=Path);module.add_argument('--provider',required=True);module.add_argument('--out',type=Path,required=True)
    for name in ('moosas-upstream','moosas-deps','sources'):module.add_argument('--'+name,type=Path)
    room = commands.add_parser('rooms',help='Recognise room boundaries using the pinned MOOSAS provider')
    room.add_argument('request',type=Path);room.add_argument('--out',type=Path,required=True)
    room.add_argument('--moosas-upstream',type=Path);room.add_argument('--moosas-deps',type=Path)
    fitting=commands.add_parser('fitting',help='Build or reopen a CadQuery fitting and its editable collar sections')
    fitting.add_argument('action',choices=('run','verify'));fitting.add_argument('source',type=Path)
    fitting.add_argument('--out',type=Path,required=True);fitting.add_argument('--cadquery-python',type=Path,help='Override the Setup-managed CadQuery interpreter')
    fitting.add_argument('--autocad',type=Path,help='Produce and reopen DWG and a fixed-scale PDF')
    native=commands.add_parser('revit-terminal',help='Place or verify one reviewed native Revit air terminal and its straight duct in a working copy')
    native.add_argument('action',choices=('connect','verify'))
    for name in ('review','route','model'):native.add_argument(name,type=Path)
    native.add_argument('--out',type=Path,required=True);native.add_argument('--horizun',type=Path,required=True)
    native.add_argument('--saved-model',type=Path,help='Verify a separately saved and opened native RVT revision')
    floor=commands.add_parser('floor-graph',help='Prepare the manual Dynamo operation for an explicitly selected active RVT')
    floor.add_argument('action',choices=('inventory','author','inspect'))
    for name in ('model','link'):floor.add_argument(name,type=Path)
    floor.add_argument('--plan',type=Path)
    floor.add_argument('--out',type=Path,required=True)
    plan=commands.add_parser('floor-plan',help='Recognise linked ceiling bays and plan native VAV branches')
    for name in ('inventory','model','brief','mapping'):plan.add_argument(name,type=Path)
    plan.add_argument('--out',type=Path,required=True)
    for name in ('moosas-upstream','moosas-deps'):plan.add_argument('--'+name,type=Path)
    plan.add_argument('--placement-input',type=Path,help='Model-bound floor export and point proposal with ordered diffuser indices')
    plan.add_argument('--library',type=Path)
    plan.add_argument('--project',help='Stable target project key for cross-project layout retrieval')
    check=commands.add_parser('floor-check',help='Reconcile the reopened native floor against the original and issued duties')
    for name in ('inventory','reopened','brief','model'):check.add_argument(name,type=Path)
    sheet=commands.add_parser('floor-sheet',help='Draw the reviewed native supply branches with actual duct sizes and terminal flows')
    for name in ('inventory','reopened','brief','model'):sheet.add_argument(name,type=Path)
    sheet.add_argument('--out',type=Path,required=True)
    sheet.add_argument('--autocad',type=Path,help='AutoCAD Core Console for native save, reopen and fixed-scale plot')


def dispatch(args):
    if args.operation=='list':
        result=catalogue()
    elif args.operation=='survey-air':
        from .air_survey import survey
        result=survey(args.model,args.level,args.family,args.out,revit=args.revit,runner=args.runner)
    elif args.operation=='survey-ifc-air':
        from .split_system.ifc_survey import run
        result=run(args.model,args.out,brief=args.brief)
    elif args.operation=='review-air-log':
        from .split_system.air_log import run
        result=run(args.record,args.mapping,args.out,issued=args.issued)
    elif args.operation=='check-split-measurements':
        from .split_system.field import run
        result=run(args.model,args.brief,args.issued,args.measurements,args.out,record=args.record,mapping=args.mapping)
    elif args.operation=='check-routed-measurements':
        from .plant.routed_measurements import run
        result=run(args.issued,args.receipt_sha256,args.out,record=args.record,mapping=args.mapping)
    elif args.operation=='check-shared-measurements':
        from .plant.bank_measurements import run
        result=run(args.issued,args.manifest_sha256,args.out,record=args.record,mapping=args.mapping)
    elif args.operation=='optimize-outdoor-wind':
        from .split_system.wind_option import run
        result=run(args.model,args.brief,args.issued,args.out,protect_modes=args.protect_modes)
    elif args.operation=='review-room-air':
        from .spatial_review.review import run
        result=run(args.model,args.brief,args.issued,args.out)
    elif args.operation=='read-bcf':
        from .spatial_review.review import read_bcf
        result=read_bcf(args.archive,args.out,receipt=args.receipt,ifc=args.ifc)
    elif args.operation=='issue-room-air':
        from .roomair.issue import run
        result=run(args.model,args.brief,args.out,weather=args.weather,refine_from=args.refine_from,revise_from=args.revise_from,proposal=args.proposal,revit=args.revit,runner=args.runner,autocad=args.autocad)
    elif args.operation=='design-room-air':
        from .roomair.design import run
        result=run(args.model,args.brief,args.out,revise_from=args.revise_from,weather=args.weather)
    elif args.operation=='connect-hvac':
        from .plant.connect import run
        result=run(args.model,args.intent,args.out,revit=args.revit,runner=args.runner)
    elif args.operation=='reconcile-airflow':
        from .plant.reconcile import run
        result=run(args.model,args.duties,args.out,revit=args.revit,runner=args.runner,autocad=args.autocad,stage_presets=args.stage_presets,intent=args.intent)
    elif args.operation=='verify-hvac-package':
        from .roomair.transmittal import verify
        result=verify(args.package,args.manifest_sha256)
    elif args.operation=='package-hvac':
        from .roomair.transmittal import run
        result=run(args.model,args.issued,args.out,revise_from=args.revise_from)
    elif args.operation=='reopen-hvac':
        from .revit_services import run
        result=run(args.model,args.out,revit=args.revit,runner=args.runner,drawings=args.dwg,autocad=args.autocad)
    elif args.operation=='review-plant':
        from .plant.bank_review import run
        result=run(args.model,args.brief,args.issued,revise_from=args.revise_from)
    elif args.operation=='design-plant':
        from .plant.design import run
        result=run(args.model,args.brief,args.out,weather=args.weather)
    elif args.operation=='issue-plant':
        from .plant.issue import run
        result=run(args.model,args.brief,args.out,proposal=args.proposal,revit=args.revit,runner=args.runner,autocad=args.autocad,weather=args.weather,revise_from=args.revise_from)
    elif args.operation=='issue-building':
        from .field.issue import run
        result=run(args.model,args.brief,args.out,proposal=args.proposal,autocad=args.autocad)
    elif args.operation=='design-building':
        from .field.design import run
        result=run(args.model,args.brief,args.out)
    elif args.operation=='design-air':
        from .residential_design import design
        result=design(args.inventory,args.brief,args.out,library=args.library)
    elif args.operation in ('issue-air-floor','issue-residential','deliver-hvac','author-air-network'):
        hosts={'revit':args.revit,'runner':args.runner,'autocad':args.autocad}
        if not all(hosts.values()):
            config=json.loads((workspace.ROOT/'.bsa/setup-result.json').read_text(encoding='utf-8'))
            hosts={k:v or config['floor_hosts'][k] for k,v in hosts.items()}
        if args.operation=='author-air-network':
            from .plant.routed_issue import run
            result=run(args.model,args.design,args.out,revise_from=args.revise_from,weather=args.weather,**hosts)
        elif args.operation=='deliver-hvac':
            from .plant.routed_delivery import run
            result=run(args.model,args.brief,args.out,weather=args.weather,work=args.work,
                       revise_from=args.revise_from,previous_sha256=args.previous_sha256,siting_seed=args.siting_seed,**hosts)
        elif args.operation=='issue-residential':
            from .residential_issue import run
            result=run(args.inventory,args.brief,args.out,proposal=args.proposal,**hosts)
        else:
            from .air_floor_issue import run
            result=run(args.order,args.models,args.out,prior=args.prior,**hosts)
    elif args.operation=='review-air-design':
        from .air_design_review import run
        result=run(args.brief,args.cases)
    elif args.operation=='capture-air-design':
        from .air_design_capture import run
        result=run(args.model,args.link,args.out,revit=args.revit,runner=args.runner)
    elif args.operation=='prepare-storey-views':
        from .storey_issue import prepare_views
        result=prepare_views(args.geometry,args.inventory,args.out)
    elif args.operation=='issue-office':
        from .public_floor import issue
        result=issue(args.out,models=args.models,revit=args.revit,runner=args.runner,autocad=args.autocad,
                     library=args.library,without_cases=args.without_cases)
    elif args.operation=='issue-storey':
        from .storey_issue import run
        result=run(args.models,args.selection,args.out,revit=args.revit,runner=args.runner,autocad=args.autocad)
    elif args.operation=='upstreams':
        from .drawing_upstreams import catalogue as upstreams
        result=upstreams()
    elif args.operation=='terminal-product':
        from .terminal_product import run
        result=run(args.schedule,args.out,autocad=args.autocad)
    elif args.operation in ('lighting-sheet', 'fan-curves'):
        from . import report_sheets
        if args.operation == 'lighting-sheet':
            result = report_sheets.lighting(args.pdf, args.pages, args.header, args.out, autocad=args.autocad)
        else:
            result = report_sheets.fan(args.pdf, args.out, autocad=args.autocad)
    elif args.operation=='providers':
        result=providers()
    elif args.operation=='module':
        result=run_provider(args.request,args.provider,args.out,runtime=dict(upstream=args.moosas_upstream,deps=args.moosas_deps,sources=args.sources))
    elif args.operation=='rooms':
        result=rooms(args.request,args.out,upstream=args.moosas_upstream,deps=args.moosas_deps)
    elif args.operation=='revit-terminal':
        from .revit_terminal_link import run
        result=run(args.review,args.route,args.model,args.out,args.horizun,verify=args.action=='verify',saved_model=args.saved_model)
    elif args.operation=='read-storey':
        from .revit_storey_mcp import run
        result=run(args.model,args.pid,args.level,args.out,architecture=args.architecture,bridge=args.horizun)
    elif args.operation=='storey-schedule':
        from .storey_schedule import run
        result=run(args.inventory,args.model,args.out,autocad=args.autocad)
    elif args.operation=='storey-connections':
        from .storey_connections import compare
        result=compare(args.before,args.after,tolerance_mm=args.tolerance_mm)
    elif args.operation=='floor-graph':
        from .revit_floor import graph
        result=graph(args.model,args.link,args.out,action=args.action,plan=args.plan)
    elif args.operation=='floor-plan':
        from .floor_branches import plan
        result=plan(args.inventory,args.model,args.brief,args.mapping,args.out,upstream=args.moosas_upstream,deps=args.moosas_deps,
                    placement_input=args.placement_input, library=args.library, project=args.project)
    elif args.operation=='floor-check':
        from .floor_network_check import check
        result=check(args.inventory,args.reopened,args.brief,args.model)
    elif args.operation=='floor-sheet':
        from .floor_network_sheet import run
        result=run(args.inventory,args.reopened,args.brief,args.model,args.out,autocad=args.autocad)
    else:
        from .fitting_detail import process
        if args.autocad and args.action!='run':
            raise ValueError('Use --autocad on fitting creation')
        result=process(args.source,args.out,args.cadquery_python,action=args.action,autocad=args.autocad)
    print(json.dumps(result,indent=2))
    if args.operation=='connect-hvac':
        return 0 if result['status']=='connected' else 2
    if args.operation=='reconcile-airflow':
        return 0 if result['status']=='reconciled' else 2
    if args.operation in ('design-plant','issue-plant','deliver-hvac') and result.get('status')=='hold':
        return 2
    if args.operation=='review-air-design':
        return 0 if result['status']=='pass' else 2
    if args.operation in ('check-shared-measurements','check-routed-measurements') and args.record:
        return 0 if result['status']=='within_screen' else 2
    return 2 if args.operation in ('rooms','module') and result['execution']['status']!='completed' else 0
