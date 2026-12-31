"""Check local hour-ending times and group contiguous operating periods."""


def validate_hours(config):
    for name in ("awake_hours", "operating_hours"):
        hours = config.get(name)
        if (
            not isinstance(hours, list)
            or not hours
            or any(type(h) is not int or h < 1 or h > 24 for h in hours)
            or len(set(hours)) != len(hours)
        ):
            raise ValueError("Distinct hour-ending times required for " + name)
    if not set(config["awake_hours"]) <= set(config["operating_hours"]):
        raise ValueError("No common air supply during occupancy")


def periods(config):
    """Compact local time intervals, including discontinuous and overnight runs."""
    validate_hours(config)

    def block(hours):
        intervals = []
        for end in sorted(hours):
            if intervals and intervals[-1][1] == end - 1:
                intervals[-1][1] = end
            else:
                intervals.append([end - 1, end])
        return ", ".join(f"{start:02d}-{end:02d}" for start, end in intervals)

    return {
        "air": block(config["operating_hours"]),
        "people": block(config["awake_hours"]),
    }
