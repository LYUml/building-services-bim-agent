"""Trusted code registry;documents cannot supply import paths or commands."""
from .. import provider_workflow as contracts, spatial_results


def get_provider(id, *, validate_plan=None):
    contract = contracts.get_provider(id)
    if contract is contracts.lighting_source:
        from . import lighting_source
        return lighting_source
    if contract is contracts.stub_friction:
        from . import stub_friction
        return stub_friction
    if contract is contracts.classified_allocation:
        from . import air_allocation
        return air_allocation
    if contract is contracts.requirements:
        from . import requirements
        if validate_plan is None:
            return requirements
        return requirements.BoundInventory(validate_plan)
    if contract is contracts.electrical_rules:
        from . import electrical_rules
        return electrical_rules
    if contract is contracts.electrical_circuits:
        from . import electrical_circuits
        return electrical_circuits
    if contract is contracts.water_rules:
        from . import water_rules
        return water_rules
    if contract is contracts.epanet_ifc_water:
        from . import epanet_ifc_water
        return epanet_ifc_water
    if contract is contracts.epanet_water:
        from . import epanet_water
        return epanet_water
    if contract is contracts.bound_air_budget:
        from . import rectangular_ifc_air
        return rectangular_ifc_air
    if contract is contracts.rectangular_air:
        from . import rectangular_air
        return rectangular_air
    if contract is contracts.ifc_model_evidence:
        from . import ifc_authoring
        return ifc_authoring
    if contract is spatial_results.ifc_boxes:
        from . import ifc_boxes
        return ifc_boxes
    if contract is spatial_results.ifc_polygon_spaces:
        from . import ifc_polygon_spaces
        return ifc_polygon_spaces
    if contract is spatial_results.moosas_exchange:
        from . import moosas_exchange
        return moosas_exchange
    if contract is spatial_results.moosas_ifc_recognition:
        from . import moosas_ifc_recognition
        return moosas_ifc_recognition
    if contract is spatial_results.moosas_recognition:
        from . import moosas_recognition
        return moosas_recognition
    raise ValueError('Unknown registered module provider: '+str(id))


def verify_result(path, *, validate_plan=None):
    """Replay saved results with full plan validation by default."""
    from ..module_runtime import SavedResult
    saved = SavedResult(path)
    return saved.verify(get_provider(saved.provider_id, validate_plan=validate_plan))
