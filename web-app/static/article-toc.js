document.addEventListener("DOMContentLoaded", () => {
  const toc = document.querySelector("[data-article-toc]");
  if (!toc) {
    return;
  }

  const sections = Array.from(toc.querySelectorAll("[data-toc-link]"))
    .map((link) => {
      const id = link.getAttribute("href").slice(1);
      const parentItem = link.parentElement.parentElement.closest("li");
      return {
        id,
        link,
        parentLink: parentItem?.querySelector("[data-toc-link]"),
        section: document.getElementById(id),
      };
    })
    .filter(({ section }) => section);

  if (sections.length === 0) {
    return;
  }

  let activeId = null;

  const setActive = (nextActiveId) => {
    const active = sections.find(({ id }) => id === nextActiveId);
    sections.forEach(({ link }) => {
      link.classList.toggle("is-active", link === active?.link);
      link.classList.toggle("is-current-branch", link === active?.parentLink);
    });
    active?.link.scrollIntoView({ block: "nearest", inline: "nearest" });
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

  toc.addEventListener("click", (event) => {
    const link = event.target.closest("[data-toc-link]");
    if (!link) {
      return;
    }

    const nextActiveId = link.getAttribute("href")?.slice(1);
    if (!nextActiveId) {
      return;
    }

    activeId = nextActiveId;
    setActive(nextActiveId);
  });

  window.addEventListener("scroll", scheduleUpdate, { passive: true });
  window.addEventListener("resize", scheduleUpdate);
  update();
});
