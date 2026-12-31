"""Compare a finite set of room grids against inherited catalogue ranges."""
from shapely.geometry import box, mapping

from . import air_allocation, terminal_catalogue
from .room_terminal_allocation import room_boundary


def prepare(balance,producer,old,selected,policy):
    if not isinstance(policy,dict) or set(policy)!={'grids','objective','product_from_terminal'}:raise ValueError('Exact grid search policy required')
    for key in ('grids','objective'):
        row=policy[key]
        if not isinstance(row,dict) or set(row)!={'value','source','classification'} or not isinstance(row['source'],str) or not row['source'].strip() or row['classification']!='design_choice':raise ValueError('Explicit source-classified search design choices required')
    if policy['objective']['value']!='fewest_terminals_with_catalogue_coverage':raise ValueError('Supported explicit search objective required')
    grids=policy['grids']['value']
    if not isinstance(grids,list) or not grids or len(grids)>32 or any(not isinstance(g,list) or len(g)!=2 or any(type(v) is not int or v<1 for v in g) or g[0]*g[1]>16 for g in grids) or len({tuple(g) for g in grids})!=len(grids):raise ValueError('Unique bounded positive grid shapes required')
    rooms=balance['calculation']['room_balances'];spaces={s['id']:s for s in producer['payload']['spaces']}
    if set(rooms)!=set(spaces) or not isinstance(policy['product_from_terminal'],dict) or set(policy['product_from_terminal'])!=set(rooms):raise ValueError('Exact source-room product mapping required')
    trials={};basis={};products={};all_feasible=True
    for guid in sorted(rooms):
        previous=old['calculation']['rooms'][guid];old_ids={t['id'] for t in previous['allocation']['terminals']};chosen=policy['product_from_terminal'][guid]
        if chosen not in old_ids or chosen not in selected:raise ValueError('Product must inherit an original terminal in the same room')
        product=selected[chosen];space=spaces[guid]
        boundary = room_boundary(producer['payload_schema'], space)
        x0,y0,x1,y1=boundary.bounds;attempts=[];feasible=[]
        for index,(nx,ny) in enumerate(grids):
            points=[];reason=None
            for ix in range(nx):
                for iy in range(ny):
                    cell=boundary.intersection(box(x0+(x1-x0)*ix/nx,y0+(y1-y0)*iy/ny,x0+(x1-x0)*(ix+1)/nx,y0+(y1-y0)*(iy+1)/ny))
                    if cell.is_empty or cell.area<=0:reason='empty_grid_cell';break
                    point=cell.representative_point();points.append(dict(id=guid+'_grid'+str(index+1)+'_'+str(len(points)+1),center_m=[point.x,point.y]))
                if reason:break
            attempt=dict(grid=[nx,ny],terminal_count=nx*ny,status='rejected',reason=reason,cases=[])
            if not reason:
                assigned=air_allocation.prepare(mapping(boundary),points,rooms[guid]['inputs'],previous['design_basis']['turndown']['value'])
                if assigned['load']!=rooms[guid]:raise ValueError('Search changed inherited load inputs')
                for terminal in assigned['terminals']:
                    for condition,key in [('maximum','maximum_flow_L_s'),('minimum','minimum_flow_L_s')]:
                        calculated = terminal_catalogue.calculate(product['catalogue']['rows'], terminal[key])
                        attempt['cases'].append(dict(terminal=terminal['id'], condition=condition, **calculated))
                outside=sum(c['status']=='outside_catalogue' for c in attempt['cases']);attempt['outside_catalogue_cases']=outside
                if not outside:
                    attempt.update(status='catalogue_covered',reason=None);feasible.append((nx*ny,index,points))
                else:attempt['reason']='operating_flow_outside_catalogue'
            attempts.append(attempt)
        trials[guid]=dict(product_from_terminal=chosen,attempts=attempts,selected_grid_index=None)
        if not feasible:all_feasible=False;continue
        _,index,points=min(feasible,key=lambda row:(row[0],row[1]));trials[guid]['selected_grid_index']=index
        basis[guid]=dict(turndown=previous['design_basis']['turndown'],terminals=[dict(p,unit='m',classification='design_choice',source='Bounded source-polygon grid representative point; '+policy['grids']['source']+'; not installed position or air-coverage validation') for p in points])
        for p in points:products[p['id']]=chosen
    return dict(rooms=trials,status='candidate_available' if all_feasible else 'no_feasible_candidate',basis=basis if all_feasible else None,product_inheritance=products if all_feasible else None,design_accepted=False,
        scope='Fewest terminals only within declared sampled grids and inherited catalogue flow ranges; ties follow declared grid order. Not global optimization,ADPI,acoustics,physical fit,routing or engineering acceptance')
