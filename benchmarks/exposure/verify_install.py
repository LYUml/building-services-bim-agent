"""Reconcile the installed issues and optional review ZIPs with the sealed trial."""

import argparse
import hashlib
import json
from pathlib import Path
import runpy
import zipfile

HERE = Path(__file__).resolve().parent
trial = runpy.run_path(str(HERE.parent / "split-system/verify_evidence.py"))
read, require, sha = (trial[k] for k in ("read", "require", "sha"))


def verify(data):
    study = read(HERE / "evidence.json")
    dev = read(HERE / "ratings.json")
    build, setup = data["candidate"], data["setup"]
    installed = data["readback"]
    require(
        trial["gate"](study) == data["gate"] == study["gate"]
        and not data["gate"]["ready"]
        and not build["release_published"]
        and not build["design_accepted"]
        and not installed["paired_credit"]
        and not installed["construction_approved"]
        and build["commit"] == "ddf6b7712bf2fac364dfdd1d5e06fbc2dae09392"
        and installed["frozen"] == dev["frozen"] == study["frozen"]["revision"],
        "separate trial and installed run",
    )
    require(
        setup["archive_sha256"] == build["sha256"]
        and setup["command"] == ["Setup.cmd"]
        and setup["empty_roaming_and_local_profiles"]
        and setup["uses_installed_licensed_autodesk_hosts"]
        and setup["prior_tools_on_path"]
        == dict.fromkeys(("python", "py", "git", "pip", "node", "bsa"))
        and setup["exit_code"] == 0
        and setup["revit_exit_codes"] == [0]
        and (setup["rooms"], setup["members"]) == (8, 47)
        and len(setup["plots"]) == setup["sheets"] == 2
        and all(p["accepted"] and p["note"].strip() for p in setup["plots"])
        and len(set(data["tests"]["modules"])) == 19
        and data["tests"]["result"].startswith("117 passed in "),
        "clean installation",
    )
    for i, (row, before, check, case) in enumerate(
        zip(
            installed["reissues"],
            dev["reissues"],
            data["inspection"],
            study["frozen"]["cases"],
            strict=True,
        ),
        1,
    ):
        key = case["case"]
        changed = [6, 7, row["pages"]] if row["pages"] == 16 else [6, row["pages"]]
        require(
            check["case"] == i
            and not check["alerts"]
            and check["changed"] == [["Performance.pdf", changed]]
            and check["only_digests"]
            and check["reviewed"]
            and row["case"] == key
            and row["building"] == case["building"]
            and row["review_required"]
            and not row["field_verified"]
            and len(row["drawings"]) == len(row["plots"]) == 2 * case["levels"],
            "installed inspection " + key,
        )
        for field in ("case", "building", "checks", "automatic_plan", "pages", "kwh"):
            require(row[field] == before[field], key + " " + field)
        for field in ("delta_kwh", "warning_counts", "other_warnings", "review", "idf"):
            require(row["rating"][field] == before["rating"][field], key + " " + field)


def archive(path, digest, rows):
    require(sha(path) == digest, "ZIP digest")
    with zipfile.ZipFile(path) as z:
        lines = z.read("SHA256SUMS").decode("utf8").splitlines()
        sums = {name: h for h, name in (line.split("  ", 1) for line in lines)}
        require(
            len(sums) == len(lines) == len(z.namelist()) - 1
            and set(z.namelist()) == set(sums) | {"SHA256SUMS"},
            "unique, complete manifest",
        )
        for name, h in sums.items():
            require(hashlib.sha256(z.read(name)).hexdigest() == h, name)
        for prefix, expected in rows:
            for name, h in expected.items():
                require(sums[prefix + name] == h, prefix + name)


def files(row):
    items = {"Air.rvt": row["model"], "Performance.pdf": row["report"]}
    drawings = row["drawings"] if "drawings" in row else row["dwgs"]
    levels = len(drawings) // 2
    for i, (dwg, pdf) in enumerate(zip(drawings, row["plots"], strict=True)):
        series, level = divmod(i, levels)
        code = f"M-{series * 500 + level + 1:03}"
        items[code + ".dwg"] = dwg
        items[code + ".pdf"] = pdf
    return items


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("setup", "review", "installed", "raw"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    data = read(HERE / "installed.json")
    verify(data)
    if args.setup:
        require(sha(args.setup) == data["candidate"]["sha256"], "source archive")
    if args.raw:
        replay = runpy.run_path(str(HERE / "verify_ratings.py"))["verify"]
        require(replay(args.raw) == data["readback"], "installed raw replay")
    if args.review:
        blind = read(HERE / "evidence.json")
        archive(
            args.review,
            data["archives"]["review"],
            [
                (r["building"] + "/" + r["arm"] + "/", files(r["delivery"]))
                for r in blind["submissions"]
            ],
        )
    if args.installed:
        archive(
            args.installed,
            data["archives"]["installed"],
            [
                (
                    r["building"] + "/",
                    {
                        **files(r),
                        "plan.json": r["automatic_plan"],
                        "energy/near_rating/model.idf": r["rating"]["idf"],
                        "energy/near_rating/eplusout.sql": r["rating"]["sql"],
                    },
                )
                for r in data["readback"]["reissues"]
            ],
        )
    checks = [k for k, v in vars(args).items() if v]
    print(json.dumps({"verified": checks, "gate": data["gate"]}))
