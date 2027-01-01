"""Model exchange for supply trials, with native IFC identities kept in file order."""

from . import Host, ifc, read_model


class SupplyExchange:
    read_model = staticmethod(read_model)
    ifc_precision = ifc.PRECISION

    @staticmethod
    def write_ifc(model, path):
        return ifc.write(model, path, host=Host())

    @staticmethod
    def read_ifc(path, *, frame):
        return ifc.read(path, frame=frame, host=Host())

    @staticmethod
    def space_ids(path):
        import ifcopenshell

        model = ifcopenshell.open(str(path))
        return [(space.Name, space.GlobalId) for space in model.by_type("IfcSpace")]
