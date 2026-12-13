"""Freeze-gated paired study. Operator executes no solver-generated code or instructions."""

from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from itertools import groupby
import argparse
import hashlib
import json
import math
import runpy
import secrets
import shutil
import subprocess

from judge import review, read, OUT
from source import hashed, development, records, normalize, store
import shapely as sh

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BRIEF = HERE / "brief.json"
PROMPT = HERE / "task.txt"
STRATA = ((2, 3), (4, 5), (6, 8))


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def frozen(revision):
    if (
        len(revision) != 40
        or git("rev-parse", "HEAD") != revision
        or git("status", "--porcelain", "--untracked-files=no")
    ):
        raise ValueError("Use the exact clean frozen source revision")


def eligible(rows, brief):
    groups = defaultdict(list)
    ids = set()
    for r in rows:
        if r["entity_type"] != "area":
            continue
        key = r["floor_id"], r["area_id"]
        if key in ids:
            return None
        ids.add(key)
        if (
            r["unit_usage"] == "RESIDENTIAL"
            and r["unit_id"]
            and r["entity_subtype"] not in OUT
        ):
            groups[(r["floor_id"], r["unit_id"])].append(r["entity_subtype"])
    if (
        not 2 <= len(groups) <= 8
        or len({k[0] for k in groups}) < 2
        or len({k[1] for k in groups}) != len(groups)
    ):
        return None
    for kinds in groups.values():
        if not set(kinds).intersection(brief["supply_m3h"]) or not set(
            kinds
        ).intersection(brief["extract_m3h"]):
            return None
    return next(
        (i for i, (lo, hi) in enumerate(STRATA) if lo <= len(groups) <= hi), None
    )


def valid(model):
    keys = set()
    for e in model["elements"]:
        if (
            e["id"] in keys
            or not math.isfinite(e["z"])
            or not math.isfinite(e["h"])
            or e["h"] <= 0
        ):
            return False
        keys.add(e["id"])
        p = sh.from_wkt(e["wkt"])
        if (
            p.is_empty
            or not p.is_valid
            or p.geom_type not in ("Polygon", "MultiPolygon")
            or p.area < 0.00001
        ):
            return False
    return True


def sample(a):
    frozen(a.revision)
    a.out.mkdir(parents=True, exist_ok=False)
    brief = read(BRIEF)
    pools = defaultdict(list)
    visited = set()
    for site, stream in groupby(records(a.archive), lambda r: r["site_id"]):
        if development(site) or site == "210":  # first row used for schema inspection
            continue
        if site in visited:
            raise ValueError("Noncontiguous site")
        visited.add(site)
        grouped = defaultdict(list)
        for r in stream:
            grouped[r["building_id"]].append(r)
        for bid, rows in grouped.items():
            i = eligible(rows, brief)
            if i is None:
                continue
            rank = hashed(a.revision + "/" + site + "/" + bid)
            if len(pools[i]) == 24 and pools[i][-1][0] < rank:
                continue
            try:
                model = normalize(site, bid, rows)
                if not valid(model):
                    continue
            except (ValueError, sh.GEOSException):
                continue
            pools[i].append((rank, model))
            pools[i].sort(key=lambda t: t[0])
            pools[i] = pools[i][:24]
    selected = set()
    receipt = dict(
        revision=a.revision, task=digest(PROMPT), brief=digest(BRIEF), cases=[]
    )
    for i in range(len(STRATA)):
        rank, m = next(t for t in pools[i] if t[1]["site"] not in selected)
        selected.add(m["site"])
        case = "case-" + str(i + 1)
        file = a.out / case / "inputs" / "building.json"
        store(file, m)
        shutil.copyfile(BRIEF, file.with_name("brief.json"))
        receipt["cases"].append(
            dict(
                case=case,
                rank=rank,
                site=m["site"],
                building=m["building"],
                input=digest(file),
            )
        )
    store(a.out / "frozen.json", receipt)
    print(json.dumps(receipt))


def work(a):
    frozen(a.revision)
    manifest = read(a.out / "frozen.json")
    assert (
        manifest["revision"] == a.revision
        and manifest["task"] == digest(PROMPT)
        and manifest["brief"] == digest(BRIEF)
    )
    measure = runpy.run_path(str(HERE.parent / "floor-network/run_phase.py"))["measure"]
    # Keep the random mapping outside either working directory.
    key = {}
    for rec in manifest["cases"]:
        key[rec["case"]] = secrets.choice([["stock", "bsa"], ["bsa", "stock"]])
    with (a.out / "mapping.json").open("x") as fp:
        json.dump(key, fp)

    def pair(rec):
        case = rec["case"]
        d = a.out / case
        for slot, arm in zip(("A", "B"), key[case]):
            target = d / slot
            target.mkdir()
            for name in ("brief.json", "building.json"):
                shutil.copyfile(d / "inputs" / name, target / name)

            def unchanged():
                return (
                    digest(target / "brief.json") == manifest["brief"]
                    and digest(target / "building.json") == rec["input"]
                )

            if not unchanged():
                raise ValueError("Input mismatch")
            args = SimpleNamespace(
                arm=arm,
                source=None,
                inventory=None,
                work=target,
                phase="field",
                attempt=None,
                model="gpt-6.2-sol",
                python=a.bsa if arm == "bsa" else a.stock,
                codex=a.codex,
            )
            try:
                measure(args, prompt=PROMPT.read_text(encoding="utf8"))
            except Exception as exc:
                store(d / (slot + "-failure.json"), dict(error=str(exc)))
            answer = target / "plan.json"
            observation = dict(inputs_unchanged=unchanged(), plan_sha256=None)
            if (
                answer.is_file()
                and not answer.is_symlink()
                and answer.resolve().parent == target.resolve()
                and answer.stat().st_size < 16000000
            ):
                observation["plan_sha256"] = digest(answer)
                shutil.copyfile(answer, d / (slot + "-plan.json"))
            store(d / (slot + "-submission.json"), observation)
            print(case, slot, "submission recorded", flush=True)

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(pair, manifest["cases"]))


def grade(a):
    frozen(a.revision)
    manifest = read(a.out / "frozen.json")
    assert manifest["revision"] == a.revision
    table = []
    for rec in manifest["cases"]:
        d = a.out / rec["case"]
        if (
            digest(d / "inputs/building.json") != rec["input"]
            or digest(d / "inputs/brief.json") != manifest["brief"]
        ):
            raise ValueError("Changed brief or model")
        m = read(d / "inputs/building.json")
        b = read(d / "inputs/brief.json")
        for slot in ["A", "B"]:
            submitted = d / (slot + "-plan.json")
            info = read(d / (slot + "-submission.json"))
            try:
                if (
                    not info["inputs_unchanged"]
                    or not submitted.exists()
                    or digest(submitted) != info["plan_sha256"]
                ):
                    raise ValueError("Invalid submission")
                score = review(m, b, read(submitted))
            except Exception as exc:
                score = review(m, b, dict(units=[]))
                score.update(error=str(exc), passed=0, all_pass=False)
            store(d / (slot + "-review.json"), score)
            table.append(
                dict(
                    case=rec["case"],
                    slot=slot,
                    **info,
                    **{k: v for k, v in score.items() if k != "records"},
                )
            )
            print(
                rec["case"],
                slot,
                score["passed"],
                score["checks"],
                score["failed_by_type"],
            )
    store(a.out / "anonymous.json", table)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["sample", "work", "grade"])
    p.add_argument("revision")
    for flag in ("out", "archive", "bsa", "stock", "codex"):
        p.add_argument("--" + flag, type=Path, required=flag == "out")
    a = p.parse_args()
    a.out = a.out.resolve()
    if a.out.is_relative_to(ROOT):
        raise ValueError("External study directory required")
    dict(sample=sample, work=work, grade=grade)[a.action](a)
