import { say, message, adopt, lang } from "./i18n.js";
import { api, h, money, whole, pct, num, day, clock, toast, setHidden, isHidden, store } from "./util.js";
import { lineChart, donut, bubbles } from "./charts.js";
import { I, icon, tint, seg, tone, delta, card, more, chip, tile, amount, facts, brandColor, setLogos } from "./ui.js";
import { daily, dailyCard, loadDaily, connected } from "./daily.js";
import { dayCard, loadReview } from "./review.js";
import { goalsCard, calendarCard, loadPlan } from "./plan.js";
import { form, gate, showLogin, showSetup } from "./auth.js";
import { openSettings } from "./settings.js";

const app = document.getElementById("app"), dialog = document.getElementById("dialog");
const RANGES = ["1T", "1W", "1M", "3M", "1J", "MAX"], RANGE = { "1T": say("1T"), "1J": say("1J"), MAX: "Max" };
const PAGES = [["home", say("Übersicht"), "M4 13h6V4H4v9Zm0 7h6v-4H4v4Zm10 0h6v-9h-6v9Zm0-16v4h6V4h-6Z"], ["daily", say("Alltag"), "M4 7h13a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h11M16 13.5h.01"],
  ["list", say("Depot"), "M4 6h16M4 12h16M4 18h10"],
  ["split", say("Analyse"), "M12 3v9h9M20.5 15.5A9 9 0 1 1 8.5 3.7"], ["things", say("Sachwerte"), "M3 7.5 12 3l9 4.5v9L12 21l-9-4.5v-9Zm0 0 9 4.5 9-4.5M12 12v9"]];
const COLORS = ["#e76624", "#338ced", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef"], CASH = "#74747c", REST = "#55555c", THING = "#b98a5e", GIRO = "#4fb3bf";
const KIND = { etf: "#338ced", stock: "#e76624", cash: CASH, crypto: "#9887ef", thing: THING, giro: GIRO };
const CATEGORIES = { vehicle: say("Fahrzeug"), watch: say("Uhr und Schmuck"), tech: say("Technik"), property: say("Immobilie"), collectible: say("Sammlerstück"), other: say("Sonstiges") };
const ui = { page: "home", span: store("span") ?? "3M", scope: store("scope") ?? "all", sort: "value", by: "position", xray: false, xview: "bubbles", pick: null };
let data = null, points = [], xray = null, colors = {}, busy = false, timer = null;

// ---------- Bausteine ----------
const set = patch => { Object.assign(ui, patch); render(); };
const go = page => { Object.assign(ui, { page, pick: null }); render(); scrollTo(0, 0); };

function paint() {
  // Farbe des Logos. Ohne bekannte Marke entscheidet der Kaufwert, damit nichts mit dem Tageskurs springt.
  colors = {};
  [...data.positions].sort((a, b) => (b.cost ?? b.value) - (a.cost ?? a.value)).forEach((p, i) => { colors[p.name] = brandColor(p.name, COLORS[i] ?? REST, p.isin); });
}

// ---------- Übersicht ----------
function notice() {
  const tr = data.accounts.find(a => a.id === "tr");
  if (!data.positions.length) return [say("Noch keine Daten in der App."), say("Einrichten")];
  if (tr?.status === "reauth") return [say("Trade Republic braucht eine neue Bestätigung."), say("Verbinden")];
  if (data.missing.length) return [say("Kein Kurs für {0}.", data.missing.join(", ")), null];
  if (data.last_sync && Date.now() / 1000 - data.last_sync > 3 * data.sync_minutes * 60) return [say("Die Daten sind gerade nicht aktuell."), null];
}

const positionRow = p => h("li", {}, h("button.row", { onclick: () => openPosition(p) }, chip(p.name, colors[p.name], p.isin),
  h("span.grow", {}, p.name, h("small", {}, p.kind === "crypto" ? `${num(p.qty, 4)}` : say("{0} Stück", num(p.qty, 2)))),
  h("span.end", {}, money(p.value), h("small" + tone(p.gain), {}, p.gain_pct == null ? "" : pct(p.gain_pct)))));
const thingRow = a => h("li", {}, h("button.row", { onclick: () => openThing(a.id) }, chip(a.name, THING),
  h("span.grow", {}, a.name, h("small", {}, CATEGORIES[a.category])), h("span.end", {}, money(a.value), h("small" + tone(a.gain), {}, pct(a.gain_pct)))));

function kinds() {
  const t = {};
  for (const p of data.positions) t[p.kind] = (t[p.kind] ?? 0) + p.value;
  if (data.cash > 0) t.cash = data.cash;
  if (data.assets_total > 0) t.thing = data.assets_total;
  if (data.wallet_total > 0) t.giro = data.wallet_total;
  return Object.entries(t).map(([k, v]) => ({ name: k === "thing" ? say("Sachwerte") : k === "giro" ? say("Girokonto und Bargeld") : say(data.kinds[k] ?? "Sonstiges"), share: v / data.net, value: v, color: KIND[k] ?? REST })).sort((a, b) => b.value - a.value);
}

function home() {
  const n = notice(), extra = data.assets.length || data.wallet.length, all = ui.scope === "all" || !extra, chart = h("div.chart"), first = points[0], last = points.at(-1), k = kinds();
  const change = first && last ? last.value - last.invested - (first.value - first.invested) : null;
  const names = { "1T": say("heute"), "1W": say("in einer Woche"), "1M": say("in einem Monat"), "3M": say("in drei Monaten"), "1J": say("in einem Jahr"), MAX: say("seit Beginn") };
  return [n ? h("div.notice", {}, n[0], n[1] ? h("button", { onclick: settings }, n[1]) : null) : null,
    h("div.columns", {}, h("div.main", {},
      h("section.card.hero", {}, h("div", {}, h("header.head", {}, h("span.muted", {}, all ? say("Gesamtvermögen") : say("Depot und Cash")),
        extra ? seg(say("Umfang"), [["all", say("Alles")], ["depot", say("Depot")]], ui.scope, async v => { ui.scope = v; store("scope", v); await reload(); }) : null), h("div.total", {}, money(all ? data.net : data.total))),
        change == null ? null : h("p.change", {}, delta(change, money(change, true)), h("span.muted", {}, say("Ergebnis {0}", names[ui.span]))),
        chart, seg(say("Zeitraum"), RANGES.map(r => [r, RANGE[r] ?? r]), ui.span, async r => { ui.span = r; store("span", r); await reload(); })),
      h("div.tiles", {}, tile(say("Heute"), money(data.day, true), pct(data.day_pct, true, 2), data.day), tile(say("Seit Kauf"), money(data.gain, true), data.gain_pct == null ? "" : pct(data.gain_pct), data.gain),
        tile(say("Investiert"), money(data.cost), say("in Wertpapiere")), tile("Cash", money(data.cash), data.total ? say("{0} vom Depot", pct(data.cash / data.total * 100, false)) : "")),
      dayCard(colors), card(say("Positionen"), more(say("Depot"), () => go("list")), h("ul.rows", {}, ...data.positions.slice(0, 5).map(positionRow)))),
    h("div.side", {},
      goalsCard(load), dailyCard(() => go("daily")),
      card(say("Verteilung"), more(say("Analyse"), () => go("split")), h("div.ring", {}, donut(k, { center: whole(data.net), sub: say("Gesamt") })), legend(k)),
      data.assets.length ? card(say("Sachwerte"), more(say("Alle"), () => go("things")), h("ul.rows", {}, ...data.assets.slice(0, 3).map(thingRow))) : null)),
    () => lineChart(chart, points, { second: "invested", span: ui.span })];
}
const legend = (items, pick) => h("ul.legend", {}, ...items.map((i, n) => h("li", {}, tint(h(pick ? "button" : "div", pick ? { "aria-pressed": String(ui.pick === n), onclick: () => pick(n) } : {}, h("i"), h("span.grow", {}, i.name), h("span.muted", {}, money(i.value)), h("b", {}, pct(i.share * 100, false))), i.color))));

// ---------- Positionen ----------
function list() {
  const by = { value: p => p.value, day: p => p.day, gain: p => p.gain_pct ?? -1e9 }[ui.sort], items = [...data.positions].sort((a, b) => by(b) - by(a));
  const state = a => a.status === "live" ? say("verbunden, {0}", clock(a.as_of)) : a.status === "reauth" ? say("neu verbinden") : a.status === "error" ? say("gerade nicht erreichbar") : a.as_of ? say("Bestand vom {0}, Kurse automatisch", day(a.as_of)) : say("Bestand aus Datei");
  return [seg(say("Sortieren"), [["value", say("Wert")], ["day", say("Heute")], ["gain", say("Rendite")]], ui.sort, sort => set({ sort })),
    h("section.card", {}, h("ul.rows", {}, ...items.map(p => ui.sort !== "day" ? positionRow(p) : h("li", {}, h("button.row", { onclick: () => openPosition(p) }, chip(p.name, colors[p.name], p.isin), h("span.grow", {}, p.name, h("small", {}, p.price == null ? "" : say("{0} €", num(p.price, 2)))),
      h("span.end", {}, delta(p.day, money(p.day, true)), h("small", {}, money(p.value))))))), items.length ? null : h("p.muted", {}, say("Noch keine Positionen. Lies in den Einstellungen deinen Bestand ein."))),
    calendarCard(colors), card(say("Depotkonten"), null, h("ul.rows", {}, ...data.accounts.map(a => h("li.row", {}, h("span.grow", {}, a.name, h("small", {}, state(a))), h("span.end", {}, money(a.value), h("small", {}, a.cash > 0 ? say("davon Cash {0}", money(a.cash)) : say("ohne Cash")))))))];
}

// ---------- Analyse ----------
function groups() {
  if (ui.by === "kind") return kinds();
  if (ui.by === "account") return [...data.accounts.map((a, i) => ({ name: a.name, value: a.value, color: COLORS[i] })), { name: say("Sachwerte"), value: data.assets_total, color: THING }, ...data.wallet.map(a => ({ name: a.id === "cash" ? say("Bargeld") : a.name, value: a.value, color: a.id === "cash" ? CASH : GIRO }))].filter(x => x.value > 0).map(x => ({ ...x, share: x.value / data.net })).sort((a, b) => b.value - a.value);
  const items = data.positions.map(p => ({ name: p.name, value: p.value, color: colors[p.name] }));
  const big = items.filter(i => i.value / data.total >= .003), small = items.filter(i => i.value / data.total < .003);
  if (small.length) big.push({ name: say("{0} kleine Positionen", small.length), value: small.reduce((s, i) => s + i.value, 0), color: REST });
  if (data.cash > 0) big.push({ name: "Cash", value: data.cash, color: CASH });
  return big.map(i => ({ ...i, share: i.value / data.total })).filter(i => i.value > 0).sort((a, b) => b.share - a.share);
}

function split() {
  const bars = ui.by === "sector" || ui.by === "country", out = [seg(say("Aufteilung"), [["position", "Position"], ["kind", say("Art")], ["sector", say("Branche")], ["country", say("Land")], ["account", say("Konto")]], ui.by, by => set({ by, pick: null }))];
  if (bars) {
    const items = xray[ui.by === "sector" ? "sectors" : "countries"], top = items[0]?.share || 1;
    return [...out, card(ui.by === "sector" ? say("Nach Branche") : say("Nach Land"), null, h("p.muted.small", {}, say("ETFs zählen mit ihrem echten Inhalt. Anteil an Depot und Cash.")),
      h("ul.bars", {}, ...items.slice(0, 14).map(i => { const b = h("i"); b.style.width = i.share / top * 100 + "%"; return h("li", {}, h("div", {}, h("span", {}, say(i.name)), h("b", {}, pct(i.share * 100, false))), h("div.track", {}, b)); }))), source()];
  }
  const items = groups(), pick = n => set({ pick: ui.pick === n ? null : n }), p = items[ui.pick], x = ui.by === "position" && ui.xray;
  const total = ui.by === "position" ? data.total : data.net;
  const toggle = ui.by === "position" && xray.opened.length ? h("label.switch", {}, "X-Ray", h("input", { type: "checkbox", role: "switch", checked: ui.xray, onchange: e => set({ xray: e.target.checked, pick: null }) })) : null;
  if (x) return [...out, ...xrayView(toggle)];
  return [...out, card({ position: say("Nach Position"), kind: say("Nach Anlageart"), account: say("Nach Konto") }[ui.by], toggle,
    h("div.wide", {}, h("div.ring", {}, donut(items, { center: p ? pct(p.share * 100, false) : whole(total), sub: p ? p.name : ui.by === "position" ? say("Depot und Cash") : say("Gesamt"), active: ui.pick, pick })), legend(items, pick)))];
}
const source = () => h("p.muted.small.note", {}, xray.opened.map(o => say("{0} zerlegt, Stand {1}.", o.name, o.as_of ? day(Date.parse(o.as_of) / 1000) : say("unbekannt"))).join(" "), xray.opened.some(o => !o.complete) ? say(" Vorläufig nur die größten Firmen einzeln.") : "", xray.closed.length ? say(" Noch nicht zerlegt: {0}.", xray.closed.join(", ")) : "");

function xrayView(toggle) {
  const own = xray.firms.filter(f => f.direct + f.via > .005 && f.direct > 0), only = xray.firms.filter(f => !f.direct), shown = [...own, ...only.slice(0, 6)], mark = f => (f.direct && colors[f.name]) || brandColor(f.name, "#8d8d95");
  const used = shown.reduce((s, f) => s + f.direct + f.via, 0), cash = data.cash / data.total, rest = Math.max(0, 1 - used - cash);
  const balls = [...shown.map(f => ({ name: f.name, share: f.direct + f.via, color: mark(f), f })), { name: say("Übrige"), share: rest, color: "#4b5563" }, { name: "Cash", share: cash, color: CASH }].filter(b => b.share > .005).sort((a, b) => b.share - a.share);
  const box = h("div.balls"), info = h("p.pickinfo", { role: "status" }, say("Tippe auf eine Kugel."));
  const pick = b => info.replaceChildren(h("b", {}, b.name + " "), b.f ? say("{0} direkt, {1} über ETFs", pct(b.f.direct * 100, false), pct(b.f.via * 100, false)) : b.name === "Cash" ? money(data.cash) : xray.opened.every(o => o.complete) ? say("{0} weitere Firmen und kleine Reste", num(xray.count - shown.length, 0)) : say("alle weiteren Firmen und kleine Reste"));
  const column = (title, items) => h("div.column", {}, h("h3", {}, title), ...items.map(i => { const e = tint(h("div", { title: `${i.name} ${pct(i.share * 100, false)}` }, i.share > .035 ? h("span", {}, i.name) : null, i.share > .035 ? h("b", {}, pct(i.share * 100, false)) : null), i.color); e.style.height = Math.max(4, i.share * 460) + "px"; return e; }));
  const before = groups(), etf = data.positions.filter(p => p.kind === "etf");
  const after = [...balls].sort((a, b) => b.share - a.share), top = after.find(b => b.f), max = Math.max(...shown.map(f => f.direct + f.via));
  return [card(say("Nach Firma"), toggle, h("p.lead", {}, h("b", {}, pct(top.share * 100, false)), say(" deines Depots {0} {1}.", top.f.direct ? say("stecken wirklich in") : say("stecken in"), top.name)),
    seg(say("Darstellung"), [["bubbles", say("Kugeln")], ["compare", say("Vergleich")]], ui.xview, xview => set({ xview })),
    ui.xview === "bubbles" ? h("div", {}, box, info) : h("div.compare", {}, column(say("Im Depot"), before), column(say("Wirklich"), after))),
    card(say("Firmen"), null, h("div.keys", {}, tint(h("span", {}, h("i"), say("direkt")), "#3fd8cc"), tint(h("span", {}, h("i"), say("über ETFs")), "#a992ff")),
      h("ul.bars", {}, ...shown.map(f => { const a = h("i"), b = h("i.via"); a.style.width = f.direct / max * 100 + "%"; b.style.width = f.via / max * 100 + "%"; return h("li", {}, h("div", {}, h("span", {}, f.name), h("b", {}, pct((f.direct + f.via) * 100, false))), h("div.track", {}, f.direct ? a : null, b)); }))),
    source(), () => ui.xview === "bubbles" && bubbles(box, balls, pick)];
}

// ---------- Sachwerte ----------
function things() {
  const add = h("button.primary.small-btn", { onclick: () => editThing() }, icon(I.plus), say("Hinzufügen"));
  if (!data.assets.length) return [h("section.card.blank", {}, h("h2", {}, say("Motorrad, Uhr, Technik")), h("p.muted", {}, say("Trag ein, was du besitzt. Die App schätzt den aktuellen Wert und zeigt dir, was es verliert oder gewinnt.")), add)];
  const paid = data.assets.reduce((s, a) => s + a.price, 0), diff = data.assets_total - paid;
  return [h("div.tiles", {}, tile(say("Wert heute"), money(data.assets_total)), tile(diff < 0 ? say("Wertverlust") : say("Wertsteigerung"), money(diff, true), pct(diff / paid * 100), diff)),
    h("section.card", {}, h("ul.rows", {}, ...data.assets.map(thingRow))), add];
}

function editThing(a) {
  const f = (label, attrs) => h("label", {}, label, h("input", attrs));
  dialog.replaceChildren(h("div.sheet", {}, h("header.bar", {}, h("h1", {}, a ? say("Bearbeiten") : say("Neuer Sachwert")), h("button.done", { onclick: () => a ? openThing(a.id) : dialog.close() }, say("Abbrechen"))),
    h("section.card", {}, form([f(say("Bezeichnung"), { name: "name", required: true, maxlength: 80, value: a?.name, placeholder: say("Marke und Modell") }),
      h("label", {}, say("Art"), h("select", { name: "category" }, ...Object.entries(CATEGORIES).map(([v, t]) => h("option", { value: v, selected: v === a?.category }, t)))),
      h("label", {}, say("Angaben für die Schätzung"), h("textarea", { name: "details", rows: 3, maxlength: 600, placeholder: say("Baujahr, Kilometer, Zustand, Extras") }, a?.details ?? "")),
      f(say("Gekauft am"), { name: "bought", type: "date", required: true, value: a?.bought }), f(say("Kaufpreis in Euro"), { name: "price", inputmode: "decimal", required: true, value: a ? num(a.price, 2) : null })], say("Speichern"), async fd => {
      const r = await api(a ? `/assets/${a.id}` : "/assets", { ...Object.fromEntries(fd), price: amount(fd.get("price")) }, a ? "PUT" : "POST"); await load(); openThing(r.id); }))));
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
async function openThing(id) {
  const a = await api("/assets/" + id), e = a.estimate, chart = h("div.chart.low"), again = async () => { await load(); if (dialog.open) openThing(id); };
  const estimate = async () => { try { await api(`/assets/${id}/estimate`, {}); openThing(id); } catch (x) { toast(x.message); } };
  dialog.replaceChildren(h("div.sheet", { "data-id": id }, h("header.bar", {}, h("h1", {}, a.name), h("button.done", { onclick: () => dialog.close() }, say("Fertig"))),
    h("section.card", {}, h("div", {}, h("span.muted", {}, say("Wert {0}", { buy: say("laut Kaufpreis"), ai: say("laut Schätzung"), manual: say("laut dir") }[a.source])), h("div.total", {}, money(a.value)), h("p.change", {}, delta(a.gain, `${money(a.gain, true)}  ${pct(a.gain_pct)}`), h("span.muted", {}, say("seit Kauf")))), chart),
    card(say("Schätzung per KI"), null, a.running ? h("p", { role: "status" }, say("Claude sucht gerade nach vergleichbaren Angeboten. Das dauert meist unter einer Minute.")) : null,
      a.error ? h("p.bad", { role: "alert" }, message(a.error)) : null,
      e ? h("div.stack", {}, h("div.tiles", {}, tile(say("Spanne"), say("{0} bis {1}", whole(e.low).replace(" €", ""), whole(e.high)), say("Sicherheit {0}", say(e.confidence))), tile(say("In einem Jahr"), whole(e.in_12_months), pct((e.in_12_months / e.value - 1) * 100), e.in_12_months - e.value)),
        h("p", {}, e.reason), e.adopted ? null : h("p.notice", {}, say("Neue Schätzung: {0}. Das weicht stark ab und wurde nicht übernommen.", money(e.value)), h("button", { onclick: async () => { await api(`/assets/${id}/value`, { value: e.value }); again(); } }, say("Übernehmen"))),
        e.sources.length ? h("p.small", {}, say("Quellen: "), ...e.sources.flatMap((u, i) => [i ? ", " : "", h("a", { href: u, target: "_blank", rel: "noreferrer" }, new URL(u).hostname.replace("www.", ""))])) : null, h("p.small.muted", {}, say("Geschätzt am {0}, wird alle 30 Tage erneuert.", day(Date.parse(e.day) / 1000))))
        : a.running ? null : h("p.muted", {}, say("Sucht aktuelle Angebote für vergleichbare Stücke und schätzt daraus den Verkaufspreis.")),
      a.running ? null : a.ai ? h("button.primary", { onclick: estimate }, e ? say("Neu schätzen") : say("Wert schätzen")) : h("button.primary", { onclick: settings }, say("KI-Schlüssel hinterlegen"))),
    card(say("Selbst festlegen"), null, form([h("label", {}, say("Wert heute in Euro"), h("input", { name: "value", inputmode: "decimal", required: true }))], say("Übernehmen"), async fd => { await api(`/assets/${id}/value`, { value: amount(fd.get("value")) }); again(); })),
    card(say("Angaben"), more(say("Bearbeiten"), () => editThing(a)), facts([[say("Art"), CATEGORIES[a.category]], [say("Gekauft"), day(Date.parse(a.bought) / 1000)], [say("Kaufpreis"), money(a.price)], a.details ? ["Details", a.details] : null]), removal(id))));
  if (!dialog.open) dialog.showModal();
  lineChart(chart, a.series, { span: "MAX" });
  if (a.running) setTimeout(() => dialog.open && dialog.firstChild?.dataset.id == id && again().catch(x => toast(x.message)), 3000);
}
function removal(id) {
  const b = h("button.text.bad", { onclick: async () => {
    if (b.dataset.sure) { await api("/assets/" + id, null, "DELETE"); dialog.close(); return load(); }
    b.dataset.sure = "1"; b.textContent = say("Wirklich löschen? Noch einmal tippen");
  } }, say("Sachwert löschen")); return b;
}
// ---------- Position ----------
/** Wie bei Trade Republic: Die Seite einer Aktie nimmt die Farbe ihres Logos an. */
const branded = (color, ...kids) => { const s = h("div.sheet.brand", {}, ...kids); s.style.setProperty("--accent", color); s.style.setProperty("--chart", color); return s; };
async function openPosition(p) {
  let span = "1J"; const chart = h("div.chart.low"), ranges = h("div");
  const need = p.buy_price && p.price < p.buy_price ? (p.buy_price / p.price - 1) * 100 : null;
  const draw = async () => { ranges.replaceChildren(seg(say("Zeitraum"), ["1M", "3M", "1J", "MAX"].map(r => [r, RANGE[r] ?? r]), span, v => { span = v; draw(); })); lineChart(chart, await api(`/history/${p.isin}?span=${span}`), { price: true, span }); };
  dialog.replaceChildren(branded(colors[p.name], h("header.bar", {}, chip(p.name, colors[p.name], p.isin), h("h1", {}, p.name), h("button.done", { onclick: () => dialog.close() }, say("Fertig"))),
    h("section.card", {}, h("div", {}, h("span.muted", {}, say("Dein Wert")), h("div.total", {}, money(p.value)), p.gain == null ? null : h("p.change", {}, delta(p.gain, `${money(p.gain, true)}  ${pct(p.gain_pct)}`), h("span.muted", {}, say("seit Kauf"))))),
    card(say("Kurs"), p.price == null ? null : h("b", {}, say("{0} €", num(p.price, 2))), chart, ranges, need == null ? null : h("p.muted", {}, say("Bis zu deinem Einstand fehlen {0}.", pct(need, false)))),
    card("Details", null, facts([[say("Heute"), money(p.day, true)], [say("Stück"), num(p.qty, 6)], [say("Einstand"), p.buy_price ? say("{0} €", num(p.buy_price, 2)) : say("unbekannt")], [say("Anteil am Depot"), pct(p.share * 100, false)], [say("Konto"), p.accounts.map(a => a.name).join(", ")], p.ts ? [say("Kurs von"), `${day(p.ts)}, ${clock(p.ts)}`] : null, ["ISIN", p.isin]]))));
  dialog.showModal(); dialog.scrollTop = 0; await draw();
}

// ---------- Ablauf ----------
function render() {
  if (!data) return;
  const title = PAGES.find(p => p[0] === ui.page)[1], body = { home, daily: () => daily({ data, load, settings, render }), list, split, things }[ui.page](), after = typeof body.at(-1) === "function" ? body.pop() : null;
  app.replaceChildren(h("nav.tabs", { "aria-label": say("Bereiche") }, ...PAGES.map(([id, name, d]) => h("button", { "aria-current": id === ui.page ? "page" : null, onclick: () => go(id) }, icon(d), h("span", {}, name)))),
    h("div.page", {}, h("header.top", {}, h("div", {}, h("h1", {}, title), h("span.small.muted", {}, data.last_sync ? say("Stand {0}", clock(data.last_sync)) : "")), h("div.icons", {},
      h("button.icon", { "aria-label": say("Beträge ausblenden"), "aria-pressed": String(isHidden()), onclick: () => { setHidden(!isHidden()); render(); } }, icon(I.eye)),
      h("button.icon#refresh" + (busy ? ".spin" : ""), { "aria-label": say("Aktualisieren"), onclick: () => refresh() }, icon(I.refresh)),
      h("button.icon", { "aria-label": say("Einstellungen"), onclick: settings }, icon(I.gear)))), ...body.filter(Boolean)));
  app.removeAttribute("aria-busy"); after?.();
}
const history_ = () => api(`/history?span=${ui.span}&scope=${ui.scope}`);
async function reload() { points = await history_(); render(); }
async function load() { [data, points, xray] = await Promise.all([api("/portfolio"), history_(), api("/xray"), loadDaily(), loadReview(), loadPlan()]); setLogos(data.logos); paint(); render(); }
async function refresh(quiet) {
  if (busy) return;
  busy = true; document.getElementById("refresh")?.classList.add("spin");
  try { await api("/refresh", {}); await load(); } catch (e) { if (!quiet) toast(e.message); } finally { busy = false; document.getElementById("refresh")?.classList.remove("spin"); }
}
const logout = () => { clearInterval(timer); data = null; showLogin(start); };
const settings = () => openSettings({ data: () => data, load, refresh, logout }).catch(e => toast(e.message));
async function start() {
  const s = await api("/state");
  if (adopt(s.lang)) return;
  if (!s.setup) return showSetup(start);
  if (!s.authed) return showLogin(start);
  // Der Server braucht die Sprache für die Texte von Claude.
  if (!s.lang || store("langsync")) { await api("/language", { lang }, "PUT"); store("langsync", ""); }
  await connected();
  await load(); refresh(true);
  clearInterval(timer); timer = setInterval(() => document.visibilityState === "visible" && refresh(true), 300_000);
}
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && data) refresh(true); });
addEventListener("loggedout", () => { if (data) logout(); });
let resize, width = innerWidth; addEventListener("resize", () => { if (innerWidth === width) return; width = innerWidth; clearTimeout(resize); resize = setTimeout(render, 120); });
start().catch(e => gate(say("Nicht erreichbar"), h("p", {}, e.message), h("button.primary", { onclick: () => location.reload() }, say("Noch einmal versuchen"))));
