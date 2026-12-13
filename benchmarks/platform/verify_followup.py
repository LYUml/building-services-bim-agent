"""Verify both post-blind installations and optionally the matched local archives."""

from pathlib import Path
import argparse
import hashlib
import json
import math
import runpy
import zipfile

HERE = Path(__file__).resolve().parent
frozen = runpy.run_path(str(HERE.parent / "split-system" / "verify_evidence.py"))
read, require, sha = (frozen[k] for k in ("read", "require", "sha"))


def verify(data, study, limits):
    require(
        frozen["gate"](study) == study["gate"] and not study["gate"]["ready"],
        "preserve original decision",
    )
    install = data["clean_install"]
    require(
        data["frozen"] == study["frozen"]["revision"]
        and data["source"]["sha256"] == install["archive_sha256"]
        and not data["release_published"]
        and not data["construction_approved"],
        "separate builds",
    )
    require(
        install["empty_roaming_and_local_profiles"]
        and not any(install["prior_tools_on_path"].values())
        and install["exit_code"] == 0
        and install["revit_exit_codes"] == [0]
        and len(install["plots"]) == install["sheets"] == 2
        and all(p["accepted"] for p in install["plots"]),
        "installation",
    )
    cases = study["frozen"]["cases"]
    require(
        len(cases) == len(data["checks"]) == len(limits) == len(data["field"]) == 3,
        "cases",
    )
    wins = 0
    for case, row, bound, field in zip(
        cases, data["checks"], limits, data["field"], strict=True
    ):
        count = case["rooms"]
        key = case["case"]
        require(
            key == row["case"] == field["case"]
            and case["building"] == row["building"] == bound["building"],
            "case identity",
        )
        require(
            row["identical_choices"]
            and row["solver"]["search_complete"]
            and row["solver"]["failed"] == 0
            and row["setup_commit"] == data["source"]["commit"]
            and row["exit_code"] == 0,
            "direct design",
        )
        require(
            row["tag_count"] == {"M-001": count * 2, "M-501": count * 2}
            and row["checks"] == 3 * (3 + 12 * count),
            "tag and trial counts",
        )
        hashes = row["sha256"]
        d = row["delivery"]
        require(
            d["completed"]
            and not d["checks_failed"]
            and not d["review"]
            and not d["warnings"]
            and d["service"] == "pass"
            and not d["field_verified"],
            "reopened issue",
        )
        require(
            hashes["Model"] == case["input"]
            and hashes["Brief"] == study["frozen"]["brief"]
            and hashes["Revit"] == d["model"]
            and row["plan_sha256"] == hashes["Proposal"]
            and set(d["dwgs"]) == {hashes["M-001"], hashes["M-501"]},
            "model links",
        )
        require(
            len(row["visual"]) == 3
            and all(v["accepted"] and v["note"].strip() for v in row["visual"].values())
            and {v["sha256"] for v in row["visual"].values()}
            == {d["report"], *d["plots"]},
            "post-blind inspection",
        )
        require(
            field["status"] == "review"
            and field["stations"] == count * 12
            and field["pending"] > 0,
            "field evidence",
        )
        pair = [t for t in study["submissions"] if t["case"] == key]
        for old, grade in zip(pair, bound["achieved"], strict=True):
            require(
                old["quality"] == grade
                and math.isclose(grade, row["solver"]["quality"], abs_tol=1e-7)
                and grade <= bound["circular_ceiling"] <= bound["ceiling"] + 1e-8,
                "objective",
            )
            require(
                old["opening_count"] == field["windows"]
                and all(
                    d[k] == old["delivery"][k]
                    for k in (
                        "kwh",
                        "editable",
                        "physical_edges",
                        "pipe_edges",
                        "pages",
                    )
                ),
                "delivery consistency",
            )
            if old["arm"] == "stock":
                wins += round(bound["ceiling"], 2) > round(grade, 2)
    require(wins < 2, "ceiling finding")


def verify_clearance(data, previous, limits):
    # Compare the installed CLI rejection to the independently derived near miss.
    require(
        data["geometry_commit"] == previous["later_geometry_commit"]
        and data["source"]["commit"] != previous["source"]["commit"]
        and data["source"]["sha256"] != previous["source"]["sha256"]
        and data["clean_tests"].startswith("89 passed in ")
        and not data["source"]["release_published"]
        and not data["source"]["design_accepted"],
        "clearance build",
    )
    control = data["rejected_shortcut"]
    room = control["room"]
    [housing] = [b for b in limits if b["building"] == "1793"]
    [trial] = housing["rejected_shortcuts"]
    require(
        control["rejected"] is True
        and control["output_absent"] is True
        and room == trial["key"]
        and control["tried_depth_m"] == trial["depth_m"]
        and control["clearance_mm"] == trial["mm"] < control["required_mm"] == 510
        and min(housing["min_wall_clearances_mm"][room]) >= control["required_mm"],
        "continuous clearance",
    )


def verify_bundle(archive, data, study):
    require(sha(archive) == data["archive_check"]["sha256"], "local archive digest")
    with zipfile.ZipFile(archive) as bundle:
        require(bundle.testzip() is None, "archive CRC")
        require(json.loads(bundle.read("evidence.json")) == study, "blind record")
        # The first archive predates its separate blank-template readback.
        omitted = {"archive_check"}
        if "later_geometry_commit" in data:
            omitted.add("field")
        require(
            json.loads(bundle.read("recheck.json"))
            == {k: v for k, v in data.items() if k not in omitted},
            "embedded installation record",
        )
        if "rejected_shortcut" in data:
            control = data["rejected_shortcut"]
            plan = json.loads(bundle.read("case-3/bsa/plan.json"))
            trial = {
                k: plan[k]
                for k in (
                    "building",
                    "input_sha256",
                    "construction_approved",
                    "choices",
                )
            }
            [unit] = [c for c in trial["choices"] if c["key"] == control["room"]]
            require(
                round(unit["depth_m"] - 0.005, 6) == control["tried_depth_m"], "step"
            )
            unit["depth_m"] = control["tried_depth_m"]
            # Match the original Windows proposal file byte for byte.
            payload = json.dumps(trial, indent=2).replace("\n", "\r\n").encode()
            require(
                hashlib.sha256(payload).hexdigest() == control["proposal_sha256"],
                "rejected proposal",
            )

        def check(name, digest):
            require(hashlib.sha256(bundle.read(name)).hexdigest() == digest, name)

        for row in data["checks"]:
            name = row["case"]
            check(name + "/inputs/building.json", row["sha256"]["Model"])
            check(name + "/inputs/brief.json", row["sha256"]["Brief"])
            choices = []
            items = [s for s in study["submissions"] if s["case"] == name]
            for rec in [row, *items]:
                base = name + "/" + rec.get("arm", "post") + "/"
                results = rec["delivery"]
                choices.append(json.loads(bundle.read(base + "plan.json"))["choices"])
                check(base + "plan.json", rec["plan_sha256"])
                check(base + "Air.rvt", results["model"])
                check(base + "Performance.pdf", results["report"])
                for i, s in enumerate(["M-001", "M-501"]):
                    check(base + s + "/Drawing.dwg", results["dwgs"][i])
                    check(base + s + "/Drawing.pdf", results["plots"][i])
                for file, k, field in [
                    ("Coordination/Coordination.bcf", "BCF", "bcf_sha256"),
                    ("field-template.json", "Traverse", "field_template"),
                    ("services.json", "Services", "services_sha256"),
                    ("energy/annual.json", "Annual", "annual_sha256"),
                ]:
                    check(base + file, rec[field] if field in rec else row["sha256"][k])
            require(choices[0] == choices[1] == choices[2], "unchanged decisions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--setup", type=Path, help="Matching Setup.cmd source ZIP")
    args = parser.parse_args()
    previous = read(HERE / "follow-up.json")
    current = read(HERE / "candidate-check.json")
    study = read(HERE / "evidence.json")
    limits = read(HERE / "ceiling.json")
    verify(previous, study, limits)
    verify(current, study, limits)
    verify_clearance(current, previous, limits)
    proof = current
    if args.archive and sha(args.archive) == previous["archive_check"]["sha256"]:
        proof = previous
    if args.setup:
        require(sha(args.setup) == proof["source"]["sha256"], "matching source ZIP")
    if args.archive:
        verify_bundle(args.archive, proof, study)
    print(
        json.dumps(
            dict(
                reopened_followups=3,
                setup_commit=proof["source"]["commit"],
                setup_checked=bool(args.setup),
                archive_checked=bool(args.archive),
                field_verified=False,
                original_gate=study["gate"],
            )
        )
    )
