"""Check the portable reissue using the repository's post-reveal fingerprints."""

import argparse
from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path

from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
MANIFEST = "2c046ba6434378320fca18c29043ba1d36c7e1efb388a4343a9adad29eeb8255"


def read(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def check(condition, description):
    if not condition:
        raise ValueError("Portable reissue mismatch in " + description)


def pages(path):
    return [" ".join(p.extract_text().split()) for p in PdfReader(path).pages]


def field(folder, receipt, record):
    pdf = folder / "observations/Field-checks.pdf"
    review = folder / "observations/field-review.json"
    book = pages(pdf)
    results = read(review)
    template = read(folder / "field-template.json")
    logs = read(folder / "logger-map.json")
    linked = read(folder / "reopened.json")
    service = read(folder / "services.json")
    check(
        not template["measured"]
        and results["status"] == "review"
        and not results["failed"]
        and len(results["pending"]) == record["field_pending"]
        and not results["construction_approved"],
        "site evidence",
    )
    check(
        results["measurements_sha256"] == logs["template_sha256"] == receipt["Traverse"]
        and template["basis"] == results["basis"]
        and all(receipt[k] == v for k, v in template["basis"].items()),
        "field links",
    )
    stamp = digest(review)
    check(
        all(
            stamp in p and record["model"] in p and "FIELD CHECK REVIEW" in p
            for p in book
        ),
        "book provenance",
    )
    n = record["rooms"]
    check(
        set(template["rooms"]) == set(results["rooms"]) == set(service["rooms"])
        and len(template["rooms"]) == n,
        "room count",
    )
    for k, room in template["rooms"].items():
        matches = [p for p in book if f"Room {k} /" in p]
        check(len(matches) == 1, "page " + k)
        page = matches[0]
        for prefix, role in (("S", "supply"), ("R", "return")):
            uid = linked["items"][prefix + k[1:]]["uid"]
            check(uid == room[role + "_uid"] and uid in page, "terminal " + k)
        check(
            len(room["traverse"]) == 12 and page.count(" Open") == 12,
            "point count " + k,
        )
        for i, point in enumerate(room["traverse"]):
            x, y, z = point["xyz_m"]
            tag = "ABCD"[i // 3]
            start = 3 * (i // 3) + 1
            check(
                f"{tag} {x:.4f} {y:.4f} {start}, {start + 1}, {start + 2}" in page
                and f"{i + 1:02} {tag} {z:.1f} ________ ________ ________ Open" in page
                and point["speed_ms"] is None
                and point["temperature_c"] is None,
                "point " + k + "/" + str(i + 1),
            )
    expected = []
    for row in service["noise"].values():
        for w in row["receivers"]:
            p = template["windows"][w["id"]]
            check(w["xyz"] == p["xyz_m"] and p["dba"] is None, "window " + w["id"])
            expected.append(
                (
                    w["id"],
                    *(f"{v:.3f}" for v in w["xyz"]),
                    f"{w['centre_dba']:.2f}",
                    f"{w['upper_dba']:.2f}",
                    "________",
                    f"{results['criteria']['window_dba']:.1f}",
                    "Open",
                )
            )
    actual = []
    for page in book[n:]:
        tokens = page.split("Reported Limit Check ")[1].split(" Model uses")[0].split()
        check(len(tokens) % 9 == 0, "window columns")
        actual.extend(tuple(tokens[i : i + 9]) for i in range(0, len(tokens), 9))
    check(
        len(actual) == len(template["windows"])
        and Counter(expected) == Counter(actual),
        "sound table",
    )
    return dict(
        rooms=n,
        points=n * 12,
        windows=len(expected),
        pages=len(book),
        review=stamp,
        book=digest(pdf),
        status=results["status"],
    )


def verify(root):
    check(digest(root / "SHA256.json") == MANIFEST, "published manifest")
    saved = read(HERE / "reissued.json")
    check(
        saved == read(root / "reissued.json") and not saved["release_credit"],
        "reference",
    )
    manifest = read(root / "SHA256.json")
    for name, sha in manifest.items():
        path = (root / name).resolve()
        check(path.is_relative_to(root.resolve()) and digest(path) == sha, name)
    data = []
    for r in saved["issues"]:
        base = root / r["building"]
        folder = base / "bsa"
        issue = read(folder / "issue.json")
        check(
            not issue["construction_approved"]
            and not issue["host_warnings"]
            and issue["revit_exit"] == 0,
            "host status",
        )
        expected = {
            "Revit": "Air.rvt",
            "Services": "services.json",
            "Logger map": "logger-map.json",
            "Traverse": "field-template.json",
            "BCF": "Coordination/Coordination.bcf",
            "Readback": "reopened.json",
            "Annual": "energy/annual.json",
            "Proposal": "plan.json",
        }
        receipt = issue["sha256"]
        check(
            all(digest(folder / p) == receipt[k] for k, p in expected.items())
            and receipt["Revit"] == r["model"],
            "reopened issue",
        )
        hashes = [digest(base / f) for f in ("building.json", "brief.json")]
        plan = read(folder / "plan.json")
        check(
            hashes == plan["input_sha256"] == [receipt["Model"], receipt["Brief"]],
            "survey and brief",
        )
        ordered = sorted(plan["choices"], key=lambda x: x["key"])
        decisions = json.dumps(
            ordered, sort_keys=True, allow_nan=False, separators=(",", ":")
        )
        check(
            sha256(decisions.encode()).hexdigest() == r["choices_sha256"], "decisions"
        )
        for sheet, dwg, plot in zip(
            issue["sheets"], r["dwgs"], r["plots"], strict=True
        ):
            number = sheet["sheet"]
            check(
                digest(folder / number / "Drawing.dwg") == dwg == receipt[number]
                and digest(folder / number / "Drawing.pdf")
                == plot
                == sheet["plot"]["pdf_sha256"],
                number,
            )
        check(
            digest(folder / "Performance.pdf") == issue["report_sha256"] == r["report"],
            "report",
        )
        for name, run in r["annual"].items():
            path = folder / "energy" / name
            check(
                digest(path / "model.idf") == run["idf"]
                and "not fully enclosed"
                not in (path / "eplusout.err").read_text(errors="replace").lower(),
                name,
            )
        data.append(dict(building=r["building"], **field(folder, receipt, r)))
    return dict(files=len(manifest), books=data, release_credit=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.folder), indent=2))
