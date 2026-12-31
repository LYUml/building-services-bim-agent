"""Check and compare terminal operating points within the supplied catalogue limits."""
from . import terminal_catalogue


def prepare(allocation,selected):
    terminals={t['id']:t for room in allocation['calculation']['rooms'].values() for t in room['allocation']['terminals']}
    if set(terminals)!=set(selected):raise ValueError('Product selections must cover every allocated terminal exactly')
    rows={};requests=[]
    for name,terminal in terminals.items():
        selection=selected[name];catalogue=selection['catalogue'];cases={}
        for label,key in [('maximum','maximum_flow_L_s'),('minimum','minimum_flow_L_s')]:
            point=terminal_catalogue.calculate(catalogue['rows'],terminal[key]);cases[label]=point
            if point['status']=='outside_catalogue':
                requests.append(dict(code='operating_flow_outside_catalogue',terminal=name,condition=label,flow_L_s=point['flow_L_s'],source_range_L_s=[catalogue['rows'][0]['flow_L_s'],catalogue['rows'][-1]['flow_L_s']],action='Review sourced product selection or declared terminal count/positions;rerun inherited allocation,never clamp or override its flows'))
        rows[name]=dict(product={k:catalogue[k] for k in ('model','locator','damper','source_sha256')},conditions=selection['settings']['conditions'],selection_basis=selection['selection'],cases=cases)
    return dict(schema='bsa.spatial-terminal-performance/1',units=dict(flow='L/s',pressure='Pa',throw='m'),terminals=rows,outside_catalogue_cases=len(requests),data_requests=requests,status='pending' if requests else 'calculated',
        product_applicability_verified=False,ADPI_verified=False,fan_pressure_complete=False,room_acoustics_verified=False,design_accepted=False,
        scope='Bounded source-table T0.25/static/total pressure interpolation only;NC retained at exact catalogue flow or as adjacent qualified references,never interpolated. No characteristic L,ADPI,room acoustics,installation or complete fan duty acceptance')


def comparison(before,after,old_allocation,new_allocation):
    if old_allocation['balance_result']!=new_allocation['balance_result']:raise ValueError('Candidate replaced original room balance')
    a,b=before['calculation'],after['calculation']
    return dict(original_outside_cases=a['outside_catalogue_cases'],candidate_outside_cases=b['outside_catalogue_cases'],
        original_terminal_count=old_allocation['calculation']['terminal_count'],candidate_terminal_count=new_allocation['calculation']['terminal_count'],
        original_maximum_flow_L_s=old_allocation['calculation']['maximum_flow_L_s'],candidate_maximum_flow_L_s=new_allocation['calculation']['maximum_flow_L_s'],
        catalogue_range_covered=b['outside_catalogue_cases']==0,design_accepted=False,
        scope='Explicit candidate comparison only;range coverage is not product selection,ADPI,acoustics,physical installation,regulatory or full engineering acceptance')
