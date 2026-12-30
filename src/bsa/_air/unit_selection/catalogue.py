"""Source keys and paired cooling ratings shared by selection and simulation."""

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
