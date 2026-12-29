"""Project intake, interpretation, execution and changes."""

import json
from typing import Annotated, Any

from pydantic import Field

from ..source_refs import file_hash
from .session import READ, WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_project_start(
        brief: str, out: str, supplements: list[str] | None = None, references: list[str] | None = None
    ) -> dict[str, Any]:
        """Stage original brief/supplements/references and prepare conservative requirements. Interpretation remains pending."""
        return invoke(
            "bsa.project_start.start",
            local(brief),
            local(out),
            supplements=[local(p) for p in supplements or []],
            references=[local(p) for p in references or []],
        )

    @server.tool(annotations=READ)
    def bsa_read_source_plan(plan: str) -> dict[str, Any]:
        """Read the plan and source-hash-checked passages/extraction issues, including unresolved graphical review. Inspect original pages separately."""
        path = local(plan)
        return invoke("bsa.mcp_worker.read_source_plan", path)

    @server.tool(annotations=WRITE)
    def bsa_handoff_template(plan: str, out: str) -> dict[str, Any]:
        """Create a fresh exact interpretation template; blank decisions cannot execute."""
        return invoke("bsa.engineering_handoff.template", local(plan), local(out))

    @server.tool(annotations=WRITE)
    def bsa_save_json(path: str, data: dict) -> dict[str, Any]:
        """Save a fresh project JSON input or completed interpretation. Domain validity is checked by downstream adapters, not file creation. Never overwrites."""
        target = local(path)
        if target.suffix.lower() != ".json":
            raise ValueError("Declarative JSON inputs only")
        encoded = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
        with host.lock:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8") as stream:
                stream.write(encoded)
        return dict(
            path=str(target),
            sha256=file_hash(target),
            domain_validation="not_assessed",
            design_accepted=False,
        )

    @server.tool(annotations=WRITE)
    def bsa_execute_handoff(plan: str, interpretation: str, target: str, out: str) -> dict[str, Any]:
        """Validate explicit interpretation, rebuild requirements, execute existing engineering adapters and diagnose. Runtime choices come only from host startup."""
        return invoke(
            "bsa.engineering_handoff.run",
            local(plan),
            local(interpretation),
            local(target),
            local(out),
            execute_options=host.options,
        )

    @server.tool(annotations=READ)
    def bsa_verify_handoff(out: str) -> dict[str, Any]:
        """Independently reconstruct source/requirements/execution correspondence. Does not approve a design."""
        return invoke("bsa.engineering_handoff.verify", local(out))

    @server.tool(annotations=WRITE)
    def bsa_prepare_hvac_project(
        plan: str,
        out: str,
        terminal_review: str | None = None,
        adpi_settings: str | None = None,
        plan_clearance: str | None = None,
        terminal_performance: str | None = None,
        requirements_result: str | None = None,
        junction_review_native_task: str | None = None,
        system_paths_native_task: str | None = None,
    ) -> dict[str, Any]:
        """Pin an already reviewed HVAC plan and settings in a fresh configuration. No runtime selection or automatic design interpretation."""
        settings = {
            key: local(value)
            for key, value in dict(
                terminal_review=terminal_review,
                adpi_settings=adpi_settings,
                plan_clearance=plan_clearance,
                terminal_performance=terminal_performance,
                requirements_result=requirements_result,
            ).items()
            if value is not None
        }
        return invoke(
            "bsa.hvac_package_access.prepare",
            local(plan),
            local(out),
            **settings,
            junction_review_native_task=junction_review_native_task,
            system_paths_native_task=system_paths_native_task,
        )

    @server.tool(annotations=WRITE)
    def bsa_run_hvac_project(configuration: str, out: str) -> dict[str, Any]:
        """Run the complete existing interpreted HVAC package with host font/AutoCAD, then audit sources and list artifacts. Pending engineering checks remain pending."""
        return invoke(
            "bsa.hvac_package_access.run",
            local(configuration),
            local(out),
            font=host.report_font,
            autocad=host.options.get("autocad"),
            module_providers=host.options.get("module_providers"),
            disabled_module_providers=host.options.get("disabled_module_providers", []),
        )

    @server.tool(annotations=READ)
    def bsa_inspect_hvac_project(configuration: str, out: str) -> dict[str, Any]:
        """Audit a current HVAC package and return recorded paths/hashes, stage errors and unresolved tasks. No execution or visual acceptance."""
        return invoke("bsa.hvac_package_access.inspect", local(configuration), local(out))

    @server.tool(annotations=WRITE)
    def bsa_execute_workflow(plan: str, out: str, reuse_checkpoint: str | None = None) -> dict[str, Any]:
        """Execute an already interpreted plan using fixed host runtimes; preserve failed/pending tasks and diagnosis."""
        path, folder = local(plan), local(out)
        with host.lock:
            extra = {} if reuse_checkpoint is None else dict(reuse_checkpoint=local(reuse_checkpoint))
            if host.fds_release is not None:
                extra["fds_release"] = host.fds_release
            invoke("bsa.workflow.execute", path, folder, **host.options, **extra)
            diagnosis = invoke("bsa.workflow_status.diagnose", path, folder)
            with (folder / "diagnosis.json").open("x", encoding="utf-8") as stream:
                json.dump(diagnosis, stream, indent=2)
        return dict(
            output=str(folder),
            execution_pass=diagnosis["execution_pass"],
            recovery_schedule=diagnosis["recovery_schedule"],
            design_accepted=False,
        )

    @server.tool(annotations=WRITE)
    def bsa_checkpoint_workflow(plan: str, out: str, checkpoint: str) -> dict[str, Any]:
        """Save a verified source-bound change checkpoint; never change the original plan or acceptance."""
        with host.lock:
            return invoke("bsa.changes.access.checkpoint", local(plan), local(out), local(checkpoint))

    @server.tool(annotations=READ)
    def bsa_inspect_changes(
        checkpoint: str,
        plan: str,
        parameter_offset: Annotated[int, Field(strict=True, ge=0)] = 0,
        parameter_limit: Annotated[int, Field(strict=True, ge=1, le=100)] = 50,
    ) -> dict[str, Any]:
        """Inspect source/method/profile impact and eligible numerical reuse; no automatic editing or approval."""
        return invoke(
            "bsa.changes.access.inspect", local(checkpoint), local(plan), parameter_offset, parameter_limit
        )

    @server.tool(annotations=READ)
    def bsa_diagnose_workflow(plan: str, out: str) -> dict[str, Any]:
        """Verify and diagnose an existing source-linked workflow without resuming engines."""
        return invoke("bsa.workflow_status.diagnose", local(plan), local(out))
