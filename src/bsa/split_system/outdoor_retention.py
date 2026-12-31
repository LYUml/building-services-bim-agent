"""Retain measured ventilation branches during an IFC revision.

Each choice is a fully sized room-to-hood installation. Optimisation can
only select from candidates cleared by the current geometry and pressure
checks. Unchanged airflow does not exempt a branch from any check.
"""

from collections import defaultdict
from itertools import combinations
import math

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix
from scipy.spatial.distance import cdist

from bsa.plant import service_clearance
from . import hood_allowance, sound


def reference(prior):
    if not prior:
        return None
    return {
        k: dict(
            zone=c["zone"],
            guid=c["guid"],
            lps=c["operating"]["lps"],
            layout=c["layout"],
        )
        for k, c in sorted(prior["circuits"].items())
    }


def history(proposal):
    repair = (proposal.get("balanced_ventilation") or {}).get("retention")
    if repair is not None:
        if not proposal.get("revision", {}).get("previous_issue_sha256"):
            raise ValueError("Installation retention requires a verified revision")
        return repair["prior"]


def plan_layout(c):
    e = c["entry"]
    net = c["network"]
    return dict(
        nodes={
            k: dict(
                xyz=[round(x, 6) for x in n["xyz"]],
                selection=n["selection"],
                size=n["size"],
            )
            for k, n in net["nodes"].items()
        },
        ducts={
            k: dict(mm=round(d["mm"], 3), m=round(d["m"], 5))
            for k, d in net["ducts"].items()
        },
        cut=c["cut"],
        **(
            dict(transfer=e["transfer"], partition=c.get("partition"))
            if e.get("sanitary")
            else {}
        ),
    )


def changes(prior, circuits):
    return sorted(
        k
        for k, c in circuits.items()
        if k in prior and plan_layout(c) != prior[k]["layout"]
    )


def lengths(c):
    runs = c["network"]["ducts"].values()
    return math.fsum(d["m"] for d in runs), math.fsum(
        math.pi * d["m"] * d["mm"] / 1000 for d in runs
    )


def reuse(prior, c):
    """An identical opening may still need a different hood, fan and grille."""
    here = c["cut"]
    return next(
        (
            k
            for k, row in prior.items()
            if row["guid"] == c["entry"]["guid"]
            and all(
                row["layout"]["cut"][field] == here[field]
                for field in ("guid", "axis", "centre_m", "depth_m", "opening_m")
            )
        ),
        None,
    )


def summary(prior, selection):
    paths = selection["circuits"]
    touched = changes(prior, paths)
    return dict(
        changed=touched,
        matching_cuts={k: mark for k, c in paths.items() if (mark := reuse(prior, c))},
        same_lps=[
            k for k in touched if prior[k]["lps"] == round(paths[k]["entry"]["lps"], 5)
        ],
        duct_m=round(math.fsum(lengths(c)[0] for c in paths.values()), 6),
        skin_m2=round(math.fsum(lengths(c)[1] for c in paths.values()), 6),
        bound_dba=round(hood_allowance.governing(selection["noise"])["worst_dba"], 6),
    )


def loads(groups, plant, nearest, cfg):
    """Add power at each individual window. Include the full hood travel."""
    travel = cfg["balanced_ventilation"].get("hood_tolerance_m", 0)

    def power(xyz, lwa, shift=0):
        d = np.linalg.norm(nearest(xyz) - xyz, axis=1) - shift
        if np.min(d) < cfg["far_field_m"] - 1e-8:
            raise ValueError("Receiver too close for ventilation retention")
        return cfg["directivity"] * 10 ** ((lwa - sound.divergence_attenuation(d)) / 10)

    fixed = sum(power(n["xyz"], n["cooling_lwa"]) for n in plant.values())

    def contribution(c):
        e = c["entry"]
        nodes = c["network"]["nodes"]
        return sum(
            power(
                nodes[e[q]]["xyz"], c["duty"][q + "_lwa"], travel if q == "hood" else 0
            )
            for q in ("fan", "hood")
        )

    return np.array(
        [contribution(c) for values in groups.values() for c, _ in values]
    ).T, fixed


def conflicts(groups, air):
    """Compress complete mutually excluded rectangles across two one-of-N groups."""
    from .outdoor_air import point

    def positions(v, key):
        return np.asarray([point(c, key)[:2] for c, _ in v])

    locations = {
        k: (positions(g, "terminal"), positions(g, "hood"), g[0][0]["entry"]["code"])
        for k, g in groups.items()
    }
    for a, b in combinations(groups, 2):
        u, v, side = locations[a]
        x, y, other = locations[b]
        for start in range(0, len(u), 256):
            bad = cdist(u[start : start + 256], x) < air["terminal_spacing_m"]
            if side != other:
                bad |= (
                    cdist(v[start : start + 256], y) < air["minimum_weather_spacing_m"]
                )
            same = defaultdict(list)
            for i, r in enumerate(bad, start):
                if r.any():
                    same[tuple(np.flatnonzero(r))].append(i)
            for right, left in same.items():
                yield a, left, b, right


def obstruction(prior, key, groups, air):
    """Explain an unavailable retained station without claiming continuous infeasibility."""
    from .outdoor_air import point

    old = prior[key]
    candidates = [c for c, _ in groups[key] if plan_layout(c) == old["layout"]]
    if not candidates:
        return dict(reason="no_match", examined=len(groups[key]))
    c = candidates[0]
    for kind, criterion in (
        ("hood", "minimum_weather_spacing_m"),
        ("terminal", "terminal_spacing_m"),
    ):
        for peer, values in groups.items():
            if key == peer or (
                kind == "hood" and c["entry"]["code"] == values[0][0]["entry"]["code"]
            ):
                continue
            maximum = max(
                math.dist(point(c, kind)[:2], point(other, kind)[:2])
                for other, _ in values
            )
            if maximum < air[criterion]:
                return dict(
                    reason=kind,
                    peer=peer,
                    maximum_m=round(maximum, 6),
                    required_m=air[criterion],
                    examined=len(values),
                )
    if c["entry"]["code"] == "X":
        from .outdoor_air import separate

        intake = "VS" + c["entry"]["zone"][1:]
        if intake in groups:
            eligible = [p for p, _ in groups[intake] if separate(c, p, air)]
            if not eligible:
                return dict(
                    reason="paired", intake=intake, examined=len(groups[intake])
                )
            for peer, values in groups.items():
                if peer in (key, intake) or values[0][0]["entry"]["code"] != "X":
                    continue
                if not any(separate(p, z, air) for p in eligible for z, _ in values):
                    return dict(
                        reason="shared",
                        intake=intake,
                        peer=peer,
                        examined=len(eligible),
                    )
    return dict(reason="joint", examined=len(groups[key]))


def solve(
    groups, prior, initial, air, plant, nearest, cfg, finish, *, limit_length=False
):
    """Minimise same-duty edits, then all edits, then duct length, skin and peak sound."""
    from .outdoor_air import separate

    groups = dict(sorted(groups.items()))
    before = summary(prior, initial)
    cap = 10 ** (
        min(cfg["window_dba"], hood_allowance.governing(initial["noise"])["worst_dba"])
        / 10
    )
    watts, fixed = loads(groups, plant, nearest, cfg)
    by = {}
    pairs = []
    n = len(groups)
    cost = []
    lengths_m = []
    skin = []
    for key, variants in groups.items():
        by[key] = np.arange(len(pairs), len(pairs) + len(variants))
        pairs.extend(variants)
        for c, _ in variants:
            e = c["entry"]
            old = prior.get(key)
            if old and (e["zone"] != old["zone"] or e["guid"] != old["guid"]):
                raise ValueError("Ventilation branch identity changed " + key)
            edit = bool(old and plan_layout(c) != old["layout"])
            same_flow = int(edit and old["lps"] == round(e["lps"], 5))
            cost.append(
                (same_flow * (n + 1) + int(edit)) * (n + 1)
                + int(reuse(prior, c) is None)
            )
            length, area = lengths(c)
            lengths_m.append(length)
            skin.append(area)
    count = len(pairs)
    # Total tie-break cost is strictly below one change. Normalise the
    # lengths and areas against the same sampled option pool for all solves.
    score = np.array(cost, dtype=float)
    for values in (lengths_m, skin):
        denom = math.fsum(max(values[j] for j in js) for js in by.values())
        score += 0.45 * np.asarray(values) / denom
    rows, cols, low, high = [], [], [], []

    def constraint(indices, lower=-np.inf):
        rows.extend([len(low)] * len(indices))
        cols.extend(indices)
        low.append(lower)
        high.append(1)

    for indices in by.values():
        constraint(indices, 1)
    for a, left, b, right in conflicts(groups, air):
        constraint([*by[a][left], *by[b][list(right)]])
    spacing = len(low) - n
    # The last variable bounds the maximum fraction of the initial window
    # power. All cooling units remain fixed during this ventilation step.
    window = LinearConstraint(
        np.column_stack([watts / cap, -np.ones(len(watts))]), -np.inf, -fixed / cap
    )
    active = [window]
    if limit_length:
        active.append(
            LinearConstraint(np.r_[lengths_m, 0], -np.inf, before["duct_m"] + 1e-6)
        )
    floor = len(low)
    for iteration in range(1, 65):
        matrix = coo_matrix(
            (np.ones(len(rows)), (rows, cols)), shape=(len(low), count + 1)
        ).tocsc()
        result = milp(
            np.r_[score, 0.001],
            integrality=np.r_[np.ones(count), 0],
            bounds=Bounds(0, 1),
            constraints=[LinearConstraint(matrix, low, high), *active],
            options={"mip_rel_gap": 0.0},
        )
        if not result.success or not np.isfinite(result.mip_dual_bound):
            raise ValueError("No verified installation minimum")
        selected = np.flatnonzero(result.x[:count] > 0.5)
        paths = {pairs[i][0]["entry"]["terminal"]: pairs[i][0] for i in selected}
        if len(selected) != n or paths.keys() != groups.keys():
            raise ValueError("Incomplete installation solution")
        # Add exact exclusions for any selected three-dimensional conflict.
        # A feasible optimum of this relaxation is also optimal with all
        # such exclusions, since they can only remove choices.
        start = len(low)
        for i, j in combinations(selected, 2):
            a, parts = pairs[i]
            b, other = pairs[j]
            if not separate(a, b, air) or service_clearance.blocked(
                [s[1:] for s in parts], other, air["clearance_m"], None
            ):
                constraint([i, j])
        if start != len(low):
            continue
        chosen = finish(paths)
        after = summary(prior, chosen)
        if (len(after["same_lps"]), len(after["changed"])) > (
            len(before["same_lps"]),
            len(before["changed"]),
        ) or after["bound_dba"] > before["bound_dba"] + 1e-5:
            raise ValueError("Ventilation changes exceed the first feasible layout")
        if not limit_length and after["duct_m"] > before["duct_m"] + 1e-6:
            shorter = solve(
                groups,
                prior,
                initial,
                air,
                plant,
                nearest,
                cfg,
                finish,
                limit_length=True,
            )
            shorter["retention"]["longer_alternative"] = after
            return shorter
        return dict(
            chosen,
            retention=dict(
                prior=prior,
                initial=before,
                selected=after,
                alternatives=count,
                spacing_constraints=spacing,
                solid_conflicts=len(low) - floor,
                solves=iteration,
                minimum_same_flow_changes=len(after["same_lps"]),
                reasons={
                    k: obstruction(prior, k, groups, air) for k in after["changed"]
                },
                scope="Sampled straight routes at fixed cooling equipment and donor assignment. Verify altered openings and airflow on site.",
            ),
        )
    raise ValueError("Installation conflict search limit")


def verify(data, proposal, *, bind=False):
    """Bind the optimisation input and chosen installations to both native snapshots."""
    prior = history(proposal)
    if not prior:
        if "retention" in data:
            raise ValueError("Ventilation comparison lacks a proposal")
        return
    vent = proposal["balanced_ventilation"]
    record = vent["retention"]
    current = data["current"]
    chosen = summary(prior, vent)
    if (
        prior != reference(data["previous"])
        or chosen != record["selected"]
        or chosen["changed"] != data["changed"]["layout"]
        or chosen["same_lps"]
        != sorted(set(data["changed"]["layout"]) - set(data["changed"]["flow"]))
        or current["circuits"].keys() != vent["circuits"].keys()
        or any(
            plan_layout(c) != current["circuits"][k]["layout"]
            for k, c in vent["circuits"].items()
        )
    ):
        raise ValueError("Installation comparison differs from the two issues")
    if record["minimum_same_flow_changes"] != len(chosen["same_lps"]) or record[
        "reasons"
    ].keys() != set(chosen["changed"]):
        raise ValueError("Incorrect ventilation retention counts")
    proof = {k: v for k, v in record.items() if k != "prior"}
    if not bind and data.get("retention") != proof:
        raise ValueError("Ventilation retention evidence changed")
    return proof


TITLE = "Ventilation routes and retained wall openings"
NOTE = "A matching cut has the same wall, centre, depth and size. Confirm new fan direction, hoods and grilles at reassigned openings."


def comparisons(proof):
    for k, label in (
        ("initial", "First feasible"),
        ("longer_alternative", "Longer option"),
        ("selected", "Issued"),
    ):
        if k in proof:
            s = proof[k]
            yield [
                label,
                str(len(s["changed"])),
                str(len(s["same_lps"])),
                str(len(s["matching_cuts"])),
                f"{s['duct_m']:.3f}",
                f"{s['skin_m2']:.3f}",
                f"{s['bound_dba']:.3f}",
            ]


def reasons(proof):
    for tag, r in sorted(proof["reasons"].items()):
        if r["reason"] in ("hood", "terminal"):
            action = f"Prior {r['reason']} to {r['peer']} at most {r['maximum_m']:.3f} m. Need {r['required_m']:.3f} m with allowances."
        elif r["reason"] == "no_match":
            action = "No matching installation passed the individual checks in the sampled set."
        elif r["reason"] == "paired":
            action = f"Keeping this exhaust leaves no separated intake position for {r['intake']}."
        elif r["reason"] == "shared":
            action = f"No {r['intake']} intake clears both this prior exhaust and {r['peer']} in the sampled set."
        elif (
            "longer_alternative" in proof
            and tag not in proof["longer_alternative"]["changed"]
        ):
            action = "The longer option keeps this installation but exceeds the first feasible duct length."
        else:
            action = "Changed in the joint layout. A move of this specific branch may have alternatives."
        original = proof["selected"]["matching_cuts"].get(tag)
        yield [tag, original or "New", action]


def headline(proof):
    return (
        f"{proof['alternatives']} eligible branches    /    "
        f"{proof['minimum_same_flow_changes']} minimum same-flow changes with the issued length and sound limits"
    )


def pages(proof, page, row, txt, ink, rust):
    notes = list(reasons(proof))
    for start in range(0, max(1, len(notes)), 7):
        page(
            TITLE,
            "Edits compare with the previous issue. All options use current duties. Straight duct surface excludes fittings and supports.",
        )
        x = [40, 193, 280, 387, 491, 600, 704]
        row(
            113,
            x,
            [
                "Option",
                "Edits",
                "Same flow",
                "Cuts kept",
                "Duct m",
                "Skin m2",
                "Peak dBA",
            ],
            True,
        )
        for i, values in enumerate(comparisons(proof)):
            row(138 + i * 20, x, values)
        txt(37, 216, headline(proof), 10, ink, True)
        txt(
            37,
            239,
            "Keep the first feasible length and sound as upper limits. Then minimise same-flow changes, all changes and altered exterior cuts.",
            10,
        )
        x = [40, 112, 205]
        row(278, x, ["Mark", "Prior cut", "Reason for changing the installation"], True)
        for i, values in enumerate(notes[start : start + 7]):
            row(302 + i * 21, x, values)
        txt(
            37,
            466,
            "Prior cut identifies the former branch at the same opening. A reassignment still counts as an edit.",
            10,
        )
        txt(37, 490, proof["scope"], 10)
        txt(37, 514, NOTE, 10, rust, True)


def verify_report(body, proof):
    for value in [
        TITLE,
        headline(proof),
        NOTE,
        proof["scope"],
        *(" ".join(r) for r in [*comparisons(proof), *reasons(proof)]),
    ]:
        if " ".join(value.split()) not in body:
            raise ValueError("Missing retention evidence " + value)
