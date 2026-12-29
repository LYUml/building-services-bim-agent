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
        optics: str | None = None, ies: str | None = None,
    ) -> dict[str, Any]:
        """Evaluate a finite design catalogue, retain infeasible trials and replay the baseline and selection."""
        return host.invoke("bsa.optimization.study.run", host.local(problem), host.local(out),
                           **inputs(model, annual, epw, optics, ies))

    @server.tool(annotations=READ)
    def bsa_verify_optimization(
        problem: str, run_dir: str, model: str | None = None, annual: str | None = None, epw: str | None = None,
        optics: str | None = None, ies: str | None = None,
    ) -> dict[str, Any]:
        """Recompute all trials and check a saved design front against the same explicit inputs."""
        return host.invoke("bsa.optimization.study.verify", host.local(problem), host.local(run_dir),
                           **inputs(model, annual, epw, optics, ies))

    @server.tool(annotations=READ)
    def bsa_reselect_design(run_dir: str, preferences: str | None = None) -> dict[str, Any]:
        """Check trade-offs or apply new objectives and extra limits to recorded admissible trials."""
        return host.invoke("bsa.optimization.decision.reselect", host.local(run_dir),
                           host.local(preferences) if preferences is not None else None)
