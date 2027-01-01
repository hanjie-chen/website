// Creating a note: "+" on any view of the notes page puts a line on top of the list for
// the new note's name, and Enter leads to the editor. Nothing exists before it is saved.
(() => {
  const view = document.querySelector("[data-notes-view]");
  const blank = document.querySelector("template[data-note-new]");
  const text = JSON.parse(blank.dataset.text);
  const views = [...document.querySelectorAll("template[data-notes-path]")];
  const root = views[0].dataset.notesPath;

  const below = (address, start) => {
    const path = decodeURIComponent(new URL(address, location.href).pathname);
    return path.startsWith(start) ? path.slice(start.length) : "";
  };
  const addressOf = (path) => `${root}/${path.split("/").map(encodeURIComponent).join("/")}`;

  // The page carries every view, so what exists is known without asking. Windows does
  // not tell "Git" from "git", so neither may two notes.
  const folders = views.map(({ dataset }) => below(dataset.notesPath, `${root}/category/`)).filter(Boolean);
  const notes = new Map(views
    .flatMap(({ content }) => [...content.querySelectorAll(".notes-row:not(.notes-folder-row)")])
    .map((row) => below(row.href, `${root}/`))
    .map((path) => [path.toLowerCase(), path]));
  // For the same reason a folder that exists keeps its spelling, however it is typed.
  function spelled(path) {
    for (let cut = path.lastIndexOf("/"); cut > 0; cut = path.lastIndexOf("/", cut - 1)) {
      const start = path.slice(0, cut).toLowerCase();
      const folder = folders.find((one) => one.toLowerCase() === start);
      if (folder) return folder + path.slice(cut);
    }
    return path;
  }

  // Why no note can have this path, if so. new_note() in notes/build.py has the last word.
  function problemWith(path) {
    const parts = path.split("/");
    const name = parts.pop();
    if (/[\\:*?"<>|%]/.test(path)) return text.characters.replace("{characters}", '\\ : * ? " < > | %');
    if ([...parts, name].some((part) => part !== part.trim() || part.startsWith(".")) || parts.includes("")
      || /(^|\/)(con|prn|aux|nul|com\d|lpt\d)([./]|$)|\.(html|md)?\//i.test(path)) return text.invalid;
    if (parts[0] === "category" || /^(README|AGENTS|CLAUDE)$/i.test(name)
      || parts.some((part) => /^(__.*__|resources|images)$/i.test(part))) return text.reserved;
    if ([...parts, name].some((part) => new TextEncoder().encode(part).length > 250)) return text.tooLong;
    return "";
  }

  function close(add) {
    view.querySelector(".notes-new")?.parentElement.remove();
    add.setAttribute("aria-expanded", "false");
    add.focus({ preventScroll: true });
  }

  function open(add) {
    const here = below(location.href, `${root}/category/`);
    const start = here && `${here}/`;
    const line = blank.content.firstElementChild.cloneNode(true);
    const form = line.querySelector("form");
    const [folder, input, go, hints] = form.children;
    // On a phone a long path would leave no room to write, and the title above has it.
    const long = start.length > 16 && window.matchMedia("(max-width: 767.98px)").matches;
    folder.textContent = long ? `…/${here.split("/").at(-1)}/` : start;
    input.placeholder = start ? text.name : text.path;

    const written = () => spelled(start + input.value.replace(/／/g, "/").trim().replace(/^\/+/, "").replace(/\.md$/i, ""));
    // The folders that go on from what is written, one level at a time.
    const continuing = (path) => folders.filter((one) => one !== path && one.toLowerCase().startsWith(path.toLowerCase()) && !one.slice(path.length).includes("/"));

    const say = (message) => hints.append(Object.assign(document.createElement("span"), { textContent: message }));
    function offer(label, action) {
      const button = Object.assign(document.createElement("button"), { type: "button", textContent: label });
      button.addEventListener("click", action);
      hints.append(button);
    }
    function take(chosen) {
      input.value = `${chosen}/`.slice(start.length);
      input.focus();
      check();
    }
    function check() {
      const path = written();
      const cut = path.lastIndexOf("/");
      const name = path.slice(cut + 1);
      const problem = problemWith(path);
      const existing = notes.get(path.toLowerCase());
      // In a folder only once something is written: the list right below shows them.
      const offers = input.value || !start ? continuing(path) : [];
      go.disabled = !name || cut < 0 || Boolean(problem) || existing !== undefined;
      hints.replaceChildren();
      if (problem) {
        say(problem);
      } else if (existing !== undefined) {
        say(text.exists);
        offer(text.open, () => location.assign(addressOf(existing)));
      } else if (offers.length) {
        offers.forEach((one) => offer(`${one.split("/").at(-1)}/`, () => take(one)));
      } else if (name && cut < 0) {
        say(text.noFolder);
      } else if (name && !folders.includes(path.slice(0, cut))) {
        say(text.folder.replace("{folder}", () => path.slice(0, cut)));
      }
    }

    input.addEventListener("input", check);
    form.addEventListener("keydown", (event) => {
      // These keys may also belong to an input method's list.
      if (event.isComposing || event.keyCode === 229) return;
      if (event.key === "Escape") {
        event.preventDefault();
        close(add);
      } else if (event.key === "Tab" && !event.shiftKey && event.target === input && input.value) {
        const [first] = continuing(written());
        if (!first) return;
        event.preventDefault();
        take(first);
      }
    });
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      if (!go.disabled) location.assign(`${addressOf(written())}?new`);
    });

    view.querySelector(".notes-list").prepend(line);
    add.setAttribute("aria-expanded", "true");
    input.focus({ preventScroll: true });
    check();
  }

  view.addEventListener("click", (event) => {
    const add = event.target.closest(".notes-add");
    if (!add) return;
    if (add.getAttribute("aria-expanded") === "true") close(add);
    else open(add);
  });

  // note-delete.js leads here.
  const deleted = sessionStorage.getItem("note-deleted");
  if (deleted) {
    sessionStorage.removeItem("note-deleted");
    const line = Object.assign(document.createElement("li"), { className: "notes-deleted", role: "status", textContent: deleted });
    view.querySelector(".notes-list")?.prepend(line);
  }

  // Coming back to the list finds it without the line.
  window.addEventListener("pageshow", (event) => {
    // A list kept from before a deletion still has the note.
    if (event.persisted && sessionStorage.getItem("note-deleted-at") > performance.timeOrigin) location.reload();
    const add = view.querySelector('.notes-add[aria-expanded="true"]');
    if (event.persisted && add) close(add);
  });
})();
