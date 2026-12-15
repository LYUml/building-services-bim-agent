"""Shared with the dedicated IronPython host. Keep to its Python 3.4 syntax."""


def require_native_path(observed, expected):
    """Check a document's actual path against a complete controller path."""
    import os

    def canonical(path):
        if not path or not os.path.isabs(path):
            raise ValueError("Expected an absolute native document path")
        return os.path.normcase(os.path.realpath(path))

    if canonical(observed) != canonical(expected):
        raise ValueError("Different native document path")


def _native_number(value):
    try:
        from System import Int64
    except ImportError:
        Int64 = ()
    if isinstance(value, Int64):
        # IronPython can preserve a boxed CLR value on a numeric cast.
        # Parse its integer text without a floating point intermediate.
        return int(str(value))
    raise TypeError("Unsupported native value " + type(value).__name__)


def write_native_receipt(path, record):
    """Publish one complete result or an explicit failure visible to the controller."""
    import io
    import json
    import os

    if os.path.exists(path):
        raise ValueError("Preserve the existing native receipt")
    try:
        payload = json.dumps(record, allow_nan=False, default=_native_number)
    except (TypeError, ValueError, OverflowError) as exc:
        payload = json.dumps(dict(error="Native receipt encoding failed. " + str(exc)))
    with io.open(path + ".tmp", "x", encoding="utf8") as stream:
        stream.write(payload)
    os.rename(path + ".tmp", path)
