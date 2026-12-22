import en from "./en.js";

/** Merkt sich eine Anzeige-Einstellung auf diesem Gerät. */
export function store(key, value) {
  try { if (value === undefined) return localStorage.getItem(key); localStorage.setItem(key, value); } catch { return null; }
}
export const LANGS = [["de", "Deutsch"], ["en", "English"]];
const known = l => LANGS.some(([k]) => k === l);
/** Gewählte Sprache dieses Geräts, sonst die des Browsers. Ein Wechsel lädt die Seite neu. */
export const lang = known(store("lang")) ? store("lang") : navigator.language?.toLowerCase().startsWith("de") ? "de" : "en";
export const LOCALE = lang === "de" ? "de-AT" : "en-GB", NUMBERS = lang === "de" ? "de-DE" : "en-GB";
document.documentElement.lang = lang;

const fill = (text, values) => text.replace(/\{(\d)\}/g, (_, i) => values[i]);
/** Übersetzt einen festen Text. {0}, {1} stehen für eingesetzte Werte. */
export const say = (text, ...values) => fill(lang === "en" ? en[text] ?? text : text, values);

const patterns = lang === "en" ? Object.keys(en).filter(k => k.includes("{0}") && /[.:]/.test(k)).map(k => [new RegExp("^" + k.split(/\{\d\}/).map(p => p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("(.+?)") + "$"), en[k]]) : [];
/** Übersetzt eine fertige Meldung vom Server, in der schon Werte stehen. */
export function message(text) {
  if (lang === "de" || !text || en[text]) return say(text ?? "");
  for (const [pattern, english] of patterns) { const found = text.match(pattern); if (found) return fill(english, found.slice(1)); }
  return text;
}
/** Namen, die die App selbst für Umsätze vergibt. Händler bleiben, wie sie sind. */
export const payee = name => name === "Zinsen" || name === "Kartengebühr" ? say(name) : name.startsWith("Dividende ") ? say("Dividende {0}", name.slice(10)) : name;

/** Wechselt die Sprache. Dem Server wird sie nach dem Neuladen gemeldet. */
export function choose(l) { store("lang", l); store("langsync", "1"); location.reload(); }
/** Ein neues Gerät übernimmt die Sprache vom Server. Gibt true zurück, wenn die Seite neu lädt. */
export function adopt(l) {
  if (!known(l) || l === lang || store("lang")) return false;
  store("lang", l);
  if (store("lang") !== l) return false;
  location.reload(); return true;
}
