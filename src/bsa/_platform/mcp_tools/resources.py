"""Source references, workflow guides and project skills."""

import json
import re

from .. import workspace
from .session import Session


def register(server, host: Session):
    invoke = host.invoke

    @server.resource("bsa://reference/{revision}/{reference_id}")
    def reference(revision: str, reference_id: str) -> str:
        return json.dumps(invoke("bsa.reference_library.read", revision, reference_id), ensure_ascii=False)

    @server.resource("bsa://guide")
    def guide() -> str:
        return "\n\n".join(
            (workspace.ROOT / "docs/workflow" / name).read_text(encoding="utf-8")
            for name in ["PROJECT_CLI.md", "ENGINEERING_HANDOFF.md"]
        )

    @server.resource("bsa://skills")
    def skills() -> str:
        return json.dumps(
            sorted(p.parent.name for p in (workspace.ROOT / ".agents/skills").glob("*/SKILL.md"))
        )

    @server.resource("bsa://source-guide")
    def source_guide() -> str:
        return "\n\n".join(
            (workspace.ROOT / "docs/workflow" / name).read_text(encoding="utf-8")
            for name in ["MCP_SOURCE_PAGE.md", "VISUAL_TRANSCRIPTION.md"]
        )

    @server.resource("bsa://reference-guide")
    def reference_guide() -> str:
        return (workspace.ROOT / "docs/platform/REFERENCE_LIBRARY.md").read_text(encoding="utf-8")

    @server.resource("bsa://recovery-guide")
    def recovery_guide() -> str:
        return (workspace.ROOT / "docs/workflow/MCP_PUMP_RECOVERY.md").read_text(encoding="utf-8")

    @server.resource("bsa://skills/{name}")
    def skill(name: str) -> str:
        if not re.fullmatch("[a-z0-9-]+", name):
            raise ValueError("Named repository skill required")
        return (workspace.ROOT / ".agents/skills" / name / "SKILL.md").read_text(encoding="utf-8")

    @server.resource("bsa://skills/{name}/references/{topic}")
    def skill_reference(name: str, topic: str) -> str:
        if not all(re.fullmatch("[a-z0-9-]+", part) for part in (name, topic)):
            raise ValueError("Named repository skill and reference required")
        path = workspace.ROOT / ".agents/skills" / name / "references" / (topic + ".md")
        return path.read_text(encoding="utf-8")
