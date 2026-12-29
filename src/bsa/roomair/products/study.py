"""Engineering assumptions shared by candidate selection and independent readback."""

from math import isfinite


def pressure(path, rho, limit_pa):
    """Budget at the selected flow. Stress increments are hypotheses, not component data."""
    v = path["velocity_ms"]
    loss = path["external_pa"]
    if not all(isfinite(x) and x > 0 for x in (v, loss, rho, limit_pa)):
        raise ValueError("Expected positive finite path quantities")
    head = rho * v * v / 2
    spare = limit_pa - loss
    return dict(
        duty_pa=loss,
        target_pa=limit_pa,
        dynamic_pa=head,
        spare_pa=spare,
        additional_k_at_limit=spare / head,
        assumed_extra_loss=[
            dict(add_pa=x, margin_pa=spare - x, within_target=x <= spare) for x in (2, 5, 10)
        ],
        filter_and_transitions_verified=False,
    )


def margins(required, cooling, heating):
    """Compare individual tabulated outputs to project loads, without fitting a curve."""

    def row(keys, values):
        return dict(zip(keys, values, strict=True))

    cooling_rows = [
        dict(
            outdoor_db_c=a,
            indoor_db_c=b,
            indoor_wb_c=c,
            capacity_w=row(("cooling_w", "sensible_w", "latent_w"), (t, s, t - s)),
        )
        for a, b, c, t, s in cooling
    ]
    heating_rows = [dict(outdoor_db_c=a, indoor_db_c=b, capacity_w=dict(heating_w=h)) for a, b, h in heating]
    least = {
        k: min(t["capacity_w"][k] for t in cooling_rows + heating_rows if k in t["capacity_w"]) - v
        for k, v in required.items()
    }
    return dict(
        cooling=cooling_rows,
        heating=heating_rows,
        minimum_margin_w=least,
        all_samples_meet_load=all(v >= 0 for v in least.values()),
        site_capacity_verified=False,
    )
