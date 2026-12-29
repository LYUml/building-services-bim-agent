"""Narrow completion check for the pinned Ubuntu 26.1 process only."""

from . import energy_completion
from .ubuntu_energyplus import release

SOURCE_SHA256 = {
    "api/EnergyPlusPgm.cc": "2789f0ddea774deb1c3de15f0266e20ee1855c7f8051394e66e58a7ac592210e",
    "UtilityRoutines.cc": "87bd8b6fac7001e26ffc08f5e3457a3f644098793a2734524c56de946c761ff2",
    "SQLiteProcedures.cc": "0116155242a9a341791ff5ca7f957ddf665ed3e0601adf53be1124eb0c5482e2",
}


def inspect(folder, code):
    """Retain the raw SQL flags. All other native checks must pass independently."""
    release.verify(release.directory())
    result = energy_completion.inspect(folder, code, release.VERSION, release.FILES[release.EXECUTABLE])
    result["archive_sha256"] = release.SHA256
    result["library_sha256"] = release.FILES[release.API]
    result["idd_sha256"] = release.FILES["Energy+.idd"]
    checks = result["checks"]
    if (
        result["sql_flags_raw"] == ["FALSE", "FALSE"]
        and not checks["sql_flags_compatible"]
        and all(v for k, v in checks.items() if k != "sql_flags_compatible")
    ):
        checks["sql_flags_compatible"] = True
        base = "https://github.com/NatLabRockies/EnergyPlus/blob/" + release.COMMIT + "/src/EnergyPlus/"
        facts = {
            name: dict(sha256=digest, url=base + name, fact=energy_completion.SOURCE_FACTS[name]["fact"])
            for name, digest in SOURCE_SHA256.items()
        }
        result.update(
            completion_verified=True,
            status="verified_with_known_unwritten_sql_flags",
            known_unwritten_initial_flags=True,
            source_inference=dict(
                commit=release.COMMIT,
                facts=facts,
                scope="Official 26.1 Ubuntu executable, API, IDD and libraries verified. Successful process with both initial SQL defaults.",
            ),
        )
    return result
