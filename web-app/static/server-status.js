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
  // From late evening until mid-morning the page has no report: she keeps it to herself.
  const report = document.querySelector("[data-report]");
  const words = report?.dataset ?? {};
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
    const note = document.createElement("span");
    const amount = document.createElement("span");
    name.textContent = label;
    note.className = "home-note";
    note.hidden = true;
    amount.className = "home-amount";
    item.append(name, amount, note);
    item.dataset.part = key;
    const created = { segment, item, name, note, amount };
    parts.set(key, created);
    return created;
  }

  function showMemory({ segment, amount }, bytes) {
    segment.style.flexGrow = bytes || 0;
    segment.hidden = !bytes;
    amount.textContent = bytes === null ? "—" : size(bytes);
  }

  function say(sentence, isProblem = false) {
    if (!report) return;
    // An unchanged sentence stays untouched, so a screen reader hears it once.
    if (report.textContent !== sentence) report.textContent = sentence;
    report.classList.toggle("is-problem", isProblem);
  }

  // Everything amber on the server sheet is a problem here, and the other way round.
  function sayProblems(problems) {
    if (!report) return;
    if (!problems.length) return say(words.fine);
    if (problems.length > 1) return say(words.many.replace("{count}", problems.length), true);
    return say(words.one.replace("{what}", problems[0]), true);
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
      // A restart it has recovered from stays as a quiet note; only a problem is amber and reported.
      const note = container.problem ?? (container.restarted_ago === null ? null : "restarted");
      view.note.hidden = !note;
      view.note.textContent = note ? server.dataset[note].replace("{ago}", ago(container.restarted_ago)) : "";
      if (container.problem) problems.push(`${container.name} ${view.note.textContent}`);
      view.item.classList.toggle("is-problem", Boolean(container.problem));
      view.segment.classList.toggle("is-problem", Boolean(container.problem));
      showMemory(view, container.memory);
      held += container.memory ?? 0;
    });
    return held;
  }

  // Without news of the containers the band only tells used from free: old figures
  // beside the machine's current ones would add up to something that never was.
  function forgetContainers() {
    focusPart();
    parts.forEach(({ segment, item, note, amount }) => {
      segment.hidden = true;
      item.classList.remove("is-problem");
      note.hidden = true;
      amount.textContent = "";
    });
    return 0;
  }

  function show({ memory, disk, cpu, containers }) {
    const problems = [];
    const availableFigure = server.querySelector("[data-available]");
    const diskFigure = server.querySelector("[data-disk]");
    availableFigure.textContent = size(memory.available);
    diskFigure.textContent = percent(disk.used, disk.total);
    const memoryUsed = memory.total - memory.available;
    if (checkShare(availableFigure.parentElement, memoryUsed, memory.total, 0.9)) {
      problems.push(words.memory);
    }
    if (checkShare(diskFigure.parentElement, disk.used, disk.total, 0.9)) problems.push(words.disk);
    // A share of time needs two readings; the second one follows shortly.
    if (lastCpu && cpu.total > lastCpu.total) {
      server.querySelector("[data-cpu]").textContent =
        percent(cpu.busy - lastCpu.busy, cpu.total - lastCpu.total);
    }
    lastCpu = cpu;
    // Some swap in use is normal; it is worth a word once half of it is gone.
    swap.hidden = !checkShare(swap, memory.swap_used, memory.swap_total, 0.5);
    if (!swap.hidden) problems.push(words.swap);
    swap.querySelector("b").textContent = percent(memory.swap_used, memory.swap_total || 1);

    const held = containers ? showContainers(containers, problems) : forgetContainers();
    const rest = part("rest", server.dataset.rest, false);
    rest.segment.classList.add("is-rest");
    showMemory(rest, Math.max(memoryUsed - held, 0));
    if (!containers) rest.amount.textContent = "";
    free.className = "is-free";
    free.style.flexGrow = memory.available;
    list.classList.toggle("is-unknown", !containers);
    if (!free.isConnected) band.append(rest.segment, free);
    if (containers && !rest.item.isConnected) {
      const known = containers.map(({ name }) => parts.get(name));
      rest.segment.before(...known.map(({ segment }) => segment));
      list.append(...known.map(({ item }) => item), rest.item);
    }
    // Without the containers she cannot say that all is well.
    if (containers || problems.length) sayProblems(problems);
    else say(words.noContainers);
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
      say(words.noServer);
      status.textContent = server.dataset.stale;
      server.classList.add("is-stale");
    } finally {
      loading = false;
    }
    timer = setTimeout(refresh, next);
  }

  // Pointing at a name lights up its stretch of the band.
  function focusPart(key) {
    band.classList.toggle("has-focus", Boolean(key));
    parts.forEach(({ segment }, name) => segment.classList.toggle("is-focus", name === key));
  }

  list.addEventListener("pointerover", (event) => {
    if (event.pointerType !== "mouse" || list.classList.contains("is-unknown")) return;
    focusPart(event.target.closest("li")?.dataset.part);
  });
  list.addEventListener("pointerleave", () => focusPart());

  const toggle = server.querySelector("[data-containers-toggle]");
  toggle.addEventListener("click", () => {
    toggle.setAttribute("aria-expanded", String(toggle.getAttribute("aria-expanded") !== "true"));
  });

  document.addEventListener("visibilitychange", refresh);
  refresh();
})();
