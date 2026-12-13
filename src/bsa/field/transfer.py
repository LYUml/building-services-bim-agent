"""Project transfer-air paths and size additional clear openings without granting approval."""

from itertools import combinations
import math
import networkx as nx
from . import spaces

SCALE = 1000


def transfers(elements, rooms, duties, air):
    from .routes import envelope
    from .search import adjacency

    g = nx.DiGraph()
    src, sink = ("source",), ("sink",)
    g.add_nodes_from([src, sink])
    need = 0
    for key, (role, q) in duties.items():
        supply = role == "S"
        cap = round(q * SCALE)
        g.add_edge(*((src, key) if supply else (key, sink)), capacity=cap, weight=0)
        if supply:
            need += cap
    velocity = air["door_ms"]
    if velocity < 0 or air["door_free_mm"] < 0:
        raise ValueError("Invalid opening design")

    # A separate node preserves parallel doors. Positive costs prevent circulation.
    def passage(pair, capacity, price, tag):
        for u in pair:
            g.add_edge(u, tag, capacity=capacity, weight=price)
            g.add_edge(tag, u, capacity=capacity, weight=0)

    doors = []
    choices = []
    banned = set(air.get("protected_ids", []))
    pairs = set()
    for e in elements:
        if e["kind"] != "DOOR" or e["id"] in banned:
            continue
        p = e["p"]
        adj = sorted((p.distance(r["p"]), r["id"]) for r in rooms)
        if len(adj) < 2 or adj[1][0] > 0.07:
            continue
        pair = [a[1] for a in adj[:2]]
        if banned.intersection(pair):
            continue
        span = spaces.frame(p)[0]
        cap = math.floor(span * air["door_free_mm"] * 0.001 * velocity * 3600 * SCALE)
        item = dict(
            id=e["id"],
            rooms=pair,
            xy=spaces.xy(p.centroid),
            capacity_m3h=cap / SCALE,
            span_m=span,
        )
        passage(pair, cap, 1, ("door", e["id"]))
        doors.append(item)
        choices.append(dict(door=e["id"], kind="door grille", **item))
        pairs.add(frozenset(pair))
    initial, cut = nx.minimum_cut(g, src, sink)
    available = initial
    if initial < need and velocity > 0:
        area = envelope(elements, rooms, rooms[0]["unit"])
        walls = [e for e in elements if e["kind"] == "WALL"]
        obstacles = [
            e
            for e in elements
            if e["id"] in banned or e["kind"] in spaces.KEEP_OUT | {"WINDOW", "DOOR"}
        ]
        for a, b in combinations(rooms, 2):
            pair = [a["id"], b["id"]]
            if banned.intersection(pair) or frozenset(pair) in pairs:
                continue
            if a["p"].distance(b["p"]) > 0.42:
                continue
            valid = area
            for e in [*obstacles, *rooms]:
                if e["id"] not in pair and e["p"].distance(a["p"]) < 0.5:
                    valid = valid.difference(e["p"])
            loc = adjacency(a, b, valid, walls)
            if not loc or banned.intersection(loc["wall_ids"]):
                continue
            if not loc["open"] and not loc["wall_ids"]:
                continue
            tag = "T-" + str(len(choices) + 1)
            choices.append(
                dict(
                    door=tag,
                    rooms=pair,
                    kind="verify clear passage" if loc["open"] else "partition grille",
                    **loc,
                )
            )
        # Trial clear strip limits per passage. Dimensions are a design proposal.
        for i, c in enumerate(choices):
            area_m2 = min(0.6, c["span_m"] * 0.8) * air.get(
                "transfer_max_clear_height_m", 0.16
            )
            cap = math.floor(area_m2 * velocity * 3600 * SCALE)
            if cap <= 0:
                continue
            price = {
                "verify clear passage": 10,
                "door grille": 100,
                "partition grille": 10000,
            }[c["kind"]]
            passage(c["rooms"], cap, price, ("add", i))
        flows = nx.max_flow_min_cost(g, src, sink)
    else:
        flows = {}
    corrections = []
    for i, c in enumerate(choices):
        tag = ("add", i)
        if tag not in g:
            continue
        amount = sum(flows[tag].values())
        g.remove_node(tag)
        if amount:
            cm2 = math.ceil(amount / SCALE * 1e4 / (3600 * velocity))
            passage(
                c["rooms"], math.floor(cm2 * 0.0001 * velocity * 3600 * SCALE), 2, tag
            )
            corrections.append(
                dict(
                    **c,
                    mark="T" + str(len(corrections) + 1),
                    additional_free_cm2=cm2,
                    design_m3h=amount / SCALE,
                    approval_required=True,
                )
            )
    # Independent maximum-flow check with only retained, rounded proposals.
    available, actual = nx.maximum_flow(g, src, sink)
    ledger = []
    for tag in g:
        if not isinstance(tag, tuple) or tag[0] not in ("door", "add"):
            continue
        record = doors if tag[0] == "door" else choices
        key = tag[1] if tag[0] == "door" else record[tag[1]]["door"]
        for u in g[tag]:
            delta = actual[u][tag] - actual[tag][u]
            if delta > 0:
                ledger.append(
                    dict(
                        opening=key,
                        origin=u,
                        destination=next(r for r in g[tag] if r != u),
                        flow_m3h=delta / SCALE,
                    )
                )
    return dict(
        assumed_door_capacity_m3h=initial / SCALE,
        shortfall_m3h=(need - initial) / SCALE,
        doors=doors,
        proposed_openings=corrections,
        remaining_m3h=(need - available) / SCALE,
        upstream_of_cut=sorted(k for k in cut[0] if isinstance(k, str)),
        projected_transfers=ledger,
        approval_required=bool(corrections),
        design_speed_ms=velocity,
    )
