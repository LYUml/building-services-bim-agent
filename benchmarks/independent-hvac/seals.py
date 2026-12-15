"""Bind both blind rounds to the same raw building, task, sealed change and operator records."""

import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil
import stat

from parity import read, require, sha

CASES = ("case-1", "case-2", "case-3")
SLOTS = ("A", "B")
ROUNDS = ("initial", "revision")
PARTIES = ("control", "augmented")
GATES = (
    "independence",
    "scope",
    "loads",
    "airflow",
    "selection",
    "distribution",
    "clearance",
    "sound",
    "comfort",
    "annual",
    "outdoor",
    "refrigerant",
    "condensate",
    "native",
    "drawings",
    "report",
)


def encode(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def commit(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(encode(value) + b"\n")
    return sha(path)


def local(path, root):
    meta = path.lstat()
    require(
        not stat.S_ISLNK(meta.st_mode)
        and not getattr(meta, "st_file_attributes", 0)
        & stat.FILE_ATTRIBUTE_REPARSE_POINT
        and path.resolve(strict=True).is_relative_to(root.resolve(strict=True)),
        "Links and paths outside the trial are not accepted",
    )
    if stat.S_ISDIR(meta.st_mode):
        return False
    require(
        stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1,
        "Only private regular files are accepted",
    )
    return True


def index(root):
    """Include hidden files, refuse aliases and avoid following directory links."""
    result = {}
    seen = set()

    def visit(folder):
        require(not local(folder, root), "Expected a directory")
        for path in sorted(folder.iterdir()):
            name = path.relative_to(root).as_posix()
            require(
                name.casefold() not in seen
                and ":" not in name
                and "\\" not in name
                and not path.name.endswith((" ", ".")),
                "Ambiguous name",
            )
            seen.add(name.casefold())
            if local(path, root):
                result[name] = sha(path)
            else:
                visit(path)

    visit(root)
    return result


def snapshot(source, target):
    before = index(source)
    target.mkdir(parents=True, exist_ok=False)
    for name in before:
        src = source / name
        require(local(src, source), "File replaced")
        dst = target / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        with src.open("rb") as inp, dst.open("xb") as result:
            shutil.copyfileobj(inp, result, 1024 * 1024)
    require(index(target) == before == index(source), "Files changed while recording")
    return before


def lock_contract(target, candidate, criteria, brief, change, resources):
    """Record the actual bytes before selecting sites. Keep the change in the private area."""
    require(not target.exists(), "New study required")
    if (criteria / "run.json").is_file():
        config = read(criteria / "run.json")
        if "codex" in config or "cli_bundle" in config:
            from cli_bundle import inventory

            inventory(config)
    require(
        re.fullmatch("[0-9a-f]{40}", candidate["commit"])
        and re.fullmatch("[0-9a-f]{64}", candidate["archive"])
        and candidate["verified_files"] > 0,
        "Verified candidate required",
    )
    require(
        candidate["comparison"]["control_imports_bsa"] is False,
        "Missing independent control",
    )
    sources = dict(brief=brief, change=change)
    require(
        all(p.is_file() and p.stat().st_size for p in sources.values()),
        "Both work orders required",
    )
    require(sha(brief) != sha(change), "Distinct change required")
    target.mkdir(parents=True)
    private = target / "private"
    refs = snapshot(resources, private / "references")
    rules = snapshot(criteria, private / "rules")
    require(refs and rules, "Freeze resources and review rules")
    require(
        ("site-history.json" in rules) == ("next_pilots.py" in rules),
        "Freeze both the fresh-site sampler and the site history",
    )
    for name in (
        "visual_review.py",
        "cli_bundle.py",
        "contest.py",
        "host_request.py",
        "isolation.py",
        "transport.py",
        "seals.py",
    ):
        policy = Path(__file__).with_name(name)
        if name not in rules:
            target_policy = private / "rules" / name
            shutil.copyfile(policy, target_policy)
            rules[name] = sha(target_policy)
        require(
            rules[name] == sha(policy),
            "Use the current reviewer and station software " + name,
        )
    for name, p in sources.items():
        shutil.copyfile(p, private / (name + ".md"))
    salt = secrets.token_hex(32)
    commit(private / "salt.json", salt)
    return commit(
        target / "freeze.json",
        dict(
            schema="independent-hvac/2",
            candidate=candidate,
            rules=rules,
            references=refs,
            brief=sha(private / "brief.md"),
            sealed_change=digest([salt, sha(private / "change.md")]),
        ),
    )


def frozen(root, anchor):
    f = root / "freeze.json"
    require(sha(f) == anchor, "Freeze digest changed")
    manifest = read(f)
    private = root / "private"
    require(
        index(private / "rules") == manifest["rules"]
        and index(private / "references") == manifest["references"],
        "Frozen tests or reference files changed",
    )
    require(
        sha(private / "brief.md") == manifest["brief"]
        and digest([read(private / "salt.json"), sha(private / "change.md")])
        == manifest["sealed_change"],
        "Task or hidden change changed",
    )
    return manifest


def draw(root, anchor, models):
    lock = frozen(root, anchor)
    require(set(models) == set(CASES), "Three cases required")
    require(
        all(
            p.suffix.lower() == ".ifc" and p.is_file() and p.stat().st_size
            for p in models.values()
        ),
        "Raw IFC required",
    )
    require(len({sha(m) for m in models.values()}) == 3, "Duplicate input")
    sampled = {}
    if "next_pilots.py" in lock["rules"]:
        from next_pilots import receipts

        sampled["sample"] = receipts(root, anchor, models)
    private = root / "private"
    token = secrets.token_hex(32)
    labels = {
        case: dict(zip(SLOTS, secrets.choice([PARTIES, PARTIES[::-1]])))
        for case in CASES
    }
    key = dict(labels=labels, nonce=token)
    commit(private / "mapping.json", key)
    inputs = {}
    for case, p in models.items():
        path = private / case / "model.ifc"
        path.parent.mkdir()
        shutil.copyfile(p, path)
        require(sha(path) == sha(p), "Model changed at allocation")
        inputs[case] = sha(p)
    if sampled:
        verification = read(root / "identities.json")["cases"]
        require(
            inputs == {k: v["sha256"] for k, v in verification.items()},
            "Transfer changed at allocation",
        )
    return commit(
        root / "draw.json",
        dict(freeze=anchor, models=inputs, commitment=digest(key), **sampled),
    )


def check(root, draw_hash):
    require(sha(root / "draw.json") == draw_hash, "Draw digest changed")
    info = read(root / "draw.json")
    lock = frozen(root, info["freeze"])
    if "next_pilots.py" in lock["rules"]:
        require(
            info.get("sample")
            == dict(
                sites=sha(root / "sites.json"), identities=sha(root / "identities.json")
            ),
            "Changed sample evidence",
        )
    for case, identity in info["models"].items():
        require(
            sha(root / "private" / case / "model.ifc") == identity,
            "Architecture changed",
        )
    require(
        digest(read(root / "private/mapping.json")) == info["commitment"],
        "Allocation changed",
    )
    return info


def entries():
    return [(case, slot) for case in CASES for slot in SLOTS]


def station(root, phase, case, slot):
    require(phase in ROUNDS and (case, slot) in entries(), "Unknown slot")
    return root / "stations" / phase / case / slot


def common(root, phase, case):
    manifest = read(root / "freeze.json")
    expected = {
        "model.ifc": read(root / "draw.json")["models"][case],
        "brief.md": manifest["brief"],
    }
    expected.update({"references/" + k: v for k, v in manifest["references"].items()})
    if phase == "revision":
        expected["change.md"] = sha(root / "private/change.md")
    return expected


def start(root, draw_hash, phase, first=None):
    check(root, draw_hash)
    require(phase in ROUNDS, "Unknown round")
    if phase == "revision":
        verify_round(root, draw_hash, "initial", first)
    else:
        require(first is None, "Unexpected prior issue")
    require(not (root / "stations" / phase).exists(), "Round already opened")
    registered = {}
    for case, slot in entries():
        work = station(root, phase, case, slot)
        desk = work / "input"
        desk.mkdir(parents=True)
        shutil.copyfile(root / "private" / case / "model.ifc", desk / "model.ifc")
        shutil.copyfile(root / "private/brief.md", desk / "brief.md")
        snapshot(root / "private/references", desk / "references")
        if phase == "revision":
            shutil.copyfile(root / "private/change.md", desk / "change.md")
            snapshot(
                root / "locked/initial" / case / slot / "submission", work / "previous"
            )
        require(index(desk) == common(root, phase, case), "Input mismatch")
        (work / "submission").mkdir()
        registered[case + slot] = digest(index(desk))
    return commit(
        root / (phase + "-start.json"),
        dict(draw=draw_hash, prior=first, inputs=registered),
    )


def finish(root, draw_hash, phase, start_hash):
    check(root, draw_hash)
    require(
        phase in ROUNDS and sha(root / (phase + "-start.json")) == start_hash,
        "Round start changed",
    )
    opened = read(root / (phase + "-start.json"))
    require(opened["draw"] == draw_hash, "Round belongs to another draw")
    first = opened["prior"]
    if phase == "revision":
        verify_round(root, draw_hash, "initial", first)
    require(not (root / "locked" / phase).exists(), "Round already recorded")
    record = {}
    for case, slot in entries():
        work = station(root, phase, case, slot)
        # A missing submission is retained as a failed attempt, never replaced.
        supplied = index(work / "input") == common(root, phase, case)
        previous_ok = phase == "initial" or index(work / "previous") == index(
            root / "locked/initial" / case / slot / "submission"
        )
        files = index(work / "submission")
        logdir = root / "operator" / phase / case / slot
        require(logdir.is_dir(), "Missing operator record")
        logs = index(logdir)
        require(
            any((logdir / path).stat().st_size for path in logs),
            "Preserve the timed attempt and its failure record",
        )
        record[case + slot] = dict(
            files=files,
            operator=logs,
            inputs_unchanged=supplied,
            previous_unchanged=previous_ok,
        )
    for case, slot in entries():
        archive = root / "locked" / phase / case / slot
        row = record[case + slot]
        require(
            snapshot(
                station(root, phase, case, slot) / "submission", archive / "submission"
            )
            == row["files"]
            and snapshot(root / "operator" / phase / case / slot, archive / "operator")
            == row["operator"],
            "Submission changed during lock",
        )
    return commit(
        root / (phase + ".json"),
        dict(
            draw=draw_hash, phase=phase, start=start_hash, prior=first, attempts=record
        ),
    )


def verify_round(root, draw_hash, phase, anchor):
    require(
        phase in ROUNDS and anchor and sha(root / (phase + ".json")) == anchor,
        "Missing or changed round seal",
    )
    state = read(root / (phase + ".json"))
    require(
        state["draw"] == draw_hash
        and state["phase"] == phase
        and sha(root / (phase + "-start.json")) == state["start"],
        "Changed round identity",
    )
    if phase == "revision":
        verify_round(root, draw_hash, "initial", state["prior"])
    for case, slot in entries():
        d = root / "locked" / phase / case / slot
        entry = state["attempts"][case + slot]
        require(
            index(d / "submission") == entry["files"]
            and index(d / "operator") == entry["operator"],
            "Sealed work or logs changed",
        )
    return state


def validate_verdict(key, attempt, source, rows):
    require("verdict.json" in rows, "Missing anonymised verdict")
    verdict = read(source / "verdict.json")
    require(
        isinstance(verdict, dict)
        and verdict.get("entry") == "/".join(key)
        and verdict.get("attempt_sha256") == digest(attempt),
        "Verdict must identify the sealed attempt",
    )
    gates = verdict.get("gates")
    expected = set(GATES)
    if key[0] == "revision":
        expected.add("change")
    require(
        isinstance(gates, dict) and set(gates) == expected, "Report every review gate"
    )
    for row in gates.values():
        require(
            isinstance(row, dict)
            and row.get("status") in ("pass", "fail", "pending")
            and isinstance(row.get("finding"), str)
            and row["finding"].strip()
            and isinstance(row.get("evidence"), list)
            and row["evidence"]
            and all(
                isinstance(p, str)
                and p != "verdict.json"
                and p in rows
                and (source / p).stat().st_size
                for p in row["evidence"]
            ),
            "Missing finding or review evidence",
        )
    if not attempt["inputs_unchanged"] or not attempt["previous_unchanged"]:
        require(gates["independence"]["status"] == "fail", "Input mutation must fail")
    for suffix, gate in ((".rvt", "native"), (".dwg", "drawings"), (".pdf", "report")):
        if not any(
            p.lower().endswith(suffix) and h != hashlib.sha256(b"").hexdigest()
            for p, h in attempt["files"].items()
        ):
            require(gates[gate]["status"] == "fail", "Missing deliverable must fail")
    return verdict


def lock_review(root, draw_hash, last, reviews, *, visual=None):
    from quality import evaluate

    check(root, draw_hash)
    revision = verify_round(root, draw_hash, "revision", last)
    receipts = None
    if "visual_review.py" in read(root / "freeze.json")["rules"]:
        import visual_review

        receipts = visual_review.verify(root, draw_hash, last, visual)
    states = dict(revision=revision, initial=read(root / "initial.json"))
    require(
        set(reviews)
        == {(phase, case, slot) for phase in ROUNDS for case, slot in entries()},
        "Review every attempt before revealing labels",
    )
    files, observations = {}, {}
    for key, source in sorted(reviews.items()):
        rows = index(source)
        phase, case, slot = key
        attempt = states[phase]["attempts"][case + slot]
        verdict = validate_verdict(key, attempt, source, rows)
        if receipts is not None:
            visual_review.gate(receipts["/".join(key)], attempt, verdict)
        submission = root.joinpath("locked", *key, "submission")
        if all(row["status"] == "pass" for row in verdict["gates"].values()):
            basis = read(source / "basis.json")
            originals = common(root, phase, case)
            require(
                basis["input_sha256"] == digest(originals)
                and any(
                    p.lower().endswith(".epw") and h == basis["climate_sha256"]
                    for p, h in originals.items()
                ),
                "Review inputs or weather differ from the frozen issue",
            )
        observations["/".join(key)] = evaluate(submission, source, verdict, attempt)
        files["/".join(key)] = rows
    for key, source in sorted(reviews.items()):
        require(
            snapshot(source, root.joinpath("reviews", *key)) == files["/".join(key)],
            "Review changed during lock",
        )
    return commit(
        root / "reviews.json",
        dict(
            draw=draw_hash,
            last=last,
            files=files,
            observations=observations,
            **(dict(visual=visual) if receipts is not None else {}),
        ),
    )


def reveal(root, draw_hash, review):
    check(root, draw_hash)
    require(sha(root / "reviews.json") == review, "Changed review seal")
    verdicts = read(root / "reviews.json")
    require(verdicts["draw"] == draw_hash, "Review belongs to another trial")
    verify_round(root, draw_hash, "revision", verdicts["last"])
    if "visual_review.py" in read(root / "freeze.json")["rules"]:
        import visual_review

        visual_review.verify(root, draw_hash, verdicts["last"], verdicts.get("visual"))
    for name, rows in verdicts["files"].items():
        require(index(root / "reviews" / name) == rows, "Anonymous verdicts changed")
    return read(root / "private/mapping.json")["labels"]
