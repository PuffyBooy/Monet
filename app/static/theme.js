/** Farben aus einem Plugin. Ohne Plugin gelten die aus app.css. */
import { store } from "./util.js";
import { hues } from "./water.js";

const root = document.documentElement.style, light = matchMedia("(prefers-color-scheme: light)"), metas = [...document.querySelectorAll("meta[name=theme-color]")];
const usual = metas.map(m => m.content);
let theme = null;

const bright = c => [1, 3, 5].reduce((s, i, k) => s + parseInt(c.slice(i, i + 2), 16) * [.299, .587, .114][k], 0) > 140;
function paint() {
  const now = theme?.[light.matches ? "light" : "dark"];
  for (const [name, value] of [["--bg", now?.background], ["--accent", now?.accent], ["--on", now && (bright(now.accent) ? "#0b1413" : "#fff")]]) value ? root.setProperty(name, value) : root.removeProperty(name);
  metas.forEach((m, i) => { m.content = theme ? theme[i ? "light" : "dark"].background : usual[i]; });
}
/** Merkt sich die Farben auf diesem Gerät, damit sie beim nächsten Öffnen sofort da sind. */
export function useTheme(next) {
  const text = next ? JSON.stringify(next) : "";
  if (text === (store("theme") ?? "")) return;
  store("theme", text); theme = next; paint(); hues(next?.water);
}
light.addEventListener("change", paint);
try { theme = JSON.parse(store("theme") || "null"); paint(); hues(theme?.water); } catch { store("theme", ""); }
