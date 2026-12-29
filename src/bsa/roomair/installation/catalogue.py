"""Factual dimensions for a limited catalogue. No manufacturer drawings are embedded."""

from math import isclose

from bsa.split_system import indoor_height, performance

from .. import products

SOURCES = {
    "indoor": dict(
        title="Daikin Sky Air product catalogue 2025",
        page=168,
        drawings=["3D081343", "3D081360"],
        url="https://www.daikin.co.uk/content/dam/global-assets/internet-denv/catalogues_brochures/commercial/100%20-%20Sky%20Air%20product%20catalogue%20for%20professionals.pdf",
        sha256="95c1540c1f462034c2cb7bd13e507a21535f4f7ec2c49f775c3f48fc4ca53078",
    ),
    "mounting": dict(
        title=indoor_height.GUIDE,
        page=21,
        **{k: performance.DATA["sources"]["da1"][k] for k in ("url", "sha256")},
    ),
    "outlet": dict(
        title="Titus TMRA 1.0 submittal, 2-9-18",
        page=1,
        url="https://www.titus-hvac.com/file/264/TMRA-SUB.pdf",
        sha256="49f59d7ae24ce895d34e9e32f159c1581043d05d8962209568756a5ba8eb4f4c",
    ),
}


def sources(units):
    from ..products import samsung_data as data

    if any(r["mounting"]["indoor"] == data.INDOOR for r in units):
        return dict(
            indoor=data.UK,
            mounting=data.INSTALL,
            capacity=data.TDB,
            throw=data.THROW,
            outlet=SOURCES["outlet"],
        )
    return SOURCES


def casing(name):
    profile = products.for_indoor(name)
    if profile:
        return profile.casing()
    if name not in indoor_height.PRODUCTS:
        return None
    small = name in ("FDXM25F9", "FDXM35F9")
    return dict(
        drawing="3D081343" if small else "3D081360",
        depth_mm=620,
        width_mm=750 if small else 1150,
        height_mm=indoor_height.BODY_MM,
        side_service_mm=300,
        above_mm=20,
        below_mm=20,
        minimum_void_mm=indoor_height.VOID_MM,
        minimum_base_mm=indoor_height.BASE_MM,
    )


def plate(model, diameter_mm):
    if model != "TMRA":
        return None
    # Nominal duct D, opening B, outside C, open E, closed F, above-ceiling H (inches).
    rows = ((10, 20, 22.5, 2.25, 1 + 1 / 8, 2 + 5 / 8), (14, 28, 31.5, 3 + 1 / 8, 1 + 3 / 16, 3 + 3 / 4))
    for d, b, c, e, f, h in rows:
        if isclose(d * 25.4, diameter_mm, abs_tol=0.01):
            return dict(
                nominal_mm=round(d * 25.4, 4),
                opening_mm=round(b * 25.4, 4),
                outside_mm=round(c * 25.4, 4),
                open_mm=round(e * 25.4, 4),
                closed_mm=round(f * 25.4, 4),
                above_mm=round(h * 25.4, 4),
                neck_mm=round((d - 1 / 32) * 25.4, 5),
                neck_length_mm=19.05,
            )
    return None


def fan(indoor, outdoor, flow, required):
    """Digitised H-tap comparison only. Never extrapolate or replace the design duty."""
    product = performance.DATA["devices"].get(indoor)
    if not product or product["outdoor"] != outdoor:
        return None
    curve = product["fan"]
    try:
        available = performance.lookup(performance.DATA["fan_samples"][curve], flow, 1)
    except ValueError:
        return None
    source = performance.DATA["sources"][curve]
    return dict(
        tap="H",
        available_pa=available,
        unallocated_pa=available - required,
        url=source["url"],
        sha256=source["sha256"],
        field_verified=False,
    )
