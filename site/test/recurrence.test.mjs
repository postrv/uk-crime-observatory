import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import Recurrence from "../recurrence.js";

const { review } = Recurrence;
const months = ["2025-12", "2026-01", "2026-02"];
const near = (a, b, tol = 1e-10) => assert.ok(Math.abs(a - b) < tol, a + " differs from " + b);
function reports(table, category = "burglary", dates = months) {
  return table.flatMap((row, i) => row.flatMap((n, m) => Array.from({ length: n }, () =>
    ({ month: dates[m], category, street_id: i + 1 }))));
}
const distinct = [[6, 0, 0], [0, 6, 0], [0, 0, 6], [1, 1, 1]];

test("Conditional expectations use both margins and the correct number of unordered pairs", () => {
  const incidents = reports(distinct);
  const result = review({ incidents, months });
  assert.equal(result.ok, true);
  const [same, adjacent] = result.tests;
  // Street totals 6,6,6,3 give 48 within-street pairs. Months 7,7,7
  // give 63 same-month and 98 adjacent-month pairs of the 210 total.
  assert.deepEqual([same.observed, adjacent.observed], [45, 2]);
  near(same.expected, 48 * 63 / 210);
  near(adjacent.expected, 48 * 98 / 210);
  near(same.ratio, 45 / 14.4);
  assert.equal(same.p, 1 / (result.permutations + 1));
  assert.equal(same.adjusted, 2 * same.p);
  assert.ok(same.flagged);
  assert.equal(adjacent.adjusted, 1);
  assert.ok(!adjacent.flagged);
  assert.deepEqual(result.windows, []); // each same-month excess comes from only one site
});

test("Year rollover is adjacent, omitted months do not become neighbours", () => {
  const dates = ["2025-12", "2026-01", "2026-03"];
  const incidents = reports(distinct, "shoplifting", dates);
  incidents.push({ street_id: 4, month: "2026-02", category: "shoplifting" });
  const r = review({ incidents, months: [dates[1], ...dates].reverse() });
  assert.equal(r.used, 21);
  assert.equal(r.excluded, 1);
  assert.equal(r.tests[1].observed, 1);
  near(r.tests[1].expected, 48 * 49 / 210);
  const sparse = ["2026-02", "2026-04", "2026-06"];
  const [same, adjacent] = review({ incidents: reports(distinct, "burglary", sparse), months: sparse }).tests;
  assert.equal(same.adjusted, 2 * same.p);
  assert.deepEqual(adjacent, { key: "adjacent", observed: 0, expected: 0,
    ratio: null, p: null, adjusted: null, flagged: false, leaveOneOut: null });
});

test("Mixed categories pool within-category evidence without pairing across categories", () => {
  const a = reports(distinct);
  const b = reports([[0, 2, 5], [3, 4, 1], [6, 0, 0]], "robbery");
  const ra = review({ incidents: a, months });
  const rb = review({ incidents: b, months });
  const both = review({ incidents: [...a, ...b], months });
  for (const i of [0, 1]) {
    assert.equal(both.tests[i].observed, ra.tests[i].observed + rb.tests[i].observed);
    near(both.tests[i].expected, ra.tests[i].expected + rb.tests[i].expected);
  }
  assert.deepEqual(both, review({ incidents: [...b, ...a].reverse(), months: [...months].reverse() }));
});

test("Invalid sites, unknown categories, duplicate keys and conflicting records are excluded", () => {
  const clean = reports(distinct).map((row, i) => ({ ...row, id: i + 1 }));
  const incidents = [
    ...clean, { ...clean[0] }, null, { ...clean[0], id: 80, category: "unknown" },
    ...[0, -1, "undefined", " ", 2.7, null].map(street_id => ({ street_id, category: "burglary",
      month: months[0], lat: 51, lng: 0, street_name: "On or near the same name" })),
    ...[1, 2].map(street_id => ({ ...clean[0], street_id, persistent_id: "disputed" })),
  ];
  const result = review({ incidents, months });
  assert.equal(result.used, clean.length);
  assert.equal(result.excluded, incidents.length - clean.length);
  assert.deepEqual(result.tests, review({ incidents: clean, months }).tests);
  assert.deepEqual(result, review({ incidents: incidents.reverse(), months }));
});

test("Window output pools three locations, suppresses small contributor counts and exposes no identifiers", () => {
  const table = Array.from({ length: 3 }, () => [4, 4, 0]);
  table.push([0, 0, 6], [0, 0, 6]);
  const incidents = reports(table).map(({ street_id, ...row }, i) => ({
    ...row, location: { street: { id: String(982000 + street_id), name: "Private field" } },
    persistent_id: "hidden-" + i, lat: 51.9133, lng: 0.2 }));
  const r = review({ incidents, months });
  const window = r.windows.find(x => x.from !== x.to);
  assert.deepEqual(Object.keys(window).sort(), ["category", "expected", "from", "pairs", "reports", "sites", "to"]);
  assert.equal(window.pairs, 48);
  assert.equal(window.sites, 3);
  assert.equal(window.reports, 24);
  near(window.expected, 114 * 144 / 630);
  assert.doesNotMatch(JSON.stringify(r), /982001|Private field|hidden-|51\.9133|street_id/);
  const fewRight = [[7, 1, 0], [7, 1, 0], [7, 1, 0], [0, 0, 6], [0, 0, 6]];
  const thin = review({ incidents: reports(fewRight), months });
  assert.ok(thin.ok);
  assert.ok(thin.windows.every(w => w.from === w.to));
});

test("Single-pair Monte Carlo tail agrees with a known exact randomisation probability", () => {
  // Only the first two reports share a street. Under exchangeability their
  // probability of being in the same month is (45 + 10 + 10) / 190.
  const incidents = Array.from({ length: 20 }, (_, i) => ({
    street_id: Math.max(1, i), month: months[i < 10 ? 0 : i < 15 ? 1 : 2], category: "shoplifting" }));
  const [same] = review({ incidents, months }).tests;
  near(same.expected, 65 / 190);
  near(same.p, 65 / 190, 0.05);
  assert.equal(same.observed, 1);
});

test("Sparse, invalid, uninformative and oversized inputs do not yield review leads", () => {
  const sample = reports(distinct);
  for (const input of [
    { incidents: sample, months: ["2025-13"] },
    { incidents: sample.slice(0, 19), months },
    { incidents: sample.map((row, i) => ({ ...row, street_id: i + 1 })), months },
    { incidents: sample.map(row => ({ ...row, category: ["burglary", "robbery", "drugs"][months.indexOf(row.month)] })), months },
    { incidents: Array(15001).fill(sample[0]), months },
    { incidents: {}, months }, {},
  ]) {
    const r = review(input);
    assert.equal(r.ok, false);
    assert.ok(r.reason);
    assert.deepEqual(r.tests, []);
    assert.deepEqual(r.windows, []);
  }
});

test("Published Birmingham snapshot is reproducible in the classic browser and Node", () => {
  const browser = {};
  vm.runInNewContext(fs.readFileSync(new URL("../recurrence.js", import.meta.url), "utf8"), browser);
  const { fixtures } = JSON.parse(fs.readFileSync(new URL("../data/showcase_fixtures_bundle.json", import.meta.url)));
  const fx = fixtures.find(x => x.fixture_id === "birmingham_digbeth_vehicle_crime");
  const { months, rows, streets } = fx.packed;
  const incidents = rows.map(([id, m, lat, lng, site]) => ({
    id, month: months[m], lat, lng, category: fx.police_uk_category, location: { street: { id: streets[site][0] } },
  }));
  const result = review({ incidents, months });
  const replay = browser.Recurrence.review({ incidents: incidents.reverse(), months });
  assert.deepEqual(JSON.parse(JSON.stringify(replay)), result);
  assert.deepEqual(result.tests.map(t => t.observed), [431, 473]);
  near(result.tests[0].expected, 262.2342266766745);
  near(result.tests[1].expected, 423.15497372952444);
  assert.equal(result.windows[0].from, "2026-10");
  assert.equal(result.windows[0].sites, 23);
});

test("Omit-one-point range matches complete refits, including points shared across categories", () => {
  const incidents = [
    ...reports([[3, 2, 4], [1, 0, 4], [3, 4, 4], [0, 0, 1], [2, 0, 0]]),
    ...reports([[1, 2, 1], [0, 0, 1], [0, 0, 0], [1, 1, 0], [2, 3, 1], [0, 1, 0]], "robbery"),
  ];
  const { tests } = review({ incidents, months });
  const refits = [1, 2, 3, 4, 5, 6].map(id =>
    review({ incidents: incidents.filter(r => r.street_id !== id), months }));
  for (const i of [0, 1]) {
    const ratios = refits.map(r => r.tests[i].ratio);
    near(tests[i].leaveOneOut[0], Math.min(...ratios));
    near(tests[i].leaveOneOut[1], Math.max(...ratios));
  }
  const sparse = review({ incidents: reports(distinct), months });
  assert.ok(sparse.tests.every(r => r.leaveOneOut === null));
});
