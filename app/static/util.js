/** h("div.klasse#id", {attribute}, ...kinder). Text wird immer als Text eingefügt, nie als HTML. */
export function h(spec, attrs = {}, ...kids) {
  const [, tag, rest] = spec.match(/^(\w+)(.*)$/), el = document.createElement(tag);
  for (const [, t, v] of rest.matchAll(/([.#])([\w-]+)/g)) t === "." ? el.classList.add(v) : el.id = v;
  for (const [k, v] of Object.entries(attrs)) k.startsWith("on") ? el.addEventListener(k.slice(2), v) : v === true ? el.setAttribute(k, "") : v != null && v !== false && el.setAttribute(k, v);
  el.append(...kids.filter(k => k != null && k !== false)); return el;
}

export async function api(path, body, method) {
  const isForm = body instanceof FormData;
  let r;
  try {
    r = await fetch("/api" + path, { method: method ?? (body ? "POST" : "GET"), headers: body && !isForm ? { "Content-Type": "application/json" } : {},
      body: body ? (isForm ? body : JSON.stringify(body)) : undefined });
  } catch { throw new Error("Der Server ist gerade nicht erreichbar."); }
  const j = await r.json().catch(() => ({}));
  if (r.ok) return j;
  if (r.status === 401 && !path.startsWith("/login") && !path.startsWith("/setup")) dispatchEvent(new Event("loggedout"));
  throw new Error(typeof j.detail === "string" ? j.detail : "Das hat nicht geklappt.");
}

// ---------- Passkeys ----------
const dec = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
const enc = b => b && btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const ids = l => (l ?? []).map(c => ({ ...c, id: dec(c.id) }));
async function ask(fn) {
  if (!window.PublicKeyCredential) throw new Error("Dieser Browser kann keine Passkeys.");
  try { return await fn(); } catch (e) {
    throw new Error(e.name === "InvalidStateError" ? "Dieses Gerät hat schon einen Passkey." : "Der Passkey wurde nicht bestätigt.");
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
/** Merkt sich eine Anzeige-Einstellung auf diesem Gerät. */
export function store(key, value) {
  try { if (value === undefined) return localStorage.getItem(key); localStorage.setItem(key, value); } catch { return null; }
}
let hidden = store("hidden") === "1";
export const isHidden = () => hidden;
export const setHidden = v => { hidden = v; store("hidden", v ? "1" : "0"); };
export const num = (v, d) => new Intl.NumberFormat("de-DE", { minimumFractionDigits: Math.min(d, 2), maximumFractionDigits: d }).format(v);
const sign = (v, d) => { const r = +v.toFixed(d); return r > 0 ? "+" : r < 0 ? "−" : "±"; };
export const money = (v, signed = false) => hidden ? "•••• €" : (signed ? sign(v, 2) : v < 0 ? "−" : "") + num(Math.abs(v), 2) + " €";
export const pct = (v, signed = true, d = 1) => (signed ? sign(v, d) : "") + new Intl.NumberFormat("de-DE", { minimumFractionDigits: d, maximumFractionDigits: d }).format(Math.abs(v)) + " %";
const tz = { timeZone: "Europe/Vienna" };
export const clock = ts => new Date(ts * 1000).toLocaleTimeString("de-AT", { ...tz, hour: "2-digit", minute: "2-digit" });
export const day = ts => new Date(ts * 1000).toLocaleDateString("de-AT", { ...tz, day: "2-digit", month: "2-digit", year: "numeric" });

let toastTimer;
export function toast(text) {
  const t = document.getElementById("toast"), host = document.querySelector("dialog[open]") ?? document.body;
  host.append(t); t.textContent = text; clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.textContent = ""; document.body.append(t); }, 5000);
}
