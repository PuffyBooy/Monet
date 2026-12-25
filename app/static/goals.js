import { say } from "./i18n.js";
import { api, h, num, toast, whole } from "./util.js";
import { goalChart } from "./charts.js";
import { form } from "./auth.js";
import { goalSketch } from "./art.js";
import { add, cutting, drop, image, keep, pickPhoto } from "./photo.js";
import { I, icon, card, amount, seg, sheet, sure, text } from "./ui.js";

let plan = null, today = null, reload = null;
const dialog = document.getElementById("dialog");
export const hasGoals = () => !!plan?.goals.length;
export function setGoals(goals, day) { plan = goals; today = day; for (const g of plan.goals ?? []) g.path = "/goals/" + g.id; }

// ---------- Prognose ----------
const LIMIT = 600;
/** Was pro Monat nötig ist, um in n Monaten dort zu sein. */
function needed(g, target, n) {
  const at = monthly => course(g, monthly, { count: n }).at(-1), without = at(0);
  return Math.max(0, (target - without) / (at(1) - without));
}
export const monthFrom = (day, n) => { const m = +day.slice(0, 4) * 12 + +day.slice(5, 7) - 1 + n; return `${Math.floor(m / 12)}-${String(m % 12 + 1).padStart(2, "0")}-01`; };
const month = n => monthFrom(today, n), long = d => text(d, { month: "long", year: "numeric" });
const when = n => n == null ? say("nicht in 50 Jahren") : n === 0 ? say("erreicht") : say("ca. {0}", long(month(n)));

const soon = n => n == null ? say("nicht in 50 Jahren") : text(month(n), { month: "short", year: "numeric" });

// ---------- Stufen und Konten ----------
/** Mindestbetrag und alles darüber, aufsteigend. Gibt es nur einen Betrag, ist er einfach das Ziel. */
const stages = g => [{ name: g.steps.length ? say("Mindestens") : say("Ziel"), amount: g.target }, ...g.steps.map(s => ({ name: s.name || say("Wunsch"), amount: s.amount }))];
const top = g => stages(g).at(-1).amount;
const PART = { all: say("Alles"), cash: say("Nur Cash"), titles: say("Nur Wertpapiere"), amount: say("Betrag") };
/** Dieselbe Regel wie goals._claim am Server. */
const claim = (a, p) => p.part === "cash" ? a.cash : p.part === "titles" ? a.titles : p.part === "amount" ? Math.max(0, Math.min(p.amount || 0, a.value)) : a.value;
const KINDS = { depot: ["broker"], wallet: ["giro", "cash"], all: ["broker", "giro", "cash"], own: [] };
const partsOf = g => g.source === "pick" ? g.parts : plan.accounts.filter(a => KINDS[g.source].includes(a.kind)).map(a => ({ account: a.id, part: "all", amount: null }));
const account = id => plan.accounts.find(a => a.id === id);

// ---------- Wie es weitergeht ----------
/** Woraus ein Ziel heute besteht: ruhiges Geld, Wertpapiere mit ihrer Schwankung im Jahr und Sachwerte. */
function mix(g) {
  let safe = g.source === "pick" || g.source === "own" ? g.saved : 0; const titles = [], things = [];
  for (const p of partsOf(g)) {
    const a = account(p.account), v = a && claim(a, p);
    if (!v) continue;
    if (a.kind === "thing") things.push({ value: a.value, limit: p.part === "amount" ? p.amount : Infinity, keeps: a.keeps ?? 1, low: a.low ?? 1, high: a.high ?? 1, name: a.name, known: a.keeps != null });
    else {
      // Bei einem festen Betrag zählt zuerst das Cash, der Rest sind Wertpapiere.
      const cash = p.part === "titles" ? 0 : Math.min(v, a.cash);
      safe += cash; if (v > cash) titles.push({ ...a.outlook, value: v - cash, part: (v - cash) / (a.value - a.cash) });
    }
  }
  const sum = titles.reduce((s, t) => s + t.value, 0), average = key => sum ? titles.reduce((s, t) => s + (t[key] ?? 0) * t.value, 0) / sum / 100 : 0;
  return { safe, titles, sum, things, growth: average("growth"), swing: average("swing") };
}
/** In acht von zehn Fällen liegt ein zufällig schwankender Kurs zwischen -EDGE und +EDGE Standardabweichungen. */
const EDGE = 1.2816;
/** So weit kann die mittlere Rendite im Jahr danebenliegen. Das zählt umso mehr, je weiter es in die Zukunft geht. */
const APART = .02;
/** Um wie viel ein Kurs nach n Monaten in guten oder schlechten Fällen neben der Mitte liegt. */
const shock = (swing, n, side) => Math.exp(side * EDGE * Math.hypot(swing * Math.sqrt(n / 12), APART * n / 12));
function thingAt(t, n, side = 0) {
  // Wie viel ein Sachwert heute wirklich bringt, weiß man. Die Spanne der Schätzung öffnet sich im ersten Jahr.
  const edge = side ? 1 + ((side > 0 ? t.high : t.low) - 1) * Math.min(1, n / 12) : 1;
  return Math.min(t.limit, t.value * t.keeps ** (n / 12) * edge);
}
/** Wert des Ziels in den nächsten Monaten, bis until erreicht ist oder count Monate vorbei sind. Eingezahlt wird am Monatsende.
 * Mit g.auto wachsen Wertpapiere so, wie es aus ihren Kursen gerechnet ist, und Cash bleibt gleich. Sonst wächst beides mit g.rate.
 * side: 0 mittlerer Fall, 1 gut, -1 schlecht. Neues Geld wird so aufgeteilt wie das bisherige Geld ohne Sachwerte. */
function course(g, monthly, { until = Infinity, count = LIMIT, side = 0 } = {}) {
  const m = mix(g), monthlyRate = yearly => (1 + yearly) ** (1 / 12), still = monthlyRate(g.auto ? 0 : g.rate / 100), rise = monthlyRate(g.auto ? m.growth : g.rate / 100);
  const share = m.sum / (m.sum + m.safe) || 0, off = n => shock(m.swing, n, side);
  const path = [g.have]; let calm = 0, moving = 0;
  for (let n = 1; n <= count && path.at(-1) < until; n++) {
    calm += still ** (n - 1); moving += rise ** (n - 1) * off(n - 1);
    path.push(still ** n * m.safe + rise ** n * m.sum * off(n) + monthly * ((1 - share) * calm + share * moving) + m.things.reduce((s, t) => s + thingAt(t, n, side), 0));
  }
  return path;
}
/** Monate, bis ein Betrag erreicht ist, sonst null. */
const reach = (g, amount, monthly, side) => { const p = course(g, monthly, { until: amount, side }); return p.at(-1) >= amount ? p.length - 1 : null; };

/** Was als Nächstes fehlt. */
function status(g, have = g.have) {
  const all = stages(g), next = all.findIndex(s => have < s.amount);
  if (next < 0) return g.steps.length ? say("Wunschbetrag erreicht") : say("Du hast dein Ziel erreicht.");
  const missing = whole(all[next].amount - have);
  if (!g.steps.length) return say("Noch {0}", missing);
  return next ? say("Mindestbetrag erreicht, bis {0} fehlen {1}", all[next].name, missing) : say("Bis zum Mindestbetrag fehlen {0}", missing);
}

// ---------- Bild, das sich füllt ----------
/** Grau ist, was noch fehlt. Die Farbe reicht so weit, wie gespart ist. set(betrag) verschiebt sie. */
function filling(g) {
  const el = h("div.filling", { role: "img" }), layer = () => g.photo ? image(g) : goalSketch(g.name);
  let have = g.have;
  const set = v => { have = v; el.style.setProperty("--at", Math.max(0, Math.min(1, v / top(g))) * 100 + "%"); el.setAttribute("aria-label", `${g.name}: ${status(g, v)}`); };
  const fill = () => {
    el.classList.toggle("drawn", !g.photo); el.classList.toggle("whole", !!g.photo && !g.photo.cut);
    el.style.setProperty("--ratio", g.photo ? g.photo.width / g.photo.height : 2);
    el.replaceChildren(h("div.ghost", {}, layer()), h("div.full", {}, layer()), h("i.edge"), ...(g.steps.length ? stages(g).slice(0, -1).map((s, i) => { const m = h("i.mark", {}, i ? null : h("small", {}, s.name)); m.style.left = s.amount / top(g) * 100 + "%"; return m; }) : []));
    set(have);
  };
  keep(g, el, fill);
  return { el, set };
}
const meter = g => { const i = h("i"); i.style.width = Math.min(1, g.have / top(g)) * 100 + "%"; return h("div.goalbar", {}, h("div.track", {}, i), ...stages(g).slice(0, -1).map(s => { const m = h("b"); m.style.left = s.amount / top(g) * 100 + "%"; return m; })); };

// ---------- Übersicht ----------
export function goalsCard(load) {
  reload = load;
  if (!plan) return null;
  if (!plan.goals.length) return card(say("Sparziele"), null, h("p.muted", {}, say("Leg fest, worauf du sparst, und sieh, wann du es erreichst.")), h("button.text", { onclick: () => editGoal() }, say("Ziel anlegen")));
  return card(say("Sparziele"), h("button.more", { onclick: () => editGoal() }, icon(I.plus), say("Neu")), h("ul.goals", {}, ...plan.goals.map(g => {
    const months = reach(g, g.target, g.monthly);
    return h("li", {}, h("button", { onclick: () => openGoal(g.id) }, filling(g).el, h("span.goaltext", {}, h("b", {}, g.name), h("span.mid", {}, whole(g.have)), meter(g), h("small", {}, status(g)), months ? h("small", {}, when(months)) : null)));
  })), plan.doubled ? twice(say("{0} zählen bei mehreren Zielen mit.", whole(plan.doubled.amount))) : null);
}
const twice = message => h("div.twice", {}, h("p", {}, message), h("button.text", { type: "button", onclick: split }, say("Aufteilen")));
/** Zeigt, welche Ziele sich welches Geld teilen. Aufgeteilt wird im jeweiligen Ziel mit einem Betrag je Konto. */
function split() {
  const shared = plan.goals.filter(g => plan.doubled?.goals.includes(g.id));
  sheet(say("Geld aufteilen"), null, h("section.card", {}, h("p", {}, say("{0} auf {1} zählen bei mehreren Zielen. Leg bei einem davon einen Betrag fest oder nimm das Konto dort heraus.", whole(plan.doubled?.amount ?? 0), (plan.doubled?.accounts ?? []).join(", ")))),
    ...shared.map(g => card(g.name, h("button.more", { onclick: () => editGoal(g) }, say("Ändern"), icon(I.go)), counted(g))));
}
/** Welches Geld für ein Ziel zählt. */
function counted(g) {
  const rows = partsOf(g).map(p => [account(p.account), p]).filter(([a]) => a).map(([a, p]) => [a.name, a.kind === "thing" && p.part === "all" ? say("Sachwert") : a.kind === "broker" || p.part === "amount" ? p.part === "amount" ? say("Bis zu {0}", whole(p.amount)) : PART[p.part] : null, claim(a, p)]);
  if (g.saved && (g.source === "pick" || g.source === "own")) rows.push([say("Eigener Betrag"), null, g.saved]);
  return h("ul.counted", {}, ...rows.map(([name, how, value]) => h("li", {}, h("span", {}, name, how ? h("small", {}, how) : null), h("b", {}, whole(value)))));
}

// ---------- Ein Ziel ----------
const SPANS = [["3M", say("3 Monate")], ["1J", say("1 Jahr")], ["MAX", say("Bis zum Ziel")]];
let span = "MAX";
export function openGoal(id) {
  const g = plan.goals.find(x => x.id === id), goal = top(g), all = stages(g), picture = filling(g), most = Math.max(2000, Math.ceil(g.monthly / 500) * 500);
  const label = h("span.muted"), sum = h("div.total"), line = h("p"), time = h("input", { type: "range", min: 0, step: 1, value: 0, "aria-label": say("Monat in der Zukunft") }), travel = h("div.travel", {}, time, h("div.ends", {}, h("span", {}, say("Heute")), h("span")));
  const cells = h("div.gaps"), chart = h("div.chart.low"), rateLabel = h("b"), due = h("p.muted"), cases = h("div.cases"), together = h("p.small.muted"), m = mix(g);
  let path = [g.have], monthly = g.monthly;
  const show = n => {
    const v = Math.min(path[n] ?? g.have, Math.max(goal, g.have));
    label.textContent = n ? long(month(n)) : say("Heute"); sum.textContent = whole(v); line.textContent = status(g, v); picture.set(v);
    time.setAttribute("aria-valuetext", `${label.textContent}, ${sum.textContent}`);
  };
  // Ohne Wertpapiere und ohne Schätzung mit Spanne gibt es nur einen Fall.
  const unsure = m.sum > 0 || m.things.some(t => t.low !== 1 || t.high !== 1);
  const plot = () => goalChart(chart, g.series, path.map((value, i) => ({ t: i ? month(i).slice(0, 8) + String(Math.min(28, +today.slice(8))).padStart(2, "0") : today, value })), all, span, unsure ? { low: course(g, monthly, { count: path.length - 1, side: -1 }), high: course(g, monthly, { count: path.length - 1, side: 1 }) } : null);
  const draw = () => {
    path = course(g, monthly, { until: goal });
    const known = path.at(-1) >= goal ? path.length - 1 : 0;
    // Wird das Ziel nie erreicht, zeigen fünf Jahre mehr als fünfzig.
    if (!known) path = path.slice(0, 61);
    rateLabel.textContent = whole(monthly); together.textContent = monthly ? say("Alles zusammen, mit {0} im Monat dazu.", whole(monthly)) : say("Alles zusammen, ohne neue Einzahlungen.");
    cells.replaceChildren(...all.map(s => { const m = reach(g, s.amount, monthly), missing = s.amount - g.have; return h("div", {}, h("span.muted", {}, `${s.name} ${whole(s.amount)}`), h("strong", {}, missing > 0 ? whole(missing) : say("erreicht")), missing > 0 ? h("small", {}, say("fehlen noch")) : null, missing > 0 ? h("small", {}, when(m)) : null); }));
    cases.replaceChildren(h("span"), h("small", {}, say("In einem Jahr")), h("small", {}, all[0].name), ...(unsure ? [[say("Läuft es gut"), 1], [say("In der Mitte"), 0], [say("Läuft es schlecht"), -1]] : [[say("Voraussichtlich"), 0]]).flatMap(([name, side]) => {
      const value = course(g, monthly, { count: 12, side }).at(-1);
      return [h("b", {}, name), h("span", {}, whole(value)), h("span", {}, g.have >= g.target ? say("erreicht") : soon(reach(g, g.target, monthly, side)))];
    }));
    travel.hidden = !known; time.max = known; time.value = 0;
    travel.style.setProperty("--from", Math.min(.8, g.have / goal) * 100 + "%"); travel.lastChild.lastChild.textContent = known ? text(month(known), { month: "short", year: "numeric" }) : "";
    if (g.due) {
      const left = Math.max(1, (+g.due.slice(0, 4) - +today.slice(0, 4)) * 12 + +g.due.slice(5, 7) - +today.slice(5, 7));
      due.textContent = all.map(s => say("Für {0} bis {1} brauchst du {2} im Monat.", whole(s.amount), long(g.due), whole(Math.ceil(needed(g, s.amount, left))))).join(" ");
    }
    show(0); if (chart.isConnected) plot();
  };
  time.oninput = () => show(+time.value);
  const range = h("input", { type: "range", min: 0, max: most, step: 10, value: g.monthly, "aria-label": say("Sparbetrag pro Monat"), oninput: e => { monthly = +e.target.value; draw(); },
    onchange: async e => { g.monthly = +e.target.value; try { await api("/goals/" + id, body(g), "PUT"); await reload(); } catch (x) { toast(x.message); } } });
  const old = g.series.findLast(p => Date.parse(today) - Date.parse(p.t) >= 90 * 864e5), gained = old && g.have - old.value;
  const others = plan.doubled?.goals.includes(id) ? plan.goals.filter(x => x.id !== id && plan.doubled.goals.includes(x.id)).map(x => x.name).join(", ") : null;
  sheet(g.name, null, h("div.goalpage", {},
    h("div.stack", {}, h("section.card", {}, h("div", {}, label, sum, line), holder(g, picture.el), travel), cells),
    h("div.stack.wide", {},
      card(say("Verlauf"), gained ? h("span" + (gained > 0 ? ".up" : ".down"), {}, (gained > 0 ? "+" : "−") + say("{0} in 3 Monaten", whole(Math.abs(gained)))) : null, seg(say("Zeitraum"), SPANS, span, v => { span = v; plot(); }), chart,
        h("p.small.muted", {}, say("Gepunktet ist die Prognose.{0}", g.auto && m.sum ? say(" Für deine Wertpapiere rechnet sie mit {0} % im Jahr, Cash bleibt gleich. Kurse können auch fallen.", percent(m.growth * 100)) : !g.auto && g.rate ? say(" Sie rechnet mit {0} % Rendite im Jahr. Das ist eine Annahme, Kurse können auch fallen.", percent(g.rate)) : say(" Kursgewinne sind nicht eingerechnet.")), g.measured ? say(" Werte vor dem {0} sind aus deinen Käufen und dem heutigen Stand zurückgerechnet.", text(g.measured, { day: "numeric", month: "long", year: "numeric" })) : "")),
      m.sum || m.things.length ? card(say("Hochrechnung"), null, together, cases,
        h("p.small.muted", {}, m.sum ? say("In etwa acht von zehn Fällen landest du zwischen gut und schlecht. Es kann auch schlechter kommen.") : say("Das ist eine Rechnung und keine Zusage.")), ...basis(g, m)) : null,
      card(say("Pro Monat"), rateLabel, range, g.due ? due : null, plan.rate > 0 && (g.source === "depot" || g.source === "all") ? h("p.small.muted", {}, say("In den letzten drei Monaten kamen unterm Strich {0} pro Monat ins Depot.", whole(plan.rate))) : null),
      card(say("Was dafür zählt"), null, counted(g), others ? twice(say("{0} davon zählen auch bei: {1}", whole(plan.doubled.amount), others)) : null),
      h("button.text", { onclick: () => editGoal(g) }, say("Ziel bearbeiten")))));
  draw(); plot();
}
const strength = swing => swing < 10 ? say("schwankt wenig") : swing < 20 ? say("schwankt mittel") : swing < 40 ? say("schwankt stark") : say("schwankt sehr stark");
/** Warum ein Wertpapier so bewertet ist, in ganzen Sätzen. */
function reasons(t, g) {
  return [!g.auto ? say("In der Mitte gilt deine eigene Rendite von {0} % im Jahr.", percent(g.rate)) : t.kind !== "crypto" ? say("In der Mitte wächst es um {0} % im Jahr. Das ist ein üblicher Wert für so viel Risiko. Die eigenen Gewinne von früher ändern daran nur wenig, denn sie wiederholen sich oft nicht.", percent(t.growth)) : say("In der Mitte bleibt der Wert gleich. Krypto wirft weder Gewinne noch Zinsen ab, darum lässt sich kein Plus begründen."),
    say("Der Kurs schwankt um rund {0} % im Jahr. Je mehr, desto weiter liegen gut und schlecht auseinander.", num(t.swing, 0)),
    t.years ? say("Der größte Rückgang bisher war {0} %. Gerechnet ist mit Kursen aus {1}.", num(-t.fall, 0), t.years < 1.5 ? say("{0} Monaten", num(t.years * 12, 0)) : say("{0} Jahren", num(t.years, 0))) : say("Es gibt noch zu wenige eigene Kurse, darum gelten übliche Werte.")];
}
/** Jedes Wertpapier, das Cash und jeder Sachwert für sich: heute, und in einem Jahr schlecht, mittel und gut. */
function basis(g, m) {
  const items = [], found = new Map();
  for (const a of m.titles) for (const t of a.titles ?? []) { const value = t.value * a.part, old = found.get(t.name); if (old) old.value += value; else found.set(t.name, { ...t, value }); }
  for (const t of found.values()) items.push({ name: t.name, value: t.value, note: strength(t.swing), ends: [-1, 0, 1].map(side => t.value * (1 + (g.auto ? t.growth : g.rate) / 100) * shock(t.swing / 100, 12, side)), why: reasons(t, g) });
  for (const t of m.things) items.push({ name: t.name, value: thingAt(t, 0), note: say("Sachwert"), ends: [-1, 0, 1].map(side => thingAt(t, 12, side)), why: [t.known ? say("Der Wert in einem Jahr kommt aus der Schätzung bei den Sachwerten.") : say("Es gibt noch keine Schätzung, darum bleibt der Wert gleich.")] });
  if (m.safe >= 1) { const later = m.safe * (1 + (g.auto ? 0 : g.rate) / 100); items.push({ name: say("Cash"), value: m.safe, note: g.auto || !g.rate ? say("bleibt gleich") : say("wächst mit deiner Rendite"), ends: [later, later, later], why: [] }); }
  items.sort((a, b) => b.value - a.value);
  // Alle Balken haben denselben Maßstab, sonst sähe ein ruhiger Fonds so wild aus wie Krypto.
  const change = items.flatMap(i => i.ends.map(e => e / i.value - 1)), low = Math.min(-.05, ...change), high = Math.max(.05, ...change), at = v => (v - low) / (high - low) * 100 + "%";
  const rows = items.map((item, i) => {
    const [bad, middle, good] = item.ends, bar = h("div.reach", { role: "presentation" }), place = (el, from, to) => { el.style.left = at(from); if (to != null) el.style.width = `calc(${at(to)} - ${at(from)})`; return el; };
    const [l, c, r] = item.ends.map(e => e / item.value - 1);
    if (good - bad >= 1) bar.append(place(h("i.minus"), Math.min(l, 0), Math.min(r, 0)), place(h("i.plus"), Math.max(l, 0), Math.max(r, 0)));
    bar.append(place(h("i.now"), 0), place(h("i.dot"), c));
    return h("div.item", { hidden: i > 4 }, h("div.line", {}, h("b", {}, item.name), h("b", {}, whole(item.value))), h("small.muted", {}, item.note), bar,
      good - bad >= 1 ? h("div.ends3", {}, ...[[say("Schlecht"), bad], [say("Mitte"), middle], [say("Gut"), good]].map(([name, v]) => h("span", {}, h("small.muted", {}, name), whole(v)))) : null,
      item.why.length ? h("details", {}, h("summary", {}, say("Warum so?")), ...item.why.map(w => h("p", {}, w))) : null);
  });
  const more = rows.length > 5 ? h("button.text", { onclick: () => { rows.forEach(r => { r.hidden = false; }); more.remove(); } }, say("Alle {0} zeigen", rows.length)) : null;
  return [h("h3", {}, say("Die Teile einzeln")), h("p.small.muted", {}, say("Rechts steht der Wert heute. Darunter der Wert in einem Jahr, ohne neue Einzahlungen. Der Strich im Balken ist heute, der Punkt die Mitte.")), h("div.basis", {}, ...rows), more];
}
/** Das Bild mit den Knöpfen dazu. Das zuletzt gewählte Foto bleibt da, falls es doch nicht freigestellt werden soll. */
const files = new Map();
function holder(g, picture) {
  const el = h("div.goalphoto"), send = whole => file => { if (!file) return; files.set(g.path, file); add(g, file, reload, whole); };
  return keep(g, el, () => {
    const busy = cutting(g, say("Foto wird vorbereitet …"));
    // Das Bild bleibt auch dahinter in der Seite, sonst bekommt es das neue Foto nicht mit.
    picture.hidden = !!busy;
    if (busy) return el.replaceChildren(busy, picture);
    const file = files.get(g.path);
    el.replaceChildren(picture, h("div.photo-acts", {}, pickPhoto(g.photo ? say("Foto ändern") : say("Foto hinzufügen"), send(false)),
      ...(g.photo?.cut && file ? [h("button.text", { onclick: () => send(true)(file) }, say("Ganzes Foto zeigen"))] : []), ...(g.photo ? [h("button.text", { onclick: () => { files.delete(g.path); return drop(g, reload); } }, say("Entfernen"))] : [])));
  });
}

// ---------- Anlegen und ändern ----------
const body = g => ({ name: g.name, target: g.target, source: g.source, saved: g.saved, monthly: g.monthly, rate: g.rate, auto: g.auto, due: g.due, steps: g.steps, parts: g.parts });
const field = (label, attrs) => h("label", {}, label, h("input", attrs)), EURO = { inputmode: "decimal" };
const optional = v => v?.trim() ? amount(v) : 0, percent = v => num(v, 1).replace(/[.,]0$/, ""), plain = v => v ? num(v, 2).replace(/[.,]00$/, "") : null;

/** Auswahl der Konten. parts() liest sie aus, changed meldet jede Änderung. */
function accountPicker(g, changed) {
  const chosen = new Map((g ? partsOf(g) : []).map(p => [p.account, { ...p }]));
  const listed = plan.accounts.filter(a => a.shown !== false || chosen.has(a.id)), rows = listed.map(a => {
    const more = h("div.how"), state = chosen.get(a.id) ?? { account: a.id, part: "all", amount: null }, value = h("b");
    const limit = field(say("Höchstens in Euro"), { ...EURO, value: plain(state.amount), oninput: e => { try { state.amount = optional(e.target.value); } catch { state.amount = 0; } update(); } });
    const update = () => { limit.hidden = state.part !== "amount"; more.hidden = !box.checked; value.textContent = whole(box.checked ? claim(a, state) : a.value); value.classList.toggle("muted", !box.checked); changed(); };
    const box = h("input", { type: "checkbox", checked: chosen.has(a.id), onchange: () => { box.checked ? chosen.set(a.id, state) : chosen.delete(a.id); update(); } });
    more.append(seg(say("Was zählt von {0}", a.name), (a.kind === "broker" ? ["all", "cash", "titles", "amount"] : ["all", "amount"]).map(k => [k, PART[k]]), state.part, v => { state.part = v; update(); }), limit);
    return { el: h("div.source", {}, h("label.switch", {}, box, h("span.grow", {}, a.name, a.kind === "thing" ? h("small", {}, say("Sachwert")) : null), value), more), update };
  });
  return { el: h("fieldset.sources", {}, h("legend", {}, say("Was zählt dazu")), ...rows.map(r => r.el)), start: () => rows.forEach(r => r.update()), sum: () => [...chosen.values()].reduce((s, p) => s + claim(account(p.account), p), 0),
    parts: () => plan.accounts.filter(a => chosen.has(a.id)).map(a => { const p = chosen.get(a.id); return { account: a.id, part: p.part, amount: p.part === "amount" ? p.amount : null }; }) };
}
const same = (a, b) => JSON.stringify(a.map(p => [p.account, p.part, p.amount ?? null]).sort()) === JSON.stringify(b.map(p => [p.account, p.part, p.amount ?? null]).sort());

export function editGoal(g) {
  let file = null;
  const total = h("b"), wish = g?.steps.find(s => !s.name), extra = h("div.stack"), others = g?.steps.filter(s => s !== wish) ?? [];
  const saved = field(say("Dazu ein fester Betrag in Euro, wenn du willst"), { name: "saved", ...EURO, value: plain(g?.saved), oninput: () => count() });
  const count = () => { let fixed = 0; try { fixed = optional(saved.lastChild.value); } catch { /* beim Tippen */ } total.textContent = whole(picker.sum() + fixed); };
  const picker = accountPicker(g, () => count());
  const step = s => { const row = h("div.pair", {}, field(say("Name der Stufe"), { name: "stepname", maxlength: 40, value: s?.name, placeholder: say("Mit Zubehör") }), field(say("Betrag in Euro"), { name: "step", ...EURO, value: plain(s?.amount) })); extra.append(row); plus.hidden = extra.children.length > 1; };
  const plus = h("button.text", { type: "button", onclick: () => step() }, say("Weitere Stufe hinzufügen"));
  others.forEach(step);
  const preview = h("div.newphoto"), pick = pickPhoto(say("Foto hinzufügen"), f => { if (!f) return; file = f; const img = h("img", { alt: "", src: "" }), reader = new FileReader(); reader.onload = () => { img.src = reader.result; }; reader.readAsDataURL(f); preview.replaceChildren(img, pick); pick.firstChild.textContent = say("Foto ändern"); });
  preview.append(pick);
  sheet(g ? say("Ziel bearbeiten") : say("Neues Sparziel"), null, h("section.card", {}, form([g ? null : preview, field(say("Wofür"), { name: "name", required: true, maxlength: 60, value: g?.name, placeholder: say("Eigene Wohnung") }),
    h("div.pair", {}, field(say("Mindestens in Euro"), { name: "target", required: true, ...EURO, value: plain(g?.target) }), field(say("Wunsch in Euro"), { name: "wish", ...EURO, value: plain(wish?.amount) })), extra, plus,
    plan.accounts.length ? picker.el : null, saved, h("p.line", {}, h("span", {}, say("Zählt für dieses Ziel")), total),
    h("div.pair", {}, field(say("Sparbetrag pro Monat in Euro"), { name: "monthly", ...EURO, value: g ? plain(g.monthly) : plan.rate > 0 ? String(Math.round(plan.rate / 10) * 10) : null }), field(say("Eigene Rendite in Prozent pro Jahr, wenn du willst"), { name: "rate", ...EURO, value: g && !g.auto ? percent(g.rate) : null, placeholder: say("Automatisch") })),
    field(say("Wunschdatum, wenn du eines hast"), { name: "due", type: "date", value: g?.due })].filter(Boolean), say("Speichern"), async fd => {
    const names = fd.getAll("stepname"), steps = [{ name: "", amount: optional(fd.get("wish")) }, ...fd.getAll("step").map((v, i) => ({ name: names[i].trim(), amount: optional(v) }))].filter(s => s.amount), parts = picker.parts();
    const v = { name: fd.get("name"), due: fd.get("due") || null, target: amount(fd.get("target")), saved: optional(fd.get("saved")), monthly: optional(fd.get("monthly")), rate: Number(fd.get("rate").replace(",", ".") || 0), auto: !fd.get("rate").trim(), steps };
    if (!(v.rate >= 0 && v.rate <= 15)) throw new Error(say("Die Rendite muss zwischen 0 und 15 Prozent liegen."));
    if (parts.some(p => p.part === "amount" && !p.amount)) throw new Error(say("Gib bei jedem Konto mit „Betrag“ an, wie viel zählt."));
    // Eine allgemeine Quelle wie „Depot und Cash“ bleibt, solange niemand etwas anderes auswählt. Neue Konten zählen dort von selbst dazu.
    const fixed = g && g.source !== "pick" && g.source !== "own" && !v.saved && same(parts, partsOf(g));
    Object.assign(v, fixed ? { source: g.source, parts: [] } : parts.length ? { source: "pick", parts } : { source: "own", parts: [] });
    const { id = g?.id } = await api(g ? "/goals/" + g.id : "/goals", v, g ? "PUT" : "POST"); await reload();
    openGoal(id);
    if (file) { const now = plan.goals.find(x => x.id === id); files.set(now.path, file); add(now, file, reload); }
  })), g ? sure(say("Ziel löschen"), say("Wirklich löschen? Noch einmal tippen"), async () => { await api("/goals/" + g.id, null, "DELETE"); await reload(); dialog.close(); }, ".bad") : null);
  picker.start(); count();
}
