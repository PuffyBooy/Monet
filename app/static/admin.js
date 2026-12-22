import { say, message, lang } from "./i18n.js";
import { act, api, h, num, day, clock, toast } from "./util.js";
import { DOCUMENTS, form, strong } from "./auth.js";
import { I, card, facts, icon, logo, more, seg, sheet, sure, tile } from "./ui.js";
import { connectionsCard, registrationCard, registrationLink, textsCard } from "./service.js";

const app = document.getElementById("app"), dialog = document.getElementById("dialog");
const PAGES = [["overview", say("Übersicht"), "M4 5h7v6H4zM13 5h7v10h-7zM4 13h7v6H4zM13 17h7v2h-7z"], ["users", say("Nutzer"), "M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM2.5 20c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6M16 4.5a3.5 3.5 0 0 1 0 6.5M18 14.5c2.2.8 3.5 2.8 3.5 5.5"],
  ["system", say("System"), "M4 5h16v6H4zM4 13h16v6H4zM7.5 8h.01M7.5 16h.01"], ["log", say("Protokoll"), "M5 6h14M5 12h14M5 18h9"]];
const MODE = { closed: say("Geschlossen"), code: say("Mit Code"), open: say("Für alle") };
const ALLOW = { ai: say("KI"), apps: say("Andere Apps verbinden"), bank: say("Bankverbindung"), tr: "Trade Republic" };
/** Texte zu den Einträgen aus app/journal.py. */
const EVENTS = { login: () => say("Angemeldet"), failed: () => say("Falscher Code oder falsches Passwort"), joined: () => say("Konto angelegt"), renewed: () => say("Login eingerichtet"),
  blocked: () => say("Gesperrt"), unblocked: () => say("Entsperrt"), allowed: d => d ? say("Freigegeben: {0}", d.split(",").map(k => ALLOW[k]).join(", ")) : say("Freigaben entfernt"), link: () => say("Link für neuen Login erstellt"), invited: () => say("Einladung erstellt"),
  deleted: d => say("Konto {0} gelöscht", d), left: d => say("Konto {0} hat sich selbst gelöscht", d), expired: d => say("Leeres Konto {0} entfernt", d),
  code: () => say("Neuer Registrierungscode"), mode: d => say("Registrierung: {0}", MODE[d]), text: d => say("{0} veröffentlicht", DOCUMENTS[d]) };
const SIGN_INS = ["login", "failed", "joined", "renewed"];
let page = "overview", filter = "all", data = null;

const bytes = n => n >= 1e9 ? `${num(n / 1e9, 1)} GB` : `${num(n / 1e6, n < 1e7 ? 1 : 0)} MB`;
const when = ts => day(ts) === day(Date.now() / 1000) ? say("heute, {0}", clock(ts)) : `${day(ts)}, ${clock(ts)}`;
const who = u => u.open ? say("Konto {0}", u.id) : u.name;
const name = id => { const u = data.users.find(x => x.id === id); return u ? who(u) : say("Du"); };
const stale = () => !data.backup.at || Date.now() / 1000 - data.backup.at > 2 * 86400;
const failures = () => data.errors.filter(e => e.level === "error");

async function load() {
  const [people, service, admin] = await Promise.all([api("/users"), api("/service"), api("/admin")]);
  data = { ...people, service, ...admin }; render();
}
const go = to => { page = to; render(); scrollTo(0, 0); app.querySelector(".page").classList.add("in"); load().catch(e => toast(e.message)); };

// ---------- Übersicht ----------
const entry = e => h("li.row.slim", {}, h("span.grow", {}, name(e.user), h("small" + (e.kind === "failed" ? ".down" : ""), {}, EVENTS[e.kind]?.(e.detail) ?? e.kind)), h("small", {}, clock(e.at)));
function problems(level, title, about) {
  const found = data.errors.filter(e => e.level === level);
  return found.length ? card(title, null, h("p.small.muted", {}, about), h("ul.rows", {}, ...found.map(e => h("li.row", {}, h("span.grow", {}, message(e.text), h("small", {}, [e.kind, e.place].filter(Boolean).join(", "))),
    h("span.end", {}, say("{0}-mal", e.count), h("small", {}, when(e.last))))))) : null;
}
function overview() {
  const { space, backup, users, service } = data, wrong = failures().reduce((n, e) => n + e.count, 0), last = data.log.filter(e => e.kind === "login").slice(0, 5), full = space.free < space.total * .1;
  return [stale() ? h("div.notice", { role: "alert" }, say("Die letzte Sicherung ist älter als zwei Tage oder fehlt.")) : null,
    full ? h("div.notice", { role: "alert" }, say("Am Server wird der Platz knapp.")) : null,
    h("div.stats", {}, tile(say("Nutzer"), String(users.length + 1), say("mit dir")), tile(say("Speicher"), bytes(space.data + space.backup), say("{0} frei", bytes(space.free))),
      tile(say("Sicherung"), backup.at ? day(backup.at) : say("fehlt"), backup.at ? clock(backup.at) : ""), tile(say("Fehler"), String(wrong), say("in 30 Tagen"))),
    h("div.columns", {}, h("div.main", {}, data.errors.length ? null : card(say("Fehler"), null, h("p.muted", {}, say("Keine Fehler. Alles läuft."))),
      problems("error", say("Fehler"), say("Gespeichert werden nur Art und Stelle, nie Beträge, Namen oder bei wem es war.")),
      problems("warning", say("Hinweise"), say("Meist war ein fremder Dienst kurz nicht erreichbar. Die App versucht es von selbst noch einmal.")),
      data.errors.length ? h("button.text", { onclick: async () => { await api("/admin/errors", null, "DELETE"); await load(); } }, say("Liste leeren")) : null),
    h("div.side", {}, card(say("Zuletzt angemeldet"), more(say("Protokoll"), () => go("log")), last.length ? h("ul.rows", {}, ...last.map(e => h("li.row.slim", {}, h("span.grow", {}, name(e.user)), h("small", {}, when(e.at))))) : h("p.muted", {}, say("Noch keine Anmeldung aufgezeichnet."))),
      card(say("Sicherungen"), null, facts([[say("Deine eigenen Daten"), backup.own ? when(backup.own) : say("noch nie")], [say("Aufbewahrt"), say("{0} von 14 Tagen", backup.days)], [say("Größe"), bytes(space.backup)], [say("Daten der App"), bytes(space.data)]]),
        h("p.small.muted", {}, say("Bei der Einstellung „Nur mit Login“ werden Daten nur gesichert, wenn man die App öffnet.")), h("p.small.muted", {}, say("Sie liegen auf demselben Server. Geht er verloren, sind auch die Sicherungen weg."))),
      card(say("Registrierung"), more(say("Ändern"), () => go("system")), h("p.muted", {}, service.mode === "closed" ? say("Geschlossen. Herein kommt nur, wen du einlädst.") : say("{0}. {1} von {2} Plätzen belegt.", MODE[service.mode], service.count, service.limit)))))];
}

// ---------- Nutzer ----------
const copy = (link, box) => box.replaceChildren(h("p.key", {}, link), h("button.text", { onclick: act(async () => { await navigator.clipboard.writeText(link); toast(say("Link kopiert.")); }) }, say("Link kopieren")));
function openUser(u) {
  const box = h("div"), again = async () => { await load(); const fresh = data.users.find(x => x.id === u.id); if (dialog.open) fresh ? openUser(fresh) : dialog.close(); };
  const allow = k => act(async () => { await strong(() => api(`/users/${u.id}/allow`, { features: u.allow.includes(k) ? u.allow.filter(x => x !== k) : [...u.allow, k] }, "PUT")); await again(); });
  sheet(who(u), null, card(null, null, facts([[say("Status"), u.blocked ? say("gesperrt") : say("aktiv")], [say("Dabei seit"), day(u.created)], [say("Zuletzt aktiv"), u.seen ? when(u.seen) : say("gerade nicht angemeldet")], [say("Herkunft"), u.open ? say("selbst registriert") : say("eingeladen")], [say("Speicher"), bytes(data.sizes[u.id] ?? 0)]])),
    card(say("Freigaben"), null, h("p.small.muted", {}, say("Beides ist für andere aus, weil dein Server dann ihre Bankdaten abruft. Dafür brauchst du als Anbieter vielleicht eine Erlaubnis.")),
      ...["bank", "tr"].map(k => h("label.switch", {}, h("span.grow", {}, ALLOW[k]), h("input", { type: "checkbox", role: "switch", checked: u.allow.includes(k), onchange: allow(k) })))),
    u.blocked ? null : card(say("Neuer Login"), null, h("p.muted", {}, say("Für jemanden, der sein Gerät verloren hat. Die Daten bleiben. Sobald der Link benutzt wird, gilt der alte Login nicht mehr.")), box,
      h("button.text", { onclick: async () => { const r = await strong(() => api("/invites", { user: u.id })); copy(r.url, box); box.prepend(h("p", {}, say("Schick diesen Link an {0}. Er gilt {1} Tage und nur einmal.", who(u), r.days))); await load(); } }, say("Link erstellen"))),
    card(say("Zugang"), null, h("p.muted", {}, u.blocked ? say("Gesperrt. Die Daten sind noch da, aber niemand kommt hinein.") : say("Sperren meldet alle Geräte sofort ab und trennt verbundene Apps, bis du wieder entsperrst. Die Daten bleiben.")),
      u.blocked ? h("button.text", { onclick: async () => { await strong(() => api(`/users/${u.id}/blocked`, { on: false }, "PUT")); await again(); } }, say("Entsperren"))
        : sure(say("Sperren"), say("Wirklich sperren? Noch einmal tippen"), async () => { await strong(() => api(`/users/${u.id}/blocked`, { on: true }, "PUT")); await again(); }),
      sure(say("Konto löschen"), say("Alle Daten und Sicherungen löschen? Noch einmal tippen"), async () => { await strong(() => api("/users/" + u.id, null, "DELETE")); await again(); }, ".bad")));
}
function users() {
  return [h("p.sub.muted", {}, say("Beträge, Konten und Umsätze der anderen siehst du hier nie.")),
    h("div.columns", {}, h("div.main", {}, card(say("Nutzer"), null, data.users.length ? h("ul.rows", {}, ...data.users.map(u => h("li", {}, h("button.row", { onclick: () => openUser(u) }, h("span.grow", {}, who(u), h("small" + (u.blocked ? ".down" : ""), {}, u.blocked ? say("gesperrt") : u.seen ? say("zuletzt aktiv am {0}", day(u.seen)) : say("gerade nicht angemeldet"))), icon(I.go))))) : h("p.muted", {}, say("Noch niemand außer dir."))),
      data.invites.length ? card(say("Offene Links"), null, h("ul.rows", {}, ...data.invites.map(i => h("li.row", {}, h("span.grow", {}, i.user ? name(i.user) : i.name, h("small", {}, i.user ? say("neuer Login, Link gilt bis {0}", day(i.until)) : say("eingeladen, Link gilt bis {0}", day(i.until)))),
        h("button.text", { onclick: async () => { await api("/invites/" + i.id, null, "DELETE"); await load(); } }, say("Zurückziehen")))))) : null),
    h("div.side", {}, registrationLink(data.service, load, () => go("system")),
      card(say("Jemanden einladen"), null, h("p.muted", {}, say("Ein Link für eine Person. Er geht auch, wenn die Registrierung geschlossen ist.")),
        form([h("label", {}, "Name", h("input", { name: "name", autocomplete: "off", maxlength: 40, required: true }))], say("Einladen"), async fd => {
          const person = fd.get("name"), r = await strong(() => api("/invites", { name: person })); await load();
          const out = h("div"); copy(r.url, out); sheet(say("Einladung"), null, h("p", {}, say("Schick diesen Link an {0}. Er gilt {1} Tage und nur einmal.", person, r.days)), out); }))))];
}

// ---------- System und Protokoll ----------
function system() {
  const { service, extensions } = data;
  return [h("div.columns", {}, h("div.main", {}, registrationCard(service, load), connectionsCard(service, load), textsCard(service, load)),
    h("div.side", {}, card("Version", null, facts([[say("Stand"), data.version ? data.version.split(" ").map((v, i) => i ? v : day(Date.parse(v) / 1000)).join(", ") : say("unbekannt")], [say("Läuft seit"), when(data.started)]]),
      h("p.small.muted", {}, say("Aktualisieren geht am Server: ")), h("p.key.small", {}, "./deploy/install.sh")),
    card(say("Code-Plugins"), null, extensions.length ? h("ul.rows", {}, ...extensions.map(x => h("li.row", {}, h("span.grow", {}, x.name[lang], h("small", {}, x.about[lang] || x.id), x.error ? h("small.down", {}, say("lädt nicht: {0}", x.error)) : null), h("small", {}, x.version)))) : h("p.muted", {}, say("Keine installiert.")),
      h("p.small.muted", {}, say("Du installierst sie als Ordner in extensions/ am Server. Jeder Nutzer schaltet sie für sich ein.")))))];
}
function log() {
  const shown = data.log.filter(e => filter === "all" || SIGN_INS.includes(e.kind) === (filter === "in")), days = shown.reduce((m, e) => m.set(day(e.at), [...m.get(day(e.at)) ?? [], e]), new Map());
  return [seg(say("Protokoll"), [["all", say("Alles")], ["in", say("Anmeldungen")], ["changes", say("Änderungen")]], filter, to => { filter = to; render(); }),
    h("section.card.narrow", {}, ...[...days].flatMap(([d, items]) => [h("h3.dayname", {}, d), h("ul.rows.tight", {}, ...items.map(entry))]), shown.length ? null : h("p.muted", {}, say("Noch keine Einträge.")),
      h("p.small.muted", {}, say("Einträge bleiben 90 Tage. IP-Adressen und Geräte zeichnet die App nicht auf.")))];
}

function render() {
  const body = { overview, users, system, log }[page]();
  app.replaceChildren(h("div.rail", {}, h("div.name", {}, logo(), "Monet"), h("nav.tabs", { "aria-label": say("Verwaltung") }, ...PAGES.map(([id, title, d]) => h("button", { "aria-current": id === page ? "page" : null, onclick: () => go(id) }, icon(d), h("span", {}, title))))),
    h("div.page", {}, h("header.top", {}, logo(), h("span.stand", {}, say("Verwaltung")), h("a.more", { href: "/" }, say("Zur App"), icon(I.go))), h("h1", {}, PAGES.find(p => p[0] === page)[1]), ...body.filter(Boolean)));
  app.removeAttribute("aria-busy");
}
export const showAdmin = () => load();
