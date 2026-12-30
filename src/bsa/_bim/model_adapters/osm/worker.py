"""Load just the staged model. Never follow a companion workflow or run measures."""

import sys
from pathlib import Path

from ...readback.codec import dump_json, load_json
from . import extraction


def load(sdk, path):
    translator = sdk.osversion.VersionTranslator()
    translator.setAllowNewerVersions(False)
    opened = translator.loadModel(str(path))
    if opened.empty() or translator.errors() or translator.untranslatedObjects():
        raise ValueError("Could not read every OSM object with the pinned OpenStudio SDK")
    diagnostics = dict(
        sdk=sdk.openStudioVersion(),
        source_version=translator.originalVersion().str(),
        warnings=[m.logMessage() for m in translator.warnings()],
    )
    return opened.get(), diagnostics


def main():
    import openstudio as sdk

    if sdk.openStudioVersion() != "3.11.0":
        raise ValueError("Use the pinned OpenStudio 3.11.0 SDK")
    job = Path.cwd()
    path = job / "model.osm"
    if sys.argv[1] == "read":
        frame = load_json(job / "selection.json")["frame"]
        model, diagnostics = load(sdk, path)
        result = extraction.inspect(model, frame, diagnostics)
    elif sys.argv[1] == "translate":
        from . import transfer

        frame = load_json(job / "selection.json")["frame"]
        result = transfer.translate(sdk, job / "envelope.xml", path, frame)
    else:
        raise ValueError("Unknown OpenStudio operation")
    dump_json(job / "result.json", result)


if __name__ == "__main__":
    main()
