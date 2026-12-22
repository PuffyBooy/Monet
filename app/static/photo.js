import { say } from "./i18n.js";
import { api, h, toast } from "./util.js";
import { drawing, sketch } from "./art.js";

/** Fotos der Sachwerte und Sparziele, meist freigestellt. path sagt, wo ein Foto liegt, ohne ist es ein Sachwert. Der Server schickt sie nur an angemeldete Geräte, hier bleiben sie im Speicher. */
const pictures = new Map(), running = new Map();
let boxes = [];
const path = a => a.path ?? "/assets/" + a.id, key = a => `${path(a)}:${a.photo.at}`;
function picture(a) {
  const k = key(a);
  if (!pictures.has(k)) pictures.set(k, api(path(a) + "/photo").then(r => { pictures.set(k, r.image); return r.image; }).catch(e => { pictures.delete(k); throw e; }));
  return pictures.get(k);
}
/** Bild mit fester Größe, damit nichts springt, bis es da ist. */
export function image(a) {
  const el = h("img", { alt: "", width: a.photo.width, height: a.photo.height, decoding: "sync", draggable: "false" }), src = picture(a);
  if (typeof src === "string") el.src = src; else src.then(s => { el.src = s; }, () => {});
  return el;
}
/** Kleines Bild vor dem Namen, ohne Foto die Zeichnung. */
export const thumb = a => h("span.thumb", { "aria-hidden": "true" }, a.photo ? image(a) : sketch(a));

/** Verkleinert das Foto schon am Gerät. Dabei fällt auch weg, wo und wann es aufgenommen wurde. */
async function shrink(file) {
  let bitmap;
  try { bitmap = await createImageBitmap(file); } catch { throw new Error(say("Dieses Foto lässt sich hier nicht öffnen. Versuch es als JPEG oder PNG.")); }
  const k = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height)), canvas = h("canvas", { width: Math.max(1, Math.round(bitmap.width * k)), height: Math.max(1, Math.round(bitmap.height * k)) }), g = canvas.getContext("2d");
  g.fillStyle = "#fff"; g.fillRect(0, 0, canvas.width, canvas.height); g.drawImage(bitmap, 0, 0, canvas.width, canvas.height); bitmap.close();
  return canvas;
}
/** Lädt ein Foto hoch. whole: ohne Freistellen. */
export async function add(a, file, load, whole) {
  const id = path(a);
  if (!file || running.has(id)) return;
  try {
    const canvas = await shrink(file), form = new FormData();
    form.append("file", await new Promise(r => canvas.toBlob(r, "image/jpeg", .9)), "foto.jpg");
    if (whole) form.append("whole", "true");
    running.set(id, canvas.toDataURL("image/jpeg", .8)); refill(id);
    const photo = await api(id + "/photo", form);
    running.delete(id); refill(id, photo);
  } catch (e) { running.delete(id); refill(id); return toast(e.message); }
  await load().catch(e => toast(e.message));
}
export async function drop(a, load) { await api(path(a) + "/photo", null, "DELETE"); refill(path(a), null); await load(); }

/** Zeichnet alle offenen Bühnen dieses Gegenstands neu, ohne den Rest der Seite anzufassen. */
function refill(id, photo) {
  boxes = boxes.filter(b => b.el.isConnected);
  for (const b of boxes) if (path(b.a) === id) { if (photo !== undefined) b.a.photo = photo; b.fill(!!photo); }
}
/** Zeichnet el mit fill neu, sobald sich am Foto etwas ändert. */
export function keep(a, el, fill) {
  boxes.push({ a, el, fill }); fill();
  if (boxes.length > 40) setTimeout(() => { boxes = boxes.filter(b => b.el.isConnected); });
  return el;
}
export const pickPhoto = (label, chosen) => h("label.text.pickfile", {}, label, h("input.unseen", { type: "file", accept: "image/*", onchange: e => chosen(e.target.files[0]) }));
/** Vorschau, solange der Server am Foto arbeitet, sonst null. */
export const cutting = (a, text = say("Wird freigestellt …")) => running.has(path(a)) ? h("div.cutting", { role: "status" }, h("img", { src: running.get(path(a)), alt: "" }), h("span", {}, text)) : null;
/** Bühne für einen Gegenstand: freigestelltes Foto mit Spiegelung im Wasser, sonst die Strichzeichnung. */
export function stage(a, load) {
  const el = h("div.stage");
  const pick = label => pickPhoto(label, file => add(a, file, load));
  const fill = fresh => {
    const preview = cutting(a);
    el.style.setProperty("--c", a.photo?.color ?? "var(--accent)");
    if (preview) return el.replaceChildren(preview);
    if (!a.photo) return el.replaceChildren(drawing(a), a.can_cut === false ? "" : h("div.photo-acts", {}, pick(say("Foto hinzufügen"))));
    const front = image(a), mirror = h("div.mirror", { "aria-hidden": "true" }, image(a)); front.alt = a.name;
    const cut = h("div.cut" + (fresh ? ".fresh" : ""), {}, front, mirror);
    // Hohe Gegenstände wie eine Uhr sollen nicht größer werden als ein Motorrad.
    cut.style.setProperty("--w", Math.round(Math.min(400, 270 * a.photo.width / a.photo.height)) + "px");
    el.replaceChildren(cut, h("div.photo-acts", {}, pick(say("Foto ändern")), h("button.text", { onclick: () => drop(a, load) }, say("Entfernen"))));
  };
  return keep(a, el, fill);
}
