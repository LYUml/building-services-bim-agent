"""Classified room loads and supply flows from neutral space areas."""
import math

from . import air_load
from .module_contract import validate


def prepare(producer,bases):
    if producer['execution']['status']!='completed' or producer['payload_schema'] not in ('bsa.spatial-boxes/1','bsa.spatial-polygons/1'):
        raise ValueError('Completed supported neutral space producer required')
    validate(producer['payload'])
    spaces=producer['payload']['spaces']
    if not isinstance(bases,dict) or set(bases)!={s['id'] for s in spaces}:raise ValueError('Air balance basis must cover every source space exactly')
    balances={}
    for space in spaces:
        basis=bases[space['id']]
        if not isinstance(basis,dict) or set(basis)!=set(air_load.UNITS)-{'area'}:
            raise ValueError('Five classified load inputs required;replacement area forbidden')
        inputs=dict(basis,area=dict(value=space['floor_area_m2'],unit='m2',classification='geometry-derived',source='Neutral saved-space '+space['id']+' geometry;not surveyed/statutory area or verified detailed room load'))
        balances[space['id']]=air_load.calculate(inputs)
    totals={key:math.fsum(r[key] for r in balances.values()) for key in ('total_cooling_kW_thermal','sensible_trial_kW_thermal','supply_flow_L_s')}
    if any(not math.isfinite(v) or v<=0 for v in totals.values()):raise ValueError('Finite positive aggregate thermal/flow values required')
    return dict(schema='bsa.spatial-air-balance/1',coordinate_frame=producer['payload']['coordinate_frame'],units=dict(power='kW thermal',flow='L/s',area='m2'),
        room_balances=balances,totals=totals,status='calculated',room_sensible_load_verified=False,simulation_executed=False,design_accepted=False,
        scope='Geometry-bound uniform cooling allowance and constant-property supply-air balance only;not detailed room load,ADPI,plant electricity or physical HVAC acceptance')
