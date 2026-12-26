/* Bereich "Konzerte" der Musikliste. Wird von app.js eingebunden: window.Konzerte(h) mit gemeinsamen Helfern h. */
"use strict";
window.Konzerte = function (h) {
  const { $, fmt, esc, norm, normIdx, strictNorm, has, highlight, collator, stripThe, toast } = h;
  const PREFIX = "musikliste-konzerte-";
  const LS_STATE = "musikliste-konzerte-zustand";

  // ------------------------------------------------------------------ Aufbereitung
  // "Hornsby,Bruce" -> "Bruce Hornsby"; "Grey,JJ & Mofro" -> "JJ Grey & Mofro"; Bandnamen bleiben
  function displayName(s) {
    const m = s.match(/^([^,]+),(\S[^,]*)$/);
    if (!m) return s;
    const p = m[2].match(/^(.+?)(\s+(?:&|und|and|feat\.?|mit)\s+.+)$/i);
    return p ? p[1] + " " + m[1] + p[2] : m[2] + " " + m[1];
  }
  const fmtDate = (iso) => (iso ? iso.slice(8) + "." + iso.slice(5, 7) + "." + iso.slice(0, 4) : "Datum unbekannt");
  const fmtPrice = (p) => (p ? p.toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " €" : "–");
  const parsePrice = (s) => { const v = parseFloat(String(s).replace(/[€\s]/g, "").replace(",", ".")); return isNaN(v) ? null : v; };

  let D = null, R = [], minDate = "", maxDate = "", places = [], artists = [];
  function valid(d, version) {
    return !!d && Array.isArray(d.rows) && d.rows.length > 0 && d.zeilen === d.rows.length && (!version || d.version === version) &&
      d.rows.every((r) => typeof r.interpret === "string" && typeof r.ort === "string" && typeof r.datum === "string");
  }
  function activate(d) {
    D = d;
    R = d.rows.map((r, i) => {
      const name = displayName(r.interpret), both = r.interpret + " " + name;
      return { i, r, name, key: stripThe(r.interpret), nA: normIdx(both), sA: strictNorm(both),
        nO: normIdx(r.ort), sO: strictNorm(r.ort), nB: normIdx(r.bemerkung || ""), sB: strictNorm(r.bemerkung || "") };
    });
    const dates = d.rows.map((r) => r.datum).filter(Boolean).sort();
    minDate = dates[0] || ""; maxDate = dates[dates.length - 1] || "";
    // Vorschlaege: Interpreten nach Nachname; Orte: Staedte mit mehreren Spielorten zuerst als Stadt, dann alle Orte
    const uniq = (list) => Array.from(new Set(list));
    artists = uniq(R.slice().sort((a, b) => collator.compare(a.key, b.key)).map((x) => x.name));
    const orte = uniq(d.rows.map((r) => r.ort)).sort(collator.compare);
    const city = (o) => o.split(",")[0].trim();
    places = uniq(orte.map(city).filter((c, k, all) => all.indexOf(c) !== k).concat(orte)).sort(collator.compare);
    $("k-stand").textContent = "Liste vom " + (d.stand || "?") + " · " + fmt(d.rows.length) + " Konzerte";
  }

  // ------------------------------------------------------------------ Zustand
  const DEFAULT = { artist: "", place: "", note: "", from: "", to: "", pfrom: "", pto: "", openair: "", thomas: "", tina: "", sort: "datum", desc: true };
  const TEXT = { artist: "k-artist", place: "k-place", note: "k-note", pfrom: "k-pfrom", pto: "k-pto" };
  let S = Object.assign({}, DEFAULT), scroll = 0;
  try { Object.assign(S, JSON.parse(sessionStorage.getItem(LS_STATE) || "{}")); } catch (e) { /* egal */ }
  const filterCount = () => (S.note.trim() ? 1 : 0) + (S.from || S.to ? 1 : 0) + (S.pfrom || S.pto ? 1 : 0) +
    ["openair", "thomas", "tina"].filter((k) => S[k]).length;
  const anything = () => Object.keys(DEFAULT).some((k) => (typeof S[k] === "string" ? S[k].trim() : S[k]) !== DEFAULT[k]);

  // ------------------------------------------------------------------ Suche
  function textTest(q, normal, strict) {
    const w = norm(q).split(" ").filter(Boolean), mode = h.SET.match;
    const sw = h.SET.accents ? [] : strictNorm(q).split(" ").filter(Boolean);
    return (x) => w.every((t) => has(x[normal], t, mode)) && sw.every((t) => has(x[strict], t, mode));
  }
  const CMP = {
    datum: (a, b) => (a.r.datum < b.r.datum ? -1 : a.r.datum > b.r.datum ? 1 : 0),
    interpret: (a, b) => collator.compare(a.key, b.key),
    ort: (a, b) => collator.compare(a.r.ort, b.r.ort),
  };
  function search() {
    const tA = textTest(S.artist, "nA", "sA"), tO = textTest(S.place, "nO", "sO"), tB = textTest(S.note, "nB", "sB");
    const p0 = parsePrice(S.pfrom), p1 = parsePrice(S.pto);
    const yn = (k, r) => !S[k] || r[k] === (S[k] === "ja");
    const res = R.filter((x) => {
      const r = x.r;
      if ((S.from || S.to) && !r.datum) return false;
      if ((S.from && r.datum < S.from) || (S.to && r.datum > S.to)) return false;
      if ((p0 !== null && r.preis < p0) || (p1 !== null && r.preis > p1)) return false;
      return yn("openair", r) && yn("thomas", r) && yn("tina", r) && tA(x) && tO(x) && tB(x);
    });
    const cmp = CMP[S.sort], dir = S.desc ? -1 : 1;
    // Konzerte ohne Datum stehen beim Sortieren nach Datum immer am Ende; bei Gleichstand: neueste zuerst
    return res.sort((a, b) => (S.sort === "datum" && !a.r.datum !== !b.r.datum ? (a.r.datum ? -1 : 1) : dir * cmp(a, b)) ||
      (S.sort === "datum" ? 0 : CMP.datum(b, a)) || a.i - b.i);
  }

  // ------------------------------------------------------------------ Liste
  const words = (q) => norm(q).split(" ").filter(Boolean);
  const tags = (r) => [r.openair ? "Open Air" : "", r.thomas ? "Thomas" : "", r.tina ? "Tina" : ""].filter(Boolean)
    .map((t) => '<span class="tag">' + t + "</span>").join("");
  function snippet(text, w) { // Fundstelle in der Bemerkung zeigen
    if (!w.length || !text) return "";
    const line = text.split("\n").find((l) => w.some((t) => normIdx(l).includes(t))) || text.split("\n")[0];
    return '<div class="sub ksnip">' + highlight(line, w) + "</div>";
  }
  function row(x, wA, wO, wB) {
    const r = x.r;
    const right = '<div class="yr kright">' + (r.datum ? fmtDate(r.datum) : "–");
    if (h.SET.density === "kompakt") {
      return '<div class="row compact" role="listitem" data-i="' + x.i + '"><div class="song">' + highlight(x.name, wA) +
        ' <span class="inl">· ' + highlight(r.ort, wO) + "</span></div>" + right + "</div></div>";
    }
    const t = tags(r);
    return '<div class="row krow" role="listitem" data-i="' + x.i + '"><div class="song">' + highlight(x.name, wA) + '</div><div class="sub">' +
      highlight(r.ort, wO) + "</div>" + (t ? '<div class="tags">' + t + "</div>" : "") + snippet(r.bemerkung, wB) +
      right + '<div class="kprice">' + fmtPrice(r.preis) + "</div></div></div>";
  }
  function sync() {
    for (const k in TEXT) if ($(TEXT[k]).value !== S[k]) $(TEXT[k]).value = S[k];
    // Datum ist mit dem fruehesten/spaetesten Konzert vorbelegt
    for (const [id, v] of [["k-from", S.from || minDate], ["k-to", S.to || maxDate]]) {
      if ($(id) !== document.activeElement && $(id).value !== v) $(id).value = v;
    }
    document.querySelectorAll("[data-kclear]").forEach((b) => { b.hidden = !S[b.dataset.kclear]; });
    document.querySelectorAll("[data-ktri]").forEach((g) => g.querySelectorAll("button").forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset.value === S[g.dataset.ktri]))));
    document.querySelectorAll("#k-sort button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.value === S.sort)));
    const date = S.sort === "datum";
    document.querySelectorAll("#k-dir button").forEach((b) => {
      const d = b.dataset.value === "ab";
      b.textContent = date ? (d ? "Neueste zuerst" : "Älteste zuerst") : (d ? "Z bis A" : "A bis Z");
      b.setAttribute("aria-pressed", String(d === S.desc));
    });
    $("k-reset").hidden = !anything();
    const n = filterCount();
    $("k-fcount").textContent = n ? "(" + n + ")" : "";
  }
  function refresh(keepScroll) {
    try { sessionStorage.setItem(LS_STATE, JSON.stringify(S)); } catch (e) { /* egal */ }
    sync();
    if (!D || !h.isActive()) return;
    const res = search(), wA = words(S.artist), wO = words(S.place), wB = words(S.note);
    $("k-list").innerHTML = res.map((x) => row(x, wA, wO, wB)).join("");
    $("k-count").textContent = res.length === R.length ? fmt(R.length) + " gesamt" : fmt(res.length) + " Treffer";
    $("k-empty").hidden = res.length > 0;
    if (!res.length) {
      const p0 = parsePrice(S.pfrom), p1 = parsePrice(S.pto);
      const swapped = (S.from && S.to && S.from > S.to) || (p0 !== null && p1 !== null && p0 > p1);
      $("k-empty").textContent = "Kein Konzert gefunden. Tipp: " + (swapped ? "„von“ ist größer als „bis“." : "weniger eingeben oder „Zurücksetzen“ antippen.");
    }
    if (!keepScroll) window.scrollTo({ top: 0, behavior: "instant" });
  }

  // ------------------------------------------------------------------ Vorschlaege unter Interpret und Ort
  function showSuggest(key) {
    const box = $(TEXT[key] + "-sugg"), w = words(S[key]), src = key === "artist" ? artists : places;
    let hits = [];
    if (w.length) {
      const all = src.filter((v) => { const n = normIdx(v); return w.every((t) => n.includes(t)); });
      const starts = (v) => normIdx(v).split(" ").some((t) => t.startsWith(w[0]));
      hits = all.filter(starts).concat(all.filter((v) => !starts(v))).slice(0, 5);
      if (hits.length === 1 && norm(hits[0]) === norm(S[key])) hits = [];
    }
    box.innerHTML = hits.map((v) => '<button type="button">' + highlight(v, w) + "</button>").join("");
    box.hidden = !hits.length;
  }
  function hideSuggest() { for (const k of ["artist", "place"]) $(TEXT[k] + "-sugg").hidden = true; }

  // ------------------------------------------------------------------ Detailkarte
  let stack = [];   // Weg durch "Am selben Abend" / "Weitere Konzerte", fuer "Zurueck"
  function linkList(title, list, label) {
    if (!list.length) return "";
    return '<div class="d-label">' + title + '</div><div class="klinks">' + list.map((x) =>
      '<button type="button" data-i="' + x.i + '">' + label(x) + "</button>").join("") + "</div>";
  }
  const sameEvening = (x) => (x.r.datum ? R.filter((y) => y !== x && y.r.datum === x.r.datum && y.r.ort === x.r.ort) : []);
  const sameArtist = (x) => R.filter((y) => y !== x && y.r.interpret === x.r.interpret).sort((a, b) => CMP.datum(b, a));
  function renderDetail() {
    const x = R[stack[stack.length - 1]], r = x.r;
    const val = (label, v) => '<div class="d-label">' + label + '</div><div class="d-val">' + v + "</div>";
    const yn = (b) => (b ? "ja" : "nein");
    $("k-d-name").textContent = x.name;
    $("k-d-body").innerHTML = val("Datum", fmtDate(r.datum)) + val("Konzertort", esc(r.ort) || "–") + val("Ticketpreis", fmtPrice(r.preis)) +
      '<div class="kfacts">' + [["Open Air", r.openair], ["mit Thomas", r.thomas], ["mit Tina", r.tina]].map(([l, b]) =>
        '<div class="' + (b ? "on" : "") + '"><span>' + l + "</span><b>" + yn(b) + "</b></div>").join("") + "</div>" +
      (r.bemerkung ? '<div class="d-label">Bemerkung</div><div class="knote">' + esc(r.bemerkung) + "</div>" : "") +
      linkList("Am selben Abend", sameEvening(x), (y) => esc(y.name)) +
      linkList("Weitere Konzerte dieses Interpreten", sameArtist(x), (y) => "<b>" + fmtDate(y.r.datum) + "</b> " + esc(y.r.ort));
    $("k-d-back").hidden = stack.length < 2;
    $("k-d-body").scrollTop = 0;
  }
  function openDetail(i) { stack = [i]; hideSuggest(); renderDetail(); $("k-detail").hidden = false; $("k-d-close").focus({ preventScroll: true }); }
  function closeDetail() { const open = !$("k-detail").hidden; $("k-detail").hidden = true; stack = []; return open; }

  // ------------------------------------------------------------------ Laden und Aktualisieren
  const hasCaches = "caches" in window;
  async function readStored() {
    if (!hasCaches) return null;
    try {
      for (const k of (await caches.keys()).filter((n) => n.startsWith(PREFIX))) {
        try {
          const r = await (await caches.open(k)).match("konzerte.json"), d = r && await r.json();
          if (valid(d)) return d;
        } catch (e) { /* kaputter Eintrag: naechsten nehmen */ }
      }
    } catch (e) { /* egal */ }
    return null;
  }
  async function store(version, text) {
    if (!hasCaches) return;
    try {
      const name = PREFIX + version;
      await (await caches.open(name)).put("konzerte.json", new Response(text, { headers: { "Content-Type": "application/json" } }));
      for (const k of await caches.keys()) if (k.startsWith(PREFIX) && k !== name) await caches.delete(k);
    } catch (e) { /* Speicher voll o. ae.: App laeuft trotzdem */ }
  }
  let running = null;
  // Gibt "neu", "aktuell", "keine" (noch nicht veroeffentlicht), "offline" oder "fehler" zurueck
  function checkUpdate() {
    if (!running) running = doCheck().finally(() => { running = null; window.__kChecked = true; });
    return running;
  }
  async function doCheck() {
    if (!navigator.onLine) return "offline";
    try {
      const rv = await fetch("konzerte-version.json?t=" + Date.now(), { cache: "no-store" });
      if (rv.status === 404) return "keine";
      if (!rv.ok) return "fehler";
      const v = await rv.json();
      if (!v || !v.version) return "fehler";
      if (D && D.version === v.version) return "aktuell";
      const rd = await fetch("konzerte.json?v=" + encodeURIComponent(v.version), { cache: "no-store" });
      if (!rd.ok) return "fehler";
      const text = await rd.text(), d = JSON.parse(text);   // erst komplett laden, dann pruefen
      if (!valid(d, v.version)) return "fehler";
      const first = !D;
      await store(d.version, text);
      closeDetail();
      activate(d);
      refresh(true);
      if (!first) toast("Neue Konzertliste geladen · Stand " + (d.stand || ""));
      return "neu";
    } catch (e) { return navigator.onLine ? "fehler" : "offline"; }
  }
  async function start() {
    const d = await readStored();
    if (d) activate(d);
    refresh(true);
    const r = await checkUpdate();
    if (!D) {
      $("k-stand").textContent = "Noch keine Konzertliste vorhanden.";
      $("k-empty").hidden = false;
      $("k-empty").textContent = r === "keine" ? "Die Konzertliste ist noch nicht veröffentlicht." :
        "Die Konzertliste konnte noch nicht geladen werden. Bitte einmal mit Internet öffnen.";
    }
  }

  // ------------------------------------------------------------------ Bedienung
  function wire() {
    let deb = 0;
    for (const k in TEXT) {
      const el = $(TEXT[k]), sugg = k === "artist" || k === "place";
      el.addEventListener("input", () => {
        S[k] = el.value;
        if (sugg) showSuggest(k);
        clearTimeout(deb); deb = setTimeout(refresh, 80);
      });
      el.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); hideSuggest(); el.blur(); } });
      if (!sugg) continue;
      el.addEventListener("focus", () => { hideSuggest(); showSuggest(k); });
      el.addEventListener("blur", () => setTimeout(() => { if (document.activeElement !== el) $(TEXT[k] + "-sugg").hidden = true; }, 200));
      const box = $(TEXT[k] + "-sugg");
      box.addEventListener("mousedown", (e) => e.preventDefault());   // Feld behaelt den Fokus, bis der Tipp verarbeitet ist
      box.addEventListener("click", (e) => {
        const b = e.target.closest("button"); if (!b) return;
        S[k] = b.textContent; el.blur(); hideSuggest(); refresh();
      });
    }
    document.querySelectorAll("[data-kclear]").forEach((b) => b.addEventListener("click", () => {
      S[b.dataset.kclear] = ""; hideSuggest(); refresh(); $(TEXT[b.dataset.kclear]).focus();
    }));
    // Leeres Feld oder die Vorbelegung bedeuten: keine Einschraenkung
    for (const [id, key, dflt] of [["k-from", "from", () => minDate], ["k-to", "to", () => maxDate]]) {
      $(id).addEventListener("change", () => { const v = $(id).value; S[key] = v === dflt() ? "" : v; refresh(); });
      $(id).addEventListener("blur", sync);
    }
    document.querySelectorAll("[data-ktri]").forEach((g) => g.addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      S[g.dataset.ktri] = b.dataset.value; refresh();
    }));
    $("k-sort").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b || b.dataset.value === S.sort) return;
      S.sort = b.dataset.value; S.desc = S.sort === "datum"; refresh();   // Datum: neueste zuerst, sonst A bis Z
    });
    $("k-dir").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      S.desc = b.dataset.value === "ab"; refresh();
    });
    $("k-reset").addEventListener("click", () => { S = Object.assign({}, DEFAULT); hideSuggest(); refresh(); });
    $("k-filterbtn").addEventListener("click", () => {
      const f = $("k-filters"); f.hidden = !f.hidden;
      $("k-filterbtn").setAttribute("aria-expanded", String(!f.hidden));
      $("top").classList.toggle("open", !f.hidden);
    });
    $("k-list").addEventListener("click", (e) => { const r = e.target.closest("[data-i]"); if (r) openDetail(+r.dataset.i); });
    $("k-d-body").addEventListener("click", (e) => { const b = e.target.closest("button[data-i]"); if (b) { stack.push(+b.dataset.i); renderDetail(); } });
    $("k-d-back").addEventListener("click", () => { stack.pop(); renderDetail(); });
    $("k-d-close").addEventListener("click", closeDetail);
    $("k-detail").addEventListener("click", (e) => { if (e.target === $("k-detail")) closeDetail(); });
  }

  return {
    wire, start, refresh, checkUpdate, closeDetail, displayName,
    enter() { refresh(true); window.scrollTo({ top: scroll, behavior: "instant" }); },
    leave() { scroll = window.scrollY; hideSuggest(); closeDetail(); },
    filtersOpen: () => !$("k-filters").hidden,
    standTxt: () => (D ? "Stand " + (D.stand || "?") + " · " + fmt(D.rows.length) + " Konzerte" : ""),
    get data() { return D; }, get S() { return S; },
  };
};
