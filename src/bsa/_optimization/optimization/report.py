"""Offline report, with fixed code and untrusted data confined to text nodes."""

import json
from pathlib import Path


def render(result):
    data = json.dumps(result, ensure_ascii=True, allow_nan=False, separators=(",", ":"), sort_keys=True)
    page = Path(__file__).with_name("report.html").read_text(encoding="utf8")
    return page.replace("<!--study-->", data.replace("<", r"\u003c"))
