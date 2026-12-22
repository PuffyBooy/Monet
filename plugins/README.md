# Plugins

*Auf Deutsch: Eine kurze Anleitung steht [weiter unten](#kurz-auf-deutsch).*

A plugin is one JSON file. It contains only data and never code, so it cannot read or send anything. A plugin can bring one or more of these:

| Part | What it does |
|---|---|
| `theme` | accent, background and water colours, for dark and light |
| `imports` | reads the CSV export of a broker |
| `rules` | assigns shops to a spending category |
| `tiles` | shows up to four extra figures on the overview |

Every file in this folder appears in the app under **Settings → Plugins**, usually within an hour of being merged.

## Share a plugin

1. Copy a file from this folder that comes close and change it.
2. Try it: load it in the app under **Settings → Plugins → Your own plugin**. The app tells you what is wrong with a file.
3. Open a pull request that adds it as `plugins/<id>.json`. A test checks the format.

Please never include real account data. For an import, say in the pull request where the format comes from, and add a few made-up rows.

You do not have to share a plugin. You can also keep it as a file, or put it in your own repository or a gist and load it by its link.

## Every file

```json
{
  "format": 1,
  "id": "my-plugin",
  "version": "1.0",
  "author": "Your name",
  "name": {"de": "Mein Plugin", "en": "My plugin"},
  "about": {"de": "Ein Satz dazu.", "en": "One sentence about it."}
}
```

`id` is the file name without `.json`: lower-case letters, digits and hyphens. A single text instead of `de` and `en` counts for both languages. Raise `version` with every change, so the app offers the new one. A file can be up to 60 KB.

## Theme

```json
"theme": {
  "dark": {"accent": "#f29bc4", "background": "#0d0a0e"},
  "light": {"accent": "#9c2c68", "background": "#faf3f7"},
  "water": [318, 332, 286, 262]
}
```

Colours are six lower-case hex digits. `water` lists one to eight hues from 0 to 359 for the moving background. The app refuses colours that are hard to read: the accent needs a contrast of at least 4.5 to its background.

## Import

```json
"imports": [{
  "account": "My broker",
  "header": ["Date", "Type", "ISIN", "Name", "Shares", "Price", "Currency"],
  "delimiter": ";",
  "decimal": ",",
  "date": "DD.MM.YYYY",
  "columns": {"day": "Date", "isin": "ISIN", "name": "Name", "shares": "Shares", "price": "Price", "type": "Type"},
  "buy": ["Buy"],
  "sell": ["Sell"],
  "only": {"Currency": ["EUR"]}
}]
```

- `header`: column names that identify the file. All of them have to be in its first line, extra columns do not matter.
- `delimiter`: `;`, `,` or a tab (`\t`). `decimal`: `,` or `.`.
- `date`: `YYYY-MM-DD`, `DD.MM.YYYY`, `DD/MM/YYYY` or `MM/DD/YYYY`.
- `columns`: `name` and `type` are optional. Without `type`, a sale is a negative number of shares.
- `buy` and `sell`: the values in the `type` column. Rows with other values are left out.
- `only`: rows count only with one of these values. Prices have to be in euros, so check the currency here if the file has one.
- `kind`: `stock` (default), `etf`, `crypto` or `bond`. With `stock`, funds are recognised by their name.

A new import replaces the purchases of the same `account`.

## Shops

```json
"rules": [{"category": "food", "names": ["Corner Shop", "Farm Market"]}]
```

Categories: `home`, `food`, `eat`, `move`, `shop`, `fun`, `digital`, `health`, `travel`, `insure`, `learn`, `fees`, `atm`, `other`. Names match whole words, at least three characters, upper or lower case. What a user has assigned by hand always wins.

## Tiles

```json
"tiles": [{
  "title": {"de": "Notgroschen reicht", "en": "Rainy day fund lasts"},
  "value": "bank_and_cash",
  "divide": "average_spending",
  "show": "months"
}]
```

The app calculates `(value − minus) × times ÷ divide`. Only `value` is required. `minus` is one of the figures below, `times` a number, `divide` either. `show` is `money` (default), `percent`, `number` or `months`.

| Figure | Meaning |
|---|---|
| `net_worth`, `investments`, `securities`, `cash`, `bank_and_cash`, `belongings` | everything, portfolio with its cash, securities only, cash at brokers, accounts and cash in hand, belongings |
| `purchase_cost`, `gain`, `today` | cost of the positions, gain since purchase, today's result |
| `positions`, `largest_position` | number of positions, value of the largest |
| `dividends_year`, `monthly_investment` | estimated dividends per year, invested per month |
| `spent_last_month`, `income_last_month`, `average_spending`, `fixed_costs` | last full month, average per month, fixed costs per month |

## Kurz auf Deutsch

Ein Plugin ist eine JSON-Datei ohne Code. Nimm eine Datei aus diesem Ordner als Vorlage, ändere sie und lade sie in der App unter **Einstellungen → Plugins → Eigenes Plugin**. Passt etwas nicht, sagt die App, was. Zum Teilen öffnest du einen Pull Request mit `plugins/<id>.json`. Bitte nie echte Kontodaten hineinschreiben. Bei einem CSV-Import schreib dazu, woher das Format stammt, und leg ein paar erfundene Zeilen bei.
