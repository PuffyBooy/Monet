import { say, lang } from "./i18n.js";
import { act, api, h, num, pct, toast, whole, money } from "./util.js";
import { form } from "./auth.js";
import { card, facts, opening, seg, sheet, tile, more } from "./ui.js";
import { useTheme } from "./theme.js";

const dialog = document.getElementById("dialog");
const KINDS = [["theme", say("Farben")], ["imports", say("CSV-Import")], ["rules", say("Händler")], ["tiles", say("Kacheln")]];
const has = (p, kind) => kind === "theme" ? !!p.theme : p[kind].length > 0;
const kinds = p => KINDS.filter(([k]) => has(p, k)).map(([, name]) => name).join(", ");
let extras = { theme: null, tiles: [] };

export async function loadExtras() { extras = await api("/plugins/extras"); useTheme(extras.theme); return extras; }

const SHOW = { money: v => Math.abs(v) < 100 ? money(v) : whole(v), percent: v => pct(v, false), number: v => num(v, 2), months: v => say("{0} Monate", num(v, 1)) };
/** Kacheln aus Plugins für die Übersicht. */
export const tilesCard = () => extras.tiles.length ? card(null, null, h("div.tiles", {}, ...extras.tiles.map(t => tile(t.title[lang], t.value == null ? "–" : SHOW[t.show](t.value))))) : null;

export const pluginsCard = (card, open) => card("Plugins", h("p.muted", {}, say("Farben, Vorlagen für den Import anderer Depots, Händler und Kacheln für die Übersicht. Jeder Nutzer wählt seine eigenen.")), more(say("Plugins ansehen"), open));

/** Farbprobe: Hintergrund und Akzent in beiden Ansichten. */
function swatch(theme) {
  const box = h("i.swatch", { "aria-hidden": "true" });
  for (const c of [theme.dark.background, theme.dark.accent, theme.light.accent, theme.light.background]) { const s = h("span"); s.style.background = c; box.append(s); }
  return box;
}
const row = (p, ...right) => h("li.row", {}, h("span.grow", {}, p.name[lang], h("small", {}, p.about[lang]), h("small", {}, kinds(p) + " · " + p.author)), p.theme ? swatch(p.theme) : null, h("span.acts", {}, ...right));

/** Eigene Seite eines Code-Plugins. page.js exportiert eine Funktion, die den Bereich füllt. */
async function openPage(x, back) {
  const box = h("section.card"), page = await import(`/api/extensions/${x.id}/page.js?v=${encodeURIComponent(x.version)}`);
  sheet(x.name[lang], null, box, h("button.text", { onclick: back }, say("Zurück")));
  await page.default(box, { h, lang, money, pct, num, ask: (action, data = {}) => api(`/extensions/${x.id}/${action}`, data) });
}

/** ctx: { load(), back() } */
export async function openPlugins(ctx, kind = "all") {
  const got = await opening("Plugins", () => api("/plugins")), again = () => openPlugins(ctx, kind);
  if (!got) return;
  const { code, installed, theme, repo } = got;
  const mine = new Map(installed.map(p => [p.id, p])), directory = h("div"), preview = h("div");
  const changed = async () => { await loadExtras(); await ctx.load(); await again(); };
  const add = async p => { await api("/plugins", p); await changed(); toast(p.imports.length ? say("Hinzugefügt. Die Datei liest du in den Einstellungen unter „Bestand aus Datei“ ein.") : say("Hinzugefügt.")); };
  const button = p => { const old = mine.get(p.id); return old?.version === p.version ? h("span.small.muted", {}, say("Hinzugefügt")) : h("button.text", { onclick: act(() => add(p)) }, old ? say("Neue Version laden") : say("Hinzufügen")); };
  const show = all => directory.replaceChildren(seg(say("Art"), [["all", say("Alle")], ...KINDS], kind, k => { kind = k; show(all); }),
    h("ul.rows", {}, ...all.filter(p => kind === "all" || has(p, kind)).map(p => row(p, button(p)))));
  /** Eigene Plugins zeigen zuerst, was sie mitbringen. */
  const look = p => preview.replaceChildren(h("div.preview", {}, h("b", {}, p.name[lang]), h("p.muted", {}, p.about[lang]),
    facts([[say("Von"), p.author], ["Version", p.version], [say("Enthält"), kinds(p)]]),
    h("p.small.muted", {}, say("Dieses Plugin ist nicht aus dem Verzeichnis und wurde nicht geprüft. Code kann es keinen enthalten, aber falsche Angaben.")),
    h("button.primary", { onclick: act(() => add(p)) }, say("Hinzufügen"))));
  sheet("Plugins", null,
    installed.length ? card(say("Deine Plugins"), null, h("ul.rows", {}, ...installed.map(p => row(p,
      p.theme ? h("button.text", { "aria-pressed": String(theme === p.id), onclick: act(async () => { await api("/plugins/theme", { id: theme === p.id ? null : p.id }, "PUT"); await changed(); }) }, theme === p.id ? say("Ausschalten") : say("Verwenden")) : null,
      h("button.text", { onclick: act(async () => { await api("/plugins/" + p.id, null, "DELETE"); await changed(); }) }, say("Entfernen")))))) : null,
    code.length ? card(say("Vom Betreiber"), null, h("p.muted", {}, say("Diese Plugins enthalten Code, den der Betreiber am Server installiert hat. Schaltest du eines ein, kann es alle deine Daten in Monet lesen.")),
      h("ul.rows", {}, ...code.map(x => h("li.row", {}, h("span.grow", {}, x.name[lang], h("small", {}, x.about[lang]), x.error ? h("small.down", {}, say("Lässt sich nicht laden: {0}", x.error)) : null),
        x.on && x.page ? h("button.text", { onclick: act(() => openPage(x, again)) }, say("Öffnen")) : null,
        x.error ? null : h("label.switch", {}, h("input", { type: "checkbox", role: "switch", "aria-label": x.name[lang], checked: x.on, onchange: act(async () => { await api("/extensions/" + x.id, { on: !x.on }, "PUT"); await changed(); }) })))))) : null,
    card(say("Verzeichnis"), null, h("p.muted", {}, say("Geprüfte Plugins aus dem öffentlichen Verzeichnis auf GitHub.")), directory),
    card(say("Eigenes Plugin"), null, h("p.muted", {}, say("Lade eine Datei oder den Link zu einer Datei auf GitHub. "), h("a", { href: `https://github.com/${repo}/tree/HEAD/plugins`, target: "_blank", rel: "noreferrer" }, say("So baust du selbst eines."))),
      form([h("input", { type: "file", name: "file", accept: ".json", "aria-label": say("Datei"), required: true })], say("Datei öffnen"), async fd => {
        let data; try { data = JSON.parse(await fd.get("file").text()); } catch { throw new Error(say("Das ist keine Plugin-Datei.")); }
        look(await api("/plugins/check", data)); }),
      form([h("label", {}, "Link", h("input", { name: "url", type: "url", placeholder: "https://github.com/…", maxlength: 500, required: true }))], say("Link öffnen"), async fd => look(await api("/plugins/link", { url: fd.get("url") }))),
      preview),
    h("button.text", { onclick: ctx.back }, say("Zurück zu den Einstellungen")));
  try { directory.replaceChildren(h("p.muted", { role: "status" }, say("Wird geladen …"))); show(await api("/plugins/all")); } catch (e) { directory.replaceChildren(h("p.muted", { role: "alert" }, e.message)); }
}
