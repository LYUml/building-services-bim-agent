"""Join verified annual receivers to the same physical wall and glass marks as the drawings."""

from math import fsum, isclose

COMPONENTS = (("EW1", "exterior_wall"), ("RF1", "roof"), ("GF1", "floor"))
FIELDS = ("u_factor_w_m2k", "solar_heat_gain_coefficient", "visible_transmittance")


def _opaque(model, report, geometry):
    rows = []
    layers = []
    for mark, role in COMPONENTS:
        observed = report["opaque"][role]
        source = model["opaque_constructions"][role]
        saved = observed["layers"]
        area = geometry["net_wall_m2"] if role == "exterior_wall" else geometry["floor_m2"]
        depth = fsum(item["thickness_m"] for item in saved)
        rows.append(
            dict(
                mark=mark,
                role=role,
                construction=observed["construction"],
                area_m2=area,
                layers=len(saved),
                thickness_m=depth,
                resistance_m2k_w=observed["layer_resistance_m2k_w"],
                conductance_w_m2k=observed["layer_conductance_w_m2k"],
                heat_capacity_j_m2k=observed["heat_capacity_j_m2k"],
                source=source["source"],
            )
        )
        for layer, properties in zip(saved, source["layers"], strict=True):
            layers.append(
                dict(
                    mark=mark,
                    **layer,
                    name=properties["name"],
                    roughness=properties["roughness"],
                    thermal_absorptance=properties["thermal_absorptance"],
                    solar_absorptance=properties["solar_absorptance"],
                    visible_absorptance=properties["visible_absorptance"],
                )
            )
    return rows, layers


def _windows(room, report, geometry, inputs):
    remaining = dict(report["windows"])
    for wall in room["walls"]:
        for pane in wall["panes"]:
            uid = pane["uid"]
            sql = remaining.pop(uid, None)
            measured = geometry["windows"].get(uid)
            if (
                not sql
                or not measured
                or sql["parent"] != measured["wall"]
                or inputs["openings"][uid]["face"] != wall["face"]
                or sql["declared"] != inputs["energyplus_envelope"]["windows"][uid]
                or not isclose(pane["area_m2"], measured["area_m2"], abs_tol=1e-6, rel_tol=0)
            ):
                raise ValueError("Thermal result differs from measured glass host or area: " + uid)
            ratings = {
                f"{side}_{key}": sql[side][key] for side in ("declared", "equivalent") for key in FIELDS
            }
            yield dict(
                mark=pane["mark"],
                uid=uid,
                host=sql["parent"],
                surface=sql["surface"],
                construction=sql["construction"],
                material=sql["material"],
                azimuth_deg=measured["azimuth_deg"],
                area_m2=measured["area_m2"],
                opening_type=sql["declared"]["opening_type"],
                **ratings,
                source=sql["declared"]["source"],
            )
    if remaining:
        raise ValueError("Unscheduled glass in the annual model")


def schedule(room, request, engine):
    model = request["geometry"].get("energyplus_envelope")
    report = (engine or {}).get("envelope")
    if model is None and report is None:
        return {}
    if not model or not report or model["space_uid"] != room["uid"] or not engine["completion_verified"]:
        raise ValueError("A model-bound envelope needs verified annual EnergyPlus results")
    geometry = engine["geometry"]
    assemblies, layers = _opaque(model, report, geometry)
    windows = list(_windows(room, report, geometry, request["geometry"]))
    return dict(
        envelope=dict(
            assemblies=assemblies, layers=layers, windows=windows, basis=model["basis"], scope=report["scope"]
        )
    )
