"""Configure and independently read the A3 paper viewport. No plotter is invoked."""

from math import dist, isclose

NAME = "A3 - Coordination"
VIEWS = "VIEWPORTS"
WIDTH, HEIGHT = 420, 297
DEVICE = "DWG to PDF.pc3"
STYLE = "monochrome.ctb"


def setup(document, sheet):
    from ezdxf.lldxf.const import VSF_LOCK_ZOOM

    document.layers.new(VIEWS, dxfattribs={"plot": 0})
    layout = document.layout()
    document.layouts.rename(layout.name, NAME)
    layout.page_setup(
        size=(WIDTH, HEIGHT), margins=(0, 0, 0, 0), units="mm", scale=(1, 1),
        name="ISO_full_bleed_A3", device=DEVICE,
    )
    layout.set_plot_type(5)
    layout.print_lineweights(True)
    layout.scale_lineweights(False)
    layout.set_plot_style(STYLE)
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
    from ezdxf.lldxf import const

    layout = document.layout(NAME)
    cfg = layout.dxf
    required = layout.PRINT_LINEWEIGHTS | layout.PLOT_PLOTSTYLES
    excluded = layout.SCALE_LINEWEIGHTS | layout.USE_STANDARD_SCALE | layout.PLOT_CENTERED
    if (
        document.header["$TILEMODE"] != 0
        or document.active_layout().name != NAME
        or (cfg.paper_width, cfg.paper_height) != (WIDTH, HEIGHT)
        or cfg.plot_type != 5
        or cfg.plot_paper_units != 1
        or cfg.plot_rotation != 0
        or cfg.scale_numerator != 1
        or cfg.scale_denominator != 1
        or cfg.current_style_sheet != STYLE
        or cfg.plot_configuration_file != DEVICE
        or cfg.plot_layout_flags & required != required
        or cfg.plot_layout_flags & excluded
        or any((cfg.plot_origin_x_offset, cfg.plot_origin_y_offset, cfg.left_margin,
                cfg.bottom_margin, cfg.right_margin, cfg.top_margin))
        or document.layers.get(VIEWS).dxf.plot
    ):
        raise ValueError("Changed A3 paper layout, plot scale or viewport layer")
    views = [v for v in layout.viewports() if v.dxf.id != 1]
    if len(views) != 1 or len(layout) != 2:
        raise ValueError("Expected one model viewport in paper space")
    view = views[0]
    p = view.dxf
    clipped = (const.VSF_NON_RECTANGULAR_CLIPPING | const.VSF_FRONT_CLIPPING
               | const.VSF_BACK_CLIPPING | const.VSF_PERSPECTIVE_MODE | const.VSF_TURN_VIEWPORT_OFF)
    if (
        not p.flags & const.VSF_LOCK_ZOOM
        or p.flags & clipped
        or tuple(p.view_direction_vector) != (0, 0, 1)
        or tuple(p.view_target_point) != (0, 0, 0)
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
