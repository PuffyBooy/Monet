import { say, message, payee } from "./i18n.js";
import { api, h, money, whole, pct, num, day, toast, store } from "./util.js";
import { ring } from "./charts.js";
import { form } from "./auth.js";
import { monthCard } from "./review.js";
import { I, icon, tint, seg, card, more, chip, tile, amount, facts, brandColor, sheet, text, dm, pager } from "./ui.js";

const dialog = document.getElementById("dialog");
const COLOR = { food: "#00a888", eat: "#e76624", move: "#338ced", shop: "#e24d8b", fun: "#9887ef", digital: "#d28e05", home: "#0aac23", income: "#30a14e" }, REST = "#6b6b73";
const color = c => COLOR[c] ?? REST;
const ui = { period: store("period") ?? "month", offset: 0, all: false };
let month = null, view = null, ctx = null;

const at = d => new Date(d + "T12:00:00Z");
const name = (p, short) => ui.period === "week" ? short ? text(p.start, { day: "numeric", month: "numeric" }) : p.offset === 0 ? say("Diese Woche") : say("{0} bis {1}", dm(p.start), dm(p.end)) : text(p.start, short ? { month: "short" } : { month: "long", year: "numeric" });
const fetchView = () => api(`/spending?period=${ui.period}&offset=${ui.offset}`);
let asked = 0;
/** Zeigt einen anderen Zeitraum. Kommt eine ältere Antwort später an, zählt sie nicht mehr. */
const show = async patch => {
  const before = { ...ui }, mine = ++asked; Object.assign(ui, patch);
  try { const next = await fetchView(); if (mine !== asked) return; view = next; } catch (e) { if (mine === asked) Object.assign(ui, before); toast(e.message); }
  ctx.render();
};
const saved = async () => { dialog.close(); await ctx.load(); };

export async function loadDaily() { const mine = ++asked, got = await Promise.all([api("/spending?period=month"), fetchView()]); if (mine === asked) [month, view] = got; return got; }

/** Kommt der Browser gerade von der Bank zurück, wird die Freigabe abgeschlossen. Sonst null. */
export function connected() {
  if (location.pathname !== "/bank") return null;
  const q = new URLSearchParams(location.search);
  history.replaceState(null, "", "/");
  if (!q.get("code")) return Promise.reject(new Error(say("Die Bank wurde nicht verbunden.")));
  return api("/bank/finish", { code: q.get("code"), state: q.get("state") ?? "" });
}

// ---------- Karte in der Übersicht ----------
export function dailyCard(open) {
  if (!month?.any) return null;
  const top = month.categories.filter(c => c.value > 0).slice(0, 3), avg = month.average;
  return card(say("Diesen Monat"), more(say("Alltag"), open), h("div", {}, h("span.muted", {}, say("Ausgegeben")), h("div.mid", {}, money(month.current.out)), avg ? h("p.small.muted", {}, say("im Schnitt {0} pro Monat", whole(avg))) : null),
    top.length ? h("ul.bars", {}, ...top.map(c => bar(c, top[0].value))) : null);
}
const bar = (c, max) => { const i = tint(h("i.own"), color(c.id)); i.style.width = Math.max(0, Math.min(1, c.value / (max || 1))) * 100 + "%"; return h("li", {}, h("div", {}, h("span", {}, say(c.name)), h("b", {}, money(c.value))), h("div.track", {}, i)); };

// ---------- Seite ----------
export function daily(context) {
  ctx = context;
  const period = seg(say("Zeitraum"), [["week", say("Woche")], ["month", say("Monat")]], ui.period, period => { store("period", period); show({ period, offset: 0, all: false }); });
  const accounts = accountCard();
  if (!view.any) return [h("section.card.blank", {}, h("h2", {}, say("Noch keine Umsätze")), h("p.muted", {}, say("Lies in den Einstellungen den Export von Trade Republic ein oder verbinde dein Girokonto. Danach kommt alles von selbst.")), h("button.primary.small-btn", { onclick: ctx.settings }, say("Einrichten"))), accounts];
  const p = view.current, left = p.in - p.out, diff = view.average ? p.out - view.average : null, open = ui.offset === 0;
  return [period, h("div.columns.daily", {}, h("div.main", {},
    h("section.card", {}, pager(name(p), () => show({ offset: ui.offset + 1, all: false }), open ? null : () => show({ offset: ui.offset - 1, all: false })),
      h("div", {}, h("span.muted", {}, say("Ausgegeben")), h("div.total", {}, money(p.out)),
        diff == null ? null : h("p.change", {}, h("span.muted", {}, open ? say("Im Schnitt sind es {0}", whole(view.average)) : say("{0} {1} als im Schnitt", whole(Math.abs(diff)), diff > 0 ? say("mehr") : say("weniger"))))), columns()),
    h("div.tiles", {}, tile(say("Eingegangen"), money(p.in)), tile(left < 0 ? say("Mehr ausgegeben") : say("Übrig"), money(Math.abs(left)), null),
      tile(say("Noch fällig"), open ? money(view.due_out) : "–", open ? ui.period === "week" ? say("diese Woche") : say("diesen Monat") : null), tile(say("Fixkosten"), money(view.fixed), say("pro Monat"))),
    monthCard(ctx.settings), list()),
  h("div.side", {}, split(), recurring(), accounts))];
}

function columns() {
  const max = Math.max(...view.bars.map(b => b.out), view.average ?? 0, 1), line = h("div.avg");
  if (view.average) line.style.bottom = view.average / max * 100 + "%";
  return h("div.months", {}, h("div.plot", {}, view.average ? line : null, ...view.bars.slice(-8).map(b => { const i = h("i"); i.style.height = Math.max(1, b.out / max * 100) + "%";
    return h("button", { "aria-label": `${name(b)}, ${money(b.out)}`, "aria-pressed": String(b.offset === ui.offset), title: `${name(b)}: ${money(b.out)}`, onclick: () => show({ offset: b.offset, all: false }) }, i); })),
  h("div.names", { "aria-hidden": "true" }, ...view.bars.slice(-8).map(b => h("span", {}, name(b, true)))));
}

/** Ring der Kategorien, zuerst mit der Summe in der Mitte. */
function wheel(parts, sum) {
  const r = ring(parts, { center: i => i ? [h("strong", {}, whole(i.share * sum)), h("span", {}, i.name)] : [h("strong", {}, whole(sum)), h("span", {}, say("ausgegeben"))] });
  r.select(-1); r.classList.add("small-ring"); return r;
}
function split() {
  const items = view.categories.filter(c => c.value > 0), sum = items.reduce((s, c) => s + c.value, 0), parts = items.filter(c => COLOR[c.id]).map(c => ({ name: say(c.name), share: c.value / sum, color: color(c.id) }));
  const rest = items.filter(c => !COLOR[c.id]).reduce((s, c) => s + c.value, 0);
  if (rest) parts.push({ name: say("Weitere"), share: rest / sum, color: REST });
  return card(say("Kategorien"), null, items.length ? wheel(parts, sum) : h("p.muted", {}, say("Keine Ausgaben in diesem Zeitraum.")),
    h("ul.rows", {}, ...view.categories.map(c => h("li", {}, h("button.row", { onclick: () => openCategory(c) }, tint(h("i.spot"), color(c.id)), h("span.grow", {}, say(c.name), c.budget ? budget(c) : null),
      h("span.end", {}, money(c.value), sum && c.value > 0 ? h("small.muted", {}, pct(c.value / sum * 100, false, 0)) : null))))));
}
function budget(c) {
  const i = h("i" + (c.value > c.budget ? ".over" : ".fine")); i.style.width = Math.max(0, Math.min(1, c.value / c.budget)) * 100 + "%";
  return h("span", {}, h("small", {}, c.value > c.budget ? say("{0} über dem Budget", money(c.value - c.budget)) : say("noch {0} von {1}", money(c.budget - c.value), whole(c.budget))), h("span.track.thin", {}, i));
}

function recurring() {
  if (!view.recurring.length) return null;
  return card(say("Fixkosten und Abos"), null, h("ul.rows", {}, ...view.recurring.map(r => h("li", {}, h("button.row", { onclick: () => openRecurring(r) }, chip(payee(r.name)),
    h("span.grow", {}, payee(r.name), h("small", {}, say("{0}, ca. {1}", say(r.rhythm), dm(r.next)))), h("span.end", {}, money(r.amount, r.amount > 0)))))));
}

const row = t => h("li", {}, h("button.row", { onclick: () => openTx(t) }, chip(payee(t.name)), h("span.grow", {}, payee(t.name), h("small", {}, say(view.names[t.category]))), h("span.end" + (t.amount > 0 && t.category !== "transfer" ? ".up" : ""), {}, money(t.amount, t.amount > 0))));
const byDay = tx => { const g = new Map(); for (const t of tx) g.set(t.day, [...(g.get(t.day) ?? []), t]); return [...g].flatMap(([d, l]) => [h("h3.dayname", {}, text(d, { weekday: "long", day: "numeric", month: "long" })), h("ul.rows", {}, ...l.map(row))]); };
function list() {
  const tx = ui.all ? view.tx : view.tx.slice(0, 12);
  const c = card(say("Umsätze"), h("button.more", { onclick: addCash }, icon(I.plus), say("Bar bezahlt")), ...(tx.length ? byDay(tx) : [h("p.muted", {}, say("Keine Umsätze in diesem Zeitraum."))]),
    view.tx.length > tx.length ? h("button.text", { onclick: () => { ui.all = true; ctx.render(); } }, say("Alle {0} anzeigen", view.tx.length)) : null);
  c.classList.add("tx"); return c;
}

function accountCard() {
  const tr = ctx.data.accounts.find(a => a.id === "tr"), cash = view.accounts.find(a => a.id === "cash");
  const state = a => a.status === "loading" ? say("Umsätze werden geladen …") : a.status === "live" ? say("wird automatisch abgeglichen") : a.status === "file" ? say("aus Datei, Stand {0}", day(a.as_of)) : message(a.message);
  return card(say("Konten"), null, h("ul.rows", {}, tr ? h("li.row", {}, h("span.grow", {}, "Trade Republic", h("small", {}, say("Verrechnungskonto"))), h("span.end", {}, money(tr.cash))) : null,
    ...view.accounts.filter(a => a.id !== "cash").map(a => h("li.row", {}, h("span.grow", {}, a.name, h("small" + (["live", "file", "loading"].includes(a.status) ? "" : ".down"), {}, state(a))), h("span.end", {}, money(a.value)))),
    cash ? h("li", {}, h("button.row", { onclick: setCash }, h("span.grow", {}, say("Bargeld"), h("small", {}, say("Behebungen zählen automatisch dazu"))), h("span.end", {}, money(cash.value)))) : null),
  h("button.text", { onclick: ctx.settings }, say("Girokonto verbinden")), cash ? null : h("button.text", { onclick: setCash }, say("Bargeld mitführen")));
}

// ---------- Fenster ----------
const pickCategory = current => h("label", {}, say("Kategorie"), h("select", { name: "category" }, ...Object.entries(view.names).map(([v, t]) => h("option", { value: v, selected: v === current }, say(t)))));
const source = { user: say("von dir"), ai: say("von der KI"), auto: say("automatisch"), none: say("noch offen"), pair: say("zwischen deinen Konten erkannt") };

function openTx(t) {
  sheet(payee(t.name), brandColor(t.name, color(t.category)), h("section.card", {}, h("div.total", {}, money(t.amount, t.amount > 0)), facts([[say("Datum"), day(at(t.day) / 1000)], [say("Zugeordnet"), source[t.source]], t.note ? [say("Verwendungszweck"), t.note] : null])),
    card(say("Zuordnung"), null, form([pickCategory(t.category), h("label.switch", {}, h("span.grow", {}, say("Für alle Umsätze von {0}", t.name)), h("input", { type: "checkbox", role: "switch", name: "all", checked: t.account !== "cash" }))], say("Übernehmen"), async fd => {
      await api("/tx/" + encodeURIComponent(t.id), { category: fd.get("category"), everywhere: fd.has("all") }, "PUT"); await saved(); })),
    t.account === "cash" ? h("button.text.bad", { onclick: async () => { await api("/tx/" + encodeURIComponent(t.id), null, "DELETE"); await saved(); } }, say("Eintrag löschen")) : null);
}
function openCategory(c) {
  const tx = view.tx.filter(t => t.category === c.id);
  sheet(say(c.name), null, h("section.card", {}, h("div", {}, h("span.muted", {}, name(view.current)), h("div.total", {}, money(c.value)), h("p.small.muted", {}, say("{0} davor {1}", ui.period === "week" ? say("Woche") : say("Monat"), money(c.before))))),
    card(say("Budget pro Monat"), null, form([h("label", {}, say("Betrag in Euro, leer für kein Budget"), h("input", { name: "limit", inputmode: "decimal", value: view.budgets[c.id] ? num(view.budgets[c.id], 2) : null }))], say("Speichern"), async fd => {
      await api("/budgets/" + c.id, { limit: fd.get("limit").trim() ? amount(fd.get("limit")) : null }, "PUT"); await saved(); })),
    tx.length ? card(say("Umsätze"), null, ...byDay(tx)) : null);
}
function openRecurring(r) {
  sheet(payee(r.name), brandColor(r.name, color(r.category)), h("section.card", {}, h("div.total", {}, money(r.amount, r.amount > 0)), facts([[say("Rhythmus"), say(r.rhythm)], [say("Nächstes Mal etwa"), day(at(r.next) / 1000)], [say("Pro Monat"), money(Math.abs(r.monthly))], [say("Pro Jahr"), money(Math.abs(r.monthly) * 12)], [say("Bisher erkannt"), say("{0} Buchungen", r.count)]])),
    h("button.text.bad", { onclick: async () => { try { await api("/recurring/" + encodeURIComponent(r.key), null, "DELETE"); await saved(); } catch (e) { toast(e.message); } } }, say("Das ist nicht wiederkehrend")));
}
function setCash() {
  const cash = view.accounts.find(a => a.id === "cash");
  sheet(say("Bargeld"), null, h("section.card", {}, h("p.muted", {}, say("Zähl einmal, was du eingesteckt hast. Behebungen am Bankomat kommen dann von selbst dazu, bar Bezahltes trägst du mit einem Tipp ein.")),
    form([h("label", {}, say("Bargeld jetzt in Euro"), h("input", { name: "value", inputmode: "decimal", required: true, value: cash ? num(cash.value, 2) : null }))], say("Speichern"), async fd => { await api("/cash", { value: amount(fd.get("value")) }, "PUT"); await saved(); })),
  cash ? h("button.text.bad", { onclick: async () => { try { await api("/cash", { value: null }, "PUT"); await saved(); } catch (e) { toast(e.message); } } }, say("Bargeld nicht mehr mitführen")) : null);
}
function addCash() {
  const today = new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Vienna" });
  sheet(say("Bar bezahlt"), null, h("section.card", {}, form([h("label", {}, say("Betrag in Euro"), h("input", { name: "amount", inputmode: "decimal", required: true })), h("label", {}, say("Wofür"), h("input", { name: "name", required: true, maxlength: 80 })),
    pickCategory("food"), h("label", {}, say("Datum"), h("input", { name: "day", type: "date", required: true, value: today }))], say("Eintragen"), async fd => {
    const v = Math.abs(amount(fd.get("amount"))); await api("/tx", { name: fd.get("name"), day: fd.get("day"), category: fd.get("category"), amount: fd.get("category") === "income" ? v : -v }); await saved(); })));
}
