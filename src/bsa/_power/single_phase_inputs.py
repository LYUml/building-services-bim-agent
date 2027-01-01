"""Declared single-phase electrical inputs shared by calculation and parameter ownership."""


class UnsupportedElectricalSemantics(ValueError):
    pass


def validate_project(project):
    """This declared single-phase boundary must not ignore other load semantics."""
    from .engine import validate as validate_legacy
    validate_legacy(project)
    fields={'name','supply_voltage_v','sources','circuits','devices'}
    circuit={'id','phase','demand_factor','breaker_a','tabulated_ampacity_a','correction_factor','route_length_m','vd_mv_a_m','max_vd_percent','source'}
    device={'id','circuit','electrical_kw','power_factor','x_m','y_m','source'}
    if set(project)!=fields:raise UnsupportedElectricalSemantics('Unsupported electrical project fields;explicit single-phase schema required')
    for kind,allowed in (('circuits',circuit),('devices',device)):
        for row in project[kind]:
            if set(row)!=allowed:raise UnsupportedElectricalSemantics('Unsupported '+kind+' fields for '+row['id']+';three-phase,thermal or other semantics require a separate supported adapter')
    return project
