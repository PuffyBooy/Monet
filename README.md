<div align="center">

**English** · [Deutsch](README.de.md)

<img src="docs/logo.png" width="96" alt="Monet icon">

# Monet

**All your money at a glance, on your own server.**

Investments, bank accounts, spending, savings goals and belongings in one web app that keeps itself up to date.

[![Tests](https://github.com/PuffyBooy/Monet/actions/workflows/tests.yml/badge.svg)](https://github.com/PuffyBooy/Monet/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-3fd8cc)](LICENSE)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3fd8cc)

[Features](#features) · [Install](#install) · [Supported accounts](#supported-accounts) · [Security](#security)

</div>

![Overview on a laptop](docs/en/laptop.png)

![Overview, spending, portfolio, analysis, daily recap and friends on an iPhone](docs/en/iphone.png)

<sub>All numbers in the pictures are made up.</sub>

## Features

- **Overview**: net worth over time in euros or percent, from one day to all years, today's result, gain since purchase and allocation.
- **Spending**: by week and month, with automatic categories, budgets, detected fixed costs and cash in hand.
- **Portfolio**: every position with a small price chart, history and purchases, plus a calendar for dividends and savings plans.
- **Analysis**: allocation by company, type, sector, country and account. X-Ray shows as a ring how much of a company you also hold through ETFs.
- **Ask your numbers**: ask in your own words about your portfolio, risk, spending or savings goals. Claude looks things up and calculates, and the app checks every amount in the answer against your data.
- **Daily recap**: a painting that matches the day, a dry joke and a real quote, then winners, losers and a comparison with the DAX and S&P 500 for every trading day since your first purchase.
- **Weekly recap**: a new painting every Sunday with one poplar for each trading day, the taller the better. With winners, losers, spending and what comes next.
- **Savings goals**: a photo that fills with colour as you save, a minimum and a wished amount with what is still missing, the progress so far and a forecast. You choose which accounts count, or only their cash, securities or a fixed amount, and belongings with their loss in value. A projection shows a good, a middle and a bad case. It is worked out for each ETF, share and coin from up to 20 years of prices, and past gains count only a little. The app tells you when two goals count the same money.
- **Belongings**: motorbike, watch or electronics with their estimated value and depreciation. Tell the AI what has changed, and it estimates again. Add a photo and the app cuts the item out of its background, on your own server.
- **Several users**: invite your family, everyone with their own sign-in and separate, encrypted data.
- **Friends**: compare returns as curves, a boxing match or a weekly regatta. For each friend you choose whether they see percentages, amounts, the names of your shares or nothing.
- **Claude connector**: ask Claude or another AI app about your finances, or let it make entries for you.
- **Plugins**: colour themes, imports for more brokers, shop categories and extra figures, installed with one click.
- **Monthly recap**: a short summary of your month, written by AI if you want.

The app runs in the browser and can be added to the home screen on iPhone and Android like a native app. The interface comes in English and German. It follows your browser and can be changed in the settings. Light and dark follow your device. Every section has its own painted background that moves slowly, and stays still if your device asks for less motion.

## Supported accounts

| Source | How | Updates |
|---|---|---|
| Trade Republic | Sign in within the app, through the unofficial project [pytr](https://github.com/pytr-org/pytr) | every 15 minutes and on opening |
| Accounts at many European banks | [Enable Banking](https://enablebanking.com), needs your own registration there | every 6 hours and on opening |
| George (Erste Bank, Sparkasse), Bank Austria | CSV export of your transactions | after a new import |
| Other banks | the same, if the columns have similar names | after a new import |
| DADAT | Export of your holdings, or type them in | prices automatic, holdings after a new export |
| Any other broker | Type in your holdings, or a [list of your purchases](#your-own-list) as CSV | prices automatic, purchases after a new import |
| Scalable Capital | CSV export of your transactions, with a [plugin](#plugins) | prices automatic, purchases after a new import |
| Belongings and cash | Entered in the app | AI estimate if you want, renewed every week |

All amounts are in euros.

## Install

You need a Linux server and a domain. Passkeys do not work with a bare IP address. One script sets up everything, including Docker if it is missing.

1. Point the domain (A record) at your server and open ports 80 and 443. The app and the public [website](site) each need their own address, for example `app.example.com` and `example.com`. The website is optional.
2. Get the code and start the installation:

   ```bash
   git clone https://github.com/PuffyBooy/Monet.git
   cd Monet
   ./deploy/install.sh
   ```

   The script asks for the addresses and your country, takes care of HTTPS and checks at the end whether everything can be reached.
3. Open the address it shows, scan the QR code with an authenticator app and create your passkey.
4. Choose a data password, or let the server update on its own. The difference is explained under [Security](#security).
5. Connect your accounts in the settings or import a file.
6. For the AI features, create an API key in the [Claude Console](https://platform.claude.com), set a spending limit there and enter the key in the settings. The model used requires that requests are stored there for 30 days. Everything else works without a key.

### At home without open ports

If you have your own public IPv4 address, forward ports 80 and 443 on your router to the server. If the address changes, a dynamic DNS service has to update the A record.

Without your own address, use a Cloudflare Tunnel: move the domain to Cloudflare, create a tunnel under Zero Trust, enter `http://app:8000` as the target for the app and `http://website:8080` for the website, and give the token to the install script. Cloudflare can then see the traffic in decrypted form.

### Behind another web server

If another web server is already running on port 80 or 443, the script leaves it alone and prints the entry for it. The app then listens on `127.0.0.1:8017` and the website on `127.0.0.1:8018`, or on the next free ports. The app uses at most 2 GB of memory, and only needs more than a few hundred MB for the seconds it takes to cut out a photo. To change the limit, add a line like `MEMORY=3g` to `deploy/.env`.

### Try it first

```bash
python3 tools/example.py > example.json
```

The file contains a made-up portfolio with spending. Import it in the settings under "Holdings from a file". Use a test installation for this, because the example data would otherwise mix with your own.

## Your own list

For any broker without a direct connection, a CSV file with one row per purchase is enough. A sale has a negative number of shares, and prices are in euros.

```csv
Date,ISIN,Name,Type,Shares,Price,Account
2026-01-02,IE00B4L5Y983,MSCI World,ETF,10,105.20,My broker
2026-03-15,DE0007164600,SAP,Stock,3,212.50,My broker
```

`Type` is Stock, ETF, Crypto or Bond. `Name`, `Type` and `Account` are optional. A new import replaces the purchases of the accounts listed in the file.

You can also type the holdings in: **Portfolio → Add an account without a connection**, then ISIN, shares and average price. If you leave out the purchase date, the chart shows the time before with the holdings of the first day. Monet marks this below the chart.

## Bank statements as a file

Download your transactions as CSV in your online banking and upload them under **Settings → Current account from a file**. The first time, also enter your balance, because it is not in the file. After that you only upload a new export now and then. Transactions that are already there are not counted twice, and the balance moves along.

The formats of George and Bank Austria follow public examples, not official documentation. Please compare the result with your bank.

## Security

- You sign in with a passkey plus a one-time code. There is no password.
- All connections are read-only. The app cannot buy, sell or transfer anything.
- The Trade Republic PIN is never stored. Credentials are encrypted once more inside the database, with the key kept separately.
- The browser loads nothing from other sites, and there is no tracking or advertising.
- The whole database is encrypted, with a separate key for each user. A stolen disk or backup is useless without `app.key`.
- Each user decides who holds that key:
  - **Automatic**, only after confirming a warning: the server can decrypt the data, so it updates every 15 minutes even when nobody is signed in. Anyone with full access to the server can reach the data.
  - **Only when signed in** (default): the key opens with your own data password and stays in memory only while you use the app and for up to 15 minutes afterwards. Data updates while the app is open. If you lose both the data password and the rescue key, the data is gone.

What leaves your server:

| Destination | What |
|---|---|
| Trade Republic, Enable Banking | the sign-in to your own accounts |
| Yahoo Finance, iShares, brand colours from Trade Republic | requests about securities, without quantities |
| GitHub | only when you open the plugins page or load a plugin by link, without any of your data |
| Claude, only with your own key | Categories: merchant names only. Belongings: only the details of the item. Monthly recap: totals per category, largest merchants, portfolio figures and savings goals, can be turned off. Your own questions under Analysis: the question and the figures looked up for it, including single transactions. Never people's names, account numbers or payment references. |

An app connected through the connector gets what it asks for, and passes it on to its own provider. See [Claude and other AI apps](#claude-and-other-ai-apps).

Under **Settings → Your data** everyone can download all their data as a file and delete their account.

Found a vulnerability? Please report it through [security advisories](https://github.com/PuffyBooy/Monet/security/advisories/new), not as a public issue.

## Several users

One installation has room for a family or a group of friends. The person who sets it up is the owner and invites others under **Settings → Administration → Users**. An invitation is a link that works once, for seven days.

Everyone has their own sign-in, their own encrypted database and their own access to Trade Republic, Enable Banking and AI. Nothing is shared unless someone chooses to, and the owner cannot see other people's data in the app. The owner can block and delete users and send a new sign-in link if someone loses their device.

The bank connection and the Trade Republic sign-in only work for the owner at first. Everyone else imports files. Tapping a user's name shows their **Permissions**, where the owner can turn both on for that person. The reason: if your server fetches bank data for other people, you may need a licence as an account information service. Consent from the user does not replace that. Please clarify this first.

### Administration

Only the owner sees it, under **Settings → Administration** or directly at `/admin`:

- **Overview**: users, storage, last backup and errors. For an error the app only stores its kind and place in the code, never amounts or names.
- **Users**: invite, allow, block, delete, new sign-in. Blocked users no longer get in, their data stays.
- **System**: registration, legal texts, version and code plugins.
- **Log**: who signed in when and what was changed, for 90 days, without IP addresses.

Other people's financial data never appears there. Risky steps ask for the passkey again if it was last confirmed more than ten minutes ago.

### Friends

Two users can compare their portfolios once both agree. One sends a link, the other opens it, and each decides what the other sees: returns in percent, amounts in euros, the names of their shares, or nothing. By default nothing is shared. Deposits do not count as gains. Spending, accounts and belongings are never shown.

Shared values are kept outside the encrypted databases, because a friend cannot open yours. They are therefore not protected by your data password, and they are deleted as soon as you turn sharing off.

### Letting people sign up

Without an invitation nobody gets in. Under **Settings → Administration → System** the owner can open the app, for example for a closed alpha:

1. Add a privacy notice, terms of use and a legal notice. There are drafts for each in English and German. They have not been checked by a lawyer and have parts you need to fill in.
2. Choose **With a code** and send the link to your testers. **Everyone** opens the app to anyone on the internet.

New users start with the portfolio only and add spending, belongings and friends under **Settings → Sections**. For the owner everything is on.

People agree to the texts when they sign up. The app stores which version they agreed to and when, and asks again after a change. Those who sign up themselves get 50 MB of space, the number of places is limited, and empty unused accounts disappear after a week. The owner can turn off the AI and the connector for others too.

If you let other people store their financial data with you, you are responsible for it under the GDPR.

## Claude and other AI apps

Monet has a built-in connector for the [Model Context Protocol](https://modelcontextprotocol.io) (MCP). Once connected, you can ask things like "What did I spend on food this month compared with last month?" or "Enter 12 euros in cash for lunch".

1. In Claude, open [Connectors](https://claude.ai/customize/connectors) and add a custom connector.
2. Enter the address `https://your-domain/mcp`. You also find it in the settings of Monet.
3. Connect, sign in to Monet as usual and choose what the app may do:
   - **Read only**: answers questions, changes nothing.
   - **Read and write**: also changes cash payments, categories, budgets, savings goals and belongings, all inside Monet. Buying, selling or transferring is not possible.

For Claude Code: `claude mcp add --transport http monet https://your-domain/mcp`. Other apps with MCP use the same address, as long as they support OAuth with dynamic client registration.

Every user connects their own apps, and an app only reaches the data of the user who connected it. It never sees your passkey, one-time code or passwords. You can disconnect it at any time in the settings. With the encryption setting "Only when signed in", a connected app holds its own key and can open your data while you are away. Changing that setting disconnects all apps.

Monet has to be reachable from the internet for Claude on the web and on the phone.

## Plugins

Under **Settings → Plugins** you add extras with one click: colour themes, imports for more brokers, shops with their category and tiles for the overview. Every user picks their own.

Plugins are plain data files without code. The list comes from the [plugins folder](plugins) of this repository, where each one is checked before it is added. You can also load your own as a file or by a link to GitHub. How to build and share one is explained in the [plugin guide](plugins/README.md).

There are also plugins with code. They can do anything the app can, so only the person who runs the server can install them, as a folder in [extensions](extensions). Each user turns them on for themselves. See the [guide for code plugins](extensions/README.md).

The Scalable Capital import follows an example posted by a user, not official documentation. Please compare the result with your portfolio.

To use a list from a different public repository, set `PLUGINS_REPO=name/repository` in `deploy/.env`.

## Operation

| Task | Command |
|---|---|
| Update | `./deploy/install.sh` |
| Change domains, country or tunnel | `./deploy/install.sh --change` |
| View the log | `docker compose logs -f app` in the `deploy` folder |
| Reset the owner's sign-in | `docker compose exec app python -m app.cli reset-login` in the `deploy` folder |
| Copy the backups | `docker compose cp app:/data/backup ./backup` in the `deploy` folder |

The app backs up its databases every day, encrypted, and keeps 14 days. Store `app.key` and `.env` separately from the backups.

Your country is set as `COUNTRY` in `deploy/.env`. It decides which banks are listed and where the app looks for comparable prices for belongings. Times are in Central European Time.

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest
python -m pytest
DOMAIN=localhost ORIGIN=http://localhost:8000 SETUP_CODE=test uvicorn app.main:app
```

Then open `http://localhost:8000/#test`. The server is Python with FastAPI and SQLite. The interface is JavaScript without a framework or build step. Texts are written in German in the code, their English versions are in `app/static/en.js`, and a test reports missing translations.

Bugs and ideas are welcome as an [issue](https://github.com/PuffyBooy/Monet/issues), in English or German. Please never post real account data in issues or tests.

## Good to know

Monet is a private project and is not affiliated with Trade Republic, Enable Banking, Yahoo, iShares or any bank. The access to Trade Republic and the prices from Yahoo are unofficial. They can stop working at any time, and you need to check for yourself whether the providers' terms allow you to use them. All figures come without guarantee and are not investment advice.

## License

[MIT](LICENSE). The components used and their licenses are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
