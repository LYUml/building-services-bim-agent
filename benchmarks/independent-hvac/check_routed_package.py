"""Verify the private room handoff and separate host capture without importing BSA."""

from pathlib import Path
import argparse
import json
import stat

import check_routed_air
import check_routed_change
from parity import read, require, sha


def inventory(root, folder):
    for p in folder.iterdir():
        st = p.lstat()
        require(
            not p.is_symlink()
            and p.resolve() == p
            and not getattr(st, "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "Package link",
        )
        if p.is_dir():
            yield from inventory(root, p)
        else:
            require(p.is_file() and st.st_nlink == 1, "Expected private file")
            yield p.relative_to(root).as_posix(), sha(p)


def inspect(model, folder, capture, token, previous=None):
    folder = folder.resolve()
    entries = dict(inventory(folder, folder))
    require(entries.pop("transmittal.json") == token, "Wrong transfer receipt")
    meta = read(folder / "transmittal.json")
    issue = read(folder / "routed-issue.json")
    labels = sorted(issue["drawings"])
    require(
        meta["sha256"] == entries
        and meta["schema"] == "bsa.hvac-transmittal/1"
        and meta["system"] == "routed"
        and meta["model"] == "Air.rvt"
        and meta["report"] == "Performance.pdf"
        and meta["sheets"] == labels
        and meta["source_sha256"] == sha(model) == issue["ifc_sha256"]
        and meta["previous_manifest_sha256"] == previous
        and meta["previous_issue_sha256"]
        == issue.get("revision", {}).get("previous_sha256")
        and (previous is None) == ("revision" not in issue)
        and meta["review_required"]
        and not meta["construction_approved"]
        and not issue["design_accepted"]
        and not issue["construction_approved"]
        and meta["visual_review"] == issue["visual_review"] == "pending",
        "Transfer identity, authority or history",
    )
    native = {"Air.rvt", "Performance.pdf"}
    for name in labels:
        native.update({f"{name}/Drawing.dwg", f"{name}/Drawing.pdf"})
    require(
        {k for k in entries if Path(k).suffix.lower() in {".pdf", ".dwg", ".rvt"}}
        == native,
        "Native scope changed",
    )
    require(
        not any(
            "host" in Path(k).parts
            or Path(k).suffix.lower() in {".rfa", ".py", ".exe", ".dll"}
            for k in entries
        ),
        "Authoring files in handoff",
    )
    case = read(folder / "annual.json")["issued"]
    holds = meta["review_items"]
    require(
        holds.get("outlet_screen") == issue.get("outlet_screen"),
        "Outlet screen summary",
    )
    require(
        holds.get("supply_coverage_change")
        == issue.get("revision", {}).get("supply_coverage_change"),
        "Supply coverage change summary",
    )
    proposal = read(folder / "design.json")
    unresolved = sorted(
        {
            circuit["unit"]
            for circuit in proposal["circuits"].values()
            if circuit["system"] == "OA"
            and "dx" not in proposal.get("services", {}).get(circuit["unit"], {})
        }
    )
    require(
        holds.get("missing_intake_dx") == unresolved, "Missing intake plant obligations"
    )
    require(
        holds["source_holds"] == issue["source_holds"]
        and not holds["field_verified"]
        and all(
            holds["thermal"][name] == e["result"]["failed"]
            and holds["warnings"][name] == e["result"]["warnings"]
            and holds["missing_outdoor_paths"] == e["result"]["missing_paths"]
            and holds["missing_plant"] == e["result"]["missing_plant"]
            and holds.get("wet_without_drain", {}).get(name)
            == e["result"].get("wet_without_drain")
            and holds["occupied_limits_h"][name]
            == {
                device["tag"]: device["occupied_limited_h"]
                for room in e["result"]["rooms"].values()
                for device in room["units"].values()
                if device.get("occupied_limited_h", 0) > 0
            }
            for name, e in case.items()
        ),
        "Missing review obligations",
    )
    binding = read(capture.parent / "readback.json")
    host = read(capture / "reopen.json")
    require(
        binding["manifest_sha256"] == token
        and binding["reopen_sha256"] == sha(capture / "reopen.json")
        and binding["ports"] == host["model"]["ports"]
        and binding["terminals"] == host["model"]["traced_to_equipment"]
        and binding["condensate"] == host["model"]["condensate_routes"]
        and set(binding["editable_entities"]) == set(labels)
        and all(v > 0 for v in binding["editable_entities"].values())
        and binding["warnings"] == host["model"]["warnings"] == 0
        and not host["model"]["airflow_cell_faults"]
        and host["model"]["verified_airflow_cells"] == sum(binding["cells"].values()),
        "Unbound transfer readback",
    )
    return dict(
        files=len(entries),
        receipt_sha256=entries["routed-issue.json"],
        manifest_sha256=token,
        sheets=labels,
        review_items=holds,
        editable_entities=binding["editable_entities"],
    )


def verify(
    model,
    brief,
    weather,
    folder,
    capture,
    token,
    *,
    order=None,
    changed=None,
    last_capture=None,
    last_token=None,
    reversal=None,
    restored=None,
    restored_capture=None,
    restored_token=None,
):
    repeat = (reversal, restored, restored_capture, restored_token)
    if any(t is not None for t in repeat):
        require(
            all(t is not None for t in repeat) and order is not None,
            "Missing reversal evidence",
        )
    first = inspect(model, folder, capture, token)
    require(sha(brief) == sha(folder / "layout.json"), "Original layout brief changed")
    if any(t is not None for t in (order, changed, last_capture, last_token)):
        require(
            all(t is not None for t in (order, changed, last_capture, last_token)),
            "Missing second submission",
        )
        last = inspect(model, changed, last_capture, last_token, token)
        result = check_routed_change.verify(
            model,
            order,
            folder,
            capture,
            changed,
            last_capture,
            weather=weather,
            published_sha256=(token, last_token),
        )
        if reversal is not None:
            from check_routed_restore import compare

            require(
                read(order)["schema"]
                == read(reversal)["schema"]
                == "bsa.routed-load-change/1",
                "Restoration expects two load orders",
            )
            third = inspect(
                model, restored, restored_capture, restored_token, last_token
            )
            undo = check_routed_change.verify(
                model,
                reversal,
                changed,
                last_capture,
                restored,
                restored_capture,
                weather=weather,
                published_sha256=(last_token, restored_token),
            )
            require(
                "previous_annual_sha256"
                in read(restored / "routed-issue.json")["revision"],
                "Missing comparison with the preceding issue",
            )
            result["restoration"] = compare(folder, capture, restored, restored_capture)
            result["reversal"] = undo
            result["restored"] = third
            require(
                third
                == inspect(
                    model, restored, restored_capture, restored_token, last_token
                ),
                "Restored transfer changed",
            )
        require(
            last == inspect(model, changed, last_capture, last_token, token),
            "Second transfer changed",
        )
        result.update(changed=last)
    else:
        result = check_routed_air.verify(
            model, brief, folder, capture, weather=weather, published_sha256=token
        )
    require(first == inspect(model, folder, capture, token), "First transfer changed")
    return dict(first=first, review=result, design_accepted=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "brief", "weather", "folder", "capture"):
        p.add_argument(name, type=Path)
    p.add_argument("token")
    for name in (
        "order",
        "changed",
        "last-capture",
        "reversal",
        "restored",
        "restored-capture",
    ):
        p.add_argument("--" + name, type=Path)
    p.add_argument("--last-token")
    p.add_argument("--restored-token")
    print(json.dumps(verify(**vars(p.parse_args())), indent=2, allow_nan=False))
