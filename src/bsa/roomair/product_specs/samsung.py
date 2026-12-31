"""Selected AC026 facts. Page numbers address the PDF files, starting at one."""

UK = dict(
    title="Samsung UK Slim Ducted specifications",
    page=2,
    url="https://samsung-climatesolutions.com/content/dam/dtnl-aem-samsung-seace/gb/en-gb/pi-sheets/cac/CAC%20-%20Slim%20Ducted%20%28DPM%29.pdf",
    sha256="118462398883a0cf06db76f05d7f9a530b7cc5fd7e2550e7d5490fef47db2285",
)
INSTALL = dict(
    title="Samsung LSP Duct installation DB68-08131A-03",
    page=7,
    dimensions_page=10,
    charge_page=6,
    url="https://wellair.dk/wp-content/uploads/2024/04/cac-slim-duct-installationsmanual.pdf",
    sha256="72e624ca2b789202e90af447cebf5f730544dcf52e1ad7d06c796d930df974c9",
)
TDB = dict(
    title="Samsung single split Europe R32 HP technical data book 4.1",
    page=108,
    dimensions_page=112,
    fan_page=118,
    url="https://www.climamarket.bg/wp-content/uploads/TDB-Single-for-Europe-R32-HP-ver.4.1_240221.pdf",
    sha256="c0c43e84a23e5b1963d52e8470f84dcd4b6efadb4dc441e60be06dd7654e5211",
)
THROW = dict(
    title="Titus TMRA F69",
    page=1,
    url="https://www.titus-hvac.com/file/827/TMRAperf_diffusers_2017.pdf",
    sha256="8b4c07a0cec57c1b9ed3dcc6e361281bf557dc8c6f9462da7bf055e0b8e5ea27",
)

# UK cooling at 23/16 C indoor and 30 C outdoors. The 254 mm round
# duct is a project allowance, independent of the rectangular flanges.
INDOOR = "AC026BNLDKG/EU"
OUTDOOR = "AC026RXADKG/EU"
PAIR = (INDOOR, OUTDOOR, 2400, 1900, 3300, 133, 25, 900, 254)
SPEEDS = (92, 108, 133)
# Subset used by this study, in cfm, horizontal T50 ft and inH2O.
TMRA = ((218, 7, 0.021), (273, 9, 0.033), (327, 11, 0.047))

# Europe TDB printed p.109. Separate observations, never extrapolated.
# (outdoor DB, indoor DB, indoor WB, total W, sensible W)
COOLING = (
    (21, 22, 16, 2500, 2000),
    (21, 25, 18, 2600, 2000),
    (35, 22, 16, 2400, 1900),
    (35, 25, 18, 2500, 1900),
)
# (outdoor DB, indoor DB, total W)
HEATING = ((-15, 22, 2800), (-15, 24, 2800), (-5, 22, 3200), (-5, 24, 3100))


def references():
    result = {}
    for key, source in (("units", UK), ("mounting", INSTALL), ("capacity", TDB), ("supply", THROW)):
        result[key] = f"{source['title']} p.{source['page']}. {source['url']}"
        result[key + "_sha256"] = source["sha256"]
    return result


def referenced(brief):
    return brief["references"].get("units_sha256") == UK["sha256"] or any(
        isinstance(row, (list, tuple))
        and ((row and row[0] == INDOOR) or (len(row) > 1 and row[1] == OUTDOOR))
        for row in brief["devices"]
    )


def validate(brief):
    if (
        brief["devices"] != [list(PAIR)]
        or brief.get("cooling_speeds_lps") != {INDOOR: list(SPEEDS)}
        or brief["tmra"].get("254") != [list(q) for q in TMRA]
        or any(brief["references"].get(k) != v for k, v in references().items())
    ):
        raise ValueError("AC026 study requires the published pair, project collar, source records and speeds")
