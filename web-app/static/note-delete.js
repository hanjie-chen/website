// Deleting a note, with /delete or from the menu: one question, then the list it was in.
(() => {
  const { dataset: note } = document.querySelector("[data-note-editor]");
  const dialog = document.querySelector("[data-note-delete]");
  const text = JSON.parse(dialog.dataset.text);
  // From the page, as an edit may have changed it.
  const withTitle = (words) => words.replace("{title}", () => document.querySelector(".article-page-title").textContent);
  const hint = dialog.querySelector(".note-dialog-hint");
  const remove = dialog.querySelector("[data-delete]");
  const signIn = dialog.querySelector("[data-sign-in]");
  const cancel = dialog.querySelector("[data-cancel]");

  // Without a reason it is the question; with one, why nothing was deleted.
  function ask(reason) {
    hint.textContent = reason ? text[reason] || text.network : text.hint;
    hint.classList.toggle("is-error", Boolean(reason));
    remove.textContent = text.delete;
    remove.hidden = ["session", "conflict"].includes(reason);
    signIn.hidden = reason !== "session";
    remove.disabled = false;
    cancel.disabled = false;
  }

  async function send() {
    remove.textContent = text.working;
    remove.disabled = true;
    cancel.disabled = true;
    try {
      const address = note.path.split("/").map(encodeURIComponent).join("/");
      const response = await fetch(`/api/notes/${note.lang}/delete/${address}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sha: note.sha }),
        signal: AbortSignal.timeout(45000),
      });
      const answer = await response.json();
      if (!response.ok) {
        ask(answer.error || "network");
        return;
      }
      localStorage.removeItem(`note-draft:${note.path}`);
      // For the list, which says it once.
      sessionStorage.setItem("note-deleted", withTitle(text.done));
      sessionStorage.setItem("note-deleted-at", Date.now());
      location.replace(answer.next);
    } catch {
      ask("network");
    }
  }

  document.addEventListener("note-delete", () => {
    dialog.querySelector("#note-delete-question").textContent = withTitle(text.question);
    ask();
    dialog.showModal();
  });
  remove.addEventListener("click", send);
  cancel.addEventListener("click", () => dialog.close());
  signIn.addEventListener("click", () => {
    dialog.close();
    document.dispatchEvent(new Event("owner-sign-in"));
  });
  dialog.addEventListener("cancel", (event) => {
    if (cancel.disabled) event.preventDefault();
  });
})();
