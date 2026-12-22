import { say, message, payee } from "./i18n.js";
import { api, h, money, pct, isHidden, toast, whole } from "./util.js";
import { joke, moodOf, quote } from "./recap.js";
import { paintDay } from "./paint.js";
import { icon, I, card, more, chip, tile, tone, delta, sheet, text, dm, pager, tint } from "./ui.js";

const dialog = document.getElementById("dialog");
let today = null, latest = null;
export async function loadReview() { return [today, latest] = await Promise.all([api("/day"), api("/review")]); }

const long = d => text(d, { weekday: "long", day: "numeric", month: "long" });
const monthName = m => text(m + "-01", { month: "long", year: "numeric" });
const mover = r => h("li.row", {}, chip(r.name), h("span.grow", {}, r.name), h("span.end", {}, delta(r.pct, pct(r.pct)), h("small", {}, money(r.change, true))));

// ---------- Tag ----------
export function dayCard() {
  if (!today?.day) return null;
  const best = today.top[0], worst = today.flop[0], mark = (label, r) => r ? h("span.mover", {}, chip(r.name), h("span", {}, h("small", {}, label), h("b" + tone(r.pct), {}, pct(r.pct)))) : null;
  return h("section.card", {}, h("button.dayopen", { onclick: () => openDay() }, h("span.head", {}, h("span.grow", {}, h("b", {}, say("Tagesrückblick")), h("small", {}, `${long(today.day)}${today.live ? say(", Zwischenstand") : ""}`)), icon(I.go)),
    h("span", {}, spoken(today)),
    h("span.movers", {}, h("span.mover.sum", {}, h("span", {}, h("small", {}, say("Dein Depot")), h("b" + tone(today.change), {}, money(today.change, true)))), mark("Top", best), mark("Flop", worst))));
}

function lead(d) {
  const dax = d.marks.find(m => m.name === "DAX")?.pct, own = d.pct;
  if (own == null) return null;
  const how = Math.abs(own) < .05 ? say("Dein Depot hat sich kaum bewegt") : say("Dein Depot hat {0} {1}", pct(Math.abs(own), false, 2), own > 0 ? say("gewonnen") : say("verloren"));
  if (dax == null || Math.abs(own - dax) < .05) return how + ".";
  return say("{0} und lief {1} als der DAX.", how, own > dax ? say("besser") : say("schwächer"));
}
/** Balken links und rechts der Nulllinie, alle im selben Maßstab. */
function versus(d) {
  const rows = [{ name: say("Dein Depot"), pct: d.pct, own: true }, ...d.marks], max = Math.max(...rows.map(r => Math.abs(r.pct ?? 0)), .1);
  return h("ul.versus", {}, ...rows.map(r => {
    const bar = h("i" + (r.own ? ".own" : "")), part = Math.abs(r.pct ?? 0) / max * 50;
    bar.style.width = part + "%"; bar.style.left = (r.pct ?? 0) < 0 ? 50 - part + "%" : "50%";
    return h("li", {}, h("span", {}, r.name), h("div.zero", {}, r.pct == null ? null : bar), h("b", {}, r.pct == null ? say("offen") : pct(r.pct, true, 2)));
  }));
}
const spoken = d => joke(d, whole(Math.abs(d.change)));
function saying(d) {
  const q = quote(d), words = h("blockquote"), flip = q.original ? h("button.text", { onclick: () => show(!first) }) : null;
  let first = false;
  const show = original => { first = original; words.textContent = original ? `“${q.original}”` : say("„{0}“", q.text); words.classList.toggle("long", words.textContent.length > 120); if (flip) flip.textContent = original ? say("Übersetzung") : say("Original"); };
  show(false);
  return h("figure.saying", {}, words, h("figcaption", {}, h("span", {}, h("b", {}, q.by), h("small", {}, q.source)), flip));
}
const SCENE = { up: say("Gemalter Sonnenaufgang über dem Hafen"), down: say("Gemaltes Segelboot im Regen"), flat: say("Gemalter Seerosenteich mit Brücke") };
function scene(pct) {
  const mood = moodOf(pct), canvas = h("canvas.scene", { width: 780, height: 900, role: "img", "aria-label": SCENE[mood] });
  paintDay(canvas, mood); return canvas;
}
export async function openDay(day) {
  let d;
  try { d = day ? await api("/day?date=" + day) : today; } catch (e) { return toast(e.message); }
  const m = d.money;
  sheet(say("Tagesrückblick"), null, pager(long(d.day), d.prev && (() => openDay(d.prev)), d.next && (() => openDay(d.next))),
    h("section.card.result", {}, h("div", {}, h("span.muted", {}, d.live ? say("Zwischenstand") : say("Dein Depot")), h("div.total.big.mid", {}, money(d.change, true)), h("p.lead", {}, spoken(d)))),
    saying(d.day), h("section.card", {}, d.pct == null ? null : h("p.muted", {}, lead(d)), versus(d)),
    d.top.length ? card(say("Gewinner"), null, h("ul.rows", {}, ...d.top.map(mover))) : null,
    d.flop.length ? card(say("Verlierer"), null, h("ul.rows", {}, ...d.flop.map(mover))) : null,
    card(say("Dein Geld"), null, m.items.length ? h("div.tiles", {}, tile(say("Ausgegeben"), money(m.out)), tile(say("Eingegangen"), money(m.in))) : h("p.muted", {}, say("Keine Umsätze an diesem Tag.")),
      m.items.length ? h("ul.rows.tight", {}, ...m.items.slice(0, 5).map(t => h("li.row", {}, h("span.grow", {}, payee(t.name)), h("span.end" + (t.amount > 0 ? ".up" : ""), {}, money(t.amount, t.amount > 0))))) : null),
    d.coming.length ? card(say("Als Nächstes"), null, h("ul.rows", {}, ...d.coming.map(e => eventRow(e)))) : null);
  dialog.firstChild.classList.add("painted"); dialog.firstChild.prepend(scene(d.pct));
}
export const eventRow = e => h("li.row", {}, chip(e.name), h("span.grow", {}, e.name, h("small", {}, e.kind === "plan" ? say("Sparplan, {0}", dm(e.day)) : e.ex ? say("Dividende kommt bald") : say("Ex-Tag ca. {0}", dm(e.day)))),
  h("span.end" + (e.kind === "dividend" ? ".up" : ""), {}, (e.kind === "dividend" && !e.ex ? say("ca. ") : "") + money(e.amount, e.kind === "dividend")));

// ---------- Monat ----------
const veiled = t => (isHidden() ? t.replace(/(€|EUR)\s?\d+([.,]\d+)*|\d+([.,]\d+)*\s?(€|Euros?|EUR)/gi, money(0)) : t).replace(/(\d) (€|%)/g, "$1\u00a0$2");
let settings = () => {};
export function monthCard(openSettings) {
  settings = openSettings;
  if (!latest?.month) return null;
  return h("section.card", {}, h("button.dayopen", { onclick: () => openMonth(latest.month) }, h("span.head", {}, h("span.grow", {}, h("b", {}, say("Monatsrückblick")), h("small", {}, monthName(latest.month))), icon(I.go)),
    h("span", {}, latest.text ? veiled(latest.text.headline) : say("{0} ausgegeben{1}.", money(latest.out), latest.before ? `, ${compare(latest.out, latest.before)}` : ""))));
}
const compare = (a, b) => Math.abs(a - b) < 1 ? say("wie im Monat davor") : say("{0} {1} als im Monat davor", money(Math.abs(a - b)), a > b ? say("mehr") : say("weniger"));
async function openMonth(month) {
  let m;
  try { m = await api("/review/" + month); } catch (e) { return toast(e.message); }
  if (latest?.month === month) latest = m;
  const t = m.text, d = m.depot, max = m.categories[0]?.value || 1;
  const write = async () => { try { await api("/review/" + month, {}); openMonth(month); } catch (e) { toast(e.message); } };
  sheet(say("Monatsrückblick"), null, pager(monthName(month), m.prev && (() => openMonth(m.prev)), m.next && (() => openMonth(m.next))),
    m.running ? h("section.card", {}, h("p", { role: "status" }, say("Claude schreibt gerade deinen Rückblick. Das dauert meist unter einer Minute."))) : t ? h("section.card.words", {}, h("p.lead", {}, veiled(t.headline))) : null,
    card(say("Alltag"), null, h("div.tiles", {}, tile(say("Ausgegeben"), money(m.out), m.before ? compare(m.out, m.before) : null), tile(say("Eingegangen"), money(m.in))), t?.spending ? h("p", {}, veiled(t.spending)) : null,
      m.categories.length ? h("ul.bars", {}, ...m.categories.map(c => { const i = h("i"); i.style.width = c.value / max * 100 + "%"; return h("li", {}, h("div", {}, h("span", {}, say(c.name)), h("b", {}, money(c.value))), h("div.track", {}, i)); })) : null),
    d ? card(say("Depot"), null, h("div.tiles", {}, tile(say("Kursergebnis"), money(d.change, true), d.pct == null ? "" : pct(d.pct), d.change), tile(d.saved < 0 ? say("Abgeflossen") : say("Zugeflossen"), money(Math.abs(d.saved)), say("Depot und Cash"))), t?.depot ? h("p", {}, veiled(t.depot)) : null,
      h("ul.rows", {}, ...[...d.top, ...d.flop].map(mover))) : null,
    t?.notable.length ? card(say("Auffällig"), null, h("ul.points", {}, ...t.notable.map(n => h("li", {}, veiled(n))))) : null,
    m.error ? h("p.bad", { role: "alert" }, message(m.error)) : null,
    m.running ? null : t ? h("p.small.muted.note", {}, say("Text von Claude, Zahlen aus der App. "), h("button.text", { onclick: write }, say("Neu schreiben")))
      : m.ai ? h("button.primary", { onclick: write }, say("Text schreiben lassen")) : h("button.primary", { onclick: settings }, say("KI-Schlüssel hinterlegen")));
  dialog.firstChild.dataset.month = month;
  if (m.running) setTimeout(() => dialog.open && dialog.firstChild?.dataset.month === month && openMonth(month), 3000);
}
