"""Trusted code registry;documents cannot supply import paths or commands."""


def get_provider(id, *, validate_plan=None):
    if id=='bsa.lighting-source-power':
        from . import lighting_source
        return lighting_source
    if id=='fluids.native-stub-friction':
        from . import stub_friction
        return stub_friction
    if id=='bsa.classified-air-allocation':
        from . import air_allocation
        return air_allocation
    if id=='bsa.source-requirements':
        from . import requirements
        return requirements if validate_plan is None else requirements.BoundInventory(validate_plan)
    if id=='bsa.electrical-path-rules':
        from . import electrical_rules
        return electrical_rules
    if id=='bsa.single-phase-circuits':
        from . import electrical_circuits
        return electrical_circuits
    if id=='bsa.hvac-water-rules':
        from . import water_rules
        return water_rules
    if id=='wntr.ifc-steady':
        from . import epanet_ifc_water
        return epanet_ifc_water
    if id=='wntr.epanet-steady':
        from . import epanet_water
        return epanet_water
    if id=='fluids.rectangular-ifc-budget':
        from . import rectangular_ifc_air
        return rectangular_ifc_air
    if id=='fluids.rectangular-air-budget':
        from . import rectangular_air
        return rectangular_air
    if id=='ifcopenshell.bim-authoring':
        from . import ifc_authoring
        return ifc_authoring
    from .. import spatial_results

    contract = spatial_results.CONTRACTS.get(id)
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
    """Replay a trusted producer. Inventory replay needs the plan checker."""
    from ..module_runtime import SavedResult
    saved = SavedResult(path)
    if saved.provider_id == "bsa.source-requirements" and validate_plan is None:
        raise ValueError("Source inventory requires a bound plan validator")
    return saved.verify(get_provider(saved.provider_id, validate_plan=validate_plan))
