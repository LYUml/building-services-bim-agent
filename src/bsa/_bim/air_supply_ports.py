"""Native supply component categories, identities and port directions."""

TERMINAL = "OST_DuctTerminal"
DUCTS = {"OST_DuctCurves", "OST_FlexDuctCurves"}
FITTINGS = {"Elbow", "Tee", "Cross", "Transition", "Union", "TapAdjustable", "TapPerpendicular",
            "Wye", "MultiPort", "Cap"}


def index(frame):
    owners = {}
    uids = set()
    for e in frame["elements"]:
        key = e["id"]
        if (
            key in owners
            or e["uid"] in uids
            or len({p["id"] for p in e["ports"]}) != len(e["ports"])
        ):
            raise ValueError(f"Duplicate native identity at {key}")
        owners[key] = e
        uids.add(e["uid"])
    return owners


def supply(port, way, member):
    if port.get("direction") != way or port.get("system_type") != "SupplyAir":
        raise ValueError(f"Expected {way} supply port on {member} at {port['id']}")
