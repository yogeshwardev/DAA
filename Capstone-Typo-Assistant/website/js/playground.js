/* Typing Lab: a textarea with live suggestions plus panels that show each
 * algorithm working on what is being typed. */
"use strict";

const $ = (s) => document.querySelector(s);
const ta = $("#text"), back = $("#backdrop"), editor = $("#editor");
const E = new TA.Engine();
const WORDCH = /[A-Za-z']/;
const SEPS = /^[ .,!?;:)\]"]$/;
const SENT_END = /[.!?]/;

let enabled = true;
let pop = null;          // popup element
let state = null;        // {mode, items, target?: {start, word, sep}}
let lastFix = null;      // {start, orig, fixed, sep} for Backspace-undo
let okMarks = [];        // recently fixed ranges, for the green flash
let fixedCount = 0;
let playing = false;

/* --------------------------------------------------------------- loading */
const t0 = performance.now();
E.load("", (p, msg) => {
  $("#progress").style.width = (p * 100).toFixed(0) + "%";
  $("#status-text").textContent = `${msg}… ${(p * 100).toFixed(0)}%`;
}).then(() => {
  const s = E.stats;
  $("#status").classList.add("ready");
  $("#status-text").textContent = `Ready · ${s.words.toLocaleString("en-US")} words in Trie (${s.nodes.toLocaleString("en-US")} nodes) · BK-tree ${s.bkSize.toLocaleString("en-US")} · ${((performance.now() - t0) / 1000).toFixed(1)} s`;
  setTimeout(() => { $("#progress").parentElement.style.opacity = 0; }, 600);
  renderLearned();
  refresh();
}).catch((e) => {
  $("#status-text").textContent = "Could not load the dictionary. Serve this folder over http (python -m http.server).";
  console.error(e);
});

/* ------------------------------------------------------------- helpers */
const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
function wordBefore(pos) {
  let s = pos;
  while (s > 0 && WORDCH.test(ta.value[s - 1])) s--;
  return { start: s, word: ta.value.slice(s, pos).replace(/^'+/, "") };
}
function prevWord(start) {
  let i = start;
  while (i > 0 && !WORDCH.test(ta.value[i - 1])) {
    if (SENT_END.test(ta.value[i - 1]) || ta.value[i - 1] === "\n") return null;
    i--;
  }
  const w = wordBefore(i).word;
  return w || null;
}
function toast(html) {
  const t = $("#toast");
  t.innerHTML = html; t.classList.add("show");
  clearTimeout(toast.h); toast.h = setTimeout(() => t.classList.remove("show"), 2200);
}
function timeIt(fn) { const a = performance.now(); const r = fn(); $("#m-ms").textContent = (performance.now() - a).toFixed(2) + " ms"; return r; }

/* caret position inside the textarea, via a hidden mirror element */
const mirror = document.createElement("div");
mirror.className = "backdrop";
mirror.style.cssText = "visibility:hidden;position:absolute;top:0;left:0;height:auto;";
editor.appendChild(mirror);
function caretXY(pos) {
  mirror.style.width = ta.clientWidth + "px";
  mirror.textContent = ta.value.slice(0, pos);
  const mark = document.createElement("span");
  mark.textContent = "​";
  mirror.appendChild(mark);
  return { x: mark.offsetLeft, y: mark.offsetTop - ta.scrollTop, h: parseFloat(getComputedStyle(ta).lineHeight) };
}

/* ------------------------------------------------------- backdrop marks */
function renderBackdrop() {
  back.style.width = ta.clientWidth + "px";
  const v = ta.value, caret = ta.selectionStart, now = performance.now();
  okMarks = okMarks.filter((k) => now - k.t < 1600);
  const re = /[A-Za-z]+(?:'[A-Za-z]+)*/g;
  let html = "", last = 0, m;
  while ((m = re.exec(v))) {
    const s = m.index, e = s + m[0].length;
    html += esc(v.slice(last, s));
    const ok = okMarks.find((k) => k.start === s);
    let cls = "";
    if (ok) cls = "ok";
    else if (enabled && E.ready && e !== caret && !E.isKnown(m[0])) cls = "bad";
    html += cls ? `<mark class="${cls}"${ok ? ` style="animation-delay:-${(now - ok.t) | 0}ms"` : ""}>${esc(m[0])}</mark>` : esc(m[0]);
    last = e;
  }
  back.innerHTML = html + esc(v.slice(last)) + "\n";
  back.scrollTop = ta.scrollTop;
  const words = (v.match(re) || []).length;
  $("#counts").textContent = `${words} word${words === 1 ? "" : "s"}`;
}
ta.addEventListener("scroll", () => { back.scrollTop = ta.scrollTop; hidePopup(); });

/* ------------------------------------------------------------------ popup */
function showPopup(mode, items, anchorPos, target) {
  hidePopup(false);
  if (!items.length) return;
  state = { mode, items, target };
  const label = mode === "fix" ? `replace “${esc(target.word)}”` : mode === "next" ? "next word" : mode;
  pop = document.createElement("div");
  pop.className = "popup";
  pop.innerHTML = `<span class="mode ${mode === "fix" ? "fix" : ""}">${label}</span>` +
    items.map((w, i) => `<span class="chip${i === 0 ? " sel" : ""}" data-i="${i}"><kbd>${i === 0 ? "Tab" : "Alt+" + (i + 1)}</kbd>${esc(w)}</span>`).join("");
  pop.addEventListener("mousedown", (e) => {
    const chip = e.target.closest(".chip");
    if (chip) { e.preventDefault(); accept(+chip.dataset.i); }
  });
  const p = caretXY(anchorPos);
  pop.style.top = p.y + p.h + 22 + "px";
  pop.style.left = "0px";
  editor.appendChild(pop);
  // keep the whole popup inside the editor, using its real rendered width
  pop.style.left = Math.max(8, Math.min(p.x + 18, editor.clientWidth - pop.offsetWidth - 10)) + "px";
}
function hidePopup(clear = true) {
  if (pop) { pop.remove(); pop = null; }
  if (clear) state = null;
}

/* -------------------------------------------------------- text changes */
function replaceRange(a, b, text) {
  ta.setRangeText(text, a, b, "end");
  ta.focus();
}

function finishWord(sepPos, sep) {
  const { start, word } = wordBefore(sepPos);
  if (!word) {
    const pw = prevWord(sepPos + 1);
    if (sep === " " && pw) return showNext(pw, ta.selectionStart);
    return hidePopup();
  }
  const prev = prevWord(start);
  const fixed = timeIt(() => E.autocorrect(word, !!prev, prev));
  if (fixed) {
    const caret = ta.selectionStart;
    ta.setRangeText(fixed, start, start + word.length, "preserve");
    ta.selectionStart = ta.selectionEnd = caret + fixed.length - word.length;
    lastFix = { start, orig: word, fixed, sep };
    okMarks.push({ start, t: performance.now() });
    fixedCount++; $("#m-fix").textContent = fixedCount;
    E.learn(fixed, prev);
    toast(`Autocorrected <b>${esc(word)}</b> → <b>${esc(fixed)}</b> · Backspace to undo`);
    showDP(word.toLowerCase(), fixed.toLowerCase());
    race(word.toLowerCase());
    if (sep === " ") showNext(fixed, ta.selectionStart); else hidePopup();
    return;
  }
  E.learn(word, prev);
  if (!E.isKnown(word)) {                       // wrong word, not confident: offer fixes
    const items = timeIt(() => E.fixes(word, prev));
    if (items.length) {
      showPopup("fix", items, start, { start, word, sep });
      showDP(word.toLowerCase(), items[0].toLowerCase());
      race(word.toLowerCase());
      return;
    }
  }
  if (sep === " ") showNext(word, ta.selectionStart); else hidePopup();
}

function showNext(word, pos) {
  const items = E.predict(word);
  if (items.length) showPopup("next", items, pos); else hidePopup();
}

function onWordInput() {
  const pos = ta.selectionStart;
  const { word } = wordBefore(pos);
  updatePanels(word);
  if (word.length < 2) return hidePopup();
  const { start } = wordBefore(pos);
  const r = timeIt(() => E.suggest(word, prevWord(start)));
  if (!r.items.length) return hidePopup();
  showPopup(r.mode, r.items, start);
  if (r.mode === "spelling") { showDP(word.toLowerCase(), r.items[0].toLowerCase()); race(word.toLowerCase()); }
}

function handleInput(inputType, data) {
  if (!enabled || !E.ready) { renderBackdrop(); return; }
  lastFix = null;
  const pos = ta.selectionStart;
  if (inputType === "insertText" && data && data.length === 1 && SEPS.test(data)) finishWord(pos - 1, data);
  else if (inputType === "insertLineBreak") hidePopup();
  else if (inputType && inputType.startsWith("insert") && data && data.length > 1) hidePopup();   // paste
  else onWordInput();
  renderBackdrop();
  renderLearned();
}

ta.addEventListener("input", (e) => { if (playing) stopPlay(); handleInput(e.inputType, e.data); });

/* ---------------------------------------------------------------- accept */
function accept(i) {
  if (!state || i >= state.items.length) return;
  const { mode, items, target } = state, choice = items[i];
  let prev;
  if (mode === "fix") {
    const { start, word, sep } = target;
    if (ta.value.substr(start, word.length) !== word) return hidePopup();
    const caret = ta.selectionStart;
    ta.setRangeText(choice, start, start + word.length, "preserve");
    ta.selectionStart = ta.selectionEnd = caret + choice.length - word.length;
    okMarks.push({ start, t: performance.now() });
    fixedCount++; $("#m-fix").textContent = fixedCount;
    prev = prevWord(start);
    toast(`Replaced <b>${esc(word)}</b> with <b>${esc(choice)}</b>`);
    E.unlearn(word);
    E.learn(choice, prev);
    hidePopup();
    if (sep === " ") showNext(choice, ta.selectionStart);
  } else if (mode === "next") {
    const pos = ta.selectionStart;
    replaceRange(pos, pos, choice + " ");
    E.learn(choice, prevWord(pos));
    okMarks.push({ start: pos, t: performance.now() });
    showNext(choice, ta.selectionStart);
  } else {
    const pos = ta.selectionStart, { start, word } = wordBefore(pos);
    replaceRange(start, pos, choice + " ");
    E.learn(choice, prevWord(start));
    if (mode === "spelling") { okMarks.push({ start, t: performance.now() }); fixedCount++; $("#m-fix").textContent = fixedCount; }
    void word;
    showNext(choice, ta.selectionStart);
  }
  lastFix = null;
  renderBackdrop();
  renderLearned();
}

ta.addEventListener("keydown", (e) => {
  if (playing && !e.isTrusted) return;
  if (playing) stopPlay();
  // Backspace right after an autocorrect: undo it
  if (e.key === "Backspace" && lastFix && ta.selectionStart === ta.selectionEnd) {
    const { start, orig, fixed, sep } = lastFix, end = start + fixed.length + sep.length;
    if (ta.selectionStart === end && ta.value.slice(start, end) === fixed + sep) {
      e.preventDefault();
      replaceRange(start, end, orig);
      E.ignore(orig);
      lastFix = null;
      hidePopup();
      toast(`Undone. <b>${esc(orig)}</b> won't be corrected again`);
      renderBackdrop(); renderLearned();
      return;
    }
  }
  if (!state) return;
  if (e.key === "Tab") { e.preventDefault(); accept(0); }
  else if ((e.altKey || e.ctrlKey) && /^[1-3]$/.test(e.key)) { e.preventDefault(); accept(+e.key - 1); }
  else if (e.key === "Escape") { e.preventDefault(); hidePopup(); }
  else if (/^(Arrow|Home|End|Page)/.test(e.key)) hidePopup();
});
ta.addEventListener("mousedown", () => hidePopup());
ta.addEventListener("blur", () => setTimeout(() => { if (document.activeElement !== ta) hidePopup(); }, 150));

/* ------------------------------------------------------- panels: Module 1 + 2 */
function updatePanels(word) {
  const w = word.toLowerCase();
  const pathEl = $("#trie-path"), info = $("#trie-info");
  if (!w || !E.ready || !enabled) { pathEl.innerHTML = '<span class="empty">Start typing a word…</span>'; info.textContent = ""; $("#heap").innerHTML = ""; $("#heap-info").textContent = ""; return; }
  const p = E.trie.path(w);
  pathEl.innerHTML = '<div class="tnode on">·</div>' + p.map((n) =>
    `<span class="tarrow">→</span><div class="tnode ${n.ok ? "on" : ""} ${n.word ? "end" : ""}" title="${n.ok ? "node exists" : "no such prefix"}">${esc(n.ch)}</div>`).join("");
  const ok = p.length && p[p.length - 1].ok;
  info.innerHTML = !ok ? `<span style="color:var(--red)">No word starts with “${esc(w)}”: Module 3 takes over</span>`
    : (p[p.length - 1].word ? `“${esc(w)}” is a complete word ✓ · ` : "") + `${p.length + 1} nodes walked`;
  // Module 2: top-k heap
  const a = performance.now(); const r = E.trie.topK(w, 5, true); const ms = performance.now() - a;
  E.trie.topK(w, 5, false); const plain = E.trie.visited;
  const heapEl = $("#heap");
  if (!r.items.length) { heapEl.innerHTML = '<span class="empty">No completions</span>'; $("#heap-info").textContent = ""; return; }
  const max = Math.log10(Math.max(...r.heap.map((x) => x[1])) + 1);
  heapEl.innerHTML = r.heap.map(([hw], i) => `<div class="${i === 0 ? "min" : ""}" style="height:0"><span>${esc(hw.length > 9 ? hw.slice(0, 8) + "…" : hw)}</span></div>`).join("");
  requestAnimationFrame(() => heapEl.querySelectorAll("div").forEach((d, i) => { d.style.height = (Math.log10(r.heap[i][1] + 1) / max) * 100 + "%"; }));
  $("#heap-info").innerHTML = `Visited <b>${r.visited}</b> nodes with pruning vs <b>${plain}</b> without · ${ms.toFixed(2)} ms`;
}

/* ---------------------------------------------------------- panel: DP table */
let dpTimer = 0;
function showDP(a, b) {
  if (a.length > 12 || b.length > 12) return;
  const D = TA.levenshteinTable(a, b), P = TA.dpPath(D, a, b);
  $("#dp-hint").innerHTML = `Levenshtein(“${esc(a)}”, “${esc(b)}”) = <b>${D[a.length][b.length]}</b>`;
  const el = $("#dp");
  el.innerHTML = `<tr><th></th><th>ε</th>${[...b].map((c) => `<th>${esc(c)}</th>`).join("")}</tr>` +
    D.map((row, i) => `<tr><th>${i ? esc(a[i - 1]) : "ε"}</th>${row.map((v, j) => `<td data-i="${i}" data-j="${j}">${v}</td>`).join("")}</tr>`).join("");
  clearTimeout(dpTimer);
  let i = 0;
  const step = () => {
    if (i <= a.length) {
      el.querySelectorAll(`td[data-i="${i}"]`).forEach((td) => td.classList.add("lit"));
      i++; dpTimer = setTimeout(step, 45);
    } else {
      P.forEach(([pi, pj]) => el.querySelector(`td[data-i="${pi}"][data-j="${pj}"]`).classList.add("path"));
      el.querySelector(`td[data-i="${a.length}"][data-j="${b.length}"]`).classList.add("ans");
    }
  };
  step();
}

/* ------------------------------------------------- panel: BK vs brute race */
let raceWord = "", raceTimer = 0;
function race(w, now = false) {
  raceWord = w;
  clearTimeout(raceTimer);
  raceTimer = setTimeout(runRace, now ? 0 : 350);
}
function runRace() {
  const w = raceWord; if (!w || !E.ready) return;
  const vocab = E.byFreq.slice(0, E.stats.bkSize);
  let a = performance.now(); const bk = E.bk.search(w, 2); const bkMs = performance.now() - a, bkCmp = E.bk.comparisons;
  a = performance.now(); const bf = TA.bruteForce(vocab, w, 2); const bfMs = performance.now() - a;
  $("#m-cmp").textContent = bkCmp.toLocaleString("en-US");
  $("#race-hint").innerHTML = `Query “${esc(w)}”, d ≤ 2 → <b>${bk.length}</b> matches (brute force: ${bf.items.length}, ${bk.length === bf.items.length ? "same ✓" : "different"})`;
  const maxMs = Math.max(bfMs, bkMs, 0.01);
  $("#race").innerHTML = `
    <div class="race-row"><span>Brute force</span><div class="track"><div class="b" data-w="100"></div></div><b>${bfMs.toFixed(1)} ms</b></div>
    <div class="race-row"><span style="color:var(--ink-3)">compared</span><span style="font-size:12px;color:var(--ink-3)">${bf.comparisons.toLocaleString("en-US")} words</span><span></span></div>
    <div class="race-row"><span>BK-tree</span><div class="track"><div class="k" data-w="${(bkMs / maxMs) * 100}"></div></div><b>${bkMs.toFixed(1)} ms</b></div>
    <div class="race-row"><span style="color:var(--ink-3)">compared</span><span style="font-size:12px;color:var(--ink-3)">${bkCmp.toLocaleString("en-US")} words (${((100 * bkCmp) / vocab.length).toFixed(1)}%)</span><span class="pill green">${(bfMs / Math.max(bkMs, 0.01)).toFixed(1)}× faster</span></div>`;
  requestAnimationFrame(() => $("#race").querySelectorAll(".track div").forEach((d) => { d.style.width = Math.max(+d.dataset.w, 2) + "%"; }));
}
$("#race-btn").addEventListener("click", () => {
  const w = raceWord || wordBefore(ta.selectionStart).word.toLowerCase() || "recieve";
  raceWord = w; runRace();
});

/* ------------------------------------------------------------ learned words */
function renderLearned() {
  const el = $("#learned");
  const ws = Object.entries(E.user).filter(([w, c]) => c >= 3 && !E.freq.has(w)).map(([w]) => w);
  const ig = [...E.ignored];
  const all = [...new Set([...ig, ...ws])];
  el.innerHTML = all.length ? all.slice(-24).map((w) => `<span>${esc(w)}</span>`).join("") : '<span class="empty">Nothing yet</span>';
}
$("#forget").addEventListener("click", () => {
  localStorage.removeItem("typo.learned"); localStorage.removeItem("typo.ignored");
  location.reload();
});

/* ------------------------------------------------------------------ toolbar */
$("#clear").addEventListener("click", () => { ta.value = ""; hidePopup(); lastFix = null; renderBackdrop(); updatePanels(""); ta.focus(); });
document.querySelectorAll("#engine-toggle button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll("#engine-toggle button").forEach((x) => x.classList.toggle("on", x === b));
  enabled = b.dataset.on === "1";
  hidePopup(); renderBackdrop(); updatePanels(enabled ? wordBefore(ta.selectionStart).word : "");
  toast(enabled ? "Web engine <b>on</b>" : "Web engine <b>off</b>: now a plain editor for testing the Windows app");
  ta.focus();
}));

function refresh() { renderBackdrop(); updatePanels(wordBefore(ta.selectionStart).word); }

/* ----------------------------------------------------------- sample playback */
const SAMPLES = [
  "I recieve teh mesage tomorow becuase the enviroment was noisy. ",
  "Our algo{1}is fast. The progr{1}runs on every compu{1}",
  "Yesterday we met Jhon {1}at the libary. Their freind is very helpfull. ",
  "Thank {1}{1}{1}{1}",
];
let stopFlag = false;
function stopPlay() { stopFlag = true; playing = false; }
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
async function play(text) {
  if (!E.ready) return;
  if (!enabled) document.querySelector('#engine-toggle [data-on="1"]').click();
  stopFlag = false; playing = true;
  ta.focus();
  if (ta.value && !/\s$/.test(ta.value)) { ta.setRangeText("\n", ta.value.length, ta.value.length, "end"); }
  ta.selectionStart = ta.selectionEnd = ta.value.length;
  for (let i = 0; i < text.length && !stopFlag; i++) {
    if (text[i] === "{") {
      const j = text.indexOf("}", i), n = +text.slice(i + 1, j);
      await wait(650);
      if (state && pop) { const chip = pop.querySelectorAll(".chip")[n - 1]; if (chip) { chip.classList.add("sel"); await wait(260); } accept(n - 1); }
      i = j; await wait(300); continue;
    }
    const ch = text[i], pos = ta.selectionStart;
    ta.setRangeText(ch, pos, pos, "end");
    handleInput("insertText", ch);
    await wait(55 + Math.random() * 60 + (ch === " " ? 120 : 0));
  }
  playing = false;
}
document.querySelectorAll(".sample").forEach((b) => b.addEventListener("click", () => play(SAMPLES[+b.dataset.s])));
