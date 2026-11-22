/* Typo Assistant engine, JavaScript port of typo_assistant/algorithms.py + engine.py.
 *
 * Module 1  Trie                      insert / search / startsWith, O(L)
 * Module 2  topK                      prefix walk + min-heap of size k, subtree-max pruning
 * Module 3  levenshtein (DP table), bit-parallel DP, BK-tree vs brute force
 *
 * Every query records its work (nodes visited, DP runs, heap snapshots) so the
 * playground can show what the algorithm actually did.
 */
"use strict";

/* ----------------------------------------------------------- Min-heap */
class MinHeap {
  constructor(key = (x) => x) { this.a = []; this.key = key; }
  get size() { return this.a.length; }
  peek() { return this.a[0]; }
  push(x) {
    const a = this.a; a.push(x);
    let i = a.length - 1;
    while (i > 0) {
      const p = (i - 1) >> 1;
      if (this.key(a[p]) <= this.key(a[i])) break;
      [a[p], a[i]] = [a[i], a[p]]; i = p;
    }
  }
  pop() {
    const a = this.a, top = a[0], last = a.pop();
    if (a.length) { a[0] = last; this._down(0); }
    return top;
  }
  replace(x) { const top = this.a[0]; this.a[0] = x; this._down(0); return top; }
  _down(i) {
    const a = this.a, n = a.length;
    for (;;) {
      const l = 2 * i + 1, r = l + 1; let m = i;
      if (l < n && this.key(a[l]) < this.key(a[m])) m = l;
      if (r < n && this.key(a[r]) < this.key(a[m])) m = r;
      if (m === i) return;
      [a[m], a[i]] = [a[i], a[m]]; i = m;
    }
  }
  toArray() { return this.a.slice(); }
}

/* ----------------------------------------------------- Module 1: Trie */
class TrieNode {
  constructor() { this.c = new Map(); this.f = 0; this.best = 0; }
}

class Trie {
  constructor() { this.root = new TrieNode(); this.words = 0; this.nodes = 1; this.visited = 0; }

  insert(word, freq = 1) {
    let n = this.root;
    if (freq > n.best) n.best = freq;
    for (const ch of word) {
      let nx = n.c.get(ch);
      if (!nx) { nx = new TrieNode(); n.c.set(ch, nx); this.nodes++; }
      n = nx;
      if (freq > n.best) n.best = freq;
    }
    if (!n.f) this.words++;
    if (freq > n.f) n.f = freq;
  }
  find(prefix) {
    let n = this.root;
    for (const ch of prefix) { n = n.c.get(ch); if (!n) return null; }
    return n;
  }
  /** Nodes on the path root -> prefix, for the visualiser. */
  path(prefix) {
    const out = []; let n = this.root;
    for (const ch of prefix) {
      n = n && n.c.get(ch);
      out.push({ ch, ok: !!n, best: n ? n.best : 0, word: n ? n.f > 0 : false });
      if (!n) break;
    }
    return out;
  }
  search(w) { const n = this.find(w); return !!n && n.f > 0; }
  freq(w) { const n = this.find(w); return n ? n.f : 0; }
  startsWith(p) { return !!this.find(p); }

  /* ---------------------------------- Module 2: top-k with a min-heap */
  topK(prefix, k = 5, prune = true) {
    this.visited = 0;
    const start = this.find(prefix);
    const heap = new MinHeap((x) => x[1]);
    const trace = [];
    if (!start) return { items: [], visited: 0, heap: [], trace };
    const stack = [[start, prefix]];
    while (stack.length) {
      const [node, word] = stack.pop();
      this.visited++;
      if (prune && heap.size === k && node.best <= heap.peek()[1]) continue;
      if (node.f) {
        if (heap.size < k) { heap.push([word, node.f]); trace.push(["push", word]); }
        else if (node.f > heap.peek()[1]) {
          const out = heap.replace([word, node.f]); trace.push(["replace", word, out[0]]);
        }
      }
      const kids = [...node.c.entries()].sort((a, b) => a[1].best - b[1].best);
      for (const [ch, child] of kids) stack.push([child, word + ch]);
    }
    const items = heap.toArray().sort((a, b) => b[1] - a[1]);
    return { items, visited: this.visited, heap: heap.toArray(), trace };
  }
}

/* ----------------------------------------- Module 3a: edit distance DP */
function levenshteinTable(a, b) {
  const m = a.length, n = b.length;
  const D = Array.from({ length: m + 1 }, (_, i) => {
    const row = new Array(n + 1).fill(0); row[0] = i; return row;
  });
  for (let j = 0; j <= n; j++) D[0][j] = j;
  for (let i = 1; i <= m; i++)
    for (let j = 1; j <= n; j++)
      D[i][j] = Math.min(D[i - 1][j] + 1, D[i][j - 1] + 1,
                         D[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
  return D;
}

/** Back-track the optimal edit path through a DP table: [[i, j], ...]. */
function dpPath(D, a, b) {
  let i = a.length, j = b.length; const path = [[i, j]];
  while (i > 0 || j > 0) {
    if (i > 0 && j > 0 && D[i][j] === D[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)) { i--; j--; }
    else if (i > 0 && D[i][j] === D[i - 1][j] + 1) i--;
    else j--;
    path.push([i, j]);
  }
  return path;
}

function levenshtein(a, b) {
  if (a.length < b.length) [a, b] = [b, a];
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    for (let j = 1; j <= b.length; j++)
      cur.push(Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)));
    prev = cur;
  }
  return prev[b.length];
}

/** Myers / Hyyrö bit-parallel Levenshtein (32-bit words; long words fall back to DP). */
function levenshteinBits(a, b) {
  const m = a.length;
  if (m === 0) return b.length;
  if (!b.length) return m;
  if (m > 30) return levenshtein(a, b);          // 32-bit signed ints in JS
  const peq = {};
  for (let i = 0; i < m; i++) peq[a[i]] = (peq[a[i]] | 0) | (1 << i);
  const mask = (1 << m) - 1, last = 1 << (m - 1);
  let pv = mask, mv = 0, score = m;
  for (let t = 0; t < b.length; t++) {
    const eq = peq[b[t]] | 0;
    const xv = eq | mv;
    const xh = (((eq & pv) + pv) ^ pv) | eq;
    let ph = (mv | ~(xh | pv)) & mask;
    let mh = pv & xh & mask;
    if (ph & last) score++; else if (mh & last) score--;
    ph = ((ph << 1) | 1) & mask;
    mh = (mh << 1) & mask;
    pv = (mh | ~(xv | ph)) & mask;
    mv = ph & xv;
  }
  return score;
}

function damerauOSA(a, b) {
  const m = a.length, n = b.length;
  const T = Array.from({ length: m + 1 }, (_, i) => { const r = new Array(n + 1).fill(0); r[0] = i; return r; });
  for (let j = 0; j <= n; j++) T[0][j] = j;
  for (let i = 1; i <= m; i++)
    for (let j = 1; j <= n; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      T[i][j] = Math.min(T[i - 1][j] + 1, T[i][j - 1] + 1, T[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1])
        T[i][j] = Math.min(T[i][j], T[i - 2][j - 2] + 1);
    }
  return T[m][n];
}

/* --------------------------------- Module 3b: brute force and BK-tree */
function bruteForce(words, q, d, metric = levenshteinBits) {
  const out = [];
  for (const w of words) { const x = metric(q, w); if (x <= d) out.push([w, x]); }
  return { items: out, comparisons: words.length };
}

class BKTree {
  constructor(metric = levenshteinBits) { this.root = null; this.size = 0; this.comparisons = 0; this.metric = metric; }
  add(word) {
    if (!this.root) { this.root = [word, new Map()]; this.size = 1; return; }
    let n = this.root;
    for (;;) {
      const d = this.metric(word, n[0]);
      if (d === 0) return;
      const c = n[1].get(d);
      if (!c) { n[1].set(d, [word, new Map()]); this.size++; return; }
      n = c;
    }
  }
  search(q, d) {
    this.comparisons = 0;
    const out = [];
    if (!this.root) return out;
    const stack = [this.root];
    while (stack.length) {
      const [w, kids] = stack.pop();
      const dist = this.metric(q, w); this.comparisons++;
      if (dist <= d) out.push([w, dist]);
      for (const [edge, child] of kids) if (edge >= dist - d && edge <= dist + d) stack.push(child);
    }
    return out.sort((x, y) => x[1] - y[1]);
  }
}

/* ------------------------------------------------ ranking / language model */
const KEY_ROWS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"];
const KEY_POS = {};
KEY_ROWS.forEach((row, r) => [...row].forEach((c, i) => { KEY_POS[c] = [r, i + 0.3 * r]; }));
const adjacent = (a, b) => KEY_POS[a] && KEY_POS[b] &&
  Math.abs(KEY_POS[a][0] - KEY_POS[b][0]) <= 1 && Math.abs(KEY_POS[a][1] - KEY_POS[b][1]) <= 1.3;

function typoLikelihood(typed, cand) {
  if (cand.length === typed.length + 1) return 8;
  if (cand.length === typed.length) {
    const diff = [];
    for (let i = 0; i < typed.length; i++) if (typed[i] !== cand[i]) diff.push(i);
    if (diff.length === 2 && diff[1] === diff[0] + 1 && typed[diff[0]] === cand[diff[1]] && typed[diff[1]] === cand[diff[0]]) return 8;
    if (diff.length === 1 && adjacent(typed[diff[0]], cand[diff[0]])) return 4;
    return 1;
  }
  if (cand.length === typed.length - 1) {
    let i = 0; while (i < cand.length && cand[i] === typed[i]) i++;
    if (i > 0 && typed[i] === typed[i - 1]) return 4;
  }
  return 1;
}

const CONTRACTIONS = {
  dont: "don't", didnt: "didn't", doesnt: "doesn't", isnt: "isn't", wasnt: "wasn't", arent: "aren't",
  werent: "weren't", hasnt: "hasn't", havent: "haven't", couldnt: "couldn't", shouldnt: "shouldn't",
  wouldnt: "wouldn't", im: "I'm", ive: "I've", youre: "you're", theyre: "they're", thats: "that's",
  whats: "what's", theres: "there's", i: "I", alot: "a lot",
};
const WORD_RE = /^[A-Za-z]+(?:'[A-Za-z]+)*$/;
const LEARN_THRESHOLD = 3;   // unknown word becomes "known" after this many uses

function matchCase(tpl, w) {
  if (w === "I" || w.startsWith("I'")) return w;
  if (tpl.length > 1 && tpl === tpl.toUpperCase()) return w.toUpperCase();
  if (tpl[0] && tpl[0] === tpl[0].toUpperCase() && tpl[0] !== tpl[0].toLowerCase()) return w[0].toUpperCase() + w.slice(1);
  return w;
}

class Engine {
  constructor() {
    this.trie = new Trie();
    this.bk = new BKTree();
    this.freq = new Map();
    this.byFreq = [];
    this.bigrams = {};
    this.user = JSON.parse(localStorage.getItem("typo.learned") || "{}");
    this.ignored = new Set(JSON.parse(localStorage.getItem("typo.ignored") || "[]"));
    this.cache = new Map();
    this.ready = false;
  }

  async load(base, onProgress = () => {}) {
    const [txt, bi] = await Promise.all([
      fetch(base + "data/words.txt").then((r) => r.text()),
      fetch(base + "data/bigrams.json").then((r) => r.json()),
    ]);
    this.bigrams = bi;
    const t0 = performance.now();
    for (const line of txt.split("\n")) {
      const sp = line.indexOf(" ");
      if (sp < 1) continue;
      const w = line.slice(0, sp), f = +line.slice(sp + 1);
      this.freq.set(w, f); this.trie.insert(w, f); this.byFreq.push(w);
    }
    this.stats = { words: this.trie.words, nodes: this.trie.nodes, trieMs: performance.now() - t0 };
    onProgress(0.15, "Trie built");
    // BK-tree over the 40,000 most frequent words, built in slices so the page stays responsive
    const N = Math.min(40000, this.byFreq.length), t1 = performance.now();
    for (let i = 0; i < N; i++) {
      this.bk.add(this.byFreq[i]);
      if (i % 2500 === 0) { onProgress(0.15 + 0.85 * i / N, "Building BK-tree"); await new Promise((r) => setTimeout(r)); }
    }
    this.stats.bkMs = performance.now() - t1; this.stats.bkSize = this.bk.size;
    for (const [w, c] of Object.entries(this.user)) if (c >= LEARN_THRESHOLD && !this.freq.has(w)) { this.trie.insert(w, 1); this.bk.add(w); }
    this.ready = true;
    onProgress(1, "Ready");
  }

  isKnown(w) { const l = w.toLowerCase(); return this.trie.search(l) || this.ignored.has(l) || (this.user[l] || 0) >= LEARN_THRESHOLD; }
  score(base, learned) { return Math.log10(base + 1) + 1.5 * Math.log2(1 + learned); }
  context(prev, w) {
    if (!prev) return 0;
    const row = this.bigrams[prev.toLowerCase()];
    const c = row && row[w] ? row[w] : 0;
    return 0.5 * Math.log10(1 + c);
  }

  learn(word, prev) {
    const w = word.toLowerCase(); if (!WORD_RE.test(w)) return;
    this.user[w] = (this.user[w] || 0) + 1;
    if (this.user[w] === LEARN_THRESHOLD && !this.freq.has(w)) { this.trie.insert(w, 1); this.bk.add(w); this.cache.clear(); }
    localStorage.setItem("typo.learned", JSON.stringify(this.user));
    void prev;
  }
  unlearn(word) {
    const w = word.toLowerCase();
    if (this.user[w] > 0) { this.user[w]--; localStorage.setItem("typo.learned", JSON.stringify(this.user)); }
  }
  ignore(word) {
    const w = word.toLowerCase(); this.ignored.add(w); this.user[w] = (this.user[w] || 0) + LEARN_THRESHOLD;
    if (!this.freq.has(w)) { this.trie.insert(w, 1); this.bk.add(w); }
    this.cache.clear();
    localStorage.setItem("typo.ignored", JSON.stringify([...this.ignored]));
    localStorage.setItem("typo.learned", JSON.stringify(this.user));
  }

  complete(prefix, prev, k = 3) {
    const p = prefix.toLowerCase(), cands = new Map();
    if (prev && this.bigrams[prev.toLowerCase()]) {
      for (const [w, c] of Object.entries(this.bigrams[prev.toLowerCase()]))
        if (w.startsWith(p) && w !== p) cands.set(w, 4 + this.score(c, this.user[w] || 0));
    }
    const r = this.trie.topK(p, 25);
    for (const [w, f] of r.items) if (w !== p) cands.set(w, Math.max(cands.get(w) || 0, this.score(f, this.user[w] || 0)));
    for (const [w, c] of Object.entries(this.user))
      if (c >= LEARN_THRESHOLD && w.startsWith(p) && w !== p) cands.set(w, Math.max(cands.get(w) || 0, this.score(this.freq.get(w) || 0, c)));
    return [...cands.entries()].sort((a, b) => b[1] - a[1]).slice(0, k).map((x) => x[0]);
  }

  candidates(w) {
    if (this.cache.has(w)) return this.cache.get(w);
    const found = new Map(this.bk.search(w, 1));
    let comparisons = this.bk.comparisons, dUsed = 1;
    for (let i = 0; i < w.length - 1; i++) {
      const t = w.slice(0, i) + w[i + 1] + w[i] + w.slice(i + 2);
      if (t !== w && this.trie.search(t)) found.set(t, 1);
    }
    if (!found.size && w.length >= 5) {
      for (const [t] of this.bk.search(w, 2)) found.set(t, damerauOSA(w, t));
      comparisons += this.bk.comparisons; dUsed = 2;
    }
    found.delete(w);
    const res = { list: [...found.entries()], comparisons, d: dUsed };
    this.cache.set(w, res);
    if (this.cache.size > 2000) this.cache.delete(this.cache.keys().next().value);
    return res;
  }

  correct(word, k = 3, prev = null) {
    const w = word.toLowerCase();
    if (CONTRACTIONS[w]) return { items: [[CONTRACTIONS[w], 0, 1e9]], comparisons: 0, d: 0 };
    const c = this.candidates(w);
    const items = c.list.map(([t, d]) => [t, d, this.freq.get(t) || 0]);
    items.sort((a, b) => a[1] - b[1] ||
      (this.score(b[2], this.user[b[0]] || 0) + Math.log10(typoLikelihood(w, b[0])) + this.context(prev, b[0])) -
      (this.score(a[2], this.user[a[0]] || 0) + Math.log10(typoLikelihood(w, a[0])) + this.context(prev, a[0])));
    return { items: items.slice(0, k), comparisons: c.comparisons, d: c.d };
  }

  suggest(word, prev) {
    if (word.length < 2 || !WORD_RE.test(word.replace(/'+$/, ""))) return { mode: "", items: [] };
    const known = this.isKnown(word);
    const comps = this.complete(word, prev, 3);
    let items, mode;
    if (comps.length) {
      const corr = known ? [] : this.correct(word, 3, prev).items.map((x) => x[0]);
      items = [...comps, ...corr.filter((c) => !comps.includes(c))]; mode = "complete";
    } else {
      items = known ? [] : this.correct(word, 3, prev).items.map((x) => x[0]); mode = "spelling";
    }
    return { mode, items: items.slice(0, 3).map((w) => matchCase(word, w)) };
  }

  fixes(word, prev) {
    if (!WORD_RE.test(word) || this.isKnown(word)) return [];
    return this.correct(word, 3, prev).items.map((x) => matchCase(word, x[0]));
  }

  predict(prev, k = 3) {
    const row = this.bigrams[prev.toLowerCase()];
    if (!row) return [];
    return Object.entries(row).sort((a, b) => b[1] - a[1]).slice(0, k).map((x) => x[0]);
  }

  autocorrect(word, midSentence, prev) {
    const w = word.toLowerCase();
    if (this.ignored.has(w) || !WORD_RE.test(word)) return null;
    if (CONTRACTIONS[w]) { const f = matchCase(word, CONTRACTIONS[w]); return f !== word ? f : null; }
    if (word.length < 3 || this.isKnown(word)) return null;
    if (word.length > 1 && word === word.toUpperCase()) return null;
    if (/[A-Z]/.test(word.slice(1))) return null;
    if (midSentence && /[A-Z]/.test(word[0])) return null;
    const c = this.correct(word, 2, prev).items;
    if (!c.length) return null;
    const [term, dist, count] = c[0];
    if ((dist === 1 || (dist === 2 && word.length >= 7)) && (count >= 5000 || (this.user[term] || 0) >= LEARN_THRESHOLD))
      return matchCase(word, term);
    return null;
  }
}

const TA = { MinHeap, Trie, Engine, BKTree, bruteForce, levenshtein, levenshteinBits, levenshteinTable, dpPath, damerauOSA, matchCase, WORD_RE };
if (typeof window !== "undefined") window.TA = TA;
if (typeof module !== "undefined") module.exports = TA;
