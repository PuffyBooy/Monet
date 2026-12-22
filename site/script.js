// Safari am iPhone zeigt :active erst, wenn die Seite auf Berührungen hört.
addEventListener("touchstart", () => {}, { passive: true });

// Deutsche Besucher kommen beim ersten Aufruf auf die deutsche Seite. Wer die Sprache selbst wechselt, bleibt dort.
{
  const root = document.documentElement;
  if (root.dataset.home && /^de/i.test(navigator.language) && !document.referrer.startsWith(location.origin)) location.replace("de/" + location.hash);
}

const calm = matchMedia("(prefers-reduced-motion: reduce)"), TAU = Math.PI * 2;
const BRIDGE = new Path2D("M93 300V206A95 95 0 0 1 256 139A95 95 0 0 1 419 206V300H365V206A41 41 0 0 0 283 206V300H229V206A41 41 0 0 0 147 206V300Z");
const probe = document.createElement("canvas").getContext("2d");

/** Staffelei: Leinwand in passender Größe, ein fester Zufall und die Motive, aus denen alle Bilder der Seite bestehen. Farben sind [Farbton, Sättigung, Helligkeit]. */
function easel(canvas, W, H, density, seed) {
  const a = canvas.getContext("2d"), phone = W < 760, unit = phone ? .72 : 1;
  canvas.width = W * density; canvas.height = H * density; a.setTransform(density, 0, 0, density, 0, 0); a.lineCap = "round";
  const r = () => (seed = seed * 16807 % 2147483647) / 2147483647, pick = l => l[Math.floor(r() * l.length)], mix = (p, q, t) => p.map((v, i) => v + (q[i] - v) * t);
  const stroke = (x, y, len, thick, turn, [h, s, l], alpha) => {
    a.globalAlpha = alpha; a.strokeStyle = `hsl(${h} ${s}% ${l}%)`; a.lineWidth = thick;
    const u = Math.cos(turn) * len / 2, v = Math.sin(turn) * len / 2;
    a.beginPath(); a.moveTo(x - u, y - v); a.quadraticCurveTo(x + v * .25, y - u * .06, x + u, y + v); a.stroke();
  };
  const ground = color => { a.globalAlpha = 1; a.fillStyle = color; a.fillRect(0, 0, W, H); };
  const sky = (horizon, top, low) => {
    for (let i = 0; i < W * horizon / 325; i++) {
      const y = r() * (horizon + 20), t = y / horizon, c = mix(top, pick(low), t * t);
      stroke(r() * W, y, (22 + r() * 46) * unit, (4 + r() * 8) * unit, -.16 + r() * .24, [c[0] + r() * 16 - 8, c[1], c[2] + r() * 9 - 4], .5);
    }
  };
  const bank = (horizon, [h, s, l], alpha = .75) => {
    for (let i = 0; i < W / 1.5; i++) {
      const x = r() * W, top = (26 + 22 * Math.sin(x / 83) + 16 * Math.sin(x / 31 + 2)) * unit * (phone ? 1 : 1.4);
      stroke(x, horizon - r() * Math.max(8, top), (14 + r() * 18) * unit, (6 + r() * 6) * unit, -1.57 + r() * .7 - .35, [h + r() * 40, s, l + r() * 12], alpha);
    }
  };
  // Wasser in waagrechten Strichen. reach ist die Tiefe, in der die Farbe des Horizonts verschwunden ist.
  const water = (from, near, deep, reach) => {
    for (let i = 0; i < W * (H - from) / 236; i++) {
      const y = from + r() * (H - from), t = Math.min(1, (y - from) / reach), c = mix(near, pick(deep), Math.min(1, t * 1.5));
      stroke(r() * W, y, (26 + r() * 80) * unit * (.5 + t), (2.5 + r() * 6) * unit * (.6 + t), r() * .06 - .03, [c[0] + r() * 18 - 9, c[1], c[2] + r() * 12 * Math.min(1, c[2] / 14) - 5 * Math.min(1, c[2] / 14)], .5);
    }
  };
  const lily = (x, y, s, bloom) => {
    const w = (24 + r() * 16) * s * unit;
    for (let j = 0; j < 9; j++) stroke(x + r() * 10 - 5, y + (j - 4) * 1.5 * s, w * (1 - Math.abs(j - 4) / 6), 3 * s, 0, [160 + r() * 20, 40, 21 - j + r() * 14], .9);
    if (bloom) for (let j = 0; j < 13; j++) stroke(x + r() * 16 * s - 8 * s, y - 5 * s - r() * 9 * s, 8 * s, 4 * s, -2.4 + r() * 1.7, [pick([330, 342, 316]), 72, 70 + r() * 22], .95);
  };
  const lilies = (x, y, s) => { for (let n = 0; n < 5; n++) lily(x + (n - 2) * 44 * s * unit + r() * 18, y + r() * 22 * s - 11, s, n % 2); };
  // Hängende Zweige. place liefert den Ort von 0 bis 1, reach die Länge.
  const strands = (count, top, place, reach, color, thick = 1) => {
    for (let i = 0; i < count; i++) {
      const side = place(r()) * W, start = top - 10 - r() * 60, end = top + reach(side / W) * (.35 + r() * .65);
      for (let y = start, x = side; y < end; y += 13 * unit) { x += Math.sin(y / 70 + i) * 1.3; stroke(x, y, 20 * unit, (2 + r() * 3.5) * unit * thick, 1.57 + r() * .5 - .25, color(r, (y - start) / (end - start)), .85); }
    }
  };
  const bridge = (left, base, k, dim = 0) => {
    a.save(); a.globalAlpha = 1; a.translate(left, base - 300 * k); a.scale(k, k); a.fillStyle = dim ? "#2b7f86" : "#1fa39b"; a.fill(BRIDGE); a.clip(BRIDGE);
    for (let i = 0; i < 2600; i++) {
      const x = 85 + r() * 342, y = 104 + r() * 200;
      if (!probe.isPointInPath(BRIDGE, x, y)) continue;
      const t = (y - 111) / 189, arch = x < 256 ? 188 : 324, turn = y < 206 ? Math.atan2(y - 206, x - arch) + Math.PI / 2 : Math.PI / 2;
      const inner = Math.hypot(x - arch, y - 206) < 58 && y < 206 || y >= 206 && (x - 93) % 136 > 36;
      stroke(x, y, 14 + r() * 24, 3 + r() * 5, turn + r() * .3 - .15, [174 + r() * 14 - (inner ? -8 : 4), 66 - dim, 78 - dim * .7 - t * 36 - (inner ? 14 : 0) + r() * 12 - 6], .8);
    }
    a.restore();
  };
  // Mond oder Sonne: Schein in Ringen, dann die Scheibe
  const disc = (x, y, size, glow, [h, s, l], rings) => {
    for (let i = 0; i < rings * 46; i++) {
      const far = 1.05 + r() * rings * .55, turn = r() * TAU, t = (far - 1) / (rings * .55);
      stroke(x + Math.cos(turn) * size * far, y + Math.sin(turn) * size * far, (16 + r() * 30) * unit, (4 + r() * 6) * unit, turn + Math.PI / 2, [glow[0] + r() * 14 - 7, glow[1], glow[2] * (1 - t * .55)], .5 * (1 - t));
    }
    a.globalAlpha = 1; a.fillStyle = `hsl(${h} ${s}% ${l}%)`; a.beginPath(); a.arc(x, y, size, 0, TAU); a.fill(); a.save(); a.clip();
    for (let i = 0; i < 160; i++) stroke(x + (r() * 2 - 1) * size, y + (r() * 2 - 1) * size, size * (.3 + r() * .4), size * .12, r() * .8 - .4, [h + r() * 12 - 6, s, l + r() * 14 - 7], .6);
    a.restore();
  };
  // Lichtstraße auf dem Wasser
  const trail = (x, from, length, width, [h, s, l]) => {
    for (let y = from; y < from + length; y += 6 * unit) { const t = (y - from) / length; stroke(x + (r() - .5) * width * (.4 + t), y, width * (.9 - t * .5) * (.5 + r() * .6), (5 - t * 2) * unit, 0, [h + r() * 10 - 5, s, l + r() * 12 - 6], .85 * (1 - t)); }
  };
  return { W, H, phone, unit, r, pick, stroke, ground, sky, bank, water, lily, lilies, strands, bridge, disc, trail };
}

const leaf = r => [164 + r() * 26, 42, 13 + r() * 17];
const DEEP = [[226, 46, 12], [258, 38, 15], [186, 52, 11]];
/** Die Bilder hinter den Abschnitten. top ist der Beginn des Abschnitts, high der Platz über seiner Überschrift. */
const SCENES = {
  pond(e, top) {
    e.ground("#0d1830"); e.water(0, [232, 46, 15], DEEP, 500);
    const edge = e.phone ? .02 : .012;
    for (let y = top + 420, n = 0; y < e.H - 60; y += e.phone ? 330 : 210, n++) e.lilies(n % 2 ? edge * e.W : (1 - edge) * e.W, y, 1.15);
  },
  wisteria(e, top) {
    e.ground("#171233"); e.water(0, [246, 40, 15], [[262, 40, 15], [286, 34, 14], [226, 46, 13]], 400);
    // Glyzinien: an den Seiten lang, über dem Text kurz
    const reach = u => (e.phone ? 46 : 40) + (e.phone ? 60 : 230) * Math.abs(u * 2 - 1) ** 3;
    e.strands(e.W / 16, top - 60, u => u, reach, leaf);
    e.strands(e.W / 7, top - 60, u => u, reach, (r, t) => [262 + r() * 42, 52, 66 - t * 26 + r() * 14 - 7], 1.9);
    for (let i = 0; i < e.W / 9; i++) e.lily(e.r() * e.W, e.H - 6 - e.r() * 34, .8, i % 3 === 0);
  },
  water(e, top) {
    e.ground("#0a1f2c"); e.water(0, [240, 42, 14], [[196, 52, 12], [178, 50, 11], [222, 46, 13]], 300);
    // Schilf an beiden Seiten
    for (let i = 0; i < (e.phone ? 24 : 110); i++) {
      const u = e.r() ** 1.6 * (e.phone ? .06 : .1), x = (i % 2 ? u : 1 - u) * e.W, tall = (120 + e.r() * 260) * e.unit;
      for (let y = 0; y < tall; y += 16) e.stroke(x + Math.sin(y / 120 + i) * y * .06, e.H - y, 22, (5 - y / tall * 3.5) * e.unit, 1.57 + e.r() * .16 - .08, [150 + e.r() * 34, 42, 14 + e.r() * 18], .85);
    }
  },
  moon(e, top, high) {
    const horizon = top + high * .62, x = e.W * (e.phone ? .7 : .76), size = e.phone ? 34 : 54;
    e.ground("#0b1230"); e.sky(horizon, [230, 50, 12], [[222, 48, 27], [250, 36, 26]]);
    for (let i = 0; i < e.W / 26; i++) { const s = 2 + e.r() * 3, y = top - 30 + e.r() * high * .4, sx = e.r() * e.W; for (let j = 0; j < 3; j++) e.stroke(sx + e.r() * 3, y + e.r() * 3, s, s, 0, [48, 60, 82], .75); }
    e.disc(x, top + high * .2, size, [214, 52, 56], [46, 62, 86], 4);
    e.bank(horizon, [196, 36, 8]); e.water(horizon, [216, 48, 28], [[230, 48, 11], [204, 50, 11], [252, 38, 14]], 460);
    e.trail(x, horizon + 8, high * .37, size * 2, [48, 50, 78]);
    for (const [px, py, s] of [[.12, .8, 1], [.36, .72, .8], [.93, .86, 1]]) e.lilies(px * e.W, top + high * py, s);
  },
  sunrise(e, top, high) {
    const horizon = top + high * .6, x = e.W * (e.phone ? .26 : .3), size = e.phone ? 26 : 42, k = high * (e.phone ? .62 : .8) / 512;
    e.ground("#2b4358"); e.sky(horizon, [226, 34, 22], [[382, 62, 60], [340, 40, 54], [208, 34, 48]]);
    e.disc(x, horizon - high * .2, size, [24, 80, 66], [16, 92, 58], 4);
    e.bank(horizon, [204, 26, 28], .5); e.water(horizon, [374, 40, 52], [[232, 40, 19], [204, 46, 17], [262, 32, 20]], 330);
    const left = e.W * (e.phone ? .66 : .72) - 256 * k;
    e.bridge(left, horizon + 14, k, 16);
    for (const leg of [120, 256, 392]) e.trail(left + leg * k, horizon + 20, high * .24, 56 * k, [178, 48, 52]);
    e.trail(x, horizon + 6, high * .36, size * 2, [20, 90, 60]);
    for (const [px, py, s] of [[.08, .84, 1], [.55, .8, .9], [.94, .88, 1.1]]) e.lilies(px * e.W, top + high * py, s);
  },
  deep(e) { e.ground("#0c1a28"); e.water(0, [202, 46, 17], [[214, 48, 10], [190, 50, 9], [244, 38, 12]], 260); },
};

// Gemalt wird, kurz bevor ein Abschnitt ins Bild kommt, und noch einmal, wenn sich die Breite ändert.
const near = new IntersectionObserver(entries => { for (const { target, isIntersecting } of entries) { target.near = isIntersecting; if (isIntersecting) fill(target); } }, { rootMargin: "900px 0px" });
const wide = new ResizeObserver(entries => { for (const { target } of entries) if (target.near) fill(target); });
function fill(scene) {
  const canvas = scene.querySelector("canvas"), W = scene.clientWidth, H = canvas.clientHeight;
  if (!W || scene.painted === W) return;
  scene.painted = W;
  const top = H - scene.clientHeight, high = parseFloat(getComputedStyle(scene).paddingTop);
  SCENES[scene.dataset.scene](easel(canvas, W, H, Math.min(devicePixelRatio || 1, 1.5), 7 + scene.dataset.scene.length), top, high);
}
for (const scene of document.querySelectorAll(".scene")) { near.observe(scene); wide.observe(scene); }

/** Der Anfang: die Brücke aus dem Logo in der Abenddämmerung. Das Bild entsteht einmal, danach bewegt sich nur die Spiegelung. */
for (const hero of document.querySelectorAll(".hero")) {
  const [still, moving] = hero.querySelectorAll("canvas"), b = moving.getContext("2d");
  let W, H, glints = [], frame = 0, last = 0, seen = true, width = 0;

  function paint() {
    W = hero.clientWidth; H = hero.clientHeight;
    const d = Math.min(devicePixelRatio || 1, 2), e = easel(still, W, H, d, 11), { r, pick, phone, unit } = e;
    moving.width = W * d; moving.height = H * d; b.setTransform(d, 0, 0, d, 0, 0); b.lineCap = "round";
    const size = phone ? Math.min(W * 1.02, 430) : Math.min(W * .5, H * .86, 660), k = size / 512, base = phone ? H - 270 : H * .56;
    const left = phone ? (W - size) / 2 : Math.min(W * .74, W / 2 + 330) - size / 2, horizon = base - 26 * k;
    e.ground("#15264a");
    e.sky(horizon, [238, 44, 17], [[268, 46, 46], [196, 46, 46], [196, 46, 46]]);
    e.bank(horizon, [176, 38, 14]);
    e.water(horizon, [192, 48, 38], [[232, 46, 15], [258, 38, 19], [184, 52, 14]], H - horizon);
    e.bridge(left, base, k);
    e.strands(phone ? 26 : 74, 0, u => 1 - u ** 1.5 * (phone ? .3 : .2), u => horizon * .54 * (.5 + u * .5), leaf);
    for (const [px, py, s] of phone ? [[.1, .3, .8], [.86, .42, .9], [.3, .62, 1], [.72, .74, 1]] : [[.5, .2, .55], [.93, .26, .7], [.58, .44, .85], [.88, .52, 1], [.45, .6, 1], [.7, .64, 1.1]]) e.lilies(px * W, base + py * (H - base), s);
    // Was sich bewegt: das Spiegelbild der drei Pfeiler und einzelne Lichter
    glints = [];
    for (const x of [120, 256, 392]) for (let y = 308; y < 470; y += 7) { const t = (y - 308) / 162; for (let j = 0; j < 2; j++) glints.push({ x: left + (x + r() * 16 - 8) * k, y: base + (y - 300 + r() * 5) * k, len: (50 - t * 12) * k, thick: (5.5 - t * 2) * k, color: [174 + r() * 8, 62, 60 - t * 22 + r() * 10], alpha: .8 * (1 - t) ** .8, sway: (2 + t * 11) * k, phase: y / 12 + r() }); }
    for (let i = 0; i < (phone ? 30 : 80); i++) glints.push({ x: r() * W, y: horizon + 14 + r() * (H - horizon) * .75, len: (18 + r() * 44) * unit, thick: (1.5 + r() * 2.5) * unit, color: [pick([178, 200, 266]), 60, 62], alpha: .32, sway: 9, phase: r() * 9, blink: true });
    draw(0);
  }
  function draw(t) {
    b.clearRect(0, 0, W, H);
    for (const g of glints) {
      b.globalAlpha = g.alpha * (g.blink ? .5 + .5 * Math.sin(t * .8 + g.phase * 3) : 1); b.strokeStyle = `hsl(${g.color[0]} ${g.color[1]}% ${g.color[2]}%)`; b.lineWidth = g.thick;
      const x = g.x + Math.sin(t * .9 + g.phase) * g.sway; b.beginPath(); b.moveTo(x - g.len / 2, g.y); b.lineTo(x + g.len / 2, g.y); b.stroke();
    }
  }
  function loop(now) { if (now - last > 40) { last = now; draw(now / 1000); } frame = requestAnimationFrame(loop); }
  function run() { cancelAnimationFrame(frame); if (seen && !calm.matches) frame = requestAnimationFrame(loop); }
  // Am Handy ändert sich beim Scrollen nur die Höhe des Fensters. Neu gemalt wird, wenn die Breite anders ist.
  const sized = new ResizeObserver(() => { if (hero.clientWidth && hero.clientWidth !== width) { width = hero.clientWidth; paint(); } });
  const visible = new IntersectionObserver(([e]) => { seen = e.isIntersecting; run(); });
  sized.observe(hero); visible.observe(hero); calm.addEventListener("change", run);
}

for (const row of document.querySelectorAll(".phones")) {
  const [back, next] = row.parentElement.querySelectorAll(".arrows button");
  const state = () => { back.disabled = row.scrollLeft < 8; next.disabled = row.scrollLeft > row.scrollWidth - row.clientWidth - 8; };
  const move = n => row.scrollBy({ left: n * (row.children[1].offsetLeft - row.children[0].offsetLeft), behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  back.onclick = () => move(-1); next.onclick = () => move(1);
  row.addEventListener("scroll", state, { passive: true }); state();
}

/** Die Bilder der App werden auf Wunsch lebendig: Ein Tipp lädt an derselben Stelle die Vorschau mit erfundenen Daten. */
const DEMO = new URL("demo/", document.currentScript.src);
const phone = matchMedia("(max-width:759px)");
for (const button of document.querySelectorAll("[data-demo]")) {
  const box = button.parentElement, large = !box.closest(".phones");
  button.hidden = false;
  // Die Vorschau ist so breit wie auf dem Bild und wird auf dessen Größe verkleinert.
  const fit = () => { const width = large && !phone.matches ? 1320 : 390; box.style.setProperty("--w", width + "px"); box.style.setProperty("--k", box.clientWidth / width); };
  box.onclick = () => {
    if (box.querySelector("iframe")) return;
    // Von den Handys läuft immer nur eines, das schont den Akku.
    if (!large) for (const old of document.querySelectorAll(".phones iframe")) { old.parentElement.classList.remove("live"); old.previousElementSibling.hidden = false; old.previousElementSibling.ariaBusy = null; old.remove(); }
    const frame = document.createElement("iframe");
    frame.title = button.dataset.title; frame.src = `${DEMO}?lang=${document.documentElement.lang}&page=${button.dataset.demo}`;
    button.ariaBusy = "true"; fit(); new ResizeObserver(fit).observe(box);
    addEventListener("message", function ready(e) {
      if (e.source !== frame.contentWindow || e.origin !== location.origin) return;
      removeEventListener("message", ready); box.classList.add("live"); button.hidden = true; frame.focus({ preventScroll: true });
    });
    box.append(frame);
  };
}
