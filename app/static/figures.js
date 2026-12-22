import { lang } from "./i18n.js";
import { h } from "./util.js";
/**
 * Erfundene Figuren als Profilbild: Farbe, Name und Satz auf Deutsch und Englisch, in der Reihenfolge der Auswahl.
 * Das Bild liegt in portraits/. Zum Entfernen einer Figur reicht es, Bild und Zeile zu löschen.
 */
export const FIGURES = {
  denker: ["#c98f4e", ["Der Denker", "The thinker"], ["Denkt seit 2009 über den Einstieg nach.", "Has been thinking about getting in since 2009."]],
  star: ["#ffd257", ["Der Filmstar", "The film star"], ["Spielt den Milliardär. Privat hat er einen Sparplan.", "Plays the billionaire. In private he has a savings plan."]],
  selfie: ["#ff8fd8", ["Die Influencerin", "The influencer"], ["Hat das Minus gepostet. Mit Filter ist es ein Plus.", "Posted her loss. With a filter it is a gain."]],
  magier: ["#9f8cff", ["Der Hellseher", "The fortune teller"], ["Sieht die Zukunft ganz klar. Immer erst am Tag danach.", "Sees the future clearly. Always one day later."]],
  astro: ["#dfe8f2", ["Die Astronautin", "The astronaut"], ["Wollte den Kurs zum Mond begleiten. Ist allein angekommen.", "Wanted to follow the price to the moon. Arrived alone."]],
  luchador: ["#ff5a4f", ["Der Wrestler", "The wrestler"], ["Nimmt jeden Bären in den Schwitzkasten.", "Puts every bear in a headlock."]],
  disco: ["#ffa23a", ["Der Discokönig", "The disco king"], ["Tanzt bei jedem Kurs. Seitwärts kann er am besten.", "Dances to any market. Sideways is his best move."]],
  oma: ["#8fe06a", ["Die Rock-Oma", "The rock granny"], ["Hält seit 1974 durch. Verkauft wird erst nach der Zugabe.", "Holding on since 1974. No selling before the encore."]],
  diva: ["#c79bff", ["Die Operndiva", "The opera diva"], ["Leidet laut, schon ab minus 1 Prozent.", "Suffers loudly, from minus 1 percent."]],
  punk: ["#ff6b4a", ["Die Punkerin", "The punk"], ["Gegen das System, aber mit Sparplan.", "Against the system, but with a savings plan."]],
  kapitaen: ["#8fb8ff", ["Der Kapitän", "The captain"], ["Bleibt an Bord. Der Papagei schreit seit Montag: Verkaufen!", "Stays on board. The parrot has been shouting since Monday: Sell!"]],
  graefin: ["#f19ac4", ["Die Gräfin", "The countess"], ["Der Mops hat ein eigenes Depot. Er liegt vorne.", "The pug has its own portfolio. It is ahead."]],
  herr: ["#a6d36c", ["Der alte Herr", "The old gentleman"], ["Zündet sich Zigarren nur mit fremden Scheinen an.", "Only lights his cigars with other people’s banknotes."]],
  it: ["#3fd8cc", ["Der IT-Mann", "The IT guy"], ["Hat für sein Depot ein eigenes Skript. Es läuft fast.", "Wrote a script for his portfolio. It almost runs."]],
  prof: ["#f2b83d", ["Die Professorin", "The professor"], ["Hat eine Idee. Schon wieder.", "Has an idea. Yet another one."]],
  ober: ["#d8c9a8", ["Der Ober", "The head waiter"], ["Serviert schlechte Kurse mit Schlagobers.", "Serves bad prices with whipped cream."]],
};
const at = lang === "de" ? 0 : 1;
export const figure = id => { const [color, name, line] = FIGURES[id]; return { color, name: name[at], line: line[at] }; };
export const portrait = (id, alt = "") => h("img.portrait", { src: new URL(`portraits/${id}.webp`, import.meta.url).href, alt, width: 400, height: 500 });
const rgb = color => [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16)), apart = (a, b) => Math.hypot(...rgb(a).map((v, i) => v - rgb(b)[i]));
/** Jeder behält die Farbe seiner Figur. Ist sie einer vergebenen zu ähnlich, bekommt der Spätere die, die sich am besten abhebt. */
export function colors(people) {
  const all = Object.values(FIGURES).map(f => f[0]), used = [], room = c => Math.min(...used.map(u => apart(c, u)));
  for (const p of people) { const own = figure(p.picture).color; used.push(room(own) > 70 ? own : all.reduce((a, b) => room(b) > room(a) ? b : a)); }
  return used;
}
