// Keep the aspect ratio in the original project frame. North follows positive Y.
function plot(page, pick) {
  const svg = el("plan")
  svg.replaceChildren()
  const node = (kind, attributes, target = svg) => {
    const item = document.createElementNS("http://www.w3.org/2000/svg", kind)
    for (const [key, value] of Object.entries(attributes)) item.setAttribute(key, value)
    target.append(item)
    return item
  }
  const bounds = [Infinity, Infinity, -Infinity, -Infinity]
  for (const ring of page.outline)
    for (const [x, y] of ring) {
      bounds[0] = Math.min(bounds[0], x)
      bounds[1] = Math.min(bounds[1], y)
      bounds[2] = Math.max(bounds[2], x)
      bounds[3] = Math.max(bounds[3], y)
    }
  const [x0, y0, x1, y1] = bounds
  const scale = Math.min(649 / (x1 - x0), 438 / (y1 - y0))
  const screen = ([x, y]) => [400 + (x - (x0 + x1) / 2) * scale, 251 - (y - (y0 + y1) / 2) * scale]
  const path = (rings) =>
    rings.map((r) => "M" + r.map((p) => screen(p).join(",")).join(" L") + " Z").join(" ")
  const ink = "#0f303f"
  const area = node("g", {
    "fill-rule": "evenodd",
    stroke: "#f6fafb",
    "stroke-opacity": 0.45,
    "stroke-width": 0.65,
  })
  const shapes = new Map()
  for (const cell of page.cells) {
    const d = path(cell.rings)
    const shape = node("path", { d, fill: cell.colour, class: "tile", "data-sensor": cell.sensor }, area)
    shapes.set(cell.sensor, d)
    shape.addEventListener("pointerenter", (event) => {
      if (event.pointerType !== "touch") pick(cell.sensor, "hover")
    })
    shape.addEventListener("click", () => pick(cell.sensor, "select"))
  }
  node("path", {
    d: path(page.outline),
    fill: "none",
    stroke: ink,
    "stroke-width": 2,
    "pointer-events": "none",
  })
  for (const [key, [a, b]] of Object.entries(page.glass)) {
    const [ax, ay] = screen(a),
      [bx, by] = screen(b)
    const len = Math.hypot(bx - ax, by - ay),
      dx = ((ay - by) / len) * 7,
      dy = ((bx - ax) / len) * 7
    const line = node("line", {
      x1: ax + dx,
      y1: ay + dy,
      x2: bx + dx,
      y2: by + dy,
      stroke: "#0d5878",
      "stroke-width": 5,
    })
    node("title", {}, line).textContent = key
  }
  const north = node("g", { transform: "translate(760 46)", fill: ink })
  node(
    "text",
    { "text-anchor": "middle", y: -13, "font-weight": 700, "font-size": 16 },
    north,
  ).textContent = "N"
  node("path", { d: "M0,-5 L-9,25 L0,17 L9,25 Z" }, north)
  const cursor = node("g", { "pointer-events": "none" })
  const outer = node("path", { fill: "none", stroke: "white", "stroke-width": 5 }, cursor)
  const inner = node("path", { fill: "none", stroke: ink, "stroke-width": 2.5 }, cursor)
  const point = node("circle", { r: 3.8, fill: "white", stroke: ink, "stroke-width": 1.8 }, cursor)
  return (cell) => {
    for (const p of [outer, inner]) p.setAttribute("d", shapes.get(cell.sensor))
    const [cx, cy] = screen(cell.xyz)
    point.setAttribute("cx", cx)
    point.setAttribute("cy", cy)
  }
}

// Move to an actual sample, including along clipped and irregular boundaries.
function neighbour(cell, direction, cells) {
  const [dx, dy] = direction
  let best = cell,
    cost = Infinity
  for (const row of cells) {
    const x = row.xyz[0] - cell.xyz[0],
      y = row.xyz[1] - cell.xyz[1]
    const ahead = x * dx + y * dy
    if (ahead <= 1e-8) continue
    const score = Math.hypot(x, y) + Math.abs(x * dy - y * dx) * 3
    if (score < cost) {
      best = row
      cost = score
    }
  }
  return best
}
