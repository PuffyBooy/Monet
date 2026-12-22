import { lang, say } from "./i18n.js";
import { api, day, h, money, num } from "./util.js";
import { form } from "./auth.js";
import { I, card, facts, icon, opening, sheet } from "./ui.js";

const dialog = document.getElementById("dialog");
/** Stückzahlen und Kurse mit beliebig vielen Stellen, zum Beispiel 0,1234 oder 1.250,50. */
export function exact(text) {
  let t = text.replace(/[\s€']/g, "");
  if (t.includes(",") && t.includes(".")) t = t.lastIndexOf(",") > t.lastIndexOf(".") ? t.replace(/\./g, "").replace(",", ".") : t.replace(/,/g, "");
  else if (lang === "de" && /^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, "");
  else if (lang === "en" && /^\d{1,3}(,\d{3})+$/.test(t)) t = t.replace(/,/g, "");
  else t = t.replace(",", ".");
  if (!t || !(Number(t) > 0)) throw new Error(say("Bitte eine Zahl über null eingeben.")); return Number(t);
}
const field = (label, attrs, note) => h("label", {}, label, h("input", { autocomplete: "off", ...attrs }), note ? h("small", {}, note) : null);

/** ctx: { load(), follow(jobs) } */
export function newDepot(ctx) {
  sheet(say("Depot ohne Verbindung"), null, h("p.muted", {}, say("Für Depots, die Monet nicht selbst abrufen kann, zum Beispiel DADAT. Du trägst deine Titel einmal ein, die Kurse laufen danach von selbst mit.")),
    h("section.card", {}, form([field(say("Name des Depots"), { name: "name", required: true, maxlength: 60, placeholder: "DADAT" })], say("Weiter"), async fd => {
      const name = fd.get("name"), { id } = await api("/depots", { name }); ctx.load(); await openDepot(id, name, ctx); })));
}

export async function openDepot(id, name, ctx) {
  const d = await opening(name, () => api("/depots/" + id));
  if (!d) return;
  const back = () => openDepot(id, name, ctx);
  sheet(d.name, null, h("section.card", {}, h("p.muted", {}, say("Bestand vom {0}. Die Kurse kommen von selbst, Käufe und Verkäufe trägst du hier nach.", day(d.as_of ?? Date.now() / 1000))),
    d.positions.length ? h("ul.rows", {}, ...d.positions.map(p => h("li", {}, h("button.row", { onclick: () => edit(d, p, ctx, back) }, h("span.grow", {}, p.name, h("small", {}, say("{0} Stück", num(p.qty, 6)))), h("span.end", {}, p.price == null ? h("small", {}, say("Kurs folgt")) : money(p.qty * p.price)), icon(I.go))))) : null,
    h("button.primary", { onclick: () => edit(d, null, ctx, back) }, icon(I.plus), say("Titel hinzufügen"))),
    removal(say("Depot löschen"), async () => { await api("/depots/" + id, null, "DELETE"); dialog.close(); await ctx.load(); }));
}

function edit(depot, p, ctx, back) {
  const found = h("small", { role: "status" }), name = field("Name", { name: "name", maxlength: 80 }); name.hidden = true;
  let asked = "";
  const look = async e => {
    const isin = e.target.value.replace(/\s/g, "").toUpperCase();
    if (isin === asked) return;
    asked = isin; found.textContent = ""; name.hidden = true;
    if (isin.length !== 12) return;
    found.textContent = say("Titel wird gesucht …");
    try {
      const t = await api("/titles/" + encodeURIComponent(isin));
      if (asked !== isin) return;
      found.textContent = t.name ?? say("Dazu finde ich keinen Namen. Trag ihn selbst ein."); name.hidden = !!t.name;
    } catch (x) { if (asked === isin) found.textContent = x.message; }
  };
  const isin = p ? null : h("label", {}, "ISIN", h("input", { name: "isin", required: true, autocomplete: "off", autocapitalize: "characters", spellcheck: "false", maxlength: 20, placeholder: "IE00B4L5Y983", oninput: look }), found);
  sheet(p ? p.name : say("Titel hinzufügen"), null, h("section.card", {}, p ? facts([["ISIN", p.isin]]) : null, form([isin, p ? null : name,
    field(say("Stück"), { name: "qty", inputmode: "decimal", required: true, value: p ? num(p.qty, 8) : null }),
    field(say("Einstandskurs in Euro"), { name: "cost", inputmode: "decimal", value: p?.cost != null ? num(p.cost, 4) : null }, say("Durchschnitt pro Stück. Leer geht auch, dann fehlt nur der Gewinn.")),
    p ? null : field(say("Gekauft am"), { name: "day", type: "date" }, say("Leer geht auch. Dann rechnet der Verlauf so, als hättest du den Titel schon länger."))].filter(Boolean), say("Speichern"), async fd => {
      const id = p?.isin ?? fd.get("isin").replace(/\s/g, "").toUpperCase();
      await api(`/depots/${depot.id}/${encodeURIComponent(id)}`, { qty: exact(fd.get("qty")), cost: fd.get("cost").trim() ? exact(fd.get("cost")) : null, name: fd.get("name") ?? "", day: fd.get("day") || null }, "PUT");
      ctx.follow(["prices"]); await Promise.all([ctx.load(), back()]); })),
    p ? removal(say("Titel entfernen"), async () => { await api(`/depots/${depot.id}/${p.isin}`, null, "DELETE"); await Promise.all([ctx.load(), back()]); }) : null,
    h("button.text", { onclick: back }, say("Zurück")));
}

function removal(label, remove) {
  const b = h("button.text.bad", { onclick: async () => { if (!b.dataset.sure) { b.dataset.sure = "1"; b.textContent = say("Wirklich löschen? Noch einmal tippen"); return; } await remove(); } }, label); return b;
}
