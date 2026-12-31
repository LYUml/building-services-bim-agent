"""Optional equipment provisions. Unlisted products retain the project brief alone."""

from ..product_specs import validate as validate
from . import slim


def for_indoor(name):
    if name == slim.INDOOR:
        return slim
    return None
