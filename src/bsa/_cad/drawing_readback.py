"""Compare the editable model, symbols and rendered native dimension graphics."""

from collections import Counter
from math import cos, radians, sin

from .cad_path_checks import equivalent


_FIELDS = {
    "LINE": ("start", "end"),
    "LWPOLYLINE": ("elevation", "const_width"),
    "CIRCLE": ("center", "radius"),
    "ARC": ("center", "radius", "start_angle", "end_angle"),
    "TEXT": ("text", "insert", "height", "rotation", "style", "width", "oblique", "halign", "valign"),
    "INSERT": ("name", "insert", "xscale", "yscale", "zscale"),
    "DIMENSION": ("dimtype", "defpoint", "defpoint2", "defpoint3", "text", "text_midpoint", "dimstyle",
                  "insert", "attachment_point", "oblique_angle", "text_rotation", "horizontal_direction"),
    "MTEXT": ("insert", "style", "char_height", "attachment_point", "width", "flow_direction", "bg_fill"),
    "POINT": ("location",),
}
_DIMENSION_STYLE = (
    "dimlfac", "dimscale", "dimtxt", "dimasz", "dimgap", "dimexo", "dimexe", "dimdec",
    "dimtxsty", "dimzin", "dimrnd", "dimpost", "dimlunit", "dimtad", "dimtih", "dimtoh",
    "dimsd1", "dimsd2", "dimse1", "dimse2", "dimalt", "dimtol", "dimtfill",
)


def dimension_caption(dimension):
    """BSA emits one centred, plain numeric MTEXT in each aligned dimension."""
    block = dimension.get_geometry_block()
    if block is None:
        raise ValueError("Missing dimension graphics")
    labels = list(block.query("MTEXT"))
    if len(labels) != 1 or labels[0].dxf.attachment_point != 5:
        raise ValueError("Expected one centred dimension label")
    return labels[0]


def _direction(angle):
    # DXF permits coterminal rotations and uses a direction vector for native MTEXT.
    angle = radians(angle)
    return [cos(angle), sin(angle)]


def _dimension(entity):
    style = entity.get_dim_style()
    overrides = entity.get_acad_dstyle(style)
    settings = {k: overrides.get(k, getattr(style.dxf, k)) for k in _DIMENSION_STYLE}
    if "dimdsep" in overrides:
        settings["dimdsep"] = overrides["dimdsep"]
    dimension_caption(entity)
    block = entity.get_geometry_block()
    graphics = []
    for part in block:
        if part.dxftype() not in ("LINE", "INSERT", "MTEXT", "POINT"):
            raise ValueError("Unexpected part in aligned dimension")
        graphics.append(_record(part))
    return dict(measurement=float(entity.get_measurement()), dimension_style=settings,
                axis=_direction(entity.dxf.angle), graphics=graphics,
                origin=list(block.block.dxf.base_point),
                flips=[entity.dxf.flip_arrow_1 or 0, entity.dxf.flip_arrow_2 or 0])


def _plain(value):
    return value if value is None or isinstance(value, (int, float, str)) else list(value)


def _record(entity):
    kind = entity.dxftype()
    attrs = entity.dxf
    if kind not in _FIELDS:
        raise ValueError("Unexpected entity in drawing: " + kind)
    fields = ("layer", "color", "lineweight", "ltscale", "invisible", *_FIELDS[kind])
    row = {key: _plain(getattr(attrs, key)) for key in fields}
    row.update(type=kind, linetype=attrs.linetype.casefold())
    if attrs.hasattr("true_color"):
        row["color"] = ("rgb", attrs.true_color)
    if attrs.is_supported("extrusion"):
        row["extrusion"] = list(attrs.extrusion)
    if kind == "TEXT" and (attrs.halign or attrs.valign):
        row["align_point"] = list(attrs.align_point)
        if attrs.halign not in (3, 5):
            # AutoCAD regenerates the unused left-baseline point for justified text.
            del row["insert"]
    elif kind == "LWPOLYLINE":
        row.update(points=[[float(c) for c in v] for v in entity.get_points()], closed=entity.closed)
    elif kind == "INSERT":
        row["orientation"] = _direction(attrs.rotation)
    elif kind == "DIMENSION":
        row.update(_dimension(entity))
    elif kind == "MTEXT":
        row.update(text=entity.text, orientation=_direction(entity.get_rotation()), width=attrs.width or 0.0)
        # The native writer uses ByStyle for left-to-right text and an explicit
        # zero for an unbounded line. A vertical style has a different direction.
        if attrs.flow_direction == 5:
            row["flow_direction"] = 3 if entity.doc.styles.get(attrs.style).dxf.flags & 4 else 1
    if entity.has_xdata("BSA_DRAWING"):
        row["identity"] = [v.value for v in entity.get_xdata("BSA_DRAWING")]
    return row


def audit(source, actual):
    """Compare editable model entities and authored symbol definitions after reopening."""
    import ezdxf

    return compare_documents(ezdxf.readfile(source), ezdxf.readfile(actual))


def _layer_style(layer):
    appearance = layer.rgb if layer.rgb is not None else abs(layer.dxf.color)
    return (appearance, layer.is_off(), layer.dxf.flags, layer.dxf.linetype, layer.dxf.lineweight, layer.dxf.plot)


def _symbols(document):
    names = {x.name for x in document.blocks if not x.is_any_layout
             and any(e.has_xdata("BSA_DRAWING") for e in x)}
    for dim in document.modelspace().query("DIMENSION"):
        block = dim.get_geometry_block()
        if block is None:
            raise ValueError("Missing dimension graphics")
        names.update(e.dxf.name for e in block.query("INSERT"))
    return names


def compare_documents(a, b):
    if a.units != b.units:
        raise ValueError("Native drawing units changed")
    for layer in a.layers:
        if layer.dxf.name not in b.layers or _layer_style(layer) != _layer_style(b.layers.get(layer.dxf.name)):
            raise ValueError("Native layer styling or visibility changed")
    for name in ("BSA_BODY", "BSA_HEADING"):
        if name in a.styles:
            original = a.styles.get(name)
            actual = b.styles.get(name) if name in b.styles else None
            if (actual is None or original.dxf.font.casefold() != actual.dxf.font.casefold()
                    or original.get_extended_font_data() != actual.get_extended_font_data()
                    or any(getattr(original.dxf, key) != getattr(actual.dxf, key)
                           for key in ("flags", "height", "width", "oblique", "generation_flags", "bigfont"))):
                raise ValueError("Native sheet typeface changed: " + name)
    for layout in [None, *sorted(_symbols(a))]:
        if layout is None:
            x, y = a.modelspace(), b.modelspace()
        else:
            if layout not in b.blocks:
                raise ValueError("Missing drawing symbol: " + layout)
            x, y = a.blocks[layout], b.blocks[layout]
            if not equivalent(list(x.block.dxf.base_point), list(y.block.dxf.base_point)):
                raise ValueError("Drawing symbol origin changed: " + layout)
        mismatch = "Native editable entity or symbol mismatch: " + (layout or "modelspace")
        if len(x) != len(y):
            raise ValueError(mismatch + " entity count")
        for index, (source, actual) in enumerate(zip(x, y, strict=True), 1):
            expected, observed = _record(source), _record(actual)
            if not equivalent(expected, observed):
                detail = source.dxftype()
                if "graphics" in expected and not equivalent(expected["graphics"], observed.get("graphics")):
                    detail = "dimension graphics"
                raise ValueError(f"{mismatch} #{index} {detail}")
    return dict(model_entities=len(a.modelspace()),
                entity_types=dict(Counter(e.dxftype() for e in a.modelspace())),
                editable_entity_correspondence=True, dimension_rendering_visual_review="pending")
