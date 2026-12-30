"""Offline map review from checked native faces. No project-specific scripting."""

import json
from pathlib import Path

from ..readback.glazing import locate

TEMPLATE = Path(__file__).parent


def _case(model, result):
    (room,) = model.spaces
    windows = locate(model)[room.uid]
    report = result["report"]
    return dict(
        field=result["field"],
        table=report["file"],
        sources=result.get("sources", {}),
        files={k: v["file"] for k, v in report["native"].items()},
        area_m2=report["area_m2"],
        mean=report["area_weighted_mean"],
        floor_m=room.loops_m[0][0][2],
        outline=room.loops_m,
        glass={uid: w["polygon_m"][:2] for uid, w in sorted(windows.items())},
        cells=[
            dict(
                sensor=r["sensor"],
                xyz=r["point_m"],
                area=r["area_m2"],
                value=r["value"],
                colour="#" + bytes(r["rgb"]).hex(),
                rings=[[[p[0], p[1]] for p in ring] for ring in r["loops_m"]],
                readings=r["readings"],
                references={host: str(index[r["sensor"]]) for host, index in result["ids"].items()},
            )
            for r in result["cells"]
        ],
    )


def render(records):
    pages = [_case(*item) for item in records]
    value = json.dumps(pages, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    # Protect raw script text even for IDs with markup, control characters or HTML entities.
    value = value.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")

    def read(name):
        return (TEMPLATE / name).read_text(encoding="utf8")

    return (
        read("viewer.html")
        .replace("/*THEME*/", read("theme.css"))
        .replace("/*APP*/", read("app.js").replace("/*PLAN*/", read("plan.js")))
        .replace("/*PAYLOAD*/", value)
    ).encode("utf8")
