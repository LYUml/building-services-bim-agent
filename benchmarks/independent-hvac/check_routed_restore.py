"""Strict restoration after two independently verified load orders.

Require the first and third issues to reproduce the same design, annual
outputs, plotted sheets and native services. Rebuilt Revit IDs may differ.
"""

from collections import Counter
import math

from check_room_reselection import same
from parity import read, require


def services(native):
    marks = {v["unique_id"]: v["mark"] for v in native["elements"]}
    items = {v["mark"]: v for v in native["elements"]}
    require(
        items and len(marks) == len(items) == len(native["elements"]),
        "Restored service marks",
    )
    ports = Counter()
    for mark, row in items.items():
        for c in row["connectors"]:
            refs = [
                r
                for r in c["references"]
                if r["reciprocal_reference"] and r["api_connected_to"]
            ]
            require(
                len(refs) == 1 and refs[0]["owner_unique_id"] in marks,
                "Missing physical neighbour " + mark,
            )
            partner = marks[refs[0]["owner_unique_id"]]
            ports[mark, partner, c["domain"], c["direction"]] += 1
    return items, ports


def zones(native):
    records = native["access_zones"]
    shapes = {
        r["mark"]: tuple(
            sorted(tuple(round(x, 5) for x in p) for p in r["upper"] + r["lower"])
        )
        for r in records
    }
    require(len(records) == len(shapes), "Duplicate access bay")
    return shapes


def displayed(native, cells):
    air = Counter((r["role"], r["mark"], r["text"]) for r in cells["verified_cells"])
    pipes = Counter(
        (row["mark"], row["service"], row["diameter"], row["length"], row["comment"])
        for table in native["pipe_tables"]
        for row in table["rows"]
    )
    return air, pipes


def physical(left, right, old_cells, new_cells):
    a, p = services(left)
    b, q = services(right)
    require(p == q and a.keys() == b.keys(), "Restored physical graph")
    for mark, row in a.items():
        item = b[mark]
        same(mark, row, item)
        for c in row["connectors"]:
            destinations = [
                d
                for d in item["connectors"]
                if math.dist(c["origin_m"], d["origin_m"]) < 1e-5
            ]
            require(
                len(destinations) == 1
                and math.dist(c["normal"], destinations[0]["normal"]) < 1e-5,
                "Restored direction " + mark,
            )
    require(zones(left) == zones(right), "Restored access bays")
    air, pipes = displayed(left, old_cells)
    require((air, pipes) == displayed(right, new_cells), "Restored displayed schedules")
    return dict(
        components=len(a),
        ports=sum(p.values()),
        access=len(zones(left)),
        flow_cells=sum(air.values()),
        pipe_rows=sum(pipes.values()),
    )


def same_source(previous, restored):
    def design(path):
        data = read(path)
        del data["source"]
        return data

    for name in ("design.json", "layout.json"):
        require(
            design(previous / name) == design(restored / name),
            "Restoration changed " + name,
        )
    runs = [read(x / "annual.json")["issued"] for x in (previous, restored)]
    require(
        runs[0].keys() == runs[1].keys() == {"declared", "outdoors"},
        "Missing restored annual cases",
    )
    for key, row in runs[0].items():
        other = runs[1][key]
        require(
            row["engine"] == other["engine"]
            and row["result"] == other["result"]
            and all(
                row["files"][n] == other["files"][n]
                for n in ("model.idf", "climate.epw", "hvac.csv")
            ),
            "Restored operating case " + key,
        )


def compare(previous, first_capture, restored, capture):
    import pymupdf

    same_source(previous, restored)
    result = physical(
        read(first_capture / "services.json"),
        read(capture / "services.json"),
        read(first_capture / "airflow-cells.json"),
        read(capture / "airflow-cells.json"),
    )
    original, current = [
        read(x / "routed-issue.json")["drawings"] for x in (previous, restored)
    ]
    require(original.keys() == current.keys() and original, "Restored sheet inventory")

    def raster(path):
        with pymupdf.open(path) as doc:
            require(len(doc) == 1, "Single-sheet plot required")
            return doc[0].get_pixmap(dpi=120, alpha=False).tobytes("png")

    for name in original:
        leaf = name + "/Drawing.pdf"
        require(
            raster(previous / leaf) == raster(restored / leaf),
            "Restored drawing differs " + name,
        )
    return dict(
        **result,
        identical_plots=len(original),
        identical_annual_cases=2,
        design_accepted=False,
    )
