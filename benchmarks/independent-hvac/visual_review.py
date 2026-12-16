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
IDENTIFIER = re.compile(r"(?:BSA|Codex|OpenAI|ChatGPT|[0-9a-f]{40}|[0-9a-f]{64})", re.I)
HOLD = re.compile(
    r"building[ ._-]*services[ ._-]*(?:bim[ ._-]*)?agent|"
    r"\b(?:augmented|stock)\b|"
    r"(?:\b[A-Z]:[\\/]|/Users/|/home/|\\\\[^\s]+\\)|"
    r"(?:[\w.+-]+@[\w-]+\.[\w.-]+)|"
    r"\b(?:c[ ._-]*o[ ._-]*d[ ._-]*e[ ._-]*x|b[ ._-]*s[ ._-]*a|"
    r"open[ ._-]*ai|chat[ ._-]*gpt)\b",
    re.I,
)
PART = re.compile(r"(?:transitions?|reducers?|elbows?|fittings?|couplings?)\b", re.I)


class Disclosure(ValueError):
    def __init__(self, page, reason):
        super().__init__(reason)
        self.page = page


def normalized(text):
    return "".join(
        c
        for c in unicodedata.normalize("NFKC", text)
        if unicodedata.category(c) != "Cf"
    )


def technical_stock(words, index):
    """Allow the ordinary parts adjective only with a fitting on the same line."""
    if index + 1 == len(words):
        return False
    here, following = words[index], words[index + 1]
    return (
        normalized(here[4]).casefold() == "stock"
        and here[5:7] == following[5:7]
        and PART.match(normalized(following[4])) is not None
    )


def isolated_box(box, neighbours, raster, page):
    """Keep a blank separator where adjacent printed lines share font padding."""
    import pymupdf as pdf

    if not pdf.IRect(raster.irect).contains(box) or box.is_empty:
        raise Disclosure(page, "Identity outside the review image")
    clipped = pdf.IRect(box)
    for word in neighbours:
        if not clipped.intersects(word):
            continue
        if word.y1 <= box.y0 + box.height / 4:
            clipped.y0 = word.y1
        elif word.y0 >= box.y1 - box.height / 4:
            clipped.y1 = word.y0
        elif word.x1 <= box.x0 + box.width / 4:
            clipped.x0 = word.x1
        elif word.x0 >= box.x1 - box.width / 4:
            clipped.x1 = word.x0
        else:
            raise Disclosure(page, "Identity overlaps neighbouring text")
    for x, x0 in ((clipped.x0, box.x0), (clipped.x1 - 1, box.x1 - 1)):
        if (
            x != x0
            and len({raster.pixel(x, y) for y in range(clipped.y0, clipped.y1)}) != 1
        ):
            raise Disclosure(page, "No horizontal separation")
    for y, y0 in ((clipped.y0, box.y0), (clipped.y1 - 1, box.y1 - 1)):
        if (
            y != y0
            and len({raster.pixel(x, y) for x in range(clipped.x0, clipped.x1)}) != 1
        ):
            raise Disclosure(page, "No vertical separation")
    return clipped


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
    neighbours = []
    label_area = 0
    remaining = []
    words = page.get_text("words")
    for index, (x, y, u, v, word, *_) in enumerate(words):
        token = normalized(word)
        rect = (
            pdf.Rect(x, y, u, v) * page.rotation_matrix * pdf.Matrix(scale, scale)
        ).irect
        if IDENTIFIER.fullmatch(token.strip("()[]{}.,:;")):
            boxes.append(rect)
            if len(token) < 40:
                label_area += rect.get_area()
        else:
            neighbours.append(rect)
            if not technical_stock(words, index):
                remaining.append(token)
    if HOLD.search(" ".join(remaining)):
        raise Disclosure(page.number + 1, "Possible visible identity")
    # An annotation can be visible in the raster but absent from the text layer.
    for item in page.annots() or ():
        if HOLD.search(normalized(item.info.get("content", ""))):
            raise Disclosure(page.number + 1, "Possible annotation identity")
    raster = page.get_pixmap(dpi=DPI, colorspace=pdf.csRGB, alpha=False, annots=True)
    require(
        label_area < 0.04 * raster.width * raster.height
        and sum(r.get_area() for r in boxes) < 0.35 * raster.width * raster.height,
        "Review mask area",
    )
    boxes = [isolated_box(box, neighbours, raster, page.number + 1) for box in boxes]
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
            if isinstance(exc, Disclosure):
                records[name].update(page=exc.page, reason=str(exc))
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
    """Make an operator-only preview. No reviewer receives this directory."""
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
    private = root / "private" / "visual-preview.json"
    require(
        not private.exists() and not (private.parent / "visual.json").exists(),
        "Visual records already issued",
    )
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
    inventory = seals.index(target)
    anchor = seals.commit(
        private,
        dict(
            draw=draw,
            last=last,
            entries=result,
            packet=inventory,
            dpi=DPI,
            renderer=RENDERER,
        ),
    )
    seals.commit(
        private.parent / "screen-template.json",
        dict(
            preview=anchor,
            pages={
                path: dict(sha256=value, status="pending")
                for path, value in inventory.items()
                if path.endswith(".png")
            },
        ),
    )
    return anchor


def inspect_screen(inventory, screen, anchor):
    require(screen["preview"] == anchor, "Screen refers to another preview")
    pages = {p: h for p, h in inventory.items() if p.endswith(".png")}
    require(screen["pages"].keys() == pages.keys(), "Screen every rendered page")
    for name, expected in pages.items():
        row = screen["pages"][name]
        require(
            isinstance(row, dict)
            and row.get("sha256") == expected
            and row.get("status") in ("clear", "identity", "obscured"),
            "Incomplete or mismatched page inspection",
        )
        if row["status"] != "clear":
            require(
                isinstance(row.get("finding"), str) and row["finding"].strip(),
                "Locate the disclosure or obscured content",
            )


def distribute(record, source, target, screen):
    """A suspect page withholds its whole document. Copy only inspected pixels."""
    card = read(source / "pages.json")
    require(sha(source / "pages.json") == record["card"], "Changed operator card")
    pages = {}
    withheld = card["withheld"]
    seen = set()
    stopped = {}
    for name, doc in record["files"].items():
        if "error" in doc:
            continue
        items = doc["pages"]
        require(not seen.intersection(items), "Repeated preview page")
        seen.update(items)
        holds = [k for k in items if screen[k]["status"] != "clear"]
        if holds:
            stopped[name] = holds
            withheld += 1
            continue
        for p, info in items.items():
            value = (source / p).read_bytes()
            require(
                sha256(value).hexdigest()
                == info["sha256"]
                == card["pages"][p]
                == screen[p]["sha256"],
                "Changed inspected image",
            )
            pages[p] = info["sha256"]
            with (target / p).open("xb") as f:
                f.write(value)
    require(
        seen == card["pages"].keys() and seals.index(target) == pages,
        "Unexpected review pages",
    )
    final = dict(pages=pages, documents=card["documents"], withheld=withheld)
    return dict(
        alias=record["alias"],
        attempt=record["attempt"],
        card=seals.commit(target / "pages.json", final),
        stopped=stopped,
    )


def dispatch(root, anchor, preview, inspection, target):
    """Issue one screened packet after the operator has inspected every page."""
    separate(root, target)
    require(
        not target.resolve().is_relative_to(preview.resolve()),
        "Separate the reviewer from the preview",
    )
    private = root / "private"
    path = private / "visual-preview.json"
    require(
        sha(path) == anchor and not (private / "visual.json").exists(),
        "Missing or repeated preview seal",
    )
    data = read(path)
    require(
        read(root / "freeze.json")["rules"].get(POLICY) == sha(__file__),
        "Use the frozen visual reviewer",
    )
    seals.check(root, data["draw"])
    seals.verify_round(root, data["draw"], "revision", data["last"])
    require(seals.index(preview) == data["packet"], "Preview pages changed")
    screen = read(inspection)
    inspect_screen(data["packet"], screen, anchor)
    records = {}
    # Use the existing random alias order, never the production or slot order.
    for key, row in sorted(data["entries"].items(), key=lambda item: item[1]["alias"]):
        stem = Path(row["alias"]) / key.split("/")[0]
        folder = target / stem
        folder.mkdir(parents=True, exist_ok=False)
        by_page = {
            Path(name).name: obs
            for name, obs in screen["pages"].items()
            if Path(name).parent == stem
        }
        records[key] = distribute(row, preview / stem, folder, by_page)
    require(
        sha(path) == anchor and seals.index(preview) == data["packet"],
        "Preview changed during dispatch",
    )
    for p in [*target.rglob("*"), target]:
        os.utime(p, (946684800, 946684800))
    return seals.commit(
        private / "visual.json",
        dict(
            draw=data["draw"],
            last=data["last"],
            entries=records,
            packet=seals.index(target),
            preview=anchor,
            screen=screen,
            dpi=DPI,
            renderer=RENDERER,
        ),
    )


def check_preview(root, record):
    path = root / "private" / "visual-preview.json"
    require(sha(path) == record["preview"], "Operator preview changed")
    data = read(path)
    require(
        data["draw"] == record["draw"] and data["last"] == record["last"],
        "Preview from another draw",
    )
    inspect_screen(data["packet"], record["screen"], record["preview"])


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
    locations = observations.get("identity_findings", {})
    require(
        isinstance(locations, dict)
        and bool(locations) == observations["identity_observed"]
        and locations.keys() <= notes.keys()
        and all(isinstance(v, str) and v.strip() for v in locations.values()),
        "Locate each potential identity exposure by page and describe the clue",
    )
    return dict(
        attempt_sha256=record["attempt"],
        card_sha256=record["card"],
        complete=bool(notes) and not card["withheld"],
        exposed=observations["identity_observed"],
        identity_findings=locations,
        unresolved=statuses["pending"] + statuses["fail"],
        notes=notes,
    )


def lock(root, anchor, packet, observations):
    """Lock reviewer observations without access to any label or command log."""
    path = root / "private" / "visual.json"
    require(sha(path) == anchor, "Packet seal changed")
    record = read(path)
    check_preview(root, record)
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
    check_preview(root, actual)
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
        (dispatch, ("root", "anchor", "preview", "inspection", "target")),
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
