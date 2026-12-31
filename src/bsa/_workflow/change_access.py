"""Host operations combining verified workflow inputs with change tracking."""
from pathlib import Path


def checkpoint(plan,out,target):
    from .workflow_context import context
    from .changes.core import checkpoint as create
    context(Path(plan),Path(out))
    return create(Path(out),Path(target))


def inspect(checkpoint,plan,parameter_offset=0,parameter_limit=50):
    from .changes.core import impact
    return impact(Path(checkpoint),plan=Path(plan),parameter_offset=parameter_offset,parameter_limit=parameter_limit)
