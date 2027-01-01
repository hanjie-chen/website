// The way into the note editor, on every note page. The editor itself, with
// CodeMirror, is only fetched once the owner opens it with /edit or from the menu.
(() => {
  const template = document.querySelector("[data-note-editor]");
  const root = document.documentElement;
  const { path, sha, style, scripts } = template.dataset;

  const added = (element) => new Promise((resolve, reject) => {
    element.addEventListener("load", resolve);
    element.addEventListener("error", reject);
    document.head.append(element);
  });
  const fetchEditor = async () => {
    const link = Object.assign(document.createElement("link"), { rel: "stylesheet", href: style });
    await Promise.all([
      added(link),
      // In order: the last one uses the others.
      ...JSON.parse(scripts).map((src) => added(Object.assign(document.createElement("script"), { src, async: false }))),
    ]);
    return window.createNoteEditor(template);
  };

  let editor;
  const open = async () => {
    root.classList.add("is-opening-editor");
    try {
      editor ??= await fetchEditor();
      await editor.enter();
    } finally {
      root.classList.remove("is-opening-editor");
    }
  };

  document.addEventListener("note-edit", open);
  document.querySelectorAll("[data-note-actions] button").forEach((button) => button.addEventListener("click", () => {
    // The toggle closes its own menu.
    document.querySelector(".site-nav-toggle").click();
    document.dispatchEvent(new Event(button.dataset.event));
  }));

  // The page was reloaded in the middle of an edit, by the owner, by signing in again
  // or by a phone that had dropped it from memory: carry on. A new note has nothing
  // but the editor to show.
  const atOnce = !sha || history.state?.editing || localStorage.getItem(`note-draft:${path}`);
  const resume = () => {
    if (root.hasAttribute("data-owner")) {
      document.removeEventListener("owner-session", resume);
      open();
    }
  };
  if (atOnce) {
    document.addEventListener("owner-session", resume);
    resume();
  }
})();
