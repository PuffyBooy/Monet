/** Bewegtes Wasser hinter dem oberen Teil der Seite: weiche Farbtupfer wie bei Monet. An schwachen Börsentagen wird es blasser. */
const canvas = document.getElementById("water"), x = canvas.getContext("2d");
const light = matchMedia("(prefers-color-scheme: light)"), still = matchMedia("(prefers-reduced-motion: reduce)");
const HUES = [[174, 62], [186, 60], [212, 68], [228, 62], [262, 56], [292, 40]];
let palette = HUES;
let dabs = [], calm = 1, last = 0, frame = 0;

function mix() {
  let seed = 7;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647, day = light.matches;
  canvas.width = innerWidth < 900 ? 260 : 720; canvas.height = innerWidth < 900 ? 290 : 310;
  dabs = Array.from({ length: 170 }, () => {
    const y = random(), [hue, sat] = palette[Math.floor(random() * palette.length)];
    return { x: random() * 1.2 - .1, y, w: canvas.width * (.05 + random() * .13) * (.6 + y), h: 3 + random() * 7 * (.5 + y), alpha: day ? .3 + random() * .4 : .16 + random() * .34,
      color: `hsl(${hue + random() * 14 - 7} ${sat}% ${day ? 74 + random() * 18 : 22 + random() * 34}%)`, phase: random() * 6.3, speed: .12 + random() * .3 };
  });
}
function paint(t) {
  const { width: W, height: H } = canvas;
  x.clearRect(0, 0, W, H);
  for (const d of dabs) {
    x.globalAlpha = d.alpha * calm * (.75 + .25 * Math.sin(t * d.speed * 2 + d.phase)); x.fillStyle = d.color;
    x.beginPath(); x.ellipse((d.x + Math.sin(t * d.speed + d.phase) * .035) * W, d.y * H + Math.sin(t * d.speed * 1.7 + d.phase) * 2.5, d.w, d.h, 0, 0, 7); x.fill();
  }
}
function loop(now) {
  // Langsames Wasser braucht keine 60 Bilder pro Sekunde, und außer Sicht gar keine.
  if (now - last > 45 && scrollY < canvas.clientHeight) { last = now; paint(now / 1000); }
  frame = requestAnimationFrame(loop);
}
export function flow() {
  cancelAnimationFrame(frame); mix(); paint(0);
  if (!still.matches) frame = requestAnimationFrame(loop);
}
/** Andere Farbtöne aus einem Plugin, ohne Angabe wieder die üblichen. */
export function hues(list) { palette = list?.map(hue => [hue, 60]) ?? HUES; if (dabs.length) flow(); }
export function mood(change) { const next = change < 0 ? .55 : 1; if (next !== calm) { calm = next; if (still.matches) paint(0); } }
light.addEventListener("change", flow); still.addEventListener("change", flow);
