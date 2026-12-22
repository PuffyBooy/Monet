import { lang } from "./i18n.js";
/** Sprüche und Zitate für Tages- und Wochenrückblick, jeweils [Deutsch, Englisch]. {0} ist der Betrag. */
const JOKES = {
  up: [["{0} fürs Nichtstun. So sollte Arbeit immer sein.", "{0} for doing nothing. If only work were always like this."],
    ["{0} mehr. Dein Geld war heute fleißiger als die meisten von uns.", "{0} more. Your money worked harder today than most of us."],
    ["{0} im Plus. Bitte nicht gleich kündigen.", "{0} up. Please do not quit your job just yet."],
    ["Plus {0}. Genie oder Glück? Heute ist das egal.", "Up {0}. Genius or luck? Today it does not matter."],
    ["{0} dazu. Die nächste Runde geht aufs Depot.", "Another {0}. The next round is on the portfolio."],
    ["{0} mehr. Erzähl es heute, morgen klingt es vielleicht schon anders.", "{0} more. Tell people today, tomorrow it may sound different."]],
  down: [["{0} weniger. An der Börse heißt das Schwankung, im Wirtshaus Zeche.", "{0} less. On the stock market it is called volatility, in a pub it is called the bill."],
    ["{0} sind heute spazieren gegangen. Ob sie heimfinden, haben sie nicht gesagt.", "{0} went for a walk today. It did not say when it would be back."],
    ["Minus {0}. Ein guter Tag, um die App wieder zuzumachen.", "Down {0}. A good day to close the app again."],
    ["{0} weniger. Das Wetter ist schuld, wie immer.", "{0} less. Blame the weather, as always."],
    ["Minus {0}. Dein Depot übt noch.", "Down {0}. Your portfolio is still practising."],
    ["{0} weniger. Regen gehört dazu, sonst wächst nichts.", "{0} less. Rain is part of it, or nothing grows."]],
  flat: [["Dein Depot hat heute Zeitung gelesen.", "Your portfolio read the newspaper today."],
    ["Heute ist fast nichts passiert. Das kommt öfter vor, als die Nachrichten vermuten lassen.", "Almost nothing happened today. That is more common than the news suggests."],
    ["Kaum Bewegung. Auch Geld braucht einmal einen Ruhetag.", "Hardly any movement. Money needs a day off too."],
    ["So ruhig war es heute, dass man die Seerosen wachsen hörte.", "It was so quiet today that you could hear the water lilies grow."],
    ["Nichts los. Genau dafür hat man ein langweiliges Depot.", "Nothing going on. That is what a boring portfolio is for."]],
  rough: [["Ein schwerer Tag. Solche Tage gehören dazu, auch wenn sie keiner mag.", "A rough day. Days like this are part of it, even if nobody likes them."]],
};
/** Dasselbe für eine ganze Woche. */
const WEEKS = {
  up: [["{0} in einer Woche, und du musstest zu keiner einzigen Besprechung.", "{0} in a week, and you did not have to sit through a single meeting."],
    ["Plus {0}. Dein Geld hat sich das Wochenende verdient.", "Up {0}. Your money has earned its weekend."],
    ["{0} dazu. Der Montag darf kommen.", "Another {0}. Monday may come."],
    ["Plus {0}. Am Stammtisch bitte nur die Hälfte erzählen.", "Up {0}. At the pub, please admit to only half of it."]],
  down: [["{0} weniger. Das Beste an dieser Woche: Sie ist vorbei.", "{0} less. The best thing about this week: it is over."],
    ["Minus {0}. Diese Woche hätte ruhig kürzer sein dürfen.", "Down {0}. This week could well have been shorter."],
    ["{0} weniger. Dein Depot nennt es Anlauf nehmen.", "{0} less. Your portfolio calls it taking a run-up."],
    ["Minus {0}. Die Pappeln wachsen trotzdem weiter.", "Down {0}. The poplars keep growing anyway."]],
  flat: [["Eine Woche lang viele Nachrichten und wenig Bewegung.", "A whole week of news and hardly any movement."],
    ["Hin und her, und am Ende wieder dort, wo es losging.", "Back and forth, and in the end right back where it started."],
    ["Die Woche in einem Wort: Ruhe.", "The week in one word: quiet."]],
  rough: [["Eine schwere Woche. Auch solche gehen vorbei.", "A rough week. Even those pass."]],
};
/** Nur Zitate, die an der Quelle nachgesehen wurden. original fehlt, wenn es schon die englische Fassung ist. */
const BUFFETT = year => ["Warren Buffett", [`Aktionärsbrief Berkshire Hathaway, ${year}`, `Letter to Berkshire Hathaway shareholders, ${year}`]];
const FRANKLIN = ["Benjamin Franklin", ["Der Weg zum Reichtum, 1758", "The Way to Wealth, 1758"]];
const QUOTES = [
  [["Oktober. Einer der besonders gefährlichen Monate, um mit Aktien zu spekulieren. Die anderen sind Juli, Januar, September, April, November, Mai, März, Juni, Dezember, August und Februar.", "October. This is one of the peculiarly dangerous months to speculate in stocks in. The others are July, January, September, April, November, May, March, June, December, August, and February."], "Mark Twain", ["Pudd’nhead Wilson, 1894, Kapitel 13", "Pudd’nhead Wilson, 1894, chapter 13"]],
  [["Wer nackt geschwommen ist, sieht man erst, wenn die Ebbe kommt.", "You only find out who is swimming naked when the tide goes out."], ...BUFFETT(2001)],
  [["Ein Mann, der von allem den Preis kennt und von nichts den Wert.", "A man who knows the price of everything and the value of nothing."], "Oscar Wilde", ["Lady Windermeres Fächer, 1892, über Zyniker", "Lady Windermere’s Fan, 1892, on cynics"]],
  [["Anleger sollten daran denken, dass Aufregung und Kosten ihre Feinde sind.", "Investors should remember that excitement and expenses are their enemies."], ...BUFFETT(2004)],
  [["Nicht wer zu wenig hat, sondern wer mehr begehrt, ist arm.", "It is not the one who has too little who is poor, but the one who wants more."], "Seneca", ["Briefe an Lucilius, 2. Brief", "Letters to Lucilius, letter 2"], "Non qui parum habet, sed qui plus cupit, pauper est."],
  [["Preis ist, was du zahlst. Wert ist, was du bekommst.", "Price is what you pay; value is what you get."], "Benjamin Graham", ["zitiert von Warren Buffett im Aktionärsbrief 2008", "quoted by Warren Buffett in his 2008 letter"]],
  [["Ein kleines Leck versenkt ein großes Schiff.", "A small leak will sink a great ship."], ...FRANKLIN],
  [["Zweimal im Leben sollte man nicht spekulieren: wenn man es sich nicht leisten kann und wenn man es kann.", "There are two times in a man’s life when he should not speculate: when he can’t afford it, and when he can."], "Mark Twain", ["Following the Equator, 1897", "Following the Equator, 1897"]],
  [["Der Optimismus ist der Feind des vernünftigen Käufers.", "It’s optimism that is the enemy of the rational buyer."], ...BUFFETT(1990)],
  [["Weltklugheit lehrt, dass es für den Ruf besser ist, konventionell zu scheitern, als unkonventionell Erfolg zu haben.", "Worldly wisdom teaches that it is better for reputation to fail conventionally than to succeed unconventionally."], "John Maynard Keynes", ["Allgemeine Theorie, 1936, Kapitel 12", "The General Theory, 1936, chapter 12"]],
  [["Jahreseinkommen zwanzig Pfund, Ausgaben neunzehn Pfund, neunzehn Shilling und sechs Pence, Ergebnis: Glück.", "Annual income twenty pounds, annual expenditure nineteen nineteen and six, result happiness."], "Charles Dickens", ["David Copperfield, 1850, Kapitel 12", "David Copperfield, 1850, chapter 12"]],
  [["Hüte dich vor Geeks, die Formeln bringen.", "Beware of geeks bearing formulas."], ...BUFFETT(2008)],
  [["Willst du den Wert des Geldes kennen, dann versuch, dir welches zu leihen.", "If you would know the value of money, go and try to borrow some."], ...FRANKLIN],
  [["Trägheit, die an Faulheit grenzt, bleibt der Grundpfeiler unseres Anlagestils.", "Lethargy bordering on sloth remains the cornerstone of our investment style."], ...BUFFETT(1990)],
  [["Nur wenige von uns vertragen Wohlstand. Den der anderen, meine ich.", "Few of us can stand prosperity. Another man’s, I mean."], "Mark Twain", ["Following the Equator, 1897", "Following the Equator, 1897"]],
  [["Willst du reich werden, dann denk ans Sparen, nicht nur ans Verdienen.", "If you would be wealthy, think of saving, as well as of getting."], ...FRANKLIN],
  [["Der häufigste Grund für niedrige Preise ist Pessimismus.", "The most common cause of low prices is pessimism."], ...BUFFETT(1990)],
];
const at = lang === "de" ? 0 : 1, number = day => Math.round(Date.parse(day) / 86_400_000);
/** Stimmung eines Tages: up, down oder flat. */
export const moodOf = (pct, edge = .15) => (pct ?? 0) > edge ? "up" : (pct ?? 0) < -edge ? "down" : "flat";
/** Stimmung einer Woche. Über mehrere Tage zählt erst ein größerer Ausschlag. */
export const weekMood = pct => moodOf(pct, .3);
/** Jeder Tag behält seinen Spruch und sein Zitat. */
export function joke(d, amount) {
  const list = JOKES[(d.pct ?? 0) < -3 ? "rough" : moodOf(d.pct)];
  return list[number(d.day) % list.length][at].replace("{0}", amount);
}
export function weekJoke(w, amount) {
  const list = WEEKS[(w.pct ?? 0) < -5 ? "rough" : weekMood(w.pct)];
  return list[Math.floor(number(w.week) / 7) % list.length][at].replace("{0}", amount);
}
export function quote(day) {
  const [texts, by, source, first] = QUOTES[number(day) % QUOTES.length], original = first ?? texts[1];
  return { text: texts[at], original: original === texts[at] ? null : original, by, source: source[at] };
}
