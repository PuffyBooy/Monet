/** Der gemalte Hintergrund. Jeder Bereich hat ein eigenes Motiv aus denselben Pinselstrichen, beim Wechsel malt sich eines ins andere um.
 *  Ein Tipp schickt eine Welle durch das Bild, beim Scrollen zieht es langsamer mit. An schwachen Börsentagen wird es blasser. */
const canvas = document.getElementById("water"), x = canvas.getContext("2d");
const light = matchMedia("(prefers-color-scheme: light)"), still = matchMedia("(prefers-reduced-motion: reduce)");
const COUNT = 230, MORPH = 1100, RIPPLE = 1700;

/* Farben als [Farbton, Sättigung, Anteil], optional [von, bis] für die Höhe im Bild. turn: Neigung, long und thick: Strich, sway: Schwanken der Neigung, drift: Weg zur Seite, bob: Weg nach oben und unten. */
const SCENES = {
  // Seerosen: ruhiges Wasser
  home: { colors: [[174, 62, 3], [186, 60, 3], [212, 68, 3], [228, 62, 2], [262, 56, 2], [326, 48, 1]], turn: 0, long: 1, thick: 1, sway: .03, drift: .035, bob: .008 },
  // Garten: Halme und Blüten, die sich im Wind wiegen
  daily: { colors: [[148, 46, 4], [168, 50, 3], [104, 36, 3], [338, 58, 2], [44, 72, 1]], turn: 1.35, long: .72, thick: 1.15, sway: .2, drift: .012, bob: .006 },
  // Sonnenaufgang: blauer Morgen, ein Streifen Licht auf dem Wasser
  list: { colors: [[206, 50, 4], [222, 46, 3], [192, 44, 3], [24, 84, 2, .56, .9], [36, 86, 1, .62, .84]], turn: -.05, long: 1.25, thick: .85, sway: .03, drift: .05, bob: .005 },
  // Nebel über der Themse: breite, langsame Schleier
  split: { colors: [[256, 48, 4], [236, 50, 3], [282, 42, 3], [208, 46, 2], [16, 58, 1]], turn: -.32, long: 1.9, thick: 1.7, sway: .05, drift: .07, bob: .012 },
  // Heuhaufen: Stoppelfeld im Abendlicht
  things: { colors: [[30, 66, 4], [18, 58, 3], [44, 62, 2], [268, 34, 3], [200, 34, 1]], turn: .62, long: .85, thick: 1, sway: .07, drift: .02, bob: .006 },
  // Mohnfeld: kurze, lebhafte Tupfer
  friends: { colors: [[352, 68, 3], [10, 72, 2], [322, 52, 2], [152, 38, 3], [216, 46, 2]], turn: .3, long: .8, thick: 1.1, sway: .14, drift: .022, bob: .014 },
};
let tones = null, scene = "home", from = [], to = [], began = -MORPH, calm = 1, last = 0, frame = 0, ripples = [];

const randoms = seed => () => (seed = seed * 16807 % 2147483647) / 2147483647;
function rgb(hue, sat, lum) {
  const a = sat / 100 * Math.min(lum / 100, 1 - lum / 100), f = n => { const k = (n + hue / 30) % 12; return 255 * (lum / 100 - a * Math.max(-1, Math.min(k - 3, 9 - k, 1))); };
  return [f(0), f(8), f(4)];
}
/** Alle Striche eines Motivs. Strich 17 bleibt überall Strich 17, darum können sie beim Wechsel wandern. */
function compose(name) {
  const s = SCENES[name], random = randoms(7 + Object.keys(SCENES).indexOf(name) * 911), day = light.matches;
  const colors = tones ? tones.map(hue => [hue, 60, 1]) : s.colors, all = colors.reduce((sum, c) => sum + c[2], 0);
  return Array.from({ length: COUNT }, () => {
    let pick = random() * all; const [hue, sat, , left = 0, right = 1] = colors.find(c => (pick -= c[2]) < 0) ?? colors[0], size = .55 + random() * .9;
    return { x: left + random() * (right - left), y: random(), long: .1 * s.long * size, thick: .011 * s.thick * (.6 + random() * .9), turn: s.turn + (random() - .5) * .22, sway: s.sway, drift: s.drift, bob: s.bob,
      alpha: day ? .26 + random() * .36 : .2 + random() * .34, color: rgb(hue + random() * 14 - 7 + 360, sat, day ? 75 + random() * 16 : 23 + random() * 25 * (hue > 95 && hue < 200 ? .8 : 1)), phase: random() * 6.3, speed: .14 + random() * .3 };
  });
}
const ease = p => 1 - (1 - p) ** 3;
const blend = (a, b, p) => { const d = {}; for (const k in b) d[k] = k === "color" ? b.color.map((v, i) => a.color[i] + (v - a.color[i]) * p) : a[k] + (b[k] - a[k]) * p; return d; };
/** Stand der Striche mitten im Wechsel. So springt auch dann nichts, wenn man schnell weitertippt. */
const current = now => { const p = still.matches ? 1 : Math.min(1, (now - began) / MORPH); return p >= 1 ? to : to.map((d, i) => blend(from[i], d, ease(p))); };

function paint(now) {
  const { width: W, height: H } = canvas, t = now / 1000, up = scrollY * .12 / innerHeight;
  x.clearRect(0, 0, W, H);
  ripples = ripples.filter(r => now - r.at < RIPPLE);
  for (const d of current(now)) {
    let cx = (d.x + Math.sin(t * d.speed + d.phase) * d.drift) * W, cy = (((d.y - up) % 1 + 1) % 1 * 1.16 - .08 + Math.sin(t * d.speed * 1.7 + d.phase) * d.bob) * H, glow = 0;
    for (const r of ripples) {
      const age = (now - r.at) / RIPPLE, dx = cx - r.x * W, dy = cy - r.y * H, far = Math.hypot(dx, dy) || 1, wave = Math.exp(-(((far - age * H * .75) / (H * .09)) ** 2)) * (1 - age);
      cx += dx / far * wave * W * .06; cy += dy / far * wave * W * .06; glow += wave;
    }
    x.globalAlpha = Math.min(1, d.alpha * calm * (.75 + .25 * Math.sin(t * d.speed * 2 + d.phase)) * (1 + glow));
    x.fillStyle = `rgb(${d.color.map(Math.round)})`;
    x.beginPath(); x.ellipse(cx, cy, d.long * Math.max(W, H * .6), d.thick * H, d.turn + Math.sin(t * d.speed * 1.3 + d.phase) * d.sway, 0, 7); x.fill();
  }
}
const covered = () => innerWidth < 900 && document.querySelector("dialog[open]");
function loop(now) {
  // Langsame Farbe braucht keine 60 Bilder pro Sekunde, nur Wechsel und Wellen. Hinter einem Fenster am Handy ruht sie.
  const lively = now - began < MORPH || ripples.length;
  if (now - last > (lively ? 15 : 45) && !covered()) { last = now; paint(now); }
  frame = requestAnimationFrame(loop);
}
export function flow() {
  cancelAnimationFrame(frame);
  const wide = innerWidth >= 900; canvas.width = wide ? 560 : 220; canvas.height = wide ? 350 : 440;
  to = compose(scene); from = to; began = -MORPH; paint(performance.now());
  if (!still.matches) frame = requestAnimationFrame(loop);
}
/** Motiv des offenen Bereichs. */
export function motif(name) {
  if (name === scene || !SCENES[name]) return;
  const now = performance.now(); from = current(now); scene = name; to = compose(name); began = now;
  if (still.matches) paint(now);
}
/** Andere Farbtöne aus einem Plugin, ohne Angabe wieder die üblichen. */
export function hues(list) { tones = list ?? null; if (to.length) flow(); }
export function mood(change) { const next = change < 0 ? .6 : 1; if (next !== calm) { calm = next; if (still.matches) paint(0); } }
addEventListener("pointerdown", e => { if (!still.matches && !e.target.closest?.("dialog")) ripples = [...ripples.slice(-2), { x: e.clientX / innerWidth, y: e.clientY / innerHeight, at: performance.now() }]; }, { passive: true });
light.addEventListener("change", flow); still.addEventListener("change", flow);
