"""Check the declared workspace layout. This command only reads files and Git state."""
import argparse
from fnmatch import fnmatchcase
import os
from pathlib import Path
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parents[1]
GROUPS = ("runtime", "interfaces", "verification", "references", "automation")


def git_paths(*args):
    output = subprocess.check_output(["git", "ls-files", "-z", *args], cwd=ROOT)
    return [os.fsdecode(item).rstrip("/") for item in output.split(b"\0") if item]


def classify(path, policy):
    parts = path.split("/")
    root = parts[0]
    if any(path == base or path.startswith(base + "/") for base in policy["cache-roots"]):
        return "cache"
    if root in policy["local-dirs"] or path in policy["local-files"]:
        return "local"
    if any(fnmatchcase(part, pattern) for part in parts for pattern in policy["cache-names"]):
        return "cache"
    boundaries = policy["module-root-files"]
    if root == "docs" or parts[:2] == ["src", "bsa"]:
        base = "docs" if root == "docs" else "src/bsa"
        relative = parts[len(base.split("/")):]
        if root == "docs" and relative and relative[0] in boundaries["assets"]:
            return "source"
        if len(relative) == 1 and relative[0] in boundaries["docs" if root == "docs" else "source"]:
            return "source"
        owned = {folder for folders in policy["modules"].values() for folder in folders}
        if len(relative) >= 2 and f"{base}/{relative[0]}" in owned:
            return "source"
        return "unknown"
    if len(parts) == 1 and path in policy["root-files"]:
        return "source"
    if len(parts) > 1 and any(root in policy[group] for group in GROUPS):
        return "source"
    return "unknown"


def violations(level, policy):
    for path in git_paths("--cached"):
        if classify(path, policy) != "source":
            yield f"outside tracked layout: {path}"
    rules = policy["levels"][level]
    if not rules["inspect-local"]:
        return
    # Retired nested folders can be empty after a checkout. Keep checking
    # every untracked file inside them and all root entries below.
    for path in git_paths("--others", "--exclude-standard", "--directory", "--no-empty-directory"):
        yield f"untracked: {path}"
    # Git omits empty directories. Check root entries as well as ignored paths.
    local_paths = set(git_paths("--others", "--ignored", "--exclude-standard", "--directory"))
    for entry in ROOT.iterdir():
        if entry.name == ".git":
            continue
        if entry.is_dir() and any(entry.name in policy[g] for g in GROUPS):
            continue
        if entry.is_file() and entry.name in policy["root-files"]:
            continue
        if entry.name in policy["local-files"] and not entry.is_file():
            yield f"expected local file: {entry.name}"
        if entry.name in policy["local-dirs"] and not entry.is_dir():
            yield f"expected local directory: {entry.name}"
        local_paths.add(entry.name)
    allowed = set(rules["allow-local"])
    for path in sorted(local_paths):
        if classify(path, policy) not in allowed:
            yield f"outside {level} layout: {path}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    with (ROOT / "pyproject.toml").open("rb") as stream:
        policy = tomllib.load(stream)["tool"]["bsa"]["workspace"]
    parser.add_argument("--level", choices=policy["levels"], default="source")
    level = parser.parse_args().level
    problems = list(violations(level, policy))
    for problem in problems:
        print(problem)
    print(f"{level}: {len(problems)} layout violations")
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
