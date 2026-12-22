import { say } from "./i18n.js";
import { api, h, money } from "./util.js";
import { card, more, seg, sheet, text } from "./ui.js";
import { eventRow } from "./review.js";
import { monthFrom, setGoals } from "./goals.js";

let dates = null;
export async function loadPlan() { const [goals, calendar] = await Promise.all([api("/goals"), api("/calendar")]); dates = calendar; setGoals(goals, calendar.today); }
const month = n => monthFrom(dates.today, n);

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
