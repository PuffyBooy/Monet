import { say } from "./i18n.js";
import { api, h, money, whole, num, pct, toast } from "./util.js";
import { lineChart } from "./charts.js";
import { form } from "./auth.js";
import { I, icon, card, more, tile, amount, facts, seg, sheet, text } from "./ui.js";
import { eventRow } from "./review.js";

let plan = null, dates = null, reload = null;
export async function loadPlan() { return [plan, dates] = await Promise.all([api("/goals"), api("/calendar")]); }
export const hasGoals = () => !!plan?.goals.length;
const dialog = document.getElementById("dialog");

// ---------- Prognose ----------
const LIMIT = 600;
/** Monate bis zum Ziel und der Weg dorthin. Eingezahlt wird am Monatsende. rate in Prozent pro Jahr. */
export function forecast(have, target, monthly, rate) {
  const r = (1 + rate / 100) ** (1 / 12) - 1, path = [have];
  while (path.at(-1) < target && path.length <= LIMIT) path.push(path.at(-1) * (1 + r) + monthly);
  return { months: path.at(-1) >= target ? path.length - 1 : null, path };
}
/** Was pro Monat nötig ist, um in n Monaten dort zu sein. */
export function needed(have, target, rate, n) {
  const r = (1 + rate / 100) ** (1 / 12) - 1, grown = have * (1 + r) ** n;
  return Math.max(0, r ? (target - grown) * r / ((1 + r) ** n - 1) : (target - have) / n);
}
const month = n => { const t = dates.today, m = +t.slice(0, 4) * 12 + +t.slice(5, 7) - 1 + n; return `${Math.floor(m / 12)}-${String(m % 12 + 1).padStart(2, "0")}-01`; };
const when = n => n == null ? say("nicht in 50 Jahren") : n === 0 ? say("erreicht") : text(month(n), { month: "long", year: "numeric" });
const meter = g => { const i = h("i"); i.style.width = Math.min(1, g.have / g.target) * 100 + "%"; return h("div.track", {}, i); };

// ---------- Sparziele ----------
export function goalsCard(load) {
  reload = load;
  if (!plan) return null;
  if (!plan.goals.length) return card(say("Sparziele"), null, h("p.muted", {}, say("Leg fest, worauf du sparst, und sieh, wann du es erreichst.")), h("button.text", { onclick: () => editGoal() }, say("Ziel anlegen")));
  return card(say("Sparziele"), h("button.more", { onclick: () => editGoal() }, icon(I.plus), say("Neu")), h("ul.goals", {}, ...plan.goals.map(g => {
    const f = forecast(g.have, g.target, g.monthly, g.rate);
    return h("li", {}, h("button", { onclick: () => openGoal(g.id) }, h("span.line", {}, h("b", {}, g.name), h("b", {}, pct(Math.min(100, g.have / g.target * 100), false, 0))), meter(g),
      h("span.line", {}, h("small", {}, say("{0} von {1}", whole(g.have), whole(g.target))), h("small", {}, f.months == null || !f.months ? when(f.months) : say("ca. {0}", when(f.months))))));
  })));
}
function openGoal(id) {
  const g = plan.goals.find(x => x.id === id), chart = h("div.chart.low"), out = h("div.stack"), label = h("b"), most = Math.max(2000, Math.ceil(g.monthly / 500) * 500);
  const draw = monthly => {
    const f = forecast(g.have, g.target, monthly, g.rate), flat = forecast(g.have, g.target, monthly, 0), left = g.due ? Math.max(1, (+g.due.slice(0, 4) - +dates.today.slice(0, 4)) * 12 + +g.due.slice(5, 7) - +dates.today.slice(5, 7)) : null;
    label.textContent = whole(monthly);
    out.replaceChildren(...[h("div.tiles", {}, tile(g.rate ? say("Mit {0} % im Jahr", num(g.rate, 1).replace(/[.,]0+$/, "")) : say("Voraussichtlich"), when(f.months)), g.rate ? tile(say("Ohne Kursgewinn"), when(flat.months)) : tile(say("Fehlt noch"), whole(Math.max(0, g.target - g.have)))),
      left ? h("p", {}, say("Für {0} brauchst du {1} im Monat.", text(g.due, { month: "long", year: "numeric" }), whole(Math.ceil(needed(g.have, g.target, g.rate, left))))) : null].filter(Boolean));
    const step = Math.max(1, Math.ceil(f.path.length / 120)), points = f.path.map((v, i) => ({ t: i ? month(i) : dates.today, value: v, invested: g.have + monthly * i })).filter((_, i) => i % step === 0 || i === f.path.length - 1);
    if (f.months) lineChart(chart, points, { second: "invested", span: "MAX" }); else chart.replaceChildren(h("div.empty", {}, f.months === 0 ? say("Du hast dein Ziel erreicht.") : say("Mit diesem Betrag wird das Ziel nicht erreicht.")));
  };
  const range = h("input", { type: "range", min: 0, max: most, step: 10, value: g.monthly, "aria-label": say("Sparbetrag pro Monat"), oninput: e => draw(+e.target.value),
    onchange: async e => { g.monthly = +e.target.value; try { await api("/goals/" + id, body(g), "PUT"); await reload(); } catch (x) { toast(x.message); } } });
  sheet(g.name, null, h("section.card", {}, h("div", {}, h("span.muted", {}, say(plan.sources[g.source])), h("div.total", {}, whole(g.have)), h("p.muted", {}, say("von {0}, noch {1}", whole(g.target), whole(Math.max(0, g.target - g.have))))), meter(g)),
    card(say("Prognose"), null, out, chart, h("p.small.muted", {}, say("Gepunktet ist, was du selbst einzahlst.{0}", g.rate ? say(" Die Rendite ist eine Annahme, Kurse schwanken und können auch fallen.") : ""))),
    card(say("Pro Monat"), label, range, plan.rate > 0 && g.source !== "wallet" && g.source !== "own" ? h("p.small.muted", {}, say("In den letzten drei Monaten kamen unterm Strich {0} pro Monat ins Depot.", whole(plan.rate))) : null),
    h("button.text", { onclick: () => editGoal(g) }, say("Ziel bearbeiten")));
  draw(g.monthly);
}
const body = g => ({ name: g.name, target: g.target, source: g.source, saved: g.saved, monthly: g.monthly, rate: g.rate, due: g.due });
function editGoal(g) {
  const f = (label, attrs) => h("label", {}, label, h("input", attrs)), eur = { inputmode: "decimal" }, own = f(say("Schon gespart in Euro"), { name: "saved", ...eur, value: g?.saved ? num(g.saved, 2) : null });
  const toggle = v => { own.hidden = v !== "own"; };
  toggle(g?.source ?? "depot");
  const optional = v => v.trim() ? amount(v) : 0;
  sheet(g ? say("Ziel bearbeiten") : say("Neues Sparziel"), null, h("section.card", {}, form([f(say("Wofür"), { name: "name", required: true, maxlength: 60, value: g?.name, placeholder: say("Eigene Wohnung") }), f(say("Zielbetrag in Euro"), { name: "target", required: true, ...eur, value: g ? num(g.target, 2) : null }),
    h("label", {}, say("Was zählt dazu"), h("select", { name: "source", onchange: e => toggle(e.target.value) }, ...Object.entries(plan.sources).map(([v, t]) => h("option", { value: v, selected: v === g?.source }, say(t))))), own,
    f(say("Sparbetrag pro Monat in Euro"), { name: "monthly", ...eur, value: g ? num(g.monthly, 2) : plan.rate > 0 ? String(Math.round(plan.rate / 10) * 10) : null }), f(say("Angenommene Rendite in Prozent pro Jahr"), { name: "rate", ...eur, value: g ? num(g.rate, 1) : "5" }),
    f(say("Wunschdatum, wenn du eines hast"), { name: "due", type: "date", value: g?.due })], say("Speichern"), async fd => {
    const v = { name: fd.get("name"), source: fd.get("source"), due: fd.get("due") || null, target: amount(fd.get("target")), saved: optional(fd.get("saved")), monthly: optional(fd.get("monthly")), rate: Number(fd.get("rate").replace(",", ".") || 0) };
    if (!(v.rate >= 0 && v.rate <= 15)) throw new Error(say("Die Rendite muss zwischen 0 und 15 Prozent liegen."));
    await api(g ? "/goals/" + g.id : "/goals", v, g ? "PUT" : "POST"); await reload(); dialog.close();
  })), g ? removal(g.id) : null);
}

function removal(id) {
  const b = h("button.text.bad", { onclick: async () => {
    if (!b.dataset.sure) { b.dataset.sure = "1"; b.textContent = say("Wirklich löschen? Noch einmal tippen"); return; }
    try { await api("/goals/" + id, null, "DELETE"); await reload(); dialog.close(); } catch (e) { toast(e.message); }
  } }, say("Ziel löschen")); return b;
}

// ---------- Kalender ----------
export function calendarCard() {
  if (!dates?.events.length) return null;
  return card(say("Kalender"), more(say("Alle"), () => openCalendar("all")), h("ul.rows", {}, ...dates.next.slice(0, 4).map(e => eventRow(e))));
}
function openCalendar(kind) {
  const first = dates.today.slice(0, 7), months = Array.from({ length: 12 }, (_, i) => month(i).slice(0, 7)), pays = dates.events.filter(e => e.kind === "dividend"), sums = months.map(m => pays.filter(e => e.day.startsWith(m)).reduce((s, e) => s + e.amount, 0)), max = Math.max(...sums, .01);
  // Sparpläne wiederholen sich, drei Monate im Voraus genügen.
  const shown = dates.events.filter(e => e.kind === "dividend" ? kind !== "plan" : kind !== "dividend" && e.day.slice(0, 7) <= months[2]), groups = Map.groupBy ? Map.groupBy(shown, e => e.day.slice(0, 7)) : shown.reduce((g, e) => g.set(e.day.slice(0, 7), [...(g.get(e.day.slice(0, 7)) ?? []), e]), new Map());
  sheet(say("Kalender"), null, pays.length ? h("section.card", {}, h("div", {}, h("span.muted", {}, say("Dividenden in zwölf Monaten")), h("div.total", {}, say("ca. ") + money(dates.dividends)), h("p.small.muted", {}, say("Geschätzt aus dem letzten Jahr, vor Steuern"))),
    h("div.months", {}, h("div.plot.few", { role: "img", "aria-label": months.map((m, i) => `${text(m + "-01", { month: "long" })} ${money(sums[i])}`).join(", ") }, ...sums.map((s, i) => { const b = h("i" + (s ? ".on" : ""), { title: `${text(months[i] + "-01", { month: "long" })}: ${money(s)}` }); b.style.height = Math.max(2, s / max * 100) + "%"; return b; })),
      h("div.names", { "aria-hidden": "true" }, ...months.map(m => h("span", {}, text(m + "-01", { month: "narrow" })))))) : null,
    seg(say("Anzeigen"), [["all", say("Alles")], ["dividend", say("Dividenden")], ["plan", say("Sparpläne")]], kind, openCalendar),
    ...(shown.length ? [...groups].map(([m, l]) => card(m === first ? say("Diesen Monat") : text(m + "-01", { month: "long", year: "numeric" }), null, h("ul.rows", {}, ...l.map(e => eventRow(e))))) : [h("p.muted.note", {}, say("Hier steht noch nichts an."))]),
    h("p.small.muted.note", {}, say("Wer die Aktie am Tag vor dem Ex-Tag hat, bekommt die Dividende. Ausgezahlt wird einige Tage bis Wochen später."), dates.plans_live ? "" : say(" Sparpläne sind aus deinen bisherigen Käufen erkannt.")));
}
