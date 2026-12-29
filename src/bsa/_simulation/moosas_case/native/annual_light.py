"""Run the pinned MOOSAS annual solver in its embedded interpreter."""

from pathlib import Path

from MoosasPy.simulation.radiation.runner import AnnualDaylightRequest, RadianceRunner


class _Repeatable(RadianceRunner):
    """Use full float sky output and the repeatable flux sampling mode of this build."""

    def _run_command(self, command, *args, **kwargs):
        if Path(command[0]).stem == "gendaymtx":
            command = (command[0], "-of", *command[1:])
        elif Path(command[0]).stem == "rfluxmtx":
            command = (command[0], "-u-", *command[1:])
        return super()._run_command(command, *args, **kwargs)


def run(model, options, output):
    case = {}
    for name, values in options["passes"].items():
        request = AnnualDaylightRequest(
            wea_file=str(output.parent / "weather.wea"),
            output_dir=str(output),
            occupied_by_space={"Space-1": options["occupied"]},
            **values,
        )
        result = _Repeatable(model, work_dir=output, timeout_seconds=420).run_annual(request)
        folder = Path(result.manifest_file).parent
        if folder.parent != output or result.time_count != 8760:
            raise ValueError("Unexpected annual daylight outputs")
        folder.rename(output / name)
        case[name] = dict(points=result.sensor_count, hours=result.time_count, warnings=result.warnings)
    return case
