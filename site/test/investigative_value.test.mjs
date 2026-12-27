import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import InvestigativeValue from "../investigative_value.js";

const {
  wilsonInterval,
  netBenefitAtThreshold,
  analystTimeMetrics,
  workloadMatchedLift,
  horvitzThompsonMissed,
  decisionCurve,
  breakevenFalseLeadTolerance,
  evaluateOperationalValue,
} = InvestigativeValue;

const near = (a, b, tol = 1e-10) =>
  assert.ok(Math.abs(a - b) < tol, `${a} differs from ${b} (tol=${tol})`);

test("Universal export: Node module and classic browser <script> VM attachment", () => {
  const sandbox = {};
  vm.runInNewContext(
    fs.readFileSync(new URL("../investigative_value.js", import.meta.url), "utf8"),
    sandbox,
  );
  assert.ok(sandbox.InvestigativeValue);
  const a = netBenefitAtThreshold({ tp: 12, fp: 8, n: 100, threshold: 0.2, minutesPerWindow: 45 });
  const b = sandbox.InvestigativeValue.netBenefitAtThreshold({
    tp: 12, fp: 8, n: 100, threshold: 0.2, minutesPerWindow: 45,
  });
  assert.deepEqual(JSON.parse(JSON.stringify(b)), a);
});

test("Vickers-Elkin net benefit exact identities, scaling to 100 analyst-hours and monotonicity", () => {
  // TP=15, FP=15, N=100 -> PPV = 0.50, so NB(p_t) must cross 0 at exactly p_t = 0.50
  const at20 = netBenefitAtThreshold({ tp: 15, fp: 15, n: 100, threshold: 0.2, minutesPerWindow: 45 });
  // odds(0.20) = 0.25 -> NB = 0.15 - 0.15 * 0.25 = 0.1125
  near(at20.odds, 0.25);
  near(at20.netBenefit, 0.1125);
  // 6000 / 45 = 133.3333... windows per 100h -> NB_100h = 15.0
  near(at20.netBenefitPer100h, 15.0);

  const at50 = netBenefitAtThreshold({ tp: 15, fp: 15, n: 100, threshold: 0.5, minutesPerWindow: 45 });
  near(at50.netBenefit, 0.0);
  near(at50.netBenefitPer100h, 0.0);

  // Full curve monotonicity & exact Review-All crossing at p_t = prevalence
  const dca = decisionCurve({
    totalWindows: 100,
    prevalence: 0.2,
    minutesPerWindow: 45,
    strategies: [
      { id: "recurrence", label: "Recurrence", tp: 15, fp: 15, unresolved: 2 },
      { id: "busy", label: "Busy-Location", tp: 8, fp: 22, unresolved: 2 },
    ],
  });
  assert.equal(dca.thresholds.length, 25);
  near(dca.thresholds[0], 0.02);
  near(dca.thresholds[24], 0.5);

  for (const key of ["recurrence", "busy", "review_all"]) {
    const arr = dca.curves[key].netBenefit;
    for (let i = 1; i < arr.length; i++) {
      assert.ok(arr[i] <= arr[i - 1] + 1e-12, `${key} curve must be monotonically non-increasing`);
    }
  }
  // Review-All crosses 0 at p_t = prevalence = 0.20 (index 9)
  near(dca.curves.review_all.netBenefit[9], 0.0);
  // Conservative NB (treating unresolved as false_lead) is strictly <= primary NB when unresolved > 0
  for (let i = 0; i < dca.thresholds.length; i++) {
    assert.ok(dca.curves.recurrence.netBenefitConservative[i] < dca.curves.recurrence.netBenefit[i]);
    // At matched review volume (30 resolved), recurrence (15 TP) strictly dominates busy (8 TP) everywhere
    assert.ok(dca.curves.recurrence.netBenefit[i] > dca.curves.busy.netBenefit[i]);
  }
  // Verify exact identity: NB_screen - NB_busy = (delta_TP / N) / (1 - p_t) at matched TP+FP
  for (let i = 0; i < dca.thresholds.length; i++) {
    const pt = dca.thresholds[i];
    const diff = dca.curves.recurrence.netBenefit[i] - dca.curves.busy.netBenefit[i];
    near(diff, (7 / 100) / (1 - pt));
  }
  // Review-None is identically 0
  assert.ok(dca.curves.review_none.netBenefit.every(v => v === 0));
});

test("Analyst time metrics separate corroborated, false leads and unresolved cleanly", () => {
  const m = analystTimeMetrics({ tp: 8, fp: 10, unresolved: 2, minutesPerWindow: 45 });
  assert.equal(m.reviewed, 20);
  assert.equal(m.resolved, 18);
  assert.equal(m.totalMinutes, 900);
  near(m.totalHours, 15);
  near(m.precisionResolved, 8 / 18);
  near(m.precisionConservative, 8 / 20);
  near(m.falseLeadRateResolved, 10 / 18);
  near(m.falseLeadPlusUnresolvedRate, 12 / 20);
  near(m.unresolvedShare, 2 / 20);
  near(m.minutesPerCorroborated, 112.5);
  near(m.hoursPerCorroborated, 1.875);
  near(m.yieldPer100SpentHours, (8 / 15) * 100);
  near(m.falseLeadsPerCorroborated, 1.25);

  // Zero corroborated findings returns null instead of Infinity / NaN
  const zero = analystTimeMetrics({ tp: 0, fp: 10, unresolved: 0, minutesPerWindow: 45 });
  assert.equal(zero.minutesPerCorroborated, null);
  assert.equal(zero.hoursPerCorroborated, null);
  assert.equal(zero.falseLeadsPerCorroborated, null);
  assert.equal(zero.yieldPer100SpentHours, 0);
});

test("Workload-matched lift computes exact busy-baseline and hypergeometric random lift", () => {
  const lift = workloadMatchedLift({
    screenTp: 12,
    screenReviewed: 20,
    baselineTp: 4,
    baselineReviewed: 20,
    totalPositive: 16,
    totalWindows: 200,
  });
  near(lift.screenPrecision, 0.6);
  near(lift.baselinePrecision, 0.2);
  near(lift.precisionLiftVsBaseline, 3.0);
  near(lift.screenRecall, 0.75);
  near(lift.baselineRecall, 0.25);
  near(lift.recallLiftVsBaseline, 3.0);
  // Random expectation for picking 20 of 200 windows with 16 positives = 1.6
  near(lift.expectedRandomTp, 1.6);
  near(lift.liftVsRandom, 7.5);
  near(lift.deltaTpPer100Reviews, 40.0);
});

test("Breakeven false-lead tolerance frontier obeys exact Bayes and DCA crossover identities", () => {
  const be = breakevenFalseLeadTolerance({
    sensitivity: 0.8,
    fpr: 0.1,
    threshold: 0.2,
    minutesPerWindow: 45,
    maxMinutesPerFinding: 180,
  });
  near(be.specificity, 0.9);
  near(be.likelihoodRatioPos, 8.0);
  near(be.likelihoodRatioNeg, 0.2 / 0.9);
  near(be.maxTolerableFalseLeadsPerFinding, 4.0);
  assert.equal(be.hasDiscriminativeSkill, true);

  // Check exact crossover at pi_min: PPV(pi_min) == threshold == 0.20
  const piMin = be.minBaseRateBeatsNone;
  const ppvAtMin = (piMin * 0.8) / (piMin * 0.8 + (1 - piMin) * 0.1);
  near(ppvAtMin, 0.2);

  // Check exact crossover at pi_max: 1 - NPV(pi_max) == threshold == 0.20
  const piMax = be.maxBaseRateBeatsAll;
  const fnRateAtMax = (piMax * 0.2) / (piMax * 0.2 + (1 - piMax) * 0.9);
  near(fnRateAtMax, 0.2);

  assert.deepEqual(be.operatingBaseRateBand, [piMin, piMax]);
  for (const row of be.frontier) {
    const inside = row.baseRate > piMin && row.baseRate < piMax;
    assert.equal(row.savesAnalystTime, inside);
    assert.equal(row.worthwhileVsNone, row.baseRate > piMin);
    near(row.minutesPerFinding, 45 / row.ppv);
    near(row.maxMinutesPerWindowForCap, 180 * row.ppv);
  }

  // Zero-skill screen (sensitivity <= fpr) never has a positive operating band
  const useless = breakevenFalseLeadTolerance({ sensitivity: 0.2, fpr: 0.25, threshold: 0.2 });
  assert.equal(useless.hasDiscriminativeSkill, false);
  assert.equal(useless.operatingBaseRateBand, null);
  assert.ok(useless.frontier.every(r => r.savesAnalystTime === false));
});

test("Horvitz-Thompson unflagged audit estimator handles missing, small, exact and stratified samples", () => {
  // Missing unflagged audit warns explicitly
  const none = horvitzThompsonMissed({ totalUnflagged: 80, auditedUnflagged: 0, auditedCorroborated: 0 });
  assert.equal(none.estimatedMissed, null);
  assert.ok(none.warnings.some(w => w.startsWith("NO_UNFLAGGED_AUDIT")));

  // Small audit (<20) warns explicitly
  const small = horvitzThompsonMissed({ totalUnflagged: 80, auditedUnflagged: 10, auditedCorroborated: 1 });
  near(small.estimatedMissed, 8.0);
  assert.ok(small.warnings.some(w => w.startsWith("UNDERPOWERED_UNFLAGGED_AUDIT")));

  // Adequate audit (>=20) with 0 observed positives still gives non-zero Wilson upper bound
  const zeroObs = horvitzThompsonMissed({ totalUnflagged: 100, auditedUnflagged: 25, auditedCorroborated: 0 });
  assert.equal(zeroObs.warnings.length, 0);
  near(zeroObs.estimatedMissed, 0);
  assert.equal(zeroObs.ci95Wilson[0], 0);
  assert.ok(zeroObs.ci95Wilson[1] > 10 && zeroObs.ci95Wilson[1] < 20);

  // Stratified Horvitz-Thompson matches sum_h (N_h / n_h) * y_h
  const strat = horvitzThompsonMissed({
    totalUnflagged: 120,
    auditedUnflagged: 30,
    auditedCorroborated: 3,
    strata: [
      { totalUnflagged: 80, auditedUnflagged: 20, auditedCorroborated: 1 },
      { totalUnflagged: 40, auditedUnflagged: 10, auditedCorroborated: 2 },
    ],
  });
  near(strat.estimatedMissed, 4 + 8);
  assert.equal(strat.warnings.length, 0);
  assert.ok(strat.ci95Wilson[0] >= 3);
  assert.ok(strat.ci95Wilson[1] > strat.estimatedMissed);
});

test("evaluateOperationalValue integrates all metrics and guards invalid inputs", () => {
  const out = evaluateOperationalValue({
    totalWindows: 100,
    screen: { tp: 12, fp: 8, unresolved: 0 },
    busyBaseline: { tp: 5, fp: 15, unresolved: 0 },
    unflaggedAudit: { auditedUnflagged: 20, auditedCorroborated: 1, auditedUnresolved: 0 },
    minutesPerWindow: 45,
  });
  // Unflagged = 80, 1/20 audited -> HT missed = 4 -> total positive = 16 -> prevalence = 0.16
  near(out.estimatedTotalPositive, 16);
  near(out.estimatedCohortPrevalence, 0.16);
  near(out.lift.precisionLiftVsBaseline, 2.4);
  near(out.lift.recallLiftVsBaseline, 2.4);
  assert.equal(out.warnings.length, 0);
  assert.ok(out.breakeven.hasDiscriminativeSkill);
  assert.ok(out.decisionCurve.curves.review_all);

  // Input validation guards
  assert.throws(() => wilsonInterval(11, 10), RangeError);
  assert.throws(() => netBenefitAtThreshold({ tp: 5, fp: 5, n: 10, threshold: 0 }), RangeError);
  assert.throws(() => netBenefitAtThreshold({ tp: 5, fp: 5, n: 10, threshold: 1 }), RangeError);
  assert.throws(() => netBenefitAtThreshold({ tp: 6, fp: 5, n: 10, threshold: 0.2 }), RangeError);
  assert.throws(() => decisionCurve({ totalWindows: 10, thresholds: [0.3, 0.2] }), RangeError);
});
