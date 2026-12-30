"""Keep the upstream IDF. Bind a separate annual-only copy to the scenario."""

from math import dist, isclose

from eppy.modeleditor import IDF
from MoosasPy.model.io.idf.version import configure_idd, require_idf_version

from . import envelope, loads
from .geometry import same_points
from .outputs import OUTPUTS

GLASS = "FENESTRATIONSURFACE:DETAILED"
GROUND = "SITE:GROUNDTEMPERATURE:BUILDINGSURFACE"
CONTROL = "SIMULATIONCONTROL"
FLAGS = dict(
    Do_Zone_Sizing_Calculation="No",
    Do_System_Sizing_Calculation="No",
    Do_Plant_Sizing_Calculation="No",
    Run_Simulation_for_Sizing_Periods="No",
    Run_Simulation_for_Weather_File_Run_Periods="Yes",
)


def _annual(idf, site, temperatures):
    (location,) = idf.idfobjects["SITE:LOCATION"]
    location.Name = "Selected EPW"
    location.Latitude = site["latitude"]
    location.Longitude = site["longitude"]
    location.Time_Zone = site["utc_offset_hours"]
    location.Elevation = site["elevation_m"]
    (control,) = idf.idfobjects[CONTROL]
    for field, value in FLAGS.items():
        setattr(control, field, value)
    for key in ("SIZINGPERIOD:DESIGNDAY", "SIZING:ZONE", "SIZING:PARAMETERS", GROUND):
        for obj in list(idf.idfobjects[key]):
            idf.removeidfobject(obj)
    # The generic upstream template asks for data from plant equipment
    # absent from this isolated ideal-loads zone. Request the actual series.
    for obj in list(idf.idfobjects["OUTPUT:VARIABLE"]):
        idf.removeidfobject(obj)
    for name in OUTPUTS:
        idf.newidfobject("OUTPUT:VARIABLE", Key_Value="*", Variable_Name=name, Reporting_Frequency="Hourly")
    ground = idf.newidfobject(GROUND)
    for key, value in zip(ground.fieldnames[1:], temperatures, strict=True):
        setattr(ground, key, value)


def _window_map(idf, openings):
    walls = {
        w.Name: w for w in idf.idfobjects["BUILDINGSURFACE:DETAILED"] if w.Surface_Type.lower() == "wall"
    }
    expected = {}
    for uid, item in openings.items():
        wall = "Space-1-face-Space-1-" + str(item["face"])
        expected[wall + "-" + uid + "-0"] = (uid, wall)
    result = {}
    for w in idf.idfobjects[GLASS]:
        if w.Name not in expected:
            raise ValueError("Unexpected window in upstream IDF")
        uid, wall = expected.pop(w.Name)
        if (
            wall not in walls
            or w.Building_Surface_Name != wall
            or len(w.coords) != 4
            or float(w.Multiplier) != 1
            or w.Frame_and_Divider_Name
        ):
            raise ValueError("Unresolved window host, geometry or frame in upstream IDF")
        result[uid] = w
    if expected:
        raise ValueError("IDF omitted a requested window")
    return result


def _restore(window, polygon):
    # The pinned exporter insets all edges by 100 mm for framing. The
    # scenario specifies NET glass. Match corners and preserve winding.
    before = list(window.coords)
    after = [min(polygon, key=lambda p: dist(p, q)) for q in before]
    if not same_points(after, polygon) or not all(
        isclose(dist(p, q), 0.1 * 2**0.5, abs_tol=1e-5) for p, q in zip(after, before)
    ):
        raise ValueError("Unrecognized IDF window offset")
    for i, p in enumerate(after, 1):
        for key, v in zip("XYZ", p):
            setattr(window, f"Vertex_{i}_{key}coordinate", v)
    return dist(before[0], before[1]) * dist(before[1], before[2])


def _order_surfaces(idf):
    """Sort only the annual copy. Preserve every vertex and the raw exporter output."""
    # Native processes can emit different orders. Permutations of the same
    # surfaces can cause small differences during the heat balance iterations.
    for key in ("BUILDINGSURFACE:DETAILED", GLASS):
        items = idf.idfobjects[key]
        ordered = sorted(items, key=lambda o: o.Name.casefold())
        if len({o.Name.casefold() for o in ordered}) != len(items):
            raise ValueError("Duplicate surface name in the annual model")
        for i, obj in enumerate(ordered):
            items[i] = obj


def export(model, case, geometry, site, output, zone):
    raw = output / "upstream.idf"
    target = output / "annual.idf"
    model.save(raw)
    configure_idd()
    idf = IDF(str(require_idf_version(raw)))
    zone_fields = envelope.bind(idf, geometry)
    openings = geometry["openings"]
    windows = _window_map(idf, openings)
    original = {uid: _restore(w, openings[uid]["polygon_m"]) for uid, w in windows.items()}
    _annual(idf, site, case["idf_ground_c"])
    loads.apply(idf, zone)
    spec = geometry.get("energyplus_envelope")
    if spec:
        from . import materials

        materials.assign(idf, windows, spec)
    if geometry.get("glazing_source") == "model":
        _order_surfaces(idf)
    idf.saveas(str(target))
    final = IDF(str(require_idf_version(target)))
    (control,) = final.idfobjects[CONTROL]
    if any(getattr(control, k) != v for k, v in FLAGS.items()) or final.idfobjects["SIZINGPERIOD:DESIGNDAY"]:
        raise ValueError("Expected annual-only IDF")
    envelope.check(final, geometry)
    (ground,) = final.idfobjects[GROUND]
    if list(map(float, ground.obj[1:])) != case["idf_ground_c"]:
        raise ValueError("IDF ground boundary changed")
    areas = {}
    saved_windows = _window_map(final, openings)
    if spec:
        zone_fields["energyplus_envelope"] = materials.check(final, saved_windows, spec)
    for uid, w in saved_windows.items():
        corners = list(w.coords)
        if not envelope.oriented(corners, openings[uid]["polygon_m"]):
            raise ValueError("Saved net glass polygon differs from scenario")
        areas[uid] = dist(corners[0], corners[1]) * dist(corners[1], corners[2])
    return dict(
        version="26.1",
        upstream_window_m2=original,
        net_window_m2=areas,
        annual_only=True,
        solver_executed=False,
        **zone_fields,
    )
