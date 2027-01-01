"""Allocate outdoor and sanitary plan numbers in one M-301 to M-399 register."""


def outdoor_groups(vent):
    values = sorted(
        vent["circuits"].values(),
        key=lambda c: (c["entry"]["zone"], c["entry"]["code"]),
    )
    if len(values) > 594:
        raise ValueError("Ventilation register exceeds the available sheets")
    page = 301
    for wet in (False, True):
        subset = [v for v in values if bool(v["entry"].get("sanitary")) == wet]
        for i in range(0, len(subset), 6):
            if page > 399:
                raise ValueError("Ventilation plan overflow")
            yield f"M-{page:03d}", subset[i : i + 6]
            page += 1


def transfer_groups(vent, balance):
    if not balance:
        return

    values = sorted(vent["sanitary"]["pairs"].values(), key=lambda r: r["terminal"])
    start = 301 + sum(1 for _ in outdoor_groups(vent))
    for i in range(0, len(values), 4):
        tag = start + i // 4
        if tag > 399:
            raise ValueError("Insufficient drawing numbers for transfer routes")
        yield f"M-{tag}", values[i : i + 4]
