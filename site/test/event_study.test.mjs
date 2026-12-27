import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import EventStudy from "../event_study.js";

const { analyse } = EventStudy;
const eventMonth = "2024-12";
const month = i => new Date(Date.UTC(2024, 11 + i, 1)).toISOString().slice(0, 7);
const days = i => new Date(Date.UTC(2024, 12 + i, 0)).getUTCDate();
const row = (i, focus, comparison) => ({ month: month(i), focus, comparison });
const run = series => analyse({ series, eventMonth });
const full = fn => Array.from({ length: 24 }, (_, i) => fn(i - 17));
const close = (x, y) => assert.ok(Math.abs(x - y) < 1e-12, x + " differs from " + y);

function seasonalTables(tables) {
  return tables.flatMap(([[a, b], [c, d]], i) => [row(i + 1, a, c), row(i - 11, b, d)]);
}

test("event contrasts work as classic browser scripts and in Node", () => {
  const sandbox = {};
  vm.runInNewContext(fs.readFileSync(new URL("../event_study.js", import.meta.url), "utf8"), sandbox);
  assert.equal(globalThis.EventStudy, EventStudy);
  assert.equal(JSON.stringify(sandbox.EventStudy.analyse({ series: [], eventMonth })), JSON.stringify(run([])));
});

test("calendar days include leap days, and the event itself never affects results", () => {
  const data = full(i => row(i, days(i) * 2, days(i) * 3));
  const result = run(data);
  const changed = data.filter(({ month }) => month !== eventMonth).reverse();
  assert.deepEqual(run(changed), result);
  assert.deepEqual(run([...changed, row(0, 40000, 0)]), result);
  const { seasonal, pretrend, immediate } = result;
  assert.equal(seasonal.focus.beforeDays, 182);
  assert.equal(seasonal.focus.afterDays, 181);
  for (const contrast of [seasonal, pretrend, immediate]) {
    assert.equal(contrast.focus.rateRatio, 1);
    assert.equal(contrast.comparison.rateRatio, 1);
    assert.equal(contrast.ratio, 1);
    assert.deepEqual(contrast.leaveOneOut, [1, 1]);
    assert.ok(contrast.interval[0] < 1 && contrast.interval[1] > 1);
  }
  assert.equal(seasonal.n, 6);
  assert.deepEqual(seasonal.directions,{higher:0,lower:0,equal:6});
  assert.equal(immediate.n, 6);
  assert.equal(pretrend.n, 5);
  const used = [...seasonal.pairs, ...pretrend.pairs].flatMap(p => [p.before, p.after]);
  assert.equal(new Set(used).size, 22);
  assert.ok(pretrend.pairs.every(pair => pair.after < eventMonth));
});

test("shared time shocks cancel, leaving the planted focal increase or reduction", () => {
  for (const relativeChange of [0.5, 1, 2]) {
    const data = full(i => {
      const common = i > 0 ? 3 : 1;
      return row(i, days(i) * 2 * common * (i > 0 ? relativeChange : 1), days(i) * 5 * common);
    });
    const { seasonal, immediate, pretrend } = run(data);
    for (const contrast of [seasonal, immediate]) {
      close(contrast.comparison.rateRatio, 3);
      close(contrast.focus.rateRatio, 3 * relativeChange);
      close(contrast.ratio, relativeChange);
      assert.equal(contrast.directions[relativeChange > 1 ? "higher" : relativeChange < 1 ? "lower" : "equal"], 6);
    }
    close(pretrend.ratio, 1);
  }
});

test("matched estimate resists composition bias across months with different citywide shocks", () => {
  // Within each pair, both areas change in lockstep. Pooling months hides that fact.
  const { seasonal } = run(seasonalTables([
    [[400, 100], [40, 10]], [[10, 40], [100, 400]], [[60, 60], [60, 60]],
  ]));
  assert.ok(seasonal.pooledRatio > 5);
  close(seasonal.ratio, 1);
  assert.deepEqual(seasonal.leaveOneOut, [1, 1]);
});

test("an earlier differential shift shows in the pre-event check even with no new change", () => {
  const { seasonal, pretrend, immediate } = run(full(i => row(i, i >= -5 ? 100 : 50, 100)));
  close(seasonal.ratio, 2);
  close(pretrend.ratio, 2);
  // Offset six alone reaches before the earlier change.
  assert.ok(immediate.ratio > 1 && immediate.ratio < 1.2);
  close(immediate.leaveOneOut[0], 1);
});

test("external numerical reference for matched ratio, interval and deletion refits", () => {
  // statsmodels 0.15.0 StratifiedTable(tables, shift_zeros=False).
  // Reference values from oddsratio_pooled and oddsratio_pooled_confint().
  const data = seasonalTables([
    [[17, 15], [41, 61]], [[21, 13], [74, 81]], [[0, 9], [44, 20]],
    [[8, 15], [45, 38]], [[29, 24], [50, 45]], [[25, 18], [38, 50]],
  ]);
  const { seasonal, warnings } = run(data);
  assert.equal(seasonal.informative, 6);
  assert.equal(seasonal.sparse, false);
  close(seasonal.ratio, 1.0909361227268037);
  close(seasonal.interval[0], 0.7881508626461385);
  close(seasonal.interval[1], 1.5100429121836003);
  close(seasonal.leaveOneOut[0], 0.9609234608380725);
  close(seasonal.leaveOneOut[1], 1.2923853446197728);
  assert.ok(warnings.some(text => text.includes("reverse")));
});

test("missing data remove both halves of the affected pair without reaching further", () => {
  const data = full(i => row(i, i === -10 ? null : 22, i === 3 ? null : 40));
  data.push(row(7, 400, 40), row(-18, 300, 100));
  const { seasonal, immediate, pretrend } = run(data.filter(d => d.month !== month(4)));
  assert.equal(seasonal.n, 3);
  assert.equal(seasonal.focus.before, 66);
  assert.equal(seasonal.comparison.after, 120);
  assert.deepEqual(seasonal.omitted, [
    { before: "2024-02", after: "2025-02", missing: ["2024-02"] },
    { before: "2024-03", after: "2025-03", missing: ["2025-03"] },
    { before: "2024-04", after: "2025-04", missing: ["2025-04"] },
  ]);
  assert.equal(immediate.n, 4);
  assert.equal(pretrend.n, 5);
  assert.equal(pretrend.pairs[0].before, month(-17));
});

test("a short window gives a balanced immediate description and no invented seasonal zeroes", () => {
  const { seasonal, immediate, warnings } = run([row(-2, 88, 22), row(-1, 10, 20), row(1, 20, 20)]);
  assert.equal(seasonal.n, 0);
  assert.equal(seasonal.focus.before, null);
  assert.equal(seasonal.comparison.after, null);
  assert.equal(seasonal.focus.beforeDays, 0);
  assert.equal(seasonal.ratio, null);
  assert.equal(immediate.n, 1);
  assert.equal(immediate.focus.before, 10);
  assert.equal(immediate.ratio, 2);
  assert.equal(immediate.sparse, true);
  assert.equal(immediate.interval, null);
  assert.equal(immediate.leaveOneOut, null);
  assert.ok(warnings.length > 0);
});

test("empty margins, zeroes and sparse counts do not create pseudo-observations", () => {
  const { seasonal } = run(seasonalTables([
    [[0, 0], [20, 40]], [[40, 20], [0, 0]], [[0, 10], [10, 10]],
    [[20, 0], [10, 0]], [[0, 0], [0, 0]], [[0, 5], [0, 4]],
  ]));
  assert.equal(seasonal.n, 6);
  assert.equal(seasonal.informative, 1);
  assert.equal(seasonal.focus.after, 60);
  assert.equal(seasonal.ratio, null);
  assert.equal(seasonal.interval, null);
  const tiny = run(full(i => row(i, 1, 1))).seasonal;
  assert.equal(tiny.informative, 6);
  assert.equal(tiny.ratio, 1);
  assert.equal(tiny.interval, null);
  const disappearing = run(full(i => row(i, i > 0 ? 0 : 50, 25))).seasonal;
  assert.equal(disappearing.focus.rateRatio, 0);
  assert.equal(disappearing.ratio, null);
});

test("no deletion range if any one refit loses support", () => {
  const { seasonal } = run(seasonalTables([
    [[0, 10], [20, 30]], [[0, 10], [10, 10]], [[50, 20], [30, 50]],
  ]));
  assert.ok(seasonal.ratio > 0);
  assert.equal(seasonal.leaveOneOut, null);
});

test("reject duplicate dates, malformed months, negative or non-integer counts", () => {
  for (const invalid of ["2026-1", "2026-00", "2024-13", "2024-01-10", null]) {
    assert.throws(() => analyse({ series: [], eventMonth: invalid }), /YYYY-MM/);
    assert.throws(() => run([{ month: invalid, focus: 1, comparison: 2 }]), /YYYY-MM/);
  }
  assert.throws(() => run([row(-1, 1, 2), row(-1, null, 2)]), /Duplicate/);
  for (const invalid of [-1, NaN, Infinity, 1.4, "1", undefined, Number.MAX_SAFE_INTEGER]) {
    assert.throws(() => run([row(2, invalid, null)]), /counts/);
    assert.throws(() => run([row(2, null, invalid)]), /counts/);
  }
});
