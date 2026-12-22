import { api, passkeyCreate, h, day, clock, toast } from "./util.js";
import { form, codeField, recovery, strong } from "./auth.js";
const dialog = document.getElementById("dialog");
const act = fn => async () => { try { await fn(); } catch (e) { toast(e.message); } };

function bankSetup(bank, again, ctx) {
  const copy = act(async () => { await navigator.clipboard.writeText(bank.redirect); toast("Adresse kopiert."); });
  if (!bank.ready) return [h("p.muted", {}, "Verbindet deine Girokonten bei fast allen Banken über den Dienst Enable Banking, nur lesend. Für eigene Konten ist das kostenlos. Einmalig einrichten:"),
    h("ol.steps", {}, h("li", {}, "Bei ", h("a", { href: "https://enablebanking.com/cp/applications", target: "_blank", rel: "noreferrer" }, "Enable Banking"), " anmelden und eine Anwendung für „Production“ anlegen."),
      h("li", {}, "Als Rückkehradresse eintragen: ", h("button.text.key", { onclick: copy }, bank.redirect)), h("li", {}, "Dort deine eigenen Konten verknüpfen, damit sie freigeschaltet werden."), h("li", {}, "Anwendungs-ID und Schlüsseldatei hier hinterlegen.")),
    form([h("label", {}, "Anwendungs-ID", h("input", { name: "id", autocomplete: "off", required: true, maxlength: 100 })), h("label", {}, "Schlüsseldatei (.pem)", h("input", { name: "pem", type: "file", required: true }))], "Speichern", async fd => {
      const pem = await fd.get("pem").text(); await strong(() => api("/bank/app", { id: fd.get("id"), pem })); again(); })];
  const box = h("div");
  const choose = act(async () => { const names = await api("/bank/list"); box.replaceChildren(form([h("label", {}, "Bank", h("select", { name: "name" }, ...names.map(n => h("option", { value: n }, n))))], "Weiter zur Bank", async fd => {
    const r = await strong(() => api("/bank/connect", { name: fd.get("name") })); location.assign(r.url); })); });
  const remove = a => { const b = h("button.text", { onclick: act(async () => { if (!b.dataset.sure) { b.dataset.sure = "1"; b.textContent = "Samt Umsätzen löschen?"; return; } await api("/bank/" + a.id, null, "DELETE"); await ctx.load(); again(); }) }, "Entfernen"); return b; };
  return [bank.accounts.length ? h("ul.rows", {}, ...bank.accounts.map(a => h("li.row", {}, h("span.grow", {}, a.name, h("small" + (a.status === "live" ? "" : ".down"), {}, a.status === "live" ? `freigegeben bis ${day(a.until)}` : a.message ?? "")), remove(a)))) : h("p.muted", {}, "Der Dienst ist eingerichtet. Jetzt noch deine Banken verbinden."),
    box, h("button.text", { onclick: choose }, bank.accounts.length ? "Bank hinzufügen oder erneuern" : "Bank verbinden")];
}

/** ctx: { data(), load(), refresh(), logout() } */
export async function openSettings(ctx) {
  const [keys, ai, bank] = await Promise.all([api("/passkeys"), api("/ai"), api("/bank")]);
  const again = () => openSettings(ctx), tr = ctx.data().accounts.find(a => a.id === "tr"), out = h("div"), live = tr && tr.status !== "file";
  const wait = async () => {
    for (;;) {
      const s = await api("/tr/status");
      if (s.state === "done") { toast("Trade Republic ist verbunden."); await ctx.refresh(); return again(); }
      if (s.state === "failed") return out.replaceChildren(h("p.bad", { role: "alert" }, s.message));
      if (s.state === "code") return out.replaceChildren(form([codeField("Code für Trade Republic")], "Bestätigen", async fd => { await api("/tr/code", { code: fd.get("code") }); wait(); }));
      if (s.state === "none" || !dialog.open) return;
      out.replaceChildren(h("p", { role: "status" }, `Bitte jetzt in der Trade-Republic-App bestätigen. Noch ${s.seconds} Sekunden.`));
      await new Promise(r => setTimeout(r, 2000));
    }
  };
  const card = (title, ...kids) => h("section.card", {}, h("h2", {}, title), ...kids);
  dialog.replaceChildren(h("div.sheet", {}, h("header.bar", {}, h("h1", {}, "Einstellungen"), h("button.done", { onclick: () => dialog.close() }, "Fertig")),
    card("Trade Republic",
      h("p.muted", {}, tr?.status === "live" ? `Verbunden. Letzter Abgleich um ${clock(tr.as_of)}.` : tr?.status === "reauth" ? "Die Anmeldung ist abgelaufen." : tr?.status === "error" ? tr.message : "Noch nicht verbunden. Der Zugang ist inoffiziell und liest nur."),
      tr?.status === "live" ? null : form([
        h("label", {}, "Telefonnummer", h("input", { name: "phone", type: "tel", autocomplete: "tel", placeholder: "+43", required: true })),
        h("label", {}, "PIN", h("input", { name: "pin", type: "password", inputmode: "numeric", autocomplete: "off", maxlength: 4, required: true })),
        h("p.small.muted", {}, "Die PIN wird nur für die Anmeldung verwendet und nicht gespeichert.")], "Verbinden", async (fd, el) => {
        await strong(() => api("/tr/connect", { phone: fd.get("phone"), pin: fd.get("pin") })); el.reset(); wait();
      }), out,
      live ? h("button.text", { onclick: act(async () => { await api("/tr/disconnect", {}); await ctx.load(); again(); }) }, "Verbindung trennen") : null),
    card("Girokonten", ...bankSetup(bank, again, ctx)),
    card("Bestand aus Datei", h("p.muted", {}, "Trade-Republic-Export, DADAT-Depotbestand, Startdatei oder für jedes andere Depot eine eigene Liste deiner Käufe. Aus dem Trade-Republic-Export kommen auch deine Umsätze."),
      form([h("input", { type: "file", name: "file", accept: ".csv,.json", "aria-label": "Datei", required: true })], "Importieren", async fd => {
        const r = await api("/import", fd); await ctx.load(); await again(); toast(r.message); })),
    card("KI", h("p.muted", {}, ai.ready ? "Aktiv. Claude schätzt deine Sachwerte alle 30 Tage, ordnet unbekannte Händler zu und schreibt den Monatsrückblick." : "Claude schätzt den Wert deiner Sachwerte, ordnet Händler zu, die die App nicht kennt, und schreibt den Monatsrückblick. Dafür brauchst du einen eigenen API-Schlüssel, abgerechnet wird nach Verbrauch."),
      ai.ready ? h("label.switch", {}, h("span.grow", {}, "Monatsrückblick von selbst schreiben"), h("input", { type: "checkbox", role: "switch", checked: ai.review, onchange: e => act(() => api("/review", { on: e.target.checked }, "PUT"))() })) : null,
      h("p.small.muted", {}, "An Claude gehen für Sachwerte die Angaben zum Gegenstand, für die Zuordnung nur Händlernamen. Für den Monatsrückblick gehen auch Beträge hin: Summen je Kategorie, die größten Händler, dein Depot und deine Sparziele. Personennamen filtert die App vorher heraus, Kontonummern und Verwendungszwecke gehen nie hinaus."),
      ai.ready ? h("button.text", { onclick: act(async () => { await api("/ai", null, "DELETE"); again(); }) }, "Schlüssel löschen")
        : form([h("label", {}, "API-Schlüssel", h("input", { name: "key", type: "password", autocomplete: "off", required: true, maxlength: 200 })),
          h("p.small.muted", {}, "Der Schlüssel wird verschlüsselt gespeichert.")], "Speichern", async fd => {
          await strong(() => api("/ai", { code: fd.get("key") })); again(); })),
    card("Sicherheit", h("ul.rows", {}, ...keys.map(k => h("li.row", {}, h("span.grow", {}, k.name, h("small", {}, `seit ${day(k.created)}`)),
        keys.length > 1 ? h("button.text", { onclick: act(async () => { await strong(() => api("/passkeys/" + encodeURIComponent(k.id), null, "DELETE")); again(); }) }, "Löschen") : null))),
      form([h("label", {}, "Name für ein weiteres Gerät", h("input", { name: "name", maxlength: 40, placeholder: "MacBook", required: true }))], "Passkey hinzufügen", async fd => {
        const { flow, options } = await strong(() => api("/passkeys/begin", {}));
        await api("/passkeys/finish", { flow, credential: await passkeyCreate(options), name: fd.get("name") }); again(); }),
      h("button.text", { onclick: act(async () => { const r = await strong(() => api("/recovery", {})); dialog.replaceChildren(h("div.sheet", {}, h("h1", {}, "Neue Codes"), ...recovery(r.recovery), h("button.primary", { onclick: again }, "Gespeichert"))); }) }, "Neue Wiederherstellungscodes"),
      h("button.text", { onclick: act(async () => { await api("/logout/others", {}); toast("Alle anderen Geräte sind abgemeldet."); }) }, "Andere Geräte abmelden"),
      h("button.text", { onclick: act(async () => { await api("/logout", {}); ctx.logout(); }) }, "Abmelden"))));
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
