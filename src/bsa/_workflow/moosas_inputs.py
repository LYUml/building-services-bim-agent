"""Open project sources once, bind one observed room and track the original bytes."""

from dataclasses import dataclass
from math import dist
from pathlib import Path

from . import workspace
from .model_adapters import Host, Observation, read_model
from .model_adapters.catalogue import detect
from .moosas_case import inputs
from .readback.codec import load_json
from .readback.glazing import EPSILON
from .source_refs import file_hash


@dataclass(frozen=True)
class Source:
    path: Path
    adapter: str
    digest: str | None
    observation: Observation
    geometry: dict

    def unchanged(self):
        if self.digest and file_hash(self.path) != self.digest:
            raise ValueError("Source changed during the job")


def document(path, label="study"):
    case = Path(path).resolve()
    if not workspace.allowed(case) or not case.is_file() or case.suffix.lower() != ".json":
        raise ValueError(f"Select a separate project {label} JSON")
    digest = file_hash(case)
    return case, digest, load_json(case)


def bind(source, data, *, frame, epw, blender, annual=False):
    adapter = detect(source)
    path = Path(source).resolve()
    digest = file_hash(path) if path.is_file() else None
    observation = read_model(adapter, source, frame=frame, host=Host(blender))
    geometry = inputs.bind(observation, data, external=epw is not None, annual=annual)
    return Source(path, adapter, digest, observation, geometry)


def window_comparison(original, alternative):
    """Vary only measured net glazing within one fixed room and frame."""
    a, b = original.geometry, alternative.geometry
    if not (original.observation.model.glazing and alternative.observation.model.glazing):
        raise ValueError("Comparisons require measured net glass on both models")
    fields = ("frame", "room_uid", "boundary", "floor_m", "height_m")
    if a["openings"].keys() != b["openings"].keys() or any(a[k] != b[k] for k in fields):
        raise ValueError("Expected the same measured room, frame and window identities for comparison")
    changed = []
    subresolution = {}
    for uid in sorted(a["openings"]):
        pane, other = a["openings"][uid], b["openings"][uid]
        if pane == other:
            continue
        error = max(dist(p, q) for p, q in zip(pane["polygon_m"], other["polygon_m"], strict=True))
        if pane["face"] != other["face"] or error > EPSILON:
            changed.append(uid)
        else:
            subresolution[uid] = dict(
                max_corner_delta_m=error, area_delta_m2=other["area_m2"] - pane["area_m2"]
            )
    report = dict(changed_windows=changed)
    if subresolution:
        report["window_resolution"] = dict(corner_tolerance_m=EPSILON, within_tolerance=subresolution)
    return report


def paired(original, alternative):
    """Names of pane changes resolved at the same tolerance as wall binding."""
    return window_comparison(original, alternative)["changed_windows"]
