import { say, message, adopt, lang } from "./i18n.js";
import { api, h, money, whole, pct, num, day, clock, sleep, toast, setHidden, isHidden, store } from "./util.js";
import { lineChart, ring, spark, outlook } from "./charts.js";
import { stage, thumb } from "./photo.js";
import { flow, mood, motif } from "./water.js";
import { arrive, glide, grow, parts, tween } from "./feel.js";
import { I, icon, tint, seg, tone, delta, card, more, chip, glyph, tile, amount, facts, brandColor, setLogos, shareRow, strip, logo, opening, waiting } from "./ui.js";
import { daily, dailyCard, loadDaily, connected } from "./daily.js";
import { recapCards, loadReview } from "./review.js";
import { friends, openFriendLink, staleFriends } from "./friends.js";
import { calendarCard, loadPlan } from "./plan.js";
import { goalsCard, hasGoals } from "./goals.js";
import { askCard, loadAsk } from "./ask.js";
import { DOCUMENTS, form, gate, showConfirm, showDocument, showLogin, showSetup } from "./auth.js";
import { consent } from "./apps.js";
import { newDepot, openDepot } from "./depot.js";
import { loadExtras, openPlugins, tilesCard } from "./plugins.js";
import { useTheme } from "./theme.js";
import { showAdmin } from "./admin.js";
import { openSettings, welcome } from "./settings.js";

const app = document.getElementById("app"), dialog = document.getElementById("dialog");
const RANGES = ["1T", "1W", "1M", "3M", "YTD", "1J", "MAX"], RANGE = { "1T": say("1T"), YTD: String(new Date().getFullYear()), "1J": say("1J"), MAX: "Max" };
const SINCE = { "1T": say("heute"), "1W": say("in einer Woche"), "1M": say("in einem Monat"), "3M": say("in drei Monaten"), YTD: say("in diesem Jahr"), "1J": say("in einem Jahr"), MAX: say("seit Beginn") };
const PAGES = [["home", say("Übersicht"), "M3 17l5.5-6 4 3.5L21 6"], ["daily", say("Alltag"), "M3.5 6.5h17v11h-17zM3.5 10.5h17"], ["list", say("Depot"), "M4 7h16M4 12h16M4 17h9"],
  ["split", say("Analyse"), "M12 4.5l8.5 4.2L12 13 3.5 8.7zM3.5 14.5L12 18.7l8.5-4.2"], ["things", say("Sachwerte"), "M4 4h8l8.5 8.5-8 8L4 12zM8.2 8.2h.01"], ["friends", say("Freunde"), "M4 19v-5h5v5M9 19V7h6v12M15 19v-8h5v8M3 19h18"]];
const COLORS = ["#e76624", "#338ced", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef"], CASH = "#a3a8ad", REST = "#4d7f86", THING = "#b98a5e", GIRO = "#4fb3bf";
const KIND = { etf: "#338ced", stock: "#e76624", cash: CASH, crypto: "#9887ef", thing: THING, giro: GIRO };
const CATEGORIES = { vehicle: say("Fahrzeug"), watch: say("Uhr und Schmuck"), tech: say("Technik"), property: say("Immobilie"), collectible: say("Sammlerstück"), other: say("Sonstiges") };
const ui = { page: store("page") || "home", unit: store("unit") || "eur", span: store("span") || "3M", scope: store("scope") ?? "all", sort: store("sort") || "value", by: store("by") || "firm", more: false, thing: null, fresh: true };
/** Form der zuletzt gezeigten Kurve und der zuletzt gezeigte Betrag. Von dort bewegt sich die Übersicht weiter. */
let shape = null, sumShown = null;
let data = null, points = [], xray = null, colors = {}, busy = null, timer = null;

// ---------- Bausteine ----------
const set = patch => { Object.assign(ui, patch); render(); };
const go = page => {
  // Ein Tipp auf den offenen Bereich führt nach oben.
  if (page === ui.page) return scrollTo({ top: 0, behavior: "smooth" });
  const at = id => PAGES.findIndex(p => p[0] === id), side = Math.sign(at(page) - at(ui.page));
  store("page", page); Object.assign(ui, { page, fresh: true }); shape = null; render(); scrollTo(0, 0);
  const el = app.querySelector(".page"); el.classList.add("in"); arrive(parts(el), side);
};

function paint() {
  // Farbe des Logos. Ohne bekannte Marke entscheidet der Kaufwert, damit nichts mit dem Tageskurs springt.
  colors = {};
  [...data.positions].sort((a, b) => (b.cost ?? b.value) - (a.cost ?? a.value)).forEach((p, i) => { colors[p.name] = brandColor(p.name, COLORS[i] ?? REST, p.isin); });
}

// ---------- Übersicht ----------
function notice() {
  const tr = data.accounts.find(a => a.id === "tr"), giro = data.wallet.find(a => a.status === "reauth");
  if (trouble) return [trouble, say("Noch einmal")];
  if (!data.positions.length && !data.wallet.length && !data.assets.length) return [say("Noch keine Daten in der App."), say("Einrichten")];
  if (tr?.status === "reauth") return [say("Trade Republic braucht eine neue Bestätigung."), say("Verbinden")];
  if (giro) return [say("{0} braucht eine neue Freigabe.", giro.name), say("Erneuern")];
  if (data.missing.length && !jobs.includes("prices")) return [say("Kein Kurs für {0}.", data.missing.join(", ")), null];
  if (data.last_sync && Date.now() / 1000 - data.last_sync > 3 * data.sync_minutes * 60) return [say("Die Daten sind gerade nicht aktuell."), null];
}

const positionRow = p => h("li", {}, h("button.row", { onclick: e => openPosition(p, e.currentTarget) }, ...[chip(p.name), h("span.grow", {}, p.name, h("small", {}, p.kind === "crypto" ? `${num(p.qty, 4)}` : say("{0} Stück", num(p.qty, 2)))),
  trend(p), h("span.end", {}, money(p.value), moved(p))]));
const moved = p => { const [eur, share] = move(p), v = ui.unit === "pct" ? share : eur; return h("small" + tone(v), {}, v == null ? "" : ui.unit === "pct" ? pct(v) : money(v, true)); };
/** Kleine Kurve des letzten Jahres, gefärbt nach ihrer Richtung. */
const trend = p => { const s = spark(p.spark); if (s) s.classList.add(p.spark.at(-1) < p.spark[0] ? "down" : "up"); return s; };
const thingRow = a => h("li", {}, h("button.row", { onclick: () => openThing(a.id) }, thumb(a), h("span.grow", {}, a.name, h("small", {}, CATEGORIES[a.category])), h("span.end", {}, money(a.value), h("small" + tone(a.gain), {}, pct(a.gain_pct)))));

/** Ohne Verbindung bleibt das Guthaben auf dem Stand der Datei, dann zählt das Datum mehr als der Anteil. */
function cashNote() {
  const old = data.accounts.filter(a => a.cash > 0 && a.status !== "live" && a.as_of).map(a => a.as_of);
  return old.length ? say("Stand {0}", day(Math.min(...old))) : data.total ? pct(data.cash / data.total * 100, false) : "";
}

function kinds() {
  const t = {};
  for (const p of data.positions) t[p.kind] = (t[p.kind] ?? 0) + p.value;
  if (data.cash > 0) t.cash = data.cash;
  if (data.assets_total > 0) t.thing = data.assets_total;
  if (data.wallet_total > 0) t.giro = data.wallet_total;
  return Object.entries(t).map(([k, v]) => ({ name: k === "thing" ? say("Sachwerte") : k === "giro" ? say("Girokonto und Bargeld") : k === "cash" ? say("Cash im Depot") : say(data.kinds[k] ?? "Sonstiges"), share: v / data.net, value: v, color: KIND[k] ?? REST })).sort((a, b) => b.value - a.value);
}

/** Großer Betrag, Cent kleiner. */
function big(v) {
  const [, main, cents] = money(v).match(/^(.*?)([.,]\d{2}(?: €)?)$/) ?? [, money(v), ""], size = main.length > 8 ? ".tiny" : main.length > 6 ? ".mid" : "";
  return h("div.total.big" + size, {}, main, h("small", {}, cents));
}
/** Kleine Beträge mit Cent, große ohne, damit vier nebeneinander Platz haben. */
const brief = (v, signed) => Math.abs(v) < 100 ? money(v, signed) : money(Math.round(v), signed).replace(/[.,]00(?=( €)?$)/, "");

/** Je Punkt der Gewinn seit dem ersten Punkt, in Euro und gemessen am Geld, das bis dahin drin war. Einzahlungen zählen nicht als Gewinn. */
function returns(list) {
  const paid = p => p.invested - (p.realized ?? 0), a = list[0];
  return list.map(p => { const eur = p.value - paid(p) - (a.value - paid(a)), base = a.value + Math.max(0, paid(p) - paid(a)); return { eur, pct: base > 0 ? eur / base * 100 : 0 }; });
}
const unit = () => seg(say("Anzeige"), [["eur", "€"], ["pct", "%"]], ui.unit, v => { store("unit", v); ui.fresh = true; set({ unit: v }); });
const ranges = () => seg(say("Zeitraum"), RANGES.map(r => [r, RANGE[r] ?? r]), ui.span, async r => { ui.span = r; store("span", r); await reload(); });
/** Veränderung eines Titels im gewählten Zeitraum: [Euro, Prozent]. */
const move = p => p.moves[ui.span] ?? [null, null];

function home() {
  const n = notice(), extra = data.assets.length || data.wallet.length, all = ui.scope === "all" || !extra, chart = h("div.chart.wide"), first = points[0], last = points.at(-1), k = kinds(), now = all ? data.net : data.total;
  const share = ui.unit === "pct", line = returns(points);
  const guessed = data.assumed && first && first.t.slice(0, 10) < data.assumed ? say("Vor dem {0} zum Teil mit dem Bestand von diesem Tag gerechnet.", day(Date.parse(data.assumed) / 1000)) : null;
  const label = h("span.muted"), sum = h("div"), change = h("p.change"), draw = ui.fresh;
  const show = p => {
    if (p) counting();
    const at = p ? line[points.findIndex(x => x.t === p.t)] : ui.span === "1T" ? { eur: data.day, pct: now - data.day > 0 ? data.day / (now - data.day) * 100 : 0 } : points.length > 1 ? line.at(-1) : null, total = p ? points.find(x => x.t === p.t).value : now;
    label.textContent = p ? day(Date.parse(p.t) / 1000) : all ? say("Gesamtvermögen") : say("Depot und Cash");
    sum.replaceChildren(share ? h("div.total.big" + tone(at?.pct), {}, at ? pct(at.pct) : "–") : big(total));
    change.replaceChildren(...(!at ? [] : [delta(at.eur, brief(at.eur, true)), share ? null : delta(at.pct, pct(at.pct)), h("span.muted", {}, p ? say("seit {0}", day(Date.parse(first.t) / 1000)) : SINCE[ui.span])].filter(Boolean)));
  };
  show(null);
  return [n ? h("div.notice", {}, n[0], n[1] ? h("button", { onclick: () => { trouble = ""; return settings(); } }, n[1]) : null) : null,
    h("section.hero", {}, h("header.head", {}, label, extra ? seg(say("Umfang"), [["all", say("Alles")], ["depot", say("Depot")]], ui.scope, async v => { ui.scope = v; store("scope", v); await reload(); }) : null), sum, h("div.line.unit", {}, change, unit()),
      chart, guessed ? h("p.small.muted", {}, guessed) : null, ranges(),
      h("div.stats", {}, tile(say("Heute"), brief(data.day, true), pct(data.day_pct, true, 2), data.day), tile(say("Seit Kauf"), brief(data.gain, true), data.gain_pct == null ? "" : pct(data.gain_pct), data.gain),
        tile(say("Investiert"), brief(data.cost)), tile(say("Cash im Depot"), brief(data.cash), cashNote()))),
    h("div.columns", {}, h("div.main", {}, card(say("Größte Positionen"), more(say("Alle"), () => go("list")), h("p.small.muted.under", {}, say("Veränderung {0}", SINCE[ui.span])), h("ul.rows", {}, ...data.positions.slice(0, 5).map(positionRow))), ...recapCards()),
    h("div.side", {}, tilesCard(), goalsCard(load), has("daily") ? dailyCard(() => go("daily")) : null,
      card(say("Verteilung"), more(say("Analyse"), () => go("split")), strip(k), h("ul.shares", {}, ...k.map(i => h("li", {}, shareRow(i, money(i.value), pct(i.share * 100, false)))))),
      has("things") && data.assets.length ? card(say("Sachwerte"), more(say("Alle"), () => go("things")), h("ul.rows", {}, ...data.assets.slice(0, 3).map(thingRow))) : null)),
    () => { shape = lineChart(chart, share ? points.map((p, i) => ({ ...p, value: line[i].pct })) : points, { second: share ? null : "invested", percent: share, span: ui.span, wide: true, draw, from: draw ? shape : null, scrub: show }); if (!share) { count(sum, sumShown ?? 0, now); sumShown = now; } }];
}
/** Der Betrag zählt beim ersten Öffnen hoch und läuft später vom alten zum neuen Wert. */
let counting = () => {};
function count(box, from, to) {
  counting();
  if (isHidden() || Math.abs(from - to) < .005) return;
  const size = box.firstChild.className;
  counting = tween(box, from ? 600 : 900, k => { box.replaceChildren(big(from + (to - from) * k)); box.firstChild.className = size; });
}

// ---------- Positionen ----------
function list() {
  const change = p => move(p)[ui.unit === "pct" ? 1 : 0] ?? 0, by = { value: p => p.value, up: change, down: p => -change(p) }[ui.sort], items = [...data.positions].sort((a, b) => by(b) - by(a));
  const state = a => a.status === "live" ? say("verbunden, {0}", clock(a.as_of)) : a.status === "reauth" ? say("neu verbinden") : a.status === "error" ? say("gerade nicht erreichbar") : a.as_of ? say("Bestand vom {0}, Kurse automatisch", day(a.as_of)) : say("Bestand aus Datei");
  // Ab drei Kleinstpositionen kommen sie zusammen in eine Zeile.
  const small = ui.sort === "value" ? items.filter(p => p.share < .008) : [], fold = small.length > 2, shown = fold ? items.filter(p => p.share >= .008) : items;
  const rest = fold ? h("li", {}, h("button.row", { "aria-expanded": String(ui.more), onclick: () => set({ more: !ui.more }) }, h("i.chip", { "aria-hidden": "true" }, String(small.length)), h("span.grow", {}, say("Weitere"), h("small", {}, say("kleine Positionen"))), h("span.end", {}, money(small.reduce((s, p) => s + p.value, 0))), icon(I.down))) : null;
  const sum = data.positions.reduce((s, p) => s + (move(p)[0] ?? 0), 0), before = data.securities - sum;
  return [h("p.sub", {}, h("b", {}, money(data.total)), delta(sum, ui.unit === "pct" ? pct(before > 0 ? sum / before * 100 : 0) : money(sum, true)), h("span.muted", {}, SINCE[ui.span])),
    h("div.hero.controls", {}, ranges(), h("div.line", {}, seg(say("Sortieren"), [["value", say("Wert")], ["up", say("Gewinner")], ["down", say("Verlierer")]], ui.sort, sort => { store("sort", sort); set({ sort }); }), unit())),
    h("div.columns", {}, h("div.main", {}, h("section.card", {}, h("ul.rows", {}, ...[...shown.map(positionRow), rest, ...(fold && ui.more ? small.map(positionRow) : [])].filter(Boolean)), items.length ? null : h("p.muted", {}, say("Noch keine Positionen. Lies in den Einstellungen deinen Bestand ein.")))),
      h("div.side", {}, calendarCard(), card(say("Depotkonten"), null, h("ul.rows", {}, ...data.accounts.map(a => {
        const line = [h("span.grow", {}, a.name, h("small", {}, state(a))), h("span.end", {}, money(a.value), h("small", {}, a.cash > 0 ? say("davon Cash {0}", money(a.cash)) : say("ohne Cash")))];
        return a.status === "file" ? h("li", {}, h("button.row", { onclick: () => openDepot(a.id, a.name, depots) }, ...line)) : h("li.row", {}, ...line);
      })), h("button.text", { onclick: () => newDepot(depots) }, say("Depot ohne Verbindung hinzufügen")))))];
}

// ---------- Analyse ----------
function groups() {
  if (ui.by === "kind") return kinds();
  if (ui.by === "account") return [...data.accounts.map((a, i) => ({ name: a.name, value: a.value, color: COLORS[i] })), { name: say("Sachwerte"), value: data.assets_total, color: THING }, ...data.wallet.map(a => ({ name: a.id === "cash" ? say("Bargeld") : a.name, value: a.value, color: a.id === "cash" ? CASH : GIRO }))].filter(x => x.value > 0).map(x => ({ ...x, share: x.value / data.net })).sort((a, b) => b.value - a.value);
  const items = data.positions.map(p => ({ name: p.name, value: p.value, color: colors[p.name] }));
  const big = items.filter(i => i.value / data.total >= .008), small = items.filter(i => i.value / data.total < .008);
  if (small.length) big.push({ name: say("{0} kleine Positionen", small.length), value: small.reduce((s, i) => s + i.value, 0), color: REST });
  if (data.cash > 0) big.push({ name: say("Cash im Depot"), value: data.cash, color: CASH });
  return big.map(i => ({ ...i, share: i.value / data.total })).filter(i => i.value > 0).sort((a, b) => b.share - a.share);
}
/** Die größten Firmen einzeln, der Rest zusammen. direct ist selbst gekauft, via steckt in ETFs. */
function firms() {
  const mark = f => (f.direct && colors[f.name]) || brandColor(f.name, "#8d8d95"), cash = data.total ? data.cash / data.total : 0, opened = new Set(xray.opened.map(o => o.name));
  const top = xray.firms.filter(f => f.direct + f.via >= .02).slice(0, 7).map(f => ({ name: f.name, share: f.direct + f.via, direct: f.direct, via: f.via, color: mark(f) }));
  const used = top.reduce((s, f) => s + f.share, 0), rest = Math.max(0, 1 - used - cash), via = Math.min(rest, Math.max(0, data.positions.filter(p => opened.has(p.name)).reduce((s, p) => s + p.share, 0) - top.reduce((s, f) => s + f.via, 0)));
  return [...top, { name: "Cash", share: cash, direct: cash, via: 0, color: CASH }, { name: say("Viele andere"), share: rest, direct: rest - via, via, color: REST }].filter(i => i.share > .001);
}

/** Ring mit Einzelheiten und Liste. Ein Tipp auf den Ring oder eine Zeile wählt denselben Teil. */
function wheel(items, detail) {
  const info = h("div.pair"), rows = items.map((i, n) => shareRow(i, null, pct(i.share * 100, false), { onclick: () => { r.select(n); pick(n); } }));
  const pick = n => { rows.forEach((e, i) => e.setAttribute("aria-pressed", String(i === n))); info.replaceChildren(...detail(items[n]).map(([value, text, cls]) => h("div", {}, h("strong" + (cls ?? ""), {}, value), h("span.muted", {}, text)))); };
  const r = ring(items, { center: i => [glyph(i.name), h("strong", {}, pct(i.share * 100, false)), h("span", {}, i.name)], pick, enter: ui.fresh });
  r.select(0); pick(0);
  return h("div.wheel", {}, r, h("div.stack", {}, info, h("ul.shares", {}, ...rows.map(e => h("li", {}, e)))));
}
function split() {
  const cuts = [["position", "Position"], ["kind", say("Art")], ["sector", say("Branche")], ["country", say("Land")], ["account", say("Konto")]];
  if (xray.opened.length) cuts.unshift(["firm", "X-Ray"]); else if (ui.by === "firm") ui.by = "position";
  const tabs = seg(say("Aufteilung"), cuts, ui.by, by => { store("by", by); set({ by, fresh: true }); }); tabs.classList.add("words");
  if (!data.total && !data.net) return [tabs, h("p.muted", {}, say("Noch keine Positionen. Lies in den Einstellungen deinen Bestand ein."))];
  if (ui.by === "sector" || ui.by === "country") {
    const items = xray[ui.by === "sector" ? "sectors" : "countries"], top = items[0]?.share || 1;
    return [tabs, h("section.card.narrow", {}, h("p.muted.small", {}, say("ETFs zählen mit ihrem echten Inhalt. Anteil an Depot und Cash.")), h("ul.bars", {}, ...items.slice(0, 14).map(i => bar(say(i.name), i.share, [["", i.share / top]])))), source()];
  }
  if (ui.by !== "firm") return [tabs, wheel(groups(), i => [[money(i.value), say("Wert")], [pct(i.share * 100, false), ui.by === "position" ? say("vom Depot") : say("vom Vermögen")]])];
  const shown = xray.firms.filter(f => f.direct + f.via > .005).slice(0, 14), max = Math.max(...shown.map(f => f.direct + f.via));
  return [tabs, wheel(firms(), i => [[pct(i.direct * 100, false), i.name === "Cash" ? "Cash" : say("direkt gekauft")], [pct(i.via * 100, false), say("über ETFs"), ".accent"]]),
    h("section.card.narrow", {}, h("h2", {}, say("Firmen")), h("div.keys", {}, h("span", {}, h("i"), say("direkt gekauft")), h("span", {}, h("i.via"), say("über ETFs"))),
      h("ul.bars", {}, ...shown.map(f => bar(f.name, f.direct + f.via, [["", f.direct / max], [".via", f.via / max]])))), source()];
}
const bar = (name, share, parts) => h("li", {}, h("div", {}, h("span", {}, name), h("b", {}, pct(share * 100, false))), h("div.track", {}, ...parts.filter(([, w]) => w > 0).map(([cls, w]) => { const b = h("i" + cls); b.style.width = w * 100 + "%"; return b; })));
const source = () => h("p.muted.small", {}, xray.opened.map(o => say("{0} zerlegt, Stand {1}.", o.name, o.as_of ? day(Date.parse(o.as_of) / 1000) : say("unbekannt"))).join(" "), xray.opened.some(o => !o.complete) ? say(" Vorläufig nur die größten Firmen einzeln.") : "", xray.closed.length ? say(" Noch nicht zerlegt: {0}.", xray.closed.join(", ")) : "");

// ---------- Sachwerte ----------
function things() {
  const add = h("button.text", { onclick: () => editThing() }, say("Hinzufügen"));
  if (!data.assets.length) return [h("section.card.blank", {}, h("h2", {}, say("Motorrad, Uhr, Technik")), h("p.muted", {}, say("Trag ein, was du besitzt. Die App schätzt den aktuellen Wert und zeigt dir, was es verliert oder gewinnt.")), h("button.primary", { onclick: () => editThing() }, icon(I.plus), say("Hinzufügen")))];
  const a = data.assets.find(x => x.id === ui.thing) ?? data.assets[0], e = a.estimate, half = e ? (e.high - e.low) / 2 : 0, next = e ? { value: e.in_12_months, low: Math.max(0, e.in_12_months - half), high: e.in_12_months + half } : null;
  return [h("div.columns.even", {}, h("section.thing", {}, h("span.muted", {}, `${a.name}, ${CATEGORIES[a.category]}`), big(a.value), h("p.change", {}, delta(a.gain, money(a.gain, true)), h("span.muted", {}, say("seit Kauf"))), stage(a, () => load(true)), outlook(a.series, next),
      h("div.line.small", {}, h("span.muted", {}, say("Gekauft am {0}", day(Date.parse(a.bought) / 1000))), next ? h("b", {}, say("in einem Jahr ca. {0}", whole(next.value))) : h("span.muted", {}, say("noch keine Schätzung")))),
    h("section.card", {}, h("ul.rows", {}, ...data.assets.map(x => h("li", {}, h("button.row.pick", { "aria-pressed": String(x === a), onclick: () => set({ thing: x.id }) }, thumb(x), h("span.grow", {}, x.name), h("span.end", {}, money(x.value)))))),
      data.assets.length > 1 ? h("div.line", {}, h("span.muted", {}, say("Zusammen")), h("b", {}, money(data.assets_total))) : null, h("div.line", {}, h("button.text", { onclick: () => openThing(a.id) }, say("Schätzung und Angaben")), add)))];
}

function editThing(a) {
  const f = (label, attrs) => h("label", {}, label, h("input", attrs));
  dialog.replaceChildren(h("div.sheet", {}, h("header.bar", {}, h("h1", {}, a ? say("Bearbeiten") : say("Neuer Sachwert")), h("button.done", { onclick: () => a ? openThing(a.id) : dialog.close() }, say("Abbrechen"))),
    h("section.card", {}, form([f(say("Bezeichnung"), { name: "name", required: true, maxlength: 80, value: a?.name, placeholder: say("Marke und Modell") }),
      h("label", {}, say("Art"), h("select", { name: "category" }, ...Object.entries(CATEGORIES).map(([v, t]) => h("option", { value: v, selected: v === a?.category }, t)))),
      h("label", {}, say("Angaben für die Schätzung"), h("textarea", { name: "details", rows: 3, maxlength: 2000, placeholder: say("Baujahr, Kilometer, Zustand, Extras") }, a?.details ?? "")),
      f(say("Gekauft am"), { name: "bought", type: "date", required: true, value: a?.bought }), f(say("Kaufpreis in Euro"), { name: "price", inputmode: "decimal", required: true, value: a ? num(a.price, 2) : null })], say("Speichern"), async fd => {
      const r = await api(a ? `/assets/${a.id}` : "/assets", { ...Object.fromEntries(fd), price: amount(fd.get("price")) }, a ? "PUT" : "POST"); await load(); openThing(r.id); }))));
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
async function openThing(id) {
  const a = await opening(data.assets.find(x => x.id === id)?.name ?? say("Sachwerte"), () => api("/assets/" + id));
  if (!a) return;
  const e = a.estimate, chart = h("div.chart.low"), again = async () => { await load(); if (dialog.open) openThing(id); };
  const estimate = async note => { await api(`/assets/${id}/estimate`, { note: note ?? "" }); await openThing(id); };
  dialog.replaceChildren(h("div.sheet", { "data-id": id }, h("header.bar", {}, h("h1", {}, a.name), h("button.done", { onclick: () => dialog.close() }, say("Fertig"))), stage(a, () => load(true)),
    h("section.card", {}, h("div", {}, h("span.muted", {}, say("Wert {0}", { buy: say("laut Kaufpreis"), ai: say("laut Schätzung"), manual: say("laut dir") }[a.source])), h("div.total", {}, money(a.value)), h("p.change", {}, delta(a.gain, `${money(a.gain, true)}  ${pct(a.gain_pct)}`), h("span.muted", {}, say("seit Kauf")))), chart),
    card(say("Schätzung per KI"), null, a.running ? h("p", { role: "status" }, say("Claude sucht gerade nach vergleichbaren Angeboten. Das dauert meist unter einer Minute.")) : null,
      a.error ? h("p.bad", { role: "alert" }, message(a.error)) : null,
      e ? h("div.stack", {}, h("div.tiles", {}, tile(say("Spanne"), say("{0} bis {1}", whole(e.low).replace(" €", ""), whole(e.high)), say("Sicherheit {0}", say(e.confidence))), tile(say("In einem Jahr"), whole(e.in_12_months), pct((e.in_12_months / e.value - 1) * 100), e.in_12_months - e.value)),
        h("p", {}, e.reason), e.adopted ? null : h("p.notice", {}, say("Neue Schätzung: {0}. Das weicht stark ab und wurde nicht übernommen.", money(e.value)), h("button", { onclick: async () => { await api(`/assets/${id}/value`, { value: e.value }); again(); } }, say("Übernehmen"))),
        e.sources.length ? h("p.small", {}, say("Quellen: "), ...e.sources.flatMap((u, i) => [i ? ", " : "", h("a", { href: u, target: "_blank", rel: "noreferrer" }, new URL(u).hostname.replace("www.", ""))])) : null, h("p.small.muted", {}, say("Geschätzt am {0}, wird jede Woche erneuert.", day(Date.parse(e.day) / 1000))))
        : a.running ? null : h("p.muted", {}, say("Sucht aktuelle Angebote für vergleichbare Stücke und schätzt daraus den Verkaufspreis.")),
      a.running ? null : a.ai ? form([h("label", {}, e ? say("Stimmt etwas nicht oder hat sich etwas geändert?") : say("Willst du noch etwas dazusagen?"), h("textarea", { name: "note", rows: 2, maxlength: 400, placeholder: say("Zum Beispiel: 3.000 km mehr, neue Reifen, Kratzer am Tank") })),
        h("p.small.muted", {}, say("Du kannst das Feld auch leer lassen. Was du schreibst, bleibt bei den Angaben und zählt bei jeder weiteren Schätzung."))], e ? say("Neu schätzen") : say("Wert schätzen"), fd => estimate(fd.get("note"))) : h("button.primary", { onclick: settings }, say("KI-Schlüssel hinterlegen"))),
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
const branded = (color, ...kids) => tint(h("div.sheet.brand", {}, ...kids), color);
async function openPosition(p, from) {
  let span = ["1T"].includes(ui.span) ? "1W" : ui.span, line = []; const chart = h("div.chart.low"), picks = h("div.hero"), change = h("p.change");
  const need = p.buy_price && p.price < p.buy_price ? (p.buy_price / p.price - 1) * 100 : null;
  const show = () => {
    const a = line[0]?.value, b = line.at(-1)?.value, share = ui.unit === "pct";
    lineChart(chart, share ? line.map(x => ({ ...x, value: (x.value / a - 1) * 100 })) : line, { price: true, percent: share, span });
    change.replaceChildren(...(a ? [delta(b - a, share ? pct((b / a - 1) * 100) : `${b < a ? "−" : "+"}${say("{0} €", num(Math.abs(b - a), 2))}`), h("span.muted", {}, span === "MAX" ? say("seit {0}", day(Date.parse(line[0].t) / 1000)) : SINCE[span])] : []));
  };
  const draw = async v => { span = v; const next = await api(`/history/${p.isin}?span=${v}`); if (v === span && chart.isConnected) { line = next; show(); } };
  picks.append(seg(say("Zeitraum"), RANGES.slice(1).map(r => [r, RANGE[r] ?? r]), span, draw)); chart.append(waiting());
  const both = seg(say("Anzeige"), [["eur", "€"], ["pct", "%"]], ui.unit, v => { store("unit", v); ui.unit = v; show(); render(); });
  dialog.replaceChildren(branded(colors[p.name], h("header.bar", {}, chip(p.name), h("h1", {}, p.name), h("button.done", { onclick: () => dialog.close() }, say("Fertig"))),
    h("section.card", {}, h("div", {}, h("span.muted", {}, say("Dein Wert")), big(p.value), p.gain == null ? null : h("p.change", {}, delta(p.gain, `${money(p.gain, true)}  ${pct(p.gain_pct)}`), h("span.muted", {}, say("seit Kauf"))))),
    card(say("Kurs"), p.price == null ? null : h("b", {}, say("{0} €", num(p.price, 2))), h("div.line.unit", {}, change, both), chart, picks, need == null ? null : h("p.muted", {}, say("Bis zu deinem Einstand fehlen {0}.", pct(need, false)))),
    card("Details", null, facts([[say("Heute"), money(p.day, true)], [say("Stück"), num(p.qty, 6)], [say("Einstand"), p.buy_price ? say("{0} €", num(p.buy_price, 2)) : say("unbekannt")], [say("Anteil am Depot"), pct(p.share * 100, false)], [say("Konto"), p.accounts.map(a => a.name).join(", ")], p.ts ? [say("Kurs von"), `${day(p.ts)}, ${clock(p.ts)}`] : null, ["ISIN", p.isin]]))));
  const start = from?.getBoundingClientRect();
  if (start) dialog.classList.add("grown");
  dialog.showModal(); dialog.scrollTop = 0; if (start) grow(start); await draw(span);
}

// ---------- Ablauf ----------
const has = id => !["daily", "things"].includes(id) || data.areas.includes(id);
/** Die Leiste mit den Bereichen bleibt beim Neuzeichnen dieselbe, sonst würde ihre Bewegung abreißen. */
let tabs = null;
function rail() {
  const ids = PAGES.filter(([id]) => has(id)), key = String(ids.map(p => p[0]));
  if (tabs?.key !== key) {
    const buttons = ids.map(([id, name, d]) => h("button", { "data-page": id, onclick: () => go(id) }, icon(d), h("span", {}, name))), nav = h("nav.tabs", { "aria-label": say("Bereiche") }, ...buttons);
    tabs = { key, buttons, place: glide(nav, "Bereiche", () => buttons.find(b => b.ariaCurrent)), el: h("div.rail", {}, h("div.name", {}, logo(), "Monet"), nav) };
  }
  for (const b of tabs.buttons) b.dataset.page === ui.page ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current");
  return tabs.el;
}
function render() {
  if (!data) return;
  if (!has(ui.page) || !PAGES.some(p => p[0] === ui.page)) ui.page = "home";
  const title = PAGES.find(p => p[0] === ui.page)[1], body = { home, daily: () => daily({ data, load, settings, render }), list, split: () => [askCard({ data, settings, goals: hasGoals, render: () => ui.page === "split" && render() }), ...split()], things, friends: () => friends({ render }) }[ui.page](), after = typeof body.at(-1) === "function" ? body.pop() : null;
  app.replaceChildren(rail(), h("div.page", {}, h("header.top", {}, logo(), h("span.stand", { role: "status" }, standing()), h("div.icons", {},
      h("button.named", { title: say("Beträge ausblenden"), "aria-pressed": String(isHidden()), onclick: () => { setHidden(!isHidden()); render(); } }, icon(isHidden() ? I.eye : I.veil), h("span", {}, isHidden() ? say("Zeigen") : say("Verbergen"))),
      h("button.named#refresh" + (busy ? ".spin" : ""), { title: say("Kurse und Umsätze neu holen"), onclick: () => refresh() }, icon(I.refresh), h("span", {}, say("Neu laden"))),
      h("button.named", { onclick: settings }, icon(I.gear), h("span", {}, say("Einstellungen"))))), h(ui.page === "home" ? "h1.unseen" : "h1", {}, title), ...body.filter(Boolean)));
  tabs.place(); app.removeAttribute("aria-busy"); shown = snapshot(); after?.(); ui.fresh = false; mood(data.day); motif(ui.page);
}
let lines = new Map(), wanted = 0;
/** Verlauf, je Zeitraum nur einmal geholt, bis neue Daten kommen. */
const history_ = (span = ui.span) => {
  const key = `span=${span}&scope=${ui.scope}`, mine = lines;
  if (!mine.has(key)) mine.set(key, api("/history?" + key).catch(e => { mine.delete(key); throw e; }));
  return mine.get(key);
};
async function reload() { const mine = ++wanted, next = await history_(); if (mine !== wanted) return; points = next; ui.fresh = true; render(); }
let extra = null, shown = "";
/** Alles Sichtbare ohne die Uhrzeit des Abgleichs. Bleibt es gleich, wird nicht neu gezeichnet. */
const snapshot = () => JSON.stringify([{ ...data, last_sync: 0, running: 0 }, points, xray, extra, trouble, isHidden(), ui.page]);
async function load(quiet) {
  lines = new Map(); wanted++;
  [data, points, xray, ...extra] = await Promise.all([api("/portfolio"), history_(), api("/xray"), loadDaily(), loadReview(), loadPlan(), loadExtras(), loadAsk()]);
  setLogos(data.logos); staleFriends(); paint();
  if (quiet !== true) render(); else settle();
  follow(data.running);
  // Die anderen Zeiträume gleich mitholen, damit der Wechsel ohne Warten geht.
  setTimeout(() => RANGES.forEach(r => history_(r).catch(() => {})), 400);
}
/** Zeichnet nach einem Abgleich im Hintergrund neu, aber nie, während ein Finger auf dem Schirm ist. Sonst ginge der Tipp ins Leere. */
let touching = false, late = false;
function settle() {
  if (touching) { late = true; return; }
  if (snapshot() === shown) progress(); else render();
}
const release = () => setTimeout(() => { touching = false; if (late) { late = false; settle(); } }, 80);
addEventListener("pointerdown", () => { touching = true; }, { capture: true, passive: true });
for (const end of ["pointerup", "pointercancel"]) addEventListener(end, release, { capture: true, passive: true });

/** Was gerade im Hintergrund läuft, steht oben neben dem Logo. */
let jobs = [], watching = false, trouble = "";
const DOING = { link: say("Bank wird verbunden …"), bank: say("Umsätze laden …"), prices: say("Kurse laden …") };
const standing = () => jobs.length ? DOING[jobs[0]] : data.last_sync ? say("Stand {0}", clock(data.last_sync)) : "";
const progress = () => { const el = app.querySelector(".stand"); if (el && el.textContent !== standing()) el.textContent = standing(); };
/** Wartet auf Arbeit am Server und lädt neu, sobald etwas fertig ist. */
async function follow(names) {
  jobs = [...new Set([...jobs, ...names ?? []])]; progress();
  if (watching || !jobs.length) return;
  watching = true;
  try {
    for (let n = 1; jobs.length; n++) {
      await sleep(n < 10 ? 1200 : 4000);
      const { running } = await api("/work"), done = jobs.some(j => j !== "link" && !running.includes(j));
      jobs = [...jobs.filter(j => j === "link"), ...running]; progress();
      if (done || n % 5 === 0) await load(true);
    }
  } catch { jobs = []; } finally { watching = false; progress(); }
}
async function sync() {
  document.getElementById("refresh")?.classList.add("spin");
  try { const r = await api("/refresh", {}); await load(true); follow(r.running); } finally { busy = null; document.getElementById("refresh")?.classList.remove("spin"); }
}
async function refresh(quiet) {
  // Läuft schon einer, wartet nur, wer ihn selbst verlangt hat, und bekommt danach einen frischen.
  if (busy) { if (quiet) return; await busy.catch(() => {}); }
  busy ??= sync();
  try { await busy; } catch (e) { if (!quiet) toast(e.message); }
}
// Neu laden, damit nichts von diesem Nutzer im Speicher bleibt.
const logout = () => { store("welcome", ""); store("page", ""); useTheme(null); location.replace("/"); };
/** Die App ist schon offen, während die Freigabe der Bank abgeschlossen wird. */
async function finishing(link) {
  try { await link; toast(say("Die Bank ist verbunden. Deine Umsätze kommen gleich.")); } catch (e) { trouble = e.message; }
  jobs = jobs.filter(j => j !== "link");
  await load(); follow(trouble ? [] : ["bank"]); refresh(true);
}
let off = [];
const depots = { load: () => load(), follow };
const settings = () => openSettings({ off, data: () => data, load: () => load(), follow, refresh, logout, byHand: () => newDepot(depots), plugins: () => openPlugins({ load, back: settings }).catch(e => toast(e.message)) }).catch(e => toast(e.message));
async function start() {
  const s = await api("/state");
  if (adopt(s.lang)) return;
  let page = location.pathname.slice(1);
  // Der Link eines Freundes wartet, bis man angemeldet ist, auch über eine Registrierung hinweg.
  if (page === "friends") { if (location.hash.length > 1) sessionStorage.setItem("friend", location.hash.slice(1)); history.replaceState(null, "", "/"); page = ""; }
  if (page in DOCUMENTS) return showDocument(page);
  if (!s.setup) return showSetup(start, s, "owner");
  if (!s.authed) return page === "register" ? showSetup(start, s, "register") : location.hash.length > 1 && !page ? showSetup(start, s, "invited") : showLogin(start, s);
  off = s.off;
  if (page === "register") history.replaceState(null, "", "/");
  if (s.confirm.length) return showConfirm(start, s.confirm, async () => { await api("/logout", {}); logout(); });
  // Der Server braucht die Sprache für die Texte von Claude.
  if (!s.lang || store("langsync")) { await api("/language", { lang }, "PUT"); store("langsync", ""); }
  if (location.pathname === "/connect") return consent();
  if (page === "admin") { if (s.owner) return showAdmin(); history.replaceState(null, "", "/"); }
  const link = connected();
  link?.catch(() => {});
  if (!s.welcome) {
    if (link) { gate(say("Bank wird verbunden …"), waiting(say("Das dauert ein paar Sekunden."))); await link.then(() => toast(say("Die Bank ist verbunden.")), e => toast(e.message)); }
    return welcome(start, off);
  }
  if (link) jobs = ["link"];
  await load();
  if (link) finishing(link); else refresh(true);
  const friend = sessionStorage.getItem("friend");
  if (friend) { sessionStorage.removeItem("friend"); openFriendLink(friend, async () => { await load(); go("friends"); }).catch(e => toast(e.message)); }
  clearInterval(timer); timer = setInterval(() => document.visibilityState === "visible" && refresh(true), 300_000);
}
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && data) refresh(true); });
addEventListener("loggedout", () => { if (data || location.pathname === "/admin") logout(); });
let resize, width = innerWidth; addEventListener("resize", () => { if (innerWidth === width) return; width = innerWidth; clearTimeout(resize); resize = setTimeout(render, 120); });
// Erst mit diesem Zuhörer zeigt Safari am iPhone den gedrückten Zustand sofort.
document.addEventListener("touchstart", () => {}, { passive: true });
// Wer von der Bank mit „Zurück“ kommt, bekommt sonst die eingefrorene Seite.
addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
flow();
start().catch(e => gate(say("Nicht erreichbar"), h("p", {}, e.message), h("button.primary", { onclick: () => location.reload() }, say("Noch einmal versuchen"))));
