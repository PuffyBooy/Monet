import { say } from "./i18n.js";
import { api, day as stamp, h, money, pct, toast } from "./util.js";
import { form } from "./auth.js";
import { figure, FIGURES, portrait, colors } from "./figures.js";
import { paintSea } from "./paint.js";
import { card, seg, sheet, text, tint } from "./ui.js";

const NS = "http://www.w3.org/2000/svg", dialog = document.getElementById("dialog");
const act = fn => async () => { try { await fn(); } catch (e) { toast(e.message); } };
const ui = { view: "curves", who: null, foe: null, week: 0 };
let data = null, loaded = 0, redraw = () => {};

/** Nach einem Abgleich gelten neue Kurse. */
export const staleFriends = () => { loaded = 0; };
async function fetchAll() { loaded = Date.now(); data = await api("/friends"); redraw(); }
const again = act(fetchAll);

// ---------- Rechnen ----------
const total = days => (days.reduce((a, d) => a * (1 + d.pct / 100), 1) - 1) * 100;
const today = () => new Date().toLocaleDateString("sv", { timeZone: "Europe/Vienna" });
const shift = (day, n) => new Date(Date.parse(day) + n * 86_400_000).toISOString().slice(0, 10);
const monday = day => shift(day, -((new Date(day).getUTCDay() + 6) % 7));
const weekday = day => text(day, { weekday: "short" });
const two = v => pct(v, true, 2);

/** Du und alle, die dir gerade etwas zeigen. */
function people() {
  const all = [{ ...data.me, id: 0, me: true, name: say("Du") }, ...data.friends], shades = colors(all);
  return all.map((p, i) => ({ ...p, color: shades[i] })).filter(p => p.me || p.days.length);
}
const lastDays = (list, n) => [...new Set(list.flatMap(p => p.days.map(d => d.day)))].sort().slice(-n);

// ---------- Kurven ----------
function curves(list, render) {
  const days = lastDays(list, 5), rows = list.map(p => {
    const mine = days.map(day => p.days.find(d => d.day === day)), known = mine.filter(Boolean), end = mine.findLastIndex(Boolean);
    let sum = 1;
    return { p, known, v: total(known), run: [0, ...mine.slice(0, end + 1).map(d => ((sum *= 1 + (d?.pct ?? 0) / 100) - 1) * 100)] };
  }).sort((a, b) => b.v - a.v);
  const all = rows.flatMap(r => r.run), low = Math.min(...all), span = Math.max(...all) - low || 1, y = v => 4 + (1 - (v - low) / span) * 92, x = i => 5 + i / days.length * 90;
  const chosen = rows.find(r => r.p.id === ui.who) ?? rows.find(r => r.p.me), svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 100 100"); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", say("Rendite von dir und deinen Freunden"));
  const path = (d, name, color) => { const e = document.createElementNS(NS, "path"); e.setAttribute("d", d); e.setAttribute("class", name); if (color) tint(e, color); svg.append(e); };
  path(`M5 ${y(0)}H95`, "null");
  for (const r of [...rows].sort((a, b) => (a === chosen) - (b === chosen))) path("M" + r.run.map((v, i) => `${x(i)} ${y(v)}`).join("L"), r === chosen ? "on" : "", r.p.color);
  return [h("p.muted.sub", {}, days.length === 1 ? say("Rendite am letzten Handelstag") : say("Rendite in den letzten {0} Handelstagen", days.length)),
    h("div.curves", {}, svg), h("div.curve-days", { "aria-hidden": "true" }, h("span", {}, say("Start")), ...days.map(d => h("span", {}, weekday(d)))),
    h("ul.rows.ranks", {}, ...rows.map((r, i) => h("li", {}, tint(h("button.row", { "aria-pressed": String(r === chosen), onclick: () => { ui.who = r.p.id; render(); } }, h("b.place", {}, String(i + 1)), portrait(r.p.picture),
      h("span.grow", {}, r.p.name, h("small", {}, r.known.length ? say("Bester Tag {0}", two(Math.max(...r.known.map(d => d.pct)))) : say("Noch keine Handelstage"))), h("span.end", {}, h("b.score", {}, two(r.v)), h("i.dash"))), r.p.color),
      r === chosen && !r.p.me ? about(r) : null)))];
}
function about({ p, known }) {
  const euros = known.every(d => d.eur != null) ? known.reduce((s, d) => s + d.eur, 0) : null;
  return h("div.about", {}, h("p.small.muted", {}, [euros == null ? null : say("Ergebnis {0}", money(euros, true)), p.names?.length ? p.names.join(", ") : null, say("Stand vom {0}", stamp(p.at))].filter(Boolean).join(" · ")),
    h("button.text", { onclick: () => { Object.assign(ui, { view: "duel", foe: p.id }); redraw(); } }, say("Zum Boxkampf")));
}

// ---------- Boxkampf ----------
function duel(list, render) {
  const foes = list.filter(p => !p.me), me = list[0], foe = foes.find(p => p.id === ui.foe) ?? foes[0];
  const rounds = me.days.flatMap(d => { const other = foe.days.find(o => o.day === d.day); return other ? [{ day: d.day, a: d, b: other }] : []; }).slice(-5);
  const point = r => Math.sign(Math.round(r.a.pct * 100) - Math.round(r.b.pct * 100)), won = rounds.filter(r => point(r) > 0).length, lost = rounds.filter(r => point(r) < 0).length;
  const mine = total(rounds.map(r => r.a)), theirs = total(rounds.map(r => r.b));
  const line = !rounds.length ? say("Noch kein gemeinsamer Handelstag.") : won === lost ? say("Unentschieden. Beide behaupten, sie hätten geführt.")
    : won > lost ? mine > theirs ? say("Sieg nach Punkten. {0} fordert Revanche.", foe.name) : say("Mehr Runden gewonnen, trotzdem weniger Rendite. Das nennt man Pech.")
      : mine > theirs ? say("{0} gewinnt mehr Runden, du mehr Rendite.", foe.name) : say("{0} gewinnt nach Punkten. Revanche?", foe.name);
  const corner = (p, v) => tint(h("div.corner", {}, h("h2" + (p.name.length > 9 ? ".long" : ""), {}, p.name), h("b", {}, two(v)), portrait(p.picture, figure(p.picture).name)), p.color);
  const cell = (d, p, won) => tint(h("span" + (won ? ".won" : ""), { role: "cell" }, two(d.pct)), p.color);
  return [foes.length > 1 ? seg(say("Gegner"), foes.map(p => [p.id, p.name]), foe.id, id => { ui.foe = id; render(); }) : null,
    h("section.ring-side", {}, corner(me, mine), corner(foe, theirs), h("strong", { "aria-label": say("{0} zu {1} Runden", won, lost) }, `${won}:${lost}`)), h("p.lead.verdict", {}, line),
    h("div.rounds", { role: "table", "aria-label": say("Runden") }, ...rounds.map((r, i) => h("div", { role: "row" }, cell(r.a, me, point(r) > 0), h("small", { role: "cell" }, say("Runde {0}, {1}", i + 1, weekday(r.day))), cell(r.b, foe, point(r) < 0)))),
    h("p.small.muted", {}, say("Jeder Handelstag ist eine Runde. Wer mehr Rendite hat, bekommt den Punkt."))];
}

// ---------- Regatta ----------
function boat(color) {
  const svg = document.createElementNS(NS, "svg"); svg.setAttribute("viewBox", "0 0 92 78"); svg.setAttribute("aria-hidden", "true");
  for (const [d, name] of [["M48 2Q88 30 80 56L48 58Z", "sail"], ["M42 12V58L14 55Z", "sail jib"], ["M44 0h3V62h-3Z", "hull"], ["M6 61H88Q78 77 36 76 14 75 6 61Z", "hull"]]) { const p = document.createElementNS(NS, "path"); p.setAttribute("d", d); p.setAttribute("class", name); svg.append(p); }
  return tint(svg, color);
}
let sea = null;
function regatta(list, render) {
  const start = monday(today()), weeks = [start, shift(start, -7)], within = (p, from) => p.days.filter(d => d.day >= from && d.day < shift(from, 7)), open = weeks.map(w => list.some(p => within(p, w).length));
  if (!open[ui.week]) ui.week = open[0] ? 0 : 1;
  const crew = list.map(p => ({ p, days: within(p, weeks[ui.week]) })).filter(c => c.days.length).map(c => ({ ...c, v: total(c.days) })).sort((a, b) => b.v - a.v);
  if (!crew.length) return [h("p.muted", {}, say("In dieser Woche war noch kein Handelstag."))];
  const low = Math.min(0, ...crew.map(c => c.v)), span = Math.max(0, ...crew.map(c => c.v)) - low || 1, left = v => 24 + (v - low) / span * 52;
  if (!sea) { sea = h("canvas", { width: 780, height: 1100, "aria-hidden": "true" }); paintSea(sea); }
  const water = h("div.sea", {}, sea), zero = h("div.zero-line", {}, h("span", {}, pct(0, false, 0)));
  water.style.height = 130 + crew.length * 112 + "px"; zero.style.left = left(0) + "%"; water.append(zero);
  const list_ = h("ol", {}, ...crew.map((c, i) => { const b = h("li", {}, boat(c.p.color), h("span", {}, h("i", {}, c.p.name), two(c.v))); b.style.left = left(c.v) + "%"; b.style.top = 104 + i * 112 + "px"; return b; }));
  water.append(list_);
  const first = crew[0], last = crew.at(-1), over = ui.week === 1;
  return [seg(say("Woche"), [[0, say("Diese Woche")], [1, say("Letzte Woche")]].filter(([w]) => open[w]), ui.week, w => { ui.week = w; render(); }), h("p.muted.sub", {}, say("Weiter rechts heißt mehr Rendite.")), water,
    crew.length < 2 ? null : h("p.lead", {}, over ? first.p.me ? say("Du hast die Woche gewonnen. {0} bringt den Kuchen.", last.p.name) : say("{0} hat die Woche gewonnen.", first.p.name)
      : first.p.me ? say("Du hast Rückenwind. {0} sucht noch das Ruder.", last.p.name) : last.p.me ? say("{0} hat Rückenwind, und du suchst noch das Ruder.", first.p.name) : say("{0} hat Rückenwind. {1} sucht noch das Ruder.", first.p.name, last.p.name))];
}

// ---------- Freigeben ----------
const OPTIONS = [["pct", say("Rendite in Prozent"), say("Damit seid ihr vergleichbar, egal wie viel jeder hat.")], ["eur", say("Gewinn und Verlust in Euro"), say("Zusammen mit den Prozenten lässt sich daraus ausrechnen, wie groß dein Depot ist.")], ["names", say("Welche Aktien"), say("Nur die Namen, keine Stückzahlen.")]];
/** Schalter dafür, was ein Freund sieht. Ohne Prozente gibt es auch das andere nicht. */
function choices(show, change) {
  const box = h("div.stack.tightly"), draw = () => box.replaceChildren(...OPTIONS.map(([id, name, note]) => h("label.switch", {}, h("span.grow", {}, name, h("small.muted", {}, note)),
    h("input", { type: "checkbox", role: "switch", checked: show.includes(id), onchange: async () => {
      const on = !show.includes(id), next = id === "pct" && !on ? [] : on ? [...new Set(["pct", ...show, id])] : show.filter(s => s !== id);
      try { await change?.(next); show = next; } catch (e) { toast(e.message); } draw(); } }))));
  draw(); return { box, value: () => show };
}
const fine = () => h("p.small.muted", {}, say("Alltag, Konten und Sachwerte sieht niemand. Was du teilst, liegt dafür getrennt am Server und ist nicht durch dein Datenpasswort geschützt. Schaltest du es aus, wird es dort sofort gelöscht."));
const need = show => { if (!show.length) throw new Error(say("Schalte mindestens die Rendite ein, sonst seht ihr euch nicht.")); return show; };

function openFriend(f) {
  const pick = choices(f.show, async show => { await api("/friends/" + f.id, { show }, "PUT"); again(); });
  const off = h("button.text.bad", { onclick: act(async () => { if (!off.dataset.sure) { off.dataset.sure = "1"; off.textContent = say("Wirklich trennen? Noch einmal tippen"); return; } await api("/friends/" + f.id, null, "DELETE"); dialog.close(); await fetchAll(); }) }, say("Freundschaft beenden"));
  sheet(f.name, null, card(say("Was {0} sieht", f.name), null, pick.box, h("p.small.muted", {}, say("Teilst du nichts, siehst du auch von {0} nichts.", f.name)), fine()), off);
}
/** Auswahl der Figur und des Namens. Nur Freunde sehen beides. */
function openMe() {
  let chosen = data.me.picture;
  const now = h("div.me"), grid = h("div.figures"), draw = () => {
    const f = figure(chosen);
    now.replaceChildren(portrait(chosen, f.name), tint(h("div", {}, h("i.dash"), h("h2", {}, f.name), h("p.muted", {}, f.line)), f.color));
    for (const [id, b] of tiles) b.setAttribute("aria-pressed", String(id === chosen));
  };
  const pick = id => { chosen = id; draw(); };
  const tiles = Object.keys(FIGURES).map(id => [id, tint(h("button", { type: "button", onclick: () => pick(id) }, portrait(id), h("span", {}, figure(id).name)), figure(id).color)]);
  const surprise = () => { const rest = tiles.filter(([id]) => id !== chosen), [id, tile] = rest[Math.floor(Math.random() * rest.length)]; pick(id); show(tile); };
  // Nur das Raster rollt, nicht die ganze Seite.
  const show = tile => { grid.scrollTop = tile.offsetTop - (grid.clientHeight - tile.offsetHeight) / 2; };
  grid.append(...tiles.map(([, tile]) => tile));
  draw();
  sheet(say("Wer bist du?"), null, now, grid, h("button.text", { onclick: surprise }, say("Überrasch mich")), form([h("label", {}, say("Dein Name für Freunde"), h("input", { name: "name", value: data.me.name, maxlength: 24, autocomplete: "nickname", required: true }))], say("Speichern"), async fd => {
    await api("/friends/me", { name: fd.get("name"), picture: chosen }, "PUT"); dialog.close(); await fetchAll(); }));
  show(tiles.find(([id]) => id === chosen)[1]);
}
const nameField = me => me.name ? null : h("label", {}, say("Dein Name für Freunde"), h("input", { name: "name", maxlength: 24, autocomplete: "nickname", required: true }));
const saveName = async (fd, me) => { if (fd.get("name")) await api("/friends/me", { name: fd.get("name"), picture: me.picture }, "PUT"); };

function openInvite() {
  const pick = choices([]), done = h("div.stack", { role: "status" });
  sheet(say("Freund einladen"), null, h("p", {}, say("Schick einem Freund, der hier auch ein Konto hat, einen Link. Ihr seht einander erst, wenn er ihn öffnet und zustimmt.")),
    card(say("Was dieser Freund sieht"), null, form([pick.box, nameField(data.me)].filter(Boolean), say("Link erstellen"), async fd => {
      need(pick.value()); await saveName(fd, data.me); again();
      const r = await api("/friends/link", { show: pick.value() });
      done.replaceChildren(h("p", {}, say("Der Link gilt {0} Tage und nur einmal.", r.days)), h("p.key", {}, r.url), h("button.text", { onclick: act(async () => {
        if (navigator.share) return navigator.share({ url: r.url }).catch(() => {});
        await navigator.clipboard.writeText(r.url); toast(say("Link kopiert.")); }) }, navigator.share ? say("Link teilen") : say("Link kopieren")));
    }), done, fine()));
}
/** Ein Freund hat einen Link geschickt. */
export async function openFriendLink(code, after) {
  const r = await api("/friends/look", { code }), name = r.friend.name, pick = choices([]), names = OPTIONS.filter(([id]) => r.shows.includes(id)).map(([, label]) => label);
  sheet(say("{0} will sich vergleichen", name), null, h("div.me", {}, portrait(r.friend.picture), h("div", {}, h("h2", {}, name), h("p.muted", {}, names.length ? say("zeigt dir: {0}", names.join(", ")) : say("zeigt dir noch nichts")))),
    card(say("Was {0} sieht", name), null, form([pick.box, nameField(r.me)].filter(Boolean), say("Zustimmen und vergleichen"), async fd => {
      need(pick.value()); await saveName(fd, r.me); await api("/friends/accept", { code, show: pick.value() }); dialog.close(); loaded = 0; await after(); }), fine()));
}

// ---------- Seite ----------
const intro = () => [h("section.card.welcome", {}, h("div.trio", { "aria-hidden": "true" }, ...Object.keys(FIGURES).filter(id => ["astro", "oma", "graefin"].includes(id)).map(id => portrait(id))), h("p.lead", {}, say("Wer hat diese Woche das bessere Händchen? Vergleich dein Depot mit Freunden, ganz ohne Beträge, wenn du willst.")),
  h("button.primary", { onclick: openInvite }, say("Freund einladen"))), h("button.text", { onclick: openMe }, say("Dein Bild und Name"))];
export function friends({ render }) {
  redraw = render;
  if (Date.now() - loaded > 300_000) again();
  if (!data) return [h("p.muted", { role: "status" }, say("Wird geladen …"))];
  if (!data.friends.length) return intro();
  const list = people(), views = { curves, duel, regatta }, view = list.length > 1 ? views[ui.view](list, render) : [h("p.muted", {}, data.friends.some(f => f.waiting) ? say("Noch sind keine Zahlen deines Freundes da. Meist kommen sie, sobald er Monet das nächste Mal öffnet.") : say("Gerade zeigt dir niemand etwas. Sobald beide etwas teilen, geht es los."))];
  const status = f => !f.show.length ? say("Du teilst nichts, darum siehst du auch nichts") : f.waiting ? say("Noch keine Zahlen von {0}", f.name) : !f.days.length ? say("zeigt dir gerade nichts") : say("sieht {0}", OPTIONS.filter(([id]) => f.show.includes(id)).map(([, name]) => name).join(", "));
  return [h("div.columns", {}, h("div.main.friends", {}, list.length > 1 ? seg(say("Ansicht"), [["curves", say("Kurven")], ["duel", say("Boxkampf")], ["regatta", say("Regatta")]], ui.view, v => { ui.view = v; render(); }) : null, ...view.filter(Boolean)),
    h("div.side", {}, card(say("Was Freunde sehen"), null, h("ul.rows", {}, ...data.friends.map(f => h("li", {}, h("button.row", { onclick: () => openFriend(f) }, portrait(f.picture), h("span.grow", {}, f.name, h("small", {}, status(f)))))))),
      h("div.stack", {}, h("button.primary", { onclick: openInvite }, say("Freund einladen")), h("button.text", { onclick: openMe }, say("Dein Bild und Name")))))];
}
