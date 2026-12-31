// Finds a place of a note's page in its Markdown source and the other way round, so
// that opening the editor, previewing and leaving all keep the reader's place.
//
// The two texts are matched by section and by the first words of a block, which is
// close but never exact.
window.createNotePlace = (article, { top: highest, landing }) => {
  const follows = (a, b) => Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
  // The site glides to its anchors; keeping the place must not look like a movement.
  const jump = (y) => window.scrollTo({ top: y, behavior: "instant" });

  const blocks = () => [...article.querySelectorAll("h2,h3,h4,h5,h6,p,li,pre,tr,img")].filter((block) => block.offsetHeight);
  const headings = () => [...article.querySelectorAll("h2,h3,h4,h5,h6")].filter((heading) => heading.id);
  const firstInSight = () => blocks().find((block) => block.getBoundingClientRect().bottom > highest + 12);

  // Without link addresses, HTML, Markdown marks, spaces and the mark of a list item.
  const words = (text) => text
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/<[^>]+>/g, "")
    .replace(/[*_`~\\#>|\s]/g, "")
    .replace(/^(?:[-+]|\d+[.)])/, "");
  const opening = (text) => words(text).slice(0, 14);

  // The headings the page shows, by line; like notes/build.py, the first `#` is the title.
  function sourceHeadings(text) {
    const found = [];
    let fence = null;
    let inFrontMatter = false;
    text.split("\n").forEach((line, index) => {
      if (index === 0 && line.trim() === "---") {
        inFrontMatter = true;
        return;
      }
      if (inFrontMatter) {
        inFrontMatter = line.trim() !== "---";
        return;
      }
      const mark = /^\s*(`{3,}|~{3,})(.*)$/.exec(line);
      if (fence) {
        if (mark && mark[1][0] === fence[0] && mark[1].length >= fence.length && !mark[2].trim()) fence = null;
        return;
      }
      if (mark) {
        fence = mark[1];
        return;
      }
      const heading = /^(#{1,6})\s+(.+?)(?:\s+#+)?\s*$/.exec(line);
      if (heading) {
        const title = heading[2].replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
          // HTML tags go, but not what only looks like one inside code.
          .replace(/`[^`]*`|<\/?[a-z][^>]*>/gi, (part) => (part.startsWith("`") ? part : ""))
          .replace(/[`*]/g, "");
        found.push({ line: index + 1, level: heading[1].length, text: title });
      }
    });
    const title = found.findIndex(({ level }) => level === 1);
    if (title >= 0) found.splice(title, 1);
    return found;
  }

  // What stands between a heading and the next one: its blocks, or its lines. -1 is
  // what comes before the first heading.
  const blocksOf = (index, tags) => {
    const starts = tags[index];
    const ends = tags[index + 1];
    return blocks().filter((block) => (!starts || block === starts || follows(starts, block))
      && !(ends && (block === ends || follows(ends, block))));
  };
  const linesOf = (index, found, total) => [
    index < 0 ? 1 : found[index].line,
    index + 1 < found.length ? found[index + 1].line - 1 : total,
  ];

  // The place in the page now, or null at its top.
  function inPage() {
    if (window.scrollY < 60) return null;
    const block = firstInSight() || blocks().at(-1);
    if (!block) return null;
    const tags = headings();
    const index = tags.findLastIndex((heading) => heading === block || follows(heading, block));
    const section = blocksOf(index, tags);
    return {
      index,
      headingCount: tags.length,
      opening: opening((block.innerText || "").trim().split("\n")[0]),
      share: section.indexOf(block) / Math.max(section.length, 1),
      top: block.getBoundingClientRect().top,
    };
  }

  function lineOf(place, text) {
    const lines = text.split("\n");
    const found = sourceHeadings(text);
    const [first, last] = found.length === place.headingCount
      ? linesOf(place.index, found, lines.length) : [1, lines.length];
    const near = Math.round(first + place.share * (last - first));
    // The same words may come more than once: take the nearest to where they should be.
    let best = 0;
    for (let line = first; place.opening && line <= last; line += 1) {
      if (words(lines[line - 1]).includes(place.opening) && (!best || Math.abs(line - near) < Math.abs(best - near))) {
        best = line;
      }
    }
    return best || near;
  }

  function showLine(line, text, top = landing) {
    const lines = text.split("\n");
    const found = sourceHeadings(text);
    const tags = headings();
    const alike = found.length === tags.length;
    const index = found.findLastIndex((heading) => heading.line <= line);
    const section = alike ? blocksOf(index, tags) : blocks();
    if (line <= 1 || !section.length) {
      jump(0);
      return;
    }
    const [first, last] = alike ? linesOf(index, found, lines.length) : [1, lines.length];
    const near = Math.min(section.length - 1, Math.floor(((line - first) / (last - first + 1)) * section.length));
    let target = section[near];
    let within = 0;
    // A line may be blank or only a mark, so the next few may tell.
    for (let next = line; next <= Math.min(line + 3, last); next += 1) {
      const start = opening(lines[next - 1]);
      const same = start.length > 1 ? section.filter((block) => words(block.innerText || "").includes(start)) : [];
      if (same.length) {
        const distance = (block) => Math.abs(section.indexOf(block) - near);
        target = same.reduce((a, b) => (distance(b) < distance(a) ? b : a));
        if (target.matches("pre")) {
          // One block holds many lines: go to the right one.
          const rows = target.innerText.trimEnd().split("\n");
          const row = Math.max(rows.findIndex((content) => words(content).includes(start)), 0);
          within = (row / rows.length) * target.offsetHeight;
        }
        break;
      }
    }
    jump(target.getBoundingClientRect().top + within + window.scrollY - top);
  }

  // An exact place to come back to. It hangs on a block, because images still
  // loading above would shift a page position.
  function anchor() {
    const block = firstInSight();
    return { y: window.scrollY, block, top: block?.getBoundingClientRect().top };
  }
  function returnTo({ y, block, top }) {
    jump(block?.isConnected ? block.getBoundingClientRect().top + window.scrollY - top : y);
  }

  return { jump, headings, sourceHeadings, inPage, lineOf, showLine, anchor, returnTo };
};
