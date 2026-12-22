import { say, message, lang, choose, LANGS } from "./i18n.js";
import { act, api, passkeyCreate, h, day, clock, sleep, toast, store } from "./util.js";
import { form, gate, codeField, recovery, strong, warning, automaticWarning, footer } from "./auth.js";
import { I, icon, opening, seg, waiting } from "./ui.js";
import { appsCard } from "./apps.js";
import { pluginsCard } from "./plugins.js";
import { accountCard, serviceCard } from "./service.js";
const dialog = document.getElementById("dialog");

let names = null;
/** Die Liste lädt schon beim Öffnen der Einstellungen, damit sie beim Tippen da ist. */
const bankNames = () => names ??= api("/bank/list").catch(e => { names = null; throw e; });
/** Bank suchen und antippen. Danach geht es zur Anmeldung bei der Bank. */
function bankPicker(all) {
  const list = h("ul.rows.scroll"), state = h("p", { role: "status" }), search = h("input", { type: "search", autocomplete: "off", placeholder: say("Name der Bank"), oninput: () => show() });
  const pick = async name => {
    list.inert = true; state.textContent = say("Verbindung zu {0} wird vorbereitet …", name);
    try {
      const r = await strong(() => api("/bank/connect", { name }));
      state.textContent = say("Du wirst zu {0} weitergeleitet …", name); location.assign(r.url);
      // Der Knopf bleibt beschäftigt, bis die Seite der Bank da ist.
      await sleep(15_000);
    } catch (e) { state.textContent = ""; throw e; } finally { list.inert = false; }
  };
  const show = () => {
    const words = search.value.toLowerCase().split(/\s+/).filter(Boolean), found = all.filter(n => words.every(w => n.toLowerCase().includes(w)));
    list.replaceChildren(...found.map(n => h("li", {}, h("button.row.slim", { type: "button", onclick: () => pick(n) }, h("span.grow", {}, n), icon(I.go)))), ...(found.length ? [] : [h("li.muted", {}, say("Keine Bank gefunden."))]));
  };
  show();
  return h("div.stack", {}, h("label", {}, say("Welche Bank?"), search), state, list);
}

function bankSetup(bank, again, ctx) {
  const copy = act(async () => { await navigator.clipboard.writeText(bank.redirect); toast(say("Adresse kopiert.")); });
  if (!bank.ready) return [h("p.muted", {}, say("Verbindet deine Girokonten bei fast allen Banken über den Dienst Enable Banking, nur lesend. Für eigene Konten ist das kostenlos. Einmalig einrichten:")),
    h("ol.steps", {}, h("li", {}, say("Bei "), h("a", { href: "https://enablebanking.com/cp/applications", target: "_blank", rel: "noreferrer" }, "Enable Banking"), say(" anmelden und eine Anwendung für „Production“ anlegen.")),
      h("li", {}, say("Als Rückkehradresse eintragen: "), h("button.text.key", { onclick: copy }, bank.redirect)), h("li", {}, say("Dort deine eigenen Konten verknüpfen, damit sie freigeschaltet werden.")), h("li", {}, say("Anwendungs-ID und Schlüsseldatei hier hinterlegen."))),
    form([h("label", {}, say("Anwendungs-ID"), h("input", { name: "id", autocomplete: "off", required: true, maxlength: 100 })), h("label", {}, say("Schlüsseldatei (.pem)"), h("input", { name: "pem", type: "file", required: true }))], say("Speichern"), async fd => {
      const pem = await fd.get("pem").text(); await strong(() => api("/bank/app", { id: fd.get("id"), pem })); again(); })];
  const box = h("div");
  bankNames().catch(() => {});
  const choose = async () => {
    box.replaceChildren(waiting(say("Banken werden geladen …")));
    try { box.replaceChildren(bankPicker(await bankNames())); box.querySelector("input").focus({ preventScroll: true }); } catch (e) { box.replaceChildren(); throw e; }
  };
  const remove = a => { const b = h("button.text", { onclick: act(async () => { if (!b.dataset.sure) { b.dataset.sure = "1"; b.textContent = say("Samt Umsätzen löschen?"); return; } await api("/bank/" + a.id, null, "DELETE"); await ctx.load(); again(); }) }, say("Entfernen")); return b; };
  return [bank.accounts.length ? h("ul.rows", {}, ...bank.accounts.map(a => h("li.row", {}, h("span.grow", {}, a.name, h("small" + (["live", "loading"].includes(a.status) ? "" : ".down"), {}, a.status === "loading" ? say("Umsätze werden geladen …") : a.status === "live" ? say("freigegeben bis {0}", day(a.until)) : message(a.message))), remove(a)))) : h("p.muted", {}, say("Der Dienst ist eingerichtet. Jetzt noch deine Banken verbinden.")),
    box, h("button.text", { onclick: e => { const b = e.currentTarget; return choose().then(() => { b.hidden = true; }); } }, bank.accounts.length ? say("Bank hinzufügen oder erneuern") : say("Bank verbinden"))];
}

const card = (title, ...kids) => h("section.card", {}, h("h2", {}, title), ...kids);
/** Knopf für etwas, das sich nicht zurücknehmen lässt: erst der zweite Druck zählt. */
const sure = (label, question, fn) => { const b = h("button.text", { onclick: async () => { if (!b.dataset.sure) { b.dataset.sure = "1"; b.textContent = question; return; } await fn(); } }, label); return b; };

function brokerCard(tr, again, ctx) {
  const out = h("div"), live = tr && tr.status !== "file";
  const wait = async () => {
    for (;;) {
      const s = await api("/tr/status");
      if (!out.isConnected) return;
      if (s.state === "done") {
        out.replaceChildren(waiting(say("Verbunden. Dein Depot wird geladen …")));
        await ctx.refresh(); toast(say("Trade Republic ist verbunden.")); return out.isConnected ? again() : null;
      }
      if (s.state === "failed") return out.replaceChildren(h("p.bad", { role: "alert" }, message(s.message)));
      if (s.state === "code") return out.replaceChildren(form([codeField(say("Code für Trade Republic"))], say("Bestätigen"), async fd => { await api("/tr/code", { code: fd.get("code") }); wait().catch(e => toast(e.message)); }));
      if (s.state === "none") return;
      out.replaceChildren(h("p", { role: "status" }, say("Bitte jetzt in der Trade-Republic-App bestätigen. Noch {0} Sekunden.", s.seconds)));
      await sleep(1000);
    }
  };
  return card("Trade Republic",
    h("p.muted", {}, tr?.status === "live" ? say("Verbunden. Letzter Abgleich um {0}.", clock(tr.as_of)) : tr?.status === "reauth" ? say("Die Anmeldung ist abgelaufen.") : tr?.status === "error" ? message(tr.message) : say("Noch nicht verbunden. Der Zugang ist inoffiziell und liest nur.")),
    tr?.status === "live" ? null : form([
      h("label", {}, say("Telefonnummer"), h("input", { name: "phone", type: "tel", autocomplete: "tel", placeholder: "+43", required: true })),
      h("label", {}, "PIN", h("input", { name: "pin", type: "password", inputmode: "numeric", autocomplete: "off", maxlength: 4, required: true })),
      h("p.small.muted", {}, say("Die PIN wird nur für die Anmeldung verwendet und nicht gespeichert."))], say("Verbinden"), async (fd, el) => {
      out.replaceChildren(h("p", { role: "status" }, say("Verbindung zu Trade Republic wird aufgebaut …")));
      try { await strong(() => api("/tr/connect", { phone: fd.get("phone"), pin: fd.get("pin") })); } catch (e) { out.replaceChildren(); throw e; }
      el.reset(); wait().catch(e => out.replaceChildren(h("p.bad", { role: "alert" }, e.message)));
    }), out,
    live ? h("button.text", { onclick: act(async () => { await api("/tr/disconnect", {}); await ctx.load(); again(); }) }, say("Verbindung trennen")) : null);
}

const bankCard = (bank, again, ctx) => card(say("Girokonten"), ...bankSetup({ ...bank, accounts: bank.accounts.filter(a => a.status !== "file") }, again, ctx));

const fileCard = (again, ctx) => card(say("Bestand aus Datei"), h("p.muted", {}, say("Trade-Republic-Export, DADAT-Depotbestand, Startdatei oder für jedes andere Depot eine eigene Liste deiner Käufe. Für manche Depots gibt es auch ein Plugin. Aus dem Trade-Republic-Export kommen auch deine Umsätze.")),
  form([h("input", { type: "file", name: "file", accept: ".csv,.json", "aria-label": say("Datei"), required: true })], say("Importieren"), async fd => {
    const r = await api("/import", fd); await ctx.load(); ctx.follow(r.running); toast(message(r.message)); await again(); }),
  ctx.byHand ? h("button.text", { onclick: ctx.byHand }, say("Lieber von Hand eintragen")) : null);

/** Kontoauszug aus dem Online-Banking, für alle ohne Bankverbindung. */
function csvCard(bank, again, ctx) {
  const mine = bank.accounts.filter(a => a.status === "file"), names = [...new Set(mine.map(a => a.name))];
  return card(say("Girokonto per Datei"), h("p.muted", {}, say("Lade in deinem Online-Banking die Umsätze als CSV herunter und hier hoch. Vorbereitet ist das für George und Bank Austria, andere Banken gehen oft auch. Umsätze, die schon da sind, zählen nicht doppelt.")),
    mine.length ? h("ul.rows", {}, ...mine.map(a => h("li.row", {}, h("span.grow", {}, a.name, h("small", {}, say("zuletzt eingelesen am {0}", day(a.as_of)))),
      sure(say("Entfernen"), say("Samt Umsätzen löschen?"), async () => { await api("/bank/" + a.id, null, "DELETE"); await ctx.load(); again(); })))) : null,
    form([h("input", { type: "file", name: "file", accept: ".csv,.txt", "aria-label": say("Datei"), required: true }),
      h("label", {}, say("Kontostand laut Bank"), h("input", { name: "balance", inputmode: "decimal", autocomplete: "off", maxlength: 20, placeholder: "1.234,56", required: !mine.length }), h("small", {}, mine.length ? say("Nur nötig, wenn der Stand in der App nicht mehr stimmt.") : say("Er steht nicht in der Datei. Beim nächsten Mal rechnet die App ihn weiter."))),
      h("label", {}, say("Name des Kontos"), h("input", { name: "name", autocomplete: "off", maxlength: 60, placeholder: names[0] ?? "George" }), h("small", {}, say("Nur nötig, wenn du bei einer Bank mehrere Konten hast. Verwende dann immer denselben Namen.")))], say("Importieren"), async fd => {
      const r = await api("/import", fd); await ctx.load(); ctx.follow(r.running); toast(message(r.message)); await again(); }));
}

/** Übersicht, Depot und Analyse gibt es immer, den Rest schaltet jeder für sich dazu. */
const areasCard = (areas, again, ctx) => card(say("Bereiche"), h("p.muted", {}, say("Depot und Analyse sind immer da. Was du ausschaltest, siehst du nur nicht mehr. Deine Daten bleiben und zählen weiter zum Gesamtvermögen.")),
  ...[["daily", say("Alltag"), say("Girokonten, Ausgaben, Budgets und Bargeld")], ["things", say("Sachwerte"), say("Motorrad, Uhr, Technik mit geschätztem Wert")], ["friends", say("Freunde"), say("Rendite vergleichen. Ausgeschaltet teilst du auch nichts.")]].map(([id, name, about]) => h("label.switch", {}, h("span.grow", {}, name, h("small", {}, about)),
    h("input", { type: "checkbox", role: "switch", checked: areas.includes(id), onchange: act(async () => { await api("/areas", { on: areas.includes(id) ? areas.filter(a => a !== id) : [...areas, id] }, "PUT"); await ctx.load(); again(); }) }))));

const aiCard = (ai, again) => card(say("KI"), h("p.muted", {}, ai.ready ? say("Aktiv. Claude schätzt deine Sachwerte alle 30 Tage, ordnet unbekannte Händler zu und schreibt den Monatsrückblick.") : say("Claude schätzt den Wert deiner Sachwerte, ordnet Händler zu, die die App nicht kennt, und schreibt den Monatsrückblick. Dafür brauchst du einen eigenen API-Schlüssel, abgerechnet wird nach Verbrauch.")),
  ai.ready ? h("label.switch", {}, h("span.grow", {}, say("Monatsrückblick von selbst schreiben")), h("input", { type: "checkbox", role: "switch", checked: ai.review, onchange: act(e => api("/review", { on: e.target.checked }, "PUT")) })) : null,
  h("p.small.muted", {}, say("An Claude gehen für Sachwerte die Angaben zum Gegenstand, für die Zuordnung nur Händlernamen. Für den Monatsrückblick gehen auch Beträge hin: Summen je Kategorie, die größten Händler, dein Depot und deine Sparziele. Personennamen filtert die App vorher heraus, Kontonummern und Verwendungszwecke gehen nie hinaus.")),
  ai.ready ? h("button.text", { onclick: act(async () => { await api("/ai", null, "DELETE"); again(); }) }, say("Schlüssel löschen"))
    : form([h("label", {}, say("API-Schlüssel"), h("input", { name: "key", type: "password", autocomplete: "off", required: true, maxlength: 200 })),
      h("p.small.muted", {}, say("Der Schlüssel wird verschlüsselt gespeichert."))], say("Speichern"), async fd => {
      await strong(() => api("/ai", { code: fd.get("key") })); again(); }));

// ---------- Verschlüsselung ----------
const password = (name, label, autocomplete) => h("label", {}, label, h("input", { name, type: "password", autocomplete, minlength: 12, maxlength: 200, required: true }));
function privacyCard(strict, again) {
  const box = h("div"), agree = text => h("label.switch.agree", {}, h("input", { type: "checkbox", required: true }), h("span.grow", {}, text));
  const toStrict = () => box.replaceChildren(warning(
    say("Es aktualisiert sich nichts mehr von selbst, nur noch wenn du die App offen hast."),
    say("Verlierst du das Datenpasswort und den Rettungsschlüssel, sind deine Daten weg. Niemand kann sie wiederherstellen."),
    say("Trade Republic musst du eventuell öfter neu verbinden."),
    say("Deine bisherigen Sicherungen werden gelöscht. Deine anderen Geräte und verbundenen Apps werden abgemeldet."),
    say("Solange du die App benutzt und bis zu 15 Minuten danach ist der Schlüssel im Speicher des Servers.")),
    form([password("password", say("Datenpasswort, mindestens zwölf Zeichen"), "new-password"), password("again", say("Datenpasswort wiederholen"), "new-password"),
      agree(say("Ich habe verstanden, dass meine Daten ohne Datenpasswort und Rettungsschlüssel verloren sind."))], say("Streng verschlüsseln"), async fd => {
      if (fd.get("password") !== fd.get("again")) throw new Error(say("Die beiden Passwörter sind nicht gleich."));
      const r = await strong(() => api("/privacy", { strict: true, password: fd.get("password") }, "PUT"));
      dialog.replaceChildren(h("div.sheet", {}, h("h1", {}, say("Dein Rettungsschlüssel")), h("p", {}, say("Er ersetzt das Datenpasswort, falls du es vergisst. Speichere ihn jetzt, er wird nicht noch einmal angezeigt.")), h("p.key", {}, r.rescue), h("button.primary", { onclick: again }, say("Gespeichert"))));
    }));
  const toAutomatic = () => box.replaceChildren(automaticWarning(), h("p", {}, say("Das Datenpasswort und der Rettungsschlüssel gelten danach nicht mehr. Deine anderen Geräte und verbundenen Apps werden abgemeldet.")),
    form([agree(say("Ich habe verstanden, dass der Betreiber des Servers an meine Daten kommen kann, und stimme dem zu."))], say("Automatisch aktualisieren"), async () => {
      await strong(() => api("/privacy", { strict: false }, "PUT")); toast(say("Deine Daten aktualisieren sich wieder von selbst.")); again();
    }));
  return card(say("Verschlüsselung"), h("p.muted", {}, say("Deine Daten liegen immer verschlüsselt auf dem Server. Du wählst, wer den Schlüssel hat.")),
    seg(say("Verschlüsselung"), [["strict", say("Nur mit Login")], ["auto", say("Automatisch")]], strict ? "strict" : "auto", to => to === (strict ? "strict" : "auto") ? box.replaceChildren() : to === "strict" ? toStrict() : toAutomatic()),
    h("p.small.muted", {}, strict ? say("Nur mit Login: Der Schlüssel öffnet sich erst mit deinem Datenpasswort. Aktualisiert wird, wenn du die App offen hast.") : say("Automatisch: Der Server hat den Schlüssel und aktualisiert alle 15 Minuten, auch wenn du nicht da bist.")), box);
}

// ---------- Nutzer ----------
function peopleCard(people, again) {
  const box = h("div"), who = u => u.open ? say("Konto {0}", u.id) : u.name;
  const permit = u => box.replaceChildren(h("h3", {}, who(u)), h("p.small.muted", {}, say("Beides ist für andere aus, weil dein Server dann ihre Bankdaten abruft. Dafür brauchst du als Anbieter vielleicht eine Erlaubnis.")),
    ...[["bank", say("Bankverbindung")], ["tr", "Trade Republic"]].map(([k, name]) => h("label.switch", {}, h("span.grow", {}, name), h("input", { type: "checkbox", role: "switch", checked: u.allow.includes(k), onchange: act(async () => {
      const allow = u.allow.includes(k) ? u.allow.filter(x => x !== k) : [...u.allow, k]; await strong(() => api(`/users/${u.id}/allow`, { features: allow }, "PUT")); u.allow = allow; }) }))));
  const link = (name, r) => box.replaceChildren(h("p", {}, say("Schick diesen Link an {0}. Er gilt {1} Tage und nur einmal.", name, r.days)), h("p.key", {}, r.url),
    h("button.text", { onclick: act(async () => { await navigator.clipboard.writeText(r.url); toast(say("Link kopiert.")); }) }, say("Link kopieren")));
  return card(say("Nutzer"), h("p.muted", {}, say("Jeder hat einen eigenen Login, eigene Daten und eigene Zugänge zu Banken und KI. Niemand sieht in der App die Daten der anderen, außer jemand teilt selbst etwas mit einem Freund.")),
    h("ul.rows", {}, ...people.users.map(u => h("li.row.wrap", {}, h("span.grow", {}, who(u), u.open ? h("small", {}, say("selbst registriert")) : null, h("small", {}, u.seen ? say("zuletzt aktiv am {0}", day(u.seen)) : say("gerade nicht angemeldet"))),
      h("button.text", { onclick: () => permit(u) }, say("Freigaben")),
      h("button.text", { onclick: act(async () => link(who(u), await strong(() => api("/invites", { user: u.id })))) }, say("Neuer Login")),
      sure(say("Löschen"), say("Alles löschen?"), async () => { await strong(() => api("/users/" + u.id, null, "DELETE")); again(); }))),
      ...people.invites.map(i => h("li.row", {}, h("span.grow", {}, i.name, h("small", {}, i.user ? say("neuer Login, Link gilt bis {0}", day(i.until)) : say("eingeladen, Link gilt bis {0}", day(i.until)))),
        h("button.text", { onclick: act(async () => { await api("/invites/" + i.id, null, "DELETE"); again(); }) }, say("Zurückziehen"))))),
    form([h("label", {}, "Name", h("input", { name: "name", autocomplete: "off", maxlength: 40, required: true }))], say("Einladen"), async (fd, el) => {
      const name = fd.get("name"), r = await strong(() => api("/invites", { name })); el.reset(); link(name, r); }),
    box);
}

// ---------- Erste Schritte ----------
/** Führt neue Nutzer durch ihre eigenen Zugänge. Nichts davon kommt vom Besitzer. */
export async function welcome(done, off, step = +(store("welcome") || 0)) {
  store("welcome", String(step));
  const [portfolio, ai, bank] = await Promise.all([api("/portfolio"), api("/ai"), api("/bank")]);
  const tr = portfolio.accounts.find(a => a.id === "tr"), nothing = async () => {}, again = () => welcome(done, off, step);
  const ctx = { load: nothing, follow: nothing, refresh: () => api("/refresh", {}) };
  const steps = [
    off.includes("tr") ? null : [tr && tr.status !== "file", () => brokerCard(tr, again, ctx)],
    !portfolio.areas.includes("daily") ? null : off.includes("bank") ? [bank.accounts.length > 0, () => csvCard(bank, again, ctx)] : [bank.accounts.length > 0, () => bankCard(bank, again, ctx)],
    off.includes("ai") || !portfolio.areas.length ? null : [ai.ready, () => aiCard(ai, again)],
    [portfolio.positions.length > 0, () => fileCard(again, ctx)]].filter(Boolean);
  step = Math.min(step, steps.length - 1);
  const [ready, show] = steps[step], next = async () => {
    if (step + 1 < steps.length) return welcome(done, off, step + 1);
    await api("/welcome", {}, "PUT"); store("welcome", ""); done();
  };
  gate(say("Deine Zugänge"), h("p.muted", {}, say("Schritt {0} von {1}. Verwende hier nur deine eigenen Zugänge, sie gehören nur zu deinem Login.", step + 1, steps.length)), show(),
    portfolio.areas.length ? null : h("p.small.muted", {}, say("Du beginnst mit dem Depot. Alltag und Sachwerte schaltest du in den Einstellungen dazu.")),
    h(ready ? "button.primary" : "button.text", { onclick: act(next) }, ready ? step + 1 < steps.length ? say("Weiter") : say("Weiter zur App") : say("Habe ich nicht, überspringen")),
    step ? h("button.text", { onclick: act(() => welcome(done, off, step - 1)) }, say("Zurück")) : null);
  scrollTo(0, 0);
}

/** ctx: { off, data(), load(), follow(), refresh(), logout(), byHand() } */
export async function openSettings(ctx) {
  const top = dialog.open && dialog.firstChild?.dataset.page === "settings" ? dialog.scrollTop : 0;
  const got = await opening(say("Einstellungen"), () => Promise.all([api("/passkeys"), api("/ai"), api("/bank"), api("/privacy"), api("/users").then(async p => [p, p.owner ? await api("/service") : null]), api("/apps"), api("/state")]));
  if (!got) return;
  const [keys, ai, bank, privacy, [people, service], apps, { documents }] = got, has = k => !ctx.off.includes(k);
  const areas = ctx.data().areas, daily = areas.includes("daily"), again = () => openSettings(ctx), tr = ctx.data().accounts.find(a => a.id === "tr");
  dialog.replaceChildren(h("div.sheet", { "data-page": "settings" }, h("header.bar", {}, h("h1", {}, say("Einstellungen")), h("button.done", { onclick: () => dialog.close() }, say("Fertig"))),
    areasCard(areas, again, ctx), has("tr") ? brokerCard(tr, again, ctx) : null, daily && has("bank") ? bankCard(bank, again, ctx) : null, daily ? csvCard(bank, again, ctx) : null, fileCard(again, ctx), has("ai") ? aiCard(ai, again) : null, has("apps") ? appsCard(apps, card, sure, again) : null, pluginsCard(card, ctx.plugins),
    people.owner ? peopleCard(people, again) : null, service ? serviceCard(service, card, again) : null,
    privacyCard(privacy.strict, again),
    card(say("Sprache"), seg(say("Sprache"), LANGS, lang, choose), ai.ready ? h("p.small.muted", {}, say("Neue KI-Texte schreibt Claude ab jetzt in dieser Sprache.")) : null),
    card(say("Sicherheit"), h("ul.rows", {}, ...keys.map(k => h("li.row", {}, h("span.grow", {}, k.name, h("small", {}, say("seit {0}", day(k.created)))),
        keys.length > 1 ? h("button.text", { onclick: act(async () => { await strong(() => api("/passkeys/" + encodeURIComponent(k.id), null, "DELETE")); again(); }) }, say("Löschen")) : null))),
      form([h("label", {}, say("Name für ein weiteres Gerät"), h("input", { name: "name", maxlength: 40, placeholder: "MacBook", required: true }))], say("Passkey hinzufügen"), async fd => {
        const { flow, options } = await strong(() => api("/passkeys/begin", {}));
        await api("/passkeys/finish", { flow, credential: await passkeyCreate(options), name: fd.get("name") }); again(); }),
      h("button.text", { onclick: act(async () => { const r = await strong(() => api("/recovery", {})); dialog.replaceChildren(h("div.sheet", {}, h("h1", {}, say("Neue Codes")), ...recovery(r.recovery), h("button.primary", { onclick: again }, say("Gespeichert")))); }) }, say("Neue Wiederherstellungscodes")),
      h("button.text", { onclick: act(async () => { await api("/logout/others", {}); toast(say("Alle anderen Geräte sind abgemeldet.")); }) }, say("Andere Geräte abmelden")),
      h("button.text", { onclick: act(async () => { await api("/logout", {}); ctx.logout(); }) }, say("Abmelden"))), accountCard(people.owner, card, sure, ctx), footer(documents)));
  // Nach einer Änderung bleibt man dort, wo man war.
  dialog.scrollTop = top;
}
