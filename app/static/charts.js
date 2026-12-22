import { say, LOCALE } from "./i18n.js";
import { h, money, num, pct } from "./util.js";
const NS = "http://www.w3.org/2000/svg";
const s = (tag, attrs, ...kids) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); e.append(...kids.filter(k => k != null)); return e; };
let ids = 0;
const gradient = (id, stops) => s("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 }, ...stops.map(([offset, color, o]) => s("stop", { offset, "stop-color": color, "stop-opacity": o })));

function ticks(lo, hi, n = 3) {
  const raw = (hi - lo) / n, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(m => m >= raw), out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(+v.toFixed(6));
  return out;
}

/** Verlauf mit Fadenkreuz. second: zweite, gestufte Linie. price: Kurs statt Betrag, wird nie ausgeblendet. */
export function lineChart(box, points, { second, price, span }) {
  box.replaceChildren();
  if (points.length < 2) { box.append(h("div.empty", {}, say("Für diesen Zeitraum gibt es noch zu wenige Werte. Sie sammeln sich ab jetzt von selbst."))); return; }
  const W = box.clientWidth, H = box.clientHeight;
  if (!W || !H) return;
  const bottom = H - 26, right = W - 7, time = points.map(p => Date.parse(p.t)), id = "a" + ++ids;
  const vals = points.flatMap(p => second ? [p.value, p[second]] : [p.value]), show = v => price ? say("{0} €", num(v, 2)) : money(v);
  let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo || Math.abs(hi) * .02 || 1) * .08; lo -= pad; hi += pad;
  const X = t => (t - time[0]) / (time.at(-1) - time[0] || 1) * right, Y = v => 8 + (hi - v) / (hi - lo) * (bottom - 8);
  const fmt = (t, o) => new Date(t).toLocaleString(LOCALE, { timeZone: "Europe/Vienna", ...o });
  const short = span === "1T" ? { hour: "2-digit", minute: "2-digit" } : ["1J", "MAX"].includes(span) ? { month: "short", year: "numeric" } : { day: "numeric", month: "short" };
  const svg = s("svg", { role: "img", "aria-label": say("Von {0} auf {1}", show(points[0].value), show(points.at(-1).value)) }, s("defs", {}, gradient(id, [[0, "var(--chart)", .32], [1, "var(--chart)", 0]])));
  for (const v of ticks(lo, hi)) {
    svg.append(s("line", { x1: 0, x2: right, y1: Y(v), y2: Y(v), stroke: "var(--line)" }));
    if (Y(v) > 22 && (price || !money(0).startsWith("•"))) svg.append(s("text", { x: 0, y: Y(v) - 5 }, num(v, hi - lo < 10 ? 2 : 0).replace(/[.,]00$/, "")));
  }
  const path = (key, step) => points.map((p, i) => !i ? `M0 ${Y(p[key]).toFixed(1)}` : step ? `H${X(time[i]).toFixed(1)}V${Y(p[key]).toFixed(1)}` : `L${X(time[i]).toFixed(1)} ${Y(p[key]).toFixed(1)}`).join("");
  svg.append(s("path", { d: path("value") + `L${right} ${bottom}L0 ${bottom}Z`, fill: `url(#${id})` }));
  if (second) svg.append(s("path", { d: path(second, true), fill: "none", stroke: "var(--ref)", "stroke-width": 2, "stroke-dasharray": "2 5", "stroke-linecap": "round" }));
  svg.append(s("path", { d: path("value"), fill: "none", stroke: "var(--chart)", "stroke-width": 2.5, "stroke-linejoin": "round", "stroke-linecap": "round" }));
  const cross = s("line", { y1: 8, y2: bottom, stroke: "var(--ref)", visibility: "hidden" }), dot = s("circle", { r: 5, fill: "var(--chart)", stroke: "var(--card)", "stroke-width": 2, cx: right, cy: Y(points.at(-1).value) });
  svg.append(s("text", { x: 0, y: H - 5 }, fmt(time[0], short)), s("text", { x: right, y: H - 5, "text-anchor": "end" }, fmt(time.at(-1), short)), cross, dot);
  const tip = h("div.tip", { hidden: true });
  box.append(svg, tip);
  const leave = () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); dot.setAttribute("cx", right); dot.setAttribute("cy", Y(points.at(-1).value)); };
  const move = e => {
    const x = e.clientX - box.getBoundingClientRect().left;
    let i = 0; time.forEach((t, k) => { if (Math.abs(X(t) - x) < Math.abs(X(time[i]) - x)) i = k; });
    const p = points[i], px = X(time[i]);
    tip.replaceChildren(h("b", {}, show(p.value)), fmt(time[i], p.t.includes("T") ? { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "short", year: "numeric" }));
    if (second) tip.append(h("div", {}, say("Eingesetzt {0}", money(p[second]))));
    tip.hidden = false; tip.style.left = Math.max(0, Math.min(W - tip.offsetWidth, px - tip.offsetWidth / 2)) + "px";
    cross.setAttribute("x1", px); cross.setAttribute("x2", px); cross.setAttribute("visibility", "visible"); dot.setAttribute("cx", px); dot.setAttribute("cy", Y(p.value));
  };
  box.onpointermove = move; box.onpointerdown = move; box.onpointerleave = leave; box.onpointercancel = leave;
}

/** Glänzender Ring. items: {name, share, color}. pick(i) wird beim Antippen gerufen, active hebt einen Teil hervor. */
export function donut(items, { center, sub, active = null, pick }) {
  const size = 240, w = 30, r = (size - w) / 2 - 2, c = size / 2, L = 2 * Math.PI * r, id = "g" + ++ids;
  const svg = s("svg", { viewBox: `0 0 ${size} ${size}`, class: "donut", role: "img", "aria-label": items.map(i => `${i.name} ${pct(i.share * 100, false)}`).join(", ") },
    s("defs", {}, gradient(id, [[0, "#fff", .42], [.45, "#fff", .03], [1, "#000", .3]])));
  let at = 0;
  items.forEach((it, i) => {
    const gap = items.length > 1 && it.share > .012 ? 3 : 0;
    const arc = s("circle", { cx: c, cy: c, r, fill: "none", stroke: it.color, "stroke-width": active === i ? w + 5 : w, opacity: active == null || active === i ? 1 : .35,
      "stroke-dasharray": `${Math.max(1, it.share * L - gap)} ${L}`, "stroke-dashoffset": -at * L, transform: `rotate(-90 ${c} ${c})` });
    if (pick) arc.addEventListener("click", () => pick(i));
    svg.append(arc); at += it.share;
  });
  svg.append(s("circle", { cx: c, cy: c, r, fill: "none", stroke: `url(#${id})`, "stroke-width": w, "pointer-events": "none" }),
    s("text", { x: c, y: c + 2, "text-anchor": "middle", class: "d1" }, center), s("text", { x: c, y: c + 24, "text-anchor": "middle", class: "d2" }, sub));
  return svg;
}

/** Legt Kreise dicht aneinander: jeder neue berührt zwei vorhandene und liegt möglichst nah an der Mitte. */
export function pack(values, tall = 1) {
  const out = [], rs = values.map(Math.sqrt);
  rs.forEach((r, n) => {
    if (!n) return out.push({ x: 0, y: 0, r });
    if (n === 1) return out.push({ x: 0, y: out[0].r + r, r });
    let best = null;
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      const a = out[i], b = out[j], A = a.r + r, B = b.r + r, dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy);
      if (d > A + B) continue;
      const m = (A * A - B * B + d * d) / (2 * d), q = Math.sqrt(Math.max(0, A * A - m * m));
      for (const f of [-1, 1]) {
        const x = a.x + (m * dx - f * q * dy) / d, y = a.y + (m * dy + f * q * dx) / d;
        if (out.some(o => Math.hypot(o.x - x, o.y - y) < o.r + r - 1e-6)) continue;
        const score = Math.hypot(x * tall, y) + r * .2;
        if (!best || score < best.score) best = { x, y, r, score };
      }
    }
    out.push(best);
  });
  return out;
}

export function bubbles(box, items, pick) {
  const W = box.clientWidth, H = box.clientHeight;
  if (!W || !H || !items.length) return;
  const c = pack(items.map(i => i.share), H / W);
  const x0 = Math.min(...c.map(o => o.x - o.r)), x1 = Math.max(...c.map(o => o.x + o.r)), y0 = Math.min(...c.map(o => o.y - o.r)), y1 = Math.max(...c.map(o => o.y + o.r));
  const k = Math.min(W / (x1 - x0), H / (y1 - y0)), ox = (W - (x1 - x0) * k) / 2, oy = (H - (y1 - y0) * k) / 2;
  box.replaceChildren(...c.map((o, i) => {
    const d = 2 * o.r * k - 4, it = items[i];
    const el = h("button.bubble", { "aria-label": `${it.name}, ${pct(it.share * 100, false)}`, onclick: () => pick(it) }, d > 58 ? h("b", {}, it.name) : null, d > 40 ? h("span", {}, pct(it.share * 100, false, d > 58 ? 1 : 0)) : null);
    Object.assign(el.style, { left: (o.x - o.r - x0) * k + ox + 2 + "px", top: (o.y - o.r - y0) * k + oy + 2 + "px", width: d + "px", height: d + "px", fontSize: Math.max(11, Math.min(24, d / 7.2)) + "px" });
    el.style.setProperty("--c", it.color); return el;
  }));
}
