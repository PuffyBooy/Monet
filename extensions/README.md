# Code plugins

Code plugins can do anything Monet itself can do. That is why only the person who runs the server installs them, by putting a folder here. There is no way to upload one in the app. Every user then turns a plugin on under **Settings → Plugins**, and it is off until they do.

If you only need colours, an import, shop categories or a simple figure, use a [plugin without code](../plugins/README.md). Anyone can load those.

> A code plugin runs inside the app, without a sandbox. It can read the data of everyone who turned it on, and a harmful one could reach more. Read the code before you install it, and only install code from people you trust.

## Install

1. Put the folder here, for example `extensions/my-plugin`.
2. Run `./deploy/install.sh` again and restart the app with `docker compose restart app` in the `deploy` folder.

A plugin that cannot be loaded does not stop the app. The owner sees the error in the list, details are in the log.

## Build one

The folder name is the id: lowercase letters, digits and hyphens. [next-milestone](next-milestone) is a working example with everything below.

| File | |
|---|---|
| `plugin.json` | `name` and `about`, each with `de` and `en`, and `version` |
| `plugin.py` | any of the functions below |
| `page.js` | optional, a page of its own |

```python
def tiles(app):
    """Extra figures on the overview. show is money, percent, number or months."""
    return [{"title": {"de": "Aktien", "en": "Stocks"}, "show": "number", "value": len(app.portfolio()["positions"])}]

def update(app):
    """Runs whenever the app updates in the background or after opening."""

def answer(app, action, data):
    """Answers requests from page.js. Raise ValueError to show a message to the user."""
```

`app` always belongs to the user the call is for:

| | |
|---|---|
| `app.portfolio()` | everything the overview shows: `net`, `total`, `positions`, `accounts` and more |
| `app.transactions(since="2026-01-01")` | transactions with `day`, `amount`, `name`, `category`, `account` |
| `app.goals()` | savings goals |
| `app.add_transactions(account, rows)` | adds transactions with `id`, `day`, `amount`, `name`, `note`. Known ids are skipped |
| `app.get(name, default)`, `app.put(name, value)` | storage of the plugin, encrypted with the user's data |
| `app.language` | `de` or `en` |
| `app.log` | logger. Never log people's data |

`page.js` exports one function that fills the page:

```js
export default async function (box, { h, lang, money, pct, num, ask }) {
  const data = await ask("list", { year: 2026 }); // calls answer(app, "list", {"year": 2026})
  box.append(h("p", {}, money(data.sum)));
}
```

The browser only loads from your own server, so scripts, images and requests to other sites do not work in `page.js`. Use `plugin.py` for those. Packages that Monet does not use itself are not available.
