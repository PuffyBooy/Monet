import { say, message } from "./i18n.js";
import { api, h, day, toast } from "./util.js";
import { form, gate, strong } from "./auth.js";

const ASK = ["client_id", "redirect_uri", "response_type", "code_challenge", "code_challenge_method", "scope", "state", "resource"];
const right = (value, checked, title, text) => h("label.switch.agree", {}, h("input", { type: "radio", name: "write", value, checked }), h("span.grow", {}, title, h("small", {}, text)));

/** Eine andere App schickt den Nutzer hierher und möchte verbunden werden. Er entscheidet, was sie darf. */
export async function consent() {
  const query = new URLSearchParams(location.search), ask = Object.fromEntries(ASK.map(k => [k, query.get(k) ?? ""]));
  let app;
  try { app = await api("/apps/check", ask); } catch (e) { return gate(say("Verbinden geht nicht"), h("p", { role: "alert" }, e.message), h("a.text", { href: "/" }, say("Weiter zur App"))); }
  const no = h("button.text", { onclick: async () => { try { location.assign((await api("/apps/deny", ask)).url); } catch (e) { toast(e.message); } } }, say("Ablehnen"));
  gate(say("{0} verbinden?", app.name),
    h("p", {}, app.local ? say("Ein Programm auf diesem Gerät möchte auf deine Daten in Monet zugreifen.") : say("Die App unter {0} möchte auf deine Daten in Monet zugreifen.", app.host)),
    h("p.muted", {}, say("Sie sieht dein Vermögen, dein Depot, deine Umsätze mit Namen und Verwendungszweck, Budgets, Sparziele und Sachwerte. Was sie abfragt, geht an ihren Anbieter. Erlaube es nur, wenn du die Verbindung gerade selbst gestartet hast.")),
    app.strict ? h("p.muted", {}, say("Du hast die strenge Verschlüsselung gewählt. Solange diese App verbunden ist, kann sie deine Daten auch öffnen, wenn du nicht angemeldet bist.")) : null,
    form([right("", true, say("Nur lesen"), say("Fragen beantworten, nichts ändern")),
      app.write ? right("1", false, say("Lesen und eintragen"), say("Auch Barzahlungen, Kategorien, Budgets, Sparziele und Sachwerte ändern. Kaufen, verkaufen oder überweisen geht nie.")) : null].filter(Boolean),
    say("Erlauben"), async fd => { location.assign((await strong(() => api("/apps/allow", { ...ask, write: fd.get("write") === "1" }))).url); }), no);
}

/** Karte in den Einstellungen. */
export function appsCard({ url, apps }, card, sure, again) {
  const copy = async () => { try { await navigator.clipboard.writeText(url); toast(say("Adresse kopiert.")); } catch (e) { toast(message(e.message)); } };
  return card(say("Claude und andere KI-Apps"),
    h("p.muted", {}, say("Frag Claude nach deinen Finanzen oder lass dir etwas eintragen. Du entscheidest beim Verbinden, ob die App nur lesen oder auch eintragen darf.")),
    h("ol.steps", {}, h("li", {}, say("In Claude "), h("a", { href: "https://claude.ai/customize/connectors", target: "_blank", rel: "noreferrer" }, say("die Connectors öffnen")), say(" und einen eigenen Connector hinzufügen.")),
      h("li", {}, say("Diese Adresse eintragen: "), h("button.text.key", { onclick: copy }, url)),
      h("li", {}, say("Auf Verbinden tippen, hier anmelden und auswählen, was Claude darf."))),
    apps.length ? h("ul.rows", {}, ...apps.map(a => h("li.row", {}, h("span.grow", {}, a.name, h("small", {}, (a.write ? say("liest und trägt ein") : say("liest nur")) + " · " + say("zuletzt am {0}", day(a.seen)))),
      sure(say("Trennen"), say("Wirklich trennen?"), async () => { await api("/apps/" + a.id, null, "DELETE"); again(); })))) : null,
    h("p.small.muted", {}, say("Andere Apps mit MCP verbindest du mit derselben Adresse. Monet muss dafür aus dem Internet erreichbar sein.")));
}
