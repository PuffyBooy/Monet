const TEXT = {
  de: { next: "Nächster Meilenstein", missing: "Es fehlen", reached: "Erreicht", none: "Noch keiner erreicht." },
  en: { next: "Next milestone", missing: "Still missing", reached: "Reached", none: "None reached yet." },
};

export default async function (box, { h, lang, money, ask }) {
  const t = TEXT[lang], { net, next, reached } = await ask("list");
  const row = (name, value) => h("li.row", {}, h("span.grow", {}, name), h("span.end", {}, value));
  const done = Object.entries(reached).sort(([a], [b]) => b - a);
  box.append(h("ul.rows", {}, row(t.next, money(next)), row(t.missing, money(next - net))), h("h2", {}, t.reached),
    done.length ? h("ul.rows", {}, ...done.map(([amount, day]) => row(money(+amount), new Date(day).toLocaleDateString(lang === "de" ? "de-AT" : "en-GB")))) : h("p.muted", {}, t.none));
}
