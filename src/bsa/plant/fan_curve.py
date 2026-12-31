"""Speed control on a supported fan curve in cubic metres per second and Pa."""

from . import wenta


def speed_ratio(curve, flow, required):
    """Ideal similarity at fixed density on the supported part of a falling curve."""
    wenta.number(flow, "fan flow", positive=True)
    headroom = wenta.margin(curve, flow, required)
    if any(a[1] < b[1] for a, b in zip(curve, curve[1:])):
        raise ValueError("Check increasing fan pressure or stall region")
    if headroom is None or headroom < 0:
        return None
    low, high = flow / curve[-1][0], 1.0
    if low**2 * curve[-1][1] > required + 1e-9:
        # A still slower speed would require extrapolation beyond the last point.
        return None
    for _ in range(52):
        speed = (low + high) / 2
        scaled = min(curve[-1][0], flow / speed)
        pressure = wenta.margin(curve, scaled, 0) * speed**2
        if pressure < required:
            low = speed
        else:
            high = speed
    return high
