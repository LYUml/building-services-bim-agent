"""Private local copy of the Windows desktop CLI used in a new comparison."""

import argparse
import json
from pathlib import Path
import re
import shutil
import stat

from parity import require, sha

FILES = (
    "codex.exe",
    "codex-command-runner.exe",
    "codex-code-mode-host.exe",
    "codex-windows-sandbox-setup.exe",
    "codex-windows-sandbox-service.exe",
    "rg.exe",
)


def ordinary(path):
    info = path.lstat()
    return (
        stat.S_ISREG(info.st_mode)
        and not getattr(info, "st_file_attributes", 0)
        & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def inventory(run):
    expected = run.get("cli_bundle")
    require(
        isinstance(expected, dict)
        and set(expected) == set(FILES)
        and expected["codex.exe"] == run.get("codex")
        and all(
            isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)
            for v in expected.values()
        ),
        "Freeze the CLI and its complete helper inventory before selection",
    )
    return expected


def matches(codex, run):
    """Reject changed executables, unexpected siblings and links before dispatch."""
    path = Path(codex).absolute()
    expected = inventory(run)
    require(
        path.name == "codex.exe" and path.parent.resolve(strict=True) == path.parent,
        "Use the local CLI and its frozen helper inventory",
    )
    require(
        {p.name for p in path.parent.iterdir()} == set(FILES),
        "Unexpected CLI directory contents",
    )
    for name in FILES:
        p = path.parent / name
        require(
            ordinary(p) and p.lstat().st_nlink == 1 and sha(p) == expected[name],
            "Changed CLI file " + name,
        )
    return expected


def prepare(source, out):
    """Use only the installed desktop files. Never execute them during copying."""
    source = Path(source).resolve(strict=True)
    out = Path(out).absolute()
    require(
        source.name == "codex.exe"
        and out.parent.resolve(strict=True) == out.parent
        and not out.is_relative_to(source.parent),
        "Use a separate local runtime folder",
    )
    paths = [source.parent / name for name in FILES]
    require(
        all(p.is_file() and ordinary(p) for p in paths),
        "Incomplete Windows CLI installation",
    )
    pinned = {p.name: sha(p) for p in paths}
    out.mkdir(exist_ok=False)
    for p in paths:
        with p.open("rb") as src, (out / p.name).open("xb") as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
    require(
        all(sha(p) == pinned[p.name] for p in paths),
        "Desktop update interrupted the snapshot",
    )
    settings = dict(codex=pinned["codex.exe"], cli_bundle=pinned)
    matches(out / "codex.exe", settings)
    return settings


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.out), indent=2))
