"""Reassemble the hourly fields independently in double precision from solver matrices."""

import numpy as np

from ..annual_daylight.schedule import HOURS
from . import matrix

# Single-precision native sums, evaluated against a separate double-precision reduction.
TOLERANCES = {"total": (5e-6, 2e-4), "direct": (5e-7, 2e-5)}


def _lux(rgb):
    return 179.0 * np.einsum("...c,c->...", rgb, np.array((0.265, 0.670, 0.065)), dtype=float)


def _residual(name, actual, expected):
    relative, absolute = TOLERANCES[name]
    delta = np.abs(expected - actual)
    if not np.isfinite(delta).all() or np.any(delta > absolute + relative * expected):
        raise ValueError(f"Hourly {name} illuminance differs from the Radiance matrices")
    return float(delta.max())


def reconstruct(folder, values, site, occupied, cut, total, direct):
    n, hours = total.shape
    if hours != HOURS or direct.shape != total.shape:
        raise ValueError("Expected matching full-year illuminance arrays")
    patches = 144 * values["sky_subdivision"] ** 2 + 2
    files = {}
    indices, report = matrix.solar_axis(folder)
    exact = None
    if indices:
        rgb = matrix.read(folder / "sun-exact.mtx", n, len(indices), files)
        exact = _lux(rgb)
        del rgb
    coeff = matrix.read(folder / "coeff.mtx", n, patches, files).astype(np.float64)
    full = coeff[:, :, 2]
    if not np.array_equal(full, coeff[:, :, 0]) or np.any(full + 1e-5 < coeff[:, :, 1]):
        raise ValueError("Inconsistent channels in achromatic transport matrix")
    bounced = np.maximum(0, full - coeff[:, :, 1])
    diffuse = _lux(matrix.read(folder / "sky.mtx", patches, hours, files, site=site))
    disk = _lux(matrix.read(folder / "sun-coarse.mtx", patches, hours, files, site=site))
    diffuse -= disk
    np.maximum(diffuse, 0, out=diffuse)
    peak = {"direct": 0.0, "total": 0.0}
    crossed = {"da": 0, "udi_low": 0, "udi_high": 0, "direct_exposure": 0}
    mask = np.asarray(occupied)
    events = []
    changed = {"meets_da": [], "exceeds_duration": []}
    for start in range(0, n, 64):
        block = slice(start, min(start + 64, n))
        beam = np.zeros(direct[block].shape, dtype=np.float64)
        if indices:
            beam[:, indices] = exact[block]
        # Explicit contractions with a fixed summation order, independent of host BLAS settings.
        lux = np.einsum("ij,jk->ik", full[block], diffuse)
        lux += np.einsum("ij,jk->ik", bounced[block], disk)
        lux += beam
        peak["direct"] = max(peak["direct"], _residual("direct", direct[block], beam))
        peak["total"] = max(peak["total"], _residual("total", total[block], lux))
        for name, op, key in (
            ("da", np.greater_equal, "da_threshold_lux"),
            ("udi_low", np.less, "udi_lower_lux"),
            ("udi_high", np.greater, "udi_upper_lux"),
            ("direct_exposure", np.greater, "ase_threshold_lux"),
        ):
            saved, expected = (direct[block], beam) if name == "direct_exposure" else (total[block], lux)
            original = op(saved.astype(float), cut[key])
            alternate = op(expected, cut[key])
            different = (original != alternate) & mask
            crossed[name] += int(np.count_nonzero(different))
            for i, j in np.argwhere(different)[: max(0, 16 - len(events))]:
                events.append(
                    dict(
                        sensor_index=int(i) + start,
                        hour_index=int(j),
                        criterion=name,
                        threshold_lux=cut[key],
                        native_lux=float(saved[i, j]),
                        recomputed_lux=round(float(expected[i, j]), 9),
                    )
                )
            if name in ("da", "direct_exposure"):

                def classify(flags):
                    count = np.count_nonzero(flags[:, mask], axis=1)
                    if name == "da":
                        return count / np.count_nonzero(mask) >= cut["required_time_fraction"]
                    return count > cut["ase_hours"]

                group = "meets_da" if name == "da" else "exceeds_duration"
                changed[group].extend(
                    int(i) + start for i in np.flatnonzero(classify(original) != classify(alternate))
                )
    return dict(
        matrices=files,
        solar_axis=report,
        compared_per_field=n * hours,
        max_abs_difference_lux={k: round(v, 8) for k, v in peak.items()},
        tolerances={k: dict(relative=v[0], absolute_lux=v[1]) for k, v in TOLERANCES.items()},
        occupied_threshold_disagreements=crossed,
        examples=events,
        changed_annual_class_indices=changed,
    )
