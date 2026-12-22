import { say, lang, choose, LANGS } from "./i18n.js";
import { api, day, passkeyCreate, passkeyGet, h } from "./util.js";
import { logo } from "./ui.js";
const app = document.getElementById("app"), dialog = document.getElementById("dialog");
const SOURCE = "https://github.com/PuffyBooy/Monet";
export const DOCUMENTS = { terms: say("Nutzungsbedingungen"), privacy: say("Datenschutz"), imprint: say("Impressum") };

const other = LANGS.find(([l]) => l !== lang);
export const gate = (title, ...rest) => { dialog.close(); app.replaceChildren(h("div.gate", {}, logo(), h("h1", {}, title), ...rest, h("button.text", { lang: other[0], onclick: () => choose(other[0]) }, other[1]))); app.removeAttribute("aria-busy"); };

export function form(fields, label, submit) {
  const err = h("p.bad", { role: "alert" }), btn = h("button.primary", { type: "submit" }, label);
  return h("form", { onsubmit: async e => {
    e.preventDefault();
    if (btn.disabled) return;
    btn.disabled = true; btn.ariaBusy = "true"; err.textContent = "";
    try { await submit(new FormData(e.target), e.target); } catch (x) { err.textContent = x.message; } finally { btn.disabled = false; btn.ariaBusy = null; }
  } }, ...fields, err, btn);
}
export const codeField = (text = say("Code aus der Authenticator-App")) => h("label", {}, text,
  h("input", { name: "code", autocomplete: "one-time-code", inputmode: "text", autocapitalize: "off", required: true, maxlength: 24 }));

const outside = (href, text) => h("a", { href, target: "_blank", rel: "noreferrer" }, text);
/** Rechtstexte des Betreibers und der Quellcode, klein am Ende. */
export const footer = documents => documents.length ? h("p.small.muted.footer", {}, ...Object.keys(DOCUMENTS).filter(k => documents.some(d => d.kind === k)).map(k => outside("/" + k, DOCUMENTS[k])), outside(SOURCE, say("Quellcode ansehen"))) : null;
/** Absätze trennt eine Leerzeile. Eine kurze erste Zeile ohne Punkt ist eine Überschrift. */
const legal = text => text.split(/\n\s*\n/).flatMap(part => { const [first, ...rest] = part.split("\n"); return rest.length && first.length < 60 && !/[.:]$/.test(first) ? [h("h3", {}, first), h("p", {}, rest.join("\n"))] : [h("p", {}, part)]; });
export async function showDocument(kind) {
  const d = await api("/documents/" + kind);
  gate(DOCUMENTS[kind], h("p.small.muted", {}, say("Fassung vom {0}", day(d.created))), h("div.legal", {}, ...legal(d[lang] || d.de || d.en)), h("a.text", { href: "/" }, say("Weiter zur App")));
}

/** Kästchen für die Zustimmung. Keines ist vorausgewählt, und bestätigt wird genau die angezeigte Fassung. */
const agree = (...text) => h("label.switch.agree", {}, h("input", { type: "checkbox", required: true }), h("span.grow", {}, ...text));
function agreements(documents) {
  const has = k => documents.some(d => d.kind === k);
  return [has("terms") ? agree(say("Ich stimme den Regeln zu: "), outside("/terms", DOCUMENTS.terms)) : null,
    has("privacy") ? agree(say("Ich habe gelesen, was mit meinen Daten passiert: "), outside("/privacy", DOCUMENTS.privacy)) : null,
    has("terms") || has("privacy") ? agree(say("Ich verbinde nur meine eigenen Konten. Monet darf ihre Daten für mich abrufen und speichern.")) : null].filter(Boolean);
}
const agreed = documents => ({ agreed: documents.map(d => d.id), data: documents.length > 0 });
/** Eine neue Fassung muss jeder bestätigen, bevor es weitergeht. */
export function showConfirm(done, documents, leave) {
  gate(say("Neue Fassung"), h("p", {}, say("Die Bedingungen oder die Hinweise zum Datenschutz haben sich geändert.")),
    form(agreements(documents), say("Bestätigen"), async () => { await api("/consent", agreed(documents)); done(); }), h("button.text", { onclick: leave }, say("Abmelden")));
}

export function showLogin(done, state) {
  const again = () => showLogin(done, state);
  gate("Monet", form([h("p.muted", {}, say("Zuerst dein Passkey, danach der Code."))], say("Mit Passkey anmelden"), async () => {
    const { flow, options } = await api("/login/begin", {});
    await api("/login/passkey", { flow, credential: await passkeyGet(options) });
    const f = form([codeField()], say("Anmelden"), async fd => { 
      const r = await api("/login/code", { flow, code: fd.get("code") });
      if (!r.locked) return done();
      const u = form([h("label", {}, say("Datenpasswort oder Rettungsschlüssel"), h("input", { name: "password", type: "password", autocomplete: "current-password", maxlength: 200, required: true }))], say("Entsperren"), async p => { await api("/login/unlock", { flow, password: p.get("password") }); done(); });
      gate(say("Deine Daten entsperren"), h("p.muted", {}, say("Du hast die strenge Verschlüsselung gewählt.")), u, h("button.text", { onclick: again }, say("Von vorne beginnen")));
      u.querySelector("input").focus();
    });
    gate(say("Noch der Code"), f, h("p.muted.small", {}, say("Kein Zugriff auf die App? Ein Wiederherstellungscode geht auch.")),
      h("button.text", { onclick: again }, say("Von vorne beginnen")));
    f.querySelector("input").focus();
  }), state.mode === "closed" ? null : h("button.text", { onclick: () => showSetup(done, state, "register") }, say("Konto erstellen")), footer(state.documents));
}

const password = (name, label) => h("label", {}, label, h("input", { name, type: "password", autocomplete: "new-password", minlength: 12, maxlength: 200, required: true }));
export const warning = (...points) => h("div.warning", { role: "alert" }, h("b", {}, say("Bitte lesen, bevor du umstellst")), h("ul", {}, ...points.map(p => h("li", {}, p))));
export const automaticWarning = () => warning(
  say("Der Server kann deine Daten dann jederzeit entschlüsseln, auch wenn du nicht angemeldet bist."),
  say("Wer vollen Zugriff auf den Server hat, kommt damit an deine Daten, auch nach einem Einbruch."));
/** Wer den Schlüssel hat. Voreingestellt nur der Nutzer selbst. */
function chooseKey(next) {
  const strict = () => gate(say("Deine Daten verschlüsseln"), h("p", {}, say("Mit diesem Passwort werden deine Daten verschlüsselt. Es liegt nicht am Server, darum kann sie dort ohne dich niemand öffnen.")),
    h("p.muted", {}, say("Deine Konten und Kurse aktualisieren sich jedes Mal, wenn du die App öffnest.")), h("p.small.muted", {}, say("Solange du die App benutzt und bis zu 15 Minuten danach ist der Schlüssel im Speicher des Servers.")),
    form([password("password", say("Datenpasswort, mindestens zwölf Zeichen")), password("again", say("Datenpasswort wiederholen"))], say("Weiter"), async fd => {
      if (fd.get("password") !== fd.get("again")) throw new Error(say("Die beiden Passwörter sind nicht gleich."));
      next({ password: fd.get("password"), automatic: false }); }),
    h("button.text", { onclick: automatic }, say("Lieber von selbst aktualisieren")));
  const automatic = () => gate(say("Von selbst aktualisieren"), h("p", {}, say("Der Server aktualisiert alle 15 Minuten, auch wenn du nicht da bist. Dafür muss er deinen Schlüssel haben.")), automaticWarning(),
    form([agree(say("Ich habe verstanden, dass der Betreiber des Servers an meine Daten kommen kann, und stimme dem zu."))], say("Weiter"), async () => next({ automatic: true })),
    h("button.text", { onclick: strict }, say("Zurück")));
  strict();
}

/** kind: "owner" richtet die App ein, "invited" kommt über einen Link, "register" legt sich selbst ein Konto an. */
export function showSetup(done, state, kind) {
  const preset = location.hash.slice(1), documents = kind === "owner" ? [] : state.documents.filter(d => d.kind !== "imprint"), hidden = h("input", { name: "code", type: "hidden", value: preset });
  const intro = h("p", {}, say("Du bekommst einen eigenen Login und eigene Daten. Kein anderer Nutzer sieht sie in der App, solange du nichts teilst."));
  const code = h("label", {}, say("Registrierungscode"), h("input", { name: "code", value: preset, autocomplete: "off", autocapitalize: "off", required: true, maxlength: 60 }));
  if (kind === "register" && state.mode === "closed") return gate(say("Noch geschlossen"), h("p", {}, say("Hier kommst du nur mit einer Einladung herein.")), h("a.text", { href: "/" }, say("Zur Anmeldung")), footer(state.documents));
  gate({ owner: say("Einrichten"), invited: say("Du bist eingeladen"), register: say("Konto erstellen") }[kind], kind === "register" && state.mode === "code" ? h("p.muted", {}, say("Monet ist noch in einer geschlossenen Testphase. Den Code bekommst du vom Betreiber.")) : null, form(kind !== "owner" ? [intro, kind === "register" && state.mode === "code" ? code : hidden, ...agreements(documents)]
    : [h("p.muted", {}, say("Den Einrichtungscode hat dir die Installation am Server angezeigt.")),
    h("label", {}, say("Einrichtungscode"), h("input", { name: "code", value: preset, autocomplete: "off", required: true }))], say("Weiter"), async fd => {
    const s = await api(kind === "register" ? "/register/begin" : "/setup/begin", { code: fd.get("code"), ...agreed(documents) });
    history.replaceState(null, "", "/");
    let credential = null;
    const finish = choice => gate(say("Zweiter Faktor"), h("p", {}, say("Scanne den QR-Code mit deiner Authenticator-App. Am Handy kopierst du stattdessen den Schlüssel.")),
      h("img.qr", { src: s.qr, alt: say("QR-Code für die Authenticator-App") }), h("p.key", {}, s.secret),
      form([codeField(say("Code zur Bestätigung"))], say("Passkey anlegen"), async fd2 => {
        credential ??= await passkeyCreate(s.options);
        const r = await api("/setup/finish", { flow: s.flow, credential, code: fd2.get("code"), name: say("Erstes Gerät"), ...choice });
        gate(say("Fertig"), ...(r.rescue ? [h("p", {}, say("Das ist dein Rettungsschlüssel. Er ersetzt das Datenpasswort. Verlierst du beides, sind deine Daten weg, und niemand kann sie wiederherstellen.")), h("p.key", {}, r.rescue)] : []), ...recovery(r.recovery),
          form([agree(say("Ich habe alles an einem sicheren Ort gespeichert."))], say("Weiter zur App"), async () => done()));
      }));
    s.choose ? chooseKey(finish) : finish({});
  }), kind === "register" ? h("button.text", { onclick: () => showLogin(done, state) }, say("Ich habe schon ein Konto")) : null, footer(state.documents));
}
export const recovery = codes => [h("p", {}, say("Das sind deine Wiederherstellungscodes. Jeder ersetzt einmal den Code aus der App. Speichere sie jetzt, sie werden nicht noch einmal angezeigt.")),
  h("div.codes", {}, ...codes.map(c => h("span", {}, c)))];

/** Führt einen heiklen Schritt aus und fragt den Passkey nach, wenn die letzte Bestätigung zu alt ist. */
export async function strong(action) {
  try { return await action(); } catch (e) {
    if (e.message !== "reauth") throw e;
    const { flow, options } = await api("/reauth/begin", {});
    await api("/reauth/finish", { flow, credential: await passkeyGet(options) });
    return action();
  }
}
