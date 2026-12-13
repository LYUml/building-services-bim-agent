"""Independent strip sampling for offset facades and asymmetric recesses."""

import numpy as np
import shapely as sh


def samples(plate, length, width, count, index, reach):
    """Find mirrored *pairs* which fit both halves, including their two takeoffs."""
    span = length / count
    a = (index - count / 2) * span
    c = a + span
    mid = a + span / 2
    # Include the centre and quartiles exactly. The wider grid allows local
    # recovery even when a recessed facade excludes the nominal strip centre.
    xs = np.unique(
        np.r_[
            np.linspace(a + 0.55, c - 0.55, 49), mid + span * np.array([-0.25, 0, 0.25])
        ]
    )
    ys = np.unique(
        np.r_[np.linspace(2.05, width / 2 - 0.5, 31), width / 4, max(2.05, width / 8)]
    )
    x, y = (v.ravel().round(5) for v in np.meshgrid(xs, ys))
    keep = (x >= a + 0.55) & (x <= c - 0.55) & (y >= 2.05) & (y <= width / 2 - 0.5)
    worst = np.zeros(len(x))
    for side in (1, -1):
        half = plate.intersection(
            sh.box(
                a if index else plate.bounds[0],
                min(0, side * width),
                c if index + 1 < count else plate.bounds[2],
                max(0, side * width),
            )
        )
        if half.area <= 0:
            raise ValueError("Missing floor area for a terminal pair")
        for u, v in sh.get_coordinates(half):
            worst = np.maximum(worst, np.hypot(x - u, y - side * v))
        # Check the joint separately from the diffuser. A notch can exclude either one.
        for ordinate, radius in ((side * 0.83, 0.6), (side * y, 0.46)):
            keep &= sh.covers(
                plate,
                sh.box(x - radius, ordinate - radius, x + radius, ordinate + radius),
            )
    keep &= worst <= reach
    if not keep.any():
        raise ValueError(f"No reachable station pair in strip {index + 1}")
    return np.column_stack([x[keep], y[keep], worst[keep]])


def arrangements(plate, length, width, count, reach):
    """Propose offsets and alternatives, leaving final 3D validation to the network."""
    sh.prepare(plate)
    span = length / count
    pools = [samples(plate, length, width, count, j, reach) for j in range(count)]
    limit = min(length / 2 - 4.65, span - 1.79)
    if limit < 0:
        raise ValueError("Insufficient room for roof plant and takeoffs")
    offsets = sorted(
        set(
            np.linspace(-limit, limit, 11).round(5).tolist()
            + [0.0, -0.45, 0.45, -0.8, 0.8]
        ),
        key=lambda v: (abs(v), v),
    )
    for shaft in offsets:
        if abs(shaft) > limit or not plate.covers(
            sh.box(shaft - 4.65, -2.9, shaft + 4.65, 2.9)
        ):
            continue
        choices = []
        for j, pool in enumerate(pools):
            sign = -1 if j < count // 2 else 1
            eligible = pool[(pool[:, 0] - shaft) * sign >= 1.24]
            if not len(eligible):
                break
            x, y, r = eligible.T
            centre = (j + 0.5 - count / 2) * span
            # Alternate central and short routes. For compact options seek
            # the central half of each strip before considering its margins.
            inward = (
                min(span / 4, abs(centre - shaft) - 1.24) if j in (0, count - 1) else 0
            )
            near = centre - sign * max(0, inward)
            short = max(2.05, width / 8)
            scores = [
                (x - centre) ** 2 + (y - width / 4) ** 2,
                r,
                (x - near) ** 2 + (y - short) ** 2,
                (x - (near + centre) / 2) ** 2 + (y - short) ** 2,
                (x - near) ** 2 + (y - (short + width / 4) / 2) ** 2,
                (x - (near if inward else centre - sign * span / 8)) ** 2
                + (y - short) ** 2,
            ]
            choices.append([eligible[int(np.argmin(cost))] for cost in scores])
        if len(choices) != count:
            continue
        seen = set()
        for row in zip(*choices, strict=True):
            key = tuple((float(x), float(y)) for x, y, r in row)
            if key in seen:
                continue
            seen.add(key)
            yield shaft, [list(v) for v in key], float(max(t[2] for t in row))
