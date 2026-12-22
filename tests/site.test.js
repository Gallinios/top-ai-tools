// Run: node --test tests/
const test = require("node:test");
const assert = require("node:assert");
const L = require("../site/lib.js");

const mk = (id, stars, growth7, extra = {}) => ({ id, name: `o/r${id}`, summary: "", tags: [], category: "a",
  language: "Python", archived: false, stars, growth7, ...extra });

test("default order is most stars, ties broken by ascending ID", () => {
  const ps = [mk(3, 10, 1), mk(1, 10, 1), mk(2, 50, 1)];
  assert.deepStrictEqual(L.sort(ps, L.parseState("")).map((p) => p.id), [2, 1, 3]);
});

test("reversing keeps the ID tie-breaker and missing values last", () => {
  const ps = [mk(3, 10, 1), mk(1, 10, 1), mk(2, 50, 1), mk(4, null, 1)];
  assert.deepStrictEqual(L.sort(ps, L.parseState("?dir=asc")).map((p) => p.id), [1, 3, 2, 4]);
  assert.deepStrictEqual(L.sort(ps, L.parseState("")).map((p) => p.id), [2, 1, 3, 4]);
});

test("weekly growth: negative kept, insufficient history last and unnumbered", () => {
  const ps = [mk(1, 9, null), mk(2, 9, -5), mk(3, 9, 140), mk(4, 9, 0)];
  const s = L.parseState("?sort=growth");
  const r = L.query(ps, s, 25);
  assert.deepStrictEqual(r.sorted.map((p) => p.id), [3, 4, 2, 1]);
  assert.strictEqual(r.positions.get(1), undefined);
  assert.strictEqual(r.positions.get(2), 3);
});

test("sorting happens before pagination over the filtered set", () => {
  const ps = Array.from({ length: 60 }, (_, i) => mk(i + 1, i, null, { category: i % 2 ? "a" : "b" }));
  const r = L.query(ps, L.parseState("?cat=a&page=2"), 25);
  assert.strictEqual(r.total, 30);
  assert.strictEqual(r.pages, 2);
  assert.strictEqual(r.items.length, 5);
  assert.strictEqual(r.items[0].stars, 9);     // 26th highest odd index among 59..1
  assert.strictEqual(r.positions.get(r.items[0].id), 26);
});

test("out-of-range page clamps to the last page", () => {
  const ps = Array.from({ length: 30 }, (_, i) => mk(i + 1, i, null));
  assert.strictEqual(L.query(ps, L.parseState("?page=9"), 25).page, 2);
});

test("archived projects are hidden by default and reachable by filter", () => {
  const ps = [mk(1, 5, null), mk(2, 9, null, { archived: true })];
  assert.deepStrictEqual(L.query(ps, L.parseState(""), 25).sorted.map((p) => p.id), [1]);
  assert.deepStrictEqual(L.query(ps, L.parseState("?status=archived"), 25).sorted.map((p) => p.id), [2]);
  assert.strictEqual(L.query(ps, L.parseState("?status=all"), 25).total, 2);
});

test("search covers name, summary and tags, all words required", () => {
  const p = mk(1, 1, null, { name: "ggml-org/whisper.cpp", summary: "Transcribes audio offline", tags: ["stt"] });
  assert.ok(L.matches(p, "whisper offline"));
  assert.ok(L.matches(p, "STT"));
  assert.ok(!L.matches(p, "whisper image"));
});

test("URL state round-trips with defaults omitted", () => {
  const s = L.parseState("?cat=local-models&sort=growth&dir=asc&page=2&bogus=1");
  assert.strictEqual(L.serializeState(s), "?cat=local-models&sort=growth&dir=asc&page=2");
  assert.strictEqual(L.serializeState(L.parseState("?sort=stars&dir=desc")), "");
});

test("stale after the configured hours", () => {
  const now = Date.parse("2026-12-22T18:00:00Z");
  assert.ok(!L.isStale("2026-12-21T13:00:00Z", 30, now));
  assert.ok(L.isStale("2026-12-21T11:00:00Z", 30, now));
  assert.ok(L.isStale(null, 30, now));
});

test("finder: a plain-language task finds the right tool, explains why, and ignores archived", () => {
  const ps = [
    mk(1, 900, null, { name: "o/whisper-like", summary: "Transcribes speech from audio recordings.", use_case: "Turn a recording into text.", tags: ["speech", "audio"] }),
    mk(2, 5000, null, { name: "o/imagegen", summary: "Generates pictures from prompts.", use_case: "Make images.", tags: ["image"] }),
    mk(3, 100000, null, { name: "o/old-speech", summary: "Speech to text.", use_case: "", tags: ["speech"], archived: true }),
  ];
  const r = L.recommend(ps, "I want to transcribe a meeting recording", null, 5);
  assert.strictEqual(r[0].p.id, 1);
  assert.ok(r[0].why.includes("transcribe"));
  assert.ok(!r.some((x) => x.p.id === 3));
  assert.strictEqual(L.recommend(ps, "the and of", null, 5).length, 0);
});

test("sort by forks: most first, missing last, URL round-trips", () => {
  const ps = [mk(1, 9, 0, { forks: 5 }), mk(2, 9, 0, { forks: 90 }), mk(3, 9, 0, { forks: null }), mk(4, 9, 0, { forks: 5 })];
  const s = L.parseState("?sort=forks");
  assert.strictEqual(s.sort, "forks");
  assert.deepStrictEqual(L.sort(ps, s).map((p) => p.id), [2, 1, 4, 3]);
  assert.strictEqual(L.serializeState(s), "?sort=forks");
});
