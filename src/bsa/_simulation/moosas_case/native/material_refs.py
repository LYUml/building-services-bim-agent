"""Stable short names for one annual IDF. Human labels never become solver syntax."""

ROLES = {"Floor": "floor", "Roof": "roof", "Wall": "exterior_wall"}


def opaque(role):
    return "BSA-" + role.replace("_", "-").upper()


def layer(role, index):
    return f"{opaque(role)}-L{index:02d}"


def window(uid, spec):
    return f"BSA-WINDOW-{sorted(spec['windows']).index(uid) + 1:03d}"


def glass(uid, spec):
    return window(uid, spec) + "-GLASS"
