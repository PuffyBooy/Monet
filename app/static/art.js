import { h } from "./util.js";
/** Strichzeichnungen für Sachwerte: [Höhe des Bodens, Linien] in einem 320 breiten Feld. */
const ART = {
  motor: [157, "M106 120a36 36 0 1 1-72 0 36 36 0 0 1 72 0zM286 120a36 36 0 1 1-72 0 36 36 0 0 1 72 0zM250 120L216 46M216 46l-20-7M216 46l12-5M238 66a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM136 66c14-22 54-22 72-6l-12 17h-54zM136 66c-20-4-44-5-66-12 0 10 10 18 28 21l44 2M140 78l-8 40H70M132 118h54l20-44M148 91h46M145 103h45M178 112c-8 20-40 20-96 20M212 96c10-14 40-20 62-4"],
  bike: [145, "M126 110a34 34 0 1 1-68 0 34 34 0 0 1 68 0zM262 110a34 34 0 1 1-68 0 34 34 0 0 1 68 0zM92 110l32-52h70l34 52M124 58l32 52H92M156 110l40-46M119 48l5 10M110 48h20M194 58l-5-17h15c9 0 9 12 1 12M163 110a7 7 0 1 1-14 0 7 7 0 0 1 14 0z"],
  car: [141, "M88 118a22 22 0 1 1-44 0 22 22 0 0 1 44 0zM272 118a22 22 0 1 1-44 0 22 22 0 0 1 44 0zM88 118h140M44 118H30a8 8 0 0 1-8-8V98c0-9 6-15 15-17l43-8 35-29a22 22 0 0 1 14-5h58a26 26 0 0 1 18 8l28 27 47 8c12 2 20 10 20 21v7a8 8 0 0 1-8 8h-20M104 72l27-21h24v21zM168 51h18a14 14 0 0 1 10 4l18 17h-46zM162 86h12M22 94h14M298 92h-14"],
  watch: [165, "M206 85a46 46 0 1 1-92 0 46 46 0 0 1 92 0zM197 85a37 37 0 1 1-74 0 37 37 0 0 1 74 0zM136 45l5-39h38l5 39M136 125l5 39h38l5-39M160 85V60M160 85l17 10M206 80h7v10h-7M160 52v3M160 115v3M127 85h3M190 85h3"],
  laptop: [137, "M94 28h132a7 7 0 0 1 7 7v88H87V35a7 7 0 0 1 7-7zM98 40h124v72H98zM64 123h192l-9 13H73zM143 123l4 5h26l4-5"],
  phone: [161, "M132 14h56a13 13 0 0 1 13 13v120a13 13 0 0 1-13 13h-56a13 13 0 0 1-13-13V27a13 13 0 0 1 13-13zM151 25h18M146 149h28"],
  house: [143, "M66 142V72M254 142V72M66 142h188M48 84L160 20l112 64M142 142V98h36v44M88 92h32v26H88zM200 92h32v26h-32zM104 92v26M216 92v26"],
  frame: [141, "M90 20h140v120H90zM104 34h112v92H104zM104 110l34-36 26 26 18-16 34 32M190 58a9 9 0 1 1-18 0 9 9 0 0 1 18 0z"],
  box: [159, "M160 26l84 36v60l-84 36-84-36V62zM76 62l84 36 84-36M160 98v60M118 44l84 36v22"],
};
const WORDS = [["bike", /fahrrad|rennrad|mountainbike|e-?bike|bicycle|gravel/i], ["motor", /motor(rad|bike|cycle)|moped|roller|scooter|vespa|yamaha|ktm|ducati|kawasaki|harley|triumph|aprilia|enduro/i], ["phone", /phone|handy|galaxy|pixel/i]];
const BY = { vehicle: "car", watch: "watch", tech: "laptop", property: "house", collectible: "frame", other: "box" };
const choose = a => { const text = `${a.name} ${a.details ?? ""}`, open = ["vehicle", "tech", "other"].includes(a.category); return (open && WORDS.find(([, r]) => r.test(text))?.[0]) || BY[a.category] || "box"; };
/** Zeichnung für ein Sparziel, nur aus seinem Namen erkannt. */
const GOALS = [...WORDS, ["house", /wohnung|haus|eigenheim|küche|apartment|\b(flat|house|home)\b/i], ["car", /\b(auto|car|tesla|bmw|audi|vw)\b/i], ["watch", /\b(uhr|watch|rolex|omega)\b/i], ["laptop", /laptop|macbook|computer|\bpc\b/i]];
export const goalSketch = name => { const [ground, d] = ART[GOALS.find(([, r]) => r.test(name))?.[0] ?? "box"]; return svg(`0 0 320 ${ground}`, d); };

const NS = "http://www.w3.org/2000/svg";
function svg(box, d, mirror) {
  const s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path");
  s.setAttribute("viewBox", box); p.setAttribute("d", d);
  if (mirror) p.setAttribute("transform", `translate(0 ${mirror}) scale(1 -1)`);
  s.append(p); return s;
}
/** Nur die Zeichnung, klein in Listen. */
export const sketch = asset => { const [ground, d] = ART[choose(asset)]; return svg(`0 0 320 ${ground}`, d); };
/** Zeichnung mit Spiegelung im Wasser. */
export function drawing(asset) {
  const [ground, d] = ART[choose(asset)], mirror = svg("0 0 320 64", d, ground);
  mirror.classList.add("mirror");
  return h("div.art", { "aria-hidden": "true" }, svg(`0 0 320 ${ground}`, d), mirror);
}
