"""Scoped project operations with fixed worker bindings and a host-selected engine."""

from typing import Any

from .session import READ, WRITE, Session


def register(server, host: Session):
    def inputs(model, annual, epw, optics, ies):
        paths = dict(model=model, annual=annual, epw=epw, optics=optics, ies=ies)
        return dict(
            **{name: host.local(value) for name, value in paths.items() if value is not None},
            energyplus=host.options.get("energyplus") if annual is not None else None,
            radiance_bin=host.options.get("radiance_bin") if optics is not None else None,
        )

    @server.tool(annotations=WRITE)
    def bsa_optimize_design(
        problem: str, out: str, model: str | None = None, annual: str | None = None, epw: str | None = None,
        optics: str | None = None, ies: str | None = None, workers: int = 1,
    ) -> dict[str, Any]:
        """Search equipment, controls or routes and cost. For distribution, provide the measured building as model."""
        return host.invoke("bsa.design_search_workflow.run", host.local(problem), host.local(out), workers=workers,
                           **inputs(model, annual, epw, optics, ies))

    @server.tool(annotations=READ)
    def bsa_verify_optimization(
        problem: str, run_dir: str, model: str | None = None, annual: str | None = None, epw: str | None = None,
        optics: str | None = None, ies: str | None = None, workers: int = 1,
    ) -> dict[str, Any]:
        """Recompute all trials, including any generated layouts, annual inputs, IFC checks and cost schedules."""
        return host.invoke("bsa.design_search_workflow.verify", host.local(problem), host.local(run_dir), workers=workers,
                           **inputs(model, annual, epw, optics, ies))

    def settings(brief, air_study, air, annual, epw, optics, ies, workers, profile, prepare_only):
        paths = dict(brief=brief, air_study=air_study, air=air)
        extra = inputs(None, annual, epw, optics, ies)
        if profile is not None:
            extra.update(energyplus=host.options.get("energyplus"), radiance_bin=host.options.get("radiance_bin"))
        return dict(profile=profile, prepare_only=prepare_only, workers=workers,
                    **{k: host.local(v) for k, v in paths.items() if v is not None},
                    **extra)

    @server.tool(annotations=WRITE)
    def bsa_optimize_building(
        model: str, out: str, brief: str | None = None, air_study: str | None = None, air: str | None = None,
        annual: str | None = None, epw: str | None = None, optics: str | None = None,
        ies: str | None = None, workers: int = 1, profile: str | None = None, prepare_only: bool = False,
    ) -> dict[str, Any]:
        """Combine supply, lighting, water and power with profile='office' or a brief and air_study or air.
        With a brief and air alone, prepare_only checks fixed interface reservations before annual simulation.
        """
        return host.invoke("bsa.building_design_workflow.run", host.local(model), host.local(out),
                           **settings(brief, air_study, air, annual, epw, optics, ies, workers, profile, prepare_only))

    @server.tool(annotations=READ)
    def bsa_verify_building_optimization(
        model: str, run_dir: str, brief: str | None = None, air_study: str | None = None, air: str | None = None,
        annual: str | None = None, epw: str | None = None, optics: str | None = None,
        ies: str | None = None, workers: int = 1, profile: str | None = None, prepare_only: bool = False,
    ) -> dict[str, Any]:
        """Rebuild the joint search, verify optimality and remeasure issued models.
        With a brief and air alone, prepare_only rechecks the saved interface study against the source IFC.
        """
        return host.invoke("bsa.building_design_workflow.verify", host.local(model), host.local(run_dir),
                           **settings(brief, air_study, air, annual, epw, optics, ies, workers, profile, prepare_only))

    @server.tool(annotations=READ)
    def bsa_reselect_design(
        run_dir: str, preferences: str | None = None, benchmark_budget: int | None = None,
        indoor_height_model: str | None = None, alternative_roomair: str | None = None,
        also: list[str] | None = None, compare_to: str | None = None,
    ) -> dict[str, Any]:
        """Rank a study or matched equipment. Pass also for other decisions and compare_to for changes from one ID."""
        return host.invoke("bsa.optimization.decision.reselect", host.local(run_dir),
                           host.local(preferences) if preferences is not None else None,
                           also=[host.local(p) for p in also] if also is not None else None,
                           benchmark_budget=benchmark_budget,
                           compare_to=compare_to,
                           alternative_roomair=host.local(alternative_roomair) if alternative_roomair is not None else None,
                           indoor_height_model=host.local(indoor_height_model) if indoor_height_model is not None else None)
