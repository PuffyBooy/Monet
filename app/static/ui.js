import { say, LOCALE } from "./i18n.js";
import { h } from "./util.js";
import { brand, readable } from "./brands.js";
import { glide } from "./feel.js";

export const I = { veil: "M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12ZM4 20 20 4", eye: "M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Zm10 3a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z", refresh: "M20 11a8 8 0 1 0-2.3 6.3M20 5v6h-6", gear: "M4 7h10M18 7h2M4 17h2M10 17h10M16 9.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM8 19.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z", plus: "M12 5v14M5 12h14", go: "m9 5 7 7-7 7", down: "m5 9 7 7 7-7" };
export const icon = d => { const n = "http://www.w3.org/2000/svg", s = document.createElementNS(n, "svg"), p = document.createElementNS(n, "path"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", d); s.append(p); return s; };
export const tint = (el, color) => { el.style.setProperty("--c", color); return el; };
/** Auswahl nebeneinander. Die neue Wahl ist sofort zu sehen, auch wenn die Daten dazu noch laden. */
export function seg(label, items, current, pick) {
  let place = null;
  const mark = value => { buttons.forEach((b, i) => b.setAttribute("aria-pressed", String(items[i][0] === value))); place?.(); };
  const buttons = items.map(([v, t]) => h("button", { type: "button", onclick: () => { mark(v); return pick(v)?.catch?.(e => { mark(current); throw e; }); } }, t));
  mark(current);
  const box = h("div.seg", { role: "group", "aria-label": label }, ...buttons);
  place = glide(box, label, () => buttons.find(b => b.ariaPressed === "true"));
  return box;
}
export const tone = v => v == null || Math.abs(v) < .005 ? "" : v > 0 ? ".up" : ".down";
export const delta = (v, text) => h("span" + tone(v), {}, text);
export const card = (title, extra, ...kids) => h("section.card", {}, title ? h("header.head", {}, h("h2", {}, title), extra) : null, ...kids);
/** Knopf für etwas, das sich nicht zurücknehmen lässt: erst der zweite Druck zählt. */
export const sure = (label, question, fn, cls = "") => { const b = h("button.text" + cls, { onclick: async () => { if (!b.dataset.sure) { b.dataset.sure = "1"; b.textContent = question; return; } await fn(); } }, label); return b; };
export const more = (text, onclick) => h("button.more", { onclick }, text, icon(I.go));
/** Markenfarben vom Server: ISIN -> Farbe. */
let served = {};
export const setLogos = l => { served = l ?? {}; };
/** Farbe einer Marke für Linien und Ringe, sonst die Ersatzfarbe. */
export const brandColor = (name, other, isin) => { const b = brand(name); return b ? b.color : served[isin] ? readable(served[isin]) : other; };
/** Einfarbiges Zeichen der Marke, wenn die App eines kennt. */
export const glyph = name => { const b = brand(name); if (!b?.path) return null; const g = icon(b.path); g.classList.add("glyph"); return g; };
/** Zeichen der Marke, sonst die ersten Buchstaben. */
export const chip = name => h("i.chip", { "aria-hidden": "true" }, glyph(name) ?? name.slice(0, 2));
export const tile = (label, value, sub, v) => h("div.card.tile", {}, h("span.muted", {}, label), h("strong", {}, value), sub ? h("span.small" + tone(v), {}, sub) : null);
export function amount(text) {
  const t = text.replace(/[\s€']/g, ""), v = Number(/,\d{1,2}$/.test(t) ? t.replace(/\./g, "").replace(",", ".") : t.replace(/[.,](?=\d{3}(\D|$))/g, ""));
  if (!t || !Number.isFinite(v)) throw new Error(say("Bitte einen Betrag eingeben, zum Beispiel 4500.")); return v;
}

export const facts = rows => h("dl", {}, ...rows.filter(Boolean).map(([a, b]) => h("div", {}, h("dt", {}, a), h("dd", {}, b))));

const dialog = document.getElementById("dialog");
/** Fenster mit Titelzeile. Mit Farbe nimmt es die Farbe der Marke an. */
export function sheet(title, color, ...kids) {
  const s = h(color ? "div.sheet.brand" : "div.sheet", {}, h("header.bar", {}, color ? chip(title) : null, h("h1", {}, title), h("button.done", { onclick: () => dialog.close() }, say("Fertig"))), ...kids.filter(Boolean));
  if (color) tint(s, color);
  dialog.replaceChildren(s);
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
/** Platzhalter, bis die Daten da sind. */
export const waiting = text => h("div.wait", { role: "status" }, h("span", {}, text ?? say("Wird geladen …")), h("i"), h("i"), h("i"));
/** Öffnet ein Fenster sofort und holt dann die Daten. Gibt null zurück, wenn es inzwischen geschlossen wurde. */
export async function opening(title, fetchData) {
  const first = !dialog.open;
  if (first) sheet(title, null, waiting());
  const shown = dialog.firstChild;
  try { const data = await fetchData(); return dialog.open && (!first || shown.isConnected) ? data : null; }
  catch (e) { if (first && shown.isConnected) dialog.close(); throw e; }
}
/** Kalendertag als Text, unabhängig von der Zeitzone des Geräts. */
export const text = (d, o) => new Date(d + "T12:00:00Z").toLocaleDateString(LOCALE, { timeZone: "UTC", ...o });
export const dm = d => text(d, { day: "numeric", month: "short" });
export const pager = (title, back, next) => h("header.pager", {}, h("button.icon", { "aria-label": say("Früher"), disabled: !back, onclick: back }, icon("m15 5-7 7 7 7")), h("h2", {}, title), h("button.icon", { "aria-label": say("Später"), disabled: !next, onclick: next }, icon(I.go)));

/** Zeile einer Liste mit Farbstrich, Name, Betrag und Anteil. */
export const shareRow = (item, value, share, attrs) => tint(h(attrs ? "button.share" : "div.share", attrs ?? {}, h("i"), h("span.grow", {}, item.name), value == null ? null : h("span.muted", {}, value), h("b", {}, share)), item.color);
/** Schmaler Balken mit allen Anteilen nebeneinander. */
export const strip = items => h("div.strip", { "aria-hidden": "true" }, ...items.map(i => { const e = tint(h("i"), i.color); e.style.flexGrow = i.share; return e; }));
/** Zeichen der App: zwei Bögen und ihre Spiegelung im Wasser. */
export function logo() {
  const n = "http://www.w3.org/2000/svg", s = document.createElementNS(n, "svg"); s.setAttribute("viewBox", "80 98 352 320"); s.setAttribute("class", "logo"); s.setAttribute("aria-hidden", "true");
  for (const [d, w, o] of [["M120 300V206a68 68 0 0 1 136 0V300M256 206a68 68 0 0 1 136 0V300", 54, 1], ["M93 334h54M229 334h54M365 334h54", 24, .62], ["M93 368h54M229 368h54M365 368h54", 20, .42], ["M93 398h54M229 398h54M365 398h54", 16, .24]]) {
    const p = document.createElementNS(n, "path"); p.setAttribute("d", d); p.setAttribute("stroke-width", w); p.setAttribute("opacity", o); s.append(p);
  }
  return s;
}
