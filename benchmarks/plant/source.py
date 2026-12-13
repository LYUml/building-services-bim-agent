"""OpenStreetMap and Berlin environmental atlas sampling, outside design execution."""

from pathlib import Path
import hashlib
import subprocess
import json
import time
import shapely.affinity as affine
import osmium
import pyproj
import numpy as np
import shapely as sh

pr = pyproj.Transformer.from_crs(4326, 25833, always_xy=True)


def dev(i):
    return int(hashlib.sha256(str(i).encode()).hexdigest(), 16) % 5 == 0


def site(w):
    t = w.tags
    cat = t.get("building")
    if cat not in TYPES or not w.is_closed():
        return
    levels = t.get("building:levels", "")
    if levels not in ("2", "3", "4"):
        return
    xy = list(zip(*pr.transform(*zip(*[(n.lon, n.lat) for n in w.nodes]))))
    p = sh.Polygon(xy)
    if not p.is_valid or not 145 <= p.area <= 650:
        return
    mr = p.minimum_rotated_rectangle
    a, b = np.linalg.norm(np.diff(np.array(mr.exterior.coords), axis=0), axis=1)[:2]
    if min(a, b) < 9 or max(a, b) > 33 or p.area / mr.area < 0.88:
        return
    return dict(id=w.id, cat=cat, xy=xy, h=t.get("height", ""), levels=int(levels))


class Sites(osmium.SimpleHandler):
    def __init__(self, development):
        super().__init__()
        self.sites = []
        self.dev = development

    def way(self, w):
        if w.tags.get("building") not in TYPES or dev(w.id) != self.dev:
            return
        if any(
            w.tags.get(k)
            for k in (
                "military",
                "building:part",
                "building:min_level",
                "demolished:building",
                "disused:building",
                "historic",
            )
        ):
            return
        s = site(w)
        if s and s["levels"] <= 3:
            p = sh.Polygon(s["xy"])
            mr = p.minimum_rotated_rectangle
            a, b = np.linalg.norm(
                np.diff(np.array(mr.exterior.coords), axis=0), axis=1
            )[:2]
            if (
                min(a, b) >= 9.45
                and max(a, b) <= 28
                and p.area <= 460
                and p.area >= 145
                and p.area / mr.area >= 0.91
                and min(
                    np.linalg.norm(np.diff(np.array(p.exterior.coords), axis=0), axis=1)
                )
                >= 0.05
            ):
                self.sites.append(s)


TYPES = ["office", "industrial", "retail", "commercial", "university", "school"]


def candidates(path, development=True):
    s = Sites(development)
    s.apply_file(str(path), locations=True)
    return s.sites


def municipal(s, cache):
    p = sh.Polygon(s["xy"])
    out = Path(cache) / ("%d.geojson" % s["id"])
    if not out.exists():
        url = (
            "https://gdi.berlin.de/services/wfs/ua_gebaeudehoehen?service=WFS&version=2.0.0&request=GetFeature&typeNames=ua_gebaeudehoehen:gebaeudehoehen&outputFormat=application/json&srsName=EPSG:25833&bbox="
            + ",".join(str(int(x)) for x in p.buffer(3).bounds)
            + ",EPSG:25833"
        )
        buf = subprocess.check_output(
            ["curl.exe", "--retry", "2", "--max-time", "22", "-fsSL", url]
        )
        json.loads(buf)
        out.write_bytes(buf)
        time.sleep(0.25)
    from shapely.geometry import shape

    records = json.loads(out.read_bytes())["features"]
    hits = []
    for item in records:
        poly = shape(item["geometry"])
        if not poly.is_valid:
            continue
        iou = poly.intersection(p).area / poly.union(p).area
        hits.append((iou, item["properties"]))
    return max(hits, key=lambda r: r[0]) if hits else (0, {})


def normal(s, iou, f):
    p = sh.Polygon(s["xy"])
    # Work near zero to avoid cancellation at projected northings of several million metres.
    origin = p.centroid
    local = affine.translate(p, -origin.x, -origin.y)
    mr = local.minimum_rotated_rectangle
    coords = np.array(mr.exterior.coords)
    v = max(np.diff(coords, axis=0), key=lambda a: np.linalg.norm(a))
    if v[0] < 0:
        v = -v
    rot = float(np.degrees(np.arctan2(v[1], v[0])))
    c = sh.Point(origin.x + mr.centroid.x, origin.y + mr.centroid.y)
    q = affine.rotate(affine.translate(p, -c.x, -c.y), -rot, origin=(0, 0))
    u, v, U, V = q.bounds
    dx, dy = (u + U) / 2, (v + V) / 2
    q = affine.translate(q, -dx, -dy)
    delta = affine.rotate(sh.Point(dx, dy), rot, origin=(0, 0))
    c = sh.Point(c.x + delta.x, c.y + delta.y)
    return dict(
        building=str(s["id"]),
        use=s["cat"],
        outline=np.round(q.exterior.coords, 5).tolist(),
        height_m=f["hoehe"],
        storeys=int(f["geschosse"]),
        source="OSM way " + str(s["id"]) + " / Berlin Umweltatlas " + f["gml_id"],
        attribution="(c) OpenStreetMap contributors, ODbL 1.0 | Berlin Environmental Atlas, dl-de-zero-2.0",
        survey=dict(
            crs="EPSG:25833",
            origin=[c.x, c.y],
            rotation_deg=rot,
            overlap=iou,
            roof=f["edachart_txt"],
            use=f["efunktion_txt"],
            mapped_levels=s["levels"],
        ),
    )


URL = "https://download.geofabrik.de/europe/germany/berlin/berlin-261212.osm.pbf"
CHECKSUM = "71f3012eab773041e77651889176128a280f59c39a39ad0101b8acc9dca93ef5"
USES = ["office", "retail", "industrial", "education"]


def rank(record, revision, goal):
    return hashlib.sha256(
        (revision + "/" + goal + "/" + str(record["id"])).encode()
    ).hexdigest()


def eligibility(s, overlap, f, goal):
    if overlap < 0.82 or f.get("edachart_txt") != "Flat roof":
        return "geometry"
    if (
        str(f.get("geschosse")) not in ("2", "3")
        or not f.get("hoehe")
        or not 3.65 <= f["hoehe"] / int(f["geschosse"]) <= 6.5
    ):
        return "height"
    k = str(f.get("efunktion_txt", "")).lower()
    if any(
        word in k
        for word in (
            "residential",
            "dwelling",
            "military",
            "garage",
            "hospital",
            "religious",
            "station",
            "bank",
            "police",
            "prison",
            "security",
            "defence",
            "defense",
            "electricity",
            "substation",
        )
    ):
        return "use"
    if goal == "retail" and "workshop" in k:
        return "use"
    if not any(
        word in k
        for word in {
            "office": ("office", "administration building"),
            "industrial": ("workshop", "production", "industrial building", "factory"),
            "retail": ("shop", "store", "market", "retail"),
            "education": ("university", "higher education", "school", "educational"),
        }[goal]
    ):
        return "use"
    if not k or k == "none":
        return "use"
    return ""


def draw(archive, folder, revision):
    with open(archive, "rb") as fp:
        if hashlib.file_digest(fp, "sha256").hexdigest() != CHECKSUM:
            raise ValueError("Check Berlin source identity")
    cache = folder / "municipal"
    cache.mkdir(exist_ok=True)
    old = json.loads(Path(__file__).with_name("previous-sites.json").read_bytes())
    pool = [c for c in candidates(archive, False) if c["id"] not in old["screened"]]
    seen = []
    rejects = []
    for category in USES:
        if len(seen) >= 3:
            break
        tags = (
            ("school", "university")
            if category == "education"
            else (category, "commercial")
        )
        choices = [s for s in pool if s["cat"] in tags]
        choices.sort(key=lambda x: (x["cat"] != category, rank(x, revision, category)))
        for s in choices:
            p = sh.Polygon(s["xy"])
            if any(p.distance(old) < 500 for old in seen):
                continue
            overlap, f = municipal(s, cache)
            reason = eligibility(s, overlap, f, category)
            if reason:
                rejects.append([s["id"], category, reason])
                continue
            model = normal(s, overlap, f)
            model["survey"]["osm_use"] = s["cat"]
            model["use"] = category
            seen.append(p)
            receipt = dict(
                rank=rank(s, revision, category),
                municipal_sha256=hashlib.sha256(
                    (cache / (str(s["id"]) + ".geojson")).read_bytes()
                ).hexdigest(),
                rejected=rejects,
            )
            yield model, receipt
            rejects = []
            break
    if len(seen) < 3:
        raise ValueError("Fewer than three eligible use classes")
