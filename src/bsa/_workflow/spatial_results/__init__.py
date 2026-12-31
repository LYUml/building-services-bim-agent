"""Read back neutral spatial results without importing execution providers."""
from types import MappingProxyType

from ..module_runtime import SavedResult
from . import ifc_boxes, ifc_polygon_spaces, moosas_exchange, moosas_ifc_recognition, moosas_recognition

CONTRACTS = MappingProxyType({
    contract.DESCRIPTION["id"]: contract
    for contract in (ifc_boxes, ifc_polygon_spaces, moosas_exchange, moosas_ifc_recognition, moosas_recognition)
})


def verify_result(path):
    saved = SavedResult(path)
    contract = CONTRACTS.get(saved.provider_id)
    if contract is None:
        raise ValueError("Registered spatial provider required")
    return saved.verify(contract)
