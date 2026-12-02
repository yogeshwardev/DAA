/* Shared effects for both pages: film grain, scroll progress, intro curtain,
 * heading word reveals, kicker text scramble, magnetic buttons, card
 * spotlights and the footer wordmark. */
"use strict";
(() => {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const fine = matchMedia("(hover: hover)").matches;
  const add = (cls, parent = document.body) => { const d = document.createElement("div"); d.className = cls; parent.appendChild(d); return d; };

  /* grain + scroll progress + nav border */
  add("grain");
  const bar = add("scroll-bar");
  const nav = document.querySelector(".nav");
  const onScroll = () => {
    if (nav) nav.classList.toggle("scrolled", scrollY > 8);
    const max = document.documentElement.scrollHeight - innerHeight;
    bar.style.transform = `scaleX(${max > 0 ? scrollY / max : 0})`;
  };
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  /* intro curtain: a typo gets struck out and corrected, once per session */
  if (document.body.dataset.intro !== undefined && !reduced && !sessionStorage.getItem("ta-intro")) {
    sessionStorage.setItem("ta-intro", "1");
    const c = add("intro");
    c.innerHTML = '<div class="word">Typo <s>Asistant</s> <em>Assistant</em></div>';
    document.documentElement.style.overflow = "hidden";
    setTimeout(() => { c.classList.add("out"); document.documentElement.style.overflow = ""; }, 1650);
    setTimeout(() => c.remove(), 2700);
  }

  /* split headings into words that rise out of a mask */
  document.querySelectorAll("[data-split]").forEach((h) => {
    let i = 0;
    h.innerHTML = h.textContent.trim().split(/\s+/).map((w) => `<span class="w"><span style="--i:${i++}">${w}</span></span>`).join(" ");
    if (!h.closest(".reveal")) requestAnimationFrame(() => requestAnimationFrame(() => h.classList.add("in")));
  });

  /* reveal on scroll (pages that do not run their own observer) */
  if (document.body.dataset.ownReveal === undefined) {
    const io = new IntersectionObserver((es) => es.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("in"); e.target.dispatchEvent(new Event("reveal")); io.unobserve(e.target); }
    }), { threshold: 0.15 });
    document.querySelectorAll(".reveal").forEach((el) => io.observe(el));
  }

  /* footer wordmark: one span per letter so each can lift on hover */
  const wm = document.getElementById("wordmark");
  if (wm) wm.innerHTML = [...wm.textContent].map((ch) => ch === " " ? " " : `<span>${ch}</span>`).join("");

  if (reduced) return;

  /* kicker labels decode from random glyphs when they scroll in */
  const glyphs = "abcdefghijklmnopqrstuvwxyz#/_<>01";
  const scramble = (el) => {
    const final = el.dataset.text || (el.dataset.text = el.textContent);
    const t0 = performance.now(), dur = 750;
    const id = setInterval(() => {
      const p = (performance.now() - t0) / dur;
      if (p >= 1 || document.hidden) { clearInterval(id); el.textContent = final; return; }
      el.textContent = [...final].map((ch, i) => (ch === " " || i < p * final.length) ? ch : glyphs[(Math.random() * glyphs.length) | 0]).join("");
    }, 40);
    setTimeout(() => { clearInterval(id); el.textContent = final; }, dur + 200);   // always lands on the real text
  };
  const so = new IntersectionObserver((es) => es.forEach((e) => {
    if (e.isIntersecting) { scramble(e.target); so.unobserve(e.target); }
  }), { threshold: 1 });
  document.querySelectorAll("[data-scramble]").forEach((el) => so.observe(el));

  if (!fine) return;

  /* cursor spotlight + glowing border on cards */
  document.addEventListener("pointermove", (e) => {
    const card = e.target.closest(".fcard, .tcard, .key-card, .panel");
    if (!card) return;
    const r = card.getBoundingClientRect();
    card.style.setProperty("--mx", `${e.clientX - r.left}px`);
    card.style.setProperty("--my", `${e.clientY - r.top}px`);
  }, { passive: true });

  /* magnetic buttons */
  document.querySelectorAll(".btn").forEach((b) => {
    b.addEventListener("pointermove", (e) => {
      const r = b.getBoundingClientRect();
      b.style.transform = `translate(${(e.clientX - r.left - r.width / 2) * 0.2}px, ${(e.clientY - r.top - r.height / 2) * 0.3}px)`;
    });
    b.addEventListener("pointerleave", () => { b.style.transform = ""; });
  });
})();
