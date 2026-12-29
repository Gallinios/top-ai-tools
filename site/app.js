/* Top AI Tools on GitHub — static single-page site. Reads one JSON file; never calls GitHub. */
(function () {
  "use strict";
  const L = window.AILib;
  const GUIDES = window.AIGuides || [];
  const $app = document.getElementById("app");
  const nf = new Intl.NumberFormat("en");
  let DATA = null, REAL = null, DEMO = null, demoMode = false;
  let byId = new Map(), catBySlug = new Map();
  let picked = [];            // project ids chosen for comparison (max 3)
  const MAX_COMPARE = 3;

  /* ---------- helpers ---------- */
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (n) => (n === null || n === undefined ? null : nf.format(n));
  const signed = (n) => (n > 0 ? "+" : n < 0 ? "−" : "±") + nf.format(Math.abs(n));
  const dateFmt = (iso, withTime) => {
    if (!iso) return "unavailable";
    const d = new Date(iso);
    const opts = withTime
      ? { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC", timeZoneName: "short" }
      : { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" };
    return d.toLocaleString("en-GB", opts);
  };
  const ago = (iso) => {
    if (!iso) return "never";
    const h = (Date.now() - Date.parse(iso)) / 3.6e6;
    if (h < 1) return "less than an hour ago";
    if (h < 48) return `${Math.round(h)} hours ago`;
    return `${Math.round(h / 24)} days ago`;
  };
  const ownerOf = (p) => p.name.split("/")[0];
  const logo = (p, cls = "") => `<img class="logo ${cls}" src="https://github.com/${encodeURIComponent(ownerOf(p))}.png?size=96" width="${cls === "xl" ? 64 : 36}" height="${cls === "xl" ? 64 : 36}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-letter="${esc(ownerOf(p).charAt(0).toUpperCase())}">`;
  document.addEventListener("error", (e) => {
    const i = e.target;
    if (i && i.tagName === "IMG" && i.classList.contains("logo")) {
      const sp = document.createElement("span");
      sp.className = i.className + " fallback"; sp.setAttribute("aria-hidden", "true"); sp.textContent = i.dataset.letter || "?";
      i.replaceWith(sp);
    }
  }, true);
  const ICONS = {
    "local-models": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M1 9h3M1 15h3M20 9h3M20 15h3"/>',
    "agents": '<rect x="5" y="8" width="14" height="11" rx="2"/><path d="M12 4v4M9 13h.01M15 13h.01M9 17h6"/><circle cx="12" cy="3" r="1"/>',
    "search-retrieval": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/>',
    "coding": '<path d="M8 7l-5 5 5 5M16 7l5 5-5 5M14 4l-4 16"/>',
    "chat": '<path d="M4 5h16v11H9l-5 4z"/>',
    "image-video": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-8 8"/>',
    "speech-audio": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    "model-dev": '<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3"/><path d="M8 15h8"/>',
  };
  const icon = (slug, size = 22) => `<svg class="cat-ico" viewBox="0 0 24 24" width="${size}" height="${size}" aria-hidden="true">${ICONS[slug] || ICONS.chat}</svg>`;
  const applyTheme = (t) => {
    document.documentElement.setAttribute("data-theme", t);
    const b = document.querySelector(".theme-btn");
    if (b) { b.setAttribute("aria-label", t === "dark" ? "Switch to light theme" : "Switch to dark theme"); b.setAttribute("aria-pressed", String(t === "dark")); }
  };
  const currentTheme = () => document.documentElement.getAttribute("data-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  const chart = (hist) => {
    if (!hist || hist.length < 2) return `<p class="muted">The chart appears once there are two days of history. Daily snapshots build it up over time.</p>`;
    const W = 560, H = 190, pl = 52, pr = 12, pt = 12, pb = 26;
    const vals = hist.map((h) => h[1]); let lo = Math.min(...vals), hi = Math.max(...vals);
    if (hi === lo) { hi += 1; lo -= 1; }
    const x = (i) => pl + (i * (W - pl - pr)) / (hist.length - 1), y = (v) => pt + (1 - (v - lo) / (hi - lo)) * (H - pt - pb);
    const pts = hist.map((h, i) => `${x(i).toFixed(1)},${y(h[1]).toFixed(1)}`).join(" ");
    const area = `${x(0)},${H - pb} ${pts} ${x(hist.length - 1)},${H - pb}`;
    const d = (iso) => new Date(iso + "T00:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
    return `<svg class="linechart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Stars from ${d(hist[0][0])} to ${d(hist[hist.length - 1][0])}: ${fmt(vals[0])} to ${fmt(vals[vals.length - 1])}">
      <line x1="${pl}" x2="${W - pr}" y1="${y(lo)}" y2="${y(lo)}" class="ax"/><line x1="${pl}" x2="${W - pr}" y1="${y(hi)}" y2="${y(hi)}" class="ax"/>
      <text x="${pl - 6}" y="${y(hi) + 4}" text-anchor="end">${fmt(hi)}</text><text x="${pl - 6}" y="${y(lo) + 4}" text-anchor="end">${fmt(lo)}</text>
      <text x="${pl}" y="${H - 6}">${d(hist[0][0])}</text><text x="${W - pr}" y="${H - 6}" text-anchor="end">${d(hist[hist.length - 1][0])}</text>
      <polygon points="${area}" class="area"/><polyline points="${pts}" class="line" pathLength="1"/>
      <circle cx="${x(hist.length - 1)}" cy="${y(vals[vals.length - 1])}" r="3.5" class="dot"/></svg>`;
  };
  const spark = (hist) => {
    if (!hist || hist.length < 2) return "";
    const v = hist.map((h) => h[1]), lo = Math.min(...v), hi = Math.max(...v), W = 72, H = 22;
    const pts = v.map((x, i) => `${(i * (W - 2) / (v.length - 1) + 1).toFixed(1)},${(H - 2 - (hi === lo ? 0.5 : (x - lo) / (hi - lo)) * (H - 4)).toFixed(1)}`).join(" ");
    return `<svg class="spark" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Stars from ${fmt(v[0])} to ${fmt(v[v.length - 1])}"><polyline points="${pts}"/></svg>`;
  };
  const catChart = () => {
    const tot = DATA.categories.map((c) => ({ c, s: DATA.projects.filter((p) => !p.archived && p.category === c.slug).reduce((a, p) => a + (p.stars || 0), 0) })).sort((a, b) => b.s - a.s);
    const max = Math.max(1, ...tot.map((t) => t.s));
    return `<ul class="hbars">${tot.map((t) => `<li><a href="#/category/${t.c.slug}">${icon(t.c.slug, 16)}<span class="hb-name">${esc(t.c.name)}</span></a><span class="hb-track" aria-hidden="true"><span style="width:${(t.s / max * 100).toFixed(1)}%"></span></span><span class="num">${fmt(t.s)}</span></li>`).join("")}</ul>`;
  };
  const getFavs = () => { try { return JSON.parse(localStorage.getItem("favs") || "[]").filter(Number.isInteger); } catch (_) { return []; } };
  const isFav = (id) => getFavs().includes(id);
  const favBtn = (p, cls = "") => `<button type="button" class="fav ${cls}" data-action="fav" data-id="${p.id}" aria-pressed="${isFav(p.id)}" aria-label="${isFav(p.id) ? "Remove" : "Save"} ${esc(p.name)} ${isFav(p.id) ? "from" : "to"} favorites" title="Favorite"><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.5-9.2C1.2 8.6 3 5 6.4 5c2 0 3.5 1.1 5.6 3.2C14.1 6.1 15.6 5 17.6 5 21 5 22.8 8.6 21.5 11.8 19.500 16.400 12 21 12 21z"/></svg></button>`;
  const updateFavCount = () => { const n = getFavs().length, el = document.getElementById("fav-count"); if (el) el.textContent = n ? ` (${n})` : ""; };
  let NEWS = null;
  const getView = () => { try { return localStorage.getItem("view") === "cards" ? "cards" : "table"; } catch (_) { return "table"; } };
  const setPref = (k, v) => { try { localStorage.setItem(k, v); } catch (_) {} };
  const projectHref = (p) => `#/project/${p.id}/${p.name}`;
  const forksTag = (p) => (p.forks === null || p.forks === undefined ? "" : `<span class="forks" title="Forks"><svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path fill="currentColor" d="M5 3.25a1.75 1.75 0 1 1-2.5 1.58v.92c0 .41.34.75.75.75h5.5a.75.75 0 0 0 .75-.75v-.92a1.75 1.75 0 1 1 1.5 0v.92A2.25 2.25 0 0 1 8.75 8.5H8.5v2.67a1.75 1.75 0 1 1-1.5 0V8.5h-.25A2.25 2.25 0 0 1 4.5 6.25v-.92A1.75 1.75 0 0 1 5 3.25z"/></svg>${fmt(p.forks)}<span class="sr-only"> forks</span></span>`);
  const starBar = (stars) => {
    if (stars === null || stars === undefined) return "";
    const max = Math.max(...DATA.projects.map((p) => p.stars || 0));
    const lo = Math.log10(1000), w = Math.max(0.02, (Math.log10(Math.max(stars, 1000)) - lo) / (Math.log10(max) - lo));
    return `<span class="bar" aria-hidden="true"><span style="width:${(w * 100).toFixed(1)}%"></span></span>`;
  };

  /* Aggregate, privacy-preserving events. No search text is ever sent. */
  function track(event) {
    const url = window.AITOOLS_ANALYTICS_URL;
    if (!url) return;
    const body = JSON.stringify({ e: event, route: location.hash.split("?")[0].split("/").slice(0, 2).join("/") || "#/" });
    try { navigator.sendBeacon ? navigator.sendBeacon(url, body) : fetch(url, { method: "POST", body, keepalive: true }); } catch (_) {}
  }
  document.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest("a[data-gh]");
    if (a) track("github_click");
  });

  /* ---------- routing ---------- */
  function parseHash() {
    const raw = location.hash.replace(/^#/, "") || "/";
    const [path, qs] = raw.split("?");
    return { parts: path.split("/").filter(Boolean), qs: qs ? "?" + qs : "" };
  }

  function go(hash, replace) {
    if (replace) { history.replaceState(null, "", hash); render(); }
    else if (location.hash === hash) render();
    else location.hash = hash;
  }

  function render() {
    if (!DATA) return;
    const { parts, qs } = parseHash();
    let view;
    try {
      if (!parts.length) view = home();
      else if (parts[0] === "tools") view = list(L.parseState(qs), null);
      else if (parts[0] === "category" && catBySlug.has(parts[1])) view = list(L.parseState(qs), parts[1]);
      else if (parts[0] === "project" && byId.has(+parts[1])) view = project(byId.get(+parts[1]));
      else if (parts[0] === "guides" && parts[1]) view = guide(GUIDES.find((g) => g.slug === parts[1]));
      else if (parts[0] === "guides") view = guideIndex();
      else if (parts[0] === "about") view = about();
      else if (parts[0] === "news") view = newsView();
      else if (parts[0] === "finder") view = finder(qs);
      else if (parts[0] === "favorites") view = favorites();
      else if (parts[0] === "compare") view = compare(parts[1]);
      else view = notFound();
    } catch (err) {
      console.error(err);
      view = { title: "Something went wrong", html: `<h1 tabindex="-1">Something went wrong</h1><p>This page could not be shown. <a href="#/">Go to the home page</a>.</p>` };
    }
    document.title = view.title === "home" ? DATA.site.title : `${view.title} | ${DATA.site.title}`;
    $app.innerHTML = banner() + view.html;
    if (view.after) view.after();
    setNav(parts[0] || "");
    updateCompareBar();
    const keepFocus = document.activeElement && document.activeElement.dataset && document.activeElement.dataset.keep;
    if (!keepFocus && !view.keepScroll) {
      window.scrollTo(0, 0);
      const h1 = $app.querySelector("h1");
      if (h1 && render.count++) h1.focus({ preventScroll: true });
    }
    track("pageview");
  }
  render.count = 0;

  function setNav(section) {
    document.querySelectorAll(".site-nav a").forEach((a) => {
      const on = a.dataset.section === section || (section === "category" && a.dataset.section === "tools");
      a.toggleAttribute("aria-current", on);
      if (on) a.setAttribute("aria-current", "page");
    });
  }

  function banner() {
    let out = "";
    if (demoMode) out += `<div class="notice demo" role="status"><strong>Simulated data.</strong> Star history for the past week is generated to demonstrate weekly growth. <button type="button" class="linklike" data-action="demo-off">Return to real data</button></div>`;
    if (L.isStale(DATA.refresh.last_successful_refresh, DATA.site.stale_after_hours)) {
      out += `<div class="notice stale" role="status"><strong>Counts may be out of date.</strong> The last successful refresh was ${esc(ago(DATA.refresh.last_successful_refresh))} (${esc(dateFmt(DATA.refresh.last_successful_refresh, true))}). Star counts on GitHub may have changed since.</div>`;
    }
    return out;
  }

  /* ---------- home ---------- */
  function home() {
    const active = DATA.projects.filter((p) => !p.archived);
    const top = L.query(DATA.projects, { ...L.DEFAULTS }, 10).items;
    const hasGrowth = active.some((p) => p.growth7 !== null && p.growth7 !== undefined);
    const growers = hasGrowth ? L.query(DATA.projects, { ...L.DEFAULTS, sort: "growth" }, 5).items.filter((p) => p.growth7 !== null) : [];
    const cats = DATA.categories.map((c) => `
      <li><a href="#/category/${c.slug}">${icon(c.slug)}<span class="cat-name">${esc(c.name)}</span><span class="cat-task">${esc(c.task)}</span><span class="cat-count">${c.count}</span></a></li>`).join("");
    const growthBlock = hasGrowth
      ? `<ol class="mini">${growers.map((p) => `<li><a href="${projectHref(p)}">${esc(p.name)}</a><span class="num up">${signed(p.growth7)}</span></li>`).join("")}</ol>
         <p class="more"><a href="#/tools?sort=growth">All projects by stars gained this week</a></p>`
      : `<p class="muted">Weekly growth appears once we have seven days of daily snapshots. Snapshots started on ${esc(dateFmt(DATA.refresh.history_started))}, so the first weekly figures are due on ${esc(dateFmt(DATA.refresh.growth_available_from))}.</p>`;
    return {
      title: "home",
      html: `
      <section class="hero hero-grid">
       <div class="hero-main">
        <h1 tabindex="-1">${esc(DATA.site.title)}</h1>
        <p class="lede">${esc(DATA.site.beta ? `${active.length} reviewed projects ranked by stars. Public beta — the list grows to 1,000 as we review more. Updated daily.` : DATA.site.subtitle)}</p>
        <form class="bigsearch" role="search" data-form="home-search">
          <label for="home-q">Find a tool for a task</label>
          <div class="bigsearch-row">
            <input id="home-q" name="q" type="search" autocomplete="off" placeholder="Describe your task, e.g. “transcribe a meeting”">
            <button type="submit">Find tools</button>
          </div>
          <p class="fine">Or <a href="#/tools">browse and filter all tools</a>.</p>
        </form>
        <dl class="facts">
          <div><dt>Projects indexed</dt><dd class="num">${nf.format(active.length)}</dd></div>
          <div><dt>Last successful refresh</dt><dd>${esc(dateFmt(DATA.refresh.last_successful_refresh, true))}</dd></div>
        </dl>
       </div>
       <aside class="hero-side" aria-label="Ideas to start with">
         <h2>Not sure where to start?</h2>
         <ul class="examples">${["Transcribe a meeting privately", "Run a model offline on my laptop", "Answer questions about my PDFs"].map((x) => `<li><a href="#/finder?q=${encodeURIComponent(x)}">${esc(x)}</a></li>`).join("")}</ul>
         <h2>${hasGrowth ? "Trending this week" : "Newest projects"}</h2>
         <ol class="mini">${(hasGrowth ? growers.slice(0, 3) : L.query(DATA.projects, { ...L.DEFAULTS, sort: "new" }, 3).items).map((p) => `<li><a href="${projectHref(p)}">${esc(p.name)}</a>${hasGrowth ? `<span class="num up">${signed(p.growth7)}</span>` : `<span class="num">★ ${fmt(p.stars)}</span>`}</li>`).join("")}</ol>
         <p class="more"><a href="#/tools?sort=${hasGrowth ? "growth" : "new"}">${hasGrowth ? "See all trending tools" : "See all new tools"}</a></p>
       </aside>
      </section>
      <section aria-labelledby="h-cats" class="block">
        <h2 id="h-cats">Browse by task</h2>
        <ul class="cats">${cats}</ul>
      </section>
      <section aria-labelledby="h-pop" class="block">
        <h2 id="h-pop">Popularity by task</h2>
        <p class="muted">Combined GitHub stars of the listed projects in each category.</p>
        ${catChart()}
      </section>
      <div class="split">
        <section aria-labelledby="h-top" class="block">
          <h2 id="h-top">Most starred</h2>
          ${table(top, { ...L.DEFAULTS }, new Map(top.map((p, i) => [p.id, i + 1])), true)}
          <p class="more"><a href="#/tools">See all ${nf.format(active.length)} projects</a></p>
        </section>
        <aside class="side">
          <section aria-labelledby="h-grow" class="block">
            <h2 id="h-grow">Fastest growing this week</h2>
            ${growthBlock}
          </section>
          <section aria-labelledby="h-news" class="block" id="home-news" hidden>
            <h2 id="h-news">Latest AI news</h2>
            <ul class="plain" id="home-news-list"></ul>
            <p class="more"><a href="#/news">More AI news</a></p>
          </section>
          <section aria-labelledby="h-guides" class="block">
            <h2 id="h-guides">Guides</h2>
            <ul class="plain">${GUIDES.map((g) => `<li><a href="#/guides/${g.slug}">${esc(g.title)}</a></li>`).join("")}</ul>
          </section>
        </aside>
      </div>`,
      after() {
        const showNews = (n) => {
          const items = ((n && n.items) || []).slice(0, 4), box = document.getElementById("home-news");
          if (!box || !items.length) return;
          document.getElementById("home-news-list").innerHTML = items.map((i) => `<li><a href="${esc(i.url)}" rel="noopener nofollow" target="_blank">${esc(i.title)}</a><span class="muted"> ${esc(i.source)}</span></li>`).join("");
          box.hidden = false;
        };
        if (NEWS) showNews(NEWS);
        else fetch("data/news.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((n) => { NEWS = n; showNews(n); });
        $app.querySelector("[data-form=home-search]").addEventListener("submit", (e) => {
          e.preventDefault();
          const q = e.target.q.value.trim();
          go("#/finder" + (q ? "?q=" + encodeURIComponent(q) : ""));
        });
      },
    };
  }

  /* ---------- list (All tools and Category) ---------- */
  function cards(items, positions, showNew, metric) {
    return `<ul class="cards">${items.map((p) => {
      const cat = catBySlug.get(p.category);
      const gv = metric === "growth1" ? p.growth1 : p.growth7;
      const g = gv === null || gv === undefined ? `<span class="na">Insufficient history</span>` : `<span class="num ${gv > 0 ? "up" : gv < 0 ? "down" : ""}">${signed(gv)} ${metric === "growth1" ? "today" : "this week"}</span>`;
      return `<li class="card">
        <div class="pn">${logo(p)}<div><a class="pname" href="${projectHref(p)}">${esc(p.name)}</a>${p.archived ? `<span class="flag">Archived</span>` : ""}
          <div class="pos">#${positions.get(p.id) ?? "–"} · ${esc(cat ? cat.name : "")}${p.language ? " · " + esc(p.language) : ""}${showNew && p.created_at ? " · Created " + esc(dateFmt(p.created_at)) : ""}</div></div></div>
        <p class="psum">${esc(p.summary)}</p>
        <div class="cfoot"><span class="cstars">${p.stars === null ? "Unavailable" : "★ " + fmt(p.stars)}</span>${forksTag(p)}${spark(p.history)}${g}</div>
        <div class="cfoot"><label class="cmp"><input type="checkbox" data-compare="${p.id}"${picked.includes(p.id) ? " checked" : ""}><span>Compare<span class="sr-only"> ${esc(p.name)}</span></span></label>
          ${favBtn(p)}<a class="gh" data-gh href="${esc(p.url)}" rel="noopener" target="_blank" aria-label="Open ${esc(p.name)} on GitHub (opens in a new tab)">GitHub</a></div>
      </li>`;
    }).join("")}</ul>`;
  }

  function table(items, state, positions, compact) {
    const growthCol = state.sort === "growth" || state.sort === "growth1";
    const gkey = state.sort === "growth1" ? "growth1" : "growth7", glabel = state.sort === "growth1" ? "24 hours" : "7 days";
    const rows = items.map((p) => {
      const pos = positions.get(p.id);
      const cat = catBySlug.get(p.category);
      const gv = p[gkey];
      const growth = gv === null || gv === undefined
        ? `<span class="na">Insufficient history</span>`
        : `<span class="num ${gv > 0 ? "up" : gv < 0 ? "down" : ""}">${signed(gv)}</span>`;
      const stars = p.stars === null || p.stars === undefined ? `<span class="na">Unavailable</span>` : `<span class="num">${fmt(p.stars)}</span>`;
      return `<tr>
        <td class="c-pos num">${pos ?? ""}</td>
        <td class="c-name">
          <div class="pn">${logo(p)}<div>
          <a class="pname" href="${projectHref(p)}">${esc(p.name)}</a>
          ${p.archived ? `<span class="flag">Archived</span>` : ""}
          <p class="psum">${esc(p.summary)}</p>
          ${compact ? "" : `<p class="pmeta">${esc(cat ? cat.name : "")}${p.language ? `<span class="sep" aria-hidden="true"></span>${esc(p.language)}` : ""}</p>`}</div></div>
        </td>
        <td class="c-stars">${stars}${starBar(p.stars)}${forksTag(p)}</td>
        ${compact ? "" : `<td class="c-growth${growthCol ? " sorted" : ""}" data-lbl="${glabel}">${growth}${growthCol ? spark(p.history) : ""}</td>`}
        ${compact ? "" : `<td class="c-cmp"><label class="cmp"><input type="checkbox" data-compare="${p.id}"${picked.includes(p.id) ? " checked" : ""}><span>Compare<span class="sr-only"> ${esc(p.name)}</span></span></label></td>`}
        <td class="c-gh">${favBtn(p)}<a class="gh" data-gh href="${esc(p.url)}" rel="noopener" target="_blank" aria-label="Open ${esc(p.name)} on GitHub (opens in a new tab)">GitHub</a></td>
      </tr>`;
    }).join("");
    return `<table class="ledger${compact ? " compact" : ""}">
      <caption class="sr-only">${compact ? "Most starred projects" : "Projects, sorted as shown in the controls"}</caption>
      <thead><tr>
        <th scope="col" class="c-pos"><span class="sr-only">Position</span>#</th>
        <th scope="col" class="c-name">Project</th>
        <th scope="col" class="c-stars"${state.sort === "stars" && !compact ? ' aria-sort="' + (state.dir === "asc" ? "ascending" : "descending") + '"' : ""}>Stars</th>
        ${compact ? "" : `<th scope="col" class="c-growth"${growthCol ? ' aria-sort="' + (state.dir === "asc" ? "ascending" : "descending") + '"' : ""}>${glabel}</th>`}
        ${compact ? "" : `<th scope="col" class="c-cmp"><span class="sr-only">Add to comparison</span></th>`}
        <th scope="col" class="c-gh"><span class="sr-only">GitHub link</span></th>
      </tr></thead>
      <tbody>${rows}</tbody></table>`;
  }

  function list(state, catSlug) {
    if (catSlug) state.cat = catSlug;
    const base = catSlug ? `#/category/${catSlug}` : "#/tools";
    const omit = catSlug ? ["cat"] : [];
    const href = (patch) => base + L.serializeState({ ...state, page: 1, ...patch }, omit);
    const res = L.query(DATA.projects, state, DATA.site.page_size);
    const cat = catSlug ? catBySlug.get(catSlug) : null;
    const scope = catSlug ? DATA.projects.filter((p) => p.category === catSlug) : DATA.projects;
    const langs = L.languages(scope);
    if (state.q && res.total === 0) track("search_no_results");

    const catOpts = DATA.categories.map((c) => `<option value="${c.slug}"${state.cat === c.slug ? " selected" : ""}>${esc(c.name)}</option>`).join("");
    const langOpts = langs.map((l) => `<option value="${esc(l.lang)}"${state.lang === l.lang ? " selected" : ""}>${esc(l.lang)} (${l.n})</option>`).join("");
    const filtered = state.q || state.lang || state.lic || state.min || (!catSlug && state.cat) || state.status !== "active";
    const sortLabel = state.sort === "growth" ? "stars gained in the last 7 days" : state.sort === "growth1" ? "stars gained in the last 24 hours" : state.sort === "new" ? "creation date" : state.sort === "forks" ? "total forks" : "total stars";
    const lics = L.licenses(scope);
    const licOpts = lics.map((l) => `<option value="${esc(l.lic)}"${state.lic === l.lic ? " selected" : ""}>${esc(l.lic)} (${l.n})</option>`).join("");
    const minOpts = [1000, 5000, 10000, 50000, 100000].map((n) => `<option value="${n}"${state.min === n ? " selected" : ""}>${nf.format(n)}+ stars</option>`).join("");
    const dirLabel = state.sort === "new" ? (state.dir === "asc" ? "oldest first" : "newest first") : state.dir === "asc" ? (state.sort.startsWith("growth") ? "smallest gain first" : "fewest first") : (state.sort.startsWith("growth") ? "largest gain first" : "most first");
    const gk = state.sort === "growth1" ? "growth1" : "growth7";
    const noGrowthYet = state.sort.startsWith("growth") && !res.sorted.some((p) => p[gk] !== null && p[gk] !== undefined);

    const head = catSlug
      ? `<p class="crumbs"><a href="#/tools">All tools</a></p>
         <h1 tabindex="-1" class="h1-ico">${icon(cat.slug, 30)}${esc(cat.name)}</h1>
         <p class="lede">For when you need to: ${esc(cat.task.toLowerCase())}.</p>
         <details class="guide-box" open><summary>How to choose</summary><p>${esc(cat.guide)}</p></details>`
      : state.sort === "growth" || state.sort === "growth1" ? `<h1 tabindex="-1">Trending AI tools</h1><p class="lede">Tools gaining the most stars. Switch between the last 24 hours and the last 7 days.</p>`
      : state.sort === "new" ? `<h1 tabindex="-1">New AI tools</h1><p class="lede">Projects most recently created on GitHub.</p>`
      : `<h1 tabindex="-1">All tools</h1><p class="lede">Every published project, listed once. ${state.status === "active" ? "Archived projects are hidden from rankings; switch the status filter to see them." : ""}</p>`;

    const empty = `<div class="empty" role="status">
        <p><strong>No projects match these filters.</strong> ${state.q ? `Nothing matched “${esc(state.q)}”${state.cat ? " in this category" : ""}.` : ""} Try fewer words, or clear the filters.</p>
        <p><a class="btn" href="${base}">Reset filters</a>${catSlug && state.q ? ` <a class="btn quiet" href="#/tools${L.serializeState({ ...L.DEFAULTS, q: state.q })}">Search all categories</a>` : ""}</p>
      </div>`;

    const pager = res.pages > 1 ? `<nav class="pager" aria-label="Pages">
        ${res.page > 1 ? `<a href="${base + L.serializeState({ ...state, page: res.page - 1 }, omit)}" rel="prev">Previous</a>` : `<span aria-hidden="true"></span>`}
        <span>Page ${res.page} of ${res.pages}</span>
        ${res.page < res.pages ? `<a href="${base + L.serializeState({ ...state, page: res.page + 1 }, omit)}" rel="next">Next</a>` : `<span aria-hidden="true"></span>`}
      </nav>` : "";

    return {
      title: catSlug ? cat.name : "All tools",
      keepScroll: false,
      html: `${head}
      <form class="controls" role="search" aria-label="Filter and sort" data-form="controls">
        <div class="ctl grow"><label for="f-q">Search names, summaries and tags</label><input id="f-q" name="q" type="search" value="${esc(state.q)}" autocomplete="off" data-keep="1"></div>
        ${catSlug ? "" : `<div class="ctl"><label for="f-cat">Category</label><select id="f-cat" name="cat"><option value="">All categories</option>${catOpts}</select></div>`}
        <div class="ctl"><label for="f-lang">Language</label><select id="f-lang" name="lang"><option value="">Any language</option>${langOpts}</select></div>
        <div class="ctl"><label for="f-lic">License</label><select id="f-lic" name="lic"><option value="">Any license</option>${licOpts}</select></div>
        <div class="ctl"><label for="f-min">Popularity</label><select id="f-min" name="min"><option value="0">Any number of stars</option>${minOpts}</select></div>
        <div class="ctl"><label for="f-status">Status</label><select id="f-status" name="status">
          <option value="active"${state.status === "active" ? " selected" : ""}>Active</option>
          <option value="archived"${state.status === "archived" ? " selected" : ""}>Archived</option>
          <option value="all"${state.status === "all" ? " selected" : ""}>All</option></select></div>
        <fieldset class="ctl sortset"><legend>Rank by</legend>
          <div class="seg">
            <a href="${href({ sort: "stars", dir: "desc" })}"${state.sort === "stars" ? ' aria-current="true"' : ""}>Most stars</a>
            <a href="${href({ sort: "growth", dir: "desc" })}"${state.sort === "growth" ? ' aria-current="true"' : ""}>This week</a>
            <a href="${href({ sort: "growth1", dir: "desc" })}"${state.sort === "growth1" ? ' aria-current="true"' : ""}>Today</a>
            <a href="${href({ sort: "new", dir: "desc" })}"${state.sort === "new" ? ' aria-current="true"' : ""}>Newest</a>
            <a href="${href({ sort: "forks", dir: "desc" })}"${state.sort === "forks" ? ' aria-current="true"' : ""}>Most forks</a>
          </div>
          <a class="dir" href="${href({ dir: state.dir === "asc" ? "desc" : "asc" })}" aria-label="Reverse order (currently ${dirLabel})">${state.dir === "asc" ? "Ascending" : "Descending"}<span aria-hidden="true">${state.dir === "asc" ? "↑" : "↓"}</span></a>
        </fieldset>
        <noscript><button type="submit">Apply</button></noscript>
      </form>
      <p class="summary" role="status" aria-live="polite">${res.total ? `Showing ${res.offset + 1}–${res.offset + res.items.length} of ${nf.format(res.total)} projects, ranked by ${sortLabel}, ${dirLabel}.` : ""}
        ${filtered && res.total ? `<a href="${base}">Reset filters</a>` : ""}</p>
      ${noGrowthYet ? `<p class="notice info">Not enough history yet, so projects are listed in ID order. ${state.sort === "growth1" ? `Daily figures start on ${esc(dateFmt(DATA.refresh.daily_available_from))}` : `Weekly figures start on ${esc(dateFmt(DATA.refresh.growth_available_from))}`}.</p>` : ""}
      ${res.total ? `<div class="viewsw" role="group" aria-label="Layout"><button type="button" data-action="view-table" aria-pressed="${getView() === "table"}">Table</button><button type="button" data-action="view-cards" aria-pressed="${getView() === "cards"}">Cards</button></div>` : ""}
      ${res.total ? (getView() === "cards" ? cards(res.items, res.positions, state.sort === "new", state.sort) : table(res.items, state, res.positions, false)) : empty}
      ${pager}`,
      after() {
        const f = $app.querySelector("[data-form=controls]");
        const apply = (replace) => {
          const s = { ...state, page: 1, q: f.q.value.trim(), lang: f.lang.value, lic: f.lic.value, min: +f.min.value, status: f.status.value };
          if (f.cat) s.cat = f.cat.value;
          go(base + L.serializeState(s, omit), replace);
        };
        let t;
        f.q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { apply(true); refocus(); }, 250); });
        f.addEventListener("submit", (e) => { e.preventDefault(); apply(false); });
        f.querySelectorAll("select").forEach((s) => s.addEventListener("change", () => apply(false)));
        function refocus() {
          const i = $app.querySelector("#f-q");
          if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length); }
        }
      },
    };
  }

  /* ---------- AI news (fetched daily by the pipeline, links to the original articles) ---------- */
  function newsView() {
    const draw = (n) => {
      const items = (n && n.items) || [];
      return items.length ? `<p class="fine">Headlines about AI that people are discussing on Hacker News, updated ${esc(dateFmt(n.generated_at, true))}. Each link opens the original article on its own site.</p>
        <ol class="news">${items.map((i) => `<li><a href="${esc(i.url)}" rel="noopener nofollow" target="_blank">${esc(i.title)}</a>
          <span class="meta">${esc(i.source)} · ${esc(dateFmt(i.date))} · ${nf.format(i.points)} points · <a href="${esc(i.discussion)}" rel="noopener nofollow" target="_blank">discussion</a></span></li>`).join("")}</ol>`
        : `<div class="empty" role="status"><p><strong>No headlines yet.</strong> The list is filled once a day by the automatic refresh, so it appears after the next completed daily cycle.</p></div>`;
    };
    return {
      title: "AI news",
      html: `<h1 tabindex="-1">AI news</h1><p class="lede">What is happening in AI, from the sources developers read.</p><div id="news-body"><p>Loading…</p></div>`,
      after() {
        const put = (n) => { const el = document.getElementById("news-body"); if (el) el.innerHTML = draw(n); };
        if (NEWS) return put(NEWS);
        fetch("data/news.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null).then((n) => { NEWS = n; put(n); });
      },
    };
  }

  /* ---------- AI Tool Finder ---------- */
  function finder(qs) {
    const q = (new URLSearchParams(qs).get("q") || "").slice(0, 300);
    const catName = (slug) => (catBySlug.get(slug) || {}).name || slug;
    const res = q ? L.recommend(DATA.projects, q, catName, 5) : [];
    const examples = ["Transcribe a meeting recording privately", "Run a language model offline on my laptop", "Answer questions about my PDF documents", "Review my code and suggest fixes", "Generate images from a text description", "Automate a workflow with an AI agent"];
    const results = res.map((r, i) => {
      const p = r.p, cat = catBySlug.get(p.category);
      return `<li class="rec">
        <div class="pn">${logo(p)}<div><a class="pname" href="${projectHref(p)}">${i + 1}. ${esc(p.name)}</a>
          <div class="pos">${esc(cat ? cat.name : "")}${p.language ? " · " + esc(p.language) : ""} · ★ ${fmt(p.stars)}${p.license && p.license !== "NOASSERTION" ? " · " + esc(p.license) : ""}</div></div></div>
        <p class="psum">${esc(p.summary)}</p>
        <p class="why">Why it fits: ${esc(p.use_case)}</p>
        <p class="fine">Matched on: ${r.why.map((w) => `<span class="chip">${esc(w)}</span>`).join(" ")}</p>
        <div class="cfoot"><label class="cmp"><input type="checkbox" data-compare="${p.id}"${picked.includes(p.id) ? " checked" : ""}><span>Compare<span class="sr-only"> ${esc(p.name)}</span></span></label>${favBtn(p)}<a class="gh" data-gh href="${esc(p.url)}" rel="noopener" target="_blank">GitHub</a></div>
      </li>`;
    }).join("");
    return {
      title: "AI Tool Finder",
      html: `<h1 tabindex="-1">AI Tool Finder</h1>
        <p class="lede">Describe what you want to do in your own words. The finder matches your words against every reviewed project and shows why each one fits.</p>
        <form class="finder-form" data-form="finder">
          <label for="finder-q">What do you want to do?</label>
          <textarea id="finder-q" name="q" rows="3" maxlength="300" placeholder="For example: transcribe a meeting recording without sending it to the cloud">${esc(q)}</textarea>
          <button type="submit" class="btn primary">Find tools</button>
        </form>
        ${q ? (res.length ? `<h2>${res.length} suggestion${res.length > 1 ? "s" : ""}</h2><ol class="recs">${results}</ol>
              <p class="fine">Suggestions come from keyword matching on summaries, use cases and tags, then a small boost for popularity. They are a starting point: compare two or three before you choose.</p>`
            : `<div class="empty" role="status"><p><strong>Nothing matched “${esc(q)}”.</strong> Try describing the task with other words, such as “speech to text” or “run a model locally”.</p><p><a class="btn" href="#/tools">Browse all tools</a></p></div>`)
          : `<h2>Try one of these</h2><ul class="examples">${examples.map((e) => `<li><a href="#/finder?q=${encodeURIComponent(e)}">${esc(e)}</a></li>`).join("")}</ul>`}`,
      after() {
        const f = $app.querySelector("[data-form=finder]");
        f.addEventListener("submit", (e) => { e.preventDefault(); const v = f.q.value.trim(); go("#/finder" + (v ? "?q=" + encodeURIComponent(v) : "")); });
        f.q.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); f.requestSubmit(); } });
      },
    };
  }

  /* ---------- favorites (stored in this browser only) ---------- */
  function favorites() {
    const items = getFavs().map((id) => byId.get(id)).filter(Boolean);
    const pos = new Map(items.slice().sort((a, b) => (b.stars || 0) - (a.stars || 0)).map((p, i) => [p.id, i + 1]));
    return {
      title: "Favorites",
      html: `<h1 tabindex="-1">Favorites</h1>
        <p class="lede">Tools you saved. They are stored only in this browser; clearing site data removes them.</p>
        ${items.length ? `<p><a class="btn quiet" href="#/compare/${items.slice(0, 3).map((p) => p.id).join(",")}">Compare the first ${Math.min(3, items.length)}</a></p>${cards(items, pos, false)}`
          : `<div class="empty"><p><strong>No favorites yet.</strong> Use the heart on any tool to save it here.</p><p><a class="btn" href="#/tools">Browse tools</a></p></div>`}`,
    };
  }

  /* ---------- project ---------- */
  function project(p) {
    const cat = catBySlug.get(p.category);
    const similar = p.similar.map((id) => byId.get(id)).filter(Boolean);
    const row = (k, v) => `<div><dt>${k}</dt><dd>${v}</dd></div>`;
    const na = `<span class="na">Unavailable</span>`;
    const growth = p.growth7 === null || p.growth7 === undefined ? `<span class="na">Insufficient history</span>` : `<span class="num">${signed(p.growth7)}</span>`;
    const lic = !p.license ? "License unknown" : p.license === "NOASSERTION" ? "Other or custom (check the repository)" : esc(p.license);
    return {
      title: p.name,
      html: `
      <p class="crumbs"><a href="#/category/${p.category}">${esc(cat.name)}</a></p>
      <article class="project">
        <header>
          <div class="title-row">${logo(p, "xl")}<h1 tabindex="-1" class="pname-xl">${esc(p.name)}</h1></div>
          ${p.archived ? `<p class="notice warn"><strong>Archived on GitHub.</strong> The owners have marked this repository read-only. It is excluded from the rankings and kept here for reference.</p>` : ""}
          ${p.unavailable ? `<p class="notice warn"><strong>Currently unavailable on GitHub.</strong> We could not reach this repository at the last check. Figures below are from the last successful check.</p>` : ""}
          <p class="lede">${esc(p.summary)}</p>
          <a class="btn primary" data-gh href="${esc(p.url)}" rel="noopener" target="_blank">Open ${esc(p.name)} on GitHub<span class="sr-only"> (opens in a new tab)</span></a>
          <button type="button" class="btn quiet" data-action="compare-add" data-id="${p.id}">${picked.includes(p.id) ? "Added to comparison" : "Add to comparison"}</button>
          ${favBtn(p, "big")}
        </header>
        <div class="project-body">
          <section class="usecase">
            <h2>Use it to</h2>
            <p>${esc(p.use_case)}</p>
            ${p.setup ? `<h2>Before you start</h2><p>${esc(p.setup)}</p>` : ""}
            ${p.fork ? `<p class="muted">This is a fork with substantial changes of its own, so it is listed separately.</p>` : ""}
            <h2>Tags</h2>
            <ul class="tags">${p.tags.map((t) => `<li><a href="#/tools${L.serializeState({ ...L.DEFAULTS, q: t })}">${esc(t)}</a></li>`).join("")}</ul>
          </section>
          <section class="metrics" aria-labelledby="h-metrics">
            <h2 id="h-metrics">On GitHub</h2>
            <dl class="kv">
              ${row("Stars", p.stars === null ? na : `<span class="num big">${fmt(p.stars)}</span>${starBar(p.stars)}`)}
              ${row("Forks", p.forks === null || p.forks === undefined ? na : `<span class="num">${fmt(p.forks)}</span>`)}
              ${row("Stars gained, last 7 days", growth)}
              ${row("Rank by stars", p.rank ? `<span class="num">${p.rank}</span> of ${DATA.projects.filter((x) => x.rank).length}` : `<span class="na">Not ranked${p.archived ? " (archived)" : ""}</span>`)}
              ${row("Primary language", p.language ? esc(p.language) : na)}
              ${row("Reported license", lic)}
              ${row("Last code push", esc(dateFmt(p.pushed_at)))}
              ${row("Last checked", esc(dateFmt(p.checked_at, true)))}
            </dl>
            <h2 class="chart-h">Stars over time</h2>
            ${chart(p.history)}
            <p class="fine">Figures come from the GitHub REST API. The license is what GitHub detects; public visibility alone does not make code open source.</p>
          </section>
        </div>
        ${similar.length ? `<section class="block" aria-labelledby="h-sim"><h2 id="h-sim">Similar tools</h2>
          <ul class="similar">${similar.map((s) => `<li><a href="${projectHref(s)}">${esc(s.name)}</a><span>${esc(s.summary)}</span></li>`).join("")}</ul></section>` : ""}
        <p class="fine">Something wrong here? <a href="${esc(DATA.site.repo_url)}/issues/new?template=correction.yml&title=${encodeURIComponent("Correction: " + p.name)}" rel="noopener" target="_blank">Suggest a correction</a>.</p>
      </article>`,
    };
  }

  /* ---------- guides ---------- */
  function guideIndex() {
    return { title: "Guides", html: `<h1 tabindex="-1">Guides</h1><p class="lede">Original comparisons that help you choose between tools for a specific task.</p>
      <ul class="similar">${GUIDES.map((g) => `<li><a href="#/guides/${g.slug}">${esc(g.title)}</a><span>Updated ${esc(dateFmt(g.updated))}</span></li>`).join("")}</ul>` };
  }

  function guide(g) {
    if (!g) return notFound();
    track("guide_view");
    const ps = g.projects.map((id) => byId.get(id)).filter(Boolean);
    return {
      title: g.title,
      html: `<p class="crumbs"><a href="#/guides">Guides</a></p>
      <article class="guide">
        <h1 tabindex="-1">${esc(g.title)}</h1>
        <p class="muted">Updated ${esc(dateFmt(g.updated))}. Each section separates what the project documents from what we have tested ourselves.</p>
        ${g.intro}
        <h2>The three projects compared</h2>
        <ul class="similar">${ps.map((p) => `<li><a href="${projectHref(p)}">${esc(p.name)}</a><span>${fmt(p.stars) ?? "Unavailable"} stars. ${esc(p.summary)}</span></li>`).join("")}</ul>
        ${g.sections.map((s) => `<h2>${esc(s.h)}</h2>${s.html}`).join("")}
        <p><a href="#/category/${g.category}">See every project in ${esc(catBySlug.get(g.category).name)}</a></p>
      </article>`,
    };
  }

  /* ---------- about ---------- */
  function about() {
    const r = DATA.refresh;
    const issue = `${esc(DATA.site.repo_url)}/issues/new/choose`;
    return {
      title: "About and corrections",
      html: `<article class="guide">
      <h1 tabindex="-1">About this directory</h1>
      <p class="lede">A reviewed list of public GitHub projects you can run or integrate to do an AI task or build an AI application.</p>
      <h2>What gets in</h2>
      <p>Applications, libraries, developer tools and infrastructure that someone can actually run. Each project is read by a person, given one primary category and a summary written for this site, and only then published. We leave out link lists, courses, paper-only repositories, model weights on their own, empty demos and duplicate forks. A fork with substantial changes of its own is reviewed separately. When we exclude a project we record why, so a later import cannot quietly add it back.</p>
      <p>Public on GitHub does not mean open source. We show the license GitHub detects, and “License unknown” when there is none.</p>
      <h2>How ranking works</h2>
      <p>The default order is total GitHub stars. The second view ranks by stars gained in the last seven days: today's count minus the count exactly seven calendar days earlier. Losses are shown as negative numbers. A project without both data points shows “Insufficient history” and is listed after all ranked projects. Ties are broken by GitHub's repository ID, oldest first, so the order is stable.</p>
      <p>Once the catalog passes 1,000 reviewed projects, the site lists the 1,000 with the most stars, with no quota per category. Membership is rebuilt daily after a complete refresh. If a refresh is incomplete, yesterday's list stays in place. Weekly growth reorders that list; it does not decide who is in it. This favours established projects. A separate “Rising projects” section may follow.</p>
      <p>Archived repositories stay listed for reference but are left out of the rankings. Repositories that become private or are deleted are removed once a second check confirms it. We do not rank by “most accessed”, because GitHub only shares traffic data with a repository's own maintainers.</p>
      <h2>How often data updates</h2>
      <p>A scheduled job refreshes projects in hourly batches through the GitHub REST API and stores one snapshot per project per day (UTC). Your visit reads our stored copy, so the site works even when GitHub is down. If data is more than ${DATA.site.stale_after_hours} hours old, a warning appears at the top of every page.</p>
      <dl class="kv narrow">
        <div><dt>Last successful refresh</dt><dd>${esc(dateFmt(r.last_successful_refresh, true))}</dd></div>
        <div><dt>Ranking rebuilt</dt><dd>${esc(dateFmt(r.last_ranking, true))}</dd></div>
        <div><dt>Lowest star count on the list</dt><dd>${r.cutoff_stars === null ? "unavailable" : nf.format(r.cutoff_stars)}</dd></div>
        <div><dt>History collected since</dt><dd>${esc(dateFmt(r.history_started))} (${r.history_days} day${r.history_days === 1 ? "" : "s"})</dd></div>
      </dl>
      <h2>Known gaps</h2>
      <ul>
        <li>${DATA.site.beta ? `This is a public beta with ${DATA.projects.filter((p) => p.rank).length} ranked projects. Many well-known tools are not reviewed yet.` : "Only reviewed projects are listed, so very new tools can take a week to appear."}</li>
        <li>Stars measure attention, not quality, safety or maintenance.</li>
        <li>GitHub Search returns at most 1,000 results per query, so discovery may miss projects in very crowded topics. We log those searches and narrow them.</li>
        <li>Setup notes repeat what each project documents. Hands-on tests are labelled separately in the guides.</li>
      </ul>
      <h2>Suggest a project or a correction</h2>
      <p>Open a GitHub issue using our <a href="${issue}" rel="noopener" target="_blank">suggestion and correction templates</a>. We review submissions weekly. Payment never affects inclusion or ranking.</p>
      <h2>Contact</h2>
      <p>${DATA.site.contact_email ? `Email <a href="mailto:${esc(DATA.site.contact_email)}">${esc(DATA.site.contact_email)}</a>, or open an issue.` : `Open an issue on the <a href="${esc(DATA.site.repo_url)}" rel="noopener" target="_blank">project repository</a>.`}</p>
      <h2>Privacy</h2>
      <p>No accounts, no cookies and no advertising. We measure visits and page speed with Cloudflare Web Analytics, which uses no cookies or local storage. A Finder search is part of the page address, so avoid typing personal details there. If we later test advertising, this section will be updated before any ad appears, and visitors in the EEA, UK and Switzerland will be asked for consent through a certified consent platform before personalised ads are shown.</p>
      <h2>Credits</h2>
      <p>${esc(DATA.site.credit)}. Project data from the GitHub REST API. Summaries are written for this site.</p>
      </article>`,
    };
  }

  function notFound() {
    return { title: "Page not found", html: `<h1 tabindex="-1">Page not found</h1><p>This address does not match a page or a published project. The project may have been removed after a correction.</p><p><a class="btn" href="#/tools">Browse all tools</a></p>` };
  }


  /* ---------- compare ---------- */
  function compare(idStr) {
    const ids = (idStr || "").split(",").map(Number).filter((n) => byId.has(n)).slice(0, MAX_COMPARE);
    const items = ids.map((id) => byId.get(id));
    const link = (list) => "#/compare/" + list.join(",");
    if (items.length < 2) {
      return { title: "Compare tools", html: `<p class="crumbs"><a href="#/tools">All tools</a></p>
        <h1 tabindex="-1">Compare tools</h1>
        <div class="empty"><p><strong>Pick two or three projects to compare.</strong> Tick “Compare” on a row in the list, or press “Add to comparison” on a project page. Then open the comparison from the bar at the bottom of the page.</p>
        <p><a class="btn" href="#/tools">Browse all tools</a></p></div>` };
    }
    const na = `<span class="na">Unavailable</span>`;
    const best = (vals, hi = true) => { const n = vals.filter((v) => typeof v === "number"); if (n.length < 2) return -1; const t = hi ? Math.max(...n) : Math.min(...n); return n.filter((v) => v === t).length === 1 ? vals.indexOf(t) : -1; };
    const row = (label, cells, bestIdx = -1) => `<tr><th scope="row">${label}</th>${cells.map((c, i) => `<td${i === bestIdx ? ' class="best"' : ""}>${c}</td>`).join("")}</tr>`;
    const stars = items.map((p) => p.stars);
    const growth = items.map((p) => (p.growth7 === null || p.growth7 === undefined ? null : p.growth7));
    const licText = (p) => (!p.license ? "License unknown" : p.license === "NOASSERTION" ? "Other or custom" : esc(p.license));
    const head = items.map((p) => `<th scope="col">${logo(p)} <a class="pname" href="${projectHref(p)}">${esc(p.name)}</a>
        <a class="rm" href="${link(ids.filter((i) => i !== p.id))}" aria-label="Remove ${esc(p.name)} from the comparison">Remove</a></th>`).join("");
    return {
      title: "Compare: " + items.map((p) => p.name).join(" vs "),
      html: `<p class="crumbs"><a href="#/tools">All tools</a></p>
        <h1 tabindex="-1">Compare tools</h1>
        <p class="lede">${items.map((p) => esc(p.name)).join(" and ")}, side by side. The highlighted cell leads on that row.</p>
        <div class="cmp-wrap"><table class="cmp-table">
          <caption class="sr-only">Comparison of ${items.map((p) => esc(p.name)).join(", ")}</caption>
          <thead><tr><td></td>${head}</tr></thead>
          <tbody>
            ${row("What it is", items.map((p) => esc(p.summary)))}
            ${row("Category", items.map((p) => esc((catBySlug.get(p.category) || {}).name || "")))}
            ${row("Stars", items.map((p) => (p.stars === null ? na : `<span class="num">${fmt(p.stars)}</span>`)), best(stars))}
            ${row("Forks", items.map((p) => (p.forks === null || p.forks === undefined ? na : `<span class="num">${fmt(p.forks)}</span>`)), best(items.map((p) => p.forks)))}
            ${row("Gained, last 7 days", items.map((p, i) => (growth[i] === null ? `<span class="na">Insufficient history</span>` : `<span class="num">${signed(growth[i])}</span>`)), best(growth))}
            ${row("Rank by stars", items.map((p) => (p.rank ? `<span class="num">${p.rank}</span>` : `<span class="na">Not ranked</span>`)), best(items.map((p) => p.rank || null), false))}
            ${row("Language", items.map((p) => (p.language ? esc(p.language) : na)))}
            ${row("License", items.map(licText))}
            ${row("Last code push", items.map((p) => esc(dateFmt(p.pushed_at))))}
            ${row("Status", items.map((p) => (p.archived ? "Archived on GitHub" : p.unavailable ? "Unavailable at last check" : "Active")))}
            ${row("Use it to", items.map((p) => esc(p.use_case)))}
            ${row("Before you start", items.map((p) => (p.setup ? esc(p.setup) : "—")))}
            ${row("Source", items.map((p) => `<a class="gh" data-gh href="${esc(p.url)}" rel="noopener" target="_blank">Open on GitHub<span class="sr-only"> (opens in a new tab)</span></a>`))}
          </tbody></table></div>
        <p class="fine">Figures come from the GitHub REST API and were last checked ${esc(ago(DATA.refresh.last_successful_refresh))}.</p>
        <p><button type="button" class="btn quiet" data-action="compare-clear">Clear selection</button></p>` };
  }

  function updateCompareBar() {
    let bar = document.getElementById("cmp-bar");
    if (!picked.length) { if (bar) bar.remove(); return; }
    if (!bar) { bar = document.createElement("div"); bar.id = "cmp-bar"; bar.className = "cmp-bar"; bar.setAttribute("role", "region"); bar.setAttribute("aria-label", "Comparison"); document.body.appendChild(bar); }
    const names = picked.map((id) => esc((byId.get(id) || {}).name || "")).join(", ");
    bar.innerHTML = `<span class="cmp-names"><strong>Compare (${picked.length}/${MAX_COMPARE}):</strong> ${names}</span>
      ${picked.length >= 2 ? `<a class="btn primary" href="#/compare/${picked.join(",")}">Open comparison</a>` : `<span class="muted">Pick one more</span>`}
      <button type="button" class="btn quiet" data-action="compare-clear">Clear</button>`;
  }

  document.addEventListener("change", (e) => {
    const c = e.target.closest && e.target.closest("input[data-compare]");
    if (!c) return;
    const id = +c.dataset.compare;
    if (c.checked) {
      if (picked.length >= MAX_COMPARE) { c.checked = false; return; }
      if (!picked.includes(id)) picked.push(id);
    } else picked = picked.filter((x) => x !== id);
    updateCompareBar();
  });

  /* ---------- boot ---------- */
  function use(data) {
    DATA = data;
    byId = new Map(DATA.projects.map((p) => [p.id, p]));
    catBySlug = new Map(DATA.categories.map((c) => [c.slug, c]));
    render();
  }

  document.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest("[data-action]");
    if (!b) return;
    if (b.dataset.action === "demo-on" && DEMO) { demoMode = true; use(DEMO); }
    if (b.dataset.action === "demo-off") { demoMode = false; use(REAL); }
    if (b.dataset.action === "theme") {
      const next = currentTheme() === "dark" ? "light" : "dark";
      applyTheme(next); setPref("theme", next);
    }
    if (b.dataset.action === "view-cards" || b.dataset.action === "view-table") {
      setPref("view", b.dataset.action === "view-cards" ? "cards" : "table"); render();
    }
    if (b.dataset.action === "fav") {
      const id = +b.dataset.id; let f = getFavs();
      f = f.includes(id) ? f.filter((x) => x !== id) : f.concat(id);
      setPref("favs", JSON.stringify(f)); updateFavCount();
      if (location.hash.startsWith("#/favorites")) render();
      else document.querySelectorAll(`[data-action=fav][data-id="${id}"]`).forEach((el) => { const on = f.includes(id); el.setAttribute("aria-pressed", String(on)); });
    }
    if (b.dataset.action === "compare-add") {
      const id = +b.dataset.id;
      if (!picked.includes(id) && picked.length < MAX_COMPARE) picked.push(id);
      b.textContent = picked.includes(id) ? "Added to comparison" : "Comparison is full (3 maximum)";
      updateCompareBar();
    }
    if (b.dataset.action === "compare-clear") {
      picked = [];
      document.querySelectorAll("input[data-compare]").forEach((i) => { i.checked = false; });
      updateCompareBar();
      if (location.hash.startsWith("#/compare")) render();
    }
  });

  /* ---------- keyboard shortcuts ---------- */
  // Matched on the physical key (e.code) so they also work with a Greek or other non-Latin layout.
  const GOTO = { KeyH: ["#/", "Home"], KeyF: ["#/finder", "Finder"], KeyT: ["#/tools", "All tools"],
    KeyR: ["#/tools?sort=growth", "Trending"], KeyN: ["#/tools?sort=new", "New"], KeyS: ["#/favorites", "Favorites"] };
  let gAt = 0;

  function shortcutHelp() {
    let d = document.getElementById("keys");
    if (!d) {
      const row = (keys, what) => `<div><dt>${keys}</dt><dd>${what}</dd></div>`;
      d = document.createElement("dialog");
      d.id = "keys"; d.className = "keys"; d.setAttribute("aria-labelledby", "keys-h");
      d.innerHTML = `<h2 id="keys-h">Keyboard shortcuts</h2><dl>${row("<kbd>/</kbd>", "Search")}${
        Object.entries(GOTO).map(([code, [, name]]) => row(`<kbd>g</kbd> <kbd>${code.slice(3).toLowerCase()}</kbd>`, "Go to " + name)).join("")
      }${row("<kbd>d</kbd>", "Light or dark theme")}${row("<kbd>?</kbd>", "Show this list")}${row("<kbd>Esc</kbd>", "Close, or leave a text field")}</dl>
        <form method="dialog"><button class="btn">Close</button></form>`;
      document.body.appendChild(d);
    }
    if (d.open) d.close(); else d.showModal();
  }

  function focusSearch() {
    const find = () => $app.querySelector("#home-q, #finder-q, #f-q");
    if (find()) return find().focus();
    go("#/tools");
    setTimeout(() => find() && find().focus(), 50);
  }

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    const t = e.target;
    if (t.closest && t.closest("input:not([type=checkbox]), textarea, select, [contenteditable=true]")) {
      if (e.key === "Escape") t.blur();
      return;
    }
    const dialog = document.querySelector("#keys[open]");
    if (e.code === "Slash" || e.key === "?") {
      e.preventDefault();
      if (e.shiftKey || e.key === "?") shortcutHelp(); else if (!dialog) focusSearch();
      return;
    }
    if (dialog) return; // the browser closes it on Esc
    if (gAt && Date.now() - gAt < 1500 && GOTO[e.code]) { e.preventDefault(); gAt = 0; go(GOTO[e.code][0]); return; }
    gAt = e.code === "KeyG" ? Date.now() : 0;
    if (e.code === "KeyD" && !e.repeat) document.querySelector(".theme-btn").click();
  });
  document.addEventListener("click", (e) => {
    if (e.target.closest && e.target.closest("[data-action=keys]")) shortcutHelp();
  });

  applyTheme(currentTheme()); updateFavCount();
  window.addEventListener("hashchange", render);

  async function load() {
    try {
      REAL = window.AITOOLS_DATA || (await (await fetch("data/catalog.json", { cache: "no-cache" })).json());
      DEMO = window.AITOOLS_DEMO_DATA || null;
      if (!DEMO) { try { DEMO = await (await fetch("data/demo.json")).json(); } catch (_) {} }
      const demoBtn = document.querySelector("[data-action=demo-on]");
      if (demoBtn && !DEMO) demoBtn.hidden = true;
      demoMode = /[?&]demo=1/.test(location.search) && !!DEMO;
      use(demoMode ? DEMO : REAL);
    } catch (err) {
      $app.innerHTML = `<h1>Directory data could not be loaded</h1><p>Reload the page. If this keeps happening, the data file is missing from the deployment.</p>`;
    }
  }
  load();
})();
