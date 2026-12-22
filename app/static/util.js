import { LOCALE, NUMBERS, lang, message, say, store } from "./i18n.js";
export { store };

/** Nach einem Tipp zeigt der Knopf, dass etwas läuft, bis fn fertig ist. So lange zählt ein zweiter Tipp nicht. */
const working = (el, fn) => e => {
  if (el.ariaBusy === "true") return;
  const running = fn(e);
  if (typeof running?.then !== "function") return;
  el.ariaBusy = "true";
  return running.catch(x => toast(x.message)).finally(() => { el.ariaBusy = null; });
};
/** Meldet Fehler und stellt einen Schalter zurück, wenn es nicht geklappt hat. */
export const act = fn => async e => { const box = e?.currentTarget; try { await fn(e); } catch (x) { toast(x.message); if (box?.type === "checkbox") box.checked = !box.checked; } };
export const sleep = ms => new Promise(r => setTimeout(r, ms));

/** h("div.klasse#id", {attribute}, ...kinder). Text wird immer als Text eingefügt, nie als HTML. */
export function h(spec, attrs = {}, ...kids) {
  const [, tag, rest] = spec.match(/^(\w+)(.*)$/), el = document.createElement(tag);
  for (const [, t, v] of rest.matchAll(/([.#])([\w-]+)/g)) t === "." ? el.classList.add(v) : el.id = v;
  for (const [k, v] of Object.entries(attrs)) k.startsWith("on") ? el.addEventListener(k.slice(2), k === "onclick" ? working(el, v) : v) : v === true ? el.setAttribute(k, "") : v != null && v !== false && el.setAttribute(k, v);
  el.append(...kids.filter(k => k != null && k !== false)); return el;
}

export async function api(path, body, method) {
  const isForm = body instanceof FormData;
  let r;
  try {
    r = await fetch("/api" + path, { signal: AbortSignal.timeout(120_000), method: method ?? (body ? "POST" : "GET"), headers: body && !isForm ? { "Content-Type": "application/json" } : {},
      body: body ? (isForm ? body : JSON.stringify(body)) : undefined });
  } catch (e) { throw new Error(e.name === "TimeoutError" ? say("Das dauert zu lange. Bitte versuch es noch einmal.") : say("Der Server ist gerade nicht erreichbar.")); }
  const j = await r.json().catch(() => ({}));
  if (r.ok) return j;
  if (r.status === 401 && !path.startsWith("/login") && !path.startsWith("/setup")) dispatchEvent(new Event("loggedout"));
  throw new Error(typeof j.detail === "string" ? message(j.detail) : say("Das hat nicht geklappt."));
}

// ---------- Passkeys ----------
const dec = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
const enc = b => b && btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const ids = l => (l ?? []).map(c => ({ ...c, id: dec(c.id) }));
async function ask(fn) {
  if (!window.PublicKeyCredential) throw new Error(say("Dieser Browser kann keine Passkeys."));
  try { return await fn(); } catch (e) {
    throw new Error(e.name === "InvalidStateError" ? say("Dieses Gerät hat schon einen Passkey.") : say("Der Passkey wurde nicht bestätigt."));
  }
}
export async function passkeyCreate(o) {
  const c = await ask(() => navigator.credentials.create({ publicKey: { ...o, challenge: dec(o.challenge), user: { ...o.user, id: dec(o.user.id) }, excludeCredentials: ids(o.excludeCredentials) } }));
  return { id: c.id, rawId: enc(c.rawId), type: c.type, response: { clientDataJSON: enc(c.response.clientDataJSON), attestationObject: enc(c.response.attestationObject) } };
}
export async function passkeyGet(o) {
  const c = await ask(() => navigator.credentials.get({ publicKey: { ...o, challenge: dec(o.challenge), allowCredentials: ids(o.allowCredentials) } })), r = c.response;
  return { id: c.id, rawId: enc(c.rawId), type: c.type, response: { clientDataJSON: enc(r.clientDataJSON), authenticatorData: enc(r.authenticatorData), signature: enc(r.signature), userHandle: enc(r.userHandle) } };
}

// ---------- Zahlen ----------
let hidden = store("hidden") === "1";
export const isHidden = () => hidden;
export const setHidden = v => { hidden = v; store("hidden", v ? "1" : "0"); };
export const num = (v, d) => new Intl.NumberFormat(NUMBERS, { minimumFractionDigits: Math.min(d, 2), maximumFractionDigits: d }).format(v);
const sign = (v, d) => { const r = +v.toFixed(d); return r > 0 ? "+" : r < 0 ? "−" : "±"; };
const euro = text => lang === "de" ? text + " €" : "€" + text;
export const money = (v, signed = false) => hidden ? euro("••••") : (signed ? sign(v, 2) : v < 0 ? "−" : "") + euro(num(Math.abs(v), 2));
/** Betrag ohne Cent. */
export const whole = v => money(Math.round(v)).replace(/[.,]00(?=( €)?$)/, "");
export const pct = (v, signed = true, d = 1) => (signed ? sign(v, d) : "") + new Intl.NumberFormat(NUMBERS, { minimumFractionDigits: d, maximumFractionDigits: d }).format(Math.abs(v)) + (lang === "de" ? " %" : "%");
const tz = { timeZone: "Europe/Vienna" };
export const clock = ts => new Date(ts * 1000).toLocaleTimeString(LOCALE, { ...tz, hour: "2-digit", minute: "2-digit" });
export const day = ts => new Date(ts * 1000).toLocaleDateString(LOCALE, { ...tz, day: "2-digit", month: "2-digit", year: "numeric" });

const toastBox = document.getElementById("toast"); let toastTimer, goingTimer;
export function toast(text) {
  const t = toastBox, host = document.querySelector("dialog[open]") ?? document.body;
  host.append(t); t.textContent = text; clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.textContent = ""; t.classList.remove("going"); document.body.append(t); }, 5000);
  t.classList.remove("going"); clearTimeout(goingTimer); goingTimer = setTimeout(() => t.classList.add("going"), 4750);
}
