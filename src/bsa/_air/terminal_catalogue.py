"""Source-pinned diffuser performance. Noise criteria are never interpolated."""

from bisect import bisect_left
import json
import math
from pathlib import Path

from fluids.numerics import interp

from . import project_inputs, terminal_throw
from .project_inputs import local_path
from .source_refs import file_hash as digest
from .terminal_throw import positive


def _nonnegative(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _flows(rows):
    if len(rows) < 2:
        raise ValueError("At least two performance rows required")
    flows = [positive(row["flow_L_s"]) for row in rows]
    if any(b <= a for a, b in zip(flows, flows[1:])):
        raise ValueError("Strictly increasing catalogue flows required")
    for row in rows:
        positive(row["T025_m"])
        for key in ("static_pressure_Pa", "total_pressure_Pa"):
            if not _nonnegative(row[key]):
                raise ValueError("Finite nonnegative catalogue pressure required")
        if row["total_pressure_Pa"] < row["static_pressure_Pa"]:
            raise ValueError("Catalogue total pressure is less than static pressure")
        if row["NC"] is not None and not _nonnegative(row["NC"]):
            raise ValueError("Numeric NC or explicitly qualified null required")
        if not isinstance(row["NC_qualifier"], str) or not row["NC_qualifier"].strip():
            raise ValueError("NC qualifier required for missing or numeric values")
    return flows


def calculate(rows, flow):
    """Interpolate only within published flows and retain the source rows for NC."""
    flow = positive(flow)
    flows = _flows(rows)
    if not flows[0] <= flow <= flows[-1]:
        return dict(
            flow_L_s=flow, status="outside_catalogue", T025_m=None,
            static_pressure_Pa=None, total_pressure_Pa=None, NC=None, nc_catalogue_rows=[],
        )
    i = bisect_left(flows, flow)
    exact = flows[i] == flow
    indices = (i,) if exact else (i - 1, i)
    return dict(
        flow_L_s=flow,
        status="within_catalogue",
        T025_m=interp(flow, flows, [row["T025_m"] for row in rows]),
        static_pressure_Pa=interp(flow, flows, [row["static_pressure_Pa"] for row in rows]),
        total_pressure_Pa=interp(flow, flows, [row["total_pressure_Pa"] for row in rows]),
        NC=rows[i]["NC"] if exact else None,
        nc_status="exact_catalogue_row" if exact else "not_interpolated",
        nc_catalogue_rows=[
            dict(index=j, flow_L_s=flows[j], NC=rows[j]["NC"], qualifier=rows[j]["NC_qualifier"])
            for j in indices
        ],
    )


def method_paths():
    return {Path(p).resolve() for p in (__file__, terminal_throw.__file__, project_inputs.__file__)}


def settings_inputs(settings):
    settings = Path(settings).resolve()
    before = digest(settings)
    spec = json.loads(settings.read_text(encoding="utf-8-sig"))
    keys = {"source", "source_sha256", "catalogue", "catalogue_sha256", "conditions"}
    if (not isinstance(spec, dict) or set(spec) != keys
            or not isinstance(spec["conditions"], str) or not spec["conditions"].strip()):
        raise ValueError("Exact source/catalogue pins and explicit operating conditions required")
    document = local_path(settings.parent, spec["source"])
    catalogue = local_path(settings.parent, spec["catalogue"])
    if digest(document) != spec["source_sha256"] or digest(catalogue) != spec["catalogue_sha256"]:
        raise ValueError("Performance source hash mismatch")
    pins = {
        str(settings): before,
        str(document): spec["source_sha256"],
        str(catalogue): spec["catalogue_sha256"],
    }
    pins.update({str(path): digest(path) for path in sorted(method_paths())})
    if any(digest(Path(p)) != sha for p, sha in pins.items()):
        raise ValueError("Performance settings changed during validation")
    return spec, pins
