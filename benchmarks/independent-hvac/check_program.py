"""Read-only independent reconstruction for the 523 people-change development pair."""

import hashlib
import json
import math
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import ezdxf
from pypdf import PdfReader


def read(path):
    return json.loads(path.read_bytes())


def require(ok, name):
    if not ok:
        raise ValueError(name)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_sql(path, rates, counts):
    with closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as con:

        def series(k, name):
            values = con.execute(
                """SELECT t.Hour,r.Value FROM ReportData AS r
              JOIN Time AS t USING (TimeIndex)
              JOIN ReportDataDictionary AS d USING (ReportDataDictionaryIndex)
              WHERE d.ReportingFrequency='Hourly' AND d.KeyValue=? AND d.Name=? ORDER BY t.TimeIndex""",
                (k, name),
            ).fetchall()
            require(
                len(values) == 8760
                and all(h == 1 + i % 24 for i, (h, _) in enumerate(values)),
                k + " hours",
            )
            return [v for _, v in values]

        fans = {}
        for k, rate in rates.items():
            # Test brief uses 100 Pa and efficiency 0.5 per fan. Each hour has
            # 3600 seconds. Outdoor volume rate in the SQL is in m3/s.
            for name, key, target in [
                ("Zone Ventilation Standard Density Volume Flow Rate", k, rate / 1000),
                ("Zone Ventilation Fan Electricity Energy", k, rate * 0.4 * 3600),
                (
                    "Other Equipment Convective Heating Energy",
                    k + "SENSIBLE",
                    counts[k] * 70 * 3600,
                ),
                (
                    "Other Equipment Latent Gain Energy",
                    k + "LATENT",
                    counts[k] * 45 * 3600,
                ),
            ]:
                values = series(key, name)
                require(
                    all(
                        math.isclose(v, target if 8 <= i % 24 < 17 else 0, abs_tol=1e-6)
                        for i, v in enumerate(values)
                    ),
                    key + " " + name,
                )
            fans[k] = (
                sum(series(k, "Zone Ventilation Fan Electricity Energy")) / 3600000
            )
        return fans


def run(root, first, *, name=None, setpoints=None):
    d = root / (name or str(first)) / "issued"
    manifest = read(d / "issue.json")
    require(
        not manifest["host_warnings"] and manifest["revit_exit"] == 0, "Revit status"
    )
    for k, name in {
        "Model": "inputs/building.json",
        "Brief": "inputs/brief.json",
        "Readback": "reopened.json",
        "Revit": "Air.rvt",
        "M-001": "M-001/Drawing.dwg",
        "M-501": "M-501/Drawing.dwg",
        "Annual": "energy/annual.json",
        "Services": "services.json",
    }.items():
        require(sha(d / name) == manifest["sha256"][k], k)
    require(sha(d / "Performance.pdf") == manifest["report_sha256"], "report hash")
    require(
        len(manifest["sheets"]) == 2
        and all(
            s["reopened"]
            and s["plot"]["dwg_unchanged"]
            and s["plot"]["pdf_sha256"] == sha(d / s["sheet"] / "Drawing.pdf")
            for s in manifest["sheets"]
        ),
        "DWG plots",
    )
    receipt = read(d / "reopened.json")
    model = read(d / "inputs/building.json")
    report = " ".join(
        " ".join(
            p.extract_text() for p in PdfReader(d / "Performance.pdf").pages
        ).split()
    )
    annual = read(d / "energy/annual.json")
    counts = {"Z001": first, "Z002": 2}
    rates = {
        z["key"]: 5 * counts[z["key"]] + 0.3 * z["net_area_m2"] for z in model["zones"]
    }
    for mode in ("base", "reference", "alternative", "near_rating"):
        path = d / "energy" / mode / "eplusout.sql"
        require(sha(path) == annual[mode]["sql_sha256"], "SQL binding")
        electricity = check_sql(path, rates, counts)
    sheet = read(d / "M-001.json")["sheet"]
    u, v = sheet["window"][:2]
    scale = sheet["scale"]
    text = [
        ((obj.dxf.insert.x - u) / scale, (obj.dxf.insert.y - v) / scale, obj.dxf.text)
        for obj in ezdxf.readfile(d / "M-001/reopened/source-export.dxf")
        .modelspace()
        .query("TEXT")
    ]

    def cell(x, y):
        a = [s for i, j, s in text if abs(i - x) < 0.05 and abs(j - y) < 0.05]
        require(len(a) == 1, "unique DWG cell")
        return a[0]

    rows = {}
    for i, z in enumerate(model["zones"]):
        k = z["key"]
        j = k[1:]
        n = counts[k]
        rate = rates[k]
        # Reconstruct this brief without invoking the BSA load module.
        a = z["net_area_m2"]
        h = z["h"]
        gl = z["glass_m2"]
        mass = 1.2 * (rate / 1000 + 0.7 * a * h / 3600)
        ua = (
            0.55 * (h * z["facade_m"] - gl)
            + 1.6 * gl
            + a * (0.38 * z["base"] + 0.32 * z["roof"])
            + 1006 * mass
        )
        sensible = ua * 9 + 11 * a + 86 * gl + n * 70 + 0.2 * rate
        latent = mass * 10000 + 45 * n
        cooling = sensible + latent
        heat_c = setpoints[k] if setpoints else 23
        heating = ua * (heat_c + 7)
        candidates = [
            ("FDXM25F9", "RXM25R9", 2350, 1810, 3200),
            ("FDXM35F9", "RXM35R9", 3320, 2260, 4000),
        ]
        indoor, outdoor, *_ = next(
            t
            for t in candidates
            if t[2] >= 1.1 * cooling
            and t[3] >= 1.1 * sensible
            and t[2] - t[3] >= 1.1 * latent
            and t[4] >= 1.1 * heating
        )
        r = receipt["survey"]["program"][k]
        require(
            r
            == [
                "OFFICE_SPACE",
                f"People {n} / OA {rate:.2f} L/s / Existing balanced / Verify",
            ],
            "RVT people",
        )
        air = receipt["items"]
        pipes = receipt["services"]["items"]
        require(
            air["U" + j]["selection"] == indoor + " / " + outdoor, "reopened selection"
        )
        for prefix, peers in [
            ("BS", "US"),
            ("BR", "UR"),
            ("L", "UO"),
            ("G", "UO"),
            ("C", "UT"),
        ]:
            edge = (air if len(prefix) == 2 else pipes)[prefix + j]
            require(
                len(edge["ports"]) == 2
                and all(p["connected"] and len(p["owners"]) == 1 for p in edge["ports"])
                and {p["owners"][0] for p in edge["ports"]} == {p + j for p in peers},
                "connection " + prefix + j,
            )
            if len(prefix) == 2:
                require(
                    abs(edge["q"] - 522) < 0.01 and abs(edge["mm"] - 254) < 0.01,
                    "air flow and neck",
                )
        require(cell(524 + 49 * i, 380) == f"{k}  {n}p  {rate:.2f}", "DWG occupancy")
        if setpoints:
            require(
                receipt["survey"]["control"][k]
                == f"Heat {heat_c:g} C / Cool 24 C / Proposed"
                and cell(524 + 49 * i, 409) == f"{k}  {heat_c:g} C",
                "reopened thermostats",
            )
            require(
                f"{round(sensible)} {round(latent)} {round(heating)} 145 254" in report,
                "thermal duties in report",
            )
        require(
            [cell(x, 508 - 14 * i) for x in (524, 633, 660, 689, 737, 758)]
            == [k, str(round(cooling)), str(round(heating)), indoor, "145", "254"],
            "DWG duty",
        )
        require(
            f"{k} OFFICE_SPACE {n} {n * 70} {n * 45} Sum {rate:.2f} {rate:.2f} {electricity[k]:.2f}"
            in report,
            "report duty",
        )
        rows[k] = dict(
            people=n,
            outdoor_lps=rate,
            cooling_w=cooling,
            indoor=indoor,
            balanced_fan_kwh=electricity[k],
            sensitivity=annual["base"]["zones"][k]["sensitivity"]["fraction"],
        )
    return dict(
        rows=rows,
        hashes=manifest["sha256"],
        report=manifest["report_sha256"],
        kwh=annual["base"]["total_kwh"],
        review=manifest["coordination"]["occurrence"],
        native_exit=manifest["revit_exit"],
    )


def verify(root):
    pair = [run(root, n) for n in (1, 5)]
    a, b = pair
    require(
        a["hashes"]["Model"] == b["hashes"]["Model"]
        and a["hashes"]["Brief"] != b["hashes"]["Brief"],
        "input pair",
    )
    prior, current = (q["rows"]["Z002"] for q in pair)
    for key in ("people", "outdoor_lps", "cooling_w", "indoor", "balanced_fan_kwh"):
        require(prior[key] == current[key], "other room changed " + key)
    require(
        current["sensitivity"] >= prior["sensitivity"], "other room comfort degraded"
    )
    sources = [read(root / str(n) / "issued/reopened.json") for n in (1, 5)]
    for tag in ("S002", "R002", "U002", "O002", "T002", "C002", "G002", "L002"):
        previous, after = [
            (r["items"] if tag[0] in "SRU" else r["services"]["items"])[tag]
            for r in sources
        ]
        for coordinate in ("start", "end") if tag[0] in "CGL" else ("xyz",):
            require(
                math.dist(previous[coordinate], after[coordinate]) <= 0.0002,
                tag + " " + coordinate,
            )
    require(
        a["rows"]["Z001"]["indoor"] != b["rows"]["Z001"]["indoor"],
        "selection unchanged",
    )
    return dict(
        scope="Known building 523. Controlled headcount change, imposed weather, separate assumed balanced ventilation. No blind-test credit.",
        field_verified=False,
        sql_runs=8,
        zone_hours=140160,
        issues=pair,
    )


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), allow_nan=False, indent=2))
