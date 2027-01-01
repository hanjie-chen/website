// The note editor: the note's Markdown source in the place of its text, with the
// moon, Save and Preview around it. note-edit.js fetches it when it is asked for.
window.createNoteEditor = (template) => {
  const { path, sha: pageSha, lang } = template.dataset;
  const text = JSON.parse(template.dataset.text);
  const address = path.split("/").map(encodeURIComponent).join("/");
  const draftKey = `note-draft:${path}`;

  const root = document.documentElement;
  const navbar = document.querySelector(".navbar-custom");
  const layout = document.querySelector(".article-layout");
  const article = layout.querySelector(".article-body");
  const moon = navbar.querySelector(".site-nav-brand");
  const moonMark = moon.querySelector(".site-nav-brand-mark");

  const parts = template.content.cloneNode(true);
  const [back, actions, host, contents, searchHost, notice, dialog] = parts.children;
  const save = actions.querySelector("[data-save]");
  const view = actions.querySelector("[data-view]");
  moon.append(back);
  navbar.querySelector(".site-nav-shell").append(actions);
  article.after(host);
  layout.append(contents);
  document.body.append(searchHost, notice, dialog);

  // Phones have no margin beside the text, so a row above it holds the controls.
  const phone = window.matchMedia("(max-width: 768px)");
  const touch = window.matchMedia("(hover: none)");
  // The highest a line may stand and still be read, and where a section lands after a jump.
  const top = phone.matches ? 56 : 24;
  const landing = phone.matches ? 68 : 60;
  const place = window.createNotePlace(article, { top, landing });

  // "off" while the note is read, else "source" or "preview".
  let viewing = "off";
  let source = null;
  let busy = false;
  let saving = false;
  // The text on GitHub as last seen, and the SHA a save must still find there.
  let saved = "";
  let sha = "";
  // A new note has neither on the page nor here a SHA until it is saved.
  const unwritten = () => !pageSha && !sha;
  // The text the article shows, or null when that is not known.
  let shown = null;

  const dirty = () => source !== null && source.text() !== saved;
  const saveSays = (label) => { save.firstElementChild.textContent = label; };

  // ---- Messages

  let noticeTimer = 0;
  function tell(message, { error = false, offers = [], seconds = 0 } = {}) {
    window.clearTimeout(noticeTimer);
    notice.querySelector("[data-message]").textContent = message;
    notice.classList.toggle("is-error", error);
    notice.querySelectorAll("[data-action]").forEach((button) => {
      button.hidden = !offers.includes(button.dataset.action);
    });
    notice.hidden = !message;
    if (seconds) noticeTimer = window.setTimeout(() => tell(""), seconds * 1000);
  }

  // The owner's own text, also when the editor could not open and only a draft is left.
  const ownText = () => (source ? source.text() : readDraft()?.text);
  function explain({ reason = "network" }) {
    const offers = { session: ["signIn"], conflict: ["latest"] }[reason] || [];
    const cannotSave = !source || ["conflict", "missing"].includes(reason);
    if (cannotSave && ownText() !== undefined) offers.push("copy");
    tell(text[reason] || text.network, { error: true, offers });
  }

  // ---- The server

  async function ask(endpoint, body) {
    const response = await fetch(`/api/notes/${endpoint}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(45000),
      ...(body && {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path, ...body }),
      }),
    });
    if (response.ok) return response;
    const { error } = await response.json().catch(() => ({}));
    throw Object.assign(new Error("refused"), { reason: response.status === 413 ? "tooLong" : error });
  }

  async function fetchLatest() {
    const latest = await (await ask(`source/${address}`)).json();
    // The text field knows no other line ends; a note must not count as changed for them.
    saved = latest.text.replace(/\r\n?/g, "\n");
    sha = latest.sha;
  }

  // Shows this text as the site would. The answer is the whole page, so the title, the
  // date and the contents list follow too.
  async function render(content) {
    if (shown === content) return;
    const page = new DOMParser().parseFromString(await (await ask(`${lang}/preview`, { text: content })).text(), "text/html");
    article.replaceChildren(...page.querySelector(".article-body").childNodes);
    document.title = page.title;
    [".article-toc-column:not(.edit-toc)", ".article-toc-rail", ".article-toc-button", ".article-toc-sheet"].forEach((selector) => {
      document.querySelector(selector)?.remove();
      const fresh = page.querySelector(selector);
      if (!fresh) return;
      if (fresh.matches("aside")) contents.before(fresh);
      else document.querySelector(".main-content").after(fresh);
    });
    shown = content;
    document.dispatchEvent(new Event("note-rendered"));
  }

  // ---- Unsaved text

  // Kept in the browser until it is saved or given up: phones drop pages left in the
  // background, and a session can end during an edit. Signing out clears it.
  let draftTimer = 0;
  // Every tab with this note shares the draft, so a tab only deletes what it has written
  // or taken over itself.
  let ownDraft = null;
  function dropDraft() {
    if (localStorage.getItem(draftKey) === ownDraft) localStorage.removeItem(draftKey);
    ownDraft = null;
  }
  // The sign-out may come from another tab, which has then just deleted all drafts.
  const lastSignOut = localStorage.getItem("signed-out");
  const signedOut = () => localStorage.getItem("signed-out") !== lastSignOut;
  function readDraft() {
    try {
      return JSON.parse(localStorage.getItem(draftKey));
    } catch {
      return null;
    }
  }
  function keepDraft() {
    window.clearTimeout(draftTimer);
    if (viewing === "off" || signedOut()) return;
    if (!dirty()) {
      dropDraft();
      return;
    }
    const line = viewing === "source" ? placeInSource().line : left.source.line;
    ownDraft = JSON.stringify({ text: source.text(), sha, line });
    localStorage.setItem(draftKey, ownDraft);
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) keepDraft();
  });

  // ---- The place in the source

  // The first line of text in sight, and where it stands.
  function placeInSource() {
    if (window.scrollY < 60) return { line: 1, top: source.lineTop(1) - window.scrollY };
    const lines = source.text().split("\n");
    let line = source.lineAt(window.scrollY + top + 12);
    while (line < lines.length && !lines[line - 1].trim()) line += 1;
    return { line, top: source.lineTop(line) - window.scrollY };
  }

  async function showLine(line, at = landing) {
    // Heights are estimates until drawn, so repeat until the line holds still.
    for (let turn = 0, still = 0; turn < 20 && still < 3; turn += 1) {
      const goal = line <= 1 ? 0 : source.lineTop(line) - at;
      still = Math.abs(window.scrollY - goal) < 2 ? still + 1 : 0;
      place.jump(goal);
      await source.settle();
    }
  }

  const startOf = (content, line) => content.split("\n").slice(0, line - 1).join("\n").length + (line > 1 ? 1 : 0);

  // Matching the page and its source is never exact, so going back without having
  // scrolled returns to the very spot that was left.
  let left = null;
  const pageUnmoved = () => left && Math.abs(window.scrollY - left.page.y) < 4;
  const sourceUnmoved = () => left && Math.abs(source.lineTop(left.source.line) - window.scrollY - left.source.top) < 6;

  // ---- The contents list of the source

  let entries = [];
  function drawContents() {
    const found = place.sourceHeadings(source.text());
    const levels = [...new Set(found.map(({ level }) => level))].sort().slice(0, 2);
    const list = contents.querySelector("ol");
    entries = found.filter(({ level }) => levels.includes(level)).map((heading) => {
      const link = document.createElement("a");
      link.href = "#";
      link.className = `article-toc-link level-${levels.indexOf(heading.level) + 1}`;
      link.textContent = heading.text;
      link.addEventListener("click", async (event) => {
        event.preventDefault();
        if (viewing === "preview") {
          place.showLine(heading.line, source.text());
          return;
        }
        await showLine(heading.line);
        source.focus(startOf(source.text(), heading.line + 1) - 1);
      });
      return { line: heading.line, link };
    });
    list.replaceChildren(...entries.map(({ link }) => {
      const item = document.createElement("li");
      item.append(link);
      return item;
    }));
    contents.hidden = !entries.length;
    markContents();
  }
  function markContents() {
    if (viewing === "off" || !entries.length) return;
    const readingLine = window.innerHeight * 0.25;
    let current = 0;
    if (viewing === "source") {
      const line = source.lineAt(window.scrollY + readingLine);
      current = entries.findLastIndex((entry) => entry.line <= line);
    } else {
      const lines = place.sourceHeadings(source.text()).map(({ line }) => line);
      const passed = place.headings().filter((heading) => heading.getBoundingClientRect().top <= readingLine).length;
      current = entries.findLastIndex((entry) => entry.line <= lines[passed - 1]);
    }
    const active = entries[Math.max(current, 0)].link;
    entries.forEach(({ link }) => link.classList.toggle("is-active", link === active));
    contents.querySelector(".article-toc-mark").style.transform = `translateY(${active.offsetTop}px)`;
  }
  let frame = 0;
  window.addEventListener("scroll", () => {
    if (viewing !== "off" && !frame) {
      frame = window.requestAnimationFrame(() => {
        frame = 0;
        markContents();
      });
    }
  }, { passive: true });

  // ---- Opening, previewing and leaving

  let contentsTimer = 0;
  function changed() {
    if (dirty() && !saving) {
      stopFollowing();
      saveSays(text.save);
    }
    save.disabled = saving || !dirty();
    window.clearTimeout(draftTimer);
    draftTimer = window.setTimeout(keepDraft, 400);
    window.clearTimeout(contentsTimer);
    contentsTimer = window.setTimeout(() => source && drawContents(), 250);
  }

  function show(what) {
    viewing = what;
    root.classList.toggle("is-editing", what !== "off");
    article.hidden = what === "source";
    host.hidden = what !== "source";
    searchHost.hidden = what !== "source";
    actions.hidden = what === "off";
    view.textContent = what === "preview" ? text.edit : text.preview;
    moonMark.title = what === "off" ? "" : text.backHint;
    followScreen();
  }

  async function enter() {
    if (viewing !== "off" || busy) return;
    busy = true;
    tell("");
    try {
      const starting = unwritten() && !history.state?.editing;
      await fetchLatest();
      // The site may still show an older text than the one on GitHub.
      if (shown === null && pageSha === sha) shown = saved;
      let draft = readDraft();
      ownDraft = localStorage.getItem(draftKey);
      if (draft?.text === saved) draft = null;
      const content = draft?.text ?? saved;

      // Going back, by gesture or button, then leads to the note, not to the page before.
      history.scrollRestoration = "manual";
      if (!history.state?.editing) history.pushState({ editing: true }, "");

      const from = place.inPage();
      const page = place.anchor();
      show("source");
      source = window.NoteSource.create(host, content, {
        label: text.source,
        phrases: JSON.parse(template.dataset.search),
        landing,
        searchHost,
        onChange: changed,
      });
      const line = draft ? draft.line : (from ? place.lineOf(from, content) : 1);
      await showLine(line, draft ? landing : from?.top);
      // On a touch screen the keyboard waits for a tap, so the whole page is seen first.
      if (!touch.matches) {
        // A new note is written under its title.
        source.focus(unwritten() ? content.length : startOf(content, line > 1 ? source.lineAt(window.scrollY + top + 12) : 1));
      }
      await source.settle();
      // A draft opens where it was written, so there is no spot in the page to return to.
      left = draft ? null : { page, source: placeInSource() };
      saveSays(text.save);
      changed();
      drawContents();
      if (draft && draft.sha !== sha) {
        // Saving must still fail against the version the draft was written on.
        sha = draft.sha;
        explain({ reason: "conflict" });
      } else if (draft) {
        tell(text.restored, { seconds: 6 });
      } else if (starting && sha) {
        // Asked for as a new note, but GitHub has one that the site does not show yet.
        tell(text.exists, { seconds: 10 });
      }
    } catch (error) {
      if (viewing !== "off") throw error;
      if (history.state?.editing) history.replaceState(null, "");
      explain(error);
    } finally {
      busy = false;
    }
  }

  let caret = 0;
  async function toggleView() {
    if (busy) return;
    busy = true;
    view.disabled = true;
    try {
      if (viewing === "source") {
        // Typing may go on while the server renders. The preview waits for the last of
        // it, because it must show exactly what a save would send.
        do await render(source.text()); while (shown !== source.text());
        const from = placeInSource();
        const back = sourceUnmoved() && left.page;
        caret = source.caret();
        show("preview");
        if (back) place.returnTo(back);
        else place.showLine(from.line, source.text(), from.top);
        left = { page: place.anchor(), source: from };
        tell("");
      } else {
        const from = place.inPage();
        const page = place.anchor();
        const back = pageUnmoved() ? left.source : { line: from ? place.lineOf(from, source.text()) : 1, top: from?.top };
        show("source");
        await showLine(back.line, back.top);
        left = { page, source: placeInSource() };
        if (!touch.matches) source.focus(caret);
      }
      markContents();
    } catch (error) {
      explain(error);
    } finally {
      busy = false;
      view.disabled = false;
    }
  }

  // A new note that was never saved leaves nothing to show, so the way out is the list.
  function leaveForList() {
    window.clearTimeout(draftTimer);
    window.clearTimeout(contentsTimer);
    dropDraft();
    viewing = "off";
    source.destroy();
    source = null;
    // The browser may keep this emptied page and bring it back on the way forward.
    window.addEventListener("pageshow", () => window.location.reload());
    // Behind are this page's own entry, unless a step back has just led to it, and the list.
    if (document.referrer.startsWith(window.location.origin)) history.go(history.state?.editing ? -2 : -1);
    else window.location.replace(template.dataset.list);
  }

  async function leave(discard = false) {
    if (viewing === "off" || busy || saving) return;
    if (dirty() && !discard) {
      if (!dialog.open) dialog.showModal();
      return;
    }
    if (unwritten()) {
      leaveForList();
      return;
    }
    busy = true;
    // Text given up takes no more typing while the server answers: it would be lost.
    host.inert = discard;
    const from = viewing === "source" ? placeInSource() : null;
    const back = from && sourceUnmoved() && left.page;
    let outdated = false;
    try {
      // The note must show what is saved: neither a preview given up nor an older text.
      await render(saved);
    } catch {
      outdated = true;
    }
    if (dirty() && !discard) {
      // More was typed meanwhile: ask after all.
      busy = false;
      if (!history.state?.editing) history.pushState({ editing: true }, "");
      leave();
      return;
    }
    window.clearTimeout(draftTimer);
    window.clearTimeout(contentsTimer);
    dropDraft();
    stopFollowing();
    show("off");
    source.destroy();
    source = null;
    host.inert = false;
    contents.hidden = true;
    busy = false;
    tell("");
    if (outdated) {
      // Without that text, the page as the site has it is the nearest to the truth.
      history.replaceState(null, "");
      window.location.reload();
      return;
    }
    if (back) place.returnTo(back);
    else if (from) place.showLine(from.line, saved, from.top);
    if (history.state?.editing) history.back();
    else freeScroll();
  }

  // The browser puts an entry's old scroll position back right after popstate; only
  // then may it do so again.
  const freeScroll = () => window.setTimeout(() => {
    if (viewing === "off") history.scrollRestoration = "auto";
  }, 300);
  window.addEventListener("popstate", () => {
    if (viewing === "off") {
      freeScroll();
      if (history.state?.editing) enter();
      return;
    }
    if (history.state?.editing) return;
    // One step at a time: from the preview to the source, and never past unsaved text.
    if (busy || saving || viewing === "preview" || dirty()) history.pushState({ editing: true }, "");
    if (viewing === "preview") toggleView();
    else leave();
  });

  // ---- Saving

  // A save is a commit on GitHub; the site shows it once the knowledge base has been
  // synced and built again, usually within a minute.
  let followTimer = 0;
  function stopFollowing() {
    window.clearTimeout(followTimer);
  }
  function followSync(until = Date.now() + 5 * 60 * 1000) {
    stopFollowing();
    followTimer = window.setTimeout(async () => {
      const expected = sha;
      const answer = await ask(`shown/${address}`).then((response) => response.json(), () => null);
      if (viewing === "off" || saving || dirty() || expected !== sha) return;
      if (answer?.sha === sha) {
        saveSays(text.synced);
        followTimer = window.setTimeout(() => saveSays(text.save), 4000);
      } else if (Date.now() < until) {
        followSync(until);
      } else {
        saveSays(text.save);
        tell(text.slow);
      }
    }, 4000);
  }

  async function store() {
    if (viewing === "off" || saving || busy || !dirty()) return;
    const content = source.text();
    stopFollowing();
    saving = true;
    save.disabled = true;
    tell("");
    saveSays(text.saving);
    try {
      ({ sha } = await (await ask("save", { text: content, sha })).json());
      // What a deletion from here on is about.
      template.dataset.sha = sha;
      saved = content;
      saveSays(text.saved);
      followSync();
    } catch (error) {
      saveSays(text.save);
      explain(error);
    } finally {
      saving = false;
      // Also when more was typed meanwhile.
      changed();
      keepDraft();
    }
  }

  // ---- Controls

  const doNotice = {
    signIn() {
      keepDraft();
      document.dispatchEvent(new Event("owner-sign-in"));
    },
    async copy(button) {
      const label = button.textContent;
      await navigator.clipboard.writeText(ownText());
      button.textContent = text.copied;
      window.setTimeout(() => { button.textContent = label; }, 2000);
    },
    async latest() {
      try {
        await fetchLatest();
        if (viewing === "preview") await toggleView();
        // An edit like any other, so undo brings the owner's own text back.
        source.replace(saved);
        tell("");
        changed();
        keepDraft();
      } catch (error) {
        explain(error);
      }
    },
  };
  notice.addEventListener("click", (event) => {
    const button = event.target.closest("[data-action]");
    if (button) doNotice[button.dataset.action](button);
  });

  view.addEventListener("click", toggleView);
  save.addEventListener("click", store);
  // Saving with the pointer leaves the caret where it is.
  save.addEventListener("mousedown", (event) => event.preventDefault());
  moon.addEventListener("click", (event) => {
    if (viewing === "off") return;
    event.preventDefault();
    leave();
  });
  dialog.querySelector("[data-keep]").addEventListener("click", () => dialog.close());
  dialog.querySelector("[data-discard]").addEventListener("click", () => {
    dialog.close();
    leave(true);
  });
  // A jump within the preview is not a step to go back from.
  article.addEventListener("click", (event) => {
    const link = viewing === "preview" && event.target.closest('a[href^="#"]');
    if (!link) return;
    event.preventDefault();
    document.getElementById(decodeURIComponent(link.hash.slice(1)))?.scrollIntoView();
  });
  window.addEventListener("keydown", (event) => {
    if (viewing === "off") return;
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      store();
      return;
    }
    // Escape also closes an input method's list, the search box and any dialog; none
    // of these may end the edit.
    if (event.key !== "Escape" || event.isComposing || event.keyCode === 229
      || document.querySelector("dialog[open]") || searchHost.querySelector(".cm-search")
      || event.target.closest?.(".site-command")) return;
    event.preventDefault();
    if (viewing === "preview") toggleView();
    else leave();
  }, true);
  window.addEventListener("beforeunload", (event) => {
    // While the session is over, the page only reloads to sign in again.
    if (dirty() && !signedOut() && notice.querySelector('[data-action="signIn"]').closest("[hidden]")) event.preventDefault();
  });

  // A phone's keyboard may push the page up under the screen's edge; the controls
  // follow the part still seen.
  const screenPart = window.visualViewport;
  function followScreen() {
    const offset = viewing !== "off" && phone.matches ? Math.max(screenPart.offsetTop, 0) : 0;
    [navbar, notice].forEach((element) => { element.style.translate = offset ? `0 ${offset}px` : ""; });
  }
  screenPart.addEventListener("resize", followScreen);
  screenPart.addEventListener("scroll", followScreen);

  return { enter };
};
