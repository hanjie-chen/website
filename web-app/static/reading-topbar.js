// The top bar leaves with the page while a note is read. Landscape screens are told
// how far the page has been scrolled; phones, where the bar scrolls off by itself,
// when to bring it back. article-details.css does the rest.
(() => {
  const navbar = document.querySelector(".navbar-custom");
  const article = document.querySelector(".article-body");
  if (!navbar || !article) {
    return;
  }

  // The screens whose styles follow the scroll; others are spared the work.
  const landscape = window.matchMedia("(min-width: 1100px) and (hover: hover)");
  // Far enough for the bar's shadow to clear the screen too.
  const travel = navbar.offsetHeight + 10;
  const wheelNotch = 100;
  // Phones: scrolling back this far, about four lines, asks for the bar.
  const recallDistance = 120;
  // A finger resting on the bar drifts a little; only a real scroll sends it off.
  const dismissDistance = 10;

  // Without the overscroll at either end, which would read as a change of direction.
  const scrollPosition = () => {
    const end = document.documentElement.scrollHeight - window.innerHeight;
    return Math.max(Math.min(window.scrollY, end), 0);
  };

  const followScroll = () => {
    if (landscape.matches) {
      const position = scrollPosition();
      navbar.style.setProperty("--bar-lift", `${Math.min(position, travel)}px`);
      article.style.setProperty("--first-notch", Math.min(position / wheelNotch, 1));
    }
  };

  let lastPosition = scrollPosition();
  // Distance covered since the last change of direction, negative while going back.
  let run = 0;
  let restTimer = 0;
  const watchDirection = () => {
    const position = scrollPosition();
    const delta = position - lastPosition;
    lastPosition = position;
    run = Math.sign(delta) === Math.sign(run) ? run + delta : delta || run;
    if (position === 0 || run > dismissDistance) {
      navbar.classList.remove("is-recalled");
    }
    // As with the contents button, wait for the page to rest: phones spend a tap
    // on a gliding page on stopping it.
    window.clearTimeout(restTimer);
    restTimer = window.setTimeout(() => {
      if (position > 0 && run < -recallDistance) {
        navbar.classList.add("is-recalled");
      }
    }, 150);
  };

  window.addEventListener("scroll", followScroll, { passive: true });
  window.addEventListener("scroll", watchDirection, { passive: true });
  landscape.addEventListener("change", followScroll);
  followScroll();
  navbar.classList.add("leaves-with-page");
})();
