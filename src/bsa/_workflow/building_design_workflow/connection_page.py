"""Self-contained review of the scope and limiting pairs in the connection preflight."""

from html import escape

from bsa.mep_design.connection_limits import SERVICES
from .profile_report import _item


_STYLE = """
:root{font:15px/1.55 "Segoe UI","Microsoft YaHei UI",sans-serif;color:#173143;background:#f2f6f8}
body{width:min(92%,1100px);margin:32px auto;font-variant-numeric:tabular-nums}
header,nav{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap}
header{font-weight:650;letter-spacing:.04em;color:#136a64}
nav{justify-content:flex-start;margin:20px 0}
h1{font-size:clamp(24px,3.6vw,36px);line-height:1.2;margin:28px 0 12px}
h2{font-size:17px;margin:0 0 12px}
button,a,summary{color:#08655f;cursor:pointer}
button{background:white;border:1px solid #87afa9;border-radius:6px;padding:6px 16px}
main{display:grid;grid-template-columns:2fr 3fr;gap:16px}
section{background:white;border:1px solid #d6e3e8;border-radius:12px;padding:18px;min-width:0}
p{color:#456070;margin:8px 0 14px}
td,th{text-align:left;vertical-align:top;border-bottom:1px solid #e4ebee;padding:8px;overflow-wrap:anywhere}
table{border-collapse:collapse;width:100%;font-size:14px}th{font-size:12px;color:#536f80}
.no{color:#9c3c15;font-weight:650}
summary{font-weight:600;padding:6px 0}details{margin:12px 0}
details code{display:block;overflow-wrap:anywhere;color:#415c6a;font-size:13px}
footer{margin-top:16px}small{overflow-wrap:anywhere;color:#526b7d}
@media(max-width:860px){main{grid-template-columns:1fr}section{padding:12px}}
"""
_SCRIPT = """
let en=false;
document.querySelector("button").onclick=function(){
 en=!en;this.textContent=en?"中文":"English";document.documentElement.lang=en?"en":"zh-Hans";
 for(const item of document.querySelectorAll("[data-zh]"))item.textContent=en?item.dataset.en:item.dataset.zh;
};
"""


def _mm(value):
    return f"{value * 1000:.12g}" if value is not None else "—"


def _levels(row, separator):
    return separator.join(row["layers"][service] for service in SERVICES)


def _limit(row):
    group = row["groups"][row["limiting_groups"][0]]
    kind = _item("span", "入口", "Source") if group["kind"] == "source" else escape(group["room"])
    pair = escape(" ↔ ".join(group["limiting"]))
    label = _item("summary", "查看限制条件", "Limiting groups")
    lines = []
    for i in row["limiting_groups"]:
        item = row["groups"][i]
        location = escape(item["room"]) if item["kind"] == "terminal" else _item("span", "入口", "Source")
        lines.append(f'<b>{location}</b>')
        for key in item["limiting"]:
            box = item["witness"][key]
            coords = " → ".join(", ".join(f"{x:.9g}" for x in box[side]) for side in ("box_min_m", "box_max_m"))
            lines.append(f'<code>{escape(key)} · {escape(box["room"])} · ({coords}) m</code>')
    value = _mm(row["upper_m"]) if row["upper_m"] is not None else _item("span", "重叠", "Overlap", 'class="no"')
    return (f'<tr><td>{escape(_levels(row, " / "))}</td><td>{value}</td>'
            f'<td>{kind} · {pair}<details>{label}{"".join(lines)}</details></td></tr>')


def _check(item, names):
    if item["not_ruled_out"]:
        options = ", ".join(names[i] for i in item["not_ruled_out"])
        label = _item("td", f"待核 · {options}", f"To check · {options}")
    else:
        label = _item("td", "接驳盒已排除全部组合", "Excluded by connection boxes", 'class="no"')
    return f'<tr><td>{_mm(item["required_m"])}</td>{label}</tr>'


def render(summary, proof):
    header = _item("span", "BSA · 机电设计预检", "BSA · Service design preflight")
    title = _item("h1", "固定接驳位置的净距上限", "Clearance limits at fixed connections")
    lead = _item("p", "只检查本次输入规定的接驳预留盒。每个系统至少选一个入口，每个受服务房间各选一个末端。"
                 "预留盒源于研究假设，实际设备、插座或风口的位置仍需核实。",
                 "Each service needs at least one source and one terminal per served room. "
                 "These are assumed interface reservations. Confirm actual equipment, socket and diffuser positions.")
    intro = _item("h2", "设计要求与附加试验", "Required and additional gaps")
    names = [_levels(v, "/") for v in proof["planes"]]
    scenarios = "".join(_check(v, names) for v in proof["checks"])
    table = _item("th", "要求 mm", "Gap mm") + _item("th", "接驳盒预检", "Box screen")
    heading = _item("h2", "每组标高最宽松的限制", "Upper bounds by level combination")
    fields = "".join(_item("th", zh, en) for zh, en in (
        ("风 / 水 / 电", "Air / Water / Power"), ("上限 mm", "Cap mm"), ("限制位置", "Limiting pair")))
    planes = "".join(_limit(row) for row in proof["planes"])
    scope = _item("p", "各房间和入口分别取最有利的位置。完整路径的净距只能相等或更小。"
                  "待核仅表示这项检查尚未排除该组合。未进行布线、系统选型、全年仿真、造价或安装验收。",
                  "Rooms and sources are evaluated independently at their most favourable positions. "
                  "Actual route clearance can be smaller. Remaining choices still require routing, sizing, "
                  "annual simulation, costing and installation review.")
    tolerance = _mm(proof["tolerance_m"])
    scope += _item("p", f"判定容差 {tolerance} mm。标为重叠的组合已穷举该组全部选点，表内列举一对冲突。",
                   f"Tolerance {tolerance} mm. For each excluded level combination with unavoidable overlap, "
                   "the table shows one conflict from the complete check of the limiting group.")
    if summary["site_failures"]:
        ids = ", ".join(sorted(summary["site_failures"]))
        scope += _item("p", f"以下标高的可达性检查另有失败项，请核对原始记录。{ids}",
                       f"Separate reachability failures at {ids}. Check the linked site records.", 'class="no"')
    links = "".join(_item("a", zh, en, f'href="{path}"') for zh, en, path in (
        ("预留盒与坐标", "Box coordinates", "connection-limits.json"),
        ("逐房记录", "Room table", "connection-limits.csv"), ("输入与用量", "Inputs and duties", "summary.json")))
    layers = sorted(summary["layers"].items(), key=lambda row: (SERVICES.index(row[1]["service"]),
                                                               int(row[0][1:] or 0)))
    sites = " · ".join(f'<a href="{k}-site.json">{k}</a> {v["above_floor_m"]:.6g} m' for k, v in layers)
    legend = _item("span", "距楼面高度", "Height above floor")
    return f"""<!doctype html><html lang="zh-Hans"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>BSA · 固定接驳净距 · Connection limits</title><style>{_STYLE}</style>
<body><header>{header}<button>English</button></header>{title}{lead}<nav>{links}</nav>
<main><section>{intro}<table><thead><tr>{table}</tr></thead><tbody>{scenarios}</tbody></table>{scope}</section>
<section>{heading}<p>{legend} · {sites}</p><table><thead><tr>{fields}</tr></thead><tbody>{planes}</tbody></table>
</section></main><footer><small>IFC SHA-256 · {summary['inputs']['model_sha256']}</small></footer>
<script>{_SCRIPT}</script></body></html>""".encode("utf8")
