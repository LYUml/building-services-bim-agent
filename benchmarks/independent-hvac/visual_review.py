"""One-way operator export of sealed plots and reports for a separate visual reviewer.

No review tool here assigns an engineering pass or repairs a submission.
"""

import argparse
from collections import Counter
from hashlib import sha256
import os
from pathlib import Path
import re
import secrets
import unicodedata

from parity import read, require, sha
import seals

DPI = 144
RENDERER = "1.26.7"
POLICY = "visual_review.py"
IDENTIFIER = re.compile(r"(?:BSA|Codex|OpenAI|[0-9a-f]{40}|[0-9a-f]{64})", re.I)
HOLD = re.compile(
    r"building[ ._-]*services[ ._-]*(?:bim[ ._-]*)?agent|"
    r"\b(?:augmented|chatgpt|stock)\b|"
    r"(?:\b[A-Z]:[\\/]|/Users/|/home/|\\\\[^\s]+\\)|"
    r"(?:[\w.+-]+@[\w-]+\.[\w.-]+)|\b(?:codex|bsa|openai)\b",
    re.I,
)


def page_data(page):
    """Render the visible page once. Never pass through metadata, attachments or filenames."""
    import pymupdf as pdf

    require(pdf.VersionBind == RENDERER, "Use the frozen review renderer")
    scale = DPI / 72
    require(
        0 < page.rect.width * page.rect.height * scale**2 <= 80_000_000,
        "Unsupported page size",
    )
    boxes = []
    label_area = 0
    remaining = []
    for x, y, u, v, word, *_ in page.get_text("words"):
        token = unicodedata.normalize("NFKC", word)
        if IDENTIFIER.fullmatch(token):
            rect = (
                pdf.Rect(x, y, u, v) * page.rotation_matrix * pdf.Matrix(scale, scale)
            )
            boxes.append(rect.irect)
            if len(token) < 40:
                label_area += rect.irect.get_area()
        else:
            remaining.append(token)
    require(not HOLD.search(" ".join(remaining)), "Possible visible identity")
    raster = page.get_pixmap(dpi=DPI, colorspace=pdf.csRGB, alpha=False, annots=True)
    require(
        label_area < 0.04 * raster.width * raster.height
        and sum(r.get_area() for r in boxes) < 0.35 * raster.width * raster.height,
        "Review mask area",
    )
    for box in boxes:
        require(
            pdf.IRect(raster.irect).contains(box)
            and raster.set_rect(box, (223, 223, 223)),
            "Identity box outside page",
        )
    return raster.tobytes("png"), dict(
        width=raster.width, height=raster.height, boxes=[list(t) for t in boxes]
    )


def render(source, folder, number):
    import pymupdf as pdf

    require(pdf.VersionBind == RENDERER, "Use the frozen review renderer")
    result = {}
    with pdf.open(source, filetype="pdf") as pages:
        require(
            pages.is_pdf and not pages.needs_pass and len(pages) > 0,
            "Unreadable document",
        )
        for p in pages:
            value, metadata = page_data(p)
            name = f"{number:03d}-{p.number + 1:04d}.png"
            with (folder / name).open("xb") as target:
                target.write(value)
            result[name] = dict(**metadata, sha256=sha256(value).hexdigest())
    return result


def export(source, attempt, folder):
    """One issue. Keep an explicit failure for every missing or unsafe source."""
    folder.mkdir(parents=True, exist_ok=False)
    records = {}
    pages = {}
    failures = 0
    files = attempt["files"]
    require(seals.index(source) == files, "Submission changed")
    order = [n for n in files if n.lower().endswith(".pdf")]
    secrets.SystemRandom().shuffle(order)
    for i, name in enumerate(order, 1):
        try:
            observations = render(source / name, folder, i)
        except (ValueError, RuntimeError, OSError) as exc:
            # Drop only this incomplete derivative. Preserve all sealed originals.
            for child in folder.glob(f"{i:03d}-*.png"):
                require(seals.local(child, folder), "Unexpected output")
                child.unlink()
            records[name] = dict(error=type(exc).__name__, sha256=files[name])
            failures += 1
        else:
            records[name] = dict(pages=observations, sha256=files[name])
            pages.update({k: v["sha256"] for k, v in observations.items()})
    require(
        seals.index(source) == files and seals.index(folder) == pages,
        "Changed page set",
    )
    card = dict(pages=pages, documents=len(order), withheld=failures)
    token = seals.commit(folder / "pages.json", card)
    return dict(card=token, attempt=seals.digest(attempt), files=records)


def separate(root, path):
    require(
        not path.exists() and not path.resolve().is_relative_to(root.resolve()),
        "Use a fresh folder outside the operator study",
    )


def prepare(root, draw, last, target):
    separate(root, target)
    seals.check(root, draw)
    require(
        read(root / "freeze.json")["rules"].get(POLICY) == sha(__file__),
        "Use the frozen visual reviewer",
    )
    revision = seals.verify_round(root, draw, "revision", last)
    states = dict(initial=read(root / "initial.json"), revision=revision)
    if any(
        name.lower().endswith(".pdf")
        for r in states.values()
        for attempt in r["attempts"].values()
        for name in attempt["files"]
    ):
        import pymupdf as pdf

        require(pdf.VersionBind == RENDERER, "Use the frozen review renderer")
    private = root / "private" / "visual.json"
    require(not private.exists(), "Visual records already issued")
    aliases = {k: secrets.token_hex(16) for k in seals.entries()}
    require(len(set(aliases.values())) == 6, "Alias collision")
    result = {}
    for (case, slot), alias in sorted(aliases.items(), key=lambda v: v[1]):
        for phase in seals.ROUNDS:
            key = (phase, case, slot)
            record = export(
                root.joinpath("locked", *key, "submission"),
                states[phase]["attempts"][case + slot],
                target / alias / phase,
            )
            result["/".join(key)] = dict(alias=alias, **record)
    for p in [*target.rglob("*"), target]:
        os.utime(p, (946684800, 946684800))
    return seals.commit(
        private,
        dict(
            draw=draw,
            last=last,
            entries=result,
            packet=seals.index(target),
            dpi=DPI,
            renderer=RENDERER,
        ),
    )


def judgment(record, card, observations):
    require(
        seals.digest(card) == seals.digest(observations["card"]),
        "Reviewer saw a different issue",
    )
    notes = observations["notes"]
    require(
        isinstance(notes, dict) and notes.keys() == card["pages"].keys(),
        "Address every page",
    )
    for note in notes.values():
        require(
            isinstance(note, dict)
            and note.keys() == {"finding", "status"}
            and note["status"] in {"pass", "fail", "pending"}
            and isinstance(note["finding"], str)
            and note["finding"].strip(),
            "Missing page finding",
        )
    statuses = Counter(n["status"] for n in notes.values())
    require(
        type(observations["identity_observed"]) is bool,
        "Record potential identity exposure",
    )
    return dict(
        attempt_sha256=record["attempt"],
        card_sha256=record["card"],
        complete=bool(notes) and not card["withheld"],
        exposed=observations["identity_observed"],
        unresolved=statuses["pending"] + statuses["fail"],
        notes=notes,
    )


def lock(root, anchor, packet, observations):
    """Lock reviewer observations without access to any label or command log."""
    path = root / "private" / "visual.json"
    require(sha(path) == anchor, "Packet seal changed")
    record = read(path)
    seals.check(root, record["draw"])
    seals.verify_round(root, record["draw"], "revision", record["last"])
    require(seals.index(packet) == record["packet"], "Distributed pages changed")
    files = seals.index(observations)
    receipts = {}
    expected = set()
    for key, row in record["entries"].items():
        phase = key.split("/")[0]
        stem = Path(row["alias"]) / phase
        note = stem / "findings.json"
        expected.add(note.as_posix())
        card = packet / stem / "pages.json"
        require(
            sha(card) == row["card"] and note.as_posix() in files,
            "Missing visual review",
        )
        receipts[key] = judgment(row, read(card), read(observations / note))
    require(
        expected == files.keys() and seals.index(observations) == files,
        "Changed reviewer material",
    )
    return seals.commit(
        root / "private" / "visual-lock.json",
        dict(packet=anchor, receipts=receipts, observations=files),
    )


def verify(root, draw, last, anchor):
    policy = read(root / "freeze.json")["rules"]
    require(policy.get(POLICY) == sha(__file__), "Use the frozen visual reviewer")
    path = root / "private" / "visual-lock.json"
    require(
        anchor and sha(path) == anchor, "Lock visual findings before joining provenance"
    )
    signed = read(path)
    packet = root / "private" / "visual.json"
    require(sha(packet) == signed["packet"], "Changed anonymous packet")
    actual = read(packet)
    require(actual["draw"] == draw and actual["last"] == last, "Different study")
    return signed["receipts"]


def gate(receipt, attempt, verdict):
    require(
        receipt["attempt_sha256"] == seals.digest(attempt), "Different anonymous issue"
    )
    gates = verdict["gates"]
    if receipt["exposed"]:
        require(
            gates["independence"]["status"] != "pass", "Potential identity disclosure"
        )
    if not receipt["complete"] or receipt["unresolved"]:
        require(
            any(gates[k]["status"] != "pass" for k in ("drawings", "report")),
            "Visual findings outstanding",
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(required=True)
    for command, args in (
        (prepare, ("root", "draw", "last", "target")),
        (lock, ("root", "anchor", "packet", "observations")),
    ):
        cmd = sub.add_parser(command.__name__)
        cmd.set_defaults(run=command)
        for arg in args:
            cmd.add_argument(
                arg, type=str if arg in {"draw", "last", "anchor"} else Path
            )
    values = vars(cli.parse_args())
    print(values.pop("run")(**values))
