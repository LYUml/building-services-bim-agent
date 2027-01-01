"""Trace the effects of a revised floor brief through two delivered shared-air systems."""

from .bank_snapshot import (
    details as details,
    exhaust_details as exhaust_details,
    number as number,
    path as path,
    requirements as requirements,
    xyz as xyz,
)
from .bank_changes import (
    compare as compare,
    drain_effects as drain_effects,
    installation as installation,
    operation as operation,
    summary as summary,
)
from .bank_basis import (
    anchor as anchor, check_previous as check_previous,
    replay_basis as replay_basis, verify_basis as verify_basis,
)
from .bank_revision_tables import pages as pages


def previous(model, folder, destination, brief):
    """Always verify a former issue independently before issuing a revision."""
    from . import bank_review

    return bank_review.previous(model, folder, destination, brief)
