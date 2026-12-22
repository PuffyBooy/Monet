import { say, lang, LANGS } from "./i18n.js";
import { api, h, day, toast } from "./util.js";
import { form, strong, DOCUMENTS } from "./auth.js";
import { seg, sheet } from "./ui.js";

const act = fn => async () => { try { await fn(); } catch (e) { toast(e.message); } };
const FEATURES = { tr: "Trade Republic", bank: say("Bankverbindung"), ai: say("KI"), apps: say("Andere Apps verbinden") };
const change = body => strong(() => api("/service", body, "PUT"));

/** Der Betreiber schreibt seine Rechtstexte. Ein Entwurf hilft beim Anfang, ist aber nicht geprüft. */
function editDocument(kind, saved, back) {
  const text = { de: saved?.de ?? "", en: saved?.en ?? "" }, area = h("textarea", { rows: 22, "aria-label": DOCUMENTS[kind], maxlength: 60000, oninput: e => { text[shown] = e.target.value; } }), tabs = h("div");
  let shown = lang;
  const show = l => { shown = l; area.value = text[l]; tabs.replaceChildren(seg(say("Sprache"), LANGS, l, show)); };
  const draft = act(async () => {
    if (text[shown].trim()) throw new Error(say("Hier steht schon ein Text. Lösche ihn zuerst."));
    const r = await fetch(`/drafts/${kind}-${shown}.txt`);
    if (!r.ok) throw new Error(say("Das hat nicht geklappt."));
    text[shown] = await r.text(); show(shown);
  });
  sheet(DOCUMENTS[kind], null, h("section.card", {}, h("p.muted", {}, say("Eine Sprache genügt. Speicherst du eine neue Fassung der Bedingungen oder zum Datenschutz, müssen sie alle Nutzer neu bestätigen.")), tabs,
    h("div.warning", {}, say("Der Entwurf ist nicht rechtlich geprüft. Passe ihn an und lass ihn prüfen, bevor du Fremde hereinlässt. Stellen in eckigen Klammern musst du ausfüllen.")),
    h("button.text", { onclick: draft }, say("Entwurf einsetzen")),
    form([area], say("Veröffentlichen"), async () => { await strong(() => api("/service/documents/" + kind, text, "PUT")); toast(say("Veröffentlicht.")); back(); }),
    h("button.text", { onclick: back }, say("Zurück zu den Einstellungen"))));
  show(shown);
}

/** Registrierung ohne Einladung: Texte, Code, Plätze und was Fremde verbinden dürfen. */
export function serviceCard(s, card, again) {
  const box = h("div"), docs = s.documents, link = `${location.origin}/register#${s.code}`, save = body => act(async () => { await change(body); again(); });
  const open = mode => box.replaceChildren(h("div.warning", { role: "alert" }, h("b", {}, say("Bitte lesen, bevor du umstellst")), h("ul", {},
      h("li", {}, say("Andere Personen speichern dann ihre Finanzdaten auf deinem Server. Nach der DSGVO bist du dafür verantwortlich, auch nach einem Einbruch.")),
      h("li", {}, say("Eine Zustimmung der Nutzer ersetzt keine Erlaubnis, die du als Anbieter vielleicht selbst brauchst. Kläre das vorher, vor allem für Bankdaten.")),
      mode === "open" ? h("li", {}, say("Ohne Code kann sich jeder im Internet registrieren.")) : null)),
    form([h("label.switch.agree", {}, h("input", { type: "checkbox", required: true }), h("span.grow", {}, say("Ich habe das verstanden und bin der Betreiber.")))], mode === "open" ? say("Für alle öffnen") : say("Mit Code öffnen"), async () => { await change({ mode }); again(); }));
  return card(say("Registrierung"), h("p.muted", {}, say("Andere können sich selbst ein Konto anlegen und ihre eigenen Zugänge eintragen. Dafür hinterlegst du zuerst deine Texte.")),
    h("ul.rows", {}, ...Object.entries(DOCUMENTS).map(([k, name]) => h("li.row", {}, h("span.grow", {}, name, h("small", {}, docs[k] ? say("Fassung vom {0}", day(docs[k].created)) : say("fehlt noch"))),
      h("button.text", { onclick: () => editDocument(k, docs[k], again) }, docs[k] ? say("Bearbeiten") : say("Schreiben"))))),
    seg(say("Registrierung"), [["closed", say("Geschlossen")], ["code", say("Mit Code")], ["open", say("Für alle")]], s.mode, to => to === s.mode ? box.replaceChildren() : to === "closed" ? save({ mode: to })() : open(to)),
    s.mode === "code" ? h("div.stack", {}, h("p", {}, say("Schick diesen Link an deine Testpersonen. Er gilt, bis du ihn erneuerst.")), h("p.key", {}, link),
      h("button.text", { onclick: act(async () => { await navigator.clipboard.writeText(link); toast(say("Link kopiert.")); }) }, say("Link kopieren")),
      h("button.text", { onclick: act(async () => { await strong(() => api("/service/code", {})); again(); }) }, say("Neuer Code"))) : null, box,
    s.mode === "closed" ? null : h("p.small.muted", {}, say("{0} von {1} Plätzen belegt.", s.count, s.limit)),
    form([h("label", {}, say("Plätze"), h("input", { name: "limit", type: "number", min: 0, max: s.max, value: s.limit, required: true }))], say("Speichern"), async fd => { await change({ limit: +fd.get("limit") }); again(); }),
    h("p.small.muted", {}, say("Was alle anderen verbinden dürfen. Für dich geht immer alles, und einzelne Nutzer kannst du oben freischalten.")),
    ...Object.entries(FEATURES).map(([k, name]) => h("label.switch", {}, h("span.grow", {}, name, k === "tr" ? h("small", {}, say("Sie geben dafür Telefonnummer und PIN auf deinem Server ein.")) : k === "bank" ? h("small", {}, say("Ohne sie lesen Nutzer ihre Kontoauszüge als Datei ein.")) : null),
      h("input", { type: "checkbox", role: "switch", checked: !s.off.includes(k), onchange: e => save({ off: e.target.checked ? s.off.filter(x => x !== k) : [...s.off, k] })() }))));
}

/** Eigene Daten mitnehmen und das Konto löschen. */
export function accountCard(owner, card, sure, ctx) {
  const download = act(async () => {
    const data = await strong(() => api("/export")), a = h("a", { href: URL.createObjectURL(new Blob([JSON.stringify(data)], { type: "application/json" })), download: `monet-${new Date().toISOString().slice(0, 10)}.json` });
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
  });
  return card(say("Deine Daten"), h("p.muted", {}, say("Lade alles als Datei herunter, zum Beispiel für eine eigene Installation. Zugänge zu Banken und KI sind nicht enthalten. Die Datei ist nicht verschlüsselt.")),
    h("button.text", { onclick: download }, say("Daten herunterladen")),
    owner ? null : h("p.muted", {}, say("Löschst du dein Konto, verschwinden alle Daten und Sicherungen davon sofort. Freigaben bei Banken werden beendet.")),
    owner ? null : sure(say("Konto löschen"), say("Wirklich alles löschen? Noch einmal tippen"), async () => { await strong(() => api("/account", null, "DELETE")); ctx.logout(); }));
}
