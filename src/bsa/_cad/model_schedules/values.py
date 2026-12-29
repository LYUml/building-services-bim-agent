"""Paper quantities. Small nonzero values must never become printed zero."""


def value(x, digits=2):
    if x is None:
        return "-"
    label = f"{x:.{digits}f}"
    if not float(label):
        return f"{0:.{digits}f}" if not x else "INDEX"
    return label


def size(row):
    if not row["size_m"]:
        return "-"
    prefix = {"round": "D", "oval": "OVAL "}.get(row["section"], "")
    return prefix + " x ".join(value(v * 1000, 1).removesuffix(".0") for v in row["size_m"])
