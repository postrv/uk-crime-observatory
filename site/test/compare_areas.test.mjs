import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import cli from "../../stats/compare_areas.cjs";
import PatternReview from "../pattern_review.js";

const { compare, render } = cli;
const month = "2024-12";
function sample(before, after, { gap, marked = false, earlier = before } = {}) {
  const series = [];
  for (let i = -17; i <= 6; i++) {
    const m = new Date(Date.UTC(2024, 11 + i, 1)).toISOString().slice(0, 7);
    const total = i > 0 ? after : i >= -5 ? before : earlier;
    const inner = Math.floor(total / 3);
    series.push({ month: m, focus: i === gap ? null : inner, comparison: total - inner });
  }
  return PatternReview.csv({ series, study: marked ? { eventMonth: month } : null });
}
const study = sample(100, 200, { marked: true });
const a = sample(100, 100);
const b = sample(100, 400);

test("compare full areas, sensitivities and summed reference, without choosing a winner", () => {
  const report = compare([study, a, b], month, true);
  assert.equal(report.results.length, 3);
  const [first, second, pooled] = report.results;
  assert.equal(first.seasonal.focus.before, 600);
  assert.equal(first.seasonal.focus.after, 1200);
  assert.equal(first.seasonal.ratio, 2);
  assert.equal(second.seasonal.ratio, 0.5);
  assert.ok(Math.abs(pooled.seasonal.ratio - 0.8) < 1e-12);
  assert.equal(pooled.seasonal.comparison.after, 3000);
  assert.deepEqual(report.range, [0.5, 2]);
  assert.match(render(report), /Direction changes/);
  assert.deepEqual(report.complete.length, 23);
  assert.ok(!report.complete.includes(month));
});

test("one blank in one area removes that month everywhere and preserves earlier checks", () => {
  const report = compare([study, a, sample(200, 400, { earlier: 100, gap: 3 })], month, true);
  assert.deepEqual(report.missing, [[], [], ["2025-03"]]);
  for (const item of report.results) {
    assert.equal(item.seasonal.n, 5);
    assert.equal(item.seasonal.focus.after, 1000);
    assert.equal(item.immediate.n, 5);
    assert.equal(item.pretrend.n, 5);
  }
  assert.equal(report.results[1].pretrend.ratio, 0.5);
  assert.match(render(report), /earlier comparison/);
});

test("no false precision for zero counts or thin evidence", () => {
  const report = compare([study, a, sample(0, 0)], month, true);
  assert.equal(report.range, null);
  assert.equal(report.results[1].seasonal.interval, null);
  assert.equal(report.results[1].seasonal.ratio, null);
  assert.equal(report.results[1].seasonal.informative, 0);
  assert.equal(report.results[1].seasonal.n, 6);
  assert.match(render(report), /sparse, interval withheld/);
  const single = compare([study, a], month, true);
  assert.equal(single.results.length, 1);
  assert.equal(single.range, null);
});

test("reject duplicates, bad counts, wrong markers and missing confirmation", () => {
  assert.throws(() => compare([study, a], month, false), /non-overlap/);
  assert.throws(() => compare([study], month, true));
  assert.throws(() => compare([study, sample(100, 200)], month, true), /Duplicate/);
  assert.throws(() => compare([study, a], "2024-11", true), /marker/);
  for (const bad of [
    a.replace("inner_reports", "address"), a.replace(",33,", ",-1,"), a.replace(",33,", ",1.2,"),
    a.replace("2024-06", "2024-05"), a.replace("2024-06", "2024-13"), a.replace(",67,", ",67,0"),
    a.replace(",67,", ",67,2"), a.replace("2024-12", "2025-10"),
  ]) assert.throws(() => compare([study, bad], month, true));
});

test("CLI reads Observatory CSVs locally, emits JSON and guards the confirmation flag", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "compare-areas-"));
  try {
    const paths = [study, a].map((csv, i) => {
      const file = path.join(dir, i + ".csv");
      fs.writeFileSync(file, csv);
      return file;
    });
    const script = fileURLToPath(new URL("../../stats/compare_areas.cjs", import.meta.url));
    const run = (...args) => spawnSync(process.execPath, [script, "--month", month, ...args, ...paths], { encoding: "utf8" });
    assert.equal(run().status, 2);
    const ok = run("--checked-areas", "--json");
    assert.equal(ok.status, 0, ok.stderr);
    assert.deepEqual(JSON.parse(ok.stdout), compare([study, a], month, true));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
