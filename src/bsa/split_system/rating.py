"""Near-rating sensitivity for a ducted split with the indoor motor in the air stream.

The UK duty rows remain the selection basis. Keep their original annual
result. Do not treat the manufacturer test point as an exact AHRI test.
"""

from math import isclose, isfinite
import re

from . import coil_state

# Daikin UK UKEPLEN21-1022B, September 2021, p. 2. Pin the selection basis.
UK = "0130ad0b2b5bcaf08d024fc48a36173028853e43b00d14ccc61dd3792df213b1"
SOURCES = {
    "EEDEN21B": (
        "https://e2e.si/wp-content/uploads/2023/04/RXM-R9_tehnicno-1.pdf",
        "dd077c5007b35f0edc6c6ed81cd89590aad42f61bc2fa51f3322283872e87387",
    ),
    "EEDEN21A": (
        "https://api.klimakosar.hu/storage/3600/daikin_perfera_ftxmr_datasheet_eng.pdf",
        "8a930ffcbf32ba05b99e9e6e215a30392646e78af1cef0cb721aa418a4ad5328",
    ),
}
# Each exact pair at 27 C DB, 19 C WB indoors / 35 C DB outdoors.
# UK net total and sensible W, high flow L/s, net TC & SHC W at this point,
# catalogue flow m3/min, data book, page, chart and cooling bypass factor.
# A page can contain more than one unit. Bind BF to the same pair and chart.
POINTS = {
    ("FDXM25F9", "RXM25R9"): (
        2350,
        1810,
        145,
        2400,
        2000,
        8.7,
        "EEDEN21B",
        29,
        "4D133740",
        0.17,
    ),
    ("FDXM35F9", "RXM35R9"): (
        3320,
        2260,
        145,
        3400,
        2420,
        8.7,
        "EEDEN21B",
        33,
        "4D133725",
        0.17,
    ),
    ("FDXM50F9", "RXM50R"): (
        4890,
        3330,
        263,
        5000,
        3560,
        15.8,
        "EEDEN21A",
        47,
        "3D110080C",
        0.11,
    ),
    ("FDXM60F9", "RXM60R"): (
        5860,
        4110,
        267,
        6000,
        4440,
        16.0,
        "EEDEN21A",
        53,
        "3D110081C",
        0.12,
    ),
}
# EnergyPlus 25.2, Coil:Cooling:DX:SingleSpeed, non-DOAS application.
LIMITS = (0.00004027, 0.00006041)


def estimate(rows, b):
    sim = b["simulation"]
    result = dict(
        status="review",
        verified_rating=False,
        limits_m3_s_per_w=list(LIMITS),
        selection_sha256=b.get("references", {}).get("units_sha256"),
        rooms={},
        sources={},
        sensitivity_only=True,
        basis="Net capacity at 27/19 C indoor DB/WB, 35 C outdoor DB, 5 m line and zero lift. Approximate gross with modeled full-speed fan heat. EnergyPlus expects 26.7/19.4 C indoor DB/WB and 35 C outdoor DB. No certified conversion or field calibration.",
        engine="https://bigladdersoftware.com/epx/docs/25-2/input-output-reference/group-heating-and-cooling-coils.html",
    )
    if result["selection_sha256"] != UK:
        result["reason"] = "Unrecognized selection source"
        return result
    for r in rows:
        key = r["key"]
        pair = (r.get("unit_indoor", r["indoor"]), r["outdoor"])
        point = POINTS.get(pair)
        count = len(r["circuits"]) if "unit_indoor" in r else 1
        if point and count > 1:
            point = tuple(v * count for v in point[:6]) + point[6:]
        device = next(
            (d for d in b["devices"] if tuple(d[:2]) == (r["indoor"], r["outdoor"])),
            None,
        )
        if (
            not point
            or not device
            or (device[2], device[3], device[5]) != point[:3]
            or not isclose(r["q_lps"], point[2], abs_tol=1e-5)
        ):
            result.update(
                reason="Missing matching pair, duty or high-tap flow for " + key,
                rooms={},
            )
            return result
        if key in result["rooms"]:
            raise ValueError("Duplicate zone in coil comparison")
        total, sensible, flow, tc, shc, catalogue, book, page, chart, bypass = point
        pressure = round(
            sim["fan_internal_pa"] + r.get("balanced_pa", r["external_pa"]), 5
        )
        eff = sim["fan_efficiency"]
        if not isfinite(pressure) or pressure <= 0 or not 0 < eff <= 1:
            raise ValueError("Invalid fan pressure or total efficiency")
        heat = pressure * r["q_lps"] / 1000 / eff
        gross = round(tc + heat, 6)
        ratio = round((shc + heat) / gross, 7)
        a = flow / 1000 / total
        z = flow / 1000 / gross
        url, sha = SOURCES[book]
        result["sources"][book] = dict(url=url, sha256=sha)
        result["rooms"][key] = dict(
            indoor=pair[0],
            outdoor=pair[1],
            selection_total_w=total,
            selection_sensible_w=sensible,
            flow_lps=r["q_lps"],
            table_m3_min=catalogue,
            book=book,
            page=page,
            chart=chart,
            net_w=tc,
            net_sensible_w=shc,
            pressure_pa=pressure,
            fan_efficiency=eff,
            fan_heat_w=heat,
            gross_w=gross,
            gross_shr=ratio,
            original_m3_s_w=a,
            variant_m3_s_w=z,
            original_in_range=LIMITS[0] <= a <= LIMITS[1],
            variant_in_range=LIMITS[0] <= z <= LIMITS[1],
        )
        item = result["rooms"][key]
        if count > 1:
            item["circuits"] = r["circuits"]
        try:
            check = coil_state.screen(item, bypass)
        except ValueError as err:
            raise ValueError(f"{key} {pair[0]} / {err}") from err
        item["coil_state"] = check
        if check["corrected"]:
            item["gross_shr"] = check["applied"]["shr"]
    if not result["rooms"]:
        raise ValueError("No coil comparison possible")
    return result


def check_pair(root, study):
    """Read both expanded input files. Only the two specified coil fields may change."""

    def parse(path):
        text = path.read_text(encoding="ascii")
        return [
            [s.strip() for s in entry.split(",")]
            for entry in re.sub(r"!.*", "", text).split(";")
            if entry.strip()
        ]

    old = parse(root / "base/model.idf")
    new = parse(root / "near_rating/model.idf")
    coils = set()
    fans = set()
    rooms = study["rooms"]
    for a, z in zip(old, new, strict=True):
        if a[0].lower() == "coil:cooling:dx:singlespeed":
            k = a[1].split()[0]
            row = rooms[k]
            if (
                a[:3] != z[:3]
                or a[5:] != z[5:]
                or k in coils
                or float(a[3]) != row["selection_total_w"]
                or float(a[4])
                != round(row["selection_sensible_w"] / row["selection_total_w"], 7)
                or float(z[3]) != row["gross_w"]
                or float(z[4]) != row["gross_shr"]
            ):
                raise ValueError("Unexpected coil comparison " + k)
            coils.add(k)
        elif a != z:
            raise ValueError("Uncontrolled change in " + a[0])
        elif a[0].lower() == "fan:onoff":
            k = a[1].split()[0]
            row = rooms[k]
            if (
                k in fans
                or float(a[7]) != 1
                or float(a[3]) != row["fan_efficiency"]
                or float(a[4]) != row["pressure_pa"]
                or not isclose(float(a[5]) * 1000, row["flow_lps"], abs_tol=1e-5)
            ):
                raise ValueError("Fan heat basis changed " + k)
            fans.add(k)
    if coils != fans or coils != set(rooms):
        raise ValueError("Incomplete fan and coil comparison")


def finish(root, report):
    from bsa.roomair.operation import governing

    study = report["cooling_basis"]
    if not study["rooms"]:
        return
    check_pair(root, study)
    base = report["base"]
    option = report["near_rating"]
    if any(
        base[key] != option[key]
        for key in ("hours", "windows", "heat_c", "shgc", "solar_targets", "area_m2")
    ):
        raise ValueError("Uncontrolled rating scenario")
    study.update(
        annual_delta_kwh=option["total_kwh"] - base["total_kwh"],
        hvac_delta_kwh=option["hvac_kwh"] - base["hvac_kwh"],
        original_outside=[
            k for k, r in study["rooms"].items() if not r["original_in_range"]
        ],
        variant_outside=[
            k for k, r in study["rooms"].items() if not r["variant_in_range"]
        ],
        review_rooms=[
            k for k, z in option["zones"].items() if governing(z)[1] != "pass"
        ],
    )


def review_line(audit):
    return (
        f"Annual difference   {audit['annual_delta_kwh']:+.2f} kWh     /     "
        f"Rooms to review at either air speed or for unmet hours    {len(audit['review_rooms'])} total"
    )


def verify_review(content, audit):
    body = " ".join(content.split())
    count = (len(audit["rooms"]) + 9) // 10
    expected = " ".join(review_line(audit).split())
    if body.count(expected) == count:
        return
    # Old reports can be replayed only if the printed count covers both speeds.
    prior = (
        f"Rooms requiring a comfort or unmet-hours review {len(audit['review_rooms'])} "
    )
    if body.count(prior) != count:
        raise ValueError(
            "Cooling sensitivity comfort count differs from the hourly results"
        )


def pages(perf, page, row, txt, sea, ink, rust):
    audit = perf["cooling_basis"]
    title = "Cooling capacity and fan heat"
    if not audit["rooms"]:
        page(title, "Review needed. The original annual inputs are retained.")
        txt(36, 143, audit["reason"], 14, rust, True)
        txt(
            36,
            179,
            "Confirm exact suffix, capacity basis, high-tap airflow and rated indoor and outdoor test conditions before using the energy comparison.",
        )
        return
    variant = perf["near_rating"]
    base = perf["base"]
    entries = list(audit["rooms"].items())
    for offset in range(0, len(entries), 10):
        page(
            title,
            "Sensitivity only. UK selection duties and the original annual runs are unchanged. The second calculation uses a nearby catalogue test point.",
        )
        row(
            120,
            [36, 220, 335, 444, 551, 664],
            [
                "Cooling input",
                "Facility kWh",
                "HVAC kWh",
                "Hours",
                "Outside range",
                "Warnings",
            ],
            True,
        )
        for n, (label, case, keys) in enumerate(
            [
                ("Selection as gross", base, audit["original_outside"]),
                ("Net plus model fan heat", variant, audit["variant_outside"]),
            ]
        ):
            row(
                140 + 17 * n,
                [36, 220, 335, 444, 551, 664],
                [
                    label,
                    f"{case['total_kwh']:.2f}",
                    f"{case['hvac_kwh']:.2f}",
                    case["hours"],
                    len(keys),
                    len(case["warnings"]),
                ],
            )
        txt(
            36,
            182,
            review_line(audit),
            11,
            ink,
            True,
        )
        xs = [36, 83, 170, 226, 291, 349, 405, 478, 548, 613, 682]
        row(
            208,
            xs,
            [
                "Room",
                "Indoor unit",
                "L/s",
                "UK W",
                "Net W",
                "Fan W",
                "Gross W",
                "SHR",
                "Base ratio",
                "Test ratio",
                "Daikin page",
            ],
            True,
        )
        for j, (k, q) in enumerate(entries[offset : offset + 10]):
            row(
                226 + 15 * j,
                xs,
                [
                    k,
                    q["indoor"],
                    f"{q['flow_lps']:g}",
                    q["selection_total_w"],
                    q["net_w"],
                    f"{q['fan_heat_w']:.2f}",
                    f"{q['gross_w']:.2f}",
                    f"{q['gross_shr']:.4f}",
                    f"{q['original_m3_s_w'] * 1e6:.2f}",
                    f"{q['variant_m3_s_w'] * 1e6:.2f}",
                    f"{q['book']}  p.{q['page']}",
                ],
            )
        txt(
            36,
            389,
            "Airflow per capacity in L/s per kW. EnergyPlus 25.2 single-speed DX range 40.27 to 60.41. SHR is the modelled gross sensible fraction.",
            10,
            sea,
            True,
        )
        for i, line in enumerate(
            [
                "Manufacturer net data use 27 / 19 C indoor dry / wet bulb, 35 C outdoor dry bulb, 5 m of pipe and zero lift. See annual.json for chart references.",
                "The model assumes full fan heat to air from flow times pressure rise divided by total fan efficiency. The base and alternate fan inputs match.",
                "Only gross coil capacity and sensible heat ratio change. COP, generic curves, heating, ventilation, loads, controls and weather stay fixed.",
                "The engine requires 26.7 / 19.4 C indoors. Confirm gross ratings at that point. This difference cannot establish energy savings.",
            ]
        ):
            txt(36, 411 + 19 * i, line, 10, rust if i == 3 else ink, i == 3)
        txt(36, 505, "Sensitivity IDF     " + variant["idf_sha256"], 9)
        txt(36, 525, "Sensitivity SQL    " + variant["sql_sha256"], 9)
    corrected = list(coil_state.rows(audit))
    for first in range(0, len(corrected), 12):
        page(
            coil_state.TITLE,
            "Sensitivity only. Transferring the net sensible duty with fan heat gives a supersaturated outlet at the simulation inlet.",
        )
        cols = [36, 106, 213, 303, 383, 441, 520, 608, 703]
        row(
            120,
            cols,
            [
                "Room",
                "Pair ID",
                "Raw SHR",
                "Gap K",
                "BF",
                "ADP C",
                "Used SHR",
                "Gap K",
                "Net W",
            ],
            True,
        )
        for i, record in enumerate(corrected[first : first + 12]):
            row(144 + 19 * i, cols, record)
        txt(
            36,
            393,
            "Check against manufacturer data at the actual operating conditions",
            13,
            rust,
            True,
        )
        for i, line in enumerate(
            [
                "Gap equals outlet dry bulb minus dew point. A negative gap rules out the raw sensible heat ratio at the engine inlet.",
                "The alternative holds total duty and flow fixed. BF is the catalogue bypass factor. ADP is the calculated apparatus dew point.",
                "Net W is the estimated sensible cooling after fan heat. Equipment selection and the primary annual run retain their original values.",
                "PsychroLib SI check at 26.6667 C, 0.0111847 kg/kg and 101325 Pa. See annual.json for the matched product references and balance.",
            ]
        ):
            txt(36, 425 + 19 * i, line, 10, ink)
