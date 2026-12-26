/* Musikliste: reine JavaScript-App ohne Frameworks und ohne externe Anfragen. */
"use strict";
(function () {
  // ------------------------------------------------------------------ Hilfen
  const $ = (id) => document.getElementById(id);
  const fmt = (n) => n.toLocaleString("de-DE");
  const DATA_PREFIX = "musikliste-daten-";
  const LS_META = "musikliste-meta";
  const LS_STATE = "musikliste-zustand";

  // Normalisierung (Abschnitt 6.1). Gleiche Regeln fuer Index und Eingabe.
  const SPECIAL = { "ß": "ss", "ø": "o", "æ": "ae", "œ": "oe", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "ı": "i" };
  const APOS = /['’‘`´ʼ.]/;
  function normCharOut(c) { // ein (kleingeschriebenes, zerlegtes) Zeichen -> Ausgabe
    if (SPECIAL[c] !== undefined) return SPECIAL[c];
    const cc = c.charCodeAt(0);
    if (cc >= 0x300 && cc <= 0x36f) return "";     // Akzente
    if (APOS.test(c)) return "";                    // Apostrophe und Punkte
    if (/[\p{L}\p{N}]/u.test(c)) return c;
    return " ";                                     // alle anderen Satzzeichen
  }
  // Schnelle Variante fuer den Index
  function norm(s) {
    s = s.toLowerCase().normalize("NFD")
      .replace(/[̀-ͯ]/g, "")
      .replace(/[ßøæœłđðþı]/g, (c) => SPECIAL[c])
      .replace(/['’‘`´ʼ.]/g, "")
      .replace(/[^\p{L}\p{N}]+/gu, " ");
    return s.trim();
  }
  // Umlaut-Variante (ä -> ae), damit "mueller" auch "Müller" findet
  const UML = /[äöüÄÖÜ]/;
  function normIdx(s) {
    const n = norm(s);
    if (!UML.test(s)) return n;
    const alt = norm(s.replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue")
      .replace(/Ä/g, "Ae").replace(/Ö/g, "Oe").replace(/Ü/g, "Ue"));
    return n === alt ? n : n + " \u0001 " + alt;
  }
  // Normalisieren mit Positionskarte (nur fuer sichtbare Zeilen: Hervorhebung)
  function normMap(s, umlautAlt) {
    let out = "", map = [];
    for (let i = 0; i < s.length; i++) {
      let ch = s[i];
      if (umlautAlt) {
        const u = { "ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue" }[ch];
        if (u) { for (const x of u) { out += x.toLowerCase(); map.push(i); } continue; }
      }
      const parts = ch.toLowerCase().normalize("NFD");
      for (const p of parts) {
        let o = normCharOut(p);
        if (o === " ") { if (out.length === 0 || out[out.length - 1] === " ") continue; }
        for (const x of o) { out += x; map.push(i); }
      }
    }
    while (out.endsWith(" ")) { out = out.slice(0, -1); map.pop(); }
    return { n: out, map };
  }
  const esc = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  function highlight(text, words) {
    if (!words.length || !text) return esc(text);
    const ranges = [];
    for (const alt of [false, true]) {
      if (alt && !UML.test(text)) break;
      const { n, map } = normMap(text, alt);
      for (const w of words) {
        let p = n.indexOf(w);
        while (p !== -1) {
          ranges.push([map[p], map[p + w.length - 1] + 1]);
          p = n.indexOf(w, p + 1);
        }
      }
    }
    if (!ranges.length) return esc(text);
    ranges.sort((a, b) => a[0] - b[0]);
    const merged = [ranges[0].slice()];
    for (const r of ranges) {
      const m = merged[merged.length - 1];
      if (r[0] <= m[1]) m[1] = Math.max(m[1], r[1]); else merged.push(r.slice());
    }
    let html = "", last = 0;
    for (const [a, b] of merged) {
      html += esc(text.slice(last, a)) + "<mark>" + esc(text.slice(a, b)) + "</mark>";
      last = b;
    }
    return html + esc(text.slice(last));
  }
  const artistDisplay = (a) => a.replace(/,(?=\S)/g, ", ");
  const stripThe = (s) => s.replace(/^the\s+/i, "");
  function letterOf(s) { // 0..25 = A..Z, 26 = #
    const m = s.match(/[\p{L}\p{N}]/u);
    if (!m) return 26;
    const c = norm(m[0]).charAt(0);
    const k = c.charCodeAt(0) - 97;
    return k >= 0 && k < 26 ? k : 26;
  }
  const collator = new Intl.Collator("de", { sensitivity: "base", numeric: true });

  // ------------------------------------------------------------------ Daten
  let D = null;          // Rohdaten
  let N = 0;
  let IDX = null;        // abgeleitete Strukturen

  function validData(d, expectVersion) {
    if (!d || typeof d !== "object") return false;
    if (!Array.isArray(d.rows) || !Array.isArray(d.artists) || !Array.isArray(d.albums)) return false;
    if (typeof d.zeilen === "number" && d.zeilen !== d.rows.length) return false;
    if (expectVersion && d.version !== expectVersion) return false;
    const r = d.rows[d.rows.length - 1];
    if (d.rows.length && (!Array.isArray(r) || r.length < 4 || d.artists[r[1]] === undefined || d.albums[r[2]] === undefined)) return false;
    return true;
  }

  function buildIndex(d) {
    const t0 = performance.now();
    const rows = d.rows, n = rows.length;
    const nA = d.artists.map(normIdx), nB = d.albums.map(normIdx);
    const aLetter = new Uint8Array(d.artists.length);
    const aKey = d.artists.map((a) => stripThe(a));
    for (let i = 0; i < d.artists.length; i++) aLetter[i] = letterOf(aKey[i]);
    const song = new Array(n), nS = new Array(n), all = new Array(n);
    const ai = new Int32Array(n), bi = new Int32Array(n), yr = new Int16Array(n), sLetter = new Uint8Array(n);
    const songCache = new Map();
    for (let i = 0; i < n; i++) {
      const r = rows[i];
      const s = String(r[0]);
      song[i] = s; ai[i] = r[1]; bi[i] = r[2]; yr[i] = r[3] | 0;
      let ns = songCache.get(s);
      if (ns === undefined) { ns = normIdx(s); songCache.set(s, ns); }
      nS[i] = ns;
      all[i] = ns + " \u0002 " + nA[r[1]] + " \u0002 " + nB[r[2]];
      sLetter[i] = letterOf(s);
    }
    // Sortierreihenfolgen einmalig vorberechnen
    const ident = new Int32Array(n); for (let i = 0; i < n; i++) ident[i] = i;
    const aRank = new Int32Array(d.artists.length);
    Array.from(d.artists.keys()).sort((x, y) => collator.compare(aKey[x], aKey[y]) || x - y)
      .forEach((a, k) => { aRank[a] = k; });
    const byArtist = Int32Array.from(ident).sort((x, y) => aRank[ai[x]] - aRank[ai[y]] || x - y);
    const byYear = Int32Array.from(ident).sort((x, y) => {
      const a = yr[x] || -1, b = yr[y] || -1; return b - a || x - y;
    });
    const artistCount = new Int32Array(d.artists.length);
    for (let i = 0; i < n; i++) artistCount[ai[i]]++;
    const artistOrder = Array.from(d.artists.keys()).filter((a) => artistCount[a] > 0)
      .sort((x, y) => aRank[x] - aRank[y]);
    const ms = performance.now() - t0;
    return { song, nS, nA, nB, all, ai, bi, yr, sLetter, aLetter, order: { song: ident, artist: byArtist, year: byYear },
      aRank, artistCount, artistOrder, buildMs: ms, vocab: null };
  }

  // ------------------------------------------------------------------ Einstellungen
  const APP_VERSION = "dev"; // wird im GitHub-Lauf durch den Commit ersetzt
  const LS_SET = "musikliste-einstellungen", LS_RECENT = "musikliste-zuletzt", LS_CHECKED = "musikliste-geprueft";
  const SET_DEFAULT = { font: "normal", theme: "auto", palette: "zeche", sort: "song", match: "teil", accents: true, density: "ausfuehrlich", recent: true };
  let SET = Object.assign({}, SET_DEFAULT);
  try { Object.assign(SET, JSON.parse(localStorage.getItem(LS_SET) || "{}")); } catch (e) { /* egal */ }
  function applySettings() {
    const d = document.documentElement;
    d.dataset.theme = SET.theme; d.dataset.palette = SET.palette; d.dataset.font = SET.font; d.dataset.density = SET.density;
    const dark = SET.theme === "dunkel" || (SET.theme === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
    document.querySelectorAll('meta[name="theme-color"]').forEach((m) => { m.content = dark ? "#101317" : "#f4f6fa"; m.removeAttribute("media"); });
  }
  function saveSettings() { try { localStorage.setItem(LS_SET, JSON.stringify(SET)); } catch (e) { /* egal */ } }

  // ------------------------------------------------------------------ Zustand
  const DEFAULT = { q: "", scope: "all", sort: "song", letterBy: "song", letter: -1, decades: [], yfrom: "", yto: "", view: "songs" };
  DEFAULT.sort = SET.sort;
  let S = Object.assign({}, DEFAULT);
  try { Object.assign(S, JSON.parse(sessionStorage.getItem(LS_STATE) || "{}")); } catch (e) { /* egal */ }
  let sub = null; // {type:'artist'|'album', id, from:'songs'|'artists'}
  const saveState = () => { try { sessionStorage.setItem(LS_STATE, JSON.stringify(S)); } catch (e) { /* egal */ } };

  const filtersActive = () => S.letter >= 0 || S.decades.length > 0 || S.yfrom !== "" || S.yto !== "";
  const anythingActive = () => filtersActive() || S.q.trim() !== "" || S.scope !== "all" || S.sort !== SET.sort;

  // ------------------------------------------------------------------ Suche
  function queryWords() { return norm(S.q).split(" ").filter(Boolean); }

  function yearTest() {
    const yf = parseInt(S.yfrom, 10), yt = parseInt(S.yto, 10);
    const hasRange = !isNaN(yf) || !isNaN(yt);
    const dec = S.decades;
    if (!hasRange && !dec.length) return null;
    const lo = isNaN(yf) ? -Infinity : yf, hi = isNaN(yt) ? Infinity : yt;
    return (y) => {
      if (!y) return false; // ohne Jahr nur sichtbar, wenn kein Jahresfilter aktiv ist
      if (hasRange && (y < lo || y > hi)) return false;
      if (dec.length && dec.indexOf(Math.floor(y / 10) * 10) === -1) return false;
      return true;
    };
  }

  // Suchverhalten: Teilwort (ueberall), Wortanfang oder ganzes Wort
  function has(s, w, mode) {
    let p = s.indexOf(w);
    if (mode === "teil") return p !== -1;
    while (p !== -1) {
      if ((p === 0 || s.charCodeAt(p - 1) === 32) &&
          (mode !== "ganz" || p + w.length === s.length || s.charCodeAt(p + w.length) === 32)) return true;
      p = s.indexOf(w, p + 1);
    }
    return false;
  }
  // "Akzente beachten": zusaetzliche Pruefung ohne Akzent-Entfernung (é ist dann nicht e)
  function strictNorm(s) {
    return s.toLowerCase().normalize("NFC").replace(/['’‘`´ʼ.]/g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
  }
  let strictA = null, strictB = null;
  function strictOk(i, sw, scope) {
    if (!strictA) { strictA = D.artists.map(strictNorm); strictB = D.albums.map(strictNorm); }
    const I = IDX;
    const f = scope === "song" ? strictNorm(I.song[i]) : scope === "artist" ? strictA[I.ai[i]] : scope === "album" ? strictB[I.bi[i]]
      : strictNorm(I.song[i]) + " \u0002 " + strictA[I.ai[i]] + " \u0002 " + strictB[I.bi[i]];
    for (const w of sw) if (!has(f, w, SET.match)) return false;
    return true;
  }

  function search() {
    const t0 = performance.now();
    const mode = SET.match;
    const sw = SET.accents ? null : strictNorm(S.q).split(" ").filter(Boolean);
    const I = IDX, words = queryWords();
    const field = S.scope === "song" ? I.nS : S.scope === "all" ? I.all : null;
    const order = I.order[S.sort];
    const yt = yearTest();
    const L = S.letter, byArtist = S.letterBy === "artist";
    const out = new Int32Array(N);
    let k = 0;
    // Interpret/Album: einmal pro Interpret bzw. Album pruefen
    let okSet = null;
    if (words.length && (S.scope === "artist" || S.scope === "album")) {
      const src = S.scope === "artist" ? I.nA : I.nB;
      okSet = new Uint8Array(src.length);
      outer: for (let j = 0; j < src.length; j++) {
        const s = src[j];
        for (let w = 0; w < words.length; w++) if (!has(s, words[w], mode)) continue outer;
        okSet[j] = 1;
      }
    }
    const ai = I.ai, bi = I.bi, yr = I.yr, sL = I.sLetter, aL = I.aLetter, wn = words.length;
    outer2: for (let p = 0; p < N; p++) {
      const i = order[p];
      if (L >= 0 && (byArtist ? aL[ai[i]] : sL[i]) !== L) continue;
      if (yt !== null && !yt(yr[i])) continue;
      if (wn) {
        if (okSet) { if (!okSet[S.scope === "artist" ? ai[i] : bi[i]]) continue; }
        else {
          const s = field[i];
          for (let w = 0; w < wn; w++) if (!has(s, words[w], mode)) continue outer2;
        }
        if (sw && sw.length && !strictOk(i, sw, S.scope)) continue;
      }
      out[k++] = i;
    }
    const res = out.subarray(0, k);
    window.__lastSearchMs = performance.now() - t0;
    return { res, words };
  }

  // Interpreten-Ansicht: Interpreten filtern (Suchtext auf Interpret, Buchstabe auf Interpret)
  function searchArtists() {
    const I = IDX, words = queryWords();
    const out = [];
    for (const a of I.artistOrder) {
      if (S.letter >= 0 && I.aLetter[a] !== S.letter) continue;
      const s = I.nA[a];
      let ok = true;
      for (const w of words) if (!has(s, w, SET.match)) { ok = false; break; }
      if (ok) out.push(a);
    }
    return { res: out, words };
  }

  // Tippfehler-Toleranz (Levenshtein-Distanz 1)
  function lev1(a, b) {
    const la = a.length, lb = b.length;
    if (Math.abs(la - lb) > 1 || a === b) return false;
    let i = 0, j = 0, diff = 0;
    while (i < la && j < lb) {
      if (a[i] === b[j]) { i++; j++; continue; }
      if (++diff > 1) return false;
      if (la > lb) i++; else if (lb > la) j++; else { i++; j++; }
    }
    return diff + (la - i) + (lb - j) <= 1;
  }
  function suggestion(words) {
    const long = words.filter((w) => w.length >= 5);
    if (!long.length) return null;
    if (!IDX.vocab) {
      const v = new Map();
      const add = (s) => { for (const w of s.split(" ")) if (w.length >= 4 && w !== "\u0001") v.set(w, (v.get(w) || 0) + 1); };
      IDX.nA.forEach(add); IDX.nB.forEach(add);
      for (const s of new Set(IDX.nS)) add(s);
      IDX.vocab = v;
    }
    let repl = null;
    for (const w of long) {
      if (IDX.vocab.has(w)) continue;
      let best = null, bc = 0;
      for (const [cand, c] of IDX.vocab) if (c > bc && lev1(w, cand)) { best = cand; bc = c; }
      if (best) { repl = repl || {}; repl[w] = best; }
    }
    if (!repl) return null;
    return words.map((w) => repl[w] || w).join(" ");
  }

  // ------------------------------------------------------------------ Virtuelle Liste
  // Bloecke zu je BLOCK Zeilen. Nur Bloecke nahe am sichtbaren Bereich stehen im DOM.
  const BLOCK = 50;
  class VList {
    constructor(el, renderItem, onTap) {
      this.el = el; this.renderItem = renderItem; this.items = []; this.blocks = [];
      this.est = 76; this.words = [];
      el.addEventListener("click", (e) => {
        const r = e.target.closest("[data-i]");
        if (r) onTap(+r.dataset.i);
      });
    }
    set(items, words) {
      this.items = items; this.words = words;
      this.el.textContent = "";
      this.blocks = [];
      const nb = Math.ceil(items.length / BLOCK);
      const frag = document.createDocumentFragment();
      for (let b = 0; b < nb; b++) {
        const div = document.createElement("div");
        div.className = "blk";
        const cnt = Math.min(BLOCK, items.length - b * BLOCK);
        const h = this.est * cnt;
        div.style.height = h + "px";
        frag.appendChild(div);
        this.blocks.push({ el: div, on: false, h, measured: false });
      }
      this.el.appendChild(frag);
      this.update();
    }
    update() {
      if (this.el.hidden || !this.blocks.length) return;
      const vh = window.innerHeight;
      const listTop = this.el.getBoundingClientRect().top; // relativ zum Viewport
      let y = listTop;
      const keepLo = -2 * vh, keepHi = 3 * vh, showLo = -vh, showHi = 2 * vh;
      let adjust = 0;
      for (let b = 0; b < this.blocks.length; b++) {
        const blk = this.blocks[b];
        const top = y, bot = y + blk.h;
        if (bot > showLo && top < showHi) {
          if (!blk.on) {
            const old = blk.h;
            this.fill(b);
            const nh = blk.el.offsetHeight;
            blk.h = nh; blk.measured = true;
            if (bot <= 0) adjust += nh - old; // Block oberhalb: Sprung ausgleichen
            this.learn(b);
          }
        } else if (blk.on && (bot < keepLo || top > keepHi)) {
          blk.el.style.height = blk.h + "px";
          blk.el.textContent = "";
          blk.on = false;
        }
        y += blk.h;
      }
      if (adjust) window.scrollBy(0, adjust);
    }
    fill(b) {
      const blk = this.blocks[b];
      const start = b * BLOCK, end = Math.min(this.items.length, start + BLOCK);
      let html = "";
      for (let k = start; k < end; k++) html += this.renderItem(this.items[k], this.words);
      blk.el.innerHTML = html;
      blk.el.style.height = "";
      blk.on = true;
    }
    learn(b) {
      const cnt = Math.min(BLOCK, this.items.length - b * BLOCK);
      if (cnt < 5) return;
      const avg = this.blocks[b].h / cnt;
      if (Math.abs(avg - this.est) > 4) {
        this.est = avg;
        for (let k = 0; k < this.blocks.length; k++) {
          const o = this.blocks[k];
          if (!o.measured) {
            o.h = avg * Math.min(BLOCK, this.items.length - k * BLOCK);
            if (!o.on) o.el.style.height = o.h + "px";
          }
        }
      }
    }
  }

  function renderSong(i, words) {
    const I = IDX, sc = S.scope;
    const wS = sc === "all" || sc === "song" ? words : [];
    const wA = sc === "all" || sc === "artist" ? words : [];
    const wB = sc === "all" || sc === "album" ? words : [];
    const a = artistDisplay(D.artists[I.ai[i]]), b = D.albums[I.bi[i]];
    const y = I.yr[i] ? String(I.yr[i]) : "";
    if (SET.density === "kompakt") {
      return '<div class="row compact" role="listitem" data-i="' + i + '"><div class="song">' + highlight(I.song[i], wS) +
        ' <span class="inl">· ' + highlight(a, wA) + '</span></div><div class="yr">' + y + "</div></div>";
    }
    return '<div class="row" role="listitem" data-i="' + i + '"><div class="song">' + highlight(I.song[i], wS) +
      '</div><div class="sub">' + highlight(a, wA) + (b ? " · " + highlight(b, wB) : "") +
      '</div><div class="yr">' + y + "</div></div>";
  }
  function renderArtist(a, words) {
    return '<div class="row arow" role="listitem" data-i="' + a + '"><div class="song">' +
      highlight(artistDisplay(D.artists[a]) || "(ohne Interpret)", words) + '</div><div class="yr">' +
      fmt(IDX.artistCount[a]) + (IDX.artistCount[a] === 1 ? " Song" : " Songs") + "</div></div>";
  }

  // ------------------------------------------------------------------ Bereich Songs | Konzerte (Konzerte: konzerte.js)
  const LS_AREA = "musikliste-bereich";
  let area = "songs";
  try { if (localStorage.getItem(LS_AREA) === "konzerte") area = "konzerte"; } catch (e) { /* egal */ }
  let songsScroll = 0, songsStale = false; // songsStale: Songliste muss beim Zurueckwechseln neu gezeichnet werden
  const songView = () => (sub ? vSub : S.view === "artists" ? vArtists : vSongs);
  function applyArea() {
    document.body.dataset.area = area;
    document.querySelectorAll(".seg-area button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.area === area)));
    $("top").classList.toggle("open", area === "songs" ? !$("filters").hidden : K.filtersOpen());
  }
  function setArea(a) {
    if (a === area) return;
    if (area === "songs") songsScroll = window.scrollY; else K.leave();
    area = a;
    try { localStorage.setItem(LS_AREA, a); } catch (e) { /* egal */ }
    applyArea();
    if (a === "konzerte") { K.enter(); return; }
    if (songsStale) { songsStale = false; refresh(true); }
    window.scrollTo({ top: songsScroll, behavior: "instant" });
    requestAnimationFrame(() => songView().update());
  }

  // ------------------------------------------------------------------ Oberflaeche
  const elList = $("list"), elArtists = $("artists"), elSub = $("sub"), elEmpty = $("empty");
  const vSongs = new VList(elList, renderSong, openDetail);
  const vArtists = new VList(elArtists, renderArtist, (a) => openSub("artist", a, "artists"));
  const vSub = new VList(elSub, (i) => renderSong(i, []), openDetail);
  const scrollPos = { songs: 0, artists: 0 };

  function buildStatic() {
    const L = $("letters");
    let h = "";
    for (let k = 0; k < 27; k++) h += '<button type="button" data-letter="' + k + '" aria-pressed="false">' + (k < 26 ? String.fromCharCode(65 + k) : "#") + "</button>";
    L.innerHTML = h;
    const dec = [1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020];
    $("decades").innerHTML = dec.map((d) => '<button type="button" data-decade="' + d + '" aria-pressed="false">' +
      (d < 2000 ? String(d).slice(2) + "er" : d + "er") + "</button>").join("");
  }

  function syncControls() {
    const press = (sel, attr, val) => document.querySelectorAll(sel).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset[attr] === String(val))));
    press(".seg-view button", "view", sub ? (sub.type === "artist" ? "artists" : sub.from) : S.view);
    press(".seg-scope button", "scope", S.scope);
    press(".seg-sort button", "sort", S.sort);
    press(".seg-letterby button", "letterby", S.letterBy);
    document.querySelectorAll("#letters button").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.letter === S.letter)));
    document.querySelectorAll("#decades button").forEach((b) => b.setAttribute("aria-pressed", String(S.decades.indexOf(+b.dataset.decade) !== -1)));
    if ($("q").value !== S.q) $("q").value = S.q;
    if ($("yfrom").value !== S.yfrom) $("yfrom").value = S.yfrom;
    if ($("yto").value !== S.yto) $("yto").value = S.yto;
    $("qclear").hidden = !S.q;
    $("reset").hidden = !anythingActive();
    const fc = (S.letter >= 0 ? 1 : 0) + S.decades.length + (S.yfrom !== "" || S.yto !== "" ? 1 : 0);
    $("fcount").textContent = fc ? "(" + fc + ")" : "";
    const artistsView = !sub && S.view === "artists";
    document.querySelector(".seg-scope").hidden = artistsView || !!sub;
    document.querySelector(".seg-sort").parentElement.hidden = artistsView;
    document.querySelector(".seg-letterby").hidden = artistsView;
    $("decades").parentElement.hidden = artistsView;
    document.querySelector(".years").parentElement.hidden = artistsView;
  }

  function showEmpty(words) {
    elEmpty.hidden = false;
    let html = "Nichts gefunden. Tipp: weniger Wörter eingeben.";
    const s = words.length ? suggestion(words) : null;
    if (s) html += '<div class="sugg"><button type="button" class="btn btn-primary" id="sugg">Meintest du: ' + esc(s) + "?</button></div>";
    elEmpty.innerHTML = html;
    const b = $("sugg");
    if (b) b.addEventListener("click", () => { S.q = s; refresh(); });
  }

  function refresh(keepScroll) {
    if (area === "konzerte") { songsStale = true; return; }
    if (!IDX) return;
    saveState();
    syncControls();
    renderRecent();
    elEmpty.hidden = true;
    if (sub) return;
    if (S.view === "artists") {
      const { res, words } = searchArtists();
      $("count").textContent = fmt(res.length) + (res.length === 1 ? " Interpret" : " Interpreten");
      elList.hidden = true; elArtists.hidden = false;
      vArtists.set(res, words);
      if (!res.length) showEmpty(words);
    } else {
      const { res, words } = search();
      const total = !anythingActive() || (!S.q.trim() && !filtersActive());
      $("count").textContent = fmt(res.length) + (total && res.length === N ? " Songs gesamt" : " Treffer");
      elArtists.hidden = true; elList.hidden = false;
      vSongs.set(res, words);
      if (!res.length) showEmpty(words);
    }
    if (!keepScroll) window.scrollTo({ top: 0, behavior: "auto" });
    requestAnimationFrame(() => (S.view === "artists" ? vArtists : vSongs).update());
  }

  // Zuletzt gesucht
  let RECENT = [];
  try { RECENT = JSON.parse(localStorage.getItem(LS_RECENT) || "[]"); } catch (e) { RECENT = []; }
  function remember(q) {
    q = (q || "").trim();
    if (q.length < 2 || !SET.recent) return;
    RECENT = [q].concat(RECENT.filter((x) => x.toLowerCase() !== q.toLowerCase())).slice(0, 8);
    try { localStorage.setItem(LS_RECENT, JSON.stringify(RECENT)); } catch (e) { /* egal */ }
    renderRecent();
  }
  function renderRecent() {
    const el = $("recent");
    const show = SET.recent && RECENT.length && !S.q.trim() && !sub;
    el.hidden = !show;
    if (show) {
      el.innerHTML = '<span class="rlabel">Zuletzt:</span>' + RECENT.map((q, k) => '<button type="button" data-k="' + k + '">' + esc(q) + "</button>").join("");
    }
    const list = $("recent-list");
    if (list) list.innerHTML = RECENT.map((q) => "<li>" + esc(q) + "</li>").join("");
  }
  let remT = 0;

  let deb = 0;
  function onInput() {
    clearTimeout(remT);
    remT = setTimeout(() => remember(S.q), 2500);
    clearTimeout(deb);
    S.q = $("q").value;
    deb = setTimeout(refresh, 80);
  }

  // Unterliste: Songs eines Interpreten oder eines Albums
  function openSub(type, id, from) {
    scrollPos[S.view] = window.scrollY;
    sub = { type, id, from };
    const I = IDX, items = [];
    for (let i = 0; i < N; i++) if ((type === "artist" ? I.ai[i] : I.bi[i]) === id) items.push(i);
    $("subtitle").textContent = type === "artist" ? artistDisplay(D.artists[id]) : "Album: " + (D.albums[id] || "(ohne Album)");
    $("subhead").hidden = false;
    elList.hidden = true; elArtists.hidden = true; elSub.hidden = false; elEmpty.hidden = true;
    $("count").textContent = fmt(items.length) + (items.length === 1 ? " Song" : " Songs");
    syncControls();
    vSub.set(items, []);
    window.scrollTo({ top: 0, behavior: "auto" });
    requestAnimationFrame(() => vSub.update());
  }
  function closeSub() {
    if (!sub) return;
    const from = sub.from;
    sub = null;
    $("subhead").hidden = true; elSub.hidden = true;
    S.view = from;
    refresh(true);
    requestAnimationFrame(() => {
      window.scrollTo({ top: scrollPos[from] || 0, behavior: "auto" });
      requestAnimationFrame(() => (from === "artists" ? vArtists : vSongs).update());
    });
  }

  // Detailkarte
  let detailIdx = -1;
  function openDetail(i) {
    detailIdx = i;
    remember(S.q);
    const I = IDX;
    $("d-song").textContent = I.song[i];
    $("d-artist").textContent = artistDisplay(D.artists[I.ai[i]]) || "–";
    $("d-album").textContent = D.albums[I.bi[i]] || "–";
    $("d-year").textContent = I.yr[i] ? String(I.yr[i]) : "unbekannt";
    $("detail").hidden = false;
    $("d-close").focus({ preventScroll: true });
  }
  function closeDetail() { $("detail").hidden = true; detailIdx = -1; }

  function toast(msg, ms) {
    const t = $("toast");
    t.textContent = msg; t.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { t.hidden = true; }, ms || 4000);
  }

  function setStand() {
    if (!D) return;
    $("stand").textContent = "Liste vom " + (D.stand || "?") + " · " + fmt(D.rows.length) + " Songs";
  }

  // ------------------------------------------------------------------ Einstellungsseite
  const MATCH_HINT = {
    teil: "„ounta“ findet auch „Mountain“ (Wortteile überall).",
    anfang: "„moun“ findet „Mountain“, „ounta“ nicht (Wörter, die so anfangen).",
    ganz: "„mountain“ findet nur das ganze Wort, „moun“ nicht.",
  };
  function fmtTime(ts) {
    if (!ts) return "noch nie";
    const d = new Date(ts);
    return d.toLocaleDateString("de-DE") + ", " + d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" }) + " Uhr";
  }
  function syncSettings() {
    document.querySelectorAll("[data-setting]").forEach((g) => {
      const key = g.dataset.setting;
      g.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.value === SET[key])));
    });
    $("set-accents").checked = !!SET.accents;
    $("set-recent").checked = !!SET.recent;
    $("match-hint").textContent = MATCH_HINT[SET.match] || "";
    $("i-stand").textContent = D ? (D.stand || "?") : "–";
    $("i-count").textContent = D ? fmt(D.rows.length) : "–";
    $("i-checked").textContent = fmtTime(+localStorage.getItem(LS_CHECKED) || 0);
    $("i-version").textContent = D ? D.version : "–";
    $("i-kstand").textContent = K.data ? (K.data.stand || "?") : "–";
    $("i-kcount").textContent = K.data ? fmt(K.data.rows.length) : "–";
    document.querySelectorAll(".appver").forEach((e) => { e.textContent = APP_VERSION; });
    renderRecent();
    syncGh();
    syncAvail();
  }
  let settingsScroll = 0;
  function openSettings() {
    settingsScroll = window.scrollY;
    syncSettings();
    $("set-status").textContent = "";
    $("settings").hidden = false;
    $("settings").scrollTop = 0;
    $("help").hidden = true;
  }
  function closeSettings() {
    $("settings").hidden = true;
    refresh(true);
    K.refresh(true);
    requestAnimationFrame(() => window.scrollTo({ top: settingsScroll, behavior: "auto" }));
  }
  function changeSetting(key, val) {
    SET[key] = val;
    saveSettings(); applySettings();
    if (key === "sort") S.sort = val;
    if (key === "match" || key === "accents") { strictA = null; }
    syncSettings();
  }
  let helpScroll = 0;
  function openHelp() {
    helpScroll = window.scrollY;
    showHelp(area === "konzerte" ? "khelp" : "help");
  }
  function showHelp(id) {
    document.querySelectorAll(".appver").forEach((e) => { e.textContent = APP_VERSION; });
    $("help").hidden = id !== "help"; $("khelp").hidden = id !== "khelp";
    $(id).scrollTop = 0;
  }
  function closeHelp() {
    $("help").hidden = true; $("khelp").hidden = true;
    requestAnimationFrame(() => window.scrollTo({ top: helpScroll, behavior: "auto" }));
  }
  // ------------------------------------------------------------------ GitHub-Verbindung
  // "Auf neue Listen prüfen" und "Neue Listen holen" starten den GitHub-Lauf ueber die API.
  // Der Schluessel (fein begrenztes Token, nur Actions dieses Repos) liegt nur im localStorage dieses Geraets.
  const LS_GH = "musikliste-github";
  const GH_WF = "update.yml";
  const STEP_NEU = "Ergebnis: neue Liste in OneDrive";
  const STEP_SONGS = "Ergebnis: Songliste ist neu";
  const STEP_KONZERTE = "Ergebnis: Konzertliste ist neu";
  const STEP_KFEHLT = "Ergebnis: Konzertliste nicht lesbar";
  const STEP_GLEICH = "Ergebnis: keine neue Liste in OneDrive";
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function ghCfg() {
    try { const c = JSON.parse(lsGet(LS_GH) || "null"); if (c && c.token && c.repo) return c; } catch (e) { /* egal */ }
    return null;
  }
  function ghRepoGuess(h = location.hostname, path = location.pathname) {
    if (!h.endsWith(".github.io")) return "";
    const owner = h.split(".")[0];
    const r = path.split("/").filter(Boolean)[0];
    return owner + "/" + (r || h);
  }
  function ghApi() { return lsGet("musikliste-github-api") || "https://api.github.com"; }
  function ghPoll() { return +(lsGet("musikliste-github-poll") || 4000); }
  function ghWait() { return +(lsGet("musikliste-github-max") || 12 * 60000); }
  class GhErr extends Error { constructor(code, url, info) { super(code); this.code = code; this.url = url || ""; this.info = info || ""; } }
  async function ghFetch(cfg, path, body) {
    let r;
    try {
      r = await fetch(ghApi() + "/repos/" + cfg.repo + path, {
        method: body ? "POST" : "GET", cache: "no-store",
        headers: Object.assign({ "Authorization": "Bearer " + cfg.token, "Accept": "application/vnd.github+json" },
          body ? { "Content-Type": "application/json" } : {}),
        body: body ? JSON.stringify(body) : undefined,
      });
    } catch (e) { throw new GhErr(navigator.onLine ? "netz" : "offline"); }
    if (r.status === 401) throw new GhErr("schluessel");
    if (r.status === 403 || r.status === 404) throw new GhErr("rechte");
    if (!r.ok) {
      let msg = ""; try { msg = (await r.json()).message || ""; } catch (e) { msg = ""; }
      if (r.status === 422 && /input/i.test(msg)) throw new GhErr("workflow", "", "HTTP 422: " + msg);
      throw new GhErr("github", "", "HTTP " + r.status + (msg ? ": " + msg : ""));
    }
    return r;
  }
  // Startet den Lauf und wartet, bis er fertig ist. Ergebnis: {neu, gleich, ok, url}
  async function ghRun(cfg, inputs, onStatus) {
    const t0 = Date.now(), until = t0 + ghWait();
    let ref = "main";
    try { ref = (await (await ghFetch(cfg, "")).json()).default_branch || "main"; } catch (e) { if (e.code === "schluessel") throw e; ref = "main"; }
    const r = await ghFetch(cfg, "/actions/workflows/" + GH_WF + "/dispatches", { ref, inputs, return_run_details: true });
    let id = null;
    if (r.status === 200) { try { id = (await r.json()).workflow_run_id || null; } catch (e) { id = null; } }
    while (!id) {  // aeltere API ohne Lauf-Nummer: den gerade gestarteten Lauf suchen
      if (Date.now() > until) throw new GhErr("zeit");
      await sleep(ghPoll());
      const l = await (await ghFetch(cfg, "/actions/workflows/" + GH_WF + "/runs?event=workflow_dispatch&per_page=5")).json();
      const run = (l.workflow_runs || []).find((x) => Date.parse(x.created_at) >= t0 - 90000);
      if (run) id = run.id;
    }
    let run;
    for (;;) {
      run = await (await ghFetch(cfg, "/actions/runs/" + id)).json();
      if (run.status === "completed") break;
      onStatus(run.status === "in_progress" ? "lauf" : "warte");
      if (Date.now() > until) throw new GhErr("zeit", run.html_url);
      await sleep(ghPoll());
    }
    const jobs = await (await ghFetch(cfg, "/actions/runs/" + id + "/jobs")).json();
    const steps = [].concat(...(jobs.jobs || []).map((j) => j.steps || []));
    const done = (n) => steps.some((x) => x.name === n && x.conclusion === "success");
    const res = { ok: run.conclusion === "success", neu: done(STEP_NEU), gleich: done(STEP_GLEICH),
      welche: (done(STEP_SONGS) ? "S" : "") + (done(STEP_KONZERTE) ? "K" : ""), kFehlt: done(STEP_KFEHLT), url: run.html_url || "" };
    if (!res.ok) throw new GhErr("lauf", res.url);
    return res;
  }
  const GH_ERR = {
    schluessel: "Der GitHub-Schlüssel ist ungültig oder abgelaufen. Dennis muss ihn unter „GitHub-Verbindung“ erneuern.",
    rechte: "Der GitHub-Schlüssel darf den Lauf nicht starten (Repository oder Rechte prüfen).",
    github: "GitHub antwortet gerade nicht richtig. Bitte später noch einmal versuchen.",
    netz: "GitHub ist gerade nicht erreichbar. Bitte später noch einmal versuchen.",
    offline: "Keine Internetverbindung. Die gespeicherte Liste bleibt aktiv.",
    zeit: "GitHub braucht gerade sehr lange. Bitte in ein paar Minuten noch einmal versuchen.",
    workflow: "Die Workflow-Datei auf GitHub ist noch die alte. Bitte .github/workflows/update.yml durch die neue update.yml ersetzen.",
    lauf: "Der GitHub-Lauf ist fehlgeschlagen. Dennis findet die Meldung unter GitHub → Actions.",
  };
  const ghErrText = (e) => (GH_ERR[e.code] || GH_ERR.github) + (e.info ? " (" + e.info + ")" : "");
  const ghStatusText = (was) => (s) => (s === "lauf" ? "GitHub " + was + " … (dauert etwa 1 bis 3 Minuten)" : "Warte auf GitHub …");
  function syncGh() {
    const c = ghCfg();
    $("gh-state").textContent = c ? "Verbunden mit " + c.repo : "Nicht verbunden";
    $("gh-state").classList.toggle("ok", !!c);
    if (!$("gh-repo").value) $("gh-repo").value = c ? c.repo : ghRepoGuess();
    $("set-gh-hint").textContent = c ? "" :
      "Ohne GitHub-Verbindung sieht die App nur die zuletzt veröffentlichte Liste. Neue Dateien aus OneDrive kommen automatisch alle 6 Stunden dazu.";
  }
  async function ghSave() {
    const st = $("gh-status");
    const repo = $("gh-repo").value.trim().replace(/^https?:\/\/github\.com\//, "").replace(/\/+$/, "");
    const token = $("gh-token").value.trim() || (ghCfg() || {}).token || "";
    if (!/^[\w.-]+\/[\w.-]+$/.test(repo)) { st.textContent = "Bitte das Repository als name/repository eintragen."; return; }
    if (!token) { st.textContent = "Bitte den Schlüssel einfügen."; return; }
    st.textContent = "Teste die Verbindung …";
    try {
      await ghFetch({ repo, token }, "/actions/workflows/" + GH_WF);
      localStorage.setItem(LS_GH, JSON.stringify({ repo, token }));
      $("gh-token").value = "";
      st.textContent = "Gespeichert. Die Verbindung zu " + repo + " funktioniert.";
    } catch (e) {
      st.textContent = e.code === "rechte" ? "Nicht gespeichert: Repository nicht gefunden oder der Schlüssel hat keine Rechte dafür." :
        "Nicht gespeichert: " + (GH_ERR[e.code] || GH_ERR.github);
    }
    syncGh();
  }
  const LS_AVAIL = "musikliste-neu-verfuegbar";
  // Wert: "S" Songliste, "K" Konzertliste, "SK" beide, "1" unbekannt welche (alte Workflow-Datei)
  function availTxt(v) {
    return { S: "eine neue Songliste", K: "eine neue Konzertliste", SK: "eine neue Songliste und eine neue Konzertliste" }[v] || "eine neue Liste";
  }
  function setAvail(v) { try { v ? localStorage.setItem(LS_AVAIL, v) : localStorage.removeItem(LS_AVAIL); } catch (e) { /* egal */ } syncAvail(); }
  function syncAvail() {
    const v = lsGet(LS_AVAIL), on = !!v;
    $("set-reload").disabled = busy || !on;
    $("set-reload-hint").textContent = busy ? "" : on ? "Bereit zum Holen: " + availTxt(v) + "." :
      "„Neue Listen holen“ wird aktiv, sobald „Auf neue Listen prüfen“ etwas Neues findet.";
  }
  let busy = false;
  async function runBusy(fn) {
    if (busy) return;
    busy = true; $("set-check").disabled = true; $("set-reload").disabled = true;
    try { await fn($("set-status")); } finally {
      busy = false; $("set-check").disabled = false; syncSettings();
    }
  }
  const standTxt = () => (D && D.stand ? "Stand " + D.stand : "Stand unbekannt");
  const aktuellTxt = () => (K.data ? "Beide Listen sind aktuell (Songs: " + standTxt() + ", Konzerte: Stand " + (K.data.stand || "unbekannt") + ")." :
    "Die Songliste ist aktuell (" + standTxt() + ").");
  async function doCheck(st) {
    st.textContent = "Prüfe …";
    const [r, k] = await Promise.all([checkUpdate(), K.checkUpdate()]);
    if (r === "neu" || k === "neu" || (r === "aktuell" && !ghCfg())) setAvail(false);
    if (r === "neu" || k === "neu") {
      st.textContent = [r === "neu" ? "Neue Songliste geladen · " + standTxt() + " · " + fmt(D.rows.length) + " Songs" : "",
        k === "neu" ? "Neue Konzertliste geladen · " + K.standTxt() : ""].filter(Boolean).join(". ");
      return;
    }
    if (r === "offline") { st.textContent = GH_ERR.offline; return; }
    const cfg = ghCfg();
    if (!cfg) {
      st.textContent = r === "aktuell" ? aktuellTxt() : "Prüfen hat nicht geklappt. Die gespeicherte Liste bleibt aktiv.";
      return;
    }
    st.textContent = "Schaue in OneDrive nach …";
    try {
      const g = await ghRun(cfg, { nur_pruefen: "true" }, (s) => { st.textContent = ghStatusText("schaut in OneDrive nach")(s); });
      setAvail(g.neu ? g.welche || "1" : "");
      st.textContent = (g.neu ? "In OneDrive " + (g.welche === "SK" ? "liegen " : "liegt ") + availTxt(g.welche) + ". Tippe auf „Neue Listen holen“." :
        g.kFehlt ? "Die Songliste ist aktuell (" + standTxt() + ")." : aktuellTxt() + " In OneDrive liegt nichts Neueres.") +
        (g.kFehlt ? " Die Konzertliste ließ sich in OneDrive nicht lesen." : "");
    } catch (e) { st.textContent = ghErrText(e); }
  }
  async function publishedVersion(file) {
    try {
      const r = await fetch(file + "?t=" + Date.now(), { cache: "no-store" });
      return r.ok ? (await r.json()).version || null : null;
    } catch (e) { return null; }
  }
  async function reloadPublished() {
    let ver = null;
    try { const v = await (await fetch("version.json?t=" + Date.now(), { cache: "no-store" })).json(); ver = v.version || null; } catch (e) { ver = null; }
    const { d, text } = await download(ver);
    await store(d, text);
    activate(d);
    try { localStorage.setItem(LS_CHECKED, String(Date.now())); } catch (e) { /* egal */ }
    return d;
  }
  async function doFetchNew(st) {
    if (!navigator.onLine) { st.textContent = GH_ERR.offline; return; }
    const cfg = ghCfg();
    const before = D ? D.version : null;
    const kBefore = K.data ? K.data.version : null;
    if (cfg) {
      const pub = await publishedVersion("version.json"), kPub = await publishedVersion("konzerte-version.json");
      st.textContent = "Hole die Listen aus OneDrive …";
      let g;
      try {
        g = await ghRun(cfg, {}, (s) => { st.textContent = ghStatusText("holt die Listen aus OneDrive")(s); });
      } catch (e) { st.textContent = ghErrText(e); return; }
      if (g.neu) {  // neue Liste gebaut: warten, bis die Seite sie ausliefert
        st.textContent = "Neue Daten sind gebaut, lade sie aufs Gerät …";
        const until = Date.now() + 5 * 60000;
        for (;;) {
          const v = await publishedVersion("version.json"), k = await publishedVersion("konzerte-version.json");
          if ((v && v !== pub) || (k && k !== kPub)) break;
          if ((v && v !== before) || (k && kBefore && k !== kBefore)) break;  // war schon veroeffentlicht, aber noch nicht auf dem Geraet
          if (Date.now() > until) { st.textContent = "Die neuen Daten sind gebaut, aber noch nicht abrufbar. Bitte in ein paar Minuten auf „Auf neue Listen prüfen“ tippen."; return; }
          await sleep(ghPoll());
        }
      }
    } else {
      st.textContent = "Lade die Liste neu …";
    }
    try {
      const k = await K.checkUpdate();
      const v = await publishedVersion("version.json");
      if (k === "neu" && v && v === before) {  // nur die Konzertliste ist neu: die grosse Songliste nicht noch einmal laden
        setAvail(false);
        st.textContent = "Neue Konzertliste geladen · " + K.standTxt();
        return;
      }
      const d = await reloadPublished();
      if (D && D.version !== before) refreshIfVisible();
      setAvail(false);
      const same = d.version === before;
      st.textContent = (same ? "Die Songliste war schon aktuell und ist neu geladen" : "Neue Songliste geladen") +
        " · " + fmt(d.rows.length) + " Songs · Stand " + (d.stand || "") + (k === "neu" ? ". Neue Konzertliste geladen · " + K.standTxt() : "");
    } catch (e) {
      st.textContent = "Neu laden hat nicht geklappt. Die gespeicherte Liste bleibt aktiv.";
    }
  }
  function refreshIfVisible() { if ($("settings").hidden) refresh(true); }

  function wireSettings() {
    $("setbtn").addEventListener("click", openSettings);
    $("helpbtn").addEventListener("click", openHelp);
    $("help-close").addEventListener("click", closeHelp);
    $("khelp-close").addEventListener("click", closeHelp);
    $("khelp-more").addEventListener("click", () => showHelp("help"));
    $("set-close").addEventListener("click", closeSettings);
    document.querySelectorAll("[data-setting]").forEach((g) => g.addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      changeSetting(g.dataset.setting, b.dataset.value);
    }));
    $("set-accents").addEventListener("change", (e) => changeSetting("accents", e.target.checked));
    $("set-recent").addEventListener("change", (e) => changeSetting("recent", e.target.checked));
    $("set-recent-clear").addEventListener("click", () => {
      RECENT = []; try { localStorage.removeItem(LS_RECENT); } catch (e) { /* egal */ }
      renderRecent(); $("set-status").textContent = "";
    });
    $("set-defaults").addEventListener("click", () => {
      SET = Object.assign({}, SET_DEFAULT); saveSettings(); applySettings(); S.sort = SET.sort; syncSettings();
    });
    $("set-check").addEventListener("click", () => runBusy(doCheck));
    $("set-reload").addEventListener("click", () => runBusy(doFetchNew));
    $("gh-save").addEventListener("click", ghSave);
    $("gh-remove").addEventListener("click", () => {
      try { localStorage.removeItem(LS_GH); } catch (e) { /* egal */ }
      $("gh-token").value = ""; $("gh-status").textContent = "Verbindung entfernt."; syncGh();
    });
    $("recent").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-k]"); if (!b) return;
      S.q = RECENT[+b.dataset.k] || ""; $("q").value = S.q; refresh();
    });
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", applySettings);
  }

  function wire() {
    wireSettings();
    K.wire();
    document.querySelector(".seg-area").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (b) setArea(b.dataset.area);
    });
    $("q").addEventListener("input", onInput);
    $("q").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); remember(S.q); $("q").blur(); } });
    $("q").addEventListener("blur", () => remember(S.q));
    $("qclear").addEventListener("click", () => { S.q = ""; $("q").value = ""; refresh(); $("q").focus(); });
    document.querySelector(".seg-view").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      if (sub) { sub = null; $("subhead").hidden = true; elSub.hidden = true; }
      if (S.view !== b.dataset.view) scrollPos[S.view] = window.scrollY;
      S.view = b.dataset.view;
      if (S.view === "artists" && S.letterBy !== "artist") S.letter = -1;
      refresh();
    });
    const seg = (sel, key, attr) => document.querySelector(sel).addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      S[key] = b.dataset[attr];
      if (key === "letterBy") S.letter = -1;
      refresh();
    });
    seg(".seg-scope", "scope", "scope");
    seg(".seg-sort", "sort", "sort");
    seg(".seg-letterby", "letterBy", "letterby");
    $("letters").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      const k = +b.dataset.letter;
      S.letter = S.letter === k ? -1 : k;
      if (S.view === "artists") S.letterBy = "artist";
      refresh();
    });
    $("decades").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      const d = +b.dataset.decade, p = S.decades.indexOf(d);
      if (p === -1) S.decades.push(d); else S.decades.splice(p, 1);
      refresh();
    });
    let ydeb = 0;
    const yin = () => { S.yfrom = $("yfrom").value.trim(); S.yto = $("yto").value.trim(); clearTimeout(ydeb); ydeb = setTimeout(refresh, 300); };
    $("yfrom").addEventListener("input", yin); $("yto").addEventListener("input", yin);
    $("filterbtn").addEventListener("click", () => {
      const f = $("filters"), open = f.hidden;
      f.hidden = !open; $("filterbtn").setAttribute("aria-expanded", String(open));
      // Offener Filterbereich: Kopf scrollt mit, damit die Treffer darunter erreichbar bleiben
      $("top").classList.toggle("open", open);
      requestAnimationFrame(() => songView().update());
    });
    $("reset").addEventListener("click", () => {
      const v = S.view;
      S = Object.assign({}, DEFAULT, { decades: [], view: v, sort: SET.sort });
      $("q").value = "";
      refresh();
    });
    $("back").addEventListener("click", closeSub);
    $("d-close").addEventListener("click", closeDetail);
    $("detail").addEventListener("click", (e) => { if (e.target === $("detail")) closeDetail(); });
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      if (K.closeDetail()) return;
      if (!$("detail").hidden) closeDetail(); else if (!$("settings").hidden) closeSettings(); else if (!$("help").hidden || !$("khelp").hidden) closeHelp();
    });
    // "Mehr von diesem Interpreten": Interpreten-Seite; Zurueck fuehrt dorthin, wo man herkam (Suche bleibt erhalten)
    $("d-more").addEventListener("click", () => { const i = detailIdx; closeDetail(); openSub("artist", IDX.ai[i], sub ? sub.from : S.view); });
    $("d-albumbtn").addEventListener("click", () => { const i = detailIdx; closeDetail(); openSub("album", IDX.bi[i], sub ? sub.from : S.view); });
    let ticking = false;
    const onScroll = () => {
      if (ticking) return; ticking = true;
      requestAnimationFrame(() => { ticking = false; if (area === "songs") songView().update(); });
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") { checkUpdate(); K.checkUpdate(); } });
  }

  // ------------------------------------------------------------------ Laden und Aktualisieren
  const hasCaches = "caches" in window;
  async function readStored() {
    if (!hasCaches) return null;
    try {
      const keys = (await caches.keys()).filter((k) => k.startsWith(DATA_PREFIX));
      let meta = {};
      try { meta = JSON.parse(localStorage.getItem(LS_META) || "{}"); } catch (e) { /* egal */ }
      keys.sort((a, b) => (a === DATA_PREFIX + meta.version ? -1 : b === DATA_PREFIX + meta.version ? 1 : 0));
      for (const k of keys) {
        const c = await caches.open(k);
        const r = await c.match("data.json");
        if (!r) continue;
        try {
          const d = await r.json();
          if (validData(d)) return d;
        } catch (e) { /* kaputter Eintrag: naechsten nehmen */ }
      }
    } catch (e) { /* egal */ }
    return null;
  }
  async function store(d, text) {
    if (!hasCaches) return;
    try {
      const name = DATA_PREFIX + d.version;
      const c = await caches.open(name);
      await c.put("data.json", new Response(text, { headers: { "Content-Type": "application/json" } }));
      localStorage.setItem(LS_META, JSON.stringify({ version: d.version, stand: d.stand, zeilen: d.rows.length }));
      for (const k of await caches.keys()) if (k.startsWith(DATA_PREFIX) && k !== name) await caches.delete(k);
    } catch (e) { /* Speicher voll o. ae.: App laeuft trotzdem */ }
  }
  async function download(expectVersion) {
    const url = "data.json?v=" + encodeURIComponent(expectVersion || Date.now());
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const text = await r.text();       // erst komplett laden
    const d = JSON.parse(text);        // dann pruefen
    if (!validData(d, expectVersion)) throw new Error("ungueltig");
    return { d, text };
  }
  function activate(d) {
    D = d; N = d.rows.length;
    IDX = buildIndex(d);
    window.__buildMs = IDX.buildMs;
    setStand();
  }
  let checking = false;
  // Gibt "neu", "aktuell", "offline" oder "fehler" zurueck
  async function checkUpdate() {
    if (!navigator.onLine) { window.__updateChecked = true; return "offline"; }
    if (checking) return "fehler";
    checking = true;
    try {
      const r = await fetch("version.json?t=" + Date.now(), { cache: "no-store" });
      if (!r.ok) return "fehler";
      const v = await r.json();
      try { localStorage.setItem(LS_CHECKED, String(Date.now())); } catch (e) { /* egal */ }
      if (!v || !v.version) return "fehler";
      if (D && v.version === D.version) return "aktuell";
      const { d, text } = await download(v.version);
      await store(d, text);
      const first = !D;
      activate(d);
      if ($("settings").hidden) refresh(true);
      if (!first) toast("Neue Songliste geladen · Stand " + (d.stand || ""));
      return "neu";
    } catch (e) {
      // Offline oder Fehler: still mit den gespeicherten Daten weiterarbeiten
      return navigator.onLine ? "fehler" : "offline";
    } finally { checking = false; window.__updateChecked = true; }
  }

  async function start() {
    applySettings();
    buildStatic();
    wire();
    applyArea();
    syncControls();
    K.start();   // laedt die Konzertliste unabhaengig von der Songliste
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("sw.js").catch(() => { /* egal */ });
    }
    const t0 = performance.now();
    let d = await readStored();
    if (!d) {
      try {
        const { d: dd, text } = await download(null);
        d = dd; await store(d, text);
      } catch (e) { d = null; }
    }
    if (d) {
      activate(d);
      refresh(true);
      window.__loadMs = performance.now() - t0;
    } else {
      $("stand").textContent = "Noch keine Liste vorhanden.";
      elEmpty.hidden = false;   // im Bereich Konzerte per CSS ausgeblendet
      elEmpty.textContent = "Die Liste konnte noch nicht geladen werden. Bitte einmal mit Internet öffnen.";
    }
    window.__ready = true;
    checkUpdate();
  }
  const K = window.Konzerte({ $, fmt, esc, norm, normIdx, strictNorm, has, highlight, collator, stripThe, toast,
    get SET() { return SET; }, isActive: () => area === "konzerte" });
  // fuer Tests
  window.__ml = { norm, normIdx, normMap, highlight, get S() { return S; }, get N() { return N; }, get SET() { return SET; },
    search: () => search().res.length, checkUpdate, ghRepoGuess, K };
  start();
})();
