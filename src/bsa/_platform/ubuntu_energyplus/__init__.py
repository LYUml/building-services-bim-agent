"""Pinned EnergyPlus executable, IDD and libraries for the optional Ubuntu run."""

from . import release


def status():
    try:
        release.verify(release.directory())
    except (OSError, ValueError) as error:
        return dict(ready=False, build=release.BUILD, reason=str(error))
    return dict(
        ready=True,
        build=release.BUILD,
        archive_sha256=release.SHA256,
        scope="Installed file integrity. Run a study to check execution.",
    )
