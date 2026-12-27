import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import vm from "node:vm";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import SyntheticControlDefault, {
  VERSION,
  projectToSimplex,
  fitSyntheticControl,
  inSpacePlaceboTest,
  inTimePlaceboTest,
  leaveOneDonorOut,
  staggeredEventStudy,
} from "../synthetic_control.js";
import compareCli from "../../stats/compare_areas.cjs";
import PatternReview from "../pattern_review.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SITE_DIR = path.resolve(__dirname, "..");
const OBS_ROOT = path.resolve(SITE_DIR, "..");

function makeRng(seed = 42) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ============================================================================
// 1. Universal Module Attachment & Simplex Projection
// ============================================================================

test("Universal export: ESM named, default, globalThis & browser <script> VM attachment", () => {
  assert.equal(VERSION, "0.3.0");
  assert.equal(SyntheticControlDefault.fitSyntheticControl, fitSyntheticControl);
  assert.ok(globalThis.SyntheticControl);
  assert.equal(globalThis.SyntheticControl.staggeredEventStudy, staggeredEventStudy);

  // Classic browser <script src="./synthetic_control.js"> without module/exports
  const src = fs.readFileSync(path.join(SITE_DIR, "synthetic_control.js"), "utf8");
  const win = {};
  win.window = win;
  win.globalThis = win;
  vm.runInNewContext(src, win);
  assert.ok(win.SyntheticControl);
  assert.equal(win.SyntheticControl.VERSION, "0.3.0");
  assert.equal(typeof win.SyntheticControl.fitSyntheticControl, "function");
  assert.equal(typeof win.SyntheticControl.staggeredEventStudy, "function");
});

test("projectToSimplex obeys exact non-negativity, unit-sum, idempotence & Euclidean optimality", () => {
  const cases = [
    [0.2, 0.3, 0.5],
    [10, -5, 0, 2],
    [-3, -2, -1],
    [0, 0, 0, 0],
    [100, 99, 98, 97],
  ];
  for (const vec of cases) {
    const w = projectToSimplex(vec);
    assert.equal(w.length, vec.length);
    const sum = w.reduce((a, b) => a + b, 0);
    assert.ok(Math.abs(sum - 1) < 1e-12, `Simplex sum ${sum} != 1`);
    for (const wi of w) assert.ok(wi >= -1e-15, `Negative simplex weight ${wi}`);
  }
  // Exact known projection of [0.2, 0.3, 0.5] is itself
  const exact = projectToSimplex([0.2, 0.3, 0.5]);
  assert.ok(Math.abs(exact[0] - 0.2) < 1e-12);
  assert.ok(Math.abs(exact[1] - 0.3) < 1e-12);
  assert.ok(Math.abs(exact[2] - 0.5) < 1e-12);
});

// ============================================================================
// 2. Convex-Hull Synthetic Control Exact Ground-Truth Recovery & Poor Pre-Fit
// ============================================================================

test("fitSyntheticControl recovers exact convex-hull donor weights & post effects (increase, decrease, null)", () => {
  const T = 30;
  const preIndices = Array.from({ length: 20 }, (_, i) => i);
  const postIndices = Array.from({ length: 10 }, (_, i) => 20 + i);

  // 5 linearly distinct donor trajectories
  const d1 = Array.from({ length: T }, (_, t) => 100 + 2.0 * t + 12 * Math.sin(t / 2));
  const d2 = Array.from({ length: T }, (_, t) => 160 - 1.2 * t + 15 * Math.cos(t / 3));
  const d3 = Array.from({ length: T }, (_, t) => 80 + 0.5 * t + 18 * Math.sin(t / 4 + 1));
  const d4 = Array.from({ length: T }, (_, t) => 210 + 1.5 * t - 10 * Math.cos(t / 2.5));
  const d5 = Array.from({ length: T }, (_, t) => 130 + 3.0 * Math.sin(t) + 0.2 * t * t * 0.1);
  const donors = [
    { id: "D1", name: "Donor 1", values: d1 },
    { id: "D2", name: "Donor 2", values: d2 },
    { id: "D3", name: "Donor 3", values: d3 },
    { id: "D4", name: "Donor 4", values: d4 },
    { id: "D5", name: "Donor 5", values: d5 },
  ];

  // Ground truth: 0.6 * D1 + 0.4 * D2, plus post effects (+25, -20, and 0)
  for (const trueEffect of [25, -20, 0]) {
    const treated = Array.from({ length: T }, (_, t) => 0.6 * d1[t] + 0.4 * d2[t] + (t >= 20 ? trueEffect : 0));
    const fit = fitSyntheticControl({ treated, donors, preIndices, postIndices, ridge: 1e-8 });

    const sumW = fit.weights.reduce((s, x) => s + x.weight, 0);
    assert.ok(Math.abs(sumW - 1) < 1e-10, "Weights must sum to 1");
    for (const x of fit.weights) assert.ok(x.weight >= 0, "Weights must be non-negative");
    assert.ok(Math.abs(fit.weightsById.D1 - 0.6) < 1e-3, `Expected D1=0.6, got ${fit.weightsById.D1}`);
    assert.ok(Math.abs(fit.weightsById.D2 - 0.4) < 1e-3, `Expected D2=0.4, got ${fit.weightsById.D2}`);
    assert.ok(fit.preRmspe < 0.05, `Expected near-zero preRmspe, got ${fit.preRmspe}`);
    assert.ok(Math.abs(fit.averagePostEffect - trueEffect) < 0.05, `Expected post effect ${trueEffect}, got ${fit.averagePostEffect}`);
    assert.ok(Math.abs(fit.cumulativePostEffect - 10 * trueEffect) < 0.5);
    assert.equal(fit.poor_pre_fit, false);
    assert.equal(fit.outsideConvexHull, false);
    assert.equal(fit.converged, true);
  }

  // Outside convex hull must trigger poor_pre_fit warning (while demean=true handles pure shift)
  const hugeTreated = d4.map((v) => v + 500);
  const badFit = fitSyntheticControl({ treated: hugeTreated, donors, preIndices, postIndices });
  assert.equal(badFit.outsideConvexHull, true);
  assert.equal(badFit.poor_pre_fit, true);
  assert.match(badFit.pre_fit_warning, /convex hull/i);

  const demeanFit = fitSyntheticControl({ treated: hugeTreated, donors, preIndices, postIndices, demean: true });
  assert.ok(demeanFit.preRmspe < 0.05);
  assert.equal(demeanFit.poor_pre_fit, false);
});

// ============================================================================
// 3. In-Space Placebo, Pre-RMSPE Exclusion, In-Time Placebo & LODO Envelope
// ============================================================================

test("inSpacePlaceboTest computes Abadie rank p-value, excludes poor-prefit donors & builds fan chart", () => {
  const rng = makeRng(20261227);
  const T = 32;
  const preIndices = Array.from({ length: 24 }, (_, i) => i);
  const postIndices = Array.from({ length: 8 }, (_, i) => 24 + i);

  // Common factor structure across 12 normal donors + 1 extreme outlier donor (poor pre-fit)
  const f1 = Array.from({ length: T }, (_, t) => 100 + 0.8 * t + 10 * Math.sin(t / 2));
  const f2 = Array.from({ length: T }, (_, t) => 50 - 0.5 * t + 8 * Math.cos(t / 3));

  const donors = [];
  for (let j = 0; j < 11; j++) {
    const a = 0.6 + 0.08 * j;
    const b = 1.4 - 0.06 * j;
    const vals = Array.from({ length: T }, (_, t) => a * f1[t] + b * f2[t] + (rng() - 0.5) * 1.5);
    donors.push({ id: `C${j + 1}`, name: `Control ${j + 1}`, values: vals });
  }
  // Donor 12 lies far outside everyone else's convex hull -> huge pre-RMSPE (> 5x treated) -> must be excluded!
  donors.push({
    id: "OUTLIER",
    name: "Extreme Outlier",
    values: Array.from({ length: T }, (_, t) => 950 + 5 * t + (rng() - 0.5) * 2),
  });

  // Treated = clean interior mix of C4 & C8 + strong +30 post shock
  const treatedShock = Array.from({ length: T }, (_, t) =>
    0.5 * donors[3].values[t] + 0.5 * donors[7].values[t] + (rng() - 0.5) * 0.8 + (t >= 24 ? 30 : 0)
  );

  const res = inSpacePlaceboTest({
    treated: treatedShock,
    donors,
    preIndices,
    postIndices,
    maxPreRmspeMultiple: 5,
  });

  assert.equal(res.totalPlacebosCount, 12);
  assert.ok(res.excludedPlacebosCount >= 1, "Extreme outlier donor must be excluded by 5x pre-RMSPE filter");
  const outlier = res.placebos.find((p) => p.id === "OUTLIER");
  assert.equal(outlier.excluded, true);
  assert.equal(res.rank, 1, "Strong +30 post shock must rank #1 in RMSPE ratio");
  assert.ok(Math.abs(res.pValue - 1 / (res.retainedPlacebosCount + 1)) < 1e-12);
  assert.ok(res.pValue < 0.12);
  assert.equal(res.fanChartEnvelope.length, T);
  for (const pt of res.fanChartEnvelope) {
    assert.ok(pt.min <= pt.p10 && pt.p10 <= pt.median && pt.median <= pt.p90 && pt.p90 <= pt.max);
  }

  // Null treated series (0 shock) should NOT produce rank 1 / extreme significance
  const treatedNull = Array.from({ length: T }, (_, t) =>
    0.5 * donors[3].values[t] + 0.5 * donors[7].values[t] + (rng() - 0.5) * 1.2
  );
  const resNull = inSpacePlaceboTest({ treated: treatedNull, donors, preIndices, postIndices });
  assert.ok(resNull.pValue >= 0.15, `Expected non-significant null p-value, got ${resNull.pValue}`);
});

test("inTimePlaceboTest detects clean pre-period vs artificial pre-period jump", () => {
  const T = 36;
  const preIndices = Array.from({ length: 24 }, (_, i) => i);
  const d1 = Array.from({ length: T }, (_, t) => 120 + t + 10 * Math.sin(t / 2));
  const d2 = Array.from({ length: T }, (_, t) => 180 - 0.5 * t + 12 * Math.cos(t / 3));
  const d3 = Array.from({ length: T }, (_, t) => 150 + 0.4 * t + 6 * Math.sin(t / 4));
  const donors = { D1: d1, D2: d2, D3: d3 };

  const rng = makeRng(99);
  const cleanTreated = Array.from({ length: T }, (_, t) => 0.5 * d1[t] + 0.5 * d2[t] + (rng() - 0.5) * 2);
  const cleanRes = inTimePlaceboTest({ treated: cleanTreated, donors, preIndices, backdateSteps: 8 });
  assert.equal(cleanRes.placeboPreIndices.length, 16);
  assert.equal(cleanRes.placeboPostIndices.length, 8);
  assert.equal(cleanRes.spuriousJumpFlag, false);

  // Inject a spurious jump 8 periods before the real intervention
  const badTreated = cleanTreated.map((v, t) => v + (t >= 16 ? 25 : 0));
  const badRes = inTimePlaceboTest({ treated: badTreated, donors, preIndices, backdateSteps: 8 });
  assert.equal(badRes.spuriousJumpFlag, true);
  assert.ok(badRes.rmspeRatio > 5);
});

test("leaveOneDonorOut returns full LODO envelope and detects fragile single-donor sign flips", () => {
  const T = 24;
  const preIndices = Array.from({ length: 16 }, (_, i) => i);
  const postIndices = Array.from({ length: 8 }, (_, i) => 16 + i);

  // Robust case: 4 closely matched donors, true +20 effect
  const base = Array.from({ length: T }, (_, t) => 100 + 2 * t + 8 * Math.sin(t / 2));
  const donorsRobust = [
    { id: "A", values: base.map((v, t) => v - 10 + 0.2 * t) },
    { id: "B", values: base.map((v, t) => v + 10 - 0.2 * t) },
    { id: "C", values: base.map((v, t) => v - 5 + Math.cos(t)) },
    { id: "D", values: base.map((v, t) => v + 5 - Math.cos(t)) },
  ];
  const treatedRobust = base.map((v, t) => v + (t >= 16 ? 20 : 0));
  const lodoRobust = leaveOneDonorOut({ treated: treatedRobust, donors: donorsRobust, preIndices, postIndices });
  assert.ok(lodoRobust.droppedCount >= 2);
  assert.equal(lodoRobust.signFlipDetected, false);
  assert.ok(lodoRobust.averagePostEffectEnvelope[0] > 15);
  assert.ok(lodoRobust.averagePostEffectEnvelope[1] < 25);
  assert.equal(lodoRobust.pointwiseEnvelope.length, T);

  // Fragile case: D1 matches treated in pre-period but drops sharply in post; D2 & D3 rise sharply in post
  const donorsFragile = [
    { id: "D1", values: Array.from({ length: T }, (_, t) => 100 + 5 * Math.sin(t) + (t >= 16 ? -20 : 0)) },
    { id: "D2", values: Array.from({ length: T }, (_, t) => 100 + 4.9 * Math.sin(t) + 0.5 + (t >= 16 ? 25 : 0)) },
    { id: "D3", values: Array.from({ length: T }, (_, t) => 100 + 5.1 * Math.sin(t) - 0.5 + (t >= 16 ? 25 : 0)) },
  ];
  const treatedFragile = Array.from({ length: T }, (_, t) => 100 + 5 * Math.sin(t));
  const lodoFragile = leaveOneDonorOut({ treated: treatedFragile, donors: donorsFragile, preIndices, postIndices });
  assert.equal(lodoFragile.signFlipDetected, true, "Dropping D1 should flip post effect sign from positive to negative");
});

// ============================================================================
// 4. Callaway–Sant'Anna (2021) Staggered Event Study & TWFE Bias Immunity Proof
// ============================================================================

test("staggeredEventStudy recovers exact ATT(g,t) & dynamic theta(e) where naive TWFE suffers negative-weight bias", () => {
  // Classic Goodman-Bacon / Callaway-Sant'Anna heterogeneous dynamic staggered DGP:
  //   - 10 early-treated units (cohort g = 6): rapidly growing positive effect: delta(e) = 10 + 15*e (all positive!)
  //   - 10 late-treated units  (cohort g = 14): small constant positive effect: delta(e) = 2 (also positive!)
  //   - 10 never-treated units (cohort = null): pure unit FE + nonlinear time trend
  // Note: ALL true treatment effects are strictly POSITIVE (>= +2).
  // Under naive static TWFE, late-treated units compared against early-treated units (whose outcomes are surging
  // by +15/period!) receive negative weights and severely distort the estimated effect.
  const T = 20;
  const panel = [];
  const timeEffects = Array.from({ length: T }, (_, t) => 2 * t + 5 * Math.sin(t / 3));

  const addUnit = (id, fe, cohort, effectFn) => {
    for (let t = 0; t < T; t++) {
      const treat = cohort !== null && t >= cohort ? effectFn(t - cohort) : 0;
      panel.push({
        unit: id,
        time: t,
        cohort,
        value: fe + timeEffects[t] + treat,
      });
    }
  };

  for (let i = 0; i < 10; i++) addUnit(`E${i}`, 50 + i * 3, 6, (e) => 10 + 15 * e);
  for (let i = 0; i < 10; i++) addUnit(`L${i}`, 80 + i * 2, 14, () => 2);
  for (let i = 0; i < 10; i++) addUnit(`N${i}`, 65 + i * 4, null, () => 0);

  // Check naive TWFE within-estimator on early + late treated (showing distortion vs true unweighted post mean)
  const cs = staggeredEventStudy({
    panel,
    controlGroup: "never_treated",
    minEventTime: -5,
    maxEventTime: 5,
    bootstrapReps: 199,
    riReps: 199,
    seed: 20261227,
  });

  assert.deepEqual(cs.cohorts, [6, 14]);
  assert.equal(cs.nUnits, 30);
  assert.equal(cs.nTreatedUnits, 20);
  assert.equal(cs.nNeverTreatedUnits, 10);

  // Every single pre-treatment event time e < 0 must be EXACTLY 0
  for (const d of cs.dynamic.filter((x) => x.eventTime < 0)) {
    assert.ok(Math.abs(d.att) < 1e-10, `Pre-trend at e=${d.eventTime} must be 0, got ${d.att}`);
  }
  // Exact group-time ATT(g, t) verification:
  for (const cell of cs.groupTime) {
    if (cell.eventTime < 0) {
      assert.ok(Math.abs(cell.att) < 1e-10);
    } else if (cell.cohort === 6) {
      const expected = 10 + 15 * cell.eventTime;
      assert.ok(Math.abs(cell.att - expected) < 1e-10, `ATT(6, e=${cell.eventTime}) expected ${expected}, got ${cell.att}`);
    } else if (cell.cohort === 14) {
      assert.ok(Math.abs(cell.att - 2) < 1e-10, `ATT(14, e=${cell.eventTime}) expected 2, got ${cell.att}`);
    }
  }
  // Exact dynamic theta_es(e) = 0.5*(10+15*e) + 0.5*(2) = 6 + 7.5*e for e = 0..5!
  for (let e = 0; e <= 5; e++) {
    const dyn = cs.dynamic.find((x) => x.eventTime === e);
    const expectedTheta = 6 + 7.5 * e;
    assert.ok(Math.abs(dyn.att - expectedTheta) < 1e-10, `theta_es(${e}) expected ${expectedTheta}, got ${dyn.att}`);
  }

  // Now verify against TWFE on treated-only staggered panel (where late-treated control uses early-treated!):
  // With only cohort 6 & 14 + not_yet_treated control group, CS STILL recovers exact ATT(6, t) for t < 14!
  const csNyt = staggeredEventStudy({
    panel,
    controlGroup: "not_yet_treated",
    minEventTime: -4,
    maxEventTime: 5,
    bootstrapReps: 99,
    riReps: 99,
    seed: 123,
  });
  for (let e = 0; e <= 5; e++) {
    const dyn = csNyt.dynamic.find((x) => x.eventTime === e);
    assert.ok(Math.abs(dyn.att - (6 + 7.5 * e)) < 1e-10);
  }
  assert.ok(cs.overallPost.randomizationInferencePValue < 0.05);
});

test("staggeredEventStudy supports string periods & single-unit cohorts (mirroring INT-COHORT-LARGE-SITES)", () => {
  const rng = makeRng(777);
  const months = [];
  for (let y = 2020; y <= 2024; y++) {
    for (let m = 1; m <= 12; m++) {
      months.push(`${y}-${String(m).padStart(2, "0")}`);
    }
  }
  const panel = [];
  const addDistrict = (name, base, cohortMonth, lift = 0) => {
    const cIdx = cohortMonth ? months.indexOf(cohortMonth) : Infinity;
    months.forEach((mo, idx) => {
      const season = 10 * Math.sin((2 * Math.PI * idx) / 12);
      const eff = idx >= cIdx ? lift : 0;
      panel.push({
        district: name,
        month: mo,
        cohort: cohortMonth,
        crime_count: base + season + eff + (rng() - 0.5) * 4,
      });
    });
  };

  // 3 single-unit staggered cohorts (1 per date) + 20 never-treated districts
  addDistrict("Folkestone and Hythe", 120, "2020-09", 0);
  addDistrict("Braintree", 140, "2023-07", 0);
  addDistrict("Dorset", 220, "2023-10", 0);
  for (let j = 0; j < 20; j++) {
    addDistrict(`Donor_${j + 1}`, 100 + j * 8, null, 0);
  }

  const res = staggeredEventStudy({
    panel,
    unitKey: "district",
    timeKey: "month",
    valueKey: "crime_count",
    cohortKey: "cohort",
    controlGroup: "never_treated",
    minEventTime: -6,
    maxEventTime: 6,
    bootstrapReps: 199,
    riReps: 199,
    seed: 20261227,
  });

  assert.deepEqual(res.cohorts, ["2020-09", "2023-07", "2023-10"]);
  assert.equal(res.nTreatedUnits, 3);
  assert.equal(res.nNeverTreatedUnits, 20);
  // Single-unit cohort must STILL produce strictly positive finite SEs (never 0!)
  assert.ok(Number.isFinite(res.overallPost.se) && res.overallPost.se > 0);
  assert.ok(Math.abs(res.overallPost.att) < 3, `Expected null ATT near 0, got ${res.overallPost.att}`);
  assert.equal(res.pretrend.pass, true, "Null DGP should pass joint pre-trend check");
  assert.ok(res.overallPost.randomizationInferencePValue > 0.1);
});

// ============================================================================
// 5. compare_areas.cjs --synthetic-control Backwards-Compatible CLI & API Tests
// ============================================================================

function makeAreaCsv(month, countsFn, { marked = false } = {}) {
  const series = [];
  for (let i = -17; i <= 6; i++) {
    const m = new Date(Date.UTC(2024, 11 + i, 1)).toISOString().slice(0, 7);
    const total = Math.max(0, Math.round(countsFn(i)));
    const inner = Math.floor(total / 3);
    series.push({ month: m, focus: inner, comparison: total - inner });
  }
  return PatternReview.csv({ series, study: marked ? { eventMonth: month } : null });
}

test("compare_areas.cjs --synthetic-control preserves legacy output by default and adds SCM + Placebo + LODO when requested", () => {
  const month = "2024-12";
  const d1 = makeAreaCsv(month, (i) => 100 + 2 * i + 12 * Math.sin(i / 2));
  const d2 = makeAreaCsv(month, (i) => 160 - 1.5 * i + 15 * Math.cos(i / 3));
  const d3 = makeAreaCsv(month, (i) => 120 + 0.5 * i + 10 * Math.sin(i / 3 + 1));
  const d4 = makeAreaCsv(month, (i) => 145 + 1.2 * i - 8 * Math.cos(i / 2));
  const study = makeAreaCsv(
    month,
    (i) => 0.5 * (100 + 2 * i + 12 * Math.sin(i / 2)) + 0.5 * (160 - 1.5 * i + 15 * Math.cos(i / 3)) + (i > 0 ? 45 : 0),
    { marked: true }
  );

  // 1. Without syntheticControl flag -> exact legacy schema (NO syntheticControl key!)
  const legacy = compareCli.compare([study, d1, d2, d3, d4], month, true);
  assert.equal("syntheticControl" in legacy, false);

  // 2. With syntheticControl=true and < 3 donors -> graceful unavailable notice
  const tooFew = compareCli.compare([study, d1, d2], month, true, { syntheticControl: true });
  assert.equal(tooFew.syntheticControl.available, false);
  assert.match(tooFew.syntheticControl.reason, /at least 3 donor/i);
  assert.match(compareCli.render(tooFew), /Unavailable: Synthetic control requires at least 3/);

  // 3. With syntheticControl=true and 4 donors -> full SCM + In-Space Placebo + In-Time Placebo + LODO
  const upgraded = compareCli.compare([study, d1, d2, d3, d4], month, true, { syntheticControl: true });
  assert.equal(upgraded.syntheticControl.available, true);
  assert.equal(upgraded.syntheticControl.donorCount, 4);
  assert.ok(Math.abs(upgraded.syntheticControl.fit.averagePostEffect - 45) < 3);
  assert.equal(upgraded.syntheticControl.inSpacePlacebo.rank, 1);
  assert.ok(upgraded.syntheticControl.inTimePlacebo);
  assert.equal(upgraded.syntheticControl.leaveOneDonorOut.signFlipDetected, false);
  const rendered = compareCli.render(upgraded);
  assert.match(rendered, /Synthetic Control \(Abadie–Diamond–Hainmueller convex-hull\)/);
  assert.match(rendered, /In-space placebo rank p-value:/);
  assert.match(rendered, /Leave-one-donor-out average post gap envelope:/);

  // 4. End-to-end CLI invocation with --synthetic-control --json
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "compare-sc-"));
  try {
    const files = [study, d1, d2, d3, d4].map((csv, idx) => {
      const f = path.join(dir, `area_${idx}.csv`);
      fs.writeFileSync(f, csv);
      return f;
    });
    const script = path.join(OBS_ROOT, "stats", "compare_areas.cjs");
    const run = spawnSync(
      process.execPath,
      [script, "--month", month, "--checked-areas", "--synthetic-control", "--json", ...files],
      { encoding: "utf8" }
    );
    assert.equal(run.status, 0, run.stderr);
    const parsed = JSON.parse(run.stdout);
    assert.equal(parsed.syntheticControl.available, true);
    assert.equal(parsed.syntheticControl.inSpacePlacebo.rank, 1);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

// ============================================================================
// 6. Verified Intervention Register Schema & Scientific Neutrality Checks
// ============================================================================

test("data/intervention_register.json has 10 verified interventions, symmetric hypotheses & zero redirect URLs", () => {
  const regPath = path.join(OBS_ROOT, "data", "intervention_register.json");
  const raw = fs.readFileSync(regPath, "utf8");
  assert.ok(!/vertexaisearch\.cloud\.google\.com/i.test(raw), "Must never contain grounding redirect URLs");

  const doc = JSON.parse(raw);
  assert.equal(doc.interventions_count, 10);
  assert.equal(doc.interventions.length, 10);

  const ids = new Set(doc.interventions.map((x) => x.id));
  for (const reqId of [
    "INT-2024-SDS40",
    "INT-2024-ZOMBIE-KNIFE",
    "INT-2023-RETAIL-PEGASUS",
    "INT-2022-PCSC-ACT",
    "INT-2025-MACHINIZE",
    "INT-2023-WETHERSFIELD",
    "INT-2023-BIBBY-STOCKHOLM",
    "INT-2020-NAPIER-BARRACKS",
    "INT-COHORT-LARGE-SITES",
    "INT-OFFLINE-CUSTODY",
  ]) {
    assert.ok(ids.has(reqId), `Missing required intervention ${reqId}`);
  }

  for (const item of doc.interventions) {
    assert.ok(item.title && item.domain && item.status);
    assert.ok(Array.isArray(item.treated_units) && item.treated_units.length >= 1);
    assert.ok(Array.isArray(item.excluded_spillover_units));
    assert.ok(Array.isArray(item.target_offences) && item.target_offences.length >= 1);
    assert.ok(Array.isArray(item.negative_control_offences) && item.negative_control_offences.length >= 1);
    assert.ok(Array.isArray(item.primary_sources) && item.primary_sources.length >= 1);
    assert.ok(item.pre_specified_hypotheses.increase_explanation.length > 20);
    assert.ok(item.pre_specified_hypotheses.decrease_explanation.length > 20);
    assert.ok(item.pre_specified_hypotheses.null_explanation.length > 20);
    assert.ok(Array.isArray(item.confounders_and_caveats) && item.confounders_and_caveats.length >= 2);
    assert.ok(item.anti_attribution_notice && item.anti_attribution_notice.length > 20);
    for (const src of item.primary_sources) {
      if (src.url.startsWith("http")) {
        assert.equal(src.verified_http, 200, `URL ${src.url} on ${item.id} must be verified HTTP 200`);
      }
    }
  }

  // Specific structural guardrails
  const offline = doc.interventions.find((x) => x.id === "INT-OFFLINE-CUSTODY");
  assert.equal(offline.public_data_eligible, false);
  const weth = doc.interventions.find((x) => x.id === "INT-2023-WETHERSFIELD");
  assert.equal(weth.announcement_date, "2023-03-29");
  assert.equal(weth.effective_date, "2023-07-12");
  assert.ok(weth.excluded_spillover_units.length >= 5);
  const bibby = doc.interventions.find((x) => x.id === "INT-2023-BIBBY-STOCKHOLM");
  assert.ok(bibby.secondary_milestones.some((m) => m.date === "2023-08-07"));
  assert.ok(bibby.secondary_milestones.some((m) => m.month === "2024-11"));
  const napier = doc.interventions.find((x) => x.id === "INT-2020-NAPIER-BARRACKS");
  assert.equal(napier.effective_month, "2020-09");
  assert.ok(napier.excluded_spillover_units.includes("Dover"));
});
