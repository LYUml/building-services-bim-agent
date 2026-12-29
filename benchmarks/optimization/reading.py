"""Small offline copy of a verified example comparison. Keep native evidence in place."""

from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def attachments(cases):
    """Allow only reconciled coordination PDFs, room tables and installation records."""
    files, rows, seen = {}, [], set()

    def bind(path, digest):
        if path.casefold() in seen:
            raise ValueError("Ambiguous reading-copy filenames")
        seen.add(path.casefold())
        files[path] = digest

    for name, case in cases.items():
        if not re.fullmatch(r"[a-z0-9-]+", name):
            raise ValueError("Invalid study directory")
        for label, uid, digest in (
            (name, case["selected_id"], case.get("drawing_digest")),
            ("energy-first", case.get("energy_first", {}).get("id"), case.get("energy_first", {}).get("drawing_digest")),
        ):
            if digest:
                path = f"review/{label}/drawings.pdf"
                bind(path, digest)
                rows.append((name, uid, path, None))
        deliveries = dict(case.get("candidate_books", {}))
        if case.get("dwelling"):
            deliveries[case["selected_id"]] = case["dwelling"]
        for uid, package in sorted(deliveries.items()):
            if "book" not in package:
                continue
            directory = package["directory"]
            if not re.fullmatch(r"[A-Za-z0-9_-]+", directory) or not package.get("installation_sha256"):
                raise ValueError("Expected a local book with its installation record")
            path, rooms = f"{directory}/drawings.pdf", f"{directory}/book/rooms.csv"
            bind(path, package["book"]["digest"])
            bind(rooms, package["book"]["rooms_sha256"])
            bind(f"{directory}/installation.json", package["installation_sha256"])
            rows.append((name, uid, path, rooms))
    return files, rows


def guide(cases, rows, summary):
    lines = [
        "# 建筑机电优化 · 离线阅读包", "",
        "请先完整解压，再用浏览器打开 [方案比较](Performance.html)。所有筛选均在本地运行。",
        "每个编号只在对应的算例中有效。导出的决策文件须回到原研究目录，使用 BSA 复核。",
        "此包保留模拟结果和已绑定的协调图册。原模型、气象文件、逐时数据库及完整验算记录留在原项目。",
        "安装可行性、现场性能与施工审批仍待工程复核。文件摘要见 inventory.json。", "",
    ]
    if summary:
        lines.extend(["[附带的决策说明](Decision.pdf) 由制作者提供，未参与计算。", ""])
    if rows:
        lines.extend(["## 按原算例和编号查图", "", "| 算例 | 编号 | 协调图册 | 房间表与安装检查 |",
                      "| --- | --- | --- | --- |"])
        for name, uid, pdf, csv in rows:
            detail = "—" if not csv else f"[CSV]({csv}) · [安装记录]({pdf.rsplit('/', 1)[0]}/installation.json)"
            lines.append(f"| {name} | {uid} | [PDF]({pdf}) | {detail} |")
        lines.append("")
    if any(c.get("evaluator") == "roomair" for c in cases.values()):
        lines.extend(["## 住宅资料来源", "",
                      "Matthias Standfest et al., Archilyse AG, [Swiss Dwellings v3](https://zenodo.org/records/7788422), "
                      "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。",
                      "取建筑 14870，整理字段及平面几何，另加机电设计与模拟。层高可能采用默认值。",
                      "采用 Zurich Affoltern TMYx 2009–2023 气象作比较。原筛查分别假设两种全年固定的风速。", ""])
    hourly = [name for name, study in cases.items() if study.get("hourly") and study.get("family") == "AC026"]
    if hourly:
        lines.extend(["## 风速逐时变化时能否守住每间房的舒适底线", "",
                      "附加压力测试允许各房在每个清醒小时分别取两种风速中较差的结果。"
                      "温湿度及用电保持原样，未重新模拟风机功率或气流组织。", ""])
        for name in hourly:
            lines.append(f"* [{name} · 用电不超参照，各室至少 80% 后比较主工况舒适](Performance.html#{name}/hourly-comfort)")
        lines.append("")
    return "\n".join(lines).encode("utf8")


def write_copy(output, cases, surveys, template, summary_pdf=None):
    output = Path(output)
    root = output.parent
    digests, rows = attachments(cases)
    contents = {}
    for rel, digest in digests.items():
        file = root / rel
        if file.resolve() != file or not file.is_file():
            raise ValueError("Reading copy requires physical project files")
        data = file.read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"Changed reading-copy attachment {rel}")
        contents[rel] = data
    if summary_pdf is not None:
        pdf = Path(summary_pdf).absolute()
        if pdf.parent != root or pdf.resolve() != pdf or pdf.suffix.lower() != ".pdf" or not pdf.is_file():
            raise ValueError("Expected a sibling summary PDF")
        contents["Decision.pdf"] = pdf.read_bytes()
        if not contents["Decision.pdf"].startswith(b"%PDF-"):
            raise ValueError("Invalid summary PDF")
    reading = dict(files=sorted(digests), summary=summary_pdf is not None)
    payload = json.dumps(dict(cases=cases, surveys=surveys, reading=reading),
                         ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    contents["Performance.html"] = template.replace("<!--cases-->", payload.replace("<", r"\u003c")).encode("utf8")
    contents["验算说明.md"] = guide(cases, rows, reading["summary"])
    inventory = dict(schema="bsa.optimization-reading-copy/1", design_accepted=False,
                     studies={k: v["digest"] for k, v in cases.items()},
                     files={k: sha256(v).hexdigest() for k, v in contents.items()})
    contents["inventory.json"] = (json.dumps(inventory, sort_keys=True, indent=2) + "\n").encode("utf8")
    with ZipFile(output, mode="x") as archive:
        for name, data in sorted(contents.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    with ZipFile(output) as archive:
        if set(archive.namelist()) != set(contents) or any(archive.read(k) != v for k, v in contents.items()):
            raise ValueError("Reading copy verification failed")
