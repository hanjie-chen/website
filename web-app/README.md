# Web App

Flask application for the personal dashboard, the knowledge base's notes, Daily
Brief pages and APIs. The knowledge base is mirrored by
[articles-sync](../articles-sync/README.md); this service renders it.
Daily Briefs are generated externally and submitted through an authenticated
publishing endpoint. Why the pages look and behave the way they do is in
[DESIGN.md](DESIGN.md).

## Code Map

| Entry | Responsibility |
| --- | --- |
| [app.py](app.py) | `create_app()`, the homepage and about page, page context and template helpers |
| [owner_auth.py](owner_auth.py) | Owner enrollment, WebAuthn verification and browser sessions |
| [server_status.py](server_status.py) | Server and container numbers for the owner's homepage |
| [internal_auth.py](internal_auth.py) | Token check of the `/internal/` endpoints |
| [config.py](config.py) | Every setting, read from the environment |
| [notes/routes.py](notes/routes.py) | Note and folder pages, the reindex endpoint and `flask build-notes` |
| [notes/build.py](notes/build.py) | Note discovery, titles and dates, building and publishing a version of all notes |
| [notes/store.py](notes/store.py) | Layout of a build and its index, for the builder and the pages |
| [notes/render.py](notes/render.py), [notes/extensions/](notes/extensions/) | Markdown rendering, nested blocks, image paths, links between notes, GitHub alerts and long table cells |
| [notes/editing.py](notes/editing.py), [notes/github.py](notes/github.py) | What the note editor asks for, and the knowledge base on GitHub it reads and writes |
| [notes/toc.py](notes/toc.py), [notes/navigation.py](notes/navigation.py) | TOC, category tree and breadcrumbs |
| [briefs/routes.py](briefs/routes.py) | Brief pages, public API and publishing endpoint |
| [briefs/schema.py](briefs/schema.py) | What a brief may contain |
| [briefs/store.py](briefs/store.py) | JSON files, current pointer, archive index and retention |
| [briefs/views.py](briefs/views.py) | What the homepage and the brief's page show of a brief |
| [i18n.py](i18n.py) | Supported languages, UI translations and language-aware URLs |
| [templates/](templates/), [static/](static/) | Jinja pages, styles and browser scripts |
| [scripts/](scripts/), [tests/](tests/) | Maintenance helpers and automated checks |

HTML pages use `/zh/` and `/en/` prefixes. `/` chooses a language from the
`preferred_language` cookie, then `Accept-Language`, then `zh`. The cookie holds
the language of the last page opened, so the language switch is a plain link to
the same page under the other prefix. Pages a script fetches do not count. API
and internal routes have no language prefix. `flask routes` lists every route.

## Configuration

`config.py` reads the settings at import time and `create_app()` copies them into
`app.config`, where all other code looks them up. Docker Compose supplies the
runtime mounts and overrides; see [compose.yml](../compose.yml) and
[compose.dev.yml](../compose.dev.yml).

| Variable | Default / purpose |
| --- | --- |
| `SOURCE_ARTICLES_DIRECTORY` | `/articles/src`: synchronized Markdown and assets |
| `RENDERED_ARTICLES_DIRECTORY` | `/articles/rendered`: note builds; everything else in it is deleted |
| `DAILY_BRIEF_DATA_DIRECTORY` | `/daily-briefs/data`: published briefs and their index/pointer |
| `REIMPORT_ARTICLES_TOKEN` | Unset by default; enables authenticated note reindexing |
| `DAILY_BRIEF_PUBLISH_TOKEN` | Unset by default; enables authenticated brief publishing |
| `KNOWLEDGE_BASE_TOKEN` | Unset by default; lets the owner [edit notes](#editing-notes) |
| `APP_ENV` | `production`; `development` or `dev` uses the local sign-in address |

If `APP_ENV` is absent, `FLASK_ENV` is used before the production default.
Production runs Gunicorn; development Compose mounts the source and runs Flask
with debug enabled. Keep development builds away from production data volumes.
Host initialization, deployment and health checks are documented in
[scripts/deploy/README.md](../scripts/deploy/README.md).

## Owner Passkeys

The site has one owner. There is no public signup, password or email fallback.
Signing in adds the owner's name and server to the homepage, lets them
[edit notes](#editing-notes) and opens the Dozzle log panel at `/web-log/`. The
server sends every other page alike to every reader.
Publishing and reindexing still require their own tokens.

### Enrollment and Recovery

Run these in the website checkout on the production host over SSH, in a private
terminal. Do not send the output to CI logs, chat or a ticket: anyone with the
printed link can enroll a credential.

```sh
docker compose exec -T web-app flask auth enroll            # the first key
docker compose exec -T web-app flask auth enroll --add      # one more key
docker compose exec -T web-app flask auth enroll --recover  # replace all keys
```

Open the link in a new tab within ten minutes and finish within five minutes of
saving a name. Running a command again supersedes earlier console links.

- **First key:** refused once a key exists. Afterwards sign in and add an
  independent backup from Settings → Account → Passkeys. To use an iPhone from a
  PC, choose another device in the browser's prompt and scan its QR code.
- **`--add`:** for a device that cannot use an existing key. It keeps all keys and
  sessions; sign in separately with the new key.
- **`--recover`:** revokes sessions and cancels pending requests at once. Old keys
  work until the new registration succeeds, then all are replaced; add a backup
  again. Only recovery lets a password manager overwrite an existing passkey,
  possibly before the server receives the new one. If registration is interrupted
  and you cannot sign in, run it again for a fresh link.

Adding or deleting a key in Settings requires fresh verification. Deleting a key
revokes its sessions but does not erase it from a password manager. The site will
not delete the last key.

### Sign-in and Session Lifetime

- **Desktop:** type `/login` and press Enter; `/exit` signs out at once. A command runs
  only when it is written in full, and Tab completes it. Only commands that are of use
  are suggested: `/login` alone until the server confirms a sign-in. There are none
  while a note is edited.
- **Touch:** hold the menu button for 550 ms (the settings button on wide
  screens), then tap **Sign in** on the Account row. On a narrow screen,
  Shift+Enter on the menu button does the same.
- A normal menu click never reveals the sign-in action while signed out. Once
  signed in, Settings offers **Passkeys** and **Sign out**. Always sign out before
  leaving a shared machine.

Session length follows whose device it is. A passkey on the owner's own device
(a `platform` response) gets a 30-day inactivity limit and a 90-day absolute
limit. Anything else, typically a phone scanning the QR code of an unfamiliar
computer, gets a fixed 10 hours. The browser reports this per sign-in; it is an
unsigned hint, not proof of device ownership. The server enforces expiry.

### Authentication Boundary

- Private data must require a verified server session: a route calls
  `owner_signed_in()` and answers with `private, no-store`. Hiding a control in
  the browser does not protect an endpoint. Keep `/auth/*` out of shared caches.
- Auth cookies are host-only, Secure, HttpOnly and SameSite=Lax, so the owner
  stays signed in when a link elsewhere opens a page. A GET must therefore never
  change anything that matters.
- `GET /auth/owner` lets Nginx guard the
  [log panel](../nginx-modsecurity/README.md#security-notes): `204` for the
  signed-in owner, `401` for anyone else.
- JSON POST endpoints under `/auth/` and `/api/notes/` check the exact Origin. Challenges are
  short-lived and bound to a browser cookie, and their purpose and deletion target
  are fixed before the prompt.
- Auth endpoints answer 400 to percent-encoded paths, which Cloudflare's exact
  path match would miss, and to requests without the raw URI that Gunicorn and
  Werkzeug supply.
- Same-origin scripts are trusted, HTML inside notes is not: it may be pasted from
  anywhere, and a preview shows it before the owner has decided to keep it. Every page
  therefore carries a Content Security Policy under which the browser runs only the
  site's own script files and the one inline script with the response's nonce. It also
  applies only the site's own style sheets and the one CodeMirror adds with that nonce,
  as a `<style>` in a note would restyle the whole page; `style` attributes, which notes
  use to size images, still work.

Production uses `https://hanjie-chen.com` and `/app/instance/owner.sqlite` in the
persistent `webapp_instance` volume. Back up this file separately from the
rebuildable Notes: it holds public keys, session and grant digests and pending
ceremonies. Development uses `https://localhost:8444` with trusted local TLS and
`owner-dev.sqlite`; run its commands with the development Compose overlay.

## Note Pipeline

`articles-sync → POST /internal/reindex → new version of all notes → pages`

The site is the owner's window onto the
[knowledge base](https://github.com/hanjie-chen/knowledge-base): every note is
published, drafts included, and the knowledge base's own README defines how notes
are organized. This service alone decides what counts as a note. Notes live at
`/<lang>/notes`, `/<lang>/notes/<path>` and `/<lang>/notes/category/<folder>`. A
note's path is its file's, without `.md`, so moving a file moves its page and
nothing else does. Infrastructure names that
predate notes (the `articles-sync` service, its volumes and environment
variables, and `/rendered-articles/`) are kept.

There is no note database: everything shown comes from the repository and its
history. Note Markdown is trusted repository content: its HTML is
inserted without sanitization, though its scripts and style sheets
[have no effect](#authentication-boundary), so only the owner may write it, in the repository or
through the [editor](#editing-notes). There is no public note API.

### Source Format

Every `.md` file is a note except:

- `README.md`, `AGENTS.md` and `CLAUDE.md`, which guide people and agents;
- files under hidden folders, `__template__`-style folders, and the `resources/`
  and `images/` folders that hold a note's images.

| Note property | Comes from |
| --- | --- |
| Category | The folder that holds it |
| Title | The first `# heading` outside code blocks, which leaves the body; otherwise the file name |
| Written date | `RolloutDate: YYYY-MM-DD` in the optional front matter; no other field is read |
| Updated date | The last commit that touched the file; none without history |
| Images | Relative paths; `images/` and `resources/images/` are copied into the build |
| Links to notes | Relative paths, or `/tools/git/commands.md` from the root; they become relative links between pages |

Lists nest as in Typora and GitHub, by the item's own text column, which
[nested_block_extension.py](notes/extensions/nested_block_extension.py) adapts
to Python-Markdown. Extension configuration lives in
[notes/render.py](notes/render.py); see the
[build](tests/test_build_notes.py) and [render](tests/test_markdown_render.py)
tests for accepted formats and edge cases.

### Reindex Authentication

`POST /internal/reindex` requires `X-REIMPORT-ARTICLES-TOKEN` matching the web app's
`REIMPORT_ARTICLES_TOKEN`. The sync service must use the same secret.

- Unset or empty server token: HTTP 404.
- Missing or incorrect request token: HTTP 403.
- Notes built: HTTP 200 with `{"status":"built","notes":<count>}`.
- Already current: HTTP 200 with `{"status":"unchanged"}`.
- Build failed: HTTP 500 with an `error` that names the note, if one is to blame.

This credential is separate from the Daily Brief publishing token. The
`/internal/` prefix does not itself provide network access control.

### Builds

A build writes every note's page into a new version of the site's notes and then
points `current` at it, so readers see either the old notes or the new ones. The
layout is described in [notes/store.py](notes/store.py).

- **All or nothing.** If any note or folder cannot be read or rendered, the
  unfinished version is dropped, the site keeps the last one and the request
  reports the failure. A source without
  notes, and a top-level folder named `category`, whose pages would share the
  addresses of folder pages, are failures too. Broken front matter is not: the
  note is shown as written.
- **When it runs.** `/internal/reindex` builds unless the current version was made
  from the same knowledge base commit by the same rendering code and dependencies.
  A failed build is therefore retried by the next sync, and a release that changes
  rendering needs no version number to bump. `RENDERER_SOURCES` in
  [notes/build.py](notes/build.py) lists the files that count.
- **What it renders.** Only notes that are new, moved or changed since the current
  version. Every other page is copied from it, as long as the rendering code is the
  same. Whether a note changed is told by its Git blob SHA, which the index keeps
  and which is also what GitHub's API calls the file's `sha`.
- **By command.** `docker compose exec -T web-app flask build-notes` renders every
  note again, whatever the current version holds; `--if-changed` builds as a reindex
  does. Deployments run the latter with the new image before that release goes live.
- **Time and space.** Rendering takes nearly all of a build's time: about 250 notes
  take under a minute, a build that renders one takes a few seconds. Gunicorn's
  `--timeout` in the [Dockerfile](Dockerfile) leaves room for the former. The replaced
  version stays until the next build, for requests still reading it.

Nginx serves only the images of the current version. The index, the HTML and other
versions stay private.

### Editing Notes

`editor → commit on GitHub → content-sync workflow → articles-sync → reindex`

The signed-in owner edits a whole note as Markdown, with `/edit` on a computer or from
the menu on a phone, and starts a new one with the "+" on the notes page. `/delete` and
the same menu delete one. GitHub holds the only original, so each of these makes a commit
there and the site follows as after any push; nothing writes to the mirror. The endpoints are in
[notes/editing.py](notes/editing.py), all of them for the owner only and limited to
notes: those the site lists, and paths where a build would publish one.

- **No overwriting.** A save names the blob SHA of the text that was opened. If the
  note has changed on GitHub since, nothing is saved and the owner chooses between
  copying their text and loading the latest. A commit whose answer got lost is
  recognized by the SHA of its content.
- **New notes** live at their future address with `?new` until the site has them. The
  first save makes the file, so an abandoned one leaves nothing behind, and GitHub
  refuses it if the file exists by then. `new_note()` in
  [notes/build.py](notes/build.py) decides which paths are allowed: none that would
  stop a build or a checkout on Windows. [note-new.js](static/note-new.js) says the
  same while the name is typed, and keeps to the spelling of folders that exist,
  because Windows does not tell `Tools` from `tools`.
- **Deleting** names the blob SHA of the version the page shows, so a note that has
  changed since stays. Once GitHub has confirmed it, the note leaves the current
  index, so it is gone from the site without waiting for the sync; the next build leaves
  out the rest. Deletions and builds take turns, so none undoes another; only a build
  from a copy fetched just before can show the note again, until the next sync. Images
  stay in the repository, so bringing a note back from the Git history takes one file.
  Links from other notes lead to a 404.
- **No broken builds.** A text the site cannot render is refused, because one such note
  would keep every later change off the site.
- **Unsaved text** stays in the browser's local storage until it is saved or given up,
  so it survives a reload or the end of a session. Signing out deletes it, and
  reloads the site's other tabs so that none of them keeps or writes one.
- **Previews arrive unchanged.** The endpoints answer with `no-transform`: Cloudflare
  otherwise hides every address, such as `git@github.com`, in HTML, and its script
  shows them again only when a whole page loads.
- **Synced** means that the site's own index has the saved SHA. The editor asks every
  few seconds, and after five minutes says that the site has not caught up.

The site needs a token to write to the knowledge base. Create a fine-grained one at
[github.com/settings/personal-access-tokens](https://github.com/settings/personal-access-tokens/new):

1. Repository access: **Only select repositories**, `knowledge-base` alone.
2. Repository permissions: **Contents**, read and write. Nothing else.
3. An expiration date; the editor says so once the token no longer works.

Put it in `.env` beside `compose.yml` on the production host, as
`KNOWLEDGE_BASE_TOKEN=…`. The next deployment passes it on. Until then the editor
says that it is missing. Only the server uses the token; it never reaches a browser.

The text field is CodeMirror, bundled into `static/vendor/codemirror/` from
[scripts/note-source/](scripts/note-source/). Neither the site nor its tests need Node;
to change the source or update CodeMirror, run `npm ci && npm run build` there and
commit the result. Readers never download it.

## Daily Briefs

`external generator → POST /internal/briefs → JSON files → pages and public API`

Briefs are stored separately from the rebuildable notes: one
`YYYY-MM-DD.json` per date, `current.json` for the latest date and
`archive-index.json` for archive metadata. Writes are serialized with a file lock
and each file is replaced atomically, but the files are not one transaction.

Each brief has a page at `/<lang>/briefs/<date>`; `/<lang>/briefs` redirects to the
latest one, or shows the empty state.

### Retention

The site keeps today and the previous 13 days in `Asia/Singapore`, based on the
payload's `date`, not its upload time. Publishing outside this window, future dates
included, returns HTTP 400. Republishing replaces a date's content without
extending its retention, and an older backfill never moves the current pointer
backward.

Pages and APIs enforce the window on every read, so an expired brief is never
served even while its file remains. Each successful publish deletes expired files,
orphans included; there is no scheduled or manual cleanup. Corrupt archive metadata
makes publishing fail rather than discard it.

### Publishing API

`POST /internal/briefs` takes JSON and requires `X-DAILY-BRIEF-TOKEN` matching
`DAILY_BRIEF_PUBLISH_TOKEN`. The request body limit is 128 KiB in Flask and in the
Nginx publishing location.

Only strict schema v2 is accepted, and unknown fields are rejected. Exact fields,
limits and allowed values are defined in [briefs/schema.py](briefs/schema.py), with
examples in [test_daily_briefs.py](tests/test_daily_briefs.py).

| Result | HTTP response |
| --- | --- |
| Server token unset or empty | 404 |
| Missing or incorrect request token | 403 |
| Non-JSON content type | 415 |
| Invalid JSON/schema, expired date or future date | 400 with an `error` field |
| Body exceeds the configured limit | 413 |
| New date | 201 with `{"status":"created","date":"YYYY-MM-DD"}` |
| Existing date | 200 with `status` of `updated` or `unchanged`, plus `date` |

Nginx's WAF exception and compensating controls are documented in
[nginx-modsecurity/README.md](../nginx-modsecurity/README.md#security-notes).

### Generation Information

An item may carry `generation_info`, shown under "About this summary". Its shape is
in [test_brief_generation_info.py](tests/test_brief_generation_info.py). What the
values mean:

- `materials` records how each source was acquired. A webpage failure can coexist
  with a successful summary based on HN material. A recovered webpage keeps its
  final method and origin, with the original failure as the reason.
- `summary_sources` is what the model says it used, not verified attribution.
  `null` means not recorded; an empty list means no summary was produced.
- `generation.model` is the last model actually used. The optional
  `reasoning_effort` is the requested setting, not measured usage.
- Reasons are allowlisted public codes. Raw errors, prompts and provider responses
  stay in the generator's private audit.

Missing or `unknown` information is never inferred from other fields.

### Public Daily Brief API

These endpoints require no token and return published content only:

| Endpoint | Response |
| --- | --- |
| `GET /api/briefs` | `{"items":[...]}` with `date`, `generated_at`, `ai_items` and `non_ai_hot_items`, newest first; an empty archive returns `{"items":[]}` |
| `GET /api/briefs/latest` | Latest published schema v2 payload; its date may be earlier than today |
| `GET /api/briefs/YYYY-MM-DD` | Published schema v2 payload for that date |

Missing, invalid or unreadable detail payloads return HTTP 404 with
`{"error":"brief_not_found"}`. Writes return HTTP 405. Summaries are Chinese;
responses contain neither original article full text nor private generator
logs. Same-date content can change on republishing, so dated responses are not
immutable. Use the date and `hn_item_id` together to identify an item.

## Server Status

`GET /api/server` feeds the homepage's server sheet and answers `401` without the
owner's session. [server_status.py](server_status.py) gives this public-facing
container no control over Docker:

- Memory, CPU and disk are the host's own, as any container sees them.
- The container list comes from the event stream of
  [Dozzle](../nginx-modsecurity/README.md#security-notes), which is internal to
  Dozzle: recheck it when upgrading.
- Container memory comes from the host's cgroup files, mounted read-only at
  `/host/cgroup`.

Without Dozzle the page still shows the server's own numbers. A new container must
be added to `CONTAINERS`.

## Frontend

The site uses no CSS or JavaScript framework. [base.html](templates/base.html) and
[_site_topbar.html](templates/_site_topbar.html) own the shared shell.

- Use the color tokens of [theme.css](static/css/theme.css) instead of literals; a
  test enforces this.
- [base.html](templates/base.html) loads only what every page needs. A page adds its
  own styles and scripts in its `extra_styles` and `script` blocks.
- Lay out pages with grid or flexbox in the component's stylesheet, not utility
  classes. `--page-gutter` in [style.css](static/css/style.css) is the one side
  margin; page shells add none of their own.
- Keep page links and disclosures usable without JavaScript; only the mobile menu
  needs a script to open.
- Reference assets with `asset_url(...)`, which appends the file's mtime. URLs inside
  CSS are not versioned, so load stylesheets from templates rather than `@import`.
- UI text lives in [i18n.py](i18n.py). Notes and brief summaries keep their own
  language.
- The PingFang UI subset is preloaded, with the full font as fallback.
  [build_pingfang_ui_subset.py](scripts/build_pingfang_ui_subset.py) only lists the
  characters the interface uses; the `.woff2` is then built by hand with `pyftsubset`.

## Running and Testing

Run these commands from the repository root with Docker Compose available:

```bash
docker compose -f compose.yml -f compose.dev.yml build web-app
docker compose -f compose.yml -f compose.dev.yml run --rm --no-deps -T web-app pytest -q
docker compose -f compose.yml -f compose.dev.yml run --rm --no-deps -T web-app ruff check .
docker compose -f compose.yml -f compose.dev.yml run --rm --no-deps -T web-app ruff format --check .
```

These commands build and check the application without starting the full stack.
Tests isolate owner, note and brief data from development state; see
[tests/conftest.py](tests/conftest.py). Ruff targets Python 3.12 and uses its stable
default rule set. CI adds coverage and full runtime checks; see
[workflow documentation](../.github/workflows/README.md).

A complete first-time local stack setup guide is still missing. Starting the
whole stack also requires TLS material and source synchronization; the commands
above do not perform those steps.
