// Keeps the server's numbers, and the report beside the greeting that sums them
// up, current while the owner is looking at the page.
(() => {
  const server = document.querySelector("[data-server]");
  if (!server) return;

  const REFRESH = 5000;
  const band = server.querySelector("[data-band]");
  const list = server.querySelector("[data-containers]");
  const status = server.querySelector("[data-server-status]");
  const swap = server.querySelector("[data-swap]");
  const report = document.querySelector("[data-report]");
  const parts = new Map();
  const free = document.createElement("i");
  let lastCpu;
  let timer;
  let loading = false;

  const size = (bytes) => {
    const mb = bytes / 2 ** 20;
    if (mb < 1) return "<1 MB";
    return mb < 1024 ? `${Math.round(mb)} MB` : `${(mb / 1024).toFixed(1)} GB`;
  };
  const percent = (part, whole) => `${Math.round((part / whole) * 100)}%`;
  const ago = (seconds) => {
    const format = new Intl.RelativeTimeFormat(document.documentElement.lang);
    const minutes = Math.max(1, Math.round(seconds / 60));
    return minutes < 60 ? format.format(-minutes, "minute") : format.format(-Math.round(minutes / 60), "hour");
  };

  // One stretch of the band and one name below it. Both stay in place between
  // updates, so a number changing never moves what is under the pointer.
  function part(key, label, linked) {
    if (parts.has(key)) return parts.get(key);
    const segment = document.createElement("i");
    const item = document.createElement("li");
    const name = document.createElement(linked ? "a" : "span");
    const problem = document.createElement("span");
    const amount = document.createElement("span");
    name.textContent = label;
    problem.className = "home-problem";
    problem.hidden = true;
    amount.className = "home-amount";
    item.append(name, problem, amount);
    item.dataset.part = key;
    segment.dataset.part = key;
    const created = { segment, item, name, problem, amount };
    parts.set(key, created);
    return created;
  }

  function showMemory({ segment, amount }, bytes) {
    segment.style.flexGrow = bytes || 0;
    segment.hidden = !bytes;
    amount.textContent = bytes === null ? "—" : size(bytes);
  }

  function say(sentence, isProblem = false) {
    // An unchanged sentence stays untouched, so a screen reader hears it once.
    if (report.textContent !== sentence) report.textContent = sentence;
    report.classList.toggle("is-problem", isProblem);
  }

  // Everything amber on the server sheet is a problem here, and the other way round.
  function sayProblems(problems) {
    if (!problems.length) return say(report.dataset.fine);
    if (problems.length > 1) return say(report.dataset.many.replace("{count}", problems.length), true);
    return say(report.dataset.one.replace("{what}", problems[0]), true);
  }

  // A figure and its label turn amber together.
  function checkShare(figure, part, whole, limit) {
    const isProblem = whole > 0 && part / whole >= limit;
    figure.classList.toggle("is-problem", isProblem);
    return isProblem;
  }

  function showContainers(containers, problems) {
    let held = 0;
    containers.forEach((container) => {
      const view = part(container.name, container.name, true);
      view.name.href = container.id ? `/web-log/container/${container.id}` : "/web-log/";
      view.problem.hidden = !container.problem;
      view.problem.textContent = container.problem
        ? server.dataset[container.problem].replace("{ago}", ago(container.restarted_ago ?? 0)) : "";
      if (container.problem) problems.push(`${container.name} ${view.problem.textContent}`);
      view.item.classList.toggle("is-problem", Boolean(container.problem));
      view.segment.classList.toggle("is-problem", Boolean(container.problem));
      showMemory(view, container.memory);
      held += container.memory ?? 0;
    });
    return held;
  }

  function show({ memory, disk, cpu, containers }) {
    const problems = [];
    const availableFigure = server.querySelector("[data-available]");
    const diskFigure = server.querySelector("[data-disk]");
    availableFigure.textContent = size(memory.available);
    diskFigure.textContent = percent(disk.used, disk.total);
    const memoryUsed = memory.total - memory.available;
    if (checkShare(availableFigure.parentElement, memoryUsed, memory.total, 0.9)) {
      problems.push(report.dataset.memory);
    }
    if (checkShare(diskFigure.parentElement, disk.used, disk.total, 0.9)) problems.push(report.dataset.disk);
    // A share of time needs two readings; the second one follows shortly.
    if (lastCpu && cpu.total > lastCpu.total) {
      server.querySelector("[data-cpu]").textContent =
        percent(cpu.busy - lastCpu.busy, cpu.total - lastCpu.total);
    }
    lastCpu = cpu;
    // Some swap in use is normal; it is worth a word once half of it is gone.
    swap.hidden = !checkShare(swap, memory.swap_used, memory.swap_total, 0.5);
    if (!swap.hidden) problems.push(report.dataset.swap);
    swap.querySelector("b").textContent = percent(memory.swap_used, memory.swap_total || 1);

    if (containers) {
      const held = showContainers(containers, problems);
      const rest = part("rest", server.dataset.rest, false);
      rest.segment.classList.add("is-rest");
      showMemory(rest, Math.max(memoryUsed - held, 0));
    }
    free.className = "is-free";
    free.style.flexGrow = memory.available;
    if (containers && !free.isConnected) {
      band.append(...[...parts.values()].map(({ segment }) => segment), free);
      list.append(...[...parts.values()].map(({ item }) => item));
    }
    // Without the containers she cannot say that all is well.
    if (containers || problems.length) sayProblems(problems);
    else say(report.dataset.noContainers);
    status.textContent = containers ? "" : server.dataset.noContainers;
    server.classList.remove("is-stale");
  }

  async function refresh() {
    clearTimeout(timer);
    if (loading || document.hidden) return;
    loading = true;
    let next = REFRESH;
    try {
      const response = await fetch("/api/server", { cache: "no-store" });
      if (response.status === 401) {
        // Signed out elsewhere, or the session ended: back to the visitors' page.
        location.reload();
        return;
      }
      if (!response.ok) throw new Error(response.status);
      if (!lastCpu) next = 1000;
      show(await response.json());
    } catch {
      say(report.dataset.noServer);
      status.textContent = server.dataset.stale;
      server.classList.add("is-stale");
    } finally {
      loading = false;
    }
    timer = setTimeout(refresh, next);
  }

  function focusPart(key) {
    band.classList.toggle("has-focus", Boolean(key));
    parts.forEach(({ segment, item }, name) => {
      segment.classList.toggle("is-focus", name === key);
      item.classList.toggle("is-focus", name === key);
    });
  }

  let pinned = false;
  const showAmounts = (visible) => list.classList.toggle("shows-amounts", visible || pinned);
  list.addEventListener("pointerover", (event) => {
    if (event.pointerType === "mouse") focusPart(event.target.closest("li")?.dataset.part);
  });
  list.addEventListener("pointerleave", () => focusPart());
  band.addEventListener("pointerenter", (event) => {
    if (event.pointerType === "mouse") showAmounts(true);
  });
  band.addEventListener("pointerleave", () => showAmounts(false));
  band.addEventListener("click", () => {
    pinned = !pinned;
    band.setAttribute("aria-pressed", pinned);
    showAmounts(false);
  });

  document.addEventListener("visibilitychange", refresh);
  refresh();
})();
