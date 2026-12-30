"""Run one standalone C API job. No Ruby execution or desktop process."""

import sys
from pathlib import Path

from ...readback import read
from ...readback.codec import dump_json, load_json
from .host import API_NAME, digests
from .native import API


def main():
    job = Path.cwd()
    filename = job / "model.skp"
    action, lib, api_digest, common_digest = sys.argv[1:]
    path = Path(lib)
    if (
        not path.is_absolute()
        or path.name.lower() != API_NAME.lower()
        or digests(path) != (api_digest, common_digest)
    ):
        raise ValueError("SketchUp libraries changed after verification")
    api = API(path)
    try:
        if action in ("write", "write-map"):
            from .writer import populate

            model = read(job / "input.json")
            with api.model() as document:
                populate(api, document, model, hide_spaces=action == "write-map")
                if action == "write-map":
                    from .maps.writer import add

                    add(api, document, model, load_json(job / "grid.json"))
                api.save(document, filename)
            result = dict(saved=True)
        elif action in ("read", "read-map"):
            from .reader import inspect

            with api.model(filename) as document:
                result = inspect(api, document, frame=load_json(job / "selection.json")["frame"])
                if action == "read-map":
                    from .maps.reader import extract

                    result["map"] = extract(api, document)
            result["evidence"].update(api_sha256=api_digest, preferences_sha256=common_digest)
        else:
            raise ValueError("Unknown SketchUp operation")
        dump_json(job / "result.json", result)
    finally:
        api.close()


if __name__ == "__main__":
    main()
