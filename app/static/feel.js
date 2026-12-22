/** Wie sich die App anfühlt: nachgeben beim Drücken, gleiten statt springen, Fenster zum Wegziehen.
 * Nichts davon hält einen Tipp auf. Wer am Gerät weniger Bewegung eingestellt hat, bekommt sie auch hier nicht. */
const reduced = matchMedia("(prefers-reduced-motion: reduce)"), phone = matchMedia("(max-width: 899px)");
export const still = () => reduced.matches;
const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
export const SOFT = "cubic-bezier(.22,.8,.24,1)";
/** Federt kurz über das Ziel hinaus. Ältere Browser bekommen aus app.css eine einfache Kurve. */
const spring = () => css("--spring") || SOFT;

// ---------- Drücken ----------
const HELD = 160;
let held = null, since = 0;
function press(e) {
  if (e.button || !e.isPrimary) return;
  let_go();
  const el = e.target.closest?.("button,a,.switch,.pickfile");
  if (!el || el.disabled) return;
  const box = el.getBoundingClientRect();
  el.style.setProperty("--x", e.clientX - box.left + "px"); el.style.setProperty("--y", e.clientY - box.top + "px");
  held = el; since = performance.now(); el.classList.add("pressed");
}
/** Auch ein sehr kurzer Tipp bleibt so lange sichtbar, dass man ihn sieht. */
function let_go() {
  const el = held; held = null;
  if (el) setTimeout(() => { if (held !== el) el.classList.remove("pressed"); }, Math.max(0, HELD - (performance.now() - since)));
}
addEventListener("pointerdown", press, { capture: true, passive: true });
for (const end of ["pointerup", "pointercancel"]) addEventListener(end, let_go, { capture: true, passive: true });

// ---------- Auswahl, die mitgleitet ----------
const GLIDE = 460, places = new Map();
/** Legt eine Fläche hinter die gewählte Schaltfläche. Sie gleitet auch dann weiter, wenn die Seite dabei neu gezeichnet wird.
 * Gibt eine Funktion zurück, die nach einer neuen Wahl aufzurufen ist. */
export function glide(group, name, chosen) {
  const pill = document.createElement("i"); pill.className = "pill"; pill.setAttribute("aria-hidden", "true"); group.prepend(pill);
  const place = () => {
    const b = chosen();
    if (!group.isConnected) return;
    pill.hidden = !b?.offsetWidth;
    if (pill.hidden) return;
    const key = (group.closest("dialog") ? "dialog " : "") + name, to = [b.offsetLeft, b.offsetTop, b.offsetWidth, b.offsetHeight], old = places.get(key), now = performance.now();
    const moved = old && String(old.to) !== String(to), state = !old ? { to, at: -GLIDE } : moved ? { from: old.to, to, at: now } : old;
    places.set(key, state);
    const frame = ([x, y, w, h]) => ({ transform: `translate(${x}px,${y}px)`, width: w + "px", height: h + "px" });
    Object.assign(pill.style, frame(to));
    pill.getAnimations().forEach(a => a.cancel());
    if (state.from && now - state.at < GLIDE && !still()) pill.animate([frame(state.from), frame(to)], { duration: GLIDE, easing: spring() }).currentTime = now - state.at;
    // Eine Auswahl, die breiter als der Schirm ist, bleibt beim gewählten Eintrag.
    if (group.scrollWidth > group.clientWidth) {
      const left = b.offsetLeft - (group.clientWidth - b.offsetWidth) / 2;
      if (group.scrollLeft === 0 && state.scroll) group.scrollLeft = state.scroll;
      group.scrollTo({ left, behavior: old && !still() ? "smooth" : "instant" });
    }
  };
  group.addEventListener("scroll", () => { const s = places.get((group.closest("dialog") ? "dialog " : "") + name); if (s) s.scroll = group.scrollLeft; }, { passive: true });
  new ResizeObserver(place).observe(group);
  return place;
}

// ---------- Ankommen ----------
/** Lässt die sichtbaren Teile nacheinander einlaufen. side: -1 von links, 1 von rechts, 0 von unten. */
export function arrive(parts, side = 0) {
  if (still()) return;
  let n = 0;
  for (const el of parts) {
    const top = el.getBoundingClientRect().top;
    if (top > innerHeight) continue;
    el.animate([{ opacity: 0, translate: side ? `${side * 22}px 0` : "0 12px" }, { opacity: 1, translate: "0 0" }], { duration: 420, delay: Math.min(n++, 7) * 28, easing: SOFT, fill: "backwards" });
  }
}
/** Die Abschnitte einer Seite. Spalten zählen nicht als Ganzes, sondern mit ihren Karten. */
export const parts = page => [...page.children].filter(e => !e.matches(".top")).flatMap(e => e.matches(".columns") ? [...e.children].flatMap(c => c.matches(".main,.side") ? [...c.children] : [c]) : [e]);

// ---------- Fenster ----------
const dialog = document.getElementById("dialog");
const title = s => s?.querySelector("h1")?.textContent;
let was = null, open = false;
/** Neuer Inhalt in einem offenen Fenster kommt sanft. Wird nur derselbe Inhalt erneuert, bleibt es ruhig. */
new MutationObserver(() => {
  const now = dialog.firstElementChild;
  if (open && dialog.open && now && was && now !== was.sheet && (was.waiting || was.title !== title(now))) arrive([...now.children].filter(e => !e.matches(".bar")));
  was = now && { sheet: now, title: title(now), waiting: !!now.querySelector(".wait") }; open = dialog.open;
}).observe(dialog, { childList: true });
dialog.addEventListener("close", () => { open = false; dialog.classList.remove("grown"); });

/** Am Handy lässt sich ein Fenster nach unten wegziehen, wenn es ganz oben steht. */
const OWN = "input,select,textarea,.chart,.ring,.scroll,.figures,.sea,.seg";
const typed = () => [...dialog.querySelectorAll("form input,form textarea")].some(f => !["checkbox", "radio", "hidden"].includes(f.type) && f.value !== f.defaultValue);
let pull = null;
dialog.addEventListener("touchstart", e => {
  pull = null;
  if (e.touches.length === 1 && phone.matches && dialog.scrollTop <= 0 && !e.target.closest(OWN)) pull = { x: e.touches[0].clientX, y: e.touches[0].clientY, by: 0, t: e.timeStamp, speed: 0, on: false };
}, { passive: true });
dialog.addEventListener("touchmove", e => {
  if (!pull) return;
  const y = e.touches[0].clientY - pull.y, x = e.touches[0].clientX - pull.x;
  if (!pull.on) {
    if (Math.abs(x) < 6 && Math.abs(y) < 6) return;
    if (y <= 0 || Math.abs(x) > y || dialog.scrollTop > 0) { pull = null; return; }
    // Angefangene Eingaben gehen nicht durch ein Wischen verloren.
    pull.on = true; pull.firm = typed(); dialog.classList.add("pulled");
  }
  if (e.cancelable) e.preventDefault();
  const by = Math.max(0, pull.firm ? 60 * (1 - Math.exp(-y / 160)) : y), dt = e.timeStamp - pull.t;
  if (dt > 0) pull.speed = .6 * (by - pull.by) / dt + .4 * pull.speed;
  pull.by = by; pull.t = e.timeStamp; dialog.style.translate = `0 ${by}px`;
}, { passive: false });
function drop(e) {
  if (!pull?.on) { pull = null; return; }
  const { by, speed, firm, t } = pull; pull = null;
  const away = e.type === "touchend" && !firm && (by > dialog.clientHeight * .28 || speed > .5 && by > 24 && e.timeStamp - t < 80);
  dialog.getBoundingClientRect(); dialog.classList.remove("pulled"); dialog.style.translate = "";
  if (away) dialog.close();
}
dialog.addEventListener("touchend", drop); dialog.addEventListener("touchcancel", drop);

/** Das Fenster wächst aus der angetippten Zeile heraus. */
export function grow(r) {
  if (still()) return;
  const b = dialog.getBoundingClientRect(), px = v => Math.max(0, v).toFixed(0) + "px";
  dialog.animate([{ clipPath: `inset(${px(r.top - b.top)} ${px(b.right - r.right)} ${px(b.bottom - r.bottom)} ${px(r.left - b.left)} round 24px)`, opacity: .3 }, { clipPath: "inset(0 0 0 0 round 0)", opacity: 1 }], { duration: 480, easing: SOFT });
}

/** Ruft step(0 bis 1) für jedes Bild auf, am Ende sicher einmal mit 1. Endet, sobald el nicht mehr zu sehen ist. */
export function tween(el, ms, step) {
  if (still()) { step(1); return () => {}; }
  let run = true; const t0 = performance.now();
  const frame = t => { if (!run) return; const k = el.isConnected ? Math.min(1, Math.max(0, (t - t0) / ms)) : 1; step(1 - (1 - k) ** 4); if (k < 1) requestAnimationFrame(frame); else run = false; };
  requestAnimationFrame(frame);
  return () => { if (run) { run = false; step(1); } };
}
