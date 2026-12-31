"""Publish stricter clearance trials separately from the issued design decision."""

from html import escape

from bsa.mep_design import clearance_study
from bsa.system_design import evidence
from .profile_report import _item


def _row(trial):
    choice = trial["selection"] or {}
    nearest = trial.get("reservation_check") or {}
    return dict(required_m=trial["required_m"], status=trial["status"],
                eligible=trial.get("counts", {}).get("eligible"), air=choice.get("air"),
                water=choice.get("water"), power=choice.get("power"),
                minimum_gap_m=nearest.get("minimum_gap_m"),
                closest=" / ".join(nearest.get("closest", [])), annual_job=choice.get("annual_job"),
                electricity_kwh=choice.get("electricity_kwh"), peak_electric_kw=choice.get("peak_electric_kw"),
                initial_cost=choice.get("initial_cost"), life_cycle_cost=choice.get("life_cycle_cost"),
                max_regret=choice.get("max_regret"))


def publish(folder, brief, summary, join, decision, verify):
    record = clearance_study.evaluate(brief, join, decision)
    record.update(currency=summary["currency"], period_years=summary["period_years"])
    evidence.record(folder / "clearance-study.json", record, verify)
    rows = [_row(item) for item in record["trials"]]
    evidence.table(folder / "clearance-study.csv", rows, verify)
    return dict(trials=rows, evidence="clearance-study.json", table="clearance-study.csv",
                tolerance_m=record["tolerance_m"], design_accepted=False)


def _cells(row):
    def cell(text):
        return "<td>" + escape(text) + "</td>"

    cells = cell(f'{row["required_m"] * 1000:.12g}')
    cells += cell(f'{row["eligible"]:,}' if row["eligible"] is not None else "—")
    if row["status"] == "candidate":
        cells += cell(f'{row["minimum_gap_m"] * 1000:.12g}') + cell(row["closest"])
        cells += cell(f'{row["life_cycle_cost"]:,.2f}') + cell(f'{row["electricity_kwh"]:,.2f}')
        cells += cell(" / ".join(row[k] for k in ("air", "water", "power")))
    else:
        labels = {
            "no_eligible_annual_design": ("全年评估无可用方案", "No eligible annual design"),
            "no_coordinated_choice": ("没有可协调的组合", "No coordinated choice"),
            "over_capital_budget": ("协调组合均超预算", "All coordinated choices exceed budget"),
        }
        cells += _item("td", *labels[row["status"]], 'colspan="5"')
    return f"<tr>{cells}</tr>"


def notice(summary):
    record = summary["clearance_study"]
    title = _item("summary", "加大专业间净距会改变方案吗？", "How does a larger service gap change the design?",
                  'style="cursor:pointer;color:var(--active);font-weight:650"')
    note = _item(
        "p", "第一行为本次设计要求。其余各行在相同路线库、负荷和预算下重新选解。"
             "净距按预留外廓计算。附加结果仅用于比较，未另出模型。价格情景的最低成本逐档重算。",
        "The first row uses the design requirement. Each trial repeats selection with the original routes, "
        "loads and budget. Gaps refer to reserved volumes. Additional trials are diagnostics without issued "
        "models. Each trial recomputes the minimum cost in every price case.",
    )
    unit = summary["currency"]
    headers = "".join(_item("th", zh, en) for zh, en in (
        ("要求 mm", "Required mm"), ("可行组合", "Eligible"), ("最小净距 mm", "Min gap mm"),
        ("最近构件", "Closest pair"), ("基准现值 " + unit, "Reference PV " + unit),
        ("年购电 kWh", "Import kWh/yr"), ("风 / 水 / 电", "Air / Water / Power")))
    rows = "".join(_cells(row) for row in record["trials"])
    links = _item("a", "逐档核验", "Trial evidence", 'href="clearance-study.json"')
    links += _item("a", "下载净距表", "Clearance CSV", 'href="clearance-study.csv"')
    return (f'<details class="panel">{title}{note}<div style="overflow-x:auto"><table><thead><tr>{headers}'
            f'</tr></thead><tbody>{rows}</tbody></table></div><div class="links">{links}</div></details>\n')
