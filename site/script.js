// Deutsche Besucher kommen beim ersten Aufruf auf die deutsche Seite. Wer die Sprache selbst wechselt, bleibt dort.
{
  const root = document.documentElement;
  if (root.dataset.home && /^de/i.test(navigator.language) && !document.referrer.startsWith(location.origin)) location.replace("de/" + location.hash);
}

/** Der Teich: gemalte Striche, darin die Brücke aus dem Logo. Das Bild entsteht einmal, danach bewegt sich nur die Spiegelung. */
for (const hero of document.querySelectorAll(".hero")) {
  const [still, moving] = hero.querySelectorAll("canvas"), a = still.getContext("2d"), b = moving.getContext("2d");
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const M = new Path2D("M93 300V206A95 95 0 0 1 256 139A95 95 0 0 1 419 206V300H365V206A41 41 0 0 0 283 206V300H229V206A41 41 0 0 0 147 206V300Z");
  const probe = document.createElement("canvas").getContext("2d");
  let W, H, glints = [], frame = 0, last = 0, seen = true, width = 0;

  function paint() {
    let seed = 11;
    const r = () => (seed = seed * 16807 % 2147483647) / 2147483647, pick = l => l[Math.floor(r() * l.length)], mix = (p, q, t) => p.map((v, i) => v + (q[i] - v) * t);
    W = hero.clientWidth; H = hero.clientHeight;
    const d = Math.min(devicePixelRatio || 1, 2), phone = W < 760;
    for (const c of [still, moving]) { c.width = W * d; c.height = H * d; c.getContext("2d").setTransform(d, 0, 0, d, 0, 0); }
    const size = phone ? Math.min(W * 1.02, 430) : Math.min(W * .5, H * .86, 660), k = size / 512, base = phone ? H - 270 : H * .56;
    const left = phone ? (W - size) / 2 : Math.min(W * .74, W / 2 + 330) - size / 2, X = x => left + x * k, Y = y => base + (y - 300) * k;
    const horizon = base - 26 * k, unit = phone ? .72 : 1;
    const stroke = (x, y, len, thick, turn, [h, s, l], alpha, c = a) => {
      c.globalAlpha = alpha; c.strokeStyle = `hsl(${h} ${s}% ${l}%)`; c.lineWidth = thick;
      const u = Math.cos(turn) * len / 2, v = Math.sin(turn) * len / 2;
      c.beginPath(); c.moveTo(x - u, y - v); c.quadraticCurveTo(x + v * .25, y - u * .06, x + u, y + v); c.stroke();
    };
    a.lineCap = b.lineCap = "round";
    a.fillStyle = "#15264a"; a.fillRect(0, 0, W, H);

    // Abendhimmel, oben tief, am Horizont hell
    const many = W * H / 260;
    for (let i = 0; i < many * .8; i++) {
      const y = r() * (horizon + 20), t = y / horizon, x = r() * W;
      const c = mix([238, 44, 17], [r() < .3 ? 268 : 196, 46, 46], t * t);
      stroke(x, y, (22 + r() * 46) * unit, (4 + r() * 8) * unit, -.16 + r() * .24, [c[0] + r() * 16 - 8, c[1], c[2] + r() * 9 - 4], .5);
    }
    // Ufer in der Ferne
    for (let i = 0; i < W / 1.5; i++) {
      const x = r() * W, top = (26 + 22 * Math.sin(x / 83) + 16 * Math.sin(x / 31 + 2)) * unit * (phone ? 1 : 1.4);
      stroke(x, horizon - r() * Math.max(8, top), (14 + r() * 18) * unit, (6 + r() * 6) * unit, -1.57 + r() * .7 - .35, [176 + r() * 40, 38, 14 + r() * 12], .75);
    }
    // Wasser: Spiegelung des Himmels in waagrechten Strichen
    for (let i = 0; i < many * 1.1; i++) {
      const y = horizon + r() * (H - horizon), t = (y - horizon) / (H - horizon), x = r() * W;
      const c = mix([192, 48, 38], pick([[232, 46, 15], [258, 38, 19], [184, 52, 14]]), Math.min(1, t * 1.5));
      stroke(x, y, (26 + r() * 80) * unit * (.5 + t), (2.5 + r() * 6) * unit * (.6 + t), r() * .06 - .03, [c[0] + r() * 18 - 9, c[1], c[2] + r() * 12 - 5], .5);
    }
    // Die Brücke
    a.save(); a.globalAlpha = 1; a.translate(left, base - 300 * k); a.scale(k, k); a.fillStyle = "#1fa39b"; a.fill(M); a.clip(M);
    for (let i = 0; i < 2600; i++) {
      const x = 85 + r() * 342, y = 104 + r() * 200;
      if (!probe.isPointInPath(M, x, y)) continue;
      const t = (y - 111) / 189, arch = x < 256 ? 188 : 324, turn = y < 206 ? Math.atan2(y - 206, x - arch) + Math.PI / 2 : Math.PI / 2;
      const inner = Math.hypot(x - arch, y - 206) < 58 && y < 206 || y >= 206 && (x - 93) % 136 > 36;
      stroke(x, y, 14 + r() * 24, 3 + r() * 5, turn + r() * .3 - .15, [174 + r() * 14 - (inner ? -8 : 4), 66, 78 - t * 36 - (inner ? 14 : 0) + r() * 12 - 6], .8);
    }
    a.restore();
    // Trauerweide am Rand
    for (let i = 0; i < (phone ? 26 : 74); i++) {
      const side = W - Math.pow(r(), 1.5) * W * (phone ? .3 : .2), end = (.12 + r() * .42) * horizon * (.5 + side / W * .5);
      for (let y = -10, x = side; y < end; y += 13 * unit) { x += Math.sin(y / 70 + i) * 1.3; stroke(x, y, 20 * unit, (2 + r() * 3.5) * unit, 1.57 + r() * .5 - .25, [164 + r() * 26, 42, 13 + r() * 17], .85); }
    }
    // Seerosen
    const pads = phone ? [[.1, .3, .8], [.86, .42, .9], [.3, .62, 1], [.72, .74, 1]] : [[.5, .2, .55], [.93, .26, .7], [.58, .44, .85], [.88, .52, 1], [.45, .6, 1], [.7, .64, 1.1]];
    for (const [px, py, s] of pads) for (let n = 0; n < 5; n++) {
      const x = px * W + (n - 2) * 44 * s * unit + r() * 18, y = base + py * (H - base) + r() * 22 * s - 11, w = (24 + r() * 16) * s * unit;
      for (let j = 0; j < 9; j++) stroke(x + r() * 10 - 5, y + (j - 4) * 1.5 * s, w * (1 - Math.abs(j - 4) / 6), 3 * s, 0, [160 + r() * 20, 40, 21 + j * -1 + r() * 14], .9);
      if (n % 2) for (let j = 0; j < 13; j++) stroke(x + r() * 16 * s - 8 * s, y - 5 * s - r() * 9 * s, 8 * s, 4 * s, -2.4 + r() * 1.7, [pick([330, 342, 316]), 72, 70 + r() * 22], .95);
    }
    // Was sich bewegt: das Spiegelbild der drei Pfeiler und einzelne Lichter
    glints = [];
    for (const x of [120, 256, 392]) for (let y = 308; y < 470; y += 7) { const t = (y - 308) / 162; for (let j = 0; j < 2; j++) glints.push({ x: X(x) + (r() * 16 - 8) * k, y: Y(y) + r() * 5 * k, len: (50 - t * 12) * k, thick: (5.5 - t * 2) * k, color: [174 + r() * 8, 62, 60 - t * 22 + r() * 10], alpha: .8 * (1 - t) ** .8, sway: (2 + t * 11) * k, phase: y / 12 + r() }); }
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

for (const button of document.querySelectorAll(".copy")) button.onclick = async () => {
  const before = button.textContent;
  try { await navigator.clipboard.writeText(button.parentElement.querySelector("pre").textContent.trim()); button.textContent = button.dataset.done; }
  catch { getSelection().selectAllChildren(button.parentElement.querySelector("pre")); }
  setTimeout(() => button.textContent = before, 2000);
};
