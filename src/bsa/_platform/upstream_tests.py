"""Run trusted upstream tests in a per-call copy. Only the local CLI can select code."""

from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

from . import work_area, workspace


TEST_RUNNER_COMMIT = "6cd268d32e56f309d2a4c02a21ad452273827843"
_CS_PROJECTS = ("src/AssemblyInfo", "src/Revit.TestRunner.Shared", "src/Revit.TestRunner.Test")
_ROOT_PATH = re.compile(rb"""(?i)(?:[a-z]:[/\\]+|["'][/\\]+)(?:temp|runs?|someNonExistingDirectory)\b""")


@contextmanager
def isolated_test():
    """Give child processes a private working directory, profile and caches."""
    with work_area.scratch() as job:
        env = os.environ.copy()
        for key in (
            "PYTHONPATH", "PYTHONHOME", "PYTEST_ADDOPTS", "PYTHONPYCACHEPREFIX",
            "COVERAGE_PROCESS_START", "VIRTUAL_ENV", "BSA_SETUP_PYTHON", "BSA_PROJECT_ROOT",
            "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
            "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        ):
            env.pop(key, None)
        paths = {
            "HOME": "home", "USERPROFILE": "home", "APPDATA": "roaming",
            "LOCALAPPDATA": "local", "XDG_CACHE_HOME": "cache", "PYTHONUSERBASE": "user",
            "DOTNET_CLI_HOME": "dotnet", "NUGET_PACKAGES": "nuget",
            "NUGET_HTTP_CACHE_PATH": "http", "NUGET_PLUGINS_CACHE_PATH": "plugins",
            "npm_config_cache": "npm", "UV_CACHE_DIR": "uv", "MPLCONFIGDIR": "mpl",
            "BSA_WORK_ROOT": "bsa", "BSA_PROJECT_ROOT": "project",
        }
        for key, name in paths.items():
            (job / name).mkdir(exist_ok=True)
            env[key] = str(job / name)
        if os.name == "nt":
            env.update(HOMEDRIVE=job.drive, HOMEPATH=str(job / "home")[len(job.drive):])
        env.update(work_area.environment(job))
        env.update(
            PYTHONNOUSERSITE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1",
            DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE="true", MSBUILDDISABLENODEREUSE="1",
        )
        yield job, env


def _stage(checkout, job, runner, env):
    """Read committed files only. Never run in, or patch, the original checkout."""
    checkout = Path(checkout).resolve(strict=True)
    if workspace.protected(checkout) or not (checkout / ".git").exists():
        raise ValueError("Select the root of a trusted upstream Git checkout")
    revision, folders = (TEST_RUNNER_COMMIT, _CS_PROJECTS) if runner else ("HEAD", ())
    archive = job / "input.zip"
    subprocess.run(
        ["git", "--no-optional-locks", "-C", str(checkout), "archive", "--format=zip",
         "--output", str(archive), revision, "--", *folders],
        check=True, env={**env, "GIT_NO_LAZY_FETCH": "1", "GIT_LFS_SKIP_SMUDGE": "1"},
    )
    source = job / "source"
    source.mkdir()
    with zipfile.ZipFile(archive) as tree:
        for item in tree.infolist():
            path = source / item.filename
            if (not path.resolve().is_relative_to(source) or ":" in item.filename
                    or "\\" in item.filename or (item.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError("Unsafe or linked upstream archive member")
            tree.extract(item, source)
    if runner:
        _redirect_runner(source / "src/Revit.TestRunner.Test")
    for path in source.rglob("*"):
        if path.suffix.lower() in {".cs", ".csproj", ".props", ".targets", ".py", ".ps1", ".cmd", ".bat"}:
            if path.is_file() and _ROOT_PATH.search(path.read_bytes()):
                raise ValueError(f"Review a fixed root path before testing {path.relative_to(source)}")
    return source


def _redirect_runner(project):
    """Redirect two fixed Windows paths in the pinned, disposable NUnit sources."""
    edits = (
        ("Communication/CommunicationTest.cs", r'@"C:\someNonExistingDirectory"',
         'Path.Combine(Path.GetTempPath(), "someNonExistingDirectory")'),
        ("NUnit/ResultXmlFileWriterTest.cs", r'@"C:\temp\test.runner\result.xml"',
         'Path.Combine(Path.GetTempPath(), "test.runner", "result.xml")'),
    )
    for name, old, new in edits:
        path = project / name
        data = path.read_bytes()
        if data.count(old.encode()) != 1:
            raise ValueError(f"Unexpected test runner source in {name}")
        path.write_bytes(data.replace(old.encode(), new.encode()))


def run(suite, checkout=None):
    runner = suite == "revit-testrunner"
    if not runner and (suite != "pytest" or checkout is None):
        raise ValueError("Specify a trusted Git checkout with --source for pytest")
    checkout = checkout or workspace.ROOT / "tools/revit-testrunner-review"
    with isolated_test() as (job, env):
        try:
            source = _stage(checkout, job, runner, env)
        except subprocess.CalledProcessError as exc:
            raise ValueError("Could not stage the selected upstream revision") from exc
        if runner:
            sdk = workspace.ROOT / "tools/dotnet-sdk-10.0.403/dotnet.exe"
            dotnet = str(sdk) if sdk.is_file() else shutil.which("dotnet")
            if not dotnet:
                raise ValueError("The offline Revit.TestRunner tests require the .NET 10 SDK")
            env["DOTNET_ROOT"] = str(Path(dotnet).parent)
            feed = Path(os.environ.get("NUGET_PACKAGES") or Path.home() / ".nuget/packages")
            cmd = [
                dotnet, "test", "src/Revit.TestRunner.Test/Revit.TestRunner.Test.csproj",
                "--disable-build-servers", "--filter", "FullyQualifiedName!~TryOutTest",
                "--results-directory", str(job / "results"), "-p:UseSharedCompilation=false",
                "-p:RestoreSources=" + str(feed.resolve()), "-p:NuGetAudit=false",
            ]
        else:
            cmd = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q"]
        return subprocess.run(cmd, cwd=source, env=env, check=False).returncode
