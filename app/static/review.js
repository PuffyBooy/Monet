import { api, h, money, pct, isHidden, toast } from "./util.js";
import { icon, I, card, more, chip, tile, tone, delta, sheet, text, dm, pager, tint } from "./ui.js";

const dialog = document.getElementById("dialog");
let today = null, latest = null, colors = {};
export async function loadReview() { [today, latest] = await Promise.all([api("/day"), api("/review")]); }

const long = d => text(d, { weekday: "long", day: "numeric", month: "long" });
const monthName = m => text(m + "-01", { month: "long", year: "numeric" });
const mover = r => h("li.row", {}, chip(r.name, colors[r.name] ?? "#55555c", r.isin), h("span.grow", {}, r.name), h("span.end", {}, delta(r.pct, pct(r.pct)), h("small", {}, money(r.change, true))));

// ---------- Tag ----------
export function dayCard(palette) {
  colors = palette;
  if (!today?.day) return null;
  const best = today.top[0], worst = today.flop[0], mark = (label, r) => r ? h("span.mover", {}, chip(r.name, colors[r.name] ?? "#55555c", r.isin), h("span", {}, h("small", {}, label), h("b" + tone(r.pct), {}, pct(r.pct)))) : null;
  return h("section.card", {}, h("button.dayopen", { onclick: () => openDay() }, h("span.head", {}, h("span.grow", {}, h("b", {}, "Tagesrückblick"), h("small", {}, `${long(today.day)}${today.live ? ", Zwischenstand" : ""}`)), icon(I.go)),
    h("span.movers", {}, h("span.mover.sum", {}, h("span", {}, h("small", {}, "Dein Depot"), h("b" + tone(today.change), {}, money(today.change, true)))), mark("Top", best), mark("Flop", worst))));
}

function lead(d) {
  const dax = d.marks.find(m => m.name === "DAX")?.pct, own = d.pct;
  if (own == null) return null;
  const how = Math.abs(own) < .05 ? "Dein Depot hat sich kaum bewegt" : `Dein Depot hat ${pct(Math.abs(own), false, 2)} ${own > 0 ? "gewonnen" : "verloren"}`;
  if (dax == null || Math.abs(own - dax) < .05) return how + ".";
  return `${how} und lief ${own > dax ? "besser" : "schwächer"} als der DAX.`;
}
/** Balken links und rechts der Nulllinie, alle im selben Maßstab. */
function versus(d) {
  const rows = [{ name: "Dein Depot", pct: d.pct, own: true }, ...d.marks], max = Math.max(...rows.map(r => Math.abs(r.pct ?? 0)), .1);
  return h("ul.versus", {}, ...rows.map(r => {
    const bar = h("i" + (r.own ? ".own" : "")), part = Math.abs(r.pct ?? 0) / max * 50;
    bar.style.width = part + "%"; bar.style.left = (r.pct ?? 0) < 0 ? 50 - part + "%" : "50%";
    return h("li", {}, h("span", {}, r.name), h("div.zero", {}, r.pct == null ? null : bar), h("b", {}, r.pct == null ? "offen" : pct(r.pct, true, 2)));
  }));
}
export async function openDay(day) {
  let d;
  try { d = day ? await api("/day?date=" + day) : today; } catch (e) { return toast(e.message); }
  const m = d.money;
  sheet("Tagesrückblick", null, pager(long(d.day), d.prev && (() => openDay(d.prev)), d.next && (() => openDay(d.next))),
    h("section.card", {}, h("div", {}, h("span.muted", {}, d.live ? "Zwischenstand" : "Dein Depot"), h("div.total" + tone(d.change), {}, money(d.change, true)), d.pct == null ? null : h("p.muted", {}, lead(d))), versus(d)),
    d.top.length ? card("Gewinner", null, h("ul.rows", {}, ...d.top.map(mover))) : null,
    d.flop.length ? card("Verlierer", null, h("ul.rows", {}, ...d.flop.map(mover))) : null,
    card("Dein Geld", null, m.items.length ? h("div.tiles", {}, tile("Ausgegeben", money(m.out)), tile("Eingegangen", money(m.in))) : h("p.muted", {}, "Keine Umsätze an diesem Tag."),
      m.items.length ? h("ul.rows.tight", {}, ...m.items.slice(0, 5).map(t => h("li.row", {}, h("span.grow", {}, t.name), h("span.end" + (t.amount > 0 ? ".up" : ""), {}, money(t.amount, t.amount > 0))))) : null),
    d.coming.length ? card("Als Nächstes", null, h("ul.rows", {}, ...d.coming.map(e => eventRow(e, colors)))) : null);
}
export const eventRow = (e, palette) => h("li.row", {}, chip(e.name, palette[e.name] ?? "#55555c", e.isin), h("span.grow", {}, e.name, h("small", {}, e.kind === "plan" ? `Sparplan, ${dm(e.day)}` : e.ex ? "Dividende kommt bald" : `Ex-Tag ca. ${dm(e.day)}`)),
  h("span.end" + (e.kind === "dividend" ? ".up" : ""), {}, (e.kind === "dividend" && !e.ex ? "ca. " : "") + money(e.amount, e.kind === "dividend")));

// ---------- Monat ----------
const veiled = t => (isHidden() ? t.replace(/\d[\d.,]*\s?(€|Euro)/g, "•••• €") : t).replace(/(\d) (€|%)/g, "$1\u00a0$2");
let settings = () => {};
export function monthCard(openSettings) {
  settings = openSettings;
  if (!latest?.month) return null;
  return h("section.card", {}, h("button.dayopen", { onclick: () => openMonth(latest.month) }, h("span.head", {}, h("span.grow", {}, h("b", {}, "Monatsrückblick"), h("small", {}, monthName(latest.month))), icon(I.go)),
    h("span", {}, latest.text ? veiled(latest.text.headline) : `${money(latest.out)} ausgegeben${latest.before ? `, ${compare(latest.out, latest.before)}` : ""}.`)));
}
const compare = (a, b) => Math.abs(a - b) < 1 ? "wie im Monat davor" : `${money(Math.abs(a - b))} ${a > b ? "mehr" : "weniger"} als im Monat davor`;
async function openMonth(month) {
  let m;
  try { m = await api("/review/" + month); } catch (e) { return toast(e.message); }
  if (latest?.month === month) latest = m;
  const t = m.text, d = m.depot, max = m.categories[0]?.value || 1;
  const write = async () => { try { await api("/review/" + month, {}); openMonth(month); } catch (e) { toast(e.message); } };
  sheet("Monatsrückblick", null, pager(monthName(month), m.prev && (() => openMonth(m.prev)), m.next && (() => openMonth(m.next))),
    m.running ? h("section.card", {}, h("p", { role: "status" }, "Claude schreibt gerade deinen Rückblick. Das dauert meist unter einer Minute.")) : t ? h("section.card.words", {}, h("p.lead", {}, veiled(t.headline))) : null,
    card("Alltag", null, h("div.tiles", {}, tile("Ausgegeben", money(m.out), m.before ? compare(m.out, m.before) : null), tile("Eingegangen", money(m.in))), t?.spending ? h("p", {}, veiled(t.spending)) : null,
      m.categories.length ? h("ul.bars", {}, ...m.categories.map(c => { const i = h("i"); i.style.width = c.value / max * 100 + "%"; return h("li", {}, h("div", {}, h("span", {}, c.name), h("b", {}, money(c.value))), h("div.track", {}, i)); })) : null),
    d ? card("Depot", null, h("div.tiles", {}, tile("Kursergebnis", money(d.change, true), d.pct == null ? "" : pct(d.pct), d.change), tile(d.saved < 0 ? "Abgeflossen" : "Zugeflossen", money(Math.abs(d.saved)), "Depot und Cash")), t?.depot ? h("p", {}, veiled(t.depot)) : null,
      h("ul.rows", {}, ...[...d.top, ...d.flop].map(mover))) : null,
    t?.notable.length ? card("Auffällig", null, h("ul.points", {}, ...t.notable.map(n => h("li", {}, veiled(n))))) : null,
    m.error ? h("p.bad", { role: "alert" }, m.error) : null,
    m.running ? null : t ? h("p.small.muted.note", {}, "Text von Claude, Zahlen aus der App. ", h("button.text", { onclick: write }, "Neu schreiben"))
      : m.ai ? h("button.primary", { onclick: write }, "Text schreiben lassen") : h("button.primary", { onclick: settings }, "KI-Schlüssel hinterlegen"));
  dialog.firstChild.dataset.month = month;
  if (m.running) setTimeout(() => dialog.open && dialog.firstChild?.dataset.month === month && openMonth(month), 3000);
}
