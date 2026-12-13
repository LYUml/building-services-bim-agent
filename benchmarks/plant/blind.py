"""Paired design-only processes. Anonymous review and common native compilation follow."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import argparse
import hashlib
import json
import secrets
import shutil
import subprocess
import runpy
from judge import read, review

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROMPT = HERE / "task.txt"
BRIEF = HERE / "brief.json"


def store(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("x", encoding="utf8") as fp:
        json.dump(data, fp, indent=2, allow_nan=False)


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


def sample(a):
    if a.study in (
        "roomair",
        "split-system",
        "platform",
        "exposure",
        "operating",
        "low-speed",
    ):
        import sys

        sys.path.insert(0, str(HERE))
        if a.study == "low-speed":
            from low_cases import draw, source
        elif a.study == "operating":
            from operating_cases import draw, source
        elif a.study == "exposure":
            from exposure_cases import draw, source
        elif a.study == "platform":
            from platform_cases import draw, source
        elif a.study == "split-system":
            from source_cases import draw, source
        else:
            from sample import draw, source

        CHECKSUM = source.MD5

        def inputs():
            for m in draw(a.archive, a.revision):
                info = dict(site=m["site"], rooms=len(m["zones"]))
                if a.study in ("exposure", "operating", "low-speed"):
                    info.update(use=m["use"], levels=len(m["retrofit_levels"]))
                    if set(m["scope_ids"]) != {z["id"] for z in m["zones"]} or set(
                        m["retrofit_levels"]
                    ) != {z["floor"] for z in m["zones"]}:
                        raise ValueError("Survey changed the frozen scope")
                yield m, info
    else:
        from source import draw, CHECKSUM

        def inputs():
            return draw(a.archive, a.out, a.revision)

    frozen(a.revision)
    a.out.mkdir(parents=True, exist_ok=False)
    rec = dict(
        study=a.study,
        revision=a.revision,
        archive=CHECKSUM,
        task=digest(PROMPT),
        brief=digest(BRIEF),
        cases=[],
    )
    for i, (m, info) in enumerate(inputs(), 1):
        case = "case-" + str(i)
        target = a.out / case / "inputs"
        path = target / "building.json"
        store(path, m)
        shutil.copyfile(BRIEF, target / "brief.json")
        rec["cases"].append(
            dict(case=case, building=m["building"], input=digest(path), **info)
        )
        print(
            "Locked",
            case,
            m.get("use", "residential"),
            len(info.get("rejected", [])),
            flush=True,
        )
    store(a.out / "frozen.json", rec)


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
                masked=True,
                source=None,
                inventory=None,
                work=target,
                phase="plant",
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
    rec = read(a.out / "frozen.json")
    if (
        rec["revision"] != a.revision
        or digest(BRIEF) != rec["brief"]
        or digest(PROMPT) != rec["task"]
    ):
        raise ValueError("Revision mismatch")
    table = []
    for c in rec["cases"]:
        dest = a.out / c["case"]
        m = dest / "inputs/building.json"
        b = dest / "inputs/brief.json"
        if [digest(m), digest(b)] != [c["input"], rec["brief"]]:
            raise ValueError("Changed inputs")
        for slot in ["A", "B"]:
            p = dest / (slot + "-plan.json")
            info = read(dest / (slot + "-submission.json"))
            try:
                if not info["inputs_unchanged"] or digest(p) != info["plan_sha256"]:
                    raise ValueError("Missing or changed submission")
                result = review(read(m), read(b), read(p), [digest(m), digest(b)])
            except Exception as exc:
                result = review(read(m), read(b), {}, [digest(m), digest(b)])
                result["error"] = str(exc)[:120]
            row = dict(case=c["case"], slot=slot, **info, **result)
            store(dest / (slot + "-review.json"), result)
            table.append(row)
            print(
                row["case"],
                slot,
                result["passed"],
                result["checks"],
                result["failures"],
            )
    store(a.out / "anonymous.json", table)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["sample", "work", "grade"])
    p.add_argument("revision")
    p.add_argument(
        "--study",
        choices=[
            "plant",
            "roomair",
            "split-system",
            "platform",
            "exposure",
            "operating",
            "low-speed",
        ],
        default="plant",
    )
    for flag in ("out", "archive", "bsa", "stock", "codex"):
        p.add_argument("--" + flag, type=Path, required=flag == "out")
    a = p.parse_args()
    if a.study in (
        "roomair",
        "split-system",
        "platform",
        "exposure",
        "operating",
        "low-speed",
    ):
        HERE = HERE.parent / a.study
        PROMPT = HERE / "task.txt"
        BRIEF = HERE / "brief.json"
        review = runpy.run_path(str(HERE / "judge.py"))["review"]
    a.out = a.out.resolve()
    if a.out.is_relative_to(ROOT):
        raise ValueError("External study directory required")
    dict(sample=sample, work=work, grade=grade)[a.action](a)
