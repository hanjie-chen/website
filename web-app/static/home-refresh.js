// Keeps a homepage that stays open current: the greeting, the date and the brief
// are served with the page, so without this they would go on saying what was true
// when it was opened.
(() => {
  const EVERY = 10 * 60 * 1000;
  const find = (page, name) => page.querySelector(`[data-refresh="${name}"]`);
  // As served, before other scripts mark anything on it.
  const served = new Map(
    [...document.querySelectorAll("[data-refresh]")].map((part) => [part.dataset.refresh, part.outerHTML]),
  );
  const isOwners = (page) => Boolean(page.querySelector("[data-server]"));
  const phase = (page) => page.querySelector(".home")?.dataset.phase;
  let timer;
  let loading = false;

  async function refresh() {
    clearTimeout(timer);
    if (loading || document.hidden) return;
    loading = true;
    try {
      const response = await fetch(location.pathname, { cache: "no-store" });
      const page = response.ok && new DOMParser().parseFromString(await response.text(), "text/html");
      // Leave a passkey dialog alone; the next round catches up.
      if (page && !document.querySelector("dialog[open]")) update(page);
    } catch {
      // Offline for a moment: what is shown stays until the next round.
    } finally {
      loading = false;
    }
    timer = setTimeout(refresh, EVERY);
  }

  function update(page) {
    // Signed in or out in another tab, or another part of the day began: the page has other parts now.
    if (isOwners(page) !== isOwners(document) || phase(page) !== phase(document)) {
      location.reload();
      return;
    }
    served.forEach((html, name) => {
      const fresh = find(page, name);
      if (!fresh || fresh.outerHTML === html) return;
      served.set(name, fresh.outerHTML);
      find(document, name).replaceWith(document.adoptNode(fresh));
    });
    document.dispatchEvent(new Event("home-refreshed"));
  }

  document.addEventListener("visibilitychange", refresh);
  timer = setTimeout(refresh, EVERY);
})();
