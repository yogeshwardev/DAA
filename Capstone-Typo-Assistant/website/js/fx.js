/* Shared page behaviour: nav border once scrolled, and a short fade-in for
 * sections as they scroll into view. */
"use strict";
(() => {
  const nav = document.querySelector(".nav");
  const onScroll = () => { if (nav) nav.classList.toggle("scrolled", scrollY > 8); };
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  /* reveal on scroll (pages that do not run their own observer) */
  if (document.body.dataset.ownReveal === undefined) {
    const io = new IntersectionObserver((es) => es.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("in"); e.target.dispatchEvent(new Event("reveal")); io.unobserve(e.target); }
    }), { threshold: 0.15 });
    document.querySelectorAll(".reveal").forEach((el) => io.observe(el));
  }
})();
