/* Pure data logic: URL state, filtering, sorting, pagination.
   No DOM access, so it is unit-tested with `node --test`. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.AILib = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const SORTS = ["stars", "growth", "growth1", "new", "forks"];
  const STATUSES = ["active", "archived", "all"];
  const DEFAULTS = { q: "", cat: "", lang: "", lic: "", min: 0, status: "active", sort: "stars", dir: "desc", page: 1 };

  function parseState(search) {
    const p = new URLSearchParams(search || "");
    const s = { ...DEFAULTS };
    if (p.get("q")) s.q = p.get("q").slice(0, 100);
    if (p.get("cat")) s.cat = p.get("cat");
    if (p.get("lang")) s.lang = p.get("lang");
    if (p.get("lic")) s.lic = p.get("lic");
    const mn = parseInt(p.get("min"), 10);
    if (mn > 0) s.min = mn;
    if (STATUSES.includes(p.get("status"))) s.status = p.get("status");
    if (SORTS.includes(p.get("sort"))) s.sort = p.get("sort");
    if (p.get("dir") === "asc") s.dir = "asc";
    const page = parseInt(p.get("page"), 10);
    if (page > 1) s.page = page;
    return s;
  }

  /* Only non-default values go into the URL, in a fixed order, so equal states share one URL. */
  function serializeState(s, omit) {
    const p = new URLSearchParams();
    for (const k of ["q", "cat", "lang", "lic", "min", "status", "sort", "dir", "page"]) {
      if (omit && omit.includes(k)) continue;
      if (s[k] !== undefined && s[k] !== DEFAULTS[k] && s[k] !== "") p.set(k, s[k]);
    }
    const str = p.toString();
    return str ? "?" + str : "";
  }

  function norm(t) {
    return (t || "").toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
  }

  /* Search name, summary and tags. Every word must match somewhere. */
  function matches(p, q) {
    const words = norm(q).split(/\s+/).filter(Boolean);
    if (!words.length) return true;
    const hay = norm([p.name, p.name.replace(/[-_/.]/g, " "), p.summary, (p.tags || []).join(" ")].join(" "));
    return words.every((w) => hay.includes(w));
  }

  function filter(projects, s) {
    return projects.filter((p) => {
      if (s.status === "active" && p.archived) return false;
      if (s.status === "archived" && !p.archived) return false;
      if (s.cat && p.category !== s.cat) return false;
      if (s.lang && (p.language || "") !== s.lang) return false;
      if (s.lic && (p.license || "") !== s.lic) return false;
      if (s.min && (p.stars || 0) < s.min) return false;
      return matches(p, s.q);
    });
  }

  /* Sort the whole filtered set before paginating.
     Missing values (unavailable stars, insufficient history) always go last, whatever the direction.
     Ascending GitHub ID is the tie-breaker in both directions, so order is stable. */
  const keyOf = (s) => (s.sort === "growth" ? "growth7" : s.sort === "growth1" ? "growth1" : s.sort === "new" ? "created_at" : s.sort === "forks" ? "forks" : "stars");
  function sort(list, s) {
    const key = keyOf(s);
    const sign = s.dir === "asc" ? 1 : -1;
    return list.slice().sort((a, b) => {
      const av = a[key], bv = b[key];
      const am = av === null || av === undefined, bm = bv === null || bv === undefined;
      if (am !== bm) return am ? 1 : -1;
      if (!am && av !== bv) return sign * (typeof av === "string" ? (av < bv ? -1 : 1) : av - bv);
      return a.id - b.id;
    });
  }

  function paginate(list, page, size) {
    const pages = Math.max(1, Math.ceil(list.length / size));
    const current = Math.min(Math.max(1, page), pages);
    return { items: list.slice((current - 1) * size, current * size), page: current, pages, total: list.length,
             offset: (current - 1) * size };
  }

  /* Position numbers for the current ordering. Projects without the sorted value get none. */
  function positions(sorted, s) {
    const key = keyOf(s);
    const out = new Map();
    let n = 0;
    for (const p of sorted) {
      if (p[key] === null || p[key] === undefined) continue;
      out.set(p.id, ++n);
    }
    return out;
  }

  function query(projects, s, size) {
    const sorted = sort(filter(projects, s), s);
    return { ...paginate(sorted, s.page, size), positions: positions(sorted, s), sorted };
  }

  function languages(projects) {
    const counts = {};
    for (const p of projects) if (p.language) counts[p.language] = (counts[p.language] || 0) + 1;
    return Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([l, n]) => ({ lang: l, n }));
  }

  function licenses(projects) {
    const counts = {};
    for (const p of projects) if (p.license && p.license !== "NOASSERTION") counts[p.license] = (counts[p.license] || 0) + 1;
    return Object.entries(counts).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([l, n]) => ({ lic: l, n }));
  }

  /* AI Tool Finder: plain-language task -> ranked suggestions. No server, no model: weighted keyword
     matching with a small synonym table, so every result can say which words matched. */
  const STOP = new Set("description describe based a an the and or but to of for in on at by with from into my me i we you it is are be can could would should want need like how do does what which that this some any use using make get have has your our their about up out as so if when then than also very just".split(" "));
  const SYN = {
    transcribe: ["speech", "audio", "voice", "whisper", "recording"], transcription: ["speech", "audio", "voice"], speech: ["audio", "voice", "transcribe"],
    voice: ["speech", "audio"], podcast: ["audio", "speech"], meeting: ["speech", "audio"], subtitle: ["speech", "audio", "video"],
    picture: ["image"], photo: ["image"], draw: ["image", "diffusion"], art: ["image", "diffusion"], generate: ["generation"],
    chatbot: ["chat", "assistant"], assistant: ["chat", "agent"], talk: ["chat"],
    offline: ["local"], private: ["local"], privacy: ["local"], laptop: ["local"], computer: ["local"], run: ["local", "inference"],
    llama: ["local", "model"], gpu: ["inference", "local"],
    code: ["coding", "developer"], program: ["coding"], programming: ["coding"], developer: ["coding"], bug: ["coding", "review"], review: ["coding"],
    automate: ["agent", "workflow", "automation"], automation: ["agent", "workflow"], workflow: ["agent", "automation"], bot: ["agent"],
    document: ["retrieval", "search", "rag"], pdf: ["retrieval", "rag", "document"], knowledge: ["retrieval", "rag", "search"], question: ["retrieval", "search"],
    database: ["vector", "retrieval"], vector: ["retrieval", "embedding"], embedding: ["vector", "retrieval"],
    train: ["finetune", "training", "model"], finetune: ["training", "model"], evaluate: ["evaluation", "benchmark"], benchmark: ["evaluation"],
    video: ["image", "generation"], translate: ["speech", "model"],
  };
  const stem = (w) => w.replace(/(ing|ed|es|s)$/, (m, x, i) => (i >= 3 ? "" : m));
  function terms(text) {
    const out = [];
    for (const raw of norm(text).split(/[^a-z0-9+#]+/)) {
      if (!raw || raw.length < 2 || STOP.has(raw)) continue;
      out.push({ w: stem(raw), shown: raw, weight: 1 });
      for (const syn of SYN[raw] || SYN[stem(raw)] || []) out.push({ w: stem(syn), shown: raw, weight: 0.5 });
    }
    return out;
  }
  function recommend(projects, text, catByName, n) {
    const ts = terms(text);
    if (!ts.length) return [];
    const maxStars = Math.max(1, ...projects.map((p) => p.stars || 0));
    const out = [];
    for (const p of projects) {
      if (p.archived || p.unavailable) continue;
      const fields = [
        [3, norm([p.name.replace(/[-_/.]/g, " ")].join(" "))], [3, norm((p.tags || []).join(" "))],
        [2, norm(p.summary)], [2, norm(p.use_case)], [1.5, norm((catByName && catByName(p.category)) || p.category)], [0.5, norm(p.setup)],
      ];
      let score = 0; const hit = new Set();
      for (const t of ts) {
        let best = 0;
        for (const [wt, hay] of fields) if (hay.includes(t.w)) best = Math.max(best, wt);
        if (best) { score += best * t.weight; hit.add(t.shown); }
      }
      if (!score) continue;
      score *= 1 + 0.25 * (Math.log10(Math.max(p.stars || 1, 1)) / Math.log10(maxStars));
      out.push({ p, score, why: [...hit] });
    }
    return out.sort((a, b) => b.score - a.score || a.p.id - b.p.id).slice(0, n || 5);
  }

  function isStale(lastRefreshIso, hours, now) {
    if (!lastRefreshIso) return true;
    return (now || Date.now()) - Date.parse(lastRefreshIso) > hours * 3600 * 1000;
  }

  return { DEFAULTS, parseState, serializeState, matches, filter, sort, paginate, positions, query, languages, licenses, recommend, isStale };
});
