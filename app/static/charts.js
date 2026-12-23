import { say, LOCALE } from "./i18n.js";
import { h, money, num, pct, whole } from "./util.js";
import { still, tween } from "./feel.js";
const NS = "http://www.w3.org/2000/svg";
const s = (tag, attrs, ...kids) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); e.append(...kids.filter(k => k != null)); return e; };
let ids = 0;
const gradient = (id, stops) => s("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 }, ...stops.map(([offset, color, o]) => s("stop", { offset, "stop-color": color, "stop-opacity": o })));

function ticks(lo, hi, n = 3) {
  const raw = (hi - lo) / n, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(m => m >= raw), out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(+v.toFixed(6));
  return out;
}

/** Höhe einer Linie an gleichmäßig verteilten Stellen. So lassen sich zwei Kurven mit verschieden vielen Punkten ineinander verwandeln. */
const SAMPLES = 160;
function sample(xs, ys, step) {
  const end = xs.at(-1) || 1; let k = 0;
  return Array.from({ length: SAMPLES + 1 }, (_, n) => {
    const x = n / SAMPLES * end;
    while (k < xs.length - 2 && xs[k + 1] < x) k++;
    return step ? ys[xs[k + 1] <= x ? k + 1 : k] : ys[k] + (ys[k + 1] - ys[k]) * Math.min(1, (x - xs[k]) / (xs[k + 1] - xs[k] || 1));
  });
}
const appear = el => { if (!still()) el.animate([{ clipPath: "inset(-20px 100% -20px 0)" }, { clipPath: "inset(-20px -2% -20px 0)" }], { duration: 1000, easing: "cubic-bezier(.3,.7,.2,1)" }); };

/** Verlauf mit Fadenkreuz. second: zweite, gestufte Linie. percent: Werte in Prozent, mit einer Linie bei null. price: Kurs statt Betrag, wird nie ausgeblendet.
 * wide: große Kurve ohne Raster über die ganze Breite. draw: Linie beim Erscheinen zeichnen. from: Form einer früheren Kurve, aus der sich diese verwandelt.
 * scrub(punkt) meldet den berührten Punkt, am Ende null. Das Ergebnis ist die Form dieser Kurve. */
export function lineChart(box, points, { second, price, percent, span, wide, draw, from = box.shape, scrub }) {
  box.replaceChildren(); box.shape = null;
  if (points.length < 2) { box.append(h("div.empty", {}, say("Für diesen Zeitraum gibt es noch zu wenige Werte. Sie sammeln sich ab jetzt von selbst."))); return; }
  const W = box.clientWidth, H = box.clientHeight;
  if (!W || !H) return;
  const bottom = H - 26, right = wide ? W * .955 : W - 7, time = points.map(p => Date.parse(p.t)), id = "a" + ++ids, side = wide ? parseFloat(getComputedStyle(box).getPropertyValue("--side")) || 0 : 0;
  const vals = points.flatMap(p => second ? [p.value, p[second]] : [p.value]), show = v => percent ? pct(v) : price ? say("{0} €", num(v, 2)) : money(v);
  let lo = Math.min(...vals), hi = Math.max(...vals); const pad = (hi - lo || Math.abs(hi) * .02 || 1) * .08; lo -= pad; hi += pad;
  const X = t => (t - time[0]) / (time.at(-1) - time[0] || 1) * right, Y = v => 10 + (hi - v) / (hi - lo) * (bottom - 10);
  const fmt = (t, o) => new Date(t).toLocaleString(LOCALE, { timeZone: "Europe/Vienna", ...o });
  const short = span === "1T" ? { hour: "2-digit", minute: "2-digit" } : ["1J", "MAX"].includes(span) ? { month: "short", year: "numeric" } : { day: "numeric", month: "short" };
  const svg = s("svg", { role: "img", "aria-label": say("Von {0} auf {1}", show(points[0].value), show(points.at(-1).value)) }, s("defs", {}, gradient(id, [[0, "var(--chart)", .36], [1, "var(--chart)", 0]])));
  if (percent && lo < 0 && hi > 0) svg.append(s("line", { x1: 0, x2: wide ? W : right, y1: Y(0), y2: Y(0), stroke: "var(--ref)", "stroke-width": 1.2, "stroke-dasharray": "2 5", "stroke-linecap": "round" }));
  if (!wide) for (const v of ticks(lo, hi)) {
    svg.append(s("line", { x1: 0, x2: right, y1: Y(v), y2: Y(v), stroke: "var(--line)" }));
    if (Y(v) > 22 && (price || percent || !money(0).startsWith("•"))) svg.append(s("text", { x: 0, y: Y(v) - 5 }, percent ? pct(v, true, hi - lo < 5 ? 1 : 0) : num(v, hi - lo < 10 ? 2 : 0).replace(/[.,]00$/, "")));
  }
  const path = (key, step) => points.map((p, i) => !i ? `M0 ${Y(p[key]).toFixed(1)}` : step ? `H${X(time[i]).toFixed(1)}V${Y(p[key]).toFixed(1)}` : `L${X(time[i]).toFixed(1)} ${Y(p[key]).toFixed(1)}`).join("");
  const line = s("path", { d: path("value"), fill: "none", stroke: "var(--chart)", "stroke-width": wide ? 3 : 2.5, "stroke-linejoin": "round", "stroke-linecap": "round" });
  const area = s("path", { d: path("value") + `L${wide ? W : right} ${Y(points.at(-1).value).toFixed(1)}V${bottom}H0Z`, fill: `url(#${id})` });
  const steps = second ? s("path", { d: path(second, true), fill: "none", stroke: "var(--ref)", "stroke-width": 1.6, "stroke-dasharray": "2 5", "stroke-linecap": "round" }) : null;
  svg.append(area, ...[steps, line].filter(Boolean), ...points.flatMap((p, i) => p.bought ? [s("circle", { class: "bought", r: 4.5, cx: X(time[i]), cy: Y(p.value), fill: "var(--bg)", stroke: "var(--chart)", "stroke-width": 2 })] : []));
  const cross = s("line", { y1: 8, y2: bottom, stroke: "var(--ref)", visibility: "hidden" }), dot = s("circle", { class: "dot", r: wide ? 7 : 5, fill: "var(--chart)", stroke: "var(--bg)", "stroke-width": wide ? 4 : 2, cx: right, cy: Y(points.at(-1).value) });
  svg.append(s("text", { x: side, y: H - 5 }, fmt(time[0], short)), s("text", { x: wide ? W - side : right, y: H - 5, "text-anchor": "end" }, fmt(time.at(-1), short)), cross, dot);
  const tip = h("div.tip", { hidden: true });
  box.append(svg, tip);
  const xs = time.map(X), shape = { H, value: sample(xs, points.map(p => Y(p.value))), second: second ? sample(xs, points.map(p => Y(p[second])), true) : null };
  let settle = () => {};
  if (from?.H === H && !still()) {
    const real = [line, area, steps].map(p => p?.getAttribute("d")), end = Y(points.at(-1).value);
    const mix = (a, b, k) => b.map((y, n) => `${n ? "L" : "M"}${(n / SAMPLES * right).toFixed(1)} ${(a[n] + (y - a[n]) * k).toFixed(1)}`).join("");
    svg.classList.add("changing");
    settle = tween(svg, 620, k => {
      if (k === 1) { [line, area, steps].forEach((p, i) => p?.setAttribute("d", real[i])); dot.setAttribute("cy", end); svg.classList.remove("changing"); return; }
      const d = mix(from.value, shape.value, k), last = from.value.at(-1) + (end - from.value.at(-1)) * k;
      line.setAttribute("d", d); area.setAttribute("d", d + `L${wide ? W : right} ${last.toFixed(1)}V${bottom}H0Z`); dot.setAttribute("cy", last);
      if (steps && from.second) steps.setAttribute("d", mix(from.second, shape.second, k));
    });
  } else if (draw) appear(line);
  box.shape = shape;
  let back = () => {}, at = null;
  const leave = () => {
    box.classList.remove("held"); tip.hidden = true; cross.setAttribute("visibility", "hidden"); scrub?.(null);
    if (!at) return;
    // Der Punkt läuft auf der Kurve zurück ans Ende.
    const start = at; at = null;
    back = tween(svg, 480, k => { const x = start + (right - start) * k, n = x / right * SAMPLES, i = Math.min(SAMPLES - 1, Math.floor(n)); dot.setAttribute("cx", x); dot.setAttribute("cy", k === 1 ? Y(points.at(-1).value) : shape.value[i] + (shape.value[i + 1] - shape.value[i]) * (n - i)); });
  };
  const move = e => {
    settle(); back(); box.classList.add("held");
    const x = e.clientX - box.getBoundingClientRect().left;
    let i = 0; time.forEach((t, k) => { if (Math.abs(X(t) - x) < Math.abs(X(time[i]) - x)) i = k; });
    const p = points[i], px = X(time[i]), when = fmt(time[i], p.t.includes("T") ? { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "short", year: "numeric" });
    tip.replaceChildren(...(scrub ? [when] : [h("b", {}, show(p.value)), when]));
    if (second) tip.append(h("div", {}, say("Eingesetzt {0}", money(p[second]))));
    if (p.bought) tip.append(h("div.buy", {}, say("Gekauft für {0}", money(p.bought))));
    tip.hidden = false; tip.style.left = Math.max(side, Math.min(W - side - tip.offsetWidth, px - tip.offsetWidth / 2)) + "px";
    cross.setAttribute("x1", px); cross.setAttribute("x2", px); cross.setAttribute("visibility", "visible"); dot.setAttribute("cx", px); dot.setAttribute("cy", Y(p.value)); at = px; scrub?.(p);
  };
  box.onpointermove = move; box.onpointerdown = move; box.onpointerleave = leave; box.onpointercancel = leave;
  return shape;
}

/** Weg zu einem Sparziel: bisher als Linie, ab heute gepunktet, jede Stufe als Strich. Der erste Punkt der Prognose ist heute.
 * range: schlechter und guter Fall je Punkt der Prognose, liegt als Fläche dahinter. */
export function goalChart(box, past, future, stages, span, range) {
  box.replaceChildren();
  const W = box.clientWidth, H = box.clientHeight;
  if (!W || !H) return;
  const now = Date.parse(future[0].t), back = { "3M": 92, "1J": 366 }[span], months = { "3M": 3, "1J": 12 }[span];
  if (back) { past = past.filter(p => now - Date.parse(p.t) <= back * 864e5); future = future.slice(0, months + 1); }
  // Der letzte gemessene Punkt ist schon heute, die Prognose schließt dort an.
  const all = [...past.slice(0, -1), ...future];
  if (all.length < 2) { box.append(h("div.empty", {}, say("Für diesen Zeitraum gibt es noch zu wenige Werte. Sie sammeln sich ab jetzt von selbst."))); return; }
  const time = all.map(p => Date.parse(p.t)), first = past.length - 1, bottom = H - 26, right = W - 7, most = Math.max(...all.map(p => p.value)), shown = back ? stages.filter(s => s.amount <= most * 1.35) : stages;
  let lo = Math.min(...all.map(p => p.value), ...shown.map(s => s.amount)), hi = Math.max(most, ...shown.map(s => s.amount));
  if (range) { lo = Math.min(lo, ...range.low.slice(0, future.length)); hi = Math.max(hi, Math.min(hi * 1.25, Math.max(...range.high.slice(0, future.length)))); }
  const pad = (hi - lo || hi * .02 || 1) * .1; lo = Math.max(0, lo - pad); hi += pad;
  const X = t => (t - time[0]) / (time.at(-1) - time[0] || 1) * right, Y = v => 10 + (hi - v) / (hi - lo) * (bottom - 10), date = (t, o) => new Date(t).toLocaleDateString(LOCALE, { timeZone: "UTC", ...o });
  const path = (from, to) => all.slice(from, to).map((p, i) => `${i ? "L" : "M"}${X(time[from + i]).toFixed(1)} ${Y(p.value).toFixed(1)}`).join("");
  const svg = s("svg", { role: "img", "aria-label": say("Von {0} auf {1}", money(all[0].value), money(all.at(-1).value)) }), x = X(now);
  if (range && future.length > 1) {
    const edge = (values, i) => `${X(time[first + i]).toFixed(1)} ${Y(Math.min(hi, values[i])).toFixed(1)}`, n = future.map((_, i) => i);
    svg.append(s("path", { class: "range", d: `M${n.map(i => edge(range.high, i)).join("L")}L${n.reverse().map(i => edge(range.low, i)).join("L")}Z` }));
  }
  // Liegen zwei Stufen eng beisammen, steht eine links und eine rechts. Für mehr ist kein Platz.
  const ends = [[0, "start"], [right, "end"]], used = [[], []];
  for (const { name, amount } of shown) {
    const y = Y(amount), side = used.findIndex(l => l.every(o => Math.abs(o - y) > 15));
    svg.append(s("line", { x1: 0, x2: right, y1: y, y2: y, stroke: "var(--ref)", "stroke-dasharray": "6 5" }));
    if (side >= 0) { used[side].push(y); svg.append(s("text", { x: ends[side][0], y: y - 6, "text-anchor": ends[side][1], stroke: "var(--bg)", "stroke-width": 4, "paint-order": "stroke" }, `${name} ${whole(amount)}`)); }
  }
  const line = { fill: "none", stroke: "var(--chart)", "stroke-width": 2.5, "stroke-linejoin": "round", "stroke-linecap": "round" };
  if (first > 0) svg.append(s("path", { d: path(0, first + 1), ...line }));
  if (future.length > 1) svg.append(s("path", { d: path(first), ...line, "stroke-dasharray": "1 6" }));
  const short = time.at(-1) - time[0] > 200 * 864e5 ? { month: "short", year: "numeric" } : { day: "numeric", month: "short" };
  svg.append(s("text", { x: 0, y: H - 5 }, date(time[0], short)), s("text", { x: right, y: H - 5, "text-anchor": "end" }, date(time.at(-1), short)));
  if (x > 90 && x < right - 90) svg.append(s("text", { x, y: H - 5, "text-anchor": "middle" }, say("Heute")));
  const cross = s("line", { y1: 8, y2: bottom, stroke: "var(--ref)", visibility: "hidden" }), dot = s("circle", { r: 5, fill: "var(--chart)", stroke: "var(--bg)", "stroke-width": 2, cx: x, cy: Y(future[0].value) }), tip = h("div.tip", { hidden: true });
  svg.append(cross, dot); box.append(svg, tip);
  box.onpointermove = box.onpointerdown = e => {
    const at = e.clientX - box.getBoundingClientRect().left, i = time.reduce((best, t, k) => Math.abs(X(t) - at) < Math.abs(X(time[best]) - at) ? k : best, 0), px = X(time[i]);
    tip.replaceChildren(h("b", {}, money(all[i].value)), i > first ? date(time[i], { month: "long", year: "numeric" }) : date(time[i], { day: "numeric", month: "short", year: "numeric" }));
    tip.hidden = false; tip.style.left = Math.max(0, Math.min(W - tip.offsetWidth, px - tip.offsetWidth / 2)) + "px";
    cross.setAttribute("x1", px); cross.setAttribute("x2", px); cross.setAttribute("visibility", "visible"); dot.setAttribute("cx", px); dot.setAttribute("cy", Y(all[i].value));
  };
  box.onpointerleave = box.onpointercancel = () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); dot.setAttribute("cx", x); dot.setAttribute("cy", Y(future[0].value)); };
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
