# Design

Why the site looks and behaves the way it does: the decisions that span files and
should outlive any one stylesheet. How a single element is drawn, and why, is
written beside its code. Working rules are in [AGENTS.md](AGENTS.md).

Who "she" is, what she is for and how she treats the owner is settled in
[docs/personal-dashboard.md](../docs/personal-dashboard.md). This file only says how
the site follows from it.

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
  round. From late evening until mid-morning she keeps both to herself.

### The Owner Before the System

A night's sleep is worth more than a website that stays broken until morning, so in
the hours that belong to the owner the server steps back. Nor does she send the owner
to bed: being told to stop is no help to someone who would rather the evening went
on, while feeling that it was well spent is.

- **Evening.** The large line says that the time until ten is theirs; how things are
  steps down to a small line below. This is the sentence that matters most: they can
  still choose how to spend the evening.
- **The last half hour.** She suggests ending on something they like. The sheets dim
  and nothing is amber.
- **Night**, from ten until five: the moon, good night and one kind sentence, the
  same however late it is. The rest of the page waits behind one quiet line; it is
  there for whoever wants it, and opening it draws no remark.
- **Morning**, until ten: a greeting and nothing about the server, so that a day does
  not start with a chore. What is still wrong is reported after that; what has
  recovered leaves only its quiet note.

While she keeps quiet she does not say that something is waiting, because then it
would be on the owner's mind, nor that all is well when it is not. Silence means only
that it can wait. There are no exceptions: nothing she can detect today is worth a
night's sleep.

Rejected: a reminder shown all day, which would stop being seen; the time left, which
on a page that stays open becomes a countdown; streaks or any record of late nights, and
other reminders to live well, which together would make a system that keeps score.
An alert that has to reach the owner is the phone's job; this page only speaks when
looked at.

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
  We tried clouds, medallions, glows and background gradients from the Genshin
  event art on these pages. They lost their appeal at the scale of a reading
  interface, so the notes keep only the [accent colors and their roles](#color-and-themes).
- Text stands apart by ink before marks: headings are stronger than prose, and only
  a `##` draws a line. Quotes, code blocks, images and tables each have one look
  of their own, so none can be taken for another.

### Editing a Note

- Editing is still being with the note. The source stands where the text stood, in the
  same column and on the same paper, at the place that was being read, and leaving goes
  back to that place.
- The whole note is edited as source, only lightly tinted. Rendering while typing was
  left out: it costs much for little, when a preview is one click away.
- Nothing announces a mode. The top bar was tried and taken away again: the breadcrumb
  and the menu say nothing the owner needs while writing. What stays is the moon, which
  leads back, and two quiet words, Save and Preview. Save itself tells what becomes of
  the note, so there is no other status to look for.
- Saving stays in the editor. She speaks up only when something needs a decision, in one
  line that offers it, and never lets an edit be lost without asking.
- A phone has no Escape key, and the moon alone does not say that it leads back, so
  there the way out is written beside it. The keyboard waits for a tap, because a
  correction starts with finding the place. A row of Markdown symbols was left out:
  phones are for small corrections.

### Creating a Note

- A "+" ends the title's line of every view of the notes page. The folder being looked
  at is where the note goes, so the place is chosen by being there, not in a form.
- The name is written on a line on top of the list, where the note will be. Subfolders
  are part of the name. The recent list has no folder of its own, so there the line
  offers them one level at a time.
- What cannot be a note is said while it is typed. A folder that does not exist yet is
  named, because it may be a typing mistake.
- Then it is the same editor. Leaving without a save goes back to the list, as if
  nothing had been there.

### Deleting a Note

- It starts on the note itself, like editing: a command on a computer, the menu on a
  phone. The page shows no button for it.
- One question names the note and says that it can be brought back. Cancel has the
  focus, so a second Enter deletes nothing.
- Afterwards the list the note was in says once that it is gone, where its row would
  be looked for. If nothing else was in the folder, it is the nearest one that is left.
- An undo button was left out: it would be a new commit, and the note would come back
  as the most recently changed one.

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
Shapes follow Apple's restraint. Thin lines separate sections, a single chevron
marks the current item, and spacing and alignment show where a group ends.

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
