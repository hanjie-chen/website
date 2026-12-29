# Design

Why the site looks and behaves the way it does: the decisions that span files and
should outlive any one stylesheet. How a single element is drawn, and why, is
written beside its code. Working rules are in [AGENTS.md](AGENTS.md).

## Homepage

The homepage is a personal dashboard: the interface between the site's owner
and their personal system. It is a place to glance at, not a page to read, and
not an introduction to the site. Everyone gets the same page with the public
Daily Brief; signing in adds the owner's name and a report to the greeting, and
the server below the brief.

### The Greeting Reports

Visitors are guests and get a time-of-day greeting. The owner is greeted by the
system that looks after things for them, so after the hello it says how things
are: all is well, the one thing that is wrong, or how many things need a look.

- **Conclusion first.** Figures such as 446 MB free leave the owner to work out
  whether that is fine; "all is well" has already done it. The sheets below keep
  the details. A new module should likewise give its conclusion first, and
  reports here if it can need attention.
- **Only what needs the owner now.** What has already recovered, or what they
  know already, is not repeated, or they would stop listening before it matters.
  The price is accepted: a container that crashes at night and recovers leaves
  only a quiet note on the server sheet.
- **Only what was checked.** It says so when it cannot see the server or the
  containers. It leaves out the brief, whose sheet already says whether it arrived.
- Whatever is amber on the page is what the greeting reports, and the other way
  round.

### Modules

A module belongs here only when the system has something to hand the owner, or
something the owner needs to know or act on. Navigation covers everything else.
Add modules as the system grows, one at a time, never to fill the page.

What a module looks like follows from how the owner uses it, so settle that
first and do not copy the look of another module:

- **Read**, like the brief: help them decide what is worth opening, then step
  back once it has been read.
- **Glance**, like the server: answer "is it fine?" at once, with the details below.
- **Act**, for things waiting on the owner: let them deal with it right there.
  Nothing of this kind exists yet, and no empty place is kept for it.

Each component keeps its place whatever its state; something that needs
attention turns amber where it stands and never moves. Each kind of thing has a
sheet of its own; several of one kind, such as two servers, share a sheet.

### On Phones

A phone gets less, not the same content squeezed: what a PC shows at a glance
wraps into a tangle there, and the page no longer fits one screen.

- The brief shows only its first title, in full. Two titles were tried: on one
  line each, most lost the words that tell what they are about, and on two lines
  a third still did. The count beside the heading says there is more.
- The containers fold behind their count, because the greeting has already said
  whether they are fine. One with something to say, a problem or a recent
  restart, shows without being asked for.

### Left Out

Considered and left out, because the owner either does not need them or knows
them already: visitor statistics, a log of what the system did (syncs, deploys,
a brief published), and live log lines, network rates, uptimes or history curves
for the server. The full logs are one click away in Dozzle.

For direction only, not as planned work: the owner might later leave ideas here,
let agents claim the ones they can do, and be reminded of the ones only the
owner can do, such as writing down their own experience.

## Notes

- The left side means the place in the knowledge base, the right side the place
  in the note. Neither list unfolds: the folder sidebar holds only top-level
  folders and a note's contents only its two highest heading levels, so nothing
  is listed twice and only the chevron moves.
- Opening a folder changes only the list. Every view starts with one large title
  in the same place.
- While a note is read, the interface steps back and leaves the text and the moon.
- Text stands apart by ink before marks: headings are stronger than prose, and only
  a `##` draws a line. Quotes, code blocks, images and tables each have one look
  of their own, so none can be taken for another.

## Daily Brief

A brief is a reading page in the same column as a note. Its date is a position in
a sequence, not the name of a place, so it sits centered between steps to the
neighboring briefs. Jumping to another day is rare, so the other days wait folded
behind the date. A day marked as opened is a hint, not reading progress.

## About

The About page is the personal system's outward window, for anyone who lands on
it. It is not a hiring page: no résumé, avatar, skill cards or status pills. Each
thing is said once; the repositories stand in for a projects section and a GitHub
profile link. The copy (`about.*` in [i18n.py](i18n.py)) was written with the
owner; change it only with the owner.

## 404 Page

The page borrows one scene from the 7.1 event art: the brand's moon, risen and
full, with an auspicious cloud drifting across it. One sentence says nothing is
here, one link leads home, and a faint "原神！启动！" in the owner's words closes
the page.

## Color and Themes

Pages should stay calm to read for long stretches, so most of each page uses
quiet neutrals and personality lives in a small accent.
[theme.css](static/css/theme.css) is the only place colors are defined, as
role-named tokens.

Backgrounds, surfaces, text and borders are warm neutrals with no hue of their
own: warm paper by day, warm charcoal by night. An accent can therefore change
without retuning them. Body and secondary text meet WCAG AA (4.5:1) on every
surface in both themes; syntax comments and `--text-faint` are the deliberate
exceptions.

The two accents come from the Genshin Impact 7.1 event screens: the amber
challenge-record bar and the pine-green night scenes, adjusted to stay legible
on both backgrounds. Choose by role rather than looks:

- **Amber** (`--accent-*`) marks what leads somewhere or deserves attention: the
  brand mark, links, the mark that opens a quote, the hover fill of note rows
  (which are links), and whatever needs a look on the homepage.
- **Pine** (`--current-*`) marks where you are and what responds to you: the
  chevron, the day or section being read, focus rings, and a dialog's one primary
  action.
- Danger and success have fixed meanings and stay independent of both accents.
- The top bar keeps a single color, the moon. Its current page shows in bold with
  a neutral rule, and its controls hover with a neutral fill.

Pages follow the system theme unless the reader pins one. Language and appearance
are rarely changed, so they sit behind one quiet settings button. Browsers without
`light-dark()` (released before mid-2024) show black on white; the site accepts
this rather than keeping a second copy of the dark values.
