"""Build an MCP image response from the exact bytes checked against the worker receipt."""

import base64
import hashlib
import json
from pathlib import Path

from mcp.types import CallToolResult, ImageContent, TextContent


def page_result(folder: Path, result: dict) -> CallToolResult:
    data = (folder / "page.png").read_bytes()
    if hashlib.sha256(data).hexdigest() != result["image_sha256"]:
        raise ValueError("Rendered page changed before MCP delivery")
    return CallToolResult(
        content=[
            TextContent(type="text", text=json.dumps(result)),
            ImageContent(type="image", mimeType="image/png", data=base64.b64encode(data).decode("ascii")),
        ],
        structuredContent=result,
    )
