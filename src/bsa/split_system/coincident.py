"""Compare only observations in the same CSV row, in SI units."""

from .field_checks import CRITERIA, STATIONS, draft_check


class Coincident:
    """Keep paired statistics and the worst original timestamp without storing a log."""

    def __init__(self, units, service):
        self.pairs = {}
        self.traverses = {}
        for key, unit in units.items():
            zone, _, field = key.partition("/")
            if (
                field == "supply_lps"
                and unit == units.get(zone + "/return_lps") == "L/s"
            ):
                self.pairs[zone] = dict(
                    samples=0, incomplete=0, signed=0.0, absolute=0.0, peak=None
                )
                if service and zone in service["rooms"]:
                    q = service["rooms"][zone]["air"]["target_lps"]
                    self.pairs[zone].update(
                        limit_lps=CRITERIA["imbalance_fraction"] * q, above_limit=0
                    )
            if (
                field == "control_c"
                and unit == "degC"
                and service
                and zone in service["rooms"]
                and all(
                    units.get(f"{zone}/{i}/temperature_c") == "degC"
                    and units.get(f"{zone}/{i}/speed_ms") == "m/s"
                    for i in range(1, STATIONS + 1)
                )
            ):
                self.traverses[zone] = dict(
                    samples=0, incomplete=0, below_limit=0, worst=None
                )

    def add(self, time, row):
        for zone, stats in self.pairs.items():
            supply = row.get(zone + "/supply_lps")
            ret = row.get(zone + "/return_lps")
            if supply is None or ret is None:
                stats["incomplete"] += 1
                continue
            signed = supply - ret
            stats["samples"] += 1
            stats["signed"] += signed
            stats["absolute"] += abs(signed)
            if "limit_lps" in stats and abs(signed) > stats["limit_lps"]:
                stats["above_limit"] += 1
            if not stats["peak"] or abs(signed) > abs(stats["peak"]["difference_lps"]):
                stats["peak"] = dict(
                    time=time, difference_lps=signed, supply_lps=supply, return_lps=ret
                )
        for zone, stats in self.traverses.items():
            control = row.get(zone + "/control_c")
            outside = []
            for i in range(1, STATIONS + 1):
                temp = row.get(f"{zone}/{i}/temperature_c")
                speed = row.get(f"{zone}/{i}/speed_ms")
                if None in (temp, speed, control):
                    stats["incomplete"] += 1
                    break
                if not draft_check(temp, control, speed)[1]:
                    outside.append(i)
            else:
                fraction = (STATIONS - len(outside)) / STATIONS
                stats["samples"] += 1
                if fraction < CRITERIA["min_in_band"]:
                    stats["below_limit"] += 1
                if not stats["worst"] or fraction < stats["worst"]["fraction"]:
                    stats["worst"] = dict(time=time, fraction=fraction, outside=outside)

    def result(self):
        pairs = {zone: row.copy() for zone, row in self.pairs.items()}
        for stats in pairs.values():
            for name in ("signed", "absolute"):
                total = stats.pop(name)
                n = stats["samples"]
                stats[f"mean_{name}_lps"] = total / n if n else None
        return dict(
            flow=pairs,
            cooling=self.traverses,
            basis="Supply minus return at identical timestamps. No time shifting, gap filling or inference of leakage. Limits apply only to mapped project tests.",
        )
