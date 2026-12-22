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

const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const appear = el => { if (!still()) el.animate([{ clipPath: "inset(-20px 100% -20px 0)" }, { clipPath: "inset(-20px -2% -20px 0)" }], { duration: 1000, easing: "cubic-bezier(.3,.7,.2,1)" }); };

/** Verlauf mit Fadenkreuz. second: zweite, gestufte Linie. price: Kurs statt Betrag, wird nie ausgeblendet.
 * wide: große Kurve ohne Raster über die ganze Breite. draw: Linie beim Erscheinen zeichnen. scrub(punkt) meldet den berührten Punkt, am Ende null. */
export function lineChart(box, points, { second, price, span, wide, draw, scrub }) {
  box.replaceChildren();
  if (points.length < 2) { box.append(h("div.empty", {}, say("Für diesen Zeitraum gibt es noch zu wenige Werte. Sie sammeln sich ab jetzt von selbst."))); return; }
  const W = box.clientWidth, H = box.clientHeight;
  if (!W || !H) return;
  const bottom = H - 26, right = wide ? W * .955 : W - 7, time = points.map(p => Date.parse(p.t)), id = "a" + ++ids, side = wide ? parseFloat(getComputedStyle(box).getPropertyValue("--side")) || 0 : 0;
  const vals = points.flatMap(p => second ? [p.value, p[second]] : [p.value]), show = v => price ? say("{0} €", num(v, 2)) : money(v);
  let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo || Math.abs(hi) * .02 || 1) * .08; lo -= pad; hi += pad;
  const X = t => (t - time[0]) / (time.at(-1) - time[0] || 1) * right, Y = v => 10 + (hi - v) / (hi - lo) * (bottom - 10);
  const fmt = (t, o) => new Date(t).toLocaleString(LOCALE, { timeZone: "Europe/Vienna", ...o });
  const short = span === "1T" ? { hour: "2-digit", minute: "2-digit" } : ["1J", "MAX"].includes(span) ? { month: "short", year: "numeric" } : { day: "numeric", month: "short" };
  const svg = s("svg", { role: "img", "aria-label": say("Von {0} auf {1}", show(points[0].value), show(points.at(-1).value)) }, s("defs", {}, gradient(id, [[0, "var(--chart)", .36], [1, "var(--chart)", 0]])));
  if (!wide) for (const v of ticks(lo, hi)) {
    svg.append(s("line", { x1: 0, x2: right, y1: Y(v), y2: Y(v), stroke: "var(--line)" }));
    if (Y(v) > 22 && (price || !money(0).startsWith("•"))) svg.append(s("text", { x: 0, y: Y(v) - 5 }, num(v, hi - lo < 10 ? 2 : 0).replace(/[.,]00$/, "")));
  }
  const path = (key, step) => points.map((p, i) => !i ? `M0 ${Y(p[key]).toFixed(1)}` : step ? `H${X(time[i]).toFixed(1)}V${Y(p[key]).toFixed(1)}` : `L${X(time[i]).toFixed(1)} ${Y(p[key]).toFixed(1)}`).join("");
  const line = s("path", { d: path("value"), fill: "none", stroke: "var(--chart)", "stroke-width": wide ? 3 : 2.5, "stroke-linejoin": "round", "stroke-linecap": "round" });
  svg.append(s("path", { d: path("value") + `L${wide ? W : right} ${Y(points.at(-1).value).toFixed(1)}V${bottom}H0Z`, fill: `url(#${id})` }));
  if (second) svg.append(s("path", { d: path(second, true), fill: "none", stroke: "var(--ref)", "stroke-width": 1.6, "stroke-dasharray": "2 5", "stroke-linecap": "round" }));
  svg.append(line, ...points.flatMap((p, i) => p.bought ? [s("circle", { r: 4.5, cx: X(time[i]), cy: Y(p.value), fill: "var(--bg)", stroke: "var(--chart)", "stroke-width": 2 })] : []));
  const cross = s("line", { y1: 8, y2: bottom, stroke: "var(--ref)", visibility: "hidden" }), dot = s("circle", { r: wide ? 7 : 5, fill: "var(--chart)", stroke: "var(--bg)", "stroke-width": wide ? 4 : 2, cx: right, cy: Y(points.at(-1).value) });
  svg.append(s("text", { x: side, y: H - 5 }, fmt(time[0], short)), s("text", { x: wide ? W - side : right, y: H - 5, "text-anchor": "end" }, fmt(time.at(-1), short)), cross, dot);
  const tip = h("div.tip", { hidden: true });
  box.append(svg, tip);
  if (draw) appear(line);
  const leave = () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); dot.setAttribute("cx", right); dot.setAttribute("cy", Y(points.at(-1).value)); scrub?.(null); };
  const move = e => {
    const x = e.clientX - box.getBoundingClientRect().left;
    let i = 0; time.forEach((t, k) => { if (Math.abs(X(t) - x) < Math.abs(X(time[i]) - x)) i = k; });
    const p = points[i], px = X(time[i]), when = fmt(time[i], p.t.includes("T") ? { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "short", year: "numeric" });
    tip.replaceChildren(...(scrub ? [when] : [h("b", {}, show(p.value)), when]));
    if (second) tip.append(h("div", {}, say("Eingesetzt {0}", money(p[second]))));
    if (p.bought) tip.append(h("div.buy", {}, say("Gekauft für {0}", money(p.bought))));
    tip.hidden = false; tip.style.left = Math.max(side, Math.min(W - side - tip.offsetWidth, px - tip.offsetWidth / 2)) + "px";
    cross.setAttribute("x1", px); cross.setAttribute("x2", px); cross.setAttribute("visibility", "visible"); dot.setAttribute("cx", px); dot.setAttribute("cy", Y(p.value)); scrub?.(p);
  };
  box.onpointermove = move; box.onpointerdown = move; box.onpointerleave = leave; box.onpointercancel = leave;
}

/** Kleine Kurve ohne Achsen für die Liste. */
export function spark(values) {
  if (!values || values.length < 2) return null;
  const lo = Math.min(...values), hi = Math.max(...values);
  return s("svg", { class: "spark", viewBox: "0 0 100 30", preserveAspectRatio: "none", "aria-hidden": "true" },
    s("path", { d: values.map((v, i) => `${i ? "L" : "M"}${(i / (values.length - 1) * 100).toFixed(1)} ${(28 - (v - lo) / (hi - lo || 1) * 26).toFixed(1)}`).join("") }));
}

/** Bisheriger Wert eines Sachwerts und, wenn es eine Schätzung gibt, die Spanne für das nächste Jahr. */
export function outlook(points, next) {
  const time = points.map(p => Date.parse(p.t)), now = next ? 62 : 95, vals = [...points.map(p => p.value), ...(next ? [next.low, next.high] : [])], lo = Math.min(...vals), hi = Math.max(...vals);
  const X = t => (t - time[0]) / (time.at(-1) - time[0] || 1) * now, Y = v => 92 - (v - lo) / (hi - lo || 1) * 84, end = Y(points.at(-1).value);
  const svg = s("svg", { viewBox: "0 0 100 100", preserveAspectRatio: "none", role: "img", "aria-label": say("Von {0} auf {1}", money(points[0].value), money(points.at(-1).value)) });
  if (next) svg.append(s("path", { class: "cone", d: `M${now} ${end}L100 ${Y(next.high)}V${Y(next.low)}Z` }), s("path", { class: "next", d: `M${now} ${end}L100 ${Y(next.value)}` }));
  svg.append(s("path", { class: "past", d: points.length < 2 || time[0] === time.at(-1) ? `M0 ${end}H${now}` : points.map((p, i) => `${i ? "L" : "M"}${X(time[i]).toFixed(2)} ${Y(p.value).toFixed(2)}`).join("") }));
  const dot = h("i"); dot.style.left = now + "%"; dot.style.top = end + "%";
  return h("div.outlook", {}, svg, dot);
}

/** Ring aus Anteilen. items: {name, share, color, via}. via ist der Teil, der über ETFs kommt, er liegt als feiner Bogen innen.
 * center(item) liefert den Inhalt der Mitte, pick(i) meldet ein Antippen, enter dreht den Ring beim Erscheinen ein. Das Ergebnis kann select(i). */
export function ring(items, { center, pick, enter }) {
  const sum = items.reduce((a, i) => a + i.share, 0) || 1, ends = [], mid = h("div.mid-ring", { "aria-live": "polite" });
  const point = (t, r) => { const w = (t * 360 - 90) * Math.PI / 180; return `${(175 + r * Math.cos(w)).toFixed(2)} ${(175 + r * Math.sin(w)).toFixed(2)}`; };
  const arc = (a, b, r) => `M${point(a, r)}A${r} ${r} 0 ${b - a > .5 ? 1 : 0} 1 ${point(b, r)}`;
  const svg = s("svg", { viewBox: "0 0 350 350", role: "img", "aria-label": items.map(i => `${i.name} ${pct(i.share * 100, false)}`).join(", ") });
  let at = 0;
  const parts = items.map(it => {
    const a = at, b = at += it.share / sum, gap = items.length > 1 ? .002 : .0005, via = (it.via ?? 0) / sum; ends.push(b);
    const g = s("g", {}, s("path", { class: "part", d: arc(a + gap, Math.max(a + gap + .001, b - gap), 152) }));
    if (via > .004) g.append(s("path", { class: "via", d: arc(b - via, b - .003, 126) }));
    g.style.setProperty("--c", it.color); return g;
  });
  svg.append(...parts);
  const box = h("div.ring", {}, svg, mid);
  box.select = n => { parts.forEach((g, i) => g.classList.toggle("on", i === n)); mid.replaceChildren(...center(items[n]).filter(Boolean)); box.at = n; };
  const touch = e => {
    const r = box.getBoundingClientRect(), dx = (e.clientX - r.left) / r.width - .5, dy = (e.clientY - r.top) / r.height - .5, far = Math.hypot(dx, dy);
    if (far < .3 || far > .53) return;
    const t = (Math.atan2(dy, dx) / Math.PI / 2 + 1.25) % 1, n = Math.max(0, ends.findIndex(v => t < v));
    if (n !== box.at) { box.select(n); pick?.(n); }
  };
  box.onpointerdown = touch; box.onpointermove = touch;
  if (enter && !still()) svg.animate([{ transform: "rotate(-50deg)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 700, easing: "cubic-bezier(.2,.8,.2,1)" });
  return box;
}
