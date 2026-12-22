import { say, lang, LANGS } from "./i18n.js";
import { act, api, h, day, toast } from "./util.js";
import { form, strong, DOCUMENTS } from "./auth.js";
import { card, more, seg, sheet, sure } from "./ui.js";

const FEATURES = { tr: "Trade Republic", bank: say("Bankverbindung"), ai: say("KI"), apps: say("Andere Apps verbinden") };
const change = body => strong(() => api("/service", body, "PUT"));

/** Der Betreiber schreibt seine Rechtstexte. Ein Entwurf hilft beim Anfang, ist aber nicht geprüft. */
function editDocument(kind, saved, back) {
  const text = { de: saved?.de ?? "", en: saved?.en ?? "" }, area = h("textarea", { rows: 22, "aria-label": DOCUMENTS[kind], maxlength: 60000, oninput: e => { text[shown] = e.target.value; } }), tabs = h("div");
  const close = () => document.getElementById("dialog").close();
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
    form([area], say("Veröffentlichen"), async () => { await strong(() => api("/service/documents/" + kind, text, "PUT")); toast(say("Veröffentlicht.")); close(); await back(); }),
    h("button.text", { onclick: close }, say("Zurück"))));
  show(shown);
}

/** Rechtstexte des Betreibers. */
export const textsCard = (s, again) => card(say("Rechtstexte"), null, h("p.muted", {}, say("Ohne alle drei Texte bleibt die Registrierung geschlossen.")),
  h("ul.rows", {}, ...Object.entries(DOCUMENTS).map(([k, name]) => h("li.row", {}, h("span.grow", {}, name, h("small", {}, s.documents[k] ? say("Fassung vom {0}", day(s.documents[k].created)) : say("fehlt noch"))),
    h("button.text", { onclick: () => editDocument(k, s.documents[k], again) }, s.documents[k] ? say("Bearbeiten") : say("Schreiben"))))));

/** Der gemeinsame Link für alle mit Code. */
export const registrationLink = (s, again, open) => {
  const link = `${location.origin}/register#${s.code}`;
  return card(say("Registrierungslink"), null, ...s.mode === "code" ? [h("p.muted", {}, say("Schick diesen Link an deine Testpersonen. Er gilt, bis du ihn erneuerst.")), h("p.key", {}, link),
    h("button.text", { onclick: async () => { await navigator.clipboard.writeText(link); toast(say("Link kopiert.")); } }, say("Link kopieren")),
    sure(say("Neuer Code"), say("Der alte Link gilt dann nicht mehr. Noch einmal tippen"), async () => { await strong(() => api("/service/code", {})); await again(); }),
    h("p.small.muted", {}, say("{0} von {1} Plätzen belegt.", s.count, s.limit))]
    : [h("p.muted", {}, s.mode === "open" ? say("Gerade kann sich jeder ohne Code registrieren.") : say("Die Registrierung ist geschlossen.")), more(say("Ändern"), open)]);
};

/** Wer sich selbst registrieren darf und wie viele. */
export function registrationCard(s, again) {
  const box = h("div"), save = body => act(async () => { await change(body); await again(); });
  const open = mode => box.replaceChildren(h("div.warning", { role: "alert" }, h("b", {}, say("Bitte lesen, bevor du umstellst")), h("ul", {},
      h("li", {}, say("Andere Personen speichern dann ihre Finanzdaten auf deinem Server. Nach der DSGVO bist du dafür verantwortlich, auch nach einem Einbruch.")),
      h("li", {}, say("Eine Zustimmung der Nutzer ersetzt keine Erlaubnis, die du als Anbieter vielleicht selbst brauchst. Kläre das vorher, vor allem für Bankdaten.")),
      mode === "open" ? h("li", {}, say("Ohne Code kann sich jeder im Internet registrieren.")) : null)),
    form([h("label.switch.agree", {}, h("input", { type: "checkbox", required: true }), h("span.grow", {}, say("Ich habe das verstanden und bin der Betreiber.")))], mode === "open" ? say("Für alle öffnen") : say("Mit Code öffnen"), async () => { await change({ mode }); await again(); }));
  return card(say("Registrierung"), null, h("p.muted", {}, say("Andere können sich selbst ein Konto anlegen und ihre eigenen Zugänge eintragen. Dafür hinterlegst du zuerst deine Texte.")),
    seg(say("Registrierung"), [["closed", say("Geschlossen")], ["code", say("Mit Code")], ["open", say("Für alle")]], s.mode, to => to === s.mode ? box.replaceChildren() : to === "closed" ? save({ mode: to })() : open(to)), box,
    form([h("label", {}, say("Plätze"), h("input", { name: "limit", type: "number", min: 0, max: s.max, value: s.limit, required: true }))], say("Speichern"), async fd => { await change({ limit: +fd.get("limit") }); toast(say("Gespeichert")); await again(); }));
}

/** Was alle anderen verbinden dürfen. */
export const connectionsCard = (s, again) => card(say("Anbindungen"), null, h("p.muted", {}, say("Was alle anderen verbinden dürfen. Für dich geht immer alles, und einzelne Personen schaltest du unter Nutzer frei.")),
  ...Object.entries(FEATURES).map(([k, name]) => h("label.switch", {}, h("span.grow", {}, name, k === "tr" ? h("small", {}, say("Sie geben dafür Telefonnummer und PIN auf deinem Server ein.")) : k === "bank" ? h("small", {}, say("Ohne sie lesen Nutzer ihre Kontoauszüge als Datei ein.")) : null),
    h("input", { type: "checkbox", role: "switch", checked: !s.off.includes(k), onchange: act(async () => { await change({ off: s.off.includes(k) ? s.off.filter(x => x !== k) : [...s.off, k] }); await again(); }) }))));

/** Eigene Daten mitnehmen und das Konto löschen. */
export function accountCard(owner, ctx) {
  const download = act(async () => {
    const data = await strong(() => api("/export")), a = h("a", { href: URL.createObjectURL(new Blob([JSON.stringify(data)], { type: "application/json" })), download: `monet-${new Date().toISOString().slice(0, 10)}.json` });
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60_000);
  });
  return card(say("Deine Daten"), null, h("p.muted", {}, say("Lade alles als Datei herunter, zum Beispiel für eine eigene Installation. Zugänge zu Banken und KI sind nicht enthalten. Die Datei ist nicht verschlüsselt.")),
    h("button.text", { onclick: download }, say("Daten herunterladen")),
    owner ? null : h("p.muted", {}, say("Löschst du dein Konto, verschwinden alle Daten und Sicherungen davon sofort. Freigaben bei Banken werden beendet.")),
    owner ? null : sure(say("Konto löschen"), say("Wirklich alles löschen? Noch einmal tippen"), async () => { await strong(() => api("/account", null, "DELETE")); ctx.logout(); }));
}
