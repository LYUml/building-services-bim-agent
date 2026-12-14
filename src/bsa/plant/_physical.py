"""MEP end-to-end check shared by the native issuer and connection repair."""


def physical_pair(a, b):
    if (
        a.Owner.Id == b.Owner.Id
        or a.Domain != b.Domain
        or a.Shape != b.Shape
        or a.Origin.DistanceTo(b.Origin) > 0.0002
        or not (
            a.IsConnected
            and b.IsConnected
            and a.IsConnectedTo(b)
            and b.IsConnectedTo(a)
        )
    ):
        return False
    for end, other in [(a, b), (b, a)]:
        refs = [
            r
            for r in end.AllRefs
            if r.ConnectorType == other.ConnectorType and r.Owner.Id != end.Owner.Id
        ]
        if (
            len(refs) != 1
            or refs[0].Owner.Id != other.Owner.Id
            or refs[0].Id != other.Id
        ):
            return False
    return True


def join_faces(a, b):
    """A direct joint is allowed only at two prescribed, opposing faces."""
    if (
        a.Domain != b.Domain
        or a.Shape != b.Shape
        or a.Origin.DistanceTo(b.Origin) > 0.0002
        or a.CoordinateSystem.BasisZ.DotProduct(b.CoordinateSystem.BasisZ) > -0.9997
    ):
        raise ValueError(
            "Port geometry differs between "
            + str(a.Owner.Id)
            + " and "
            + str(b.Owner.Id)
        )
    if not a.IsConnected and not b.IsConnected:
        a.ConnectTo(b)
    if not physical_pair(a, b):
        raise ValueError(
            "Missing reciprocal direct link between "
            + str(a.Owner.Id)
            + " and "
            + str(b.Owner.Id)
        )
