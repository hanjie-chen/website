# Web App

Flask application for the personal dashboard, the knowledge base's notes, Daily
Brief pages and APIs. The knowledge base is mirrored by
[articles-sync](../articles-sync/README.md); this service imports and renders it.
Daily Briefs are generated externally and submitted through an authenticated
publishing endpoint.

## Code Map

| Entry | Responsibility |
| --- | --- |
| [app.py](app.py) | Routes, authentication, page context and template helpers |
| [owner_auth.py](owner_auth.py) | Owner enrollment, WebAuthn verification and browser sessions |
| [server_status.py](server_status.py) | Server and container numbers for the owner's homepage |
| [config.py](config.py) | Environment configuration |
| [models.py](models.py), [db_health.py](db_health.py) | Note metadata and deployment-time database assessment |
| [import_notes.py](import_notes.py) | Note discovery, titles and dates, incremental import and deletion cleanup |
| [markdown_render_scripts.py](markdown_render_scripts.py), [custom_md_extensions/](custom_md_extensions/) | Markdown rendering, nested blocks, image paths, links between notes, GitHub alerts and long table cells |
| [note_views.py](note_views.py), [navigation.py](navigation.py) | Localized note views, TOC, note links, category tree and breadcrumbs |
| [daily_briefs.py](daily_briefs.py) | Brief validation, JSON storage, current pointer and archive index |
| [daily_brief_cleanup.py](daily_brief_cleanup.py) | Optional one-off retention cleanup |
| [i18n.py](i18n.py) | Supported languages, UI translations and language-aware URLs |
| [templates/](templates/), [static/](static/) | Jinja pages, styles and browser scripts |
| [scripts/](scripts/), [tests/](tests/) | Maintenance helpers and automated checks |

HTML pages use `/zh/` and `/en/` prefixes. `/` chooses a language from the
`preferred_language` cookie, then `Accept-Language`, then `zh`. The cookie holds
the language of the last page opened, so the language switch is a plain link to
the same page under the other prefix. Pages a script fetches do not count. API
and internal routes have no language prefix. See `app.py` for the complete route list.

## Configuration

Settings are read at import time by `config.py`. Docker Compose supplies the
runtime mounts and overrides; see [compose.yml](../compose.yml) and
[compose.dev.yml](../compose.dev.yml).

| Variable | Default / purpose |
| --- | --- |
| `SOURCE_ARTICLES_DIRECTORY` | `/articles/src`: synchronized Markdown and assets |
| `RENDERED_ARTICLES_DIRECTORY` | `/articles/rendered`: generated HTML and copied assets |
| `SQLALCHEMY_DATABASE_URI` | `sqlite:///project.db`: note metadata in the Flask instance directory; development Compose uses `project_test.db` |
| `DAILY_BRIEF_DATA_DIRECTORY` | `/daily-briefs/data`: published briefs and their index/pointer |
| `REIMPORT_ARTICLES_TOKEN` | Unset by default; enables authenticated note reindexing |
| `DAILY_BRIEF_PUBLISH_TOKEN` | Unset by default; enables authenticated brief publishing |
| `APP_ENV` | `production`; `development` or `dev` enables `/debug` and clears rendered output before each note import |

If `APP_ENV` is absent, `FLASK_ENV` is used before the production default.
Production runs Gunicorn; development Compose mounts the source and runs Flask
with debug enabled. Keep development imports away from production data volumes.
Host initialization, deployment and health checks are documented in
[scripts/deploy/README.md](../scripts/deploy/README.md).

## Owner Passkeys

The site has one owner. There is no public signup, password or email fallback.
Signing in adds the owner's name and server to the [homepage](#homepage); every
other public page renders the same HTML for every reader. The same sign-in opens
the Dozzle log panel at `/web-log/`. Publishing and reindexing still require their
own tokens.

### First enrollment, additional devices and recovery

Run this in the website checkout on the production host over SSH, in a private
terminal. Do not send the output to CI logs, chat or a ticket.

```sh
docker compose exec -T web-app flask auth enroll
```

Open the printed URL in a new tab within ten minutes. Anyone with the link
can enroll a credential. The secret is in the URL fragment, which the home
page removes and submits in a same-origin JSON request when you save a name.
Requesting registration options consumes the grant. Finish within five minutes.
Running the command again supersedes earlier console links and unfinished
registrations started with those links. Once a key exists,
the ordinary command refuses to issue a link.

After saving the first passkey, sign in and add an independent backup from
Settings → Account → Passkeys. To use an iPhone from a PC, choose another device
in the browser's passkey prompt and scan its QR code. Adding or deleting a key
in Settings requires fresh verification. Deleting a key revokes its sessions. The site
will not delete the last key. Removing a registration from the website does
not erase the corresponding credential from a password manager.

If the new device cannot use an existing key, authorize one additional
registration from the server terminal and open the link on that device:

```sh
docker compose exec -T web-app flask auth enroll --add
```

This requires an existing key on file. The link has the same time limits
as first enrollment. It preserves all registered keys and active sessions.
Sign in separately with the newly saved passkey.

If all keys must be replaced, run `flask auth enroll --recover` instead. This
immediately revokes sessions and cancels pending requests. The server accepts
old keys until registration succeeds, then replaces all of them and revokes
their sessions. Add a backup again.

Only recovery allows a password manager to overwrite an existing passkey
for this account. This can happen before the server receives the new key.
If registration is interrupted and you cannot sign in, run
`flask auth enroll --recover` again to get a fresh link.

### Sign-in and session lifetime

- Desktop: type `/login` and press Enter. The slash writes in place of the
  brand name, beside the moon. Any beginning of the command is enough: the rest
  shows in muted text, Tab or the right arrow fills it in, and Enter runs it.
  Anything else is answered on the same line. If the server confirms you are
  already signed in, that is the answer too, with no passkey prompt and no
  change to the session. Escape or clicking outside dismisses it.
- Touch: hold the menu button for 550 ms (the settings control on wide screens),
  then tap **Sign in** on the Account row. On a narrow screen a keyboard user can
  also press Shift+Enter on the menu button. Holding always opens the panel and
  rechecks the session. When already signed in, the row offers **Passkeys** and
  **Sign out** instead, and a stale **Sign in** button switches to them when
  tapped, with no passkey prompt.
- A normal menu click while signed out never reveals the login action. No
  browser preference survives logout. Once signed in, use Settings to manage
  keys or sign out. Always sign out before leaving a shared machine.
- The site is a personal dashboard to open from anywhere, so session length
  follows whose device it is. A passkey on the owner's own device keeps a long
  session; scanning the QR code with a phone is for an unfamiliar computer and
  keeps a short one.
- A `platform` response gets a 30-day inactivity limit and a 90-day absolute
  limit. Other or absent attachment values, including typical phone-assisted
  sign-ins on a PC, get a fixed 24 hours. The browser reports attachment per
  sign-in. It is an unsigned hint, not proof of device ownership or QR use.
  Server-side expiry applies even if the browser keeps its cookie.

### Authentication boundary

[passkeys.js](static/passkeys.js) reads `GET /auth/session` on page load.
A valid session read refreshes activity and returns the owner's key names and
creation dates. Keep `/auth/*` out of shared caches. Responses use
`private, no-store`. Auth cookies are host-only, Secure, HttpOnly and
SameSite=Lax, so the owner stays signed in when a link elsewhere opens a page;
cross-site POST and embedded requests still go without them, so a GET must never
change anything that matters. They are sent to the whole site because Nginx passes them to
`GET /auth/owner` to guard the
[log panel](../nginx-modsecurity/README.md#security-notes): it answers `204` to the
signed-in owner, `401` to anyone else, and also refreshes activity. Private data must
require a verified server session: a route calls `owner_signed_in()` and answers with
`private, no-store`. Hiding a control in the browser does not protect an endpoint.
Same-origin scripts, including any HTML in the owner's Notes, are trusted.

Auth endpoints reject percent-encoded paths to keep routing consistent with
Cloudflare's exact path match. The check uses the raw URI supplied by Gunicorn
or Werkzeug and ignores the query string. Missing raw URIs also return 400.

The JSON POST endpoints under `/auth/` check the exact Origin. Registration
and assertion challenges are short-lived and bound to a browser cookie.
The server checks the RP ID, origin, challenge and user verification. The
assertion purpose and deletion target are fixed before the prompt. Actions
started in Settings also require the initiating session. A new prompt in another tab can
supersede the current one.

Production uses `https://hanjie-chen.com` and `/app/instance/owner.sqlite`
inside the persistent `webapp_instance` volume. Back up this file separately
from rebuildable Notes. It stores public keys, session and grant digests and
pending ceremonies. Development uses `https://localhost:8444` with trusted
local TLS and `owner-dev.sqlite`. Use the development Compose overlay for
its CLI. The credentials and databases are independent.

## Note Pipeline

`articles-sync → POST /internal/reindex → import/render → SQLite + HTML → pages`

The site is the owner's window onto the
[knowledge base](https://github.com/hanjie-chen/knowledge-base): every note is
published, drafts included, and the knowledge base's own README defines how notes
are organized. This service alone decides what counts as a note. Notes live at
`/<lang>/notes`, `/<lang>/notes/<id>` and `/<lang>/notes/category/<path>`; ids are
assigned at import, so a moved note gets a new id. Infrastructure names that
predate notes (the `articles-sync` service, its volumes and environment
variables, and `/rendered-articles/`) are kept.

SQLite stores note metadata; generated HTML and copied assets live separately.
Note pages require both. The website has no public note JSON API. Note Markdown
is trusted repository content: rendered HTML is inserted into templates without
HTML sanitization. This pipeline is not an upload interface for untrusted
Markdown.

### Source Format

Every `.md` file is a note except:

- `README.md`, `AGENTS.md` and `CLAUDE.md`, which guide people and agents;
- files under hidden folders, `__template__`-style folders, and the `resources/`
  and `images/` folders that hold a note's images.

A note's path is its classification: its folder is its category. Its title is
its first `# heading` outside code blocks, which leaves the body and becomes the
page title; a note without one is titled by its file name. The body's outline
therefore starts at `##`. Front matter is optional and only `RolloutDate` is read,
as the date the owner wrote the note:

````markdown
---
RolloutDate: 2026-01-01
---

# Example note

## First section
````

The updated date is the date of the last commit that touched the file, read from
the mirror's full git history; notes without history show no updated date.
Relative image paths resolve against the note's folder, whose `images/` and
`resources/images/` folders are copied next to the rendered HTML.
Links to other notes (`../ssh/client-guide.md`, or `/tools/git/commands.md` from
the root) render as `/notes/path/<path>` and the note page points them at the
target's current id; links to notes that are gone keep that path and return 404.

Lists nest by the item's own text column, as in Typora and GitHub (two columns
after `- `, three after `1. `), so a code block, paragraph or sublist written at
that column stays in its item. A list may follow a paragraph without a blank line,
if it is bulleted or starts at 1. Fenced code also works inside quotes.
[nested_block_extension.py](custom_md_extensions/nested_block_extension.py)
adapts this to Python-Markdown, which nests by fixed steps of four.

Notes have one language: `/en/` switches the interface, not the note.

See [import tests](tests/test_import_notes.py) for accepted formats and edge
cases. Markdown extension configuration lives in
[markdown_render_scripts.py](markdown_render_scripts.py); math uses local KaTeX
through [math-render.js](static/math-render.js).

### Reindex Authentication

`POST /internal/reindex` requires `X-REIMPORT-ARTICLES-TOKEN` matching the web app's
`REIMPORT_ARTICLES_TOKEN`. The sync service must use the same secret.

- Unset or empty server token: HTTP 404.
- Missing or incorrect request token: HTTP 403.
- Completed import: HTTP 200 with `{"status":"ok"}`.

This credential is separate from the Daily Brief publishing token. The
`/internal/` prefix does not itself provide network access control.

### Rebuild Behavior

- Production imports skip existing canonical HTML when the source hash is
  unchanged. Missing HTML is regenerated. The hash includes `RENDERER_VERSION`
  from [markdown_render_scripts.py](markdown_render_scripts.py): bump it whenever a
  renderer change alters HTML for unchanged Markdown, and the reindex that ends
  each deployment re-renders every note.
- An import saves its progress only at the end, so a request cut short starts
  over. Gunicorn's `--timeout` in the [Dockerfile](Dockerfile) leaves room for
  re-rendering every note, which takes about 30 seconds.
- Development imports clear the rendered tree before rebuilding it.
- Source files no longer discovered are removed from the note database and
  their generated HTML is deleted. Verify the source tree before reindexing;
  an empty scan can remove existing note records.
- [scripts/init_db.py](scripts/init_db.py) **drops and recreates database tables**
  before importing notes. It can change note IDs and is not a routine
  rerender command. Deployment safeguards are described in the deploy guide.

## Daily Briefs

`external generator → POST /internal/briefs → JSON files → pages and public API`

Briefs are stored separately from the rebuildable note database. Storage uses
one `YYYY-MM-DD.json` payload per date, `current.json` for the latest date and
`archive-index.json` for archive metadata. Writes are serialized with a file lock;
each file is replaced atomically, but the files are not one database transaction.

Same-date publishing replaces that date's content; older backfills join the
archive without moving the current pointer backward. Retention is a rolling
14-calendar-day window in `Asia/Singapore`: today and the previous 13 days,
based on the payload's `date`, not its upload time or `generated_at`. Publishing
dates outside this window (including future dates) returns HTTP 400. Republishing
does not extend a date's retention.

Each brief has a page at `/<lang>/briefs/<date>`. `/<lang>/briefs` has no page of
its own: it redirects to the latest brief, or shows the empty state when the
window holds none.

Pages, homepage links and public APIs enforce this window on every read, even
if no new brief is uploaded or physical cleanup is delayed. Reads use the
pointer/index or an exact date file, with no fallback directory scan. Expired
detail URLs return HTTP 404; an expired current brief produces the empty state.

Successful publishing also cleans expired files and refreshes the archive index
and current pointer under the same file lock. Cleanup scans canonical dated
filenames to also remove expired orphan files and legacy future-dated files;
unrelated files are left alone. Corrupt archive metadata causes cleanup to fail
rather than discard metadata.

There is no scheduled cleanup service. When publishing pauses, expired files may
remain on disk but are never served; the next successful publish removes them.
Without new uploads, the stored brief count does not grow.

For an optional one-off cleanup using the deployed application image:

```bash
docker compose run --rm --no-deps -T web-app python -m daily_brief_cleanup
```

Cleanup deletes expired JSON payloads permanently from the active volume. Backups
and the external generator's own storage are outside this retention policy.

### Publishing API

`POST /internal/briefs` takes JSON and requires `X-DAILY-BRIEF-TOKEN` matching
`DAILY_BRIEF_PUBLISH_TOKEN`. The request body limit is 128 KiB in Flask and in the
Nginx publishing location.

Only strict schema v2 is accepted: `date`, timezone-aware `generated_at`,
`timezone: "Asia/Singapore"`, and `ai` / `non_ai_hot` sections. Items contain
summary, source/discussion links, counts, selection basis and content status.
Optional `generation_info` records per-source acquisition, model-declared summary
sources and the generation outcome. The retired `provenance` field is rejected.
Unknown fields are rejected. Exact fields, limits and allowed values are defined in
[daily_briefs.py](daily_briefs.py), with examples in
[test_daily_briefs.py](tests/test_daily_briefs.py).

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

`generation_info` is an optional additive schema v2 item field. Its exact shape is:

```json
{
  "materials": {
    "webpage": {"status": "success", "method": "direct", "origin": "original", "reason": "none"},
    "hn_post": {"status": "empty", "reason": "none"},
    "hn_comments": {"status": "success", "reason": "none"}
  },
  "summary_sources": ["web_body", "hn_comments"],
  "generation": {"status": "success", "model": "provider/model-id", "reason": "none", "reasoning_effort": "medium"}
}
```

- Acquisition distinguishes `success`, `empty`, `failed`, `not_attempted`,
  `not_needed` and `unknown`. A webpage failure can coexist with a successful
  summary based on HN material. A recovered webpage retains its final method and
  material origin, with the original failure reason as recovery context.
- `summary_sources` contains unique model-declared source codes: `web_metadata`,
  `web_body`, `hn_post`, `hn_comments`. It is not the input material inventory or
  independently verified attribution. `null` means usage was not recorded; an
  empty list records no sources used for a summary that was not produced.
- Generation distinguishes `success`, `insufficient`, `failed`, `not_attempted`
  and `unknown`. `model` is the actual last model identifier, or `null` if not
  recorded. Reasons are allowlisted public codes; raw errors, prompts and
  provider responses remain in the generator's private audit.
- The public reason `archive_unavailable` means archive recovery found no usable
  capture. Failed Wayback retrieval shows "未找到可用存档" / "No usable archive
  found"; historical `unknown` reasons continue to show that no reason was recorded.
- The public reason `response_too_large` means the downloaded response exceeded
  the retrieval size limit. It displays "原文超过获取大小上限" / "Source exceeds
  retrieval size limit". It does not indicate summary failure; HN material may
  still support a summary. Historical `unknown` reasons are not inferred.
- Optional `generation.reasoning_effort` records the requested configuration for
  that summary call: `none`, `minimal`, `low`, `medium`, `high` or `xhigh`.
  Missing or `null` means unrecorded and is not displayed; historical payloads
  are never assigned a default. It does not measure actual reasoning usage.

The "About this summary" disclosure shows acquisition, model-reported summary
sources, generation (including recorded reasoning effort) and the existing
selection basis, using `generation_info` when present. Items without it show only
selection basis; missing diagnostics are never reconstructed from
`content_status` or other item fields.

Readers and publishers accept schema v2 items with or without `generation_info`.
Stored payloads containing the retired `provenance` key must be cleaned before
deploying this strict schema; normal reads and publishes do not migrate them.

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

## Homepage

The homepage is a personal dashboard: the interface between the site's owner
and their personal system. It is a place to glance at, not a page to read, and
not an introduction to the site. Everyone gets the same page with the public
Daily Brief; signing in adds the owner's name and a report to the greeting, and
the server below the brief.

Visitors are guests and get a time-of-day greeting. The owner is greeted by the
system that looks after things for them, so after the hello it says how things
are: all is well, the one thing that is wrong, or how many things need a look.
It only speaks of what it has checked, so it says so when it cannot see the
server or the containers. It leaves out the brief, whose sheet already says
whether it arrived. A later module that can need attention reports here too.

The report is there to spare the owner a judgment. Figures such as 446 MB free
leave them to work out whether that is fine; "all is well" has already done it,
and the sheet below keeps the details for when they want them. A new module
should likewise give its conclusion first.

The report speaks up for one reason only: something needs the owner now. What has
already recovered, or what they know already, is not repeated to them, or they
would stop listening before it matters. The price is accepted: a container that
crashes at night and recovers leaves only a quiet note on the server sheet.

A module belongs here only when the system has something to hand the owner, or
something the owner needs to know or act on. Navigation covers everything else.
Add modules as the system grows, one at a time, never to fill the page. For
direction only, not as planned work: the owner might later leave ideas here,
let agents claim the ones they can do, and be reminded of the ones only the
owner can do, such as writing down their own experience.

What a module looks like follows from how the owner uses it, so settle that
first and do not copy the look of another module:

- **Read**, like the brief: help them decide what is worth opening, then step
  back once it has been read.
- **Glance**, like the server: answer "is it fine?" at once, with the details below.
- **Act**, for things waiting on the owner: let them deal with it right there.
  Nothing of this kind exists yet, and no empty place is kept for it.

Considered and left out, because the owner either does not need them or knows
them already: visitor statistics, a log of what the system did (syncs, deploys,
a brief published), and live log lines, network rates, uptimes or history curves
for the server. The full logs are one click away in Dozzle.

Each component keeps its place whatever its state; something that needs
attention turns amber where it stands and never moves. Each kind of thing has a
sheet of its own; several of one kind, such as two servers, share a sheet.

- **Brief**: the first item of each section of the current brief. A title opens
  the brief at the name of its section, where that item comes first. Titles go
  quiet once [brief-opened.js](static/brief-opened.js) finds that day opened in
  this browser. Without a brief in the window it says so and links nowhere.
- **Server** (signed in only): free memory, disk and CPU, with a band showing
  what holds the memory. Each name below it carries its own amount, because the
  names cannot stand under stretches of such different widths; pointing at a
  name lights up its stretch. Swap appears, in amber, once half of it is used;
  memory and disk turn amber at 90%. A container turns amber when it is not
  running, when its health check fails, or while it has been back for less than
  ten minutes after a restart, so one that keeps crashing stays amber. After that
  the restart, which may be a reboot of the server, stays as a grey note until 24
  hours have passed. A deployment replaces containers, so it does not count.

Whatever is amber here is what the greeting reports, and the other way round.

A homepage may stay open all day. [home-refresh.js](static/home-refresh.js)
fetches the page again when the reader returns to it, and every ten minutes while
it stays in view, and replaces the greeting, the date or the brief if it changed.

[server-status.js](static/server-status.js) reads `GET /api/server` when the page
opens and every five seconds while it is visible. The endpoint answers `401`
without the owner's session, and the page then reloads without the server.

[server_status.py](server_status.py) gives this public-facing container no
control over Docker. Memory, CPU and disk are the host's own, as any container
sees them. The container list comes from the event stream of
[Dozzle](../nginx-modsecurity/README.md#security-notes), which is internal to
Dozzle: recheck it when upgrading. Container memory comes from the host's cgroup
files, mounted read-only at `/host/cgroup`, and counts what processes hold;
Docker's own figure adds file cache that the system takes back when needed.
Without Dozzle the page still shows the server's own numbers, says that container
status is unavailable, and lets the band tell only used memory from free: the last
container figures would not match the current total. A new container must be added
to `CONTAINERS`.

## About

The About page is the personal system's outward window, for anyone who lands
on it. It is not a hiring page: no résumé, avatar, skill cards or status pills.
It is one narrow reading column, with the name in the greeting's size and
place and a one-line tagline below, then one sentence on the site and one line each for Home,
Daily Brief and Notes (linking to those pages), then the source repositories and
an email address. Each thing is said once; the repositories stand in for a
projects section and a GitHub profile link. The copy was written with the owner
and lives in `about.*` in `i18n.py`; change it only with the owner.

## 404 Page

Unknown HTML paths render inside the site shell, in the language of their
prefix (the default language when the prefix is missing or unsupported). The
page borrows one scene from the 7.1 event art: the brand's moon, risen and
full, with an auspicious cloud drifting across it. The cloud is cut from the
page colour and outlined in the moon's; it drifts only when reduced motion is
off. Below it, one sentence says nothing is here, one link leads home, and a
faint "原神！启动！" in the owner's words closes the page. API routes keep their
JSON 404 bodies.

## Frontend Maintenance

- [base.html](templates/base.html) and [_site_topbar.html](templates/_site_topbar.html)
  own the shared shell. The site uses no CSS or JavaScript framework:
  [theme.css](static/css/theme.css) defines every site color as a role-named
  token (see [Color and Themes](#color-and-themes)),
  [base.css](static/css/base.css) is the browser reset and page shell,
  [style.css](static/css/style.css) provides the navigation, About and 404 styles,
  and page-specific styles extend them. Use tokens from `theme.css` instead of
  color literals in component styles, including Pygments syntax colors in
  [pygment-style.css](static/css/md-css/pygment-style.css); a test enforces
  this. Lay out pages with CSS grid or flexbox in the component's stylesheet
  rather than utility classes. [site-nav.js](static/site-nav.js) drives the
  mobile navigation menu and closes it and the settings panel on an outside
  click, Escape or tabbing away.
- Pages share one side margin, `--page-gutter` in `style.css`: the top bar's
  padding plus its shell's, so text starts under the moon and ends under the
  menu button. Page shells add no side padding of their own. Below 768px, note
  code blocks reach both screen edges while their content starts on the text's
  line; a code block inside a list or quote keeps to that text's column.
- A code block's copy control straddles its top border, so it covers no code and
  adds no row. It appears on hover, and stays visible on touch screens.
- Note text is 1.125rem (18px) from 768px up, where dense Chinese strokes read
  too small at 1rem and about 41 characters fill the 46rem line. Phones keep
  1.02rem. Code blocks and inline code scale with it.
- Note headings stand out by ink before marks: prose, lists, tables and code
  spans use `--text-soft`, headings `--text-strong`. A `##` adds a solid line
  across the column, a `###` has none, so a part of a section never reads as a
  new one.
- A quote (`>`), whether outside text or an aside, is one separate block: a sheet
  slightly lighter than the page (`--surface-quote`) with a short amber mark at
  its first line. Code blocks are framed and heavier, so the two stay apart.
  A quote inside a quote has two amber corners instead of its own sheet.
  GitHub alerts (`> [!note]` and the other four) are asides too: they render as
  plain quotes, without a label.
- An image is mounted on a 6px paper margin (`--surface-image-mat`) that keeps it
  apart from the page in both themes. Notes may scale an image with Typora's
  `zoom` style; the renderer passes the factor on as `--zoom`, so the margin stays
  the same width.
- A table opens with a pale yellow header bar, whose text is dimmer than a section
  title, and its cells are inset to match. Hairlines separate the rows and a
  firmer rule closes it. It is as wide as its content needs, and from 768px up
  its first column stays on one line. Below 768px its text is 14px, and longer
  cells, marked `is-long` by
  [long_cell_extension.py](custom_md_extensions/long_cell_extension.py), wrap down
  to about seven Chinese characters a line. A table still too wide scrolls
  sideways while its first column stays put; short cells never break inside a
  phrase.
- A note opens with two lines: its folders and the date it last changed, set
  small, then its title, so the title runs straight into the text. Folder pages
  read in the same order. Below 768px the first line never wraps: the server
  keeps the nearest folders that fit (`phone_trail_start`) and folds the rest
  into a `…` link.
- From 860px up with a pointer, a note's top bar scrolls away with the page and
  only the moon stays ([reading-topbar.js](static/reading-topbar.js) reports the
  scroll, `article-details.css` does the rest). It leaves with the page instead
  of fading later, because a bar that fades uncovers the text it was hiding.
  Over the first wheel notch (100px) the note itself lags 29px behind the
  scroll, so the notch clears the bar and stops with the line above the title
  beside the moon. The pointer at the top of the screen, keyboard focus, the
  command line or an open settings panel brings it back; scrolling up a little
  does not, because rereading a few lines is still reading. The contents list
  stays, as it belongs to the note, but dims until the pointer or keyboard focus
  reaches it.
- On phones (768px and below) the text starts where the moon stands, so the
  whole top bar scrolls off with the page. Scrolling back about four lines and
  resting brings it back. An open menu, the command line or keyboard focus keeps
  it there.
- A note's contents list sits to its right from 1100px up: the left side means
  the place in the knowledge base, the right side the place in the note. It lists
  the two highest heading levels the note uses, whichever they are, and never
  expands or collapses: only the pine chevron moves, sliding down one column to
  the section being read, with no track or frame around the list. Deeper
  headings get ids but no entry. Both levels share one size, set apart by
  indentation and color. The side list has no visible label.
- From 860px to 1100px, a portrait monitor's width, a pointer device gets the
  contents as a rail of dashes halfway down the right edge: long and short for
  the two levels, pine for the section being read. Dashes near the pointer grow
  in a wave, and the one under it shows its title and jumps on click. A panel
  with the whole list was tried and covered the text.
- Narrower screens, and touch screens below 1100px, get a round button in the
  bottom right corner, within the thumb's reach and clear of the top bar. It
  leaves while the page moves and returns once it rests after scrolling back a
  little, at the top or at the end: phones spend a tap on a gliding page on
  stopping it, so a button shown then would miss its first tap. It opens the list as a sheet from the bottom edge, a native
  popover, so it opens without JavaScript and closes on an outside tap or
  Escape; choosing a section closes it too.
- UI translations live in `i18n.py`. Switching the page language translates the
  interface only: notes and Daily Brief summaries keep their own language.
- Use `asset_url(...)` for direct template references to site assets. It appends
  integer-second file mtime, not a content hash. CSS-relative font/image URLs
  are not automatically versioned. Load shared `style.css` through `base.html`;
  do not re-import it with an unversioned CSS URL. Cloudflare cache policy is
  managed separately.
- Note math, code-copy, TOC and image-preview behavior belongs to the scripts
  loaded by [note_details.html](templates/note_details.html). The brief date
  dock and opened-day hints are loaded by [brief_detail.html](templates/brief_detail.html).
  Brief items place the "About this summary" disclosure beside source and discussion
  metadata, with its contents below that row. Material sources, statuses and
  retrieval notes align in an indented group; notes wrap below the status on
  narrow screens. It uses native `details` / `summary`.
  Keep page links and disclosures usable without JavaScript; the mobile
  navigation menu needs `site-nav.js` to open, and the theme row stays hidden
  without scripts while the page follows the system theme.
- The passkey dialog ([_passkeys_dialog.html](templates/_passkeys_dialog.html))
  takes the settings panel's surface: a title with a quiet close control, one
  status line under it in the site's voice, the view's content, then at most
  one primary action filled with pine. Signing in goes straight to the device's
  own prompt, and success reloads the page. The dialog opens only when a sign-in
  fails, to say why and offer a retry (none when the browser has no passkeys).
  Cancelling, which browsers do not tell apart from a timeout, shows nothing.
  After a first enrollment the dialog offers to sign in.
  Removing a key asks once more in place, in the danger color, instead of a
  browser confirm. Below 560px the dialog rises from the bottom edge.
- Account actions in Settings and the mobile menu are one more settings row,
  written like the language and theme rows: an Account label and quiet text
  options, Passkeys / Sign out once signed in, or Sign in alone after the hold.
  Short visible labels keep the full action as their accessible name.
- Brief detail pages recognize roundup summaries by structure: an introduction,
  a blank line, and two or three `- name：description` lines. Recognition does
  not depend on introductory wording. Matching summaries use the existing list
  layout; other summaries remain plain text. All summary text is HTML-escaped.
- Font configuration lives in [font.css](static/font/font.css). The PingFang UI
  subset is preloaded; full fonts provide fallback coverage.
  [build_pingfang_ui_subset.py](scripts/build_pingfang_ui_subset.py) extracts
  characters from templates and Chinese translations into a `.txt` file; it
  does not generate the `.woff2` font. A reproducible font-build command is not
  currently documented in this repository.
- Notes pages put the knowledge base's top-level folders in a sidebar and what a
  folder holds beside it: `/notes` lists the most recently updated notes with
  their folders, and a folder page lists its subfolders (with note counts), then
  its own notes. The sidebar never unfolds, so nothing is listed twice; it marks
  the top-level folder you are in, and the trail before the title tells the
  rest. Folders and breadcrumbs use the knowledge base's own folder names.
  Opening a folder replaces only the right column: the page carries every view
  in a `<template>`, and [notes-directory.js](static/notes-directory.js) swaps it
  in and updates the address. Every address is also served as a full page, so
  reloading, new tabs and pages without JavaScript work. The right column always opens with one large title
  in the same place (the index's "recently updated" or the folder's name, with
  its ancestors set small before it on the same line), so moving between the
  index and any folder changes only the list. A top line closes each list. A pine chevron marks the current folder,
  shows at 70% on a hovered one, and slides in beside a hovered or focused row,
  hanging outside the text so nothing shifts. It is a 2px SVG mask rather than
  borders, which browsers round down to whole pixels. Below 768px the sidebar is replaced by a folded copy
  of its folders (native `details`), whose summary is set like the labels, and
  rows keep only their hover fill.
- A brief is a reading page in the same 46rem column as a note, and every line
  shares that column's edges. Its date uses the page-title size of the homepage
  and notes (1.75rem, bold) but sits centered between steps to the nearest older
  and newer brief: a date is a position in a sequence, not the name of a place.
  Once it scrolls under the top bar, [brief-date-dock.js](static/brief-date-dock.js)
  shows the same date in the bar's center, so the date seems to rise into the
  bar; keep the two centered and worded alike. Jumping to another day is rare,
  so the 14 retained days wait folded behind the date, which is the summary of a
  native `details`. In that strip pine marks the day being read, a day without a
  brief keeps its place as a faint number that leads nowhere, and
  [brief-opened.js](static/brief-opened.js) subtly dims days whose page has been
  opened in this browser. That is not reading progress: it uses local storage
  shared across languages, keeps at most 14 date keys, and does not sync across
  devices. Sections are the only ruled divisions (a small bold label and its
  item count above one line); items are set apart by space. Everything works
  with JavaScript or storage disabled.

## Color and Themes

Pages should stay calm to read for long stretches, so most of each page uses
quiet neutrals and personality lives in a small accent.
[theme.css](static/css/theme.css) is the only place colors are defined.

### Base Palette

Backgrounds, surfaces, text and borders use warm neutrals with no hue of their
own: warm paper in light mode, warm charcoal in dark mode. They favor long
reading, and because they lean toward no hue, an accent can change without
retuning them.

| Role | Light | Dark |
| --- | --- | --- |
| Background (`--bg`) | `#f7f5f0` | `#1c1b19` |
| Body text (`--text`) | `#2a2925` | `#e3dfd6` |
| Secondary text (`--text-muted`) | `#6a665e` | `#a29d92` |
| Code background (`--code-bg`) | `#f0ece3` | `#2a2824` |

Body and secondary text meet WCAG AA (4.5:1) on every surface in both themes.
Syntax comments and `--text-faint` separators are the deliberate exceptions.

### Accents

The two accents come from the Genshin Impact 7.1 event screens: the amber
challenge-record bar and the pine-green night scenes, adjusted to stay legible
on both backgrounds.

- **Amber** (`--accent-*`, `#9a5f0e` / `#e3a548`) marks content worth noticing:
  the brand mark, links and their underlines, the short mark that opens a quote,
  highlighted labels, and the hover fill of note rows, which are links.
- **Pine** (`--current-*`, `#2e6b5e` / `#72b8a6`) marks where you are and what
  responds to you within a page: the chevron on the current folder, on the
  section being read in a note's contents and on hovered rows, hover feedback on
  cards, focus rings, and the fill of a dialog's one primary action.

The top bar keeps a single color, the moon. Its current page shows in bold with
a neutral rule, and its controls hover with a neutral fill.

Choose by role rather than looks: text that leads somewhere or deserves
attention takes amber, and state takes pine. Danger and success colors carry
fixed meanings and stay independent of both accents. Code uses One Light and One
Dark syntax colors. To try another accent, change only the two accent
token groups in `theme.css`.

The brand mark is the full moon from the same event art. In dark mode it glows;
on light paper it is gilded (`#b8781c`) with a thin halo ring instead, the way
the event screens use glows at night and gold outlines on paper (`--moon-*`
tokens). The browser icon [moon.svg](static/icon/moon.svg) follows the
browser's own light or dark mode, with [moon.ico](static/icon/moon.ico) as the
fallback for browsers without SVG icons. The ICO link declares `sizes="32x32"`
only: listing 16x16 gives Chromium an exact match for its tab icon, so Chrome and
Edge would show the light-only ICO in dark mode too.

### Theme Switching

Each token holds `light-dark(light, dark)` values. Pages follow the system
theme; `data-theme="light"` or `"dark"` on `<html>` overrides it. Language and
appearance are rarely changed, so they sit behind one quiet settings button at
the end of the top bar (a native `details` panel; the mobile menu shows the
same rows). Each row lists its options and marks the current one in bold. In
the theme row ([theme-switcher.js](static/theme-switcher.js)), Light and Dark
pin a theme in `localStorage["theme"]` and Auto clears it to follow the system,
so a pinned theme survives the system's own day and night switch. An
inline script in `base.html` applies the saved choice before first paint.
Browsers without `light-dark()` support (released before mid-2024) show the
browser's default black on white; the site accepts this rather than keeping a
second copy of the dark values.

## Running and Testing

Run these commands from the repository root with Docker Compose available:

```bash
docker compose -f compose.yml -f compose.dev.yml build web-app
docker compose -f compose.yml -f compose.dev.yml run --rm --no-deps -T web-app pytest -q
docker compose -f compose.yml -f compose.dev.yml run --rm --no-deps -T web-app ruff check .
docker compose -f compose.yml -f compose.dev.yml run --rm --no-deps -T web-app ruff format --check .
```

These commands build and check the application without starting the full stack.
Tests isolate the database and rendered/brief data from development state; see
[tests/conftest.py](tests/conftest.py). Ruff targets Python 3.12 and uses its stable
default rule set. CI adds coverage and full runtime checks; see
[workflow documentation](../.github/workflows/README.md).

A complete first-time local stack setup guide is still missing. Starting the
whole stack also requires TLS material, source synchronization and database
initialization; the commands above do not perform those steps.
