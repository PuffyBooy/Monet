import { lang } from "./i18n.js";
import { h } from "./util.js";
/** Erfundene Figuren als Profilbild: Name und Satz auf Deutsch und Englisch, dazu ihre Farbe. Die Bilder liegen in portraits/. */
export const FIGURES = {
  herr: ["#a6d36c", ["Der alte Herr", "The old gentleman"], ["Kennt noch den Schilling und hat ihn vermutlich auch noch.", "Remembers the schilling and probably still has it."]],
  it: ["#3fd8cc", ["Der IT-Mann", "The IT guy"], ["Hat für sein Depot ein eigenes Skript. Es läuft fast.", "Wrote a script for his portfolio. It almost runs."]],
  graefin: ["#f19ac4", ["Die Gräfin", "The countess"], ["Verkauft nie. Das macht man nicht.", "Never sells. One does not do that."]],
  kapitaen: ["#8fb8ff", ["Der Kapitän", "The captain"], ["Bleibt an Bord, auch bei minus 20 Prozent.", "Stays on board, even at minus 20 percent."]],
  punk: ["#ff6b4a", ["Die Punkerin", "The punk"], ["Gegen das System, aber mit Sparplan.", "Against the system, but with a savings plan."]],
  prof: ["#f2b83d", ["Die Professorin", "The professor"], ["Hat das Kleingedruckte gelesen. Zweimal.", "Has read the small print. Twice."]],
  ober: ["#d8c9a8", ["Der Ober", "The head waiter"], ["Bringt schlechte Kurse mit Haltung.", "Serves bad prices with dignity."]],
  diva: ["#c79bff", ["Die Operndiva", "The opera diva"], ["Leidet laut, schon ab minus 1 Prozent.", "Suffers loudly, from minus 1 percent."]],
};
const at = lang === "de" ? 0 : 1;
export const figure = id => { const [color, name, line] = FIGURES[id] ?? FIGURES.it; return { color, name: name[at], line: line[at] }; };
export const portrait = (id, alt = "") => h("img.portrait", { src: `/portraits/${id in FIGURES ? id : "it"}.webp`, alt, width: 400, height: 500 });
/** Jeder behält die Farbe seiner Figur. Kommt sie zweimal vor, bekommt der Zweite eine freie. */
export function colors(people) {
  const all = Object.values(FIGURES).map(f => f[0]), used = new Set();
  return people.map(p => { const own = figure(p.picture).color, color = used.has(own) ? all.find(c => !used.has(c) && !people.some(o => figure(o.picture).color === c)) ?? own : own; used.add(color); return color; });
}
