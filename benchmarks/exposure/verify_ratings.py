"""Check a fresh automatic issue against the frozen decisions and raw cooling results."""

import argparse
from contextlib import closing
from pathlib import Path
import json
import math
import runpy
import sqlite3
from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
verifier = runpy.run_path(str(HERE.parent / "split-system/verify.py"))
read = verifier["read"]
sha = verifier["sha"]
require = verifier["require"]
review = runpy.run_path(str(HERE / "judge.py"))["review"]


def reconcile(energy, keys):
    annual = read(energy / "annual.json")
    book = annual["cooling_basis"]
    extra = annual["near_rating"]
    base = annual["base"]
    require(
        set(keys) == set(book["rooms"]) == set(book["original_outside"])
        and not book["variant_outside"]
        and extra["hours"] == 8760,
        "rating scope",
    )
    with closing(
        sqlite3.connect(
            (energy / "near_rating/eplusout.sql").resolve().as_uri() + "?mode=ro",
            uri=True,
        )
    ) as db:
        sizes = {
            (k, name, unit): number
            for k, name, unit, number in db.execute(
                "select CompName,Description,Units,Value from ComponentSizes"
            )
        }
        for k in keys:
            fan = k + " PTHP SUPPLY FAN"
            coil = k + " PTHP COOLING COIL"
            power = sizes[fan, "Design Electric Power Consumption", "W"]
            capacity = sizes[
                coil, "User-Specified Gross Rated Total Cooling Capacity", "W"
            ]
            sensible = (
                capacity
                * sizes[coil, "User-Specified Gross Rated Sensible Heat Ratio", ""]
            )
            flow = sizes[coil, "User-Specified Rated Air Flow Rate", "m3/s"]
            # All selected rooms in this particular study used the same high-tap pair.
            # Daikin EEDEN21B p29, net cooling at 27/19 C indoors, 35 C outdoors.
            require(
                abs(power - 0.145 * 95.04 / 0.45) < 1e-4
                and abs(capacity - power - 2400) < 0.001
                and abs(sensible - power - 2000) < 0.001
                and abs(flow - 0.145) < 1e-8
                and book["rooms"][k]["chart"] == "4D133740",
                "fan heat and net capacity " + k,
            )
        vals = dict(
            db.execute(
                "select Name,sum(Value)/3600000 from ReportData join ReportDataDictionary using(ReportDataDictionaryIndex) where ReportingFrequency='Hourly' and Units='J' and Name IN ('Heating:Electricity','Cooling:Electricity','Fans:Electricity') group by Name having count(distinct TimeIndex)=8760"
            )
        )
        require(
            len(vals) == 3 and abs(sum(vals.values()) - extra["hvac_kwh"]) < 0.001,
            "HVAC meter sum",
        )
    counts = {}
    for name in ("base", "near_rating"):
        log = (energy / name / "eplusout.err").read_text(errors="replace")
        counts[name] = log.count(
            "Rated air volume flow rate per watt of rated total cooling capacity is out of range"
        )
    require(counts == {"base": len(keys), "near_rating": 0}, "native sizing messages")
    return dict(
        delta_kwh=round(extra["total_kwh"] - base["total_kwh"], 6),
        warning_counts=counts,
        other_warnings=len(extra["warnings"]),
        review=book["review_rooms"],
        idf=extra["idf_sha256"],
        sql=extra["sql_sha256"],
    )


def replay(d, c, record):
    issue = d / "issued"
    paths = [d / name for name in ("building.json", "brief.json")]
    hs = list(map(sha, paths))
    require(hs == [c["input"], record["frozen"]["brief"]], "original inputs")
    m, b = map(read, paths)
    p = read(issue / "plan.json")
    score = review(m, b, p, hs)
    old = next(
        r for r in record["submissions"] if r["case"] == c["case"] and r["arm"] == "bsa"
    )
    proof = read(issue / "issue.json")
    replay_digest = next(
        r["sha256"] for r in read(HERE / "automatic.json") if r["case"] == c["case"]
    )
    require(
        proof["revit_exit"] == 0
        and proof["cooling_rating_review"] == "review"
        and hs == [proof["sha256"]["Model"], proof["sha256"]["Brief"]]
        and sha(issue / "plan.json") == proof["sha256"]["Proposal"] == replay_digest,
        "proposal and exit",
    )
    require(
        score["passed"]
        and math.isclose(score["quality"], old["quality"], abs_tol=1e-7),
        "unmodified design score",
    )
    result = verifier["verify"](issue, m, b, score)
    require(
        not result["review"]
        and not result["checks_failed"]
        and not result["warnings"]
        and not result["field_verified"],
        "native review",
    )
    require(
        all(v == result["kwh"][key] for key, v in old["delivery"]["kwh"].items()),
        "original three scenarios",
    )
    detail = reconcile(issue / "energy", score["details"])
    pdf = PdfReader(issue / "Performance.pdf")
    require(
        "Cooling capacity and fan heat" in pdf.pages[5].extract_text(),
        "report position",
    )
    return dict(
        case=c["case"],
        building=m["building"],
        checks=score["checks"],
        automatic_plan=sha(issue / "plan.json"),
        model=result["model"],
        drawings=result["dwgs"],
        plots=result["plots"],
        pages=result["pages"],
        report=result["report"],
        kwh=result["kwh"],
        rating=detail,
        review_required=True,
        field_verified=False,
    )


def verify(root):
    record = read(HERE / "evidence.json")
    return dict(
        frozen=record["frozen"]["revision"],
        paired_credit=False,
        construction_approved=False,
        reissues=[
            replay(root / c["case"], c, record) for c in record["frozen"]["cases"]
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--save", type=Path)
    a = p.parse_args()
    data = verify(a.root)
    if a.save:
        with a.save.open("x", encoding="utf8", newline="\n") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    else:
        require(data == read(HERE / "ratings.json"), "published reissues")
    for row in data["reissues"]:
        print(row["building"], row["checks"], row["kwh"], row["rating"]["delta_kwh"])
