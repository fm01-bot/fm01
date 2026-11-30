# Weblate

fm01's own [Weblate](https://weblate.org), where people translate `shared/localization`. Self-hosters don't need it:
translations reach them as files in the repo.

It runs as the `weblate` profile in `compose.yml`, with its own Postgres and Redis, behind the `proxy` profile's Caddy.

## Running it

In `.env`:

```bash
COMPOSE_PROFILES=proxy,weblate        # plus whatever else the host runs
WEBLATE_DOMAIN=weblate.fm01.bot       # default: weblate.localhost
WEBLATE_DB_PASSWORD=...               # Weblate's own database
WEBLATE_ADMIN_EMAIL=you@example.com
# WEBLATE_ADMIN_PASSWORD=...          # unset: a random one is printed in the first `docker compose logs weblate`
WEBLATE_GITHUB_USERNAME=...           # the bot account below
WEBLATE_GITHUB_TOKEN=...
```

Locally, leave `WEBLATE_DOMAIN` unset and open <https://weblate.localhost>. If 80 or 443 are taken, set
`PROXY_HTTP_PORT` and `PROXY_HTTPS_PORT` (e.g. `8080` and `8443`), set `WEBLATE_SITE_DOMAIN=weblate.localhost:8443` so
Weblate's own links carry the port, and open <https://weblate.localhost:8443>.

Weblate sends no email until you configure SMTP (the `WEBLATE_EMAIL_*` variables in its
[Docker docs](https://docs.weblate.org/en/latest/admin/install/docker.html)).

## GitHub access

Weblate opens pull requests with a dedicated GitHub bot account, not a person's. Give it a fine-grained token limited to
this repository with **Contents** and **Pull requests** set to read and write, and put the account and token in
`WEBLATE_GITHUB_USERNAME` and `WEBLATE_GITHUB_TOKEN`.

## One-time setup

Create one project, **fm01**, and three components in it. For each one:

- **Source code repository**: this repo, branch `main`. **Repository push URL**: the same repo. **Push branch**:
  `weblate`. **Version control system**: GitHub pull request. Weblate then commits to `weblate` and opens a PR into
  `main`, so CI and `test_message_keys` run on every batch.
- **File format**: JSON nested structure file. **Monolingual base language file**: the English file. **Edit base
  file**: off (English is edited in the repo, never on Weblate).
- **File format parameters**: indentation 2 spaces, keys sorted, no ASCII escaping. That's what the
  `pretty-format-json` pre-commit hook writes, so Weblate's commits don't reformat the files.
- **New translation**: "Contact maintainers". A new language needs code: the website lists `en` and `hu` in
  `app/[lang]/dictionaries.tsx`, `_lib/functions/botResponses.ts` and `scripts/check-localization.mjs`, and slash
  commands need a Discord locale.
- **Translation flags**: `placeholders:r"\{[^{}]+\}"`, so a translation can't drop or rename `{member.mention}`.

| Component        | File mask                                             | Monolingual base language file                    | Extra flags                                                   |
| ---------------- | ----------------------------------------------------- | ------------------------------------------------- | ------------------------------------------------------------- |
| Bot responses    | `shared/localization/responses/*.l10n.json`           | `shared/localization/responses/en.l10n.json`      |                                                               |
| Slash commands   | `shared/localization/slash_commands/*.l10n.json`      | `shared/localization/slash_commands/en.l10n.json` | Add `max-length:32` to `*-name` keys, `max-length:100` to `*-desc` keys |
| Website          | `shared/localization/website/*.json`                  | `shared/localization/website/en.json`             |                                                               |

The legal documents (`shared/localization/website/doc/`) stay off Weblate: volunteers don't translate legal text.
Slash command names must also be lowercase with no spaces, which Discord rejects on sync otherwise. Weblate can't check
that, so reviewers do.

### Read-only strings

Weblate lists every value in the files as a string, including booleans, numbers and values the code reads. Translating
them does nothing (see below), but it confuses translators. In each component, use **Tools → Bulk edit** to set these
to **Read only**:

- Booleans and numbers: `source:r"(?i)^(true|false|-?\d+)$"`
- Values the code reads: `key:r"\.(type|style|custom_id|url|icon_url|timestamp|color|accent_color)$" OR key:r"\.allowed_mentions\["`
- Website only: `key:r"\.(avatar|botResponse|botList)$"`
- Placeholder-only strings: `source:r"^\{[^{}]+\}$"`

Run the bulk edits again after an English change adds new such strings.

## What the code does with a translation

The bot (`merge_translation` in `services/bot/core/locale.py`) and the website (`_lib/functions/mergeTranslation.ts`)
read each language merged over English. Only non-empty texts come from the translation, and only where English has
text at the same place. Structure, booleans, numbers, the keys the code reads, and anything the translation lacks come
from English. A partial, stale or mistranslated file therefore can't break a response; untranslated text shows in
English.
