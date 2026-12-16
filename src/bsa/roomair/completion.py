"""Rebuild annual and trial completion checks from the original engine output."""

import json
import re

from bsa import energy_completion, workspace

from .energy import VERSION, sha


def replay(folder, case, warnings):
    """Return the input identities to recheck after reading the annual results."""
    paths = [
        folder / name
        for name in ("completion.json", "engine.log", "eplusout.err", "eplusout.end")
    ]
    sql = folder / "eplusout.sql"
    if not all(
        path.resolve().parent == folder.resolve()
        and workspace.allowed(path)
        and path.is_file()
        for path in paths + [sql]
    ):
        raise ValueError("Missing EnergyPlus completion evidence in " + str(folder))
    before = {p: sha(p) for p in paths}
    receipt, log, error, end = paths
    proof = json.loads(receipt.read_text(encoding="utf-8-sig"))
    if not isinstance(proof, dict):
        raise ValueError("Invalid EnergyPlus completion record")
    version = proof.get("engine_version")
    binary = proof.get("engine_sha256")
    if (
        not isinstance(version, str)
        or energy_completion.version_token(version) != VERSION
        or not isinstance(binary, str)
        or not re.fullmatch(r"[0-9a-f]{64}", binary)
    ):
        raise ValueError("Unknown EnergyPlus engine in annual evidence")
    actual = energy_completion.inspect(
        folder, proof.get("process_returncode"), version, binary
    )
    if (
        actual["completion_verified"] is not True
        or proof.get("completion_verified") is not True
        or case.get("completion") != actual["status"]
        or any(
            proof.get(key) != actual[key]
            for key in (
                "artifacts",
                "checks",
                "status",
                "sql_flags_raw",
                "sql_flags_decoded",
                "known_unwritten_initial_flags",
                "native_sql_success_flags_true",
                "missing_artifacts",
                "source_files_unchanged",
            )
        )
        or actual["artifacts"][sql.name] != case["sql_sha256"]
        or any(actual["artifacts"][p.name] != before[p] for p in (log, error, end))
        or warnings(error) != case.get("warnings")
    ):
        raise ValueError(
            "EnergyPlus completion or diagnostics changed in " + str(folder)
        )
    return before
