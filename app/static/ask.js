import { say, message } from "./i18n.js";
import { api, h, money, pct, sleep, toast } from "./util.js";
import { I, icon, card, facts, sheet, sure } from "./ui.js";
import { veiled } from "./review.js";

/** Fragen an die eigenen Zahlen: Karte in der Analyse und das Gespräch im Fenster. */
const dialog = document.getElementById("dialog"), SEND = "M12 19V5M6 11l6-6 6 6";
let state = null, ctx = null;
export async function loadAsk() { return state = await api("/analysis"); }

/** Was Claude gerade liest. Die Namen kommen vom Server. */
const STEPS = { overview: say("Verschafft sich einen Überblick"), positions: say("Liest deine Positionen"), history: say("Sieht sich den Verlauf an"), x_ray: say("Schaut in deine ETFs hinein"),
  savings_goals: say("Liest deine Sparziele"), calendar: say("Sieht in den Kalender"), spending_summary: say("Vergleicht deine Ausgaben"), transactions: say("Geht einzelne Umsätze durch"),
  monthly_recap: say("Liest einen Monat nach"), belongings: say("Sieht sich deine Sachwerte an"), risk: say("Misst, wie stark dein Depot schwankt"), calculate: say("Rechnet nach"),
  forecast: say("Rechnet in die Zukunft"), check: say("Prüft jede Zahl der Antwort") };

function ideas() {
  const d = ctx.data, out = [say("Was fällt dir an meinen Finanzen auf?")];
  if (d.positions.length) out.push(say("Wie riskant ist mein Depot?"), say("Was wäre, wenn die Börse um 30 % fällt?"));
  if (d.areas.includes("daily") && d.wallet.length) out.push(say("Wofür gebe ich mehr aus als früher?"), say("Wo könnte ich im Alltag sparen?"));
  if (ctx.goals()) out.push(say("Wann erreiche ich mein Sparziel, und was beschleunigt es?"));
  return out;
}
const chips = (texts, pick) => h("div.ideas", {}, ...texts.map(t => h("button", { type: "button", onclick: () => pick(t) }, t)));

/** Karte oben in der Analyse. Ein Tipp auf das Feld öffnet das Gespräch, dort wird geschrieben. */
export function askCard(context) {
  ctx = context;
  if (!state?.offered) return null;
  if (!state.ready) return card(say("Frag deine Zahlen"), null, h("p.muted", {}, say("Stell Fragen zu Depot, Risiko und Ausgaben. Claude liest nach, rechnet und antwortet mit deinen Zahlen. Dafür brauchst du einen eigenen API-Schlüssel.")),
    h("button.text", { onclick: ctx.settings }, say("KI-Schlüssel hinterlegen")));
  return h("section.card.ask", {}, h("button.askfield", { onclick: () => compose() }, h("span.grow", {}, say("Was willst du wissen?")), h("i", {}, icon(SEND))), chips(ideas(), t => send(t)),
    state.threads.length ? h("ul.rows", {}, ...state.threads.slice(0, 3).map(row)) : null, state.threads.length > 3 ? h("button.text", { onclick: openAll }, say("Alle {0} Analysen", state.threads.length)) : null);
}
const row = t => h("li", {}, h("button.row.slim", { onclick: () => openThread(t.id) }, h("span.grow", {}, veiled(t.question)), t.id === state.running ? h("small", {}, say("läuft …")) : null, icon(I.go)));
const openAll = () => sheet(say("Deine Analysen"), null, h("ul.rows", {}, ...state.threads.map(row)));

/** Neues Gespräch: Vorschläge und das Schreibfeld. */
function compose() {
  sheet(say("Analyse"), null, h("section.card", {}, h("h2", {}, say("Frag, was du willst")), h("p.muted", {}, say("Zum Beispiel:")), chips(ideas(), t => send(t))), notes(), writer(null, true));
  dialog.querySelector(".writer textarea").focus();
}
const notes = () => h("p.small.muted", {}, say("Claude bekommt deine Frage und nur die Zahlen, die es dafür nachliest. Namen von Personen, Kontonummern und Verwendungszwecke bleiben hier. Abgerechnet wird über deinen KI-Schlüssel."));

function writer(thread, first) {
  const field = h("textarea", { rows: 1, maxlength: 1000, required: true, "aria-label": say("Deine Frage"), placeholder: first ? say("Was willst du wissen?") : say("Frag weiter …"), enterkeyhint: "send",
    oninput: () => { field.style.height = "auto"; field.style.height = Math.min(field.scrollHeight + 2, 160) + "px"; },
    onkeydown: e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); box.requestSubmit(); } } });
  let busy = false;
  const box = h("form.writer", { onsubmit: async e => {
    e.preventDefault(); const text = field.value.trim();
    if (busy || text.length < 2) return;
    busy = true; await send(text, thread).catch(x => toast(x.message)); busy = false;
  } }, field, h("button.primary", { "aria-label": say("Fragen") }, icon(SEND)));
  return box;
}

async function send(text, thread) {
  const { id } = await api("/analysis", { text, thread });
  await openThread(id, true);
  refreshCard();
}
/** Die Karte unter dem Fenster soll die neue Frage schon kennen. */
const refreshCard = () => loadAsk().then(() => ctx.render()).catch(() => {});

const value = r => r.unit === "eur" ? money(r.value) : pct(r.value, false);
function rows(list) {
  const max = Math.max(...list.map(r => Math.abs(r.value)), 1e-9);
  return h("ul.bars.grown", {}, ...list.map((r, n) => { const i = h("i" + (r.value < 0 ? ".over" : ".own")); i.style.width = Math.abs(r.value) / max * 100 + "%"; i.style.animationDelay = n * 60 + "ms";
    return h("li", {}, h("div", {}, h("span", {}, r.label), h("b" + (r.value < 0 ? ".down" : ""), {}, (r.value < 0 && r.unit === "percent" ? "−" : "") + value(r))), h("div.track", {}, i)); }));
}
function reply(a) {
  const guessed = Object.entries(a.assumptions);
  return [h("p.lead", {}, veiled(a.headline)), ...a.sections.map(s => h("section.card", {}, h("h2", {}, s.title), s.text ? h("p", {}, veiled(s.text)) : null, s.rows.length ? rows(s.rows) : null)),
    guessed.length ? h("section.card", {}, h("h3", {}, say("Angenommen, nicht aus deinen Daten")), facts(guessed.map(([k, v]) => [k, new Intl.NumberFormat(document.documentElement.lang).format(v)]))) : null,
    a.unproven.length ? h("p.small.unproven", {}, say("Diese Zahlen konnte Monet nicht nachprüfen: {0}", veiled(a.unproven.join(", ")))) : null];
}
const working = steps => {
  const all = steps.length ? steps : ["start"], name = s => STEPS[s] ?? say("Denkt nach");
  return h("div.working", { role: "status" }, h("i.pulse", { "aria-hidden": "true" }), h("div", {}, h("b", {}, name(all.at(-1)), " …"), all.length > 1 ? h("small", {}, [...new Set(all.slice(0, -1).map(name))].filter(n => n !== name(all.at(-1))).slice(-3).join(", ")) : null));
};

/** Zeigt das Gespräch und wartet, bis die Antwort da ist. fresh lässt die neue Antwort sanft erscheinen. */
async function openThread(id, fresh) {
  const t = await api("/analysis/" + id), last = t.turns.at(-1), a = last.answer;
  const turns = t.turns.map((turn, n) => h("article.turn" + (fresh && n === t.turns.length - 1 ? ".fresh" : ""), {}, h("p.question", {}, veiled(turn.question)), ...turn.answer ? reply(turn.answer) : turn.error ? [h("p.bad", { role: "alert" }, message(turn.error)),
    n === t.turns.length - 1 ? h("button.text", { onclick: () => send(turn.question, id) }, say("Noch einmal versuchen")) : null] : [working(t.steps)]));
  sheet(say("Analyse"), null, ...turns, t.running ? null : a?.next.length ? chips(a.next, q => send(q, id)) : null,
    t.running ? h("p.small.muted", {}, say("Das dauert meist unter einer Minute. Du kannst das Fenster schließen, die Antwort wartet dann hier.")) : h("div", {}, h("p.small.muted", {}, say("Text von Claude, die Zahlen hat Monet mit deinen Daten abgeglichen. Keine Anlageberatung.")),
      sure(say("Analyse löschen"), say("Wirklich löschen? Noch einmal tippen"), async () => { await api("/analysis/" + id, null, "DELETE"); dialog.close(); refreshCard(); }, ".bad")), t.running ? null : writer(id));
  const box = dialog.firstChild;
  box.classList.add("talk");
  // Bei einem längeren Gespräch steht die letzte Frage oben.
  if (t.turns.length > 1) dialog.scrollTop = box.querySelector(".turn:last-of-type").offsetTop - 14;
  if (t.running) follow(id, box, t.steps.join()).catch(e => toast(e.message));
}
async function follow(id, box, seen) {
  for (let n = 0; ; n++) {
    await sleep(n < 60 ? 900 : 3000);
    if (!dialog.open || !box.isConnected) return background(id);
    const t = await api("/analysis/" + id).catch(() => null);
    if (!t || !box.isConnected) continue;
    if (!t.running) { await openThread(id, true); return refreshCard(); }
    if (t.steps.join() !== seen) { seen = t.steps.join(); box.querySelector(".working").replaceWith(working(t.steps)); }
  }
}
/** Ist das Fenster zu, meldet sich die App, sobald die Antwort da ist. */
let waiting = null;
async function background(id) {
  if (waiting === id) return;
  waiting = id;
  try {
    for (let n = 0; n < 200; n++) {
      await sleep(3000);
      const t = await api("/analysis/" + id).catch(() => null);
      if (t && !t.running) { if (!dialog.open) toast(say("Deine Analyse ist fertig.")); return refreshCard(); }
    }
  } finally { waiting = null; }
}
