/* Landing page: hero typing demo, module visuals, benchmark charts. */
"use strict";

const $ = (s, r = document) => r.querySelector(s);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* nav shadow + reveal on scroll */
addEventListener("scroll", () => $("#nav").classList.toggle("scrolled", scrollY > 8), { passive: true });
const io = new IntersectionObserver((es) => es.forEach((e) => {
  if (e.isIntersecting) { e.target.classList.add("in"); e.target.dispatchEvent(new Event("reveal")); io.unobserve(e.target); }
}), { threshold: 0.18 });
document.querySelectorAll(".reveal").forEach((el) => io.observe(el));
document.addEventListener("pointermove", (e) => {          // cursor spotlight on glass cards
  const card = e.target.closest(".card, .module, .stat, .chart");
  if (!card) return;
  const r = card.getBoundingClientRect();
  card.style.setProperty("--mx", `${e.clientX - r.left}px`);
  card.style.setProperty("--my", `${e.clientY - r.top}px`);
}, { passive: true });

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
    out.innerHTML = '10 words below this node · top 3: <b style="color:var(--violet)">algorithm</b> · algorithms · algonquin<br><span style="color:var(--ink-3)">found after visiting only 19 nodes</span>';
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

/* --------------------------------------------- counters + charts */
function countUp(el) {
  const end = +el.dataset.count, dec = +el.dataset.dec || 0, suf = el.dataset.suffix || "";
  const t0 = performance.now(), dur = 1300;
  const step = (t) => {
    const p = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - p, 3);
    el.textContent = (end * e).toFixed(dec) + suf;
    if (p < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
document.querySelectorAll("[data-count]").forEach((el) => el.closest(".reveal").addEventListener("reveal", () => countUp(el), { once: true }));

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
