"""A1 mechanical drawing template with dimensions in paper millimetres."""


class Page:
    def __init__(self, m, name, title, scale, origin, *, register=False, not_to_scale=False):
        self.scale = scale
        self.origin = origin
        layers = {
            "A-WALL": (8, 18),
            "A-OPEN": (9, 13),
            "H-SUPPLY": (5, 50),
            "H-EXTRACT": (30, 35),
            "H-UNIT": (7, 40),
            "H-CUT": (3, 25),
            "H-GRID": (8, 13),
            "H-NOTE": (7, 18),
            "H-DIM": (7, 18),
        }
        self.doc = dict(
            schema="bsa.drawing-document/1",
            source=m["source"],
            units="mm",
            blocks={},
            entities=[],
            layers={k: dict(color=c, lineweight=w) for k, (c, w) in layers.items()},
            sheet=dict(
                paper="A1",
                scale=scale,
                title=title,
                number=name,
                typeface="sans",
                window=self.pt(0, 0) + self.pt(836, 588),
                reference_length=50 * scale,
            ),
        )
        # A scaled detail can use the same header as a paper-space schedule.
        not_to_scale = not_to_scale or (register and scale == 1)
        if not_to_scale:
            self.doc["sheet"]["not_to_scale"] = not_to_scale
        for y in [571, 534, 49]:
            self.line(6, y, 830, y)
        self.line(610, 5, 610, 49)
        self.text(
            14,
            576,
            m.get("label", "HVAC    /    VENTILATION    /    AIR BALANCE")
            if register
            else "HVAC    /    "
            + m["building"]
            + "    /    "
            + m["ifc_scope"]["storey"],
            3.7,
            True,
        )
        self.text(676, 576, "MECHANICAL    /    FOR REVIEW", 3.7, True)
        title_id = self.text(14, 549, title, 8, True)
        self.text(
            14,
            34,
            m["source"]
            if register
            else m["source"] + "    /    IFC    " + m["ifc_sha256"][:16],
            4,
            True,
        )
        self.text(14, 24, m["credit"], 3.1)
        self.text(
            139,
            9,
            m.get(
                "note",
                "Review pressure allowances, fan controls and damper authority before installation.",
            )
            if register
            else m.get(
                "plan_note",
                "Proposed service spaces and wall penetrations. Confirm structure, fire protection, access and equipment before use.",
            ),
            3.1,
        )
        number_scale_id = self.text(
            623,
            29,
            name + ("    /    NTS" if not_to_scale else "    /    1 : " + str(scale)),
            6,
            True,
        )
        self.text(
            623,
            11,
            m.get("units", "Diameter in mm    /    Airflows in L/s")
            if register
            else m.get("plan_units", "Dimensions in mm    /    Airflows in m3/h"),
            3.4,
        )
        self.doc["sheet"]["title_block"] = dict(
            title_id=title_id, number_scale_id=number_scale_id, reference_start_mm=[14, 11]
        )

    def pt(self, x, y):
        return [
            float(round(self.origin[0] + x * self.scale, 5)),
            float(round(self.origin[1] + y * self.scale, 5)),
        ]

    def put(self, kind, layer, **props):
        self.doc["entities"].append(
            dict(
                id="A" + str(1 + len(self.doc["entities"])),
                kind=kind,
                layer=layer,
                source=self.doc["source"],
                classification="given" if layer.startswith("A-") else "design_target",
                **props,
            )
        )

    def line(self, x, y, u, v, ink="H-GRID"):
        self.put("line", ink, start=self.pt(x, y), end=self.pt(u, v))

    def text(self, x, y, s, h=3.4, bold=False):
        self.put(
            "text",
            "H-NOTE",
            insert=self.pt(x, y),
            text=str(s),
            height=h * self.scale,
            rotation=0,
            **({"emphasis": "bold"} if bold else {}),
        )
        return self.doc["entities"][-1]["id"]

    def dim(self, x, y, u, v, gap):
        self.put(
            "dimension",
            "H-DIM",
            p1=self.pt(x, y),
            p2=self.pt(u, v),
            distance=gap * self.scale,
            text_height=3.2 * self.scale,
        )

    def poly(self, points, ink):
        self.put("polyline", ink, points=[self.pt(*p) for p in points], closed=True)

    def world(self, x, y):
        return (
            (1000 * x - self.origin[0]) / self.scale,
            (1000 * y - self.origin[1]) / self.scale,
        )

    def table(self, x, y, width, cols, headers, data, pitch=13):
        for idx, row in enumerate([headers, *data]):
            yy = y - idx * pitch
            self.line(x, yy - 4, x + width, yy - 4)
            for col, value in zip(cols, row, strict=True):
                self.text(x + col, yy, value, 3.2 if idx else 3.1, idx == 0)
