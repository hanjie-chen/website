// The note editor puts a new text and list in place; what followed the old ones stops.
let stopFollowingNote = () => {};
const followNote = () => {
  stopFollowingNote();
  const following = new AbortController();
  const { signal } = following;
  const observers = [];
  stopFollowingNote = () => {
    following.abort();
    observers.forEach((observer) => observer.disconnect());
  };

  const toc = document.querySelector("[data-article-toc]");
  if (!toc) {
    return;
  }

  // The same entries, in the same order, are dashes on portrait screens and a
  // sheet on touch screens.
  const rail = document.querySelector("[data-article-toc-rail]");
  const sheet = document.querySelector("[data-article-toc-sheet]");
  const dashes = Array.from(rail.querySelectorAll("a"));
  const sheetLinks = Array.from(sheet.querySelectorAll("a"));

  const sections = Array.from(toc.querySelectorAll("a"))
    .map((link, index) => {
      const id = link.getAttribute("href").slice(1);
      const parentItem = link.parentElement.parentElement.closest("li");
      return {
        id,
        link,
        copies: [dashes[index], sheetLinks[index]],
        parentLink: parentItem?.querySelector("a"),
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

  // Scrolls only the list. scrollIntoView would also make the entry the place the
  // next Tab starts from, skipping the top bar.
  const keepInView = (link) => {
    const list = toc.getBoundingClientRect();
    const entry = link.getBoundingClientRect();
    if (entry.top < list.top) {
      toc.scrollTop -= list.top - entry.top;
    } else if (entry.bottom > list.bottom) {
      toc.scrollTop += entry.bottom - list.bottom;
    }
  };

  const setActive = (nextActiveId) => {
    const active = sections.find(({ id }) => id === nextActiveId);
    sections.forEach(({ link, copies }) => {
      link.classList.toggle("is-active", link === active?.link);
      link.classList.toggle("is-current-branch", link === active?.parentLink);
      copies.forEach((copy) => copy.classList.toggle("is-active", link === active?.link));
    });
    if (active) {
      keepInView(active.link);
    }
    placeMark();
  };

  // The section being read is the last one whose heading has passed the
  // reading line, so jumps, reloads and fast scrolls all land on the same
  // answer. A short last section never reaches the line, so the end of the
  // page selects it.
  const atPageEnd = () =>
    window.scrollY > 0 &&
    window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;

  // A section jumped to keeps the mark until the reader moves on: after a short
  // one, the next heading is already past the reading line.
  let jumpedId = null;

  const sectionInView = () => {
    if (jumpedId) {
      return jumpedId;
    }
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

    jumpedId = nextActiveId;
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

  sheet.addEventListener("click", (event) => {
    if (event.target.closest("a")) {
      selectClicked(event);
      sheet.hidePopover();
    }
  });
  sheet.addEventListener("toggle", () => {
    sheet.querySelector(".is-active")?.scrollIntoView({ block: "nearest", behavior: "instant" });
  });

  // Browsers spend a tap on a gliding page on stopping it, so the button only
  // shows while the page rests, when a tap reaches it: after scrolling back a
  // little, at the top and at the end.
  const button = document.querySelector("[data-article-toc-button]");
  let lastScrollY = window.scrollY;
  let scrolledBack = 0;
  let restTimer = 0;
  const showButtonAtRest = () => {
    const shown = window.scrollY < 80 || scrolledBack > 24 || atPageEnd();
    button.classList.toggle("is-away", !shown);
  };
  const updateButton = () => {
    const delta = window.scrollY - lastScrollY;
    if (delta === 0) {
      return;
    }
    lastScrollY = window.scrollY;
    scrolledBack = delta < 0 ? scrolledBack - delta : 0;
    button.classList.add("is-away");
    window.clearTimeout(restTimer);
    restTimer = window.setTimeout(showButtonAtRest, 150);
  };

  window.addEventListener("scroll", updateButton, { passive: true, signal });
  window.addEventListener("scroll", scheduleUpdate, { passive: true, signal });
  window.addEventListener("resize", scheduleUpdate, { signal });
  // A press comes before the click that jumps, so it only ends the last jump.
  for (const type of ["wheel", "touchmove", "pointerdown", "keydown"]) {
    window.addEventListener(type, () => { jumpedId = null; }, { passive: true, signal });
  }
  window.addEventListener("hashchange", () => {
    // Going back leaves the section too, without any of the above.
    if (decodeURIComponent(window.location.hash.slice(1)) !== jumpedId) {
      jumpedId = null;
      scheduleUpdate();
    }
  }, { signal });
  update();
  // Late fonts and images move the headings without a scroll.
  observers.push(new ResizeObserver(scheduleUpdate), new ResizeObserver(placeMark));
  observers[0].observe(document.querySelector(".article-body"));
  // Entries move when the column's width or the font changes how they wrap.
  observers[1].observe(toc.querySelector("ol"));
};
document.addEventListener("DOMContentLoaded", followNote);
document.addEventListener("note-rendered", followNote);
