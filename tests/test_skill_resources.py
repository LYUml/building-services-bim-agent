"""Check that project setup and MCP expose the same repository skill references."""

import asyncio
import json
import re
import sys

import pytest

from bsa import project_skills, work_area, workspace

SKILLS = workspace.ROOT / ".agents/skills"
AIR_REVIEW = "mep-delivery-check/references/air-design.md"


@pytest.fixture
def references():
    files = {p.relative_to(SKILLS).as_posix(): p for p in SKILLS.glob("*/references/*.md")}
    assert AIR_REVIEW in files
    return files


@pytest.fixture
def project(monkeypatch):
    with work_area.scratch() as folder:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(folder))
        yield folder


def test_design_entry_links_to_each_task_and_all_local_targets_exist():
    entry = SKILLS / "building-services-design/SKILL.md"
    tasks = set((entry.parent / "references").glob("*.md"))
    assert tasks
    for page in [entry, *tasks]:
        links = re.findall(r"\]\(([^)#]+)", page.read_text(encoding="utf-8"))
        paths = {(page.parent / link).resolve() for link in links if "://" not in link}
        assert all(path.is_file() for path in paths), page
        if page == entry:
            assert tasks <= paths


def test_skill_references_over_mcp(references, project):
    pytest.importorskip("mcp")
    from bsa.mcp_server import create_server

    async def read_all():
        server = create_server()
        (index,) = await server.read_resource("bsa://skills")
        names = json.loads(index.content)
        for key, source in references.items():
            assert key.split("/")[0] in names
            uri = "bsa://skills/" + key.removesuffix(".md")
            (resource,) = await server.read_resource(uri)
            assert resource.content == source.read_text(encoding="utf-8"), uri

    asyncio.run(read_all())


def test_install_skill_references_preserves_local_edits(references, project):
    project_skills.install(project, sys.executable)
    installed = project / ".agents/skills"
    for key, source in references.items():
        assert (installed / key).read_bytes() == source.read_bytes(), key
    assert project_skills.install(project, sys.executable)["changed_files"] == 0

    manifest = project / ".agents/bsa-skills.json"
    before = manifest.read_bytes()
    local = installed / AIR_REVIEW
    local.write_bytes(b"Local review notes")
    with pytest.raises(ValueError, match="Skill conflict"):
        project_skills.install(project, sys.executable)
    assert local.read_bytes() == b"Local review notes"
    assert manifest.read_bytes() == before
