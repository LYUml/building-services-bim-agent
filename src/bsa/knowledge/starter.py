"""Install attributed reference models under the tool root, outside deliverables."""

import json

from bsa import workspace
from . import case_samples, cases, layout_patterns

SAMPLES = ("clinic-hvac", "duplex-mep")


def library():
    project = workspace.project_root()
    local = (project or workspace.ROOT / "runs") / "library"
    if local.is_dir():
        return local
    return workspace.ROOT / "runs" / "starter-library"


def install():
    folder = workspace.ROOT / "runs" / "starter-library"
    if folder.resolve() != folder:
        raise ValueError("Starter folder must not be redirected")
    items = []
    for key in SAMPLES:
        destination = folder / key
        if not destination.exists():
            case_samples.sample(key, destination)
        if destination.resolve() != destination:
            raise ValueError("Case must not be redirected")
        case = cases.load(destination)
        digest = case_samples.SAMPLES[key][2]
        if digest not in case["evidence"]["files"].values():
            raise ValueError(
                "Preserve the existing reference and check the registered sample identity"
            )
        checks = layout_patterns.evaluate(destination, case, case["rooms"])
        count = sum(item["status"] == "pass" for item in checks.values())
        items.append(
            dict(
                sample=key,
                sha256=digest,
                attribution=case["attribution"],
                rooms=len(case["rooms"]),
                geometry_pairs=count,
                engineering_approval=False,
            )
        )
    if not any(item["geometry_pairs"] for item in items):
        raise ValueError("No geometry references were verified")
    return dict(folder=str(folder), samples=items)


if __name__ == "__main__":
    result = install()
    print(json.dumps(result, ensure_ascii=True))
