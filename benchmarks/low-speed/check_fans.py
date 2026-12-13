"""Replay the three pinned Daikin vector charts from a local reference folder."""

from hashlib import sha256
from pathlib import Path
import sys

import numpy as np
import pymupdf as fitz

from bsa._air.pdf2plot.pdf2plot_helper import canvas_pt
from bsa.split_system.performance import LOW, DATA


def check(folder):
    verified = 0
    for name, index in (("fan25", 67), ("fan50", 33), ("fan60", 33)):
        source = DATA["sources"][name]
        path = folder / (name + ".pdf")
        if sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("Different source " + name)
        x0, x1, y0, y1, flow_min, flow_max = source["calibration"]
        with fitz.open(path) as pdf:
            page = pdf[0]
            # Indices are specific to the SHA-pinned files. Rotate into chart space first.
            items = page.get_drawings()[index]["items"]
            if any(segment[0] != "l" for segment in items):
                raise ValueError("Expected the L polyline")

            def calibrate(point):
                raw = canvas_pt(point * page.rotation_matrix, 1, page.rect.height)
                t = (raw["x"] - x0) / (x1 - x0)
                q = (flow_min + t * (flow_max - flow_min)) / 0.06
                p = (raw["y"] - page.rect.height + y0) * 70 / (y0 - y1)
                return q, p

            pts = sorted(calibrate(t) for t in [items[0][1], *[i[2] for i in items]])
        x, y = zip(*pts)
        for flow, value in LOW["samples"][name]:
            if (
                not x[0] <= flow <= x[-1]
                or abs(float(np.interp(flow, x, y)) - value) > 0.0051
            ):
                raise ValueError(f"L sample {name} {flow}")
            verified += 1
        print(name, len(pts), len(LOW["samples"][name]))
    return verified


if __name__ == "__main__":
    print("Matched L samples", check(Path(sys.argv[1])))
