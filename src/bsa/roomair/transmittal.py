"""Assemble a local issue for review without working copies, runners or host journals."""

import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
from tempfile import TemporaryDirectory
import time

from bsa import drawing_document, energy_storage, workspace
from bsa.plant import issue_audit
from bsa.split_system.revision import read


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def original(root, path):
    """Evidence must belong to the selected job and keep its recorded relative name."""
    if not path.is_relative_to(root) or not path.is_file() or path.resolve() != path:
        raise ValueError("Missing or external delivery evidence " + path.name)
    for part in [path, *path.parents]:
        if part == root:
            break
        info = part.lstat()
        if (
            stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError("Linked delivery path " + part.name)
    if not workspace.allowed(path) or path.stat().st_nlink != 1:
        raise ValueError("Use private regular issue files " + path.name)


def retain(files, root, path, expected=None):
    original(root, path)
    actual = sha(path)
    if actual != files.get(path, actual) or (
        expected is not None and actual != expected
    ):
        raise ValueError("Changed issue file " + path.name)
    files[path] = actual


def retain_drawing(files, root, key, dwg_sha256, pdf_sha256):
    """Keep every input needed to replay the plotted sheet after handoff."""
    spec = root / (key + ".json")
    path = root / key
    retain(files, root, spec)
    retain(files, root, path / "Drawing.dwg", dwg_sha256)
    retain(files, root, path / "Drawing.pdf", pdf_sha256)
    for name in (
        "Drawing.dxf",
        "Drawing.json",
        "drawing-result.json",
        "reopened/source-export.dxf",
    ):
        retain(files, root, path / name)
    if (
        read(spec)["sheet"]["number"] != key
        or not drawing_document.verify(spec, path)["native_reopen_pass"]
    ):
        raise ValueError("Unverified drawing " + key)


def sheets(root, issue, files):
    names = [row["sheet"] for row in issue["sheets"]]
    if (
        not names
        or len(names) != len(set(names))
        or set(names) != {s for s in issue["sha256"] if re.fullmatch("M-[0-9]{3}", s)}
    ):
        raise ValueError("Incorrect drawing set")
    for row in issue["sheets"]:
        key = row["sheet"]
        if row["reopened"] is not True or row["plot"]["pdf_reference_pass"] is not True:
            raise ValueError("Unverified plotted sheet " + key)
        retain_drawing(files, root, key, issue["sha256"][key], row["plot"]["pdf_sha256"])
    return names


def split_cases(report):
    """Stop publication if a new simulation has no supported evidence layout."""
    known = (
        "base",
        "near_rating",
        "reference",
        "alternative",
        "initial",
        "ground",
        "partition",
    )
    for name, record in report.items():
        if (
            isinstance(record, dict)
            and {"idf_sha256", "sql_sha256"}.intersection(record)
            and name not in known
        ):
            raise ValueError("Unsupported annual case in split issue")
    for name in known:
        if not report.get(name):
            if name == "base":
                raise ValueError("Missing base simulation")
            continue
        record = report[name]
        if (
            not isinstance(record, dict)
            or not {"idf_sha256", "sql_sha256"} <= record.keys()
        ):
            raise ValueError("Incomplete annual case " + name)
        yield name, record


def check_split_cases(entries, checked_hashes):
    """Reconcile the verified copy with its annual receipts before accepting it."""
    if "energy/annual.json" not in entries:
        raise ValueError("Missing annual receipt in split issue")
    for path, file in entries.items():
        if path != "energy/annual.json" and not re.fullmatch(
            r"Control/[0-9]+/annual\.json", path
        ):
            continue
        annual = read(file)
        for name, record in split_cases(annual):
            prefix = path.removesuffix("annual.json") + name + "/"
            required = (
                "in.idf",
                "model.idf",
                "climate.epw",
                "eplusout.sql",
                "completion.json",
                "engine.log",
                "eplusout.end",
                "eplusout.err",
            )
            if any(prefix + key not in entries for key in required):
                raise ValueError("Missing published simulation evidence for " + name)
            for key, expected in (
                ("model.idf", record["idf_sha256"]),
                ("eplusout.sql", record["sql_sha256"]),
                ("climate.epw", annual["weather_sha256"]),
            ):
                if checked_hashes[prefix + key] != expected:
                    raise ValueError(
                        "Published simulation differs from annual receipt " + name
                    )


def split_year(root, folder, files):
    """Use recorded cases only. Never glob a work directory into the issue."""
    path = folder / "annual.json"
    if path not in files:
        raise ValueError("Annual receipt missing from issue")
    report = read(path)
    for name, scenario in split_cases(report):
        job = folder / name
        retain(files, root, job / "in.idf")
        retain(files, root, job / "model.idf", scenario["idf_sha256"])
        retain(files, root, job / "climate.epw", report["weather_sha256"])
        retain(files, root, job / "eplusout.sql", scenario["sql_sha256"])
        path = job / "completion.json"
        retain(files, root, path)
        proof = read(path)
        if (
            proof["completion_verified"] is not True
            or scenario["completion"] != proof["status"]
        ):
            raise ValueError("Incomplete annual case " + name)
        for filename in ("engine.log", "eplusout.end", "eplusout.err", "eplusout.sql"):
            retain(files, root, job / filename, proof["artifacts"][filename])


def split(root, model, folder, previous, files):
    from bsa.spatial_review import review
    from bsa.split_system import revision

    saved = revision.snapshot(root, folder)
    info = saved["info"]
    if info["sha256"].get("IFC", info["sha256"]["Model"]) != sha(model):
        raise ValueError("Different source model")
    if previous:
        baseline = revision.snapshot(previous, folder)
        prior = info["revision"]["previous_issue_sha256"]
        if (
            prior != baseline["digest"]
            or read(root / "revision.json")["previous_issue_sha256"] != prior
        ):
            raise ValueError("Incorrect prior split issue")
        revision.verify_pair(baseline, saved, read(root / "revision.json"))
    for p, h in saved["files"].items():
        retain(files, root, p, h)
    split_year(root, root / "energy", files)
    for i, step in enumerate(
        saved["plan"].get("control_study", {}).get("attempts", [])
    ):
        if "cases" in step:
            split_year(root, root / "Control" / str(i), files)
    result = review.run(model, root / "inputs/brief.json", root, folder / "readback")
    if result["topics"] != info["coordination"]["topics"]:
        raise ValueError("Different coordination topic count")
    if previous:
        revision.check_manifest(baseline)
    return "split"


def inspect(root, model, folder, previous):
    files = {}
    path = root / "issue.json"
    retain(files, root, path)
    info = read(path)
    if (
        not info.get("native_review")
        or info["revit_exit"] != 0
        or info.get("construction_approved") is not False
    ):
        raise ValueError("A reopened issue for review is required")
    if ("Revision" in info["sha256"]) != bool(previous) or bool(
        info.get("revision")
    ) != bool(previous):
        raise ValueError("Provide the previous issue exactly for revisions")
    issue_audit.bind_previous(root, info, files=files)
    brief = root / "inputs/brief.json"
    retain(files, root, brief, info["sha256"]["Brief"])
    retain(files, root, root / "Performance.pdf", info["report_sha256"])
    if "Duties" in info["sha256"]:
        from bsa.plant import bank_review

        if previous:
            retain(files, root, root / "revision.json", info["sha256"]["Revision"])
        result = bank_review.run(
            model, brief, root, revise_from=previous, evidence=files
        )
        if result["status"] != "replayed":
            raise ValueError("Shared issue replay is incomplete")
        names = result["sheets"]
        kind = "shared"
    elif "Services" in info["sha256"]:
        names = sheets(root, info, files)
        kind = split(root, model, folder, previous, files)
    else:
        raise ValueError("Select a shared-air or ducted split issue")
    return kind, names, files, info


def copy(root, target, files):
    records = {}
    copied = []
    target.mkdir()
    for path, expected in sorted(files.items()):
        original(root, path)
        relative = path.relative_to(root)
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        with path.open("rb") as source, dest.open("xb") as out:
            shutil.copyfileobj(source, out)
        if sha(dest) != expected:
            raise ValueError("Source changed during handoff " + path.name)
        records[relative.as_posix()] = expected
        copied.append(dest)
    # A streamed copy loses NTFS compression. Publication rechecks all digests.
    energy_storage.compact_simulations(copied)
    for p, h in files.items():
        retain(files, root, p, h)
    return records


def review_items(info, *, system=None):
    items = {
        k: info[k]
        for k in (
            "checks_failed",
            "host_warnings",
            "speed_review",
            "low_fan_review",
            "comfort_review",
            "outdoor_wind_review",
            "services_review",
            "cooling_rating_review",
            "visual_review",
        )
        if info.get(k) and info[k] != "pass"
    }
    if study := info.get("partition_review"):
        items["partition_review"] = {
            "status": study["status"],
            "unresolved_faces": sorted(
                k for k, f in study["faces"].items() if "reason" in f
            ),
            "check": sorted(
                k
                for k, q in study.get("rooms", {}).items()
                if q["study"]["status"] != "pass"
            ),
        }
    if ground := info.get("ground_review"):
        items["ground_review"] = {
            "status": ground["status"],
            "reason": ground.get("reason"),
            "check": sorted(
                k
                for k, q in ground["rooms"].items()
                if q.get("coupled", {}).get("status") != "pass"
            ),
        }
    if info.get("revision"):
        items["revision"] = {
            k: v
            for k, v in info["revision"].items()
            if k in ("status", "review", "findings")
        }
    if info.get("coordination", {}).get("topics"):
        items["coordination_topics"] = info["coordination"]["topics"]
    if system == "shared":
        if "measurement_plan" in info:
            items["measurement_plan"] = info["measurement_plan"]
        routes = info["native_review"]["condensate_routes"]
        if routes and routes != info["units"]:
            raise ValueError("Incomplete set of native air handler drains")
        dx = info.get("heat_rejection")
        if dx is not None and (dx["refrigerant_pairs"] != info["units"] or not routes):
            raise ValueError("Incomplete set of native heat pump pairs")
        items["shared_services"] = dict(
            **(
                {"separate_exhaust": info["separate_exhaust"]}
                if "separate_exhaust" in info
                else {}
            ),
            refrigerant_pairs=dx["refrigerant_pairs"] if dx else 0,
            heat_rejection=dx
            if dx
            else "External heat rejection and paired refrigerant services require separate design.",
            condensate_routes=routes,
            condensate=(
                "Proposed air breaks only. Verify unit trapping, access, freeze protection and downstream waste."
                if routes
                else "Condensate disposal requires separate design."
            ),
            field_verified=False,
        )
    return items


def inventory(root, folder):
    for path in folder.iterdir():
        info = path.lstat()
        if (
            stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or path.resolve() != path
        ):
            raise ValueError("Linked package entry")
        if stat.S_ISDIR(info.st_mode):
            yield from inventory(root, path)
        else:
            original(root, path)
            yield path


def verify(package, manifest_sha256):
    """Verify against the producer's separate receipt. Do not open paths from documents."""
    root = Path(package).resolve()
    if (
        not workspace.allowed(root)
        or not root.is_dir()
        or not re.fullmatch("[0-9a-f]{64}", manifest_sha256)
    ):
        raise ValueError("Select a project package and the original SHA-256 digest")
    receipt = root / "transmittal.json"
    original(root, receipt)
    if sha(receipt) != manifest_sha256:
        raise ValueError("Different transmittal receipt")
    manifest = read(receipt)
    if (
        manifest["schema"] != "bsa.hvac-transmittal/1"
        or manifest["review_required"] is not True
        or manifest["construction_approved"] is not False
    ):
        raise ValueError("Require a local HVAC review package")
    entries = {
        p.relative_to(root).as_posix(): p for p in inventory(root, root) if p != receipt
    }
    expected = manifest["sha256"]
    if entries.keys() != expected.keys() or any(
        sha(p) != expected[k] for k, p in entries.items()
    ):
        raise ValueError("Changed or incomplete package contents")
    if manifest.get("system") == "split":
        check_split_cases(entries, expected)
    native = {"Air.rvt", "Performance.pdf"}
    for label in manifest["sheets"]:
        native.update({label + "/Drawing.dwg", label + "/Drawing.pdf"})
    if (
        native
        != {
            k
            for k, p in entries.items()
            if p.suffix.lower() in {".dwg", ".pdf", ".rvt"}
        }
        or sha(receipt) != manifest_sha256
    ):
        raise ValueError("Unexpected native issue contents")
    return dict(
        status="verified_copy",
        files=len(entries),
        sheets=manifest["sheets"],
        review_items=manifest["review_items"],
        review_required=True,
        new_host_run=False,
        construction_approved=False,
    )


def publish(package, target, token, check_inputs):
    """Rename a verified directory, tolerating only brief Windows handle contention."""
    delays = iter((0.05, 0.2, 0.5, 1, 2, 3))
    while True:
        if package.resolve() != package or target.resolve() != target:
            raise ValueError("Delivery location changed")
        verify(package, token)
        check_inputs()
        if target.exists() or target.is_symlink():
            raise ValueError("Delivery destination appeared during review")
        try:
            package.rename(target)
            return
        except OSError as error:
            delay = next(delays, None)
            if delay is None or getattr(error, "winerror", None) not in (5, 32, 33):
                raise
            time.sleep(delay)


def run(model, issued, out, *, revise_from=None):
    """Transfer the exact verified artifacts once. Project data stays local."""
    model, root, result = (Path(p).resolve() for p in (model, issued, out))
    previous = Path(revise_from).resolve() if revise_from else None
    if (
        not workspace.allowed(model)
        or not model.is_file()
        or not workspace.intake_output(result)
        or result.exists()
        or any(
            not workspace.allowed(p) or not p.is_dir() or result.is_relative_to(p)
            for p in [root, previous]
            if p
        )
    ):
        raise ValueError(
            "Use an existing project issue and a separate new output directory"
        )
    source = sha(model)
    result.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=result.parent, prefix="hvac-") as temp:
        folder = Path(temp)
        kind, names, files, info = inspect(root, model, folder, previous)
        bundle = folder / "delivery"
        records = copy(root, bundle, files)
        items = review_items(info, system=kind)
        if sha(model) != source or result.exists():
            raise ValueError("Project changed during handoff")
        manifest = dict(
            schema="bsa.hvac-transmittal/1",
            system=kind,
            source_sha256=source,
            sha256=records,
            model="Air.rvt",
            report="Performance.pdf",
            sheets=names,
            previous_issue_sha256=info.get("revision", {}).get("previous_issue_sha256"),
            visual_review=info["visual_review"],
            construction_approved=False,
            review_required=True,
            review_items=items,
            new_host_run=False,
        )
        receipt = bundle / "transmittal.json"
        with receipt.open("x", encoding="utf8") as stream:
            json.dump(manifest, stream, indent=2, sort_keys=True, allow_nan=False)
        token = sha(receipt)

        def check_inputs():
            if sha(model) != source:
                raise ValueError("Project changed during handoff")
            for path, h in files.items():
                retain(files, root, path, h)

        publish(bundle, result, token, check_inputs)
    return dict(
        status="copied_for_review",
        directory=str(result),
        system=kind,
        manifest_sha256=token,
        files=len(records),
        sheets=names,
        source_sha256=source,
        visual_review=info["visual_review"],
        review_items=items,
        review_required=True,
        new_host_run=False,
        construction_approved=False,
    )
