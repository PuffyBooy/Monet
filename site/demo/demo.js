/**
 * Vorschau der App ohne Server: Die Oberfläche ist die echte aus app/static, die Antworten sind aufgenommen (tools/demo.py).
 * Beim Start der Website kommt app/static nach demo/app/, und aus dessen index.html wird demo/index.html mit diesem Skript.
 * Aufruf: demo/?lang=de&page=daily
 */
const query = new URLSearchParams(location.search), lang = query.get("lang") === "de" ? "de" : "en";
const { now, answers } = (await import(`./data-${lang}.js`)).default;
const TEXT = {
  de: { fixed: "In der Vorschau lässt sich das nicht ändern.", missing: "Das zeigt die Vorschau nicht." },
  en: { fixed: "You cannot change this in the preview.", missing: "The preview does not show this." },
}[lang];

// Die Vorschau spielt immer an dem Tag, an dem die Daten aufgenommen wurden. Die Uhr läuft von dort weiter.
const Real = Date, late = Real.now() - now;
globalThis.Date = class extends Real {
  constructor(...args) { args.length ? super(...args) : super(Real.now() - late); }
  static now() { return Real.now() - late; }
};

// Nichts wird auf dem Gerät gespeichert. Ein Wechsel der Sprache geht über die Adresse.
const kept = new Map([["lang", lang]]);
Object.defineProperty(globalThis, "localStorage", { value: {
  getItem: key => kept.get(key) ?? null,
  setItem(key, value) { kept.set(key, String(value)); if (key === "lang") { query.set("lang", value); history.replaceState(null, "", "?" + query); } },
  removeItem: key => kept.delete(key),
} });

const reply = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const known = new Set(Object.keys(answers).map(path => path.split(/[/?]/)[1]));
function answer(path, method, body) {
  if (method === "GET") {
    if (path in answers) return reply(answers[path]);
    // Kennt die Aufnahme einen Bereich noch gar nicht, bleibt er leer. Sonst fehlt nur dieser eine Tag oder Titel.
    return known.has(path.split(/[/?]/)[1]) ? reply({ detail: TEXT.missing }, 404) : reply({});
  }
  if (path === "/refresh") return reply({ running: [] });
  if (path === "/language") return reply({ ok: true });
  // Die Sparrate darf man verschieben, die Prognose rechnet die Oberfläche selbst.
  const goal = method === "PUT" && path.startsWith("/goals/") && answers["/goals"].goals.find(g => g.id === +path.slice(7));
  if (goal) { Object.assign(goal, JSON.parse(body)); return reply({ ok: true }); }
  return reply({ detail: TEXT.fixed }, 400);
}
globalThis.fetch = async (url, { method = "GET", body } = {}) => answer(String(url).replace(/^\/api/, ""), method, body);

await import("./app/app.js");
const { toast } = await import("./app/util.js");
// Links führen in der echten App zu Seiten, die es hier nicht gibt.
addEventListener("click", e => { if (e.target.closest?.("a[href]")) { e.preventDefault(); toast(TEXT.missing); } }, true);

/** Öffnet den gewünschten Bereich, sobald die App steht, und sagt der Website Bescheid. */
const PAGES = ["home", "daily", "list", "split", "things", "friends"], page = query.get("page") ?? "home";
const OPEN = { recap: ".dayopen", goal: ".goals button" };
for (let tries = 0; tries < 200 && !document.querySelector(".tabs button"); tries++) await new Promise(done => setTimeout(done, 50));
if (page in OPEN) {
  document.querySelector(OPEN[page])?.click();
  // Niemand hat hier die Tastatur benutzt, darum soll auch kein Knopf umrandet sein.
  for (let tries = 0; tries < 40 && !document.querySelector("dialog[open]"); tries++) await new Promise(done => setTimeout(done, 50));
  document.activeElement?.blur();
} else if (page !== "home") document.querySelectorAll(".tabs button")[PAGES.indexOf(page)]?.click();
parent.postMessage("demo", location.origin);
