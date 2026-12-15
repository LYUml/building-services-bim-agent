"""Validate a contestant's optional command. Never launch software or infer a design."""

import json
import re

from parity import require, sha
import seals


def path(root, label, prefix, *, exists):
    """Accept station-relative names only. Never follow a junction into another job."""
    require(
        isinstance(label, str) and label.startswith(prefix + "/"), "Wrong station area"
    )
    location = root
    for name in label.split("/"):
        require(
            re.fullmatch("[A-Za-z0-9_][A-Za-z0-9._ -]*", name)
            and not name.endswith((" ", "."))
            and not re.fullmatch(r"(?i)(aux|nul|com\d|lpt\d|prn|con)(\..*)?", name),
            "Use simple portable station paths",
        )
        location /= name
        if location.exists() or location.is_symlink():
            seals.local(location, root)
        require(location.resolve() == location, "Use real paths")
    require(location.exists() == exists, "Use existing inputs and fresh destinations")
    return location


def installed(args, hosts):
    # -I excludes station-controlled imports, including a local bsa package.
    argv = ["-I", "-B", "-m", "bsa.cli", *args[1:]]
    for k in ("revit", "runner", "autocad"):
        argv.extend(["--" + k, hosts[k]])
    return argv


def command(work, text, augmented, revision, hosts):
    """Return arguments for the operator's selected interpreter, never a shell."""
    require(len(text) < 8192, "Host request too large")
    args = json.loads(text)
    require(
        type(args) is list and all(type(v) is str and v for v in args),
        "Expected argument array",
    )
    if args[:2] == ["python", "-B"]:
        require(len(args) == 3, "Expected one Python script")
        script = path(work, args[2], "draft", exists=True)
        require(
            script.suffix == ".py" and script.is_file(),
            "Use your own draft Python file",
        )
        return ["-B", str(script)]
    if augmented and args[:3] == ["bsa", "coordination", "author-air-network"]:
        require(
            len(args) == 7 and args[3] == "input/model.ifc" and args[5] == "--out",
            "Original architecture and one draft destination required",
        )
        model = path(work, args[3], "input", exists=True)
        design = path(work, args[4], "draft", exists=True)
        require(
            model.is_file() and design.is_file() and design.suffix == ".json",
            "Expected model and a station-authored network",
        )
        path(work, args[6], "draft", exists=False)
        return installed(args, hosts)
    require(
        augmented and args[:3] == ["bsa", "coordination", "deliver-hvac"],
        "Use only an installed, permitted host entry",
    )
    require(
        len(args) == (15 if revision else 11) and args[3] == "input/model.ifc",
        "Original model and complete job arguments required",
    )
    fixed = {"--weather", "--work", "--out"}
    if revision:
        fixed.update({"--revise-from", "--previous-sha256"})
    values = dict(zip(args[5::2], args[6::2], strict=True))
    require(set(values) == fixed, "No overrides or extra options")
    model = path(work, args[3], "input", exists=True)
    brief = path(work, args[4], "draft", exists=True)
    weather = path(work, values["--weather"], "input/references", exists=True)
    require(
        model.is_file()
        and brief.is_file()
        and brief.suffix == ".json"
        and weather.is_file()
        and weather.suffix == ".epw",
        "Expected model, JSON brief and supplied EPW",
    )
    path(work, values["--work"], "draft", exists=False)
    path(work, values["--out"], "submission", exists=False)
    if revision:
        prior = path(work, values["--revise-from"], "previous", exists=True)
        require(
            prior.is_dir()
            and seals.local(prior / "transmittal.json", work)
            and sha(prior / "transmittal.json") == values["--previous-sha256"],
            "Pass the original delivery and exact receipt",
        )
    return installed(args, hosts)
