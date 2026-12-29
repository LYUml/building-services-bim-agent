"""Fixed outputs, independently rerun after relocation."""

import shutil

from ..source_refs import file_hash

FILES = (
    "geometry.ttl",
    "analysis.ttl",
    "airflow.json",
    "airflow.prj",
    "airflow.lfr",
    "airflow.nfr",
    "hourly.csv",
    "monthly.csv",
    "daylight.csv",
    "annual.idf",
    "upstream.idf",
)


def _objects(path):
    # MOOSAS varies the order of IDF objects between processes. Retain every
    # line including comments, duplicates and the ordering of all fields.
    lines = path.read_text(encoding="utf8").strip().split("\n\n")
    return sorted(s.strip() for s in lines if s.strip())


def save(folder, root, verify, *, ordered_annual=False):
    copied = {}
    for name in FILES:
        product = folder / name if name == "geometry.ttl" else folder / "products" / name
        if not product.is_file() or product.resolve() != product or product.stat().st_size == 0:
            raise ValueError("Missing native output: " + name)
        path = root / name
        if verify:
            if not path.is_file() or path.resolve() != path:
                raise ValueError("Missing or redirected study file: " + name)
            matches = file_hash(path) == file_hash(product)
            if not matches and (name == "upstream.idf" or (name == "annual.idf" and not ordered_annual)):
                matches = _objects(product) == _objects(path)
            if not matches:
                raise ValueError("Study replay differs: " + name)
        else:
            with product.open("rb") as src, path.open("xb") as dest:
                shutil.copyfileobj(src, dest)
        copied[name] = file_hash(path)
    return copied
