document.addEventListener("DOMContentLoaded", () => {
  const toc = document.querySelector("[data-article-toc]");
  if (!toc) {
    return;
  }

  // Portrait screens show the same entries, in the same order, as dashes.
  const rail = document.querySelector("[data-article-toc-rail]");
  const dashes = Array.from(rail.querySelectorAll("a"));

  const sections = Array.from(toc.querySelectorAll("[data-toc-link]"))
    .map((link, index) => {
      const id = link.getAttribute("href").slice(1);
      const parentItem = link.parentElement.parentElement.closest("li");
      return {
        id,
        link,
        dash: dashes[index],
        parentLink: parentItem?.querySelector("[data-toc-link]"),
        section: document.getElementById(id),
      };
    })
    .filter(({ section }) => section);

  if (sections.length === 0) {
    return;
  }

  let activeId = null;
  const mark = document.createElement("span");
  mark.className = "article-toc-mark";
  mark.setAttribute("aria-hidden", "true");

  const placeMark = () => {
    const link = toc.querySelector(".is-active");
    if (!link) {
      return;
    }
    mark.style.transform = `translateY(${link.offsetTop}px)`;
    // Joining the page already in place keeps the first position from sliding.
    if (!mark.isConnected) {
      toc.append(mark);
    }
  };

  const setActive = (nextActiveId) => {
    const active = sections.find(({ id }) => id === nextActiveId);
    sections.forEach(({ link, dash }) => {
      link.classList.toggle("is-active", link === active?.link);
      link.classList.toggle("is-current-branch", link === active?.parentLink);
      dash.classList.toggle("is-active", link === active?.link);
    });
    active?.link.scrollIntoView({ block: "nearest", inline: "nearest" });
    placeMark();
  };

  // The section being read is the last one whose heading has passed the
  // reading line, so jumps, reloads and fast scrolls all land on the same
  // answer. A short last section never reaches the line, so the end of the
  // page selects it.
  const atPageEnd = () =>
    window.scrollY > 0 &&
    window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;

  const sectionInView = () => {
    if (atPageEnd()) {
      return sections[sections.length - 1].id;
    }

    const readingLine = window.innerHeight * 0.25;
    let currentId = sections[0].id;
    for (const { id, section } of sections) {
      if (section.getBoundingClientRect().top > readingLine) {
        break;
      }
      currentId = id;
    }
    return currentId;
  };

  let frame = 0;
  const update = () => {
    frame = 0;
    const nextActiveId = sectionInView();
    if (nextActiveId !== activeId) {
      activeId = nextActiveId;
      setActive(nextActiveId);
    }
  };
  const scheduleUpdate = () => {
    if (!frame) {
      frame = window.requestAnimationFrame(update);
    }
  };

  const selectClicked = (event) => {
    const nextActiveId = event.target.closest("a")?.getAttribute("href").slice(1);
    if (!nextActiveId) {
      return;
    }

    activeId = nextActiveId;
    setActive(nextActiveId);
  };
  toc.addEventListener("click", selectClicked);
  rail.addEventListener("click", selectClicked);

  // Dashes near the pointer grow with it, the closest most, so moving along
  // the rail runs through them like a wave.
  const waveReach = 44;
  rail.addEventListener("pointermove", (event) => {
    for (const dash of dashes) {
      const { top, height } = dash.getBoundingClientRect();
      const distance = Math.min(Math.abs(top + height / 2 - event.clientY), waveReach);
      const growth = (1 + Math.cos((Math.PI * distance) / waveReach)) / 2;
      dash.style.setProperty("--growth", growth.toFixed(3));
    }
  });
  rail.addEventListener("pointerleave", () => {
    dashes.forEach((dash) => dash.style.removeProperty("--growth"));
  });

  window.addEventListener("scroll", scheduleUpdate, { passive: true });
  window.addEventListener("resize", scheduleUpdate);
  update();
  // Entries move when the column's width or the font changes how they wrap.
  new ResizeObserver(placeMark).observe(toc.querySelector("ol"));
});
