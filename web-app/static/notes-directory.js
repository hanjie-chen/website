// Notes directory: opening a folder replaces only the list beside the folders. The
// page carries every view in a <template>; links keep their addresses, so
// reloading, new tabs and pages without scripts work as usual.
(() => {
  const directory = document.querySelector("[data-notes-directory]");
  const view = directory.querySelector("[data-notes-view]");
  const disclosure = directory.querySelector("details");
  // Decoded, as a "+" in a folder name may also arrive as "%2B".
  const pathOf = (address) => decodeURIComponent(new URL(address, location.href).pathname);
  const views = new Map(
    Array.from(document.querySelectorAll("template[data-notes-path]"), (template) => [
      pathOf(template.dataset.notesPath),
      template,
    ]),
  );

  const show = (path) => {
    const template = views.get(path);
    view.replaceChildren(template.content.cloneNode(true));
    document.title = template.dataset.title;

    // The left column marks the top-level folder the view belongs to.
    directory.querySelectorAll(".docs-tree-link").forEach((link) => {
      const isPage = pathOf(link.href) === path;
      const isActive = isPage || path.startsWith(`${pathOf(link.href)}/`);
      link.classList.toggle("is-active", isActive);
      if (isActive) {
        link.setAttribute("aria-current", isPage ? "page" : "true");
      } else {
        link.removeAttribute("aria-current");
      }
    });

    // The language switch leads to this same view in the other language.
    document.querySelectorAll("a.site-language-option").forEach((link) => {
      const language = link.pathname.split("/")[1];
      link.pathname = location.pathname.replace(/^\/\w+/, `/${language}`);
    });
  };

  directory.addEventListener("click", (event) => {
    const link = event.target.closest("a");
    const opensElsewhere =
      event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey;
    if (!link || opensElsewhere || !views.has(pathOf(link.href))) {
      return;
    }

    event.preventDefault();
    if (pathOf(link.href) !== pathOf(location.href)) {
      history.pushState(null, "", link.pathname);
    }
    show(pathOf(link.href));
    disclosure.open = false;
    window.scrollTo({ top: 0, behavior: "instant" });

    // A link that went away with the old view takes the keyboard's place with it.
    if (!link.checkVisibility()) {
      const title = view.querySelector(".notes-title");
      title.tabIndex = -1;
      title.focus({ preventScroll: true });
    }
  });

  window.addEventListener("popstate", () => show(pathOf(location.href)));
})();
