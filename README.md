# Building Services Agent

Source-backed tools for a host AI: requirements, engineering calculations,
editable CAD/BIM, iteration and checked deliverables across building services.
The host interprets sources and assumptions; tool success is not design approval.

Windows source prerelease: [v0.1.0-beta.2](https://github.com/LYUml/building-services-agent/releases/tag/v0.1.0-beta.2).
Extract the source ZIP and run `Setup.cmd`; see the installation guide below.

## Start here

- [Use the agent](docs/workflow/START_USING.md): project setup, execution and review.
- [One-click installation](docs/workflow/INSTALL.md): Windows prerelease setup and profiles.
- [Supported capabilities](docs/workflow/CANDIDATE_SUPPORT.md) and host requirements.
- [Acceptance evidence](docs/workflow/ARCHITECTURE_ACCEPTANCE.md): actual results and limits.

Use a Git checkout and a dedicated Python environment (verified on Python3.12):

```powershell
python -m pip install -e ".[drawing,mcp,codex-setup]"
bsa doctor --extra drawing --extra mcp
```

Add only the domain extras and host engines needed by the project. Configure
[project-scoped MCP](docs/platform/CODEX_LOCAL_SETUP.md) with actual host paths; inspect
its saved profile with `bsa doctor --mcp-config .codex/config.toml`.

## Draw and check an editable sheet

Use the [general drawing workflow](docs/cad/GENERAL_DRAWING_WORKFLOW.md) or
[drawing contracts](docs/cad/DRAWING_DOCUMENT.md). Native DWG acceptance requires
actual AutoCAD reopening and visual plot review. Synthetic examples demonstrate
capabilities; they are not completed building designs.

## Work on a project

Select the existing project through host `BSA_PROJECT_ROOT`; keep its sources
and outputs there. Documents cannot select workspaces or executables. Without
a project selection, development outputs use ignored `runs`.

The [workflow guide](docs/workflow/START_USING.md) covers source interpretation, execution,
saved-result inspection and separate engineering review. Shared
[engineering data](docs/workflow/ENGINEERING_DATA.md), [knowledge retrieval](docs/workflow/KNOWLEDGE.md)
and [change impact](docs/workflow/CHANGE_IMPACT.md) reuse existing calculation engines.
Knowledge is a source-linked SQLite index; engineering models/results remain
typed files, not a single all-purpose database.

## Current verification and limits

The architecture candidate is ready for user review; no stable release or user
acceptance is asserted. Full regression records1949cases, zero failures/errors
and258retained skip outcomes. Actual HVAC and lighting workflows are checked;
scope and original evidence are in the [acceptance audit](docs/workflow/ARCHITECTURE_ACCEPTANCE.md).

Arbitrary automatic design, complete pressure/CFD, Revit native creation and
whole-project statutory certification remain outside this acceptance claim.
See the [roadmap](docs/ROADMAP.md). Upstream pins/licenses remain in
[THIRD_PARTY.md](THIRD_PARTY.md) and the [reuse survey](docs/REUSE_SURVEY.md).

## Development

Consult the [module interfaces](docs/platform/MODULES.md), [architecture](docs/workflow/MODULAR_ARCHITECTURE.md), [distribution guide](docs/workflow/SOURCE_CANDIDATE.md) and [resource measurements](docs/workflow/NATIVE_IFC_RESOURCES.md).

### Workspace layout

Directory ownership and local exceptions are declared in the `[tool.bsa.workspace]` table of [pyproject.toml](pyproject.toml). Runtime code lives in `src/` and engine bridges in `adapters/`. Contracts and jurisdiction packs are independent inputs. Examples, benchmarks and tests exercise those interfaces. Use `docs/` for reusable guidance and `docs/evidence/` for retained verification artifacts. The module table in the same configuration maps each functional area to its implementation and guides. For example, air-system methods live in `src/bsa/_air/` and their guides in `docs/air/`. Existing imports and CLI commands continue to use `bsa.<module>`. Extend the relevant guide when a capability evolves.

Run `python scripts/check_workspace.py --level source` with Python 3.11 or later in a Git checkout. The checker reports paths and returns a nonzero exit code on a layout violation. These levels concern file placement; use `git status` to review modified content.

| Level | Required layout |
| --- | --- |
| `source` | Every Git index entry belongs to a declared source root or root file. Declared local state and caches are excluded from version control. |
| `workspace` | Also requires all new source files to be staged and local residue to match the declared local or cache paths. |
| `minimal` | Also rejects declared build and test caches outside private host directories. Local environments, tools and retained runs remain opaque. |
