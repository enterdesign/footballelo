(() => {
  "use strict";
  const DATA = "../data/";
  const $ = id => document.getElementById(id);
  const NAT = "var(--s-nat)", UEFA = "var(--s-uefa)", DOM = "var(--s-dom)", OTH = "var(--s-oth)";
  const GROUPS = [
    {name: "National teams", sector: NAT, items: [
      ["wc", "World Cup", "WC"], ["euro", "European Championship", "EC"], ["copa", "Copa América", "CA"], ["nl", "Nations League", "NL"]]},
    {name: "UEFA clubs", sector: UEFA, items: [
      ["uefa", "All UEFA competitions", "UEFA"], ["ucl", "Champions League", "CL"], ["el", "Europa League", "EL"], ["conf", "Conference League", "ECL"]]},
    {name: "Domestic leagues", sector: DOM, items: [
      ["pl", "Premier League", "PL"], ["spain", "La Liga", "LL"], ["italy", "Serie A", "SA"], ["bundesliga", "Bundesliga", "BL"], ["france", "Ligue 1", "L1"], ["ekstraklasa", "Ekstraklasa", "EK"]]},
    {name: "Other sports", sector: OTH, items: [["nhl", "NHL", "NHL"], ["nba", "NBA", "NBA"]]}
  ];
  const COMP = {};
  GROUPS.forEach(g => g.items.forEach(([key, name, abbr]) => COMP[key] = {key, name, abbr, sector: g.sector, group: g.name}));

  const state = {key: null, data: null, rows: [], sort: "elo", dir: -1, q: "", shown: 25, sel: null, cmp: null, hist: new Map()};
  const cache = {};
  let home = null, meta = null;

  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const fmt = n => n.toLocaleString("en-US");
  const sign = n => (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n);

  async function load(key) {
    if (cache[key]) return cache[key];
    const r = await fetch(`${DATA}${key}.json`);
    if (!r.ok) throw new Error(key);
    return (cache[key] = await r.json());
  }

  /* per-team history: [matchIndex, season, elo after, opponent idx, goals for, goals against] */
  function buildHistory(d) {
    const h = new Map();
    d.matches.forEach((m, i) => {
      const [season, , a, ga, b, gb, , , , ea, eb] = m;
      (h.get(a) || h.set(a, []).get(a)).push([i, season, ea, b, ga, gb]);
      (h.get(b) || h.set(b, []).get(b)).push([i, season, eb, a, gb, ga]);
    });
    return h;
  }

  function lastSeasonDelta(hist) {
    if (!hist || !hist.length) return 0;
    const season = hist[hist.length - 1][1];
    let before = 1600;
    for (let i = hist.length - 1; i >= 0; i--) if (hist[i][1] !== season) { before = hist[i][2]; break; }
    return hist[hist.length - 1][2] - before;
  }

  function renderRail() {
    $("rail").innerHTML = GROUPS.map(g => `<div class="grp" style="--sector:${g.sector}"><h2>${g.name}</h2>${g.items.map(([key, name, abbr]) => {
      const h = home && home[key];
      return `<a href="#${key}" data-k="${key}" style="--sector:${g.sector}"><span class="chip">${abbr}</span><span>${name}<small>${h ? `${fmt(h.nMatches)} matches` : "&nbsp;"}</small></span></a>`;
    }).join("")}</div>`).join("");
  }
  function markRail() {
    document.querySelectorAll("#rail a").forEach(a => a.dataset.k === state.key ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  }

  function crest(t) {
    const init = esc(t.name.replace(/[^A-Za-zÀ-ž ]/g, "").split(" ").filter(Boolean).slice(0, 2).map(w => w[0]).join("").toUpperCase());
    const src = t.logo || (t.iso ? `https://flagcdn.com/w80/${esc(t.iso)}.png` : "");
    return `<span class="crest${t.iso && !t.logo ? " flag" : ""}">${init}${src ? `<img alt="" loading="lazy" src="${esc(src)}" onerror="this.remove()">` : ""}</span>`;
  }

  function prepare(d) {
    state.hist = buildHistory(d);
    state.rows = d.teams.map((t, i) => ({i, t, name: t.name, elo: t.elo, matches: t.matches, delta: lastSeasonDelta(state.hist.get(i))}));
    const spread = Math.max(100, ...state.rows.map(r => Math.abs(r.elo - 1600)));
    state.spread = spread;
  }

  function sorted() {
    const q = state.q.trim().toLowerCase();
    let rows = state.rows.slice();
    // ranks always come from the ELO order, whatever the sort
    const byElo = rows.slice().sort((a, b) => b.elo - a.elo || b.matches - a.matches);
    byElo.forEach((r, k) => r.rank = k + 1);
    if (q) rows = rows.filter(r => r.name.toLowerCase().includes(q) || (r.t.aliases || []).some(a => a.toLowerCase().includes(q)));
    const k = state.sort, dir = state.dir;
    rows.sort((a, b) => k === "name" ? dir * a.name.localeCompare(b.name) : dir * (a[k] - b[k]) || a.rank - b.rank);
    return rows;
  }

  function renderRows(animate) {
    const all = sorted(), rows = all.slice(0, state.shown);
    const wrap = document.querySelector(".tablewrap");
    $("rows").innerHTML = rows.map((r, n) => {
      const t = r.t, bar = Math.min(100, Math.abs(r.elo - 1600) / state.spread * 100);
      const cls = r.i === state.sel ? "sel" : r.i === state.cmp ? "cmp" : "";
      const dcls = r.delta > 0 ? "up" : r.delta < 0 ? "down" : "flat";
      const sub = t.country || t.label || t.region || "";
      return `<tr data-i="${r.i}" class="${cls}" style="--i:${Math.min(n, 24)}" tabindex="0" aria-selected="${r.i === state.sel}">
        <td class="pos"><span class="num${r.rank <= 3 ? " p" + r.rank : ""}">${r.rank}</span></td>
        <td><div class="team">${crest(t)}<div class="tn"><b>${esc(t.name)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}</div></div></td>
        <td class="elo">${r.elo}</td>
        <td class="delta ${dcls}">${r.delta === 0 ? "–" : (r.delta > 0 ? "▲ " : "▼ ") + Math.abs(r.delta)}</td>
        <td class="dev"><div class="dv"><i class="${r.elo >= 1600 ? "a" : "b"}" style="width:${(bar / 2).toFixed(1)}%"></i></div></td>
        <td class="n">${fmt(r.matches)}</td>
        <td class="act"><button class="add" type="button" aria-pressed="${r.i === state.cmp}" aria-label="Compare ${esc(t.name)}" data-add="${r.i}">＋</button></td></tr>`;
    }).join("");
    $("empty").hidden = all.length > 0;
    const more = $("more");
    more.hidden = all.length <= state.shown;
    more.textContent = `Show ${Math.min(25, all.length - state.shown)} more of ${all.length - state.shown} remaining`;
    $("cap").textContent = `${COMP[state.key].name} ELO ranking, ${all.length} teams`;
    if (animate) { wrap.classList.remove("enter"); void wrap.offsetWidth; wrap.classList.add("enter"); }
    document.querySelectorAll("thead th[aria-sort]").forEach(th => {
      const b = th.querySelector("button"); th.setAttribute("aria-sort", b && b.dataset.s === state.sort ? (state.dir < 0 ? "descending" : "ascending") : "none");
    });
  }

  function renderHead() {
    const c = COMP[state.key], h = home[state.key] || {};
    $("title-chip").textContent = c.abbr;
    $("title-chip").style.setProperty("--sector", c.sector);
    $("title-text").textContent = c.name;
    document.title = `${c.name} ELO ranking – Football ELO`;
    const isClub = c.group.includes("clubs") || c.group.includes("leagues") || c.group.includes("sports");
    $("facts").innerHTML = `<span><b>${fmt(state.rows.length)}</b> ${isClub ? "teams" : "national teams"}</span> &nbsp;/&nbsp; <span><b>${fmt(h.nMatches || state.data.matches.length)}</b> matches</span> &nbsp;/&nbsp; <span><b>${h.nPeriods || "?"}</b> seasons, through <b>${h.last || ""}</b></span>. Δ is the change over the latest season.`;
    $("h-delta").title = "Change over the latest season";
  }

  /* ---------- history panel ---------- */
  const SVGNS = "http://www.w3.org/2000/svg";
  function chart(series) {
    const W = 356, H = 230, L = 40, R = 10, T = 14, B = 26;
    const all = series.flatMap(s => s.pts);
    if (!all.length) return "";
    const xs = all.map(p => p[0]), x0 = Math.min(...xs), x1 = Math.max(...xs);
    let lo = Math.min(1600, ...all.map(p => p[2])), hi = Math.max(1600, ...all.map(p => p[2]));
    lo = Math.floor((lo - 15) / 50) * 50; hi = Math.ceil((hi + 15) / 50) * 50;
    const X = v => L + (x1 === x0 ? 0 : (v - x0) / (x1 - x0)) * (W - L - R), Y = v => T + (hi - v) / (hi - lo) * (H - T - B);
    let g = "";
    for (let v = lo; v <= hi; v += 50) g += v === 1600 ? "" : `<line class="grid" x1="${L}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`;
    g += `<line class="base" x1="${L}" x2="${W - R}" y1="${Y(1600)}" y2="${Y(1600)}"/><text class="lbl" x="${L - 6}" y="${Y(1600) + 4}" text-anchor="end">1600</text>`;
    // season ticks from the first series
    const seen = new Set(), ticks = [];
    series[0].pts.forEach(p => { if (!seen.has(p[1])) { seen.add(p[1]); ticks.push([p[0], p[1]]); } });
    const step = Math.ceil(ticks.length / 5);
    ticks.filter((_, i) => i % step === 0).forEach(([i, s]) => g += `<text x="${X(i)}" y="${H - 6}" text-anchor="middle">${String(s).slice(0, 4)}</text>`);
    series.forEach(s => {
      const d = s.pts.map((p, k) => `${k ? "L" : "M"}${X(p[0]).toFixed(1)},${Y(p[2]).toFixed(1)}`).join("");
      g += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>`;
      const last = s.pts[s.pts.length - 1];
      g += `<circle cx="${X(last[0])}" cy="${Y(last[2])}" r="5" fill="${s.color}" stroke="#fff" stroke-width="2"/>`;
      const peak = s.pts.reduce((a, p) => p[2] > a[2] ? p : a);
      g += `<text class="lbl" x="${X(peak[0])}" y="${Y(peak[2]) - 7}" text-anchor="middle">${peak[2]}</text>`;
    });
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Rating history, ${series.map(s => `${s.name} now ${s.pts[s.pts.length - 1][2]}`).join("; ")}">${g}<g class="tip" id="tip" hidden></g><rect id="hit" x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent"/></svg>`;
  }

  function wireTip(series, svgEl) {
    const hit = svgEl.querySelector("#hit"), tip = svgEl.querySelector("#tip");
    const vb = svgEl.viewBox.baseVal;
    const all = series.flatMap(s => s.pts.map(p => ({s, p})));
    const xs = all.map(o => o.p[0]), x0 = Math.min(...xs), x1 = Math.max(...xs);
    const L = 40, R = 10, W = vb.width;
    hit.addEventListener("pointermove", e => {
      const r = svgEl.getBoundingClientRect(), vx = (e.clientX - r.left) / r.width * W;
      const idx = x0 + (vx - L) / (W - L - R) * (x1 - x0);
      const s = series[0], p = s.pts.reduce((a, q) => Math.abs(q[0] - idx) < Math.abs(a[0] - idx) ? q : a);
      const px = L + (p[0] - x0) / ((x1 - x0) || 1) * (W - L - R);
      const opp = state.data.teams[p[3]].name;
      const txt = `${p[1]} · ${p[2]} · ${p[4]}–${p[5]} ${opp.length > 18 ? opp.slice(0, 17) + "…" : opp}`;
      const w = txt.length * 6 + 16, tx = Math.min(Math.max(px - w / 2, 2), W - w - 2);
      tip.hidden = false;
      tip.innerHTML = `<line x1="${px}" x2="${px}" y1="14" y2="204" stroke="var(--ink)" stroke-width="1" stroke-dasharray="3 3"/><rect x="${tx}" y="0" width="${w}" height="22" rx="4"/><text x="${tx + 8}" y="15">${esc(txt)}</text>`;
    });
    hit.addEventListener("pointerleave", () => tip.hidden = true);
  }

  function renderPanel() {
    const body = $("panel-body"), empty = $("panel-empty");
    if (state.sel == null) { body.hidden = true; empty.hidden = false; return; }
    body.hidden = false; empty.hidden = true;
    const d = state.data, ids = [state.sel, state.cmp].filter(v => v != null);
    const colors = ["var(--cobalt)", "var(--s-nat)"];
    const series = ids.map((id, k) => ({id, name: d.teams[id].name, color: colors[k], pts: state.hist.get(id) || []})).filter(s => s.pts.length);
    $("p-names").innerHTML = ids.map((id, k) => `<div class="pn"><span class="sw" style="background:${colors[k]}"></span><div><b>${esc(d.teams[id].name)}</b><small>${esc(d.teams[id].country || d.teams[id].label || "")}</small></div></div>`).join("");
    const c = $("chart");
    c.innerHTML = series.length ? chart(series.map(s => ({...s, color: s.color.replace("var(--cobalt)", "#1432c8").replace("var(--s-nat)", "#d6203b")}))) : "<p class='hint'>No matches rated yet.</p>";
    if (series.length) wireTip(series, c.querySelector("svg"));
    const p = state.hist.get(state.sel) || [];
    if (p.length) {
      const peak = p.reduce((a, q) => q[2] > a[2] ? q : a), low = p.reduce((a, q) => q[2] < a[2] ? q : a), cur = p[p.length - 1];
      const row = state.rows.find(r => r.i === state.sel);
      $("stats").innerHTML = `<div><dt>Rating now</dt><dd>${cur[2]}<small class="${cur[2] >= 1600 ? "up" : "down"}">${sign(cur[2] - 1600)} vs 1600</small></dd></div>
        <div><dt>Peak</dt><dd>${peak[2]}<small>${peak[1]}</small></dd></div>
        <div><dt>Latest season</dt><dd class="${row.delta > 0 ? "up" : row.delta < 0 ? "down" : ""}">${row.delta ? sign(row.delta) : "–"}</dd></div>
        <div><dt>Lowest</dt><dd>${low[2]}<small>${low[1]}</small></dd></div>`;
      let prev = p.length > 8 ? p[p.length - 9][2] : 1600;
      $("games").innerHTML = p.slice(-8).reverse().map((m, k, arr) => {
        const idx = p.length - 1 - k, before = idx > 0 ? p[idx - 1][2] : 1600, dd = m[2] - before;
        const r = m[4] > m[5] ? "W" : m[4] < m[5] ? "L" : "D";
        return `<li><span class="res ${r}">${r}</span><span class="opp">${esc(d.teams[m[3]].name)}<small>${esc(m[1])}</small></span><span class="sc">${m[4]}–${m[5]}</span><span class="d ${dd > 0 ? "up" : dd < 0 ? "down" : "flat"}">${dd ? sign(dd) : "0"}</span></li>`;
      }).join("");
    }
    $("cmp-hint").hidden = state.cmp != null;
  }

  function select(i, scroll) {
    state.sel = state.sel === i && scroll === "toggle" ? null : i;
    if (state.cmp === state.sel) state.cmp = null;
    renderRows(false); renderPanel();
    if (scroll === true && matchMedia("(max-width:1180px)").matches) $("panel").scrollIntoView({behavior: "smooth", block: "start"});
  }

  async function show(key, team) {
    if (!COMP[key]) key = "ucl";
    state.key = key; markRail();
    const rail = document.querySelector(`#rail a[data-k="${key}"]`);
    if (rail) rail.scrollIntoView({block: "nearest", inline: "center"});
    document.querySelector(".tablewrap").innerHTML = `<table id="tbl"><tbody></tbody></table><p class="loading">Loading ${COMP[key].name}…</p>`;
    $("title-text").textContent = COMP[key].name; $("title-chip").textContent = COMP[key].abbr; $("title-chip").style.setProperty("--sector", COMP[key].sector);
    let d;
    try { d = await load(key); } catch (e) { document.querySelector(".tablewrap").innerHTML = `<p class="empty">Could not load this ranking. Run <code>python3 scripts/build.py</code> first.</p>`; return; }
    if (state.key !== key) return;
    state.data = d; state.q = ""; $("q").value = ""; state.shown = 25; state.sort = "elo"; state.dir = -1; state.sel = null; state.cmp = null;
    prepare(d);
    restoreTable();
    renderHead();
    const first = team ? state.rows.find(r => r.name === team) : state.rows.slice().sort((a, b) => b.elo - a.elo)[0];
    renderRows(true);
    if (first) select(first.i, false);
  }

  function restoreTable() {
    document.querySelector(".tablewrap").innerHTML = `<table id="tbl"><caption class="sr" id="cap"></caption>${TABLE_HEAD}<tbody id="rows"></tbody></table><p class="empty" id="empty" hidden>No team matches that name.</p><button class="more" id="more" type="button" hidden></button>`;
    bindTable();
  }
  let TABLE_HEAD = "";

  function bindTable() {
    $("rows").addEventListener("click", e => {
      const add = e.target.closest("[data-add]");
      if (add) { const i = +add.dataset.add; state.cmp = state.cmp === i ? null : i; if (state.cmp === state.sel) state.sel = null; renderRows(false); renderPanel(); return; }
      const tr = e.target.closest("tr[data-i]"); if (tr) select(+tr.dataset.i, true);
    });
    $("rows").addEventListener("keydown", e => {
      const tr = e.target.closest("tr[data-i]");
      if (!tr || e.target.closest("button")) return;
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(+tr.dataset.i, true); }
      if (e.key === "ArrowDown" && tr.nextElementSibling) { e.preventDefault(); tr.nextElementSibling.focus(); }
      if (e.key === "ArrowUp" && tr.previousElementSibling) { e.preventDefault(); tr.previousElementSibling.focus(); }
    });
    $("more").addEventListener("click", () => { state.shown += 25; renderRows(false); });
    document.querySelectorAll("thead button[data-s]").forEach(b => b.addEventListener("click", () => {
      const k = b.dataset.s;
      if (state.sort === k) state.dir *= -1; else { state.sort = k; state.dir = k === "name" ? 1 : -1; }
      renderRows(false);
    }));
  }

  function route() {
    const [key, team] = decodeURIComponent(location.hash.slice(1)).split("/");
    show(key || "ucl", team);
  }

  async function init() {
    TABLE_HEAD = document.querySelector("#tbl thead").outerHTML;
    try { [home, meta] = await Promise.all([load("home"), load("meta")]); } catch (e) { home = {}; meta = null; }
    if (meta && meta.synced) $("sync").textContent = "Data synced " + meta.synced.replace("T", " ").replace("+00:00", " UTC");
    renderRail();
    $("q").addEventListener("input", e => { state.q = e.target.value; state.shown = state.q ? 200 : 25; renderRows(false); });
    $("p-clear").addEventListener("click", () => { state.sel = null; state.cmp = null; renderRows(false); renderPanel(); });
    document.addEventListener("keydown", e => {
      if (e.key === "/" && !/input|textarea/i.test(document.activeElement.tagName)) { e.preventDefault(); $("q").focus(); }
      if (e.key === "Escape" && document.activeElement === $("q")) { $("q").value = ""; state.q = ""; renderRows(false); $("q").blur(); }
    });
    window.addEventListener("hashchange", route);
    bindTable();
    route();
  }
  init();
})();
