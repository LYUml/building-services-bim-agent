"""Fail closed on a missing duct, wrong network, swapped terminal or nonphysical edge."""

import math
import networkx as nx
from bsa.field.routes import section
from .network import metrics


def audit(m, b, a, receipt):
    items = receipt["items"]
    nodes = a["nodes"]
    ducts = a["ducts"]
    faults = []

    def check(ok, where, message):
        if not ok:
            faults.append(str(where) + " / " + message)

    check(
        set(items) == set(nodes) | set(ducts),
        "inventory",
        "missing or additional objects",
    )
    check(len(items) == receipt["editable"], "inventory", "edit rollback")
    check(
        len(set(o["uid"] for o in items.values())) == len(items),
        "inventory",
        "duplicated unique id",
    )
    check(
        receipt["walls"] >= m["storeys"] * (len(m["outline"]) - 1) + 4
        and receipt["floors"] == m["storeys"] + 2,
        "shell",
        "missing enclosure or plate",
    )
    check(
        len(receipt["views"]) == m["storeys"] + 2
        and len(receipt["fields"]) == 5
        and len(set(receipt["fields"])) == 5,
        "sheet",
        "views or schedule",
    )
    alerts = receipt["warnings"] + [x["message"] for x in receipt["alerts"]]
    for msg in set(alerts):
        check("slightly off axis" in msg, "Revit", msg)
    network = nx.DiGraph()
    readings = {}
    for k, r in items.items():
        check(k == r["mark"] and not r["pinned"], k, "mark or edit lock")
        if k in nodes:
            check(math.dist(nodes[k]["xyz"], r["xyz"]) < 0.001, k, "device position")
            if nodes[k]["kind"] == "terminal":
                exp = ducts["B" + k]
                check(
                    r.get("writable_flow") is True
                    and abs(r["airflow"] - exp["q"]) < 0.1,
                    k,
                    "editable terminal duty",
                )
                label = f"{k} D{int(exp['mm'])} {int(exp['q'])} m3/h"
                check(
                    any(" ".join(t.split()) == label for t in receipt["labels"]),
                    k,
                    "annotation missing",
                )
        required = (
            sum(k in (d["a"], d["b"]) for d in ducts.values()) if k in nodes else 2
        )
        check(len(r["ports"]) == required, k, "port count")
        for edge in r["ports"]:
            owners = edge["owners"]
            valid = (
                edge["connected"]
                and len(owners) == 1
                and isinstance(owners[0], str)
                and owners[0] in items
            )
            check(
                valid,
                k,
                "unregistered physical neighbour"
                if edge["connected"]
                else "physical break",
            )
            if valid and edge["direction"] == "Out":
                network.add_edge(k, owners[0])
    for k, d in ducts.items():
        if k not in items:
            continue
        o = items[k]
        check(o["system"] == "AT-" + d["system"], k, "system membership")
        check(
            abs(o["q"] - d["q"]) < 0.1,
            k,
            "duct duty %.2f vs %.2f m3/h" % (o["q"], d["q"]),
        )
        check(
            abs(o["mm"] - d["mm"]) < 0.1 and abs(o["m"] - d["m"]) < 0.001,
            k,
            "duct size or length",
        )
        for src, dst, xyz in [(d["a"], k, d["start"]), (k, d["b"], d["end"])]:
            for u, v, side in [(src, dst, "Out"), (dst, src, "In")]:
                actual = [
                    x
                    for x in items.get(u, {}).get("ports", [])
                    if x["owners"] == [v] and x["direction"] == side
                ]
                check(
                    len(actual) == 1
                    and abs(actual[0]["flow"] - d["q"]) < 0.1
                    and abs(actual[0]["mm"] - d["mm"]) < 0.1
                    and math.dist(actual[0]["xyz"], xyz) < 0.001,
                    u,
                    "connection to " + v,
                )
        if o["q"] > 0 and o["mm"] > 0:
            v, dyn, grad, _ = section(o["q"], o["mm"], False, b)
            readings[k] = dict(
                d,
                q=o["q"],
                mm=o["mm"],
                m=o["m"],
                velocity_ms=v,
                gradient=grad,
                pa=grad * o["m"] + dyn * b["exit_k"],
            )
    for key, path in a["paths"].items():
        x, y = ("OA", key) if key[0] == "S" else (key, "EA")
        chain = (
            nx.shortest_path(network, x, y)
            if x in network and y in network and nx.has_path(network, x, y)
            else []
        )
        check(
            "AHU" in chain
            and [c for c in chain if c in ducts]
            == (path if key[0] == "S" else path[::-1]),
            key,
            "weather-to-terminal trace",
        )
    if faults:
        priority = (
            "physical break",
            "unregistered physical neighbour",
            "duct duty",
            "annotation missing",
        )
        faults.sort(
            key=lambda s: next(
                (i for i, v in enumerate(priority) if v in s), len(priority)
            )
        )
        raise ValueError("Reopened RVT / " + " | ".join(faults[:16]))
    performance = metrics(b, readings, a["paths"])
    return dict(
        ducts=readings,
        paths=a["paths"],
        traced=len(a["paths"]),
        checked=len(items),
        nodes=nodes,
        alerts=alerts,
        **performance,
    )
