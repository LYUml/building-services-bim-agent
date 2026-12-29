"""Optional equipment provisions. Unlisted products retain the project brief alone."""

from . import slim


def for_indoor(name):
    if name == slim.INDOOR:
        return slim
    return None


def validate(brief):
    """Keep a named study bound to its published pair, speed, pressure and terminal."""
    if slim.referenced(brief):
        slim.validate(brief)
