"""Portable exchange for applications that can export structured observations."""

from ..readback import read as load_model
from ..readback import write as write_model
from ..source_refs import file_hash
from .base import Observation


def read(source, *, frame, host):
    model = load_model(source)
    if model.frame != frame:
        raise ValueError("Selected coordinate frame differs from the exchange")
    return Observation(
        model,
        dict(exchange_sha256=file_hash(source)),
        limitations=("External exchange records do not establish a native application reopen.",),
    )


def write(model, target, *, host):
    write_model(model, target)
