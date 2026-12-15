"""Common filter resistance on flow-controlled shared handlers.

A supplied fan envelope bounds pressure at the controlled volume. This does
not predict a fixed-speed operating point or validate actual control response.
"""

import math

from . import wenta


def loading(air):
    if "filter_loading" not in air:
        return dict(S=0, E=0)
    test = air["filter_loading"]
    if (
        not isinstance(test, dict)
        or set(test) != {"basis", "source", "control", "added_pa"}
        or test["basis"] not in ("brief", "assumption", "catalogue")
        or not isinstance(test["source"], str)
        or not test["source"].strip()
        or test["control"] != "constant_volume"
        or not isinstance(test["added_pa"], dict)
        or set(test["added_pa"]) != {"S", "E"}
    ):
        raise ValueError(
            "Identify the constant-volume control basis and filter increments on both fans"
        )
    values = {
        k: wenta.number(test["added_pa"][k], "filter pressure " + k) for k in "SE"
    }
    if not any(values.values()):
        raise ValueError("Specify a positive filter pressure increase")
    return values


def verify(net, config, sides, limits, initial, clean, solve, rate):
    """Resolve all circuits and the coil with increased common resistance."""
    extra = loading(config)
    spec = config["filter_loading"]
    loaded = dict(
        config,
        unit_pa=[v + extra[s] for v, s in zip(config["unit_pa"], "SE", strict=True)],
    )
    duty = {}
    for code, original in sides.items():
        test = solve(net, loaded, code)
        pressure = test["required_pa"]
        delta = extra[code]
        remaining = limits[code] - pressure
        label = net["tag"] + "/" + code
        if remaining < -1e-7:
            raise ValueError(
                f"Loaded fan pressure shortfall {label} at {test['critical']} by {-remaining:.3f} Pa"
            )
        if (
            test["paths"] != original["paths"]
            or test["duct_m3h"] != original["duct_m3h"]
        ):
            raise ValueError("Changed loaded paths or volumes " + label)
        flow = {}
        for mark, path in test["paths"].items():
            if (
                abs(test["balance_pa"][mark] - original["balance_pa"][mark]) > 1e-7
                or abs(test["path_pa"][mark] - original["path_pa"][mark] - delta) > 1e-7
            ):
                raise ValueError("Inconsistent filter or balancing loss " + mark)
            flow[mark] = test["duct_m3h"][path[-1]] / 3.6
        if not flow or abs(math.fsum(flow.values()) * 3.6 - test["q_m3h"]) > 0.05:
            raise ValueError("Loaded handler volume " + label)
        duty[code] = dict(
            added_pa=delta,
            critical=test["critical"],
            required_pa=pressure,
            initial_margin_pa=limits[code] - initial[code] - delta,
            margin_pa=remaining,
            path_pa=test["path_pa"],
            terminal_lps=flow,
        )
    plant = rate([duty[s]["required_pa"] for s in "SE"])
    return dict(
        control=spec["control"],
        basis=spec["basis"],
        source=spec["source"],
        reserve_pa=config.get("fan_reserve_pa", 0),
        sides=duty,
        plant=plant,
        added_fan_w=1000
        * (math.fsum(plant["fan_electric_kw"]) - math.fsum(clean["fan_electric_kw"])),
        field_verified=False,
    )


def pages(banks, page, text, row, warning):
    """Keep the loaded duty separate from the annual clean-filter simulation."""
    cols = [39, 107, 163, 232, 293, 351, 410, 473, 531, 592, 655, 733]
    labels = [
        "FAN",
        "INDEX",
        "L/s",
        "CLEAN",
        "ADD",
        "TEST",
        "LIMIT",
        "BEFORE",
        "AFTER",
        "W BASE",
        "W TEST",
        "PORTS",
    ]
    for offset in range(0, len(banks), 6):
        page(
            "Filter loading at constant volume",
            "All pressures in Pa. BEFORE and AFTER are loaded margins before and after duct sizing. A negative value indicates a shortfall.",
        )
        row(135, cols, labels, True)
        for j, bank in enumerate(banks[offset : offset + 6]):
            perf = bank["performance"]
            test = perf["loaded"]
            for i, code in enumerate("SE"):
                side = test["sides"][code]
                clean = perf["sides"][code]
                row(
                    158 + j * 39 + i * 17,
                    cols,
                    [
                        "AH" + bank["tag"] + "/" + code,
                        side["critical"],
                        "%.1f" % (clean["q_m3h"] / 3.6),
                        "%.2f" % clean["required_pa"],
                        "%.2f" % side["added_pa"],
                        "%.2f" % side["required_pa"],
                        "%.2f" % perf["limits_pa"][code],
                        "%.2f" % bank["revision"]["initial_loaded_margin_pa"][code],
                        "%.2f" % side["margin_pa"],
                        "%.1f" % (1000 * perf["plant"]["fan_electric_kw"][i]),
                        "%.1f" % (1000 * test["plant"]["fan_electric_kw"][i]),
                        str(len(side["terminal_lps"])),
                    ],
                )
        text(36, 408, "Controlled fan duty    /    " + test["basis"], 13, True)
        text(
            36,
            431,
            "Each fan must maintain design volume. The limit keeps the project reserve of %.1f Pa in addition to the filter increase."
            % test["reserve_pa"],
        )
        text(
            36,
            449,
            "The model keeps branch flows, outdoor fraction, balancing losses, throw and terminal NC at the clean duty. Check actual fan noise separately.",
        )
        text(
            36,
            467,
            "W is electrical input. The loaded check recomputes fan heat and coil duty at peak. The annual run uses clean filters throughout.",
        )
        text(
            36,
            485,
            "See performance.json for filter assumptions, terminal flows and individual path losses. Confirm the fan control envelope with the supplier.",
        )
        text(
            36,
            514,
            "Verify filters, control response and simultaneous readings on site. No fixed-speed performance or commissioning result is inferred.",
            10,
            False,
            warning,
        )
