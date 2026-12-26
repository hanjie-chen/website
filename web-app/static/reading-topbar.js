// Tell the top bar and the note how far the page has been scrolled, so the bar can
// leave with the page and the note can settle beside the moon; article-details.css
// decides where that applies and how the bar comes back.
(() => {
  const navbar = document.querySelector(".navbar-custom");
  const article = document.querySelector(".article-body");
  if (!navbar || !article) {
    return;
  }

  // Far enough for the bar's shadow to clear the screen too.
  const travel = navbar.offsetHeight + 10;
  const wheelNotch = 100;
  const update = () => {
    const scrolled = Math.max(window.scrollY, 0);
    navbar.style.setProperty("--bar-lift", `${Math.min(scrolled, travel)}px`);
    article.style.setProperty("--first-notch", Math.min(scrolled / wheelNotch, 1));
  };
  window.addEventListener("scroll", update, { passive: true });
  update();
  navbar.classList.add("leaves-with-page");
})();
