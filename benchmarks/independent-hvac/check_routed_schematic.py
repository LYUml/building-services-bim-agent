"""Read circuit diagrams from native AutoCAD exports and reconcile each physical run."""

from collections import Counter, defaultdict

from parity import require


def edge(layer, a, b):
    return layer, tuple(
        sorted((tuple(round(x, 4) for x in a), tuple(round(x, 4) for x in b)))
    )


def sheet(doc, source, numbers, rows, losses, seen, indices):
    """Use the diagram's own box centres. No layout engine or issued geometry."""
    cad = doc.modelspace()
    bars = sorted(
        (
            segment.dxf.start.y
            for segment in cad.query('LINE[layer=="H-GRID"]')
            if abs(segment.dxf.start.x - 14) < 1e-5
            and abs(segment.dxf.end.x - 822) < 1e-5
            and abs(segment.dxf.start.y - segment.dxf.end.y) < 1e-5
        ),
        reverse=True,
    )
    require(
        len(bars) >= 2 and min(bars) >= 57 and max(bars) == 496, "Missing circuit bands"
    )
    labels = {}
    for t in cad.query('TEXT[layer=="H-NOTE"]'):
        x, y = t.dxf.insert.vec2
        if not bars[-1] < y < bars[0]:
            continue
        key = (round(x, 4), round(y, 4))
        require(key not in labels, "Overprinted schematic label")
        labels[key] = " ".join(t.dxf.text.split())

    def pop(x, y):
        return labels.pop((round(x, 4), round(y, 4)), "")

    def gather(x, y, start, end):
        keys = sorted(
            [k for k in labels if abs(k[0] - x) < 1e-4 and start <= k[1] - y <= end],
            reverse=True,
        )
        return "".join(labels.pop(k) for k in keys)

    boxes = []
    for obj in cad.query('*[layer=="H-UNIT"]'):
        require(
            obj.dxftype() == "LWPOLYLINE" and obj.closed and not obj.has_arc,
            "Schematic node outline",
        )
        pts = list(obj.get_points("xy"))
        require(len(pts) == 4, "Schematic node sides")
        x, y = [sum(v) / 4 for v in zip(*pts)]
        require(
            all(
                abs(abs(u - x) - 27) < 1e-5 and abs(abs(v - y) - 12) < 1e-5
                for u, v in pts
            )
            and all(
                (abs(a[0] - b[0]) < 1e-5) != (abs(a[1] - b[1]) < 1e-5)
                for a, b in zip(pts, pts[1:] + pts[:1])
            ),
            "Schematic node dimensions",
        )
        mark = gather(x - 23, y, -4, 8)
        require(mark in source["nodes"], "Missing marked equipment on diagram " + mark)
        kind = source["nodes"][mark]["kind"]
        role = {
            "terminal": "Terminal",
            "heater": "Heater",
            "hood": "Hood",
            "joint": "Fitting",
            "AHU": "Unit",
        }[kind]
        require(pop(x - 23, y - 9) == role, "Schematic role " + mark)
        boxes.append((mark, x, y))
    expected = Counter()
    actual = Counter()
    for obj in cad:
        layer = obj.dxf.layer
        if layer in ("H-SUPPLY", "H-EXTRACT"):
            require(obj.dxftype() == "LINE", "Schematic line required")
            actual[edge(layer, obj.dxf.start.vec2, obj.dxf.end.vec2)] += 1
    count = 0
    for top, base in zip(bars, bars[1:]):
        cy = (top + base) / 2
        code = gather(16, cy, -3, 4)
        require(code in source["circuits"], "Missing schematic circuit " + code)
        circuit = source["circuits"][code]
        system = circuit["system"]
        supply = system in ("S", "EA")
        role = {
            "S": "Supply",
            "OA": "Intake",
            "EA": "Discharge",
            "E": "Return",
            "X": "Extract",
        }[system]
        heading = pop(16, cy + 11).split()
        require(len(heading) >= 2 and heading[1] == role, "Circuit legend " + code)
        layer = "H-EXTRACT" if system in ("E", "X", "EA") else "H-SUPPLY"
        total = sum(source["nodes"][tag]["duty_m3h"] for tag in losses[code])
        maximum = max(losses[code].values())
        require(
            pop(16, cy - 12) == f"{total:.1f} m3/h {maximum:.2f} Pa",
            "Circuit duty " + code,
        )
        group = [v for v in boxes if base + 12 < v[2] < top - 12]
        nodes = {k: (x, y) for k, x, y in group}
        require(len(group) == len(nodes) >= 2, "Duplicate schematic node")
        count += len(group)
        root = min(nodes, key=lambda k: nodes[k][0])
        parent = defaultdict(list)
        for key, (x, y) in nodes.items():
            if key == root:
                continue
            hit = [
                mark
                for mark, link in circuit["ducts"].items()
                if link["b" if supply else "a"] == key
            ]
            require(len(hit) == 1, "Unexpected endpoint " + key)
            tag = hit[0]
            require(tag not in seen, "Repeated duct on schematic " + tag)
            seen.add(tag)
            earlier = circuit["ducts"][tag]["a" if supply else "b"]
            require(
                earlier in nodes and nodes[earlier][0] + 120 <= x, "Wrong parent " + tag
            )
            parent[earlier].append(y)
            start = nodes[earlier][0] + 39
            end = x - 27
            expected[edge(layer, (start, y), (end, y))] += 1
            tip = end - 1 if supply else start + 1
            for sign in (-1, 1):
                expected[
                    edge(layer, (tip, y), (tip + (-4 if supply else 4), y + sign * 1.7))
                ] += 1
            diameter, volume = rows[tag][3:5]
            require(
                gather(start + 8, y, 2, 13) == tag
                and pop(start + 8, y - 7) == f"D{diameter:g} {volume:.1f}",
                "Schematic branch size or flow " + tag,
            )
        for key, (x, y) in nodes.items():
            if key in parent:
                levels = parent[key]
                require(
                    min(levels) - 1e-4 <= y <= max(levels) + 1e-4,
                    "Detached rail " + key,
                )
                expected[edge(layer, (x + 27, y), (x + 39, y))] += 1
                if len(levels) > 1:
                    expected[
                        edge(layer, (x + 39, min(levels)), (x + 39, max(levels)))
                    ] += 1
            elif key in losses[code]:
                item = source["nodes"][key]
                name = "OUTSIDE"
                if item["kind"] == "terminal":
                    name = numbers[item["room"]]
                    if len(name) > 19:
                        name = item["room"]
                pa = losses[code][key]
                require(
                    gather(738, y, -1, 10) == " ".join(name.split())
                    and pop(738, y - 6) == f"Path {pa:.2f} Pa"
                    and pop(738, y - 12) == f"Trim {maximum - pa:.2f} Pa",
                    "Schematic room or loss " + key,
                )
                flag = pop(789, y - 6)
                if flag:
                    require(
                        flag == "INDEX"
                        and abs(maximum - pa) < 1e-5
                        and code not in indices,
                        "Incorrect index " + code,
                    )
                    indices[code] = key
            else:
                require(pop(739, y - 1) == "CONT. BY MARK", "Unexplained break " + key)
    require(
        actual == expected and not labels and count == len(boxes),
        "Unmatched schematic arrows, junctions or annotations",
    )
    return len(bars) - 1
