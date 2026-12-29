"""Configure and independently read the A3 paper viewport. No plotter is invoked."""

from math import dist, isclose

NAME = "A3 - Coordination"
VIEWS = "VIEWPORTS"
WIDTH, HEIGHT = 420, 297


def setup(document, sheet):
    from ezdxf.lldxf.const import VSF_LOCK_ZOOM

    document.layers.new(VIEWS, dxfattribs={"plot": 0})
    layout = document.layout()
    document.layouts.rename(layout.name, NAME)
    layout.page_setup(
        size=(WIDTH, HEIGHT), margins=(0, 0, 0, 0), units="mm", scale=(1, 1), name="ISO_full_bleed_A3"
    )
    layout.set_plot_type(5)
    layout.print_lineweights(True)
    layout.scale_lineweights(False)
    layout.set_plot_style("monochrome.ctb")
    left, bottom, right, top = sheet["window"]
    layout.add_viewport(
        center=(WIDTH / 2, HEIGHT / 2),
        size=(WIDTH, HEIGHT),
        view_center_point=((left + right) / 2, (bottom + top) / 2),
        view_height=top - bottom,
        dxfattribs={"layer": VIEWS, "flags": VSF_LOCK_ZOOM},
    )
    document.layouts.set_active_layout(NAME)
    document.header["$TILEMODE"] = 0


def inspect(document, sheet):
    from ezdxf.lldxf.const import VSF_LOCK_ZOOM

    layout = document.layout(NAME)
    cfg = layout.dxf
    if (
        document.header["$TILEMODE"] != 0
        or document.active_layout().name != NAME
        or (cfg.paper_width, cfg.paper_height) != (WIDTH, HEIGHT)
        or cfg.plot_type != 5
        or cfg.plot_paper_units != 1
        or cfg.plot_rotation != 0
        or cfg.scale_numerator != 1
        or cfg.scale_denominator != 1
        or cfg.current_style_sheet != "monochrome.ctb"
        or document.layers.get(VIEWS).dxf.plot
    ):
        raise ValueError("Changed A3 paper layout, plot scale or viewport layer")
    views = [v for v in layout.viewports() if v.dxf.id != 1]
    if len(views) != 1 or len(layout) != 2:
        raise ValueError("Expected one model viewport in paper space")
    view = views[0]
    p = view.dxf
    if (
        not p.flags & VSF_LOCK_ZOOM
        or p.layer != VIEWS
        or p.status < 1
        or p.view_twist_angle != 0
        or view.frozen_layers
        or p.width != WIDTH
        or p.height != HEIGHT
        or dist(tuple(p.center)[:2], (WIDTH / 2, HEIGHT / 2)) > 1e-6
        or not isclose(p.view_height / p.height, sheet["scale"], abs_tol=1e-8)
    ):
        raise ValueError("Changed paper viewport, lock, orientation or scale")
    cx, cy = tuple(p.view_center_point)[:2]
    h = p.view_height / 2
    w = h * p.width / p.height
    delta = dist((cx - w, cy - h, cx + w, cy + h), sheet["window"])
    if delta > 1e-5:
        raise ValueError("Changed model window in A3 viewport")
    return dict(
        layout=NAME,
        locked=True,
        scale_denominator=p.view_height / p.height,
        window_error_mm=delta,
        paper_mm=[cfg.paper_width, cfg.paper_height],
        plot_style=cfg.current_style_sheet,
        native_plot_verified=False,
    )
