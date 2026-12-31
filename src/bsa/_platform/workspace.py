"""Host-selected project data workspace, separate from the installed tool source."""
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _history():
    return frozenset(((ROOT.parent / 'polyu_bse3124').resolve(),
                      (Path.home() / 'Desktop' / 'polyu_bse3124').resolve()))


def protected(path):
    """Historical context is readable outside generators, never an engine workspace."""
    path = Path(path).resolve()
    return any(path.is_relative_to(root) for root in _history())


def project_root():
    value = os.environ.get('BSA_PROJECT_ROOT')
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute():
        raise ValueError('BSA_PROJECT_ROOT must be an absolute host path')
    path = path.resolve()
    if protected(path):
        raise ValueError('Completed historical project is read-only; select another workspace')
    if not path.is_dir() or path == Path(path.anchor):
        raise ValueError('Existing non-volume-root project directory required')
    return path


@dataclass(frozen=True)
class _Selection:
    tool: Path
    project: Path | None
    history: frozenset[Path]

    def resolve(self, path, *, intake=False):
        """Resolve every supplied path independently, including links and missing files."""
        path = Path(path).resolve()
        if any(path.is_relative_to(root) for root in self.history):
            return None
        root = self.tool / 'runs' if intake else self.tool
        if path.is_relative_to(root) or (self.project is not None and path.is_relative_to(self.project)):
            return path
        return None


def selection():
    return _Selection(ROOT, project_root(), _history())


@contextmanager
def input_batch():
    """Share only host roots for one read. Reject a change before releasing the inventory."""
    selected = selection()
    yield selected
    if selection() != selected:
        raise ValueError('Host workspace changed while resolving inputs')


def allowed(path):
    return selection().resolve(path) is not None


def intake_output(path):
    return selection().resolve(path, intake=True) is not None
