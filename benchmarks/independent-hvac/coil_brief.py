"""Reproduce the KIT end-office tasks using the repository's public study inputs."""

import argparse
import json
from pathlib import Path

import ifcopenshell
from ifcopenshell.util.element import get_decomposition

from check_program import read, require, sha

ROOT = Path(__file__).parent
OFFICES = {"Buero Obermueller", "Buero IL", "Buero Schmied II", "Buero Mueller I"}


def tasks(path):
    require(
        sha(path) == read(ROOT / "ifc-storey.json")["ifc_sha256"], "KIT exercise IFC"
    )
    model = ifcopenshell.open(path)
    [level] = [
        s for s in model.by_type("IfcBuildingStorey") if s.Name == "1. Obergeschoss"
    ]
    rooms = {s.LongName: s for s in get_decomposition(level) if s.is_a("IfcSpace")}
    require(len(rooms) == 22 and OFFICES <= rooms.keys(), "KIT development schedule")
    b = read(ROOT / "shared-air.json")
    air = b.pop("shared_air")
    a = read(ROOT / "annual-settings.json")
    air.update(electric_trim=a["electric_trim"], coil_bypass=a["coil_bypass"])
    air.update(read(ROOT / "paired-air.json"))
    b["ifc"]["scope"].update(
        storey=level.Name,
        match="full",
        uses={s: "OFFICE" for s in sorted(OFFICES)},
        exclude={
            s: "Separate system outside this installation study"
            for s in sorted(rooms.keys() - OFFICES)
        },
    )
    b["scope"] = (
        "Selected end offices. Test direct splits or, if they cannot fit, shared supply and general exhaust under the same room programme. Other spaces retain separate systems."
    )
    catalogue = read(ROOT.parent / "exposure/brief.json")
    for name in (
        "devices",
        "products",
        "equipment_columns",
        "cooling_speeds_lps",
        "references",
    ):
        b[name] = catalogue[name]
    split = read(ROOT.parent / "split-system/brief.json")
    inlet = read(ROOT / "direct-ventilation.json")
    inlet.update(
        source="Study. Allow 20 mm axial hood travel and a 3 m fan offset option. Grilles 0.36 m in. Check support, site rights and field trim.",
        hood_tolerance_m=0.02,
    )
    inlet["system"].update(fan_offsets_m=[1.3, 1.8, 2.45, 2.9, 3.0], room_offset_m=0.36)
    b["split"] = dict(
        split["split"],
        drain_grade=0.012,
        noise_note="Screening study at nearest points on windows across every surveyed level. Verify operation, orientation, background and access.",
        basis="Development. Use the project service strip, proposed openings and exterior support as study assumptions.",
        station_pitch_mm=100,
        axis_step_deg=15,
        platforms_m=[0.9, 1.5, 2.0],
        setout_tolerance_m=0.02,
        all_storeys=True,
        whole_window=True,
        window_head_study=dict(
            basis="assumption",
            source="Development. Check the lintels before approving 20 mm installation travel.",
            min_gap_m=0.02,
        ),
        low_tap_reach=True,
        low_fan_network=True,
        parallel_service=dict(
            basis="assumption",
            source="Development study. Permit equal load sharing on matched indoor units in one mixed room. Check synchronisation and individual control on site.",
            max_units_per_room=2,
        ),
        balanced_ventilation=inlet,
    )
    b.update(
        tmra=split["tmra"],
        tmra_columns=catalogue["tmra_columns"],
        simulation=a["simulation"],
        shared_alternative=dict(
            basis="assumption",
            source="Study permits shared supply and extract if a split cannot fit the room or clear the facade.",
            shared_air=air,
        ),
    )
    yield "office-four.json", json.dumps(b, indent=2)
    key = "a" + str(rooms["Buero IL"].id())
    b["room_program"]["rooms"][key] = dict(
        people=6,
        source="Development change. Provide two extra desks in the largest office in scope, from four to six people.",
    )
    yield "office-change-order.json", json.dumps(b, indent=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ifc", type=Path)
    args = parser.parse_args()
    for task, raw in tasks(args.ifc):
        output = args.ifc.parent / task
        with output.open("x", encoding="utf-8", newline="\r\n") as f:
            f.write(raw)
        print(task, sha(output))
