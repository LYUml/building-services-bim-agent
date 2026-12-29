"""Project-local dwelling delivery. Solver and modelling hosts are machine settings."""

from typing import Any, Literal

from ..model_adapters import ENGINEERING_TARGETS, TARGETS
from .session import READ, WRITE, Session

Target = Literal[*TARGETS]
Engineering = Literal[*ENGINEERING_TARGETS]


def register(server, host: Session):
    @server.tool(annotations=WRITE)
    def bsa_issue_dwelling_layout(
        model: str,
        out: str,
        config: str,
        targets: list[Target],
        settings: str | None = None,
        draw_from: Engineering | None = None,
        date: str | None = None,
        book: bool = False,
    ) -> dict[str, Any]:
        """Size rooms from survey and RoomAir options, reopen models and draw plans. Optional settings supply option IDs. No weather, annual simulation or field approval."""
        return host.invoke(
            "bsa.dwelling_delivery.layout.run",
            host.local(model),
            host.local(out),
            config=host.local(config),
            targets=targets,
            settings=host.local(settings) if settings is not None else None,
            draw_from=draw_from,
            date=date,
            book=book,
        )

    @server.tool(annotations=READ)
    def bsa_verify_dwelling_layout(
        model: str,
        run_dir: str,
        config: str,
        targets: list[Target],
        settings: str | None = None,
        draw_from: Engineering | None = None,
        date: str | None = None,
        book: bool = False,
    ) -> dict[str, Any]:
        """Rebuild the selected layout and verify every model, air circuit and sheet. Match the original options. No annual simulation."""
        return host.invoke(
            "bsa.dwelling_delivery.layout.verify",
            host.local(model),
            host.local(run_dir),
            config=host.local(config),
            targets=targets,
            settings=host.local(settings) if settings is not None else None,
            draw_from=draw_from,
            date=date,
            book=book,
        )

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
