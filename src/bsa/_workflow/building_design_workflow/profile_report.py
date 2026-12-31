"""State what an automatic study actually measured before showing the recommendation."""

from html import escape


def _item(tag, first, second, attrs=""):
    return (f'<{tag} {attrs} data-zh="{escape(first)}" data-en="{escape(second)}">'
            f'{escape(first)}</{tag}>')


def coordination_notice(summary):
    counts = summary["counts"]
    eligible, kept = (f"{counts[k]:,}" for k in ("eligible", "retained"))
    text = _item(
        "p", f"通过约束的 {eligible} 个组合中，图表和 CSV 保留 {kept} 个。每个省略组合都有同供源数量、"
             "初装费和各情景成本更低、用电与峰值不增加的替代方案。并列数计入全部可行组合。比较仅覆盖本次生成的路线。",
        f"Charts and CSV show {kept} of {eligible} eligible combinations. Each omitted design has a substitute "
        "with the same feed counts, lower capital and cost in every scenario, and no higher energy or peak. "
        "Ties include all eligible combinations. The comparison covers the routes generated here.",
    )
    link = _item("a", "查看替代依据", "View substitution records", 'href="dominance.json"')
    return f'<section class="panel">{text}{link}</section>\n'


def notice(summary):
    rooms = summary["room_count"]
    if summary["bundled_epw"]:
        place, en = "芝加哥示例天气", "Chicago example weather"
    else:
        place, en = "指定气象文件", "Selected weather file"
    lead = _item("summary", f"办公研究假设  ·  {rooms} 间房  ·  {place}  ·  展开查看",
                 f"Office study assumptions  ·  {rooms} rooms  ·  {en}  ·  Show details",
                 'style="cursor:pointer;color:var(--active);font-weight:650"')
    note = _item(
        "p", "房间尺寸、坐标和障碍物来自 IFC。办公作息、无窗热工边界、设备容量、灯具、用水量和价格均为研究假设。"
             "每个源点只表示预留接口。竖向管线、机房和安装条件需另行核对。",
        "Room dimensions, positions and obstacles come from the IFC. The office schedule, opaque envelope, "
        "equipment capacities, lights, water draws and prices are study assumptions. Sources reserve "
        "connection points. Vertical runs, plant rooms and site conditions require separate checks.",
    )
    links = "".join(_item("a", zh, en, f'href="{link}"') for zh, en, link in (
        ("测量与假设", "Measurements and basis", "inputs/profile.json"),
        ("热工参数", "Thermal inputs", "inputs/annual.json"),
        ("灯具网格", "Lighting grids", "inputs/optics.json"),
        ("送风方案", "Supply study", "air-study/report.html"),
        ("管线与电价", "Utilities and tariffs", "inputs/brief.json"),
    ))
    findings = summary["annual_rejections"]
    limits = ""
    if findings:
        limits = _item("p", "送风与全年评估中出现的淘汰原因。一个候选可能同时触发多个条件。",
                       "Reasons for rejection in the annual study. One design can fail several checks.")
        limits += "<ul>" + "".join(
            f"<li>{count} × {escape(label)}</li>" for label, count in
            sorted(findings.items(), key=lambda pair: (-pair[1], pair[0]))[:10]
        ) + "</ul>"
    opened = "" if summary["selected_id"] else " open"
    return (f'<details class="panel"{opened}>{lead}{note}<div class="links">{links}</div>'
            f'{limits}</details>\n')
