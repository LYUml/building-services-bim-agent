"""Recompute the published candidate decision and optionally replay every original native readback."""

from __future__ import annotations
import json
import argparse
import hashlib
import math
import statistics
from pathlib import Path
from collections import Counter

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def require(ok, what):
    if not ok:
        raise ValueError("Split evidence mismatch " + what)


def quality(row, operating=False):
    if not row["passed"]:
        return 0.0
    scores = []
    for z in row["rooms"]:
        require(
            0 <= z["clean"] <= 1
            and 0 <= z["filtered"] <= 1
            and z["length_m"] > 0
            and z["far_m"] > 0,
            "reach",
        )
        if operating:
            require(
                0 <= z["low"] <= 1
                and len(z["low_trials"]) == 3
                and min(z["low_trials"]) == z["low"]
                and z["terminal"] in ("TMRA", "TMS20"),
                "operating states",
            )
        pts = (
            15 * z["clean"]
            + (20 * z["filtered"] + 15 * z["low"] if operating else 35 * z["filtered"])
            + 15 * min(1, z["loaded_t50_m"] / z["far_m"])
            + 15 * max(0, 1 - z["length_m"] / 10)
        )
        require(abs(pts - z["score"]) < 0.0001, "room score")
        scores.append(pts)
    score = statistics.mean(scores) + min(20, max(0, 55 - row["worst_dba"]))
    require(abs(row["quality"] - score) < 0.0001, "building score")
    return score


def gate(data):
    frozen = data["frozen"]
    cases = frozen["cases"]
    network = frozen["study"] == "low-speed"
    operating = frozen["study"] == "operating" or network
    simultaneous = frozen["study"] == "exposure" or operating
    if network:
        require(
            [(c["use"], c["levels"]) for c in cases]
            == [("office", 1), ("community", 1), ("housing", 4)]
            and len({c["building"] for c in cases})
            == len({c["case"] for c in cases})
            == 3,
            "low fan scope",
        )
    elif operating:
        require(
            [(c["use"], c["levels"]) for c in cases]
            == [("single", 1), ("mixed", 4), ("stack", 4)]
            and len({c["building"] for c in cases}) == 3
            and len({c["case"] for c in cases}) == 3,
            "operating scope",
        )
    elif simultaneous:
        require(
            [(c["use"], c["levels"]) for c in cases]
            == [("commercial", 1), ("mixed", 3), ("housing", 3)]
            and len({c["building"] for c in cases}) == 3
            and len({c["case"] for c in cases}) == 3,
            "exposure scope",
        )
    rows = data["submissions"]
    setup = data["setup"]
    installed = bool(
        setup.get("exit_code") == 0
        and setup["revit_exit_codes"]
        and not any(setup["revit_exit_codes"])
        and setup["empty_roaming_and_local_profiles"]
        and not any(setup["prior_tools_on_path"].values())
        and setup["archive_sha256"] == data["candidate"]["sha256"]
        and setup["plots"]
        and len(setup["plots"]) == setup["sheets"]
        and all(x["accepted"] for x in setup["plots"])
    )
    require(
        data["candidate"]["commit"] == frozen["revision"]
        and len(cases) == len({e["site"] for e in cases}) == 3
        and len(rows) == 6,
        "frozen count",
    )
    require(
        len({r["model"] for r in rows}) == 1
        and data["tools"]["stock"][:-1] == data["tools"]["bsa"][:-1]
        and not data["tools"]["stock"][-1]
        and data["tools"]["bsa"][-1],
        "isolated runtime",
    )
    plots = Counter()
    valid = []
    comparable = []
    all_scores = []
    passed = []
    for c in cases:
        pair = [r for r in rows if r["case"] == c["case"]]
        require(
            len(pair) == 2
            and {r["slot"] for r in pair} == {"A", "B"}
            and {r["arm"] for r in pair} == {"bsa", "stock"},
            "pair",
        )
        n = c["rooms"]
        levels = c["levels"] if simultaneous else 1
        expected = 3 + 11 * n
        if simultaneous:
            expected = 9 * levels + 39 * n + 2
        elif frozen["study"] == "platform":
            expected = 3 * (3 + 12 * n)
        case = {}
        for r in pair:
            require(
                r["input_sha256"] == c["input"] and r["building"] == c["building"],
                "input",
            )
            if r["passed"]:
                checks = expected
                if operating:
                    checks += 6 * n + 6 * sum(
                        z["terminal"] == "TMS20" for z in r["rooms"]
                    )
                    checks += r["windows"] * (1 + n)
                if network:
                    checks += 8 * n
                    for z in r["rooms"]:
                        clean, loaded = (
                            z["low_fan"][key] for key in ("clean", "loaded")
                        )
                        require(
                            0 < loaded["lps"] < clean["lps"] < z["lps"]
                            and 0 < clean["fan_pa"] < loaded["fan_pa"]
                            and len(loaded["trials"]) == len(clean["trials"]) == 3
                            and z["low"]
                            == min(z["rated_low"], *clean["trials"], *loaded["trials"]),
                            "low network results",
                        )
                require(
                    len(r["rooms"]) == n
                    and r["checks"] == checks
                    and not r["failures"]
                    and r["inputs_unchanged"],
                    "technical checks",
                )
            x = r["delivery"]
            if x["completed"]:
                if network:
                    require(
                        0
                        <= x["wind"]["component_hours"]
                        <= x["wind"]["opposing_hours"]
                        <= x["wind"]["operating_hours"]
                        <= 8760 * n,
                        "modelled exposure",
                    )
                if operating:
                    require(
                        r["windows"] == r["window_count"]
                        and r["sample_peak_dba"] <= r["worst_dba"] + 1e-6
                        and all(
                            [v["low"] for v in z["offsets"]] == z["low_trials"]
                            for z in r["rooms"]
                        ),
                        "native window and tap checks",
                    )
                require(
                    x["editable"] == n * 10
                    and x["physical_edges"] == 4 * n
                    and x["pipe_edges"] == 6 * n
                    and len(x["plots"]) == len(x["dwgs"]) == 2 * levels
                    and not x["field_verified"],
                    "installation",
                )
                plots.update([x["report"], *x["plots"]])
                require(
                    len(r["visual"]) == 2 * levels + 1
                    and all(
                        data["visual"][k]["accepted"] == v
                        for k, v in r["visual"].items()
                    ),
                    "visual ratings",
                )
                require(
                    math.isclose(x["kwh"]["base"], r["energy_kwh"], abs_tol=0.001),
                    "annual",
                )
                require(
                    len(r["rooms"]) == n
                    and (
                        x["review"]
                        or x["checks_failed"]
                        or all(
                            w["comfort"] == "pass" and w["unmet_h"] <= 120
                            for w in r["rooms"]
                        )
                    ),
                    "primary criteria",
                )
            accepted = bool(
                r["passed"]
                and x["completed"]
                and not x["review"]
                and not x["checks_failed"]
                and all(r["visual"].values())
            )
            require(accepted == r["limited_pass"], "issue decision")
            if r["arm"] == "bsa":
                passed.append(accepted and r["exit_code"] == 0)
            case[r["arm"]] = quality(r, operating=operating)
        delta = case["bsa"] - case["stock"]
        if all(r["passed"] for r in pair) and (
            not simultaneous
            or all(r["limited_pass"] and r["exit_code"] == 0 for r in pair)
        ):
            valid.append(delta)
            comparable.append(case)
        all_scores.append(case)
    require(
        plots == Counter(v["sha256"] for v in data["visual"].values())
        and all(v["note"].strip() for v in data["visual"].values()),
        "visual records",
    )
    means = {a: statistics.mean(q[a] for q in all_scores) for a in ("bsa", "stock")}
    wins = sum(
        round(q["bsa"], 2) > round(q["stock"], 2)
        for q in (comparable if simultaneous else all_scores)
    )
    ready = (
        installed
        and all(passed)
        and wins >= 2
        and len(valid) >= 2
        and sum(valid) > 0
        and means["bsa"] > means["stock"]
    )
    return dict(
        setup=installed,
        passed=sum(passed),
        wins=wins,
        valid_pairs=len(valid),
        mean={k: round(v, 6) for k, v in means.items()},
        ready=ready,
    )


def replay(data, paired):
    import runpy

    judge = runpy.run_path(
        str(
            (
                HERE.parent / data["frozen"]["study"]
                if data["frozen"]["study"]
                in ("platform", "exposure", "operating", "low-speed")
                else HERE
            )
            / "judge.py"
        )
    )["review"]
    verify = runpy.run_path(str(HERE / "verify.py"))["verify"]
    require(read(paired / "frozen.json") == data["frozen"], "trial lock")
    for r in data["submissions"]:
        case = paired / r["case"]
        src = case / "inputs"
        submitted = case / (r["slot"] + "-plan.json")
        if r["plan_sha256"] is None:
            require(not r["passed"] and not r["delivery"]["completed"], "missing plan")
            continue
        require(sha(submitted) == r["plan_sha256"], "proposal hash")
        hashes = [sha(src / f) for f in ("building.json", "brief.json")]
        require(
            hashes == [r["input_sha256"], data["frozen"]["brief"]], "building and brief"
        )
        if not r["delivery"]["completed"]:
            continue
        folder = case / (r["slot"] + "-issue")
        require(
            sha(folder / "plan.json") == sha(submitted)
            and sha(folder / "energy/annual.json") == r["annual_sha256"]
            and sha(folder / "services.json") == r["services_sha256"],
            "delivered source",
        )
        m, b = read(src / "building.json"), read(src / "brief.json")
        grade = judge(m, b, read(submitted), hashes)
        require(
            r["passed"] == grade["passed"]
            and math.isclose(grade["quality"], r["quality"], abs_tol=0.00001),
            "anonymous grade",
        )
        result = verify(folder, m, b, grade)
        require(
            dict(case=r["case"], slot=r["slot"], completed=True, **result)
            == r["delivery"],
            "readback",
        )
        print("Replayed", r["case"], r["slot"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--paired", type=Path)
    p.add_argument("--evidence", type=Path, default=HERE / "evidence.json")
    args = p.parse_args()
    data = read(args.evidence)
    check = gate(data)
    require(check == data["gate"], "qualification")
    if args.paired:
        replay(data, args.paired)
    print(json.dumps(check))
