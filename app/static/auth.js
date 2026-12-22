import { say, lang, choose, LANGS } from "./i18n.js";
import { api, passkeyCreate, passkeyGet, h } from "./util.js";
import { logo } from "./ui.js";
const app = document.getElementById("app"), dialog = document.getElementById("dialog");

const other = LANGS.find(([l]) => l !== lang);
export const gate = (title, ...rest) => { dialog.close(); app.replaceChildren(h("div.gate", {}, logo(), h("h1", {}, title), ...rest, h("button.text", { lang: other[0], onclick: () => choose(other[0]) }, other[1]))); app.removeAttribute("aria-busy"); };

export function form(fields, label, submit) {
  const err = h("p.bad", { role: "alert" }), btn = h("button.primary", { type: "submit" }, label);
  return h("form", { onsubmit: async e => {
    e.preventDefault(); btn.disabled = true; err.textContent = "";
    try { await submit(new FormData(e.target), e.target); } catch (x) { err.textContent = x.message; } finally { btn.disabled = false; }
  } }, ...fields, err, btn);
}
export const codeField = (text = say("Code aus der Authenticator-App")) => h("label", {}, text,
  h("input", { name: "code", autocomplete: "one-time-code", inputmode: "text", autocapitalize: "off", required: true, maxlength: 24 }));

export function showLogin(done) {
  gate("Monet", form([h("p.muted", {}, say("Zuerst dein Passkey, danach der Code."))], say("Mit Passkey anmelden"), async () => {
    const { flow, options } = await api("/login/begin", {});
    await api("/login/passkey", { flow, credential: await passkeyGet(options) });
    const f = form([codeField()], say("Anmelden"), async fd => { 
      const r = await api("/login/code", { flow, code: fd.get("code") });
      if (!r.locked) return done();
      const u = form([h("label", {}, say("Datenpasswort oder Rettungsschlüssel"), h("input", { name: "password", type: "password", autocomplete: "current-password", maxlength: 200, required: true }))], say("Entsperren"), async p => { await api("/login/unlock", { flow, password: p.get("password") }); done(); });
      gate(say("Deine Daten entsperren"), h("p.muted", {}, say("Du hast die strenge Verschlüsselung gewählt.")), u, h("button.text", { onclick: () => showLogin(done) }, say("Von vorne beginnen")));
      u.querySelector("input").focus();
    });
    gate(say("Noch der Code"), f, h("p.muted.small", {}, say("Kein Zugriff auf die App? Ein Wiederherstellungscode geht auch.")),
      h("button.text", { onclick: () => showLogin(done) }, say("Von vorne beginnen")));
    f.querySelector("input").focus();
  }));
}

/** invited: Die App läuft schon, der Code in der Adresse ist eine Einladung. */
export function showSetup(done, invited) {
  const preset = location.hash.slice(1);
  gate(invited ? say("Du bist eingeladen") : say("Einrichten"), form(invited ? [h("p", {}, say("Du bekommst einen eigenen Login und eigene Daten, die kein anderer Nutzer in der App sieht.")),
    h("p.muted", {}, say("Gut zu wissen: Wer den Server betreibt, kann technisch an die Daten kommen. In den Einstellungen kannst du auf strenge Verschlüsselung umstellen.")), h("input", { name: "code", type: "hidden", value: preset })]
    : [h("p.muted", {}, say("Den Einrichtungscode hat dir die Installation am Server angezeigt.")),
    h("label", {}, say("Einrichtungscode"), h("input", { name: "code", value: preset, autocomplete: "off", required: true }))], say("Weiter"), async fd => {
    const s = await api("/setup/begin", { code: fd.get("code") });
    history.replaceState(null, "", "/");
    let credential = null;
    gate(say("Zweiter Faktor"), h("p", {}, say("Scanne den QR-Code mit deiner Authenticator-App. Am Handy kopierst du stattdessen den Schlüssel.")),
      h("img.qr", { src: s.qr, alt: say("QR-Code für die Authenticator-App") }), h("p.key", {}, s.secret),
      form([codeField(say("Code zur Bestätigung"))], say("Passkey anlegen"), async fd2 => {
        credential ??= await passkeyCreate(s.options);
        const r = await api("/setup/finish", { flow: s.flow, credential, code: fd2.get("code"), name: say("Erstes Gerät") });
        gate(say("Fertig"), ...recovery(r.recovery), h("button.primary", { onclick: done }, say("Weiter zur App")));
      }));
  }));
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
