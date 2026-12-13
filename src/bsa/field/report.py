"""Print design-day results and open review items. Preserve units and scope."""

from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.lib.utils import simpleSplit
import math
import pymupdf

NAVY = "#122c43"
BLUE = "#126a97"
TEAL = "#087862"
RUST = "#ab4c28"
GREY = "#546579"
W, H = landscape(A4)


def transfer_notes(t):
    """Unspecified residuals and opening evidence must stay visibly unresolved."""

    def number(x):
        return type(x) in (float, int) and math.isfinite(x) and x >= 0

    if isinstance(t, dict) and number(t.get("door_only_shortfall_m3h")):
        after = t.get("shortfall_allowing_modeled_open_passages_m3h")
        residual = ("%.2f m3/h" % after) if number(after) else "pending verification"
        return (
            "Door-only shortfall   %.2f m3/h   |   Shortfall with assumed open passages   %s"
            % (t["door_only_shortfall_m3h"], residual),
            "Open passages are unconfirmed. Check door positions and supplementary free area.",
        )
    if not isinstance(t, dict) or not number(t.get("shortfall_m3h")):
        return (
            "Transfer duty pending. See submitted basis and survey the actual door paths.",
            "",
        )
    remaining = t.get("remaining_m3h")
    residual = (
        ("%.1f m3/h short" % remaining) if number(remaining) else "pending verification"
    )
    status = (
        "Before improvements   %.1f m3/h short    |    Residual   %s    |    Verify openings and fire separation."
        % (t["shortfall_m3h"], residual)
    )
    rows = t.get("proposed_openings")
    if (
        isinstance(rows, list)
        and rows
        and all(
            isinstance(q, dict)
            and q.get("door")
            and number(q.get("additional_free_cm2"))
            for q in rows
        )
    ):
        area = ", ".join(
            f"{q.get('mark', '')} {q['door']} {q.get('kind', '')} {q['additional_free_cm2']} cm2"
            for q in rows
        )
        return status, "Additional free area   /   " + area
    return (
        status,
        "Opening details require review. Refer to the submitted transfer record.",
    )


def publish(path, m, b, p, reopen, plan_hash):
    c = Canvas(str(path), pagesize=(W, H))
    c.setTitle("Residential HVAC | Design-day performance")

    def string(x, y, value, size=10, color=NAVY, bold=False, width=None):
        font = "Helvetica-Bold" if bold else "Helvetica"
        text = str(value)
        if width:
            size = min(size, width / max(0.1, stringWidth(text, font, 1)))
        c.setFillColor(HexColor(color))
        c.setFont(font, size)
        c.drawString(x, H - y, text)

    def rule(x, y, w, color="#CBD6DC", t=0.6):
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(t)
        c.line(x, H - y, x + w, H - y)

    def page(title, number):
        string(
            36,
            34,
            "MECHANICAL     /     DESIGN STUDY      +      " + str(m["building"]),
            9,
            TEAL,
            True,
        )
        string(665, 34, "REVIEW REQUIRED     /     %02d" % number, 9, RUST, True)
        string(36, 70, title, 25, NAVY, True, width=763)
        rule(36, 86, 768)
        rule(36, 548, 768)
        string(
            36,
            565,
            "Swiss Dwellings   /   "
            + str(m.get("source", "client geometry"))
            + "   /   Adapted model   /   See sources and conditions",
            8,
            GREY,
            width=555,
        )
        string(627, 565, "PLAN SHA-256    " + plan_hash[:16], 8, GREY)

    def metric(x, value, label):
        string(x, 123, value, 19, NAVY, True, width=173)
        string(x, 141, label, 9, TEAL, True)

    page("Residential HVAC    /    Design-day performance", 1)
    perf = p.get("performance", {})
    hourly = perf.get("hourly_w", [])
    peak = lambda j: max((sum(hour[i] for i in j) for hour in hourly), default=0)
    metric(36, str(len(p["units"])) + " homes", "APARTMENT INTERFACES")
    metric(
        231,
        ("%.2f kW" % (peak([0, 1]) / 1000)) if hourly else "Missing",
        "PEAK COOLING   /   THERMAL",
    )
    metric(
        429,
        ("%.2f kW" % (peak([2]) / 1000)) if hourly else "Missing",
        "PEAK HEATING   /   THERMAL",
    )
    metric(630, str(reopen["segments"]), "REOPENED IFC RUNS")
    for left, start, label, cols in [
        (36, 0, "SUMMER   /   COOLING", [(0, BLUE), (1, TEAL)]),
        (431, 24, "WINTER   /   HEATING", [(2, RUST)]),
    ]:
        total = 0
        if len(hourly) == 48:
            data = hourly[start : start + 24]
            upper = max(1, max(sum(q[k] for k, _ in cols) for q in data))
            for j in (0, 0.5, 1):
                rule(left + 36, 319 - 111 * j, 328)
                string(left, 322 - 111 * j, "%.1f" % (j * upper / 1000), 8, GREY)
            for i, q in enumerate(data):
                y = 319
                for k, color in cols:
                    c.setFillColor(HexColor(color))
                    dy = q[k] * 111 / upper
                    c.rect(left + 36 + i * 13.65, H - y, 9.7, dy, fill=1, stroke=0)
                    y -= dy
                    total += q[k]
                if i % 4 == 0:
                    string(left + 36 + i * 13.65, 334, "%02d" % i, 8, GREY)
        string(left, 176, label, 11, NAVY, True)
        string(
            left,
            192,
            "Thermal kW     /     "
            + (
                "%.2f kWh per design day" % (total / 1000)
                if hourly
                else "Hourly data missing"
            ),
            9,
            GREY,
        )
    string(36, 355, "Sensible", 9, BLUE, True)
    string(99, 355, "Latent", 9, TEAL, True)
    string(431, 355, "Heating", 9, RUST, True)
    rule(36, 370, 768)
    string(36, 392, "How to read this issue", 13, NAVY, True)
    notes = [
        "These are trial design days. The bars show coincident thermal demand for occupied supply rooms, excluding plant and auxiliary electricity.",
        "Separate apartment ventilation balances fresh supply and wet extract. Local coils recirculate room air. The service boundary is the apartment interface.",
        "The selected components are nominal candidates. Review temperatures, minimum output, sound, throws, condensate, access and controls.",
        "The IFC and drawings show proposed coordination geometry. Confirm structural penetrations, outdoor connections, shafts, transfer and available ceiling depth.",
        "Physical connectors in the saved IFC were read back for "
        + str(reopen["connections"])
        + " connections. This does not verify constructability or site compliance.",
        "Building flags   "
        + str(len(p.get("failures", [])))
        + "   /   Unit flags   "
        + str(sum(len(u.get("failures", [])) for u in p["units"]))
        + ". See the independent review separately. A missing flag is not engineering approval.",
    ]
    for i, t in enumerate(notes):
        string(36, 412 + 20 * i, t, 10, RUST if i == 5 else NAVY, width=762)
    c.showPage()
    for i, u in enumerate(p["units"], 2):
        page("Apartment " + str(u["unit"]) + "    /    Floor " + str(u["floor"]), i)
        air = [r for r in u["branches"] if r["service"] in ("S", "E")]
        for x, k, label in [(36, "S", "SUPPLY"), (231, "E", "EXTRACT")]:
            metric(
                x, "%.1f m3/h" % sum(r["flow"] for r in air if r["service"] == k), label
            )
        metric(429, str(u.get("hrv") or "Pending"), "HEAT RECOVERY SCREEN")
        metric(
            630,
            str(len(u.get("review", [])) + len(u.get("failures", []))),
            "UNIT FLAGS   /   SEE PLAN",
        )
        ys = 164
        cols = [36, 200, 308, 409, 520, 652]

        def row(y, values, header=False):
            for x, X, v in zip(cols, cols[1:] + [800], values):
                string(x, y, v, 9, TEAL if header else NAVY, header, width=X - x - 10)

        row(
            ys,
            ["ROOM", "SENSIBLE W", "LATENT W", "HEAT W", "WATER L/s", "RATING SCREEN"],
            True,
        )
        for j, r in enumerate(u["rooms"][:10]):
            row(
                ys + 15 * (j + 1),
                [
                    r["id"],
                    *["%.1f" % x for x in r["peaks_w"]],
                    "%.4f" % r["water_ls"],
                    r.get("fcu") or "Review",
                ],
            )
        if len(u["rooms"]) > 10:
            string(
                36, 328, "Additional entries in the machine-readable schedule.", 9, GREY
            )
        rule(36, 336, 768)
        string(
            36, 355, "Distribution options    /    common boundaries", 12, NAVY, True
        )
        row(
            373,
            ["HUB X / Y   m", "RUN m", "BENDS", "AIR Pa", "WATER kPa", "COST INDEX"],
            True,
        )
        for j, alt in enumerate(u.get("alternatives", [])[:3]):
            try:
                cp = alt.get("critical_pa", alt.get("worst_pa"))
                index = alt.get("cost_index", alt.get("relative_cost_index"))
                row(
                    390 + j * 16,
                    [
                        "%.2f / %.2f" % tuple(alt["hub"]),
                        "%.2f" % alt["length_m"],
                        alt["turns"],
                        "%.1f" % max(cp["S"], cp["E"]),
                        "%.1f" % (cp["water"] / 1000),
                        "Rejected"
                        if alt.get("failures")
                        else ("%.2f" % index if index is not None else "Pending"),
                    ],
                )
            except (KeyError, TypeError, ValueError):
                string(36, 390 + j * 16, "Alternative details in submission", 9, GREY)
        if not u.get("alternatives"):
            string(36, 391, "No alternatives supplied.", 9, RUST)
        rule(36, 435, 768)
        t = u.get("transfer", {})
        string(36, 458, "Door transfer    /    required improvement", 11, NAVY, True)
        status, details = transfer_notes(t)
        string(36, 478, status, 10, RUST if "pending" in status else NAVY, width=763)
        if details:
            string(36, 497, details, 9, GREY, width=763)
        notes = u.get("failures", []) + u.get("review", [])
        message = "Review    /    " + (
            "  |  ".join(notes) or "Check installation conditions"
        )
        lines = simpleSplit(message, "Helvetica", 9, 750)
        for j, line in enumerate(lines[:2]):
            string(36, 514 + j * 12, line, 9, RUST)
        if len(lines) > 2:
            string(
                36,
                538,
                "Additional review items are in the apartment record in plan.json.",
                8,
                GREY,
            )
        c.showPage()
    page("Sources and conditions", len(p["units"]) + 2)
    l, a = b["loads"], b["air"]
    rows = [
        ("Architecture", m.get("credit", "Client geometry")),
        (
            "Thermal model",
            "Trial brief. The BSA method adapts RC_BuildingSimulator by the Department of Architecture and Building Systems, ETH Zurich, and SI PsychroLib.",
        ),
        (
            "Setpoints",
            "Heating %g C   /   cooling %g C   /   indoor RH %.0f%%   /   summer maximum %g C   /   winter minimum %g C."
            % (
                l["indoor_heat_c"],
                l["indoor_cool_c"],
                100 * l["indoor_rh"],
                max(l["summer_c"]),
                min(l["winter_c"]),
            ),
        ),
        (
            "Air side",
            "Sensible recovery %.0f%%   /   assumed infiltration %.2f ACH   /   external budget %g Pa. Confirm transfer openings, acoustics and pressure curves."
            % (
                a["hr_sensible_fraction"] * 100,
                l["infiltration_ach"],
                a["external_pa"],
            ),
        ),
        (
            "Water side",
            "Two-pipe changeover. Check simultaneous heating and cooling, balancing, plant connection and valve authority.",
        ),
        (
            "Coil ratings",
            "Daikin FWT-CT / GT installation manual, product information tables. Selection is limited to the published nominal operating points.",
        ),
        (
            "Ventilation",
            "Zehnder ComfoAir Q350 and Q450 ST. Use the 200 Pa point for a capacity screen only. See brief.json for the individual manufacturer links.",
        ),
        (
            "Calculation scope",
            "The paired study evaluates performance against a separate matrix calculation. Confirm the submitted calculation method in the plan and design notes.",
        ),
        (
            "Limits",
            "No annual energy prediction, statutory approval or permission to cut walls is implied. Verify actual room uses, occupancies, weather and constructions.",
        ),
    ]
    for j, (title, value) in enumerate(rows):
        string(36, 114 + j * 47, title, 11, TEAL, True)
        string(36, 132 + j * 47, value, 9.2, NAVY, width=765)
    c.showPage()
    c.save()
    with pymupdf.open(path) as doc:
        if len(doc) != len(p["units"]) + 2 or any(
            not page.get_text().strip() for page in doc
        ):
            raise ValueError("Incomplete performance report")
        return len(doc)
