"""Building and floor design, survey and issue."""

from typing import Any

from .session import WRITE, Session


def register(server, host: Session):
    local, invoke = host.local, host.invoke

    @server.tool(annotations=WRITE)
    def bsa_issue_building(
        model: str, brief: str, out: str, proposal: str | None = None, native_sheet: bool = True
    ) -> dict[str, Any]:
        """Issue and reopen dwelling IFC, prepare a report and optionally reopen and plot DWGs. Review required."""
        if native_sheet and not host.options.get("autocad"):
            raise ValueError("Native sheet issuance requires a host-selected AutoCAD Core Console")
        return invoke(
            "bsa.field.issue.run",
            local(model),
            local(brief),
            local(out),
            proposal=local(proposal) if proposal else None,
            autocad=host.options.get("autocad") if native_sheet else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_design_building(model: str, brief: str, out: str) -> dict[str, Any]:
        """Calculate residential design days, balances and ranked air and water routes in a new JSON plan."""
        return invoke("bsa.field.design.run", local(model), local(brief), local(out))

    @server.tool(annotations=WRITE)
    def bsa_design_residential_air(
        inventory: str, brief: str, out: str, library: str | None = None
    ) -> dict[str, Any]:
        """Size and rank alternative residential supply routes. Output must be a fresh plan.json file."""
        return invoke(
            "bsa.residential_design.design",
            local(inventory),
            local(brief),
            local(out),
            library=local(library) if library else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_survey_air_floor(model: str, level: str, family: str, out: str) -> dict[str, Any]:
        """Read primary room geometry, HVAC obstacles and family ports from a private standalone RVT copy."""
        if not host.has_revit:
            raise ValueError("Configure the native Revit runner")
        return invoke(
            "bsa.air_survey.survey",
            local(model),
            level,
            family,
            local(out),
            revit=host.revit,
            runner=host.pyrevit_runner,
        )

    @server.tool(annotations=WRITE)
    def bsa_issue_public_vav_floor(
        out: str, models: str | None = None, library: str | None = None, without_cases: bool = False
    ) -> dict[str, Any]:
        """Issue and reopen the native office floor and drawings. Search library/ by default or specify a local library. Use without_cases for a control run."""
        if not host.has_revit_and_autocad:
            raise ValueError("The office issue needs the configured Revit, private runner and AutoCAD hosts")
        return invoke(
            "bsa.public_floor.issue",
            local(out),
            revit=host.revit,
            runner=host.pyrevit_runner,
            autocad=host.options["autocad"],
            models=local(models) if models else None,
            library=local(library) if library else None,
            without_cases=without_cases,
        )

    @server.tool(annotations=WRITE)
    def bsa_issue_revit_storey(models: str, selection: str, out: str) -> dict[str, Any]:
        """Issue a storey plan and editable Revit schedules from the selected local model copies and a model-bound member selection. Save and reopen the issued copy and export the sheets."""
        if not host.has_revit_and_autocad:
            raise ValueError("The native storey issue needs the configured Revit, private runner and AutoCAD")
        return invoke(
            "bsa.storey_issue.run",
            local(models),
            local(selection),
            local(out),
            revit=host.revit,
            runner=host.pyrevit_runner,
            autocad=host.options["autocad"],
        )
