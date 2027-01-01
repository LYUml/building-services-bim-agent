"""Read-only contracts shared by plan validation, execution and replay."""
from types import MappingProxyType

from .. import bound_air_budget, classified_allocation, ifc_model_evidence, spatial_results
from . import (
    electrical_circuits, electrical_rules, epanet_ifc_water, epanet_water,
    lighting_source, rectangular_air, requirements, stub_friction, water_rules,
)

_contracts = (
    bound_air_budget, classified_allocation, ifc_model_evidence,
    electrical_circuits, electrical_rules, epanet_ifc_water, epanet_water,
    lighting_source, rectangular_air, requirements, stub_friction, water_rules,
    *spatial_results.CONTRACTS.values(),
)
CONTRACTS = MappingProxyType({contract.DESCRIPTION["id"]: contract for contract in _contracts})
if len(CONTRACTS) != len(_contracts):
    raise ValueError("Duplicate provider identity")


def get_provider(id, *, validate_plan=None):
    contract = CONTRACTS.get(id)
    if contract is None:
        raise ValueError("Unknown registered module provider: " + str(id))
    if contract is requirements and validate_plan is not None:
        return requirements.BoundInventory(validate_plan)
    return contract


def verify_result(path, *, validate_plan=None):
    """Replay a trusted producer. Inventory replay needs the plan checker."""
    from ..module_runtime import SavedResult
    saved = SavedResult(path)
    if saved.provider_id == requirements.DESCRIPTION["id"] and validate_plan is None:
        raise ValueError("Source inventory requires a bound plan validator")
    return saved.verify(get_provider(saved.provider_id, validate_plan=validate_plan))
