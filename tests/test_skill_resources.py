"""Check that project setup and MCP expose the same repository skill references."""

import asyncio
import json
import re
import sys

import pytest

from bsa import project_skills, work_area, workspace

SKILLS = workspace.ROOT / ".agents/skills"
AIR_REVIEW = "mep-delivery-check/references/air-design.md"
EXCHANGE = "mep-ifc-authoring/references/model-exchange.md"
TASK_GUIDES = ("building-services-design", "mep-ifc-authoring", "mep-network-analysis")
SOURCE_PATH = re.compile(r"`((?:docs|scripts|examples|adapters|sources)/[\w./-]+)`")


@pytest.fixture
def references():
    files = {p.relative_to(SKILLS).as_posix(): p for p in SKILLS.glob("*/references/*.md")}
    assert AIR_REVIEW in files
    assert EXCHANGE in files
    return files


def test_cross_application_guides_point_to_the_same_exchange_method():
    for name in ("mep-ifc-authoring","mep-revit","mep-delivery-check","building-services-design"):
        assert (SKILLS / EXCHANGE).resolve() in local_links(SKILLS / name / "SKILL.md")


@pytest.fixture
def project(monkeypatch):
    with work_area.scratch() as folder:
        monkeypatch.setenv("BSA_PROJECT_ROOT", str(folder))
        yield folder


def local_links(page):
    links = re.findall(r"\]\(([^)#]+)", page.read_text(encoding="utf-8"))
    return {(page.parent / link).resolve() for link in links if "://" not in link}


@pytest.mark.parametrize("name", TASK_GUIDES)
def test_entry_links_to_each_task_and_all_local_targets_exist(name):
    entry = SKILLS / name / "SKILL.md"
    tasks = set((entry.parent / "references").glob("*.md"))
    assert tasks
    assert tasks <= local_links(entry)
    for page in [entry, *tasks]:
        for path in local_links(page):
            assert path.is_file(), (page, path)
        # Project installs keep guides and examples in the BSA source tree.
        for path in SOURCE_PATH.findall(page.read_text(encoding="utf-8")):
            assert (workspace.ROOT / path).exists(), (page, path)


def test_skill_references_over_mcp(references, project):
    pytest.importorskip("mcp")
    from bsa.mcp_server import create_server

    async def read_all():
        server = create_server()
        (index,) = await server.read_resource("bsa://skills")
        names = json.loads(index.content)
        for name in TASK_GUIDES:
            assert name in names
            (entry,) = await server.read_resource(f"bsa://skills/{name}")
            assert entry.content == (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
        for key, source in references.items():
            assert key.split("/")[0] in names
            uri = "bsa://skills/" + key.removesuffix(".md")
            (resource,) = await server.read_resource(uri)
            assert resource.content == source.read_text(encoding="utf-8"), uri

    asyncio.run(read_all())


def test_install_skill_references_preserves_local_edits(references, project):
    project_skills.install(project, sys.executable)
    installed = project / ".agents/skills"
    for name in TASK_GUIDES:
        entry = installed / name / "SKILL.md"
        paths = local_links(entry)
        assert set((entry.parent / "references").glob("*.md")) <= paths
        for path in paths:
            assert path.is_file() and path.is_relative_to(installed), (entry, path)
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
