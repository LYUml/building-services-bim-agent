"""Project-local dwelling delivery. Solver and modelling hosts are machine settings."""

from typing import Any, Literal

from ..model_adapters import ENGINEERING_TARGETS, TARGETS
from .session import READ, WRITE, Session

Target = Literal[*TARGETS]
Engineering = Literal[*ENGINEERING_TARGETS]


def register(server, host: Session):
    def options(config, model, epw, targets, draw_from, date, book):
        return dict(
            config=host.local(config),
            model=host.local(model),
            epw=host.local(epw),
            energyplus=host.options.get("energyplus"),
            targets=targets,
            draw_from=draw_from,
            date=date,
            book=book,
        )

    @server.tool(annotations=WRITE)
    def bsa_issue_dwelling_model(
        candidate: str,
        out: str,
        config: str,
        model: str,
        epw: str,
        targets: list[Target],
        draw_from: Engineering | None = None,
        date: str | None = None,
        book: bool = False,
    ) -> dict[str, Any]:
        """Replay a room-air candidate in EnergyPlus and issue saved models and A3 drawings. Set book for linked sections and schedules. Review failures and holds."""
        return host.invoke(
            "bsa.dwelling_delivery.run",
            host.local(candidate),
            host.local(out),
            **options(config, model, epw, targets, draw_from, date, book),
        )

    @server.tool(annotations=READ)
    def bsa_verify_dwelling_model(
        candidate: str,
        run_dir: str,
        config: str,
        model: str,
        epw: str,
        targets: list[Target],
        draw_from: Engineering | None = None,
        date: str | None = None,
        book: bool = False,
    ) -> dict[str, Any]:
        """Independently recompute the annual candidate and check all models and drawings. Match the original book option."""
        return host.invoke(
            "bsa.dwelling_delivery.verify",
            host.local(candidate),
            host.local(run_dir),
            **options(config, model, epw, targets, draw_from, date, book),
        )
