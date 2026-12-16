"""Compare the installed ventilation of two native split issues by terminal mark."""

from collections import Counter
import math

from . import outdoor_air

TITLE = "Changes to dedicated room ventilation"


def snapshot(service, annual, native):
    """Read from verified services and bind to measured room, duct and plant values."""
    vent = service.get("balanced_ventilation")
    if vent is None:
        return None
    result = {}
    zones = annual["base"]["zones"]
    summary = outdoor_air.annual(vent, annual)
    items = native["items"]
    cuts = []
    for key, route in sorted(vent["circuits"].items()):
        entry, net, duty = route["entry"], route["network"], route["duty"]
        zone = entry["zone"]
        fan, hood = entry["fan"], entry["hood"]
        cut = route["cut"]
        cuts.extend(outdoor_air.openings(route))
        sanitary = bool(entry.get("sanitary"))
        if (
            not zones[zone]["program"].get("dedicated_pair")
            or entry["terminal"] != key
            or (not sanitary and key != "V" + entry["code"] + zone[1:])
            or (sanitary and (not key.startswith("WX") or entry["code"] != "X"))
            or fan != "F" + key
            or hood != ("OA" if entry["code"] == "S" else "EA") + key
            or cut["duct"] != "B" + key
            or items[fan]["selection"] != duty["fan"]
            or abs(items[key]["airflow"] / 3.6 - route["read_lps"]) > 0.001
            or set(net["nodes"]) != {key, fan, hood}
            or set(net["ducts"]) != {"B" + key, "D" + hood}
        ):
            raise ValueError("Dedicated installation identity " + key)
        nodes = {}
        ducts = {}
        for tag, node in net["nodes"].items():
            item = items[tag]
            if math.dist(node["xyz"], item["xyz"]) > 0.0001:
                raise ValueError("Dedicated terminal or fan moved " + tag)
            nodes[tag] = dict(
                xyz=[round(x, 6) for x in item["xyz"]],
                size=node["size"],
                selection=item["selection"],
            )
        for tag, duct in net["ducts"].items():
            item = items[tag]
            if (
                abs(item["q"] / 3.6 - route["read_lps"]) > 0.01
                or abs(item["m"] - duct["m"]) > 0.0001
                or abs(item["mm"] - duct["mm"]) > 0.01
            ):
                raise ValueError("Dedicated duct changed " + tag)
            ducts[tag] = dict(m=round(item["m"], 5), mm=round(item["mm"], 3))
        result[key] = dict(
            zone=zone,
            guid=entry["guid"],
            layout=dict(
                nodes=nodes,
                ducts=ducts,
                cut=cut,
                **(
                    dict(transfer=entry["transfer"], partition=route.get("partition"))
                    if sanitary
                    else {}
                ),
            ),
            operating=dict(
                lps=round(route["read_lps"], 5),
                **{
                    k: round(duty[k], 5)
                    for k in (
                        "path_pa",
                        "balance_pa",
                        "required_pa",
                        "loaded_pa",
                        "available_pa",
                        "reserve_pa",
                        "margin_pa",
                        "clean_w",
                        "loaded_w",
                    )
                },
            ),
        )
    outdoor_air.verify_cuts(cuts, native["survey"]["air_openings"])
    return dict(circuits=result, **summary)


def compare(previous, service, annual, native, findings, *, proposal=None):
    from . import outdoor_retention

    old = snapshot(previous["service"], previous["annual"], previous["native"])
    new = snapshot(service, annual, native)
    if old is None and new is None:
        return {}
    data = dict(previous=old, current=new)
    delta = differences(data)
    if proposal and outdoor_retention.history(proposal):
        data["retention"] = outdoor_retention.verify(
            dict(data, changed=delta), proposal, bind=True
        )
    if delta["removed"]:
        findings.append(
            "Previous ventilation removed. Verify the replacement air paths."
        )
    for tag in delta["layout"]:
        if tag not in delta["flow"]:
            findings.append(tag + " installation changed at the same ventilation flow")
    return dict(ventilation=dict(**data, changed=delta))


def differences(data):
    a, b = [(data[k] or {}).get("circuits", {}) for k in ("previous", "current")]
    edits = dict(
        added=sorted(b.keys() - a.keys()),
        removed=sorted(a.keys() - b.keys()),
        layout=[],
        duty=[],
        flow=[],
        fan=[],
    )
    for k in sorted(a.keys() & b.keys()):
        x, y = a[k], b[k]
        if x["zone"] != y["zone"] or x["guid"] != y["guid"]:
            raise ValueError("Ventilation parent changed " + k)
        if x["layout"] != y["layout"]:
            edits["layout"].append(k)
        if x["operating"] != y["operating"]:
            edits["duty"].append(k)
        if x["operating"]["lps"] != y["operating"]["lps"]:
            edits["flow"].append(k)
        fan = "F" + k
        if (
            x["layout"]["nodes"][fan]["selection"]
            != y["layout"]["nodes"][fan]["selection"]
        ):
            edits["fan"].append(k)
    return edits


def labels(change):
    data = change.get("ventilation")
    if data is None:
        return {}
    delta = differences(data)
    if data["changed"] != delta:
        raise ValueError("Incorrect ventilation change list")
    pairs = Counter({key: 2 for key in change["rooms"]})
    for side in ("previous", "current"):
        record = data[side]
        if (
            record is not None
            and Counter(
                c["zone"]
                for k, c in record["circuits"].items()
                if not k.startswith("WX")
            )
            != pairs
        ):
            raise ValueError("Incomplete ventilation change inventory")
    return dict(ventilation_changed=delta)


def verify_current(change, service, annual, native):
    measured = snapshot(service, annual, native)
    if change.get("ventilation", {}).get("current") != measured:
        raise ValueError("Changed ventilation evidence on the current issue")


def rows(data):
    old, new = (data[k] for k in ("previous", "current"))
    marks = sorted(
        set((old or {}).get("circuits", {})) | set((new or {}).get("circuits", {}))
    )
    for key in marks:
        for label, record in (("Before", old), ("After", new)):
            if record is None or key not in record["circuits"]:
                continue
            v = record["circuits"][key]
            layout, duty = v["layout"], v["operating"]
            yield [
                key,
                label,
                layout["nodes"]["F" + key]["selection"],
                f"{duty['lps']:.2f}",
                f"{layout['ducts']['B' + key]['mm']:.0f}",
                f"{sum(x['m'] for x in layout['ducts'].values()):.3f}",
                f"{1000 * layout['cut']['opening_m']:.0f}",
                f"{duty['balance_pa']:.2f}",
                f"{duty['margin_pa']:.2f}",
                f"{duty['clean_w']:.2f}",
                f"{duty['loaded_w']:.2f}",
            ]


def totals(data):
    def meter(v):
        if v is None:
            return "outside scope"
        return f"{v['operating_h']} h / {v['ventilation_kwh']:.2f} kWh"

    return (
        "Ventilation fans    Before "
        + meter(data["previous"])
        + "    After "
        + meter(data["current"])
    )


def notes(data, subset):
    tags = set(r[0] for r in subset)
    for key, title in (
        ("added", "Added"),
        ("removed", "Removed"),
        ("layout", "Installation changed"),
        ("flow", "Air volume changed"),
        ("fan", "Fan type changed"),
        ("duty", "Operating point changed"),
    ):
        marks = sorted(tags.intersection(data["changed"][key]))
        yield title + "    " + (", ".join(marks) or "None")


def pages(data, page, row, txt, ink, rust):
    table = list(rows(data))
    for start in range(0, len(table), 12):
        page(
            TITLE,
            "Reopened circuits. Air in L/s, bore and cut in mm, two ducts per path in m, balance and spare in Pa, fan input in W.",
        )
        cols = [40, 99, 151, 292, 350, 398, 455, 513, 584, 654, 726]
        row(
            125,
            cols,
            [
                "Outlet",
                "Issue",
                "Fan type",
                "Air",
                "Bore",
                "Run",
                "Cut",
                "Balance",
                "Spare",
                "Clean",
                "Loaded",
            ],
            True,
        )
        subset = table[start : start + 12]
        for i, values in enumerate(subset):
            row(148 + i * 18, cols, values)
        txt(37, 381, totals(data), 11, ink, True)
        for i, line in enumerate(notes(data, subset)):
            txt(37 + (i % 2) * 382, 410 + 22 * (i // 2), line, 10, ink)
        txt(
            37,
            495,
            "Check positions, wall openings and access on M-301 onwards. See revision.json for the two sets of measured coordinates.",
            10,
            ink,
        )
        txt(
            37,
            519,
            "Fan energy is included in the simulated HVAC total. Confirm controls, balancing and field conditions.",
            10,
            rust,
        )

    if "retention" in data:
        from . import outdoor_retention

        outdoor_retention.pages(data["retention"], page, row, txt, ink, rust)


def verify_report(body, data):
    if "retention" in data:
        from . import outdoor_retention

        outdoor_retention.verify_report(body, data["retention"])
    if TITLE not in body or " ".join(totals(data).split()) not in body:
        raise ValueError("Missing ventilation change summary")
    table = list(rows(data))
    for start in range(0, len(table), 12):
        if any(
            " ".join(line.split()) not in body
            for line in notes(data, table[start : start + 12])
        ):
            raise ValueError("Missing ventilation change labels")
    for fields in table:
        if body.count(" ".join(" ".join(fields).split())) != 1:
            raise ValueError("Missing ventilation change row " + fields[0])
