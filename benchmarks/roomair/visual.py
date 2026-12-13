"""Separate the visual review from solver identities. Keep the originals and mappings private."""

from pathlib import Path
import json
import secrets
import argparse
import shutil
from readback import sha, read, require


def save(path, data):
    with path.open("x", encoding="utf8") as fp:
        json.dump(data, fp, indent=2, allow_nan=False)


def prepare(root, out):
    records = read(root / "anonymous.json")
    sealed = {}
    items = []
    for r in records:
        d = root / r["case"]
        prefix = r["slot"]
        native = d / (prefix + "-native.json")
        sealed[str(native.relative_to(root))] = sha(native)
        if not read(native)["completed"]:
            continue
        folder = d / (prefix + "-issue")
        proof = read(folder / "issue.json")
        require(
            sha(folder / "plan.json")
            == r["plan_sha256"]
            == proof["sha256"]["Proposal"],
            "changed submission",
        )
        items.append(("Report", folder / "Performance.pdf", proof["report_sha256"]))
        for sheet in proof["sheets"]:
            items.append(
                (
                    "Sheet",
                    folder / sheet["sheet"] / "Drawing.pdf",
                    sheet["plot"]["pdf_sha256"],
                )
            )
    out.mkdir(parents=True, exist_ok=False)
    hidden = {}
    reviews = {}
    for kind in ("Sheet", "Report"):
        files = [(p, h) for tag, p, h in items if tag == kind]
        secrets.SystemRandom().shuffle(files)
        for i, (p, digest) in enumerate(files, 1):
            code = f"{kind}-{i:02d}.pdf"
            shutil.copyfile(p, out / code)
            require(sha(out / code) == digest == sha(p), "plot identity")
            hidden[code] = str(p.relative_to(root))
            reviews[code] = dict(sha256=digest, accepted=None, note="")
    save(out / "inspection.json", reviews)
    save(out / "private-order.json", dict(paths=hidden, sealed=sealed))
    print("Files for visual review", len(reviews))


def lock(root, out):
    review = read(out / "inspection.json")
    order = read(out / "private-order.json")
    require(set(review) == set(order["paths"]), "incomplete review")
    for path, digest in order["sealed"].items():
        require(sha(root / path) == digest, "changed native receipt")
    rows = {}
    for name, entry in review.items():
        file = order["paths"][name]
        require(
            type(entry["accepted"]) is bool and bool(entry["note"].strip()),
            "pending visual review",
        )
        require(sha(out / name) == entry["sha256"] == sha(root / file), "changed plot")
        rows[Path(file).as_posix()] = dict(entry, code=name)
    save(root / "visual.json", rows)


def reveal(root, out):
    """Only completed visual reviews and independent numerical checks allow unmasking."""
    visual = read(root / "visual.json")
    proofs = {(v["case"], v["slot"]): v for v in read(root / "independent.json")}
    data = read(root / "anonymous.json")
    manifest = read(root / "frozen.json")
    spec = Path(__file__).parent
    if manifest.get("study") in (
        "split-system",
        "platform",
        "exposure",
        "operating",
        "low-speed",
    ):
        spec = spec.parent / manifest["study"]
    grouped = {}
    for row in data:
        case = row["case"]
        slot = row["slot"]
        d = root / case
        native = read(d / (slot + "-native.json"))
        extra = proofs[case, slot]
        require(native["completed"] == extra["completed"], "native status mismatch")
        review = {}
        if extra["completed"]:
            folder = d / (slot + "-issue")
            for p in [
                folder / "Performance.pdf",
                *sorted(folder.glob("M-*/Drawing.pdf")),
            ]:
                key = p.relative_to(root).as_posix()
                require(sha(p) == visual[key]["sha256"], "visual manifest")
                review[key] = visual[key]["accepted"]
            require(len(review) == len(extra["plots"]) + 1, "missing sheet")
        grouped[case, slot] = dict(
            **row,
            delivery=extra,
            visual=review,
            delivery_seconds=native["seconds"],
            limited_pass=bool(
                row["passed"]
                and extra["completed"]
                and all(review.values())
                and not extra["checks_failed"]
                and not extra["review"]
            ),
        )
    mapping = read(root / "mapping.json")
    table = []
    for case in manifest["cases"]:
        label = case["case"]
        require(set(mapping[label]) == {"stock", "bsa"}, "unpaired")
        for slot, arm in zip(("A", "B"), mapping[label], strict=True):
            row = grouped[label, slot]
            log = root / label / (slot + "-records") / "plant"
            metrics = read(log / "metrics.json")
            require(
                metrics["arm"] == arm
                and (log / "prompt.txt").read_text(encoding="utf8")
                == (spec / "task.txt").read_text(encoding="utf8"),
                "arm or task mismatch",
            )
            table.append(
                dict(
                    row,
                    building=case["building"],
                    arm=arm,
                    model=metrics["model"],
                    exit_code=metrics["exit_code"],
                    design_seconds=metrics["seconds"],
                    tool_calls=metrics["tool_calls"],
                )
            )
    save(
        out,
        dict(
            frozen=manifest, results=table, visual=visual, construction_approved=False
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["prepare", "lock", "reveal"])
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    {"prepare": prepare, "lock": lock, "reveal": reveal}[args.operation](
        args.root.resolve(), args.out.resolve()
    )
