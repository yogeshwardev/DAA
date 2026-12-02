/* Landing page: hero typing demo, module visuals, benchmark charts. */
"use strict";

const $ = (s, r = document) => r.querySelector(s);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* nav border + reveal on scroll */
addEventListener("scroll", () => $("#nav").classList.toggle("scrolled", scrollY > 8), { passive: true });
const io = new IntersectionObserver((es) => es.forEach((e) => {
  if (e.isIntersecting) { e.target.classList.add("in"); e.target.dispatchEvent(new Event("reveal")); io.unobserve(e.target); }
}), { threshold: 0.18 });
document.querySelectorAll(".reveal").forEach((el) => io.observe(el));

/* ---------------------------------------------------- hero typing demo */
const body = $("#mock-body");
let tokens = [];            // [{t: text, c: css class}]
let popup = null;

function render() {
  body.innerHTML = tokens.map((k) => k.c ? `<span class="${k.c}">${k.t}</span>` : k.t).join("") + '<span class="caret" id="caret"></span>';
}
function showPopup(mode, items, label) {
  hidePopup();
  const caret = $("#caret");
  popup = document.createElement("div");
  popup.className = "popup";
  popup.innerHTML = `<span class="mode ${mode === "fix" ? "fix" : ""}">${label || mode}</span>` +
    items.map((w, i) => `<span class="chip"><kbd>Ctrl+${i + 1}</kbd>${w}</span>`).join("");
  popup.style.top = caret.offsetTop + caret.offsetHeight + 8 + "px";
  body.appendChild(popup);
  // keep the popup inside the editor window
  popup.style.left = Math.max(12, Math.min(caret.offsetLeft - 40, body.clientWidth - popup.offsetWidth - 12)) + "px";
}
function hidePopup() { if (popup) { popup.remove(); popup = null; } }
function flashChip(i) { if (popup) popup.querySelectorAll(".chip")[i].classList.add("sel"); }

async function type(text, speed = 70) {
  for (const ch of text) {
    const last = tokens[tokens.length - 1];
    if (last && !last.w) last.t += ch; else tokens.push({ t: ch });   // never glue text onto a word token
    render();
    await sleep(speed + Math.random() * 50);
  }
}
async function typeWord(word, { speed = 80, popupAt, mode, items, label } = {}) {
  tokens.push({ t: "", c: "", w: true });
  const tok = tokens[tokens.length - 1];
  for (let i = 0; i < word.length; i++) {
    tok.t += word[i]; render();
    if (popupAt && i + 1 >= popupAt) showPopup(mode, items, label);
    await sleep(speed + Math.random() * 50);
  }
  return tok;
}
async function fix(tok, to) {
  tok.t = to; tok.c = "fixed"; render(); hidePopup();
  await sleep(500);
}

async function heroLoop() {
  if (reduced) { tokens = [{ t: "I will receive the message tomorrow. Thank you!" }]; render(); return; }
  for (;;) {
    tokens = []; render(); await sleep(700);
    await type("I will ");
    let w = await typeWord("recieve", { popupAt: 7, mode: "spelling", items: ["receive", "relieve"] });
    await sleep(300); await type(" ");
    await fix(w, "receive"); w.c = "";
    w = await typeWord("teh");
    await type(" "); await fix(w, "the"); w.c = "";
    w = await typeWord("mesage", { popupAt: 6, mode: "spelling", items: ["message"] });
    await sleep(500); flashChip(0); await sleep(450);
    await fix(w, "message"); w.c = ""; await type(" ");
    w = await typeWord("tomorow");
    await type(". "); w.t = "tomorrow"; w.c = "fixed"; render(); await sleep(600); w.c = "";
    w = await typeWord("Thank");
    await type(" "); showPopup("next", ["you", "the", "all"], "next word");
    await sleep(900); flashChip(0); await sleep(400); hidePopup();
    tokens.push({ t: "you", c: "fixed" }); render(); await sleep(400);
    await type("!");
    await sleep(2600);
  }
}
heroLoop();

/* --------------------------------------------- module 1: trie walk */
const trieEl = $("#trie-demo");
const path = "algo";
trieEl.innerHTML = '<div class="tnode on">·</div>' + [...path].map((c) => `<span class="tarrow">→</span><div class="tnode">${c}</div>`).join("");
async function trieAnim() {
  const nodes = trieEl.querySelectorAll(".tnode");
  const out = $("#trie-out");
  for (;;) {
    nodes.forEach((n, i) => i && n.classList.remove("on"));
    out.innerHTML = "";
    for (let i = 1; i < nodes.length; i++) { await sleep(520); nodes[i].classList.add("on"); }
    await sleep(400);
    out.innerHTML = '10 words below this node · top 3: <b style="color:var(--accent)">algorithm</b> · algorithms · algonquin<br><span style="color:var(--ink-3)">found after visiting only 19 nodes</span>';
    await sleep(3400);
  }
}
trieEl.closest(".module").addEventListener("reveal", trieAnim, { once: true });

/* --------------------------------------------- module 2: heap bars */
const heapEl = $("#heap-demo");
// min-heap array order produced by heapq for the top 5 of "th"
const heap = [["their", 782849411], ["they", 883223816], ["this", 3228469771], ["the", 23135851162], ["that", 3400031103]];
heapEl.innerHTML = heap.map(([w], i) => `<div class="${i === 0 ? "min" : ""}" style="height:0"><span>${w}</span></div>`).join("");
heapEl.closest(".module").addEventListener("reveal", async () => {
  const bars = heapEl.querySelectorAll("div");
  const max = Math.log10(Math.max(...heap.map((x) => x[1])));
  for (let i = 0; i < bars.length; i++) {
    await sleep(220);
    bars[i].style.height = (Math.log10(heap[i][1]) / max) * 100 + "%";
  }
}, { once: true });

/* --------------------------------------------- module 3: DP table */
const dpEl = $("#dp-demo");
const A = "recieve", B = "receive";
const D = TA.levenshteinTable(A, B), P = TA.dpPath(D, A, B);
dpEl.innerHTML = `<tr><th></th><th>ε</th>${[...B].map((c) => `<th>${c}</th>`).join("")}</tr>` +
  D.map((row, i) => `<tr><th>${i ? A[i - 1] : "ε"}</th>${row.map((v, j) => `<td data-i="${i}" data-j="${j}">${v}</td>`).join("")}</tr>`).join("");
dpEl.closest(".module").addEventListener("reveal", async () => {
  for (let i = 0; i <= A.length; i++) {
    dpEl.querySelectorAll(`td[data-i="${i}"]`).forEach((td) => td.classList.add("lit"));
    await sleep(110);
  }
  for (const [i, j] of P.reverse()) {
    dpEl.querySelector(`td[data-i="${i}"][data-j="${j}"]`).classList.add("path");
    await sleep(90);
  }
  dpEl.querySelector(`td[data-i="${A.length}"][data-j="${B.length}"]`).classList.add("ans");
}, { once: true });

/* --------------------------------------------- benchmark charts */
function barsInto(el, rows, max, fmt) {
  el.innerHTML = rows.map((r) => `
    <div class="bar-row"><div>${r.label}</div>
      <div class="bar-pair">
        <div class="bar brute" data-w="${(r.a / max) * 100}">${fmt(r.a)}</div>
        <div class="bar bk" data-w="${(r.b / max) * 100}">${fmt(r.b)}</div>
      </div></div>`).join("");
  el.closest(".reveal").addEventListener("reveal", () => setTimeout(() =>
    el.querySelectorAll(".bar").forEach((b) => { b.style.width = Math.max(b.dataset.w, 3) + "%"; }), 150), { once: true });
}

fetch("data/benchmarks.json").then((r) => r.json()).then((R) => {
  const sc = R.module3_bktree.scaling;
  const maxBrute = Math.max(...sc.map((s) => s.brute_ms_avg));
  barsInto($("#bk-bars"), sc.map((s) => ({ label: s.N.toLocaleString("en-US") + " words", a: s.brute_ms_avg, b: s.d1.bk_ms_avg })),
    maxBrute, (v) => (v >= 100 ? Math.round(v) : v.toFixed(1)) + " ms");
  const h = R.module2.hit_rate_pct;
  barsInto($("#hit-bars"), [1, 2, 3, 4].map((p) => ({ label: `${p} letter${p > 1 ? "s" : ""}`, a: h[`k5_p${p}`], b: h[`k10_p${p}`] })),
    100, (v) => v + "%");
  $("#m-latency").textContent = R.module2.latency_ms.pruned.avg + " ms";
  $("#m-acc").textContent = R.module3_accuracy.real.top1_pct + "%";
}).catch(() => {
  $("#bk-bars").innerHTML = '<p class="empty">Serve the site over http (python -m http.server) to load the benchmark data.</p>';
});

/* =====================================================================
 * Effects for the home page
 * ===================================================================== */
const esc = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;");
const onReveal = (el, fn) => el && el.addEventListener("reveal", fn, { once: true });

/* --------------------------------------- count-up numbers */
function countUp(el) {
  const end = +el.dataset.count, dec = +el.dataset.dec || 0, suf = el.dataset.suffix || "";
  const t0 = performance.now(), dur = 1400;
  const fmt = (v) => dec ? v.toFixed(dec) : Math.round(v).toLocaleString("en-US");
  const step = (t) => {
    const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 4);
    el.textContent = fmt(end * e) + suf;
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
if (!reduced) {
  document.querySelectorAll(".stat [data-count]").forEach((el) => onReveal(el.closest(".reveal"), () => countUp(el)));
  setTimeout(() => countUp($("#m-words")), 1000);
}

/* --------------------------------------- hero: a Trie grows behind the text */
(function trieBackground() {
  const cv = $("#trie-bg");
  if (!cv || reduced) return;
  const words = ["algorithm", "algebra", "align", "alpha", "also", "type", "typo", "typing", "tree", "trie", "the", "there", "their", "they", "this", "that",
    "receive", "recent", "record", "read", "real", "word", "world", "work", "write", "wrote", "spell", "speed", "space", "heap", "help", "hello"];
  const root = { ch: "", kids: new Map(), depth: 0 };
  for (const w of words) {
    let n = root;
    for (const c of w) { if (!n.kids.has(c)) n.kids.set(c, { ch: c, kids: new Map(), depth: n.depth + 1, parent: n }); n = n.kids.get(c); }
    n.end = true;
  }
  const nodes = [];
  let leaf = 0, maxD = 0;
  (function place(n) {
    nodes.push(n); maxD = Math.max(maxD, n.depth);
    if (!n.kids.size) { n.u = leaf++; return; }
    let s = 0; for (const k of n.kids.values()) { place(k); s += k.u; }
    n.u = s / n.kids.size;
  })(root);
  const ctx = cv.getContext("2d");
  let W, H, px = 0, py = 0, tx = 0, ty = 0;
  const pos = (n) => [W * 0.04 + (n.depth / maxD) * W * 0.92 + px * (n.depth / maxD) * 18, H * 0.08 + (n.u / (leaf - 1)) * H * 0.84 + py * (n.depth / maxD) * 14];
  const resize = () => {
    const dpr = Math.min(devicePixelRatio || 1, 2), hero = cv.parentElement;
    W = hero.clientWidth; H = hero.clientHeight;
    cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  };
  resize(); addEventListener("resize", resize);
  cv.parentElement.addEventListener("pointermove", (e) => { tx = e.clientX / innerWidth - 0.5; ty = e.clientY / innerHeight - 0.5; });

  let lit = new Map();           // node -> glow 0..1
  let current = null, t0 = performance.now();
  const pickWord = async () => {
    for (;;) {
      const w = words[(Math.random() * words.length) | 0];
      let n = root; const path = [];
      for (const c of w) { n = n.kids.get(c); path.push(n); }
      for (const p of path) { lit.set(p, 1); await sleep(110); }
      current = n; await sleep(1500); current = null;
      await sleep(500);
    }
  };
  let visible = true;
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(cv.parentElement);
  (function frame(now) {
    requestAnimationFrame(frame);
    if (!visible) return;
    px += (tx - px) * 0.05; py += (ty - py) * 0.05;
    const grow = Math.min(1, (now - t0) / 2200);           // edges grow out by depth on load
    ctx.clearRect(0, 0, W, H);
    ctx.lineWidth = 1;
    for (const n of nodes) {
      if (!n.parent) continue;
      const show = Math.max(0, Math.min(1, grow * maxD - (n.depth - 1)));
      if (!show) continue;
      const [x1, y1] = pos(n.parent), [x2, y2] = pos(n);
      const g = lit.get(n) || 0;
      ctx.strokeStyle = g > 0.02 ? `rgba(242, 201, 76, ${0.12 + g * 0.55})` : "rgba(241, 239, 232, .07)";
      ctx.beginPath(); ctx.moveTo(x1, y1);
      const mx = x1 + (x2 - x1) * show, my = y1 + (y2 - y1) * show;
      ctx.bezierCurveTo(x1 + (mx - x1) * 0.5, y1, x1 + (mx - x1) * 0.5, my, mx, my);
      ctx.stroke();
      if (show >= 1) {
        ctx.font = "11px 'IBM Plex Mono', monospace";
        ctx.fillStyle = g > 0.02 ? `rgba(242, 201, 76, ${0.25 + g * 0.75})` : "rgba(241, 239, 232, .13)";
        ctx.fillText(n.ch, x2 + 4, y2 - 4);
        ctx.beginPath(); ctx.arc(x2, y2, n === current ? 4.5 : n.end ? 2.4 : 1.6, 0, 6.283); ctx.fill();
      }
    }
    for (const [n, g] of lit) { const v = g * 0.985; if (v < 0.02 && n !== current) lit.delete(n); else lit.set(n, n === current ? 1 : v); }
  })(t0);
  setTimeout(pickWord, 2300);
})();

/* --------------------------------------- hero: the headline corrects itself */
(function kinetic() {
  const k = $("#kinetic");
  if (!k || reduced) return;
  const typos = ["rihgt", "rigth", "riht", "rite"];
  const letters = (w, cls = "") => w.split("").map((c, i) => `<span class="k-ch ${cls}" style="animation-delay:${i * 45}ms">${c}</span>`).join("");
  const setText = (w, caret) => { k.innerHTML = letters(w) + (caret ? '<span class="k-caret"></span>' : ""); };
  (async () => {
    await sleep(2600);
    for (let n = 0; ; n++) {
      let word = "right";
      for (let i = word.length; i >= 0; i--) { setText(word.slice(0, i), true); await sleep(55); }
      const typo = typos[n % typos.length];
      for (let i = 1; i <= typo.length; i++) { setText(typo.slice(0, i), true); await sleep(95 + Math.random() * 60); }
      setText(typo, false);
      k.classList.add("bad"); await sleep(1100);
      k.querySelectorAll(".k-ch").forEach((s, i) => setTimeout(() => s.classList.add("out"), i * 35));
      await sleep(260);
      k.classList.remove("bad"); k.classList.add("hl");
      k.innerHTML = letters("right", "in");
      await sleep(1300); k.classList.remove("hl");
      await sleep(2600);
    }
  })();
})();

/* --------------------------------------- hero: the editor window tilts with the pointer */
(function tilt() {
  const m = $("#mock");
  if (!m || reduced || !matchMedia("(hover: hover)").matches) return;
  $(".hero").addEventListener("pointermove", (e) => {
    const x = e.clientX / innerWidth - 0.5, y = e.clientY / innerHeight - 0.5;
    m.style.transform = `rotateY(${x * -10}deg) rotateX(${y * 8}deg)`;
  });
  $(".hero").addEventListener("pointerleave", () => { m.style.transform = ""; });
})();

/* --------------------------------------- typo ticker */
(function ticker() {
  const pairs = [["recieve", "receive"], ["teh", "the"], ["definately", "definitely"], ["seperate", "separate"], ["occured", "occurred"], ["untill", "until"],
    ["wich", "which"], ["tommorow", "tomorrow"], ["acheive", "achieve"], ["begining", "beginning"], ["beleive", "believe"], ["adress", "address"],
    ["goverment", "government"], ["enviroment", "environment"], ["neccessary", "necessary"], ["calender", "calendar"], ["wierd", "weird"], ["freind", "friend"],
    ["alot", "a lot"], ["accomodate", "accommodate"], ["existance", "existence"], ["maintainance", "maintenance"], ["publically", "publicly"], ["thier", "their"]];
  const chip = ([a, b]) => `<span class="tk"><s>${a}</s><i>→</i><b>${b}</b></span>`;
  const rows = document.querySelectorAll(".ticker-row");
  if (!rows.length) return;
  const half = pairs.length / 2;
  [pairs.slice(0, half), pairs.slice(half)].forEach((set, i) => { const h = set.map(chip).join(""); rows[i].innerHTML = h + h; });
})();

/* --------------------------------------- feature cards: tiny looping demos */
const demos = {
  async complete(el) {
    for (const [a, b] of [["algo", "rithm"], ["prob", "ably"], ["tomo", "rrow"], ["impor", "tant"]]) {
      for (let i = 1; i <= a.length; i++) { el.innerHTML = `${a.slice(0, i)}<span class="d-caret"></span>`; await sleep(130); }
      el.innerHTML = `${a}<span class="ghost">${b}</span><span class="d-caret"></span>`; await sleep(900);
      el.querySelector(".ghost").classList.add("take"); await sleep(1300);
    }
  },
  async spell(el) {
    for (const [w, s] of [["mesage", ["message", "massage"]], ["seperate", ["separate", "desperate"]], ["definately", ["definitely", "defiantly"]]]) {
      for (let i = 1; i <= w.length; i++) { el.innerHTML = `${w.slice(0, i)}<span class="d-caret"></span>`; await sleep(110); }
      el.innerHTML = `<span class="wavy">${w}</span><span class="d-caret"></span>`; await sleep(500);
      el.insertAdjacentHTML("beforeend", `<div class="mini-pop">${s.map((x) => `<span>${x}</span>`).join("")}</div>`); await sleep(1100);
      el.innerHTML = `<span class="flash">${s[0]}</span><span class="d-caret"></span>`; await sleep(1500);
    }
  },
  async auto(el) {
    for (const [w, r] of [["teh", "the"], ["adn", "and"], ["recieve", "receive"], ["becuase", "because"]]) {
      for (let i = 1; i <= w.length; i++) { el.innerHTML = `${w.slice(0, i)}<span class="d-caret"></span>`; await sleep(130); }
      await sleep(350);
      el.innerHTML = `<span class="flash">${r}</span>&nbsp;<span class="d-caret"></span>`; await sleep(1500);
    }
  },
  async next(el) {
    for (const [w, s] of [["thank", ["you", "god", "goodness"]], ["see", ["you", "the", "it"]], ["at", ["the", "least", "home"]]]) {
      for (let i = 1; i <= w.length; i++) { el.innerHTML = `${w.slice(0, i)}<span class="d-caret"></span>`; await sleep(120); }
      el.innerHTML = `${w}&nbsp;<span class="d-caret"></span><span class="chips-fan">${s.map((x, i) => `<span style="animation-delay:${i * 90}ms">${x}</span>`).join("")}</span>`;
      await sleep(1300);
      el.innerHTML = `${w} <span class="flash">${s[0]}</span><span class="d-caret"></span>`; await sleep(1400);
    }
  },
  async learn(el) {
    let n = 0;
    for (const w of ["Yogeshwar", "Harthik", "Srinath", "SIMATS"]) {
      for (let i = 1; i <= w.length; i++) { el.innerHTML = `${w.slice(0, i)}<span class="d-caret"></span><span class="dict">my words: <b>${n}</b></span>`; await sleep(100); }
      el.innerHTML = `<span class="wavy">${w}</span><span class="dict">my words: <b>${n}</b></span>`; await sleep(700);
      el.innerHTML = `<span class="w-src">${w}</span><span class="dict">my words: <b>${n}</b></span>`;
      const src = el.querySelector(".w-src"), d = el.querySelector(".dict");
      const a = src.getBoundingClientRect(), b = d.getBoundingClientRect(), r = el.getBoundingClientRect();
      const f = document.createElement("span");
      f.className = "fly"; f.textContent = w;
      f.style.left = a.left - r.left + "px"; f.style.top = a.top - r.top + "px";
      f.style.setProperty("--fx", b.left - a.left + "px"); f.style.setProperty("--fy", b.top - a.top + "px");
      src.style.visibility = "hidden"; el.appendChild(f);
      await sleep(800); n++;
      el.innerHTML = `<span class="dict">my words: <b class="flash">${n}</b></span>`; await sleep(900);
    }
  },
  async tray(el) {
    el.innerHTML = '<div class="tray"><span class="ab">Ab</span><span class="switch"></span><span class="lbl">Active</span></div>';
    const t = el.querySelector(".tray"), l = el.querySelector(".lbl");
    for (let i = 0; i < 6; i++) { await sleep(1600); t.classList.toggle("off"); l.textContent = t.classList.contains("off") ? "Paused" : "Active"; }
  },
};
document.querySelectorAll("[data-demo]").forEach((el) => {
  const run = demos[el.dataset.demo];
  if (reduced) { el.textContent = { complete: "algorithm", spell: "message", auto: "the", next: "thank you", learn: "Yogeshwar", tray: "Ab" }[el.dataset.demo]; return; }
  onReveal(el.closest(".reveal"), async () => { await sleep(300); for (;;) await run(el); });
});

/* --------------------------------------- modules: rail fills as you scroll */
(function rail() {
  const box = $("#modules"), fill = $("#rail-fill");
  if (!box) return;
  const mods = box.querySelectorAll(".module");
  const upd = () => {
    const r = box.getBoundingClientRect(), mark = innerHeight * 0.62;
    fill.style.height = Math.max(0, Math.min(1, (mark - r.top) / r.height)) * 100 + "%";
    mods.forEach((m) => m.classList.toggle("lit", m.getBoundingClientRect().top + 50 < mark));
  };
  addEventListener("scroll", upd, { passive: true }); upd();
})();

/* --------------------------------------- keys: caps press themselves in turn */
(function keys() {
  const box = $("#keys");
  if (!box) return;
  const cards = [...box.querySelectorAll(".key-card")];
  cards.forEach((c) => { const eg = c.querySelector(".eg"); eg.dataset.html = eg.dataset.eg; });
  if (reduced) { cards.forEach((c) => { c.querySelector(".eg").innerHTML = c.querySelector(".eg").dataset.html; }); return; }
  onReveal(box, async () => {
    for (let n = 0; ; n++) {
      const c = cards[n % cards.length], caps = [...c.querySelectorAll(".cap")], eg = c.querySelector(".eg");
      cards.forEach((x) => x.classList.toggle("active", x === c));
      for (const cap of caps) { cap.classList.add("down"); await sleep(180); }
      eg.innerHTML = eg.dataset.html;
      await sleep(260);
      caps.forEach((cap) => cap.classList.remove("down"));
      await sleep(1500);
      eg.innerHTML = "";
    }
  });
})();

/* --------------------------------------- terminal types the build steps */
(function terminal() {
  const body = $("#term-body");
  if (!body) return;
  const lines = [
    ["cmd", "git clone https://github.com/yogeshwardev/DAA.git"],
    ["dim", "Cloning into 'DAA'... done."],
    ["cmd", "cd DAA\\Capstone-Typo-Assistant"],
    ["cmd", "pip install -r requirements.txt"],
    ["dim", "Successfully installed pynput pystray pillow pyinstaller"],
    ["cmd", "python build_exe.py"],
    ["ok", "✓ built dist\\TypoAssistant.exe"],
    ["cmd", ".\\dist\\TypoAssistant.exe"],
    ["ok", "✓ Ab icon is in the tray. Start typing anywhere."],
  ];
  const draw = (done, partial) => {
    body.innerHTML = done.map(([k, t]) => k === "cmd" ? `<span class="p">PS&gt;</span> ${esc(t)}` : `<span class="${k}">${esc(t)}</span>`).join("\n") +
      (partial !== undefined ? `${done.length ? "\n" : ""}<span class="p">PS&gt;</span> ${esc(partial)}<span class="d-caret"></span>` : "");
  };
  if (reduced) { draw(lines); return; }
  onReveal(body.closest(".reveal"), async () => {
    for (;;) {
      const done = [];
      for (const ln of lines) {
        if (ln[0] === "cmd") {
          for (let i = 0; i <= ln[1].length; i++) { draw(done, ln[1].slice(0, i)); await sleep(22 + Math.random() * 30); }
          await sleep(250);
        } else await sleep(500);
        done.push(ln); draw(done);
      }
      draw(done, ""); await sleep(5000);
    }
  });
})();
