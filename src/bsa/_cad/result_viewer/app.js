"use strict"
const el = (id) => document.getElementById(id)
const put = (id, value) => {
  el(id).textContent = value
}
const rows = JSON.parse(el("records").textContent)
const unique = (key) => [...new Set(rows.map((p) => p.field[key]))]
const cases = unique("case"),
  metrics = unique("metric")
let zh = navigator.language.startsWith("zh")
const t = (en, cn) => (zh ? cn : en)
const words = {
  product: ["Building performance", "建筑性能"],
  title: ["Daylight review", "采光分析复核"],
  print: ["Print", "打印"],
  mean: ["Area-weighted mean", "面积加权平均值"],
  sensor: ["Selected sensor", "所选测点"],
  baseline: ["Baseline", "基准方案"],
  alternative: ["Alternative", "对比方案"],
  "daylight-factor": ["Daylight factor", "采光系数"],
  "daylight-autonomy": ["Daylight autonomy", "采光达标时间占比"],
  "direct-hours": ["Direct exposure", "直射超限时数"],
  hint: [
    "Hover to inspect a cell. Select to pin. Use the arrow keys to move, or Esc to unpin.",
    "点击网格固定测点。可用方向键移动，按 Esc 取消固定。",
  ],
}
const word = (key) => (words[key] ? t(...words[key]) : key)
const fmt = (x, n = 2) =>
  Number(x).toLocaleString("en-US", { maximumFractionDigits: n, minimumFractionDigits: n })
const short = (x) => Number(x).toLocaleString("en-US", { maximumFractionDigits: 2 })
const reading = (x, unit) => fmt(x, unit === "h" ? 0 : 2) + " " + unit
const span = (text, tag = "span") => {
  const item = document.createElement(tag)
  item.textContent = text
  return item
}
let page = rows[0],
  pinned = false,
  selected,
  mark
/*PLAN*/

function select(sensor, action) {
  if (pinned && action === "hover") return
  if (action === "select") pinned = !(pinned && selected === sensor)
  if (action === "pin") pinned = true
  selected = sensor
  const cell = page.cells.find((r) => r.sensor === sensor)
  mark(cell)
  const { units, metric } = page.field
  put("unlock", pinned ? t("Unpin", "取消固定") : t("Pin point", "固定测点"))
  el("unlock").setAttribute("aria-pressed", pinned)
  put("sensor", cell.sensor)
  put("reading", reading(cell.value, units))
  const base = rows.find((p) => p.field.metric === metric && p.field.case !== page.field.case)
  const other = base?.cells.find(
    (c) => c.sensor === sensor && c.xyz.every((v, i) => Math.abs(v - cell.xyz[i]) <= 1e-6),
  )
  if (other) {
    const diff = (other.value - cell.value) * (page.field.case === "baseline" ? 1 : -1)
    const unit = units === "h" ? "h" : t("pp", "个百分点")
    const digits = units === "h" ? 0 : Math.abs(diff) < 0.01 ? 4 : 2
    const amount =
      Math.abs(diff) > 0 && Math.abs(diff) < 0.0001
        ? "|Δ| < 0.0001"
        : (diff > 0 ? "+" : "") + fmt(diff || 0, digits)
    put("other", t("Alternative − baseline  ", "对比方案 − 基准  ") + amount + " " + unit)
  } else {
    put("other", cell.value > page.field.display_maximum ? t("Above colour scale", "超出色标范围") : "")
  }
  const detail = el("detail")
  detail.replaceChildren()
  const add = (name, value) => detail.append(span(name, "dt"), span(value, "dd"))
  if (metric === "daylight-factor")
    add(t("Illuminance", "照度"), fmt(cell.readings.illuminance_lux, 1) + " lx")
  if (metric === "daylight-autonomy")
    add(t("Direct exposure", "直射超限"), cell.readings.direct_exceedance_hours + " h")
  if (metric === "direct-hours")
    add(t("Daylight autonomy", "采光达标占比"), fmt(100 * cell.readings.da) + " %")
  add(t("Cell area", "网格面积"), fmt(cell.area, 4) + " m²")
  add("X / Y / Z  (m)", cell.xyz.map((x) => fmt(x, 3)).join(" / "))
  for (const [host, id] of Object.entries(cell.references))
    add(host === "sketchup" ? "SketchUp ID" : host.toUpperCase(), id)
}

function buttons(id, names, key) {
  const group = el(id)
  group.replaceChildren()
  if (names.length < 2) return
  for (const name of names) {
    const button = span(word(name), "button")
    button.setAttribute("aria-pressed", name === page.field[key])
    button.onclick = () => {
      const next = { ...page.field, [key]: name }
      page = rows.find((p) => p.field.case === next.case && p.field.metric === next.metric)
      render()
      el(id).children[names.indexOf(name)].focus({ preventScroll: true })
    }
    group.append(button)
  }
}

function explain() {
  const f = page.field,
    p = f.parameters,
    r = p.thresholds,
    unit = f.units
  const fraction = (fn) =>
    fmt((100 * page.cells.reduce((a, c) => a + (fn(c) ? c.area : 0), 0)) / page.area_m2, 1) + "%"
  const occupied = t(" occupied hours", " 小时使用时间")
  if (f.metric === "daylight-factor") {
    put(
      "assumptions",
      t("Overcast sky", "全阴天") +
        "  ·  " +
        short(p.diffuse_horizontal_lux) +
        " lx  ·  " +
        p.local_time.replace("T", " "),
    )
    put("test", t("Reference illuminance", "参考照度") + "  " + short(p.diffuse_horizontal_lux) + " lx")
  } else if (f.metric === "daylight-autonomy") {
    put(
      "assumptions",
      t("Total illuminance", "总照度") +
        " ≥ " +
        r.da_threshold_lux +
        " lx  ·  " +
        short(p.occupied_hours) +
        occupied,
    )
    const x = fraction((c) => c.readings.meets_da)
    put(
      "test",
      x +
        t(" of area reaches the target for at least ", " 的区域采光达标时长占比至少为 ") +
        short(100 * r.required_time_fraction) +
        "%" +
        t(" of occupied hours.", "。"),
    )
  } else {
    put(
      "assumptions",
      t("Direct illuminance", "直射照度") +
        " > " +
        r.ase_threshold_lux +
        " lx  ·  " +
        short(p.occupied_hours) +
        occupied,
    )
    const x = fraction((c) => c.readings.exceeds_duration)
    put(
      "test",
      x +
        t(" of area exceeds ", " 的区域直射超限时数超过 ") +
        short(r.ase_hours) +
        t(" h of exposure.", " 小时。"),
    )
  }
  put("mean", fmt(page.mean, unit === "h" ? 1 : 2) + " " + unit)
  for (const [key, label, sign] of [
    ["min", t("Minimum", "最低值"), 1],
    ["max", t("Maximum", "最高值"), -1],
  ]) {
    const cell = page.cells.reduce((a, b) => (sign * a.value <= sign * b.value ? a : b))
    el(key).replaceChildren(span(label), document.createTextNode(reading(cell.value, unit)))
    el(key).onclick = () => select(cell.sensor, "pin")
  }
}

function scale() {
  const f = page.field,
    ramp = el("ramp"),
    ticks = el("ticks")
  ramp.replaceChildren()
  ticks.replaceChildren()
  f.legend.forEach((v, i) => {
    const swatch = span("")
    swatch.style.backgroundColor = "rgb(" + v.rgb.join(",") + ")"
    ramp.append(swatch)
    const text = [0, 2, 5, 8, 10].includes(i) ? short(v.value) : ""
    ticks.append(span(text))
  })
  const limit = f.clipped_cells
    ? t(" · " + f.clipped_cells + " above scale", " · " + f.clipped_cells + " 个测点超出色标")
    : ""
  put(
    "scale-caption",
    word(f.metric) +
      " (" +
      f.units +
      ")" +
      limit +
      t("  ·  Blue bars mark net glass", "  ·  蓝色短线表示净玻璃位置"),
  )
}

function render() {
  const f = page.field
  document.documentElement.lang = zh ? "zh-Hans" : "en"
  document.title = "BSA · " + word("title")
  document.querySelectorAll("[data-t]").forEach((item) => {
    item.textContent = word(item.dataset.t)
  })
  put("lang", t("中文", "English"))
  el("plan").setAttribute(
    "aria-label",
    t("Measured workplane. Use arrows to inspect cells.", "工作面读数，可按方向键切换测点。"),
  )
  put("room", f.frame + "   /   " + f.room_uid)
  put("name", word(f.case) + "   ·   " + word(f.metric))
  const height = fmt(f.z_m - page.floor_m, 3)
  put(
    "plane",
    page.cells.length +
      t(" cells", " 个网格") +
      "  ·  " +
      fmt(page.area_m2, 2) +
      " m²  ·  " +
      t("Height ", "工作面高度 ") +
      height +
      " m",
  )
  const hold = f.status === "hold"
  put("status", hold ? t("HOLD", "待复核") : t("REVIEW ONLY", "仅供复核"))
  el("status").classList.toggle("hold", hold)
  put(
    "scope",
    hold
      ? t(
          "Sensitivity checks need review. Keep both calculations.",
          "敏感性检查需复核，请保留各次计算结果。",
        )
      : t("Check assumptions before using these results.", "采用结果前须核对假设条件。"),
  )
  buttons("metrics", metrics, "metric")
  buttons("cases", cases, "case")
  explain()
  scale()
  mark = plot(page, select)
  if (!page.cells.some((c) => c.sensor === selected)) {
    const nearest = page.cells.reduce((a, b) =>
      Math.abs(a.value - page.mean) <= Math.abs(b.value - page.mean) ? a : b,
    )
    selected = nearest.sensor
  }
  select(selected, "refresh")
  put(
    "source",
    "MOOSAS / Radiance   ·   " +
      f.profile +
      "   ·   " +
      t("Refined grid", "加密网格") +
      "   ·   SHA-256 " +
      f.readings_sha256.slice(0, 14),
  )
  put(
    "notes",
    t(
      "Isolated room with assumed optics. No code or construction approval.",
      "独立房间，光学参数为假设值。结果仅供分析，不作合规或施工依据。",
    ),
  )
  const links = el("downloads")
  links.replaceChildren()
  for (const [type, path] of Object.entries({ ...page.sources, ...page.files, json: page.table })) {
    const a = span(type === "sketchup" ? "SketchUp" : type.toUpperCase(), "a")
    a.href = path.startsWith("maps/") ? path.slice("maps/".length) : "../" + path
    links.append(a)
  }
}
el("lang").onclick = () => {
  zh = !zh
  render()
}
el("print").onclick = () => window.print()
el("unlock").onclick = () => select(selected, "select")
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    pinned = false
    select(selected, "refresh")
    return
  }
  if (e.ctrlKey || e.altKey || e.metaKey) return
  const dirs = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }
  if (!dirs[e.key]) return
  e.preventDefault()
  const cell = page.cells.find((c) => c.sensor === selected)
  select(neighbour(cell, dirs[e.key], page.cells).sensor, "pin")
})
render()
