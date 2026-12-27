/* Operational investigative-value measurement and Vickers-Elkin decision-curve
 * net benefit for police pattern-review triage. Pure zero-dependency universal JS.
 * Aggregate counts only — no personal data or case-level identifiers.
 */
(function (root) {
  "use strict";

  const Z95 = 1.959963984540054;
  const DEFAULT_MINUTES_PER_WINDOW = 45;
  const MIN_AUDIT_SAMPLE = 20;
  const DEFAULT_THRESHOLDS = Array.from({ length: 25 }, (_, i) => Number(((i + 1) * 0.02).toFixed(2)));
  const DEFAULT_BASE_RATES = [0.01, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5];

  function assertFiniteNumber(value, name) {
    if (typeof value !== "number" || !Number.isFinite(value)) {
      throw new RangeError(`${name} must be a finite number.`);
    }
  }

  function assertNonNegative(value, name) {
    assertFiniteNumber(value, name);
    if (value < 0) throw new RangeError(`${name} must be non-negative.`);
  }

  function assertPositive(value, name) {
    assertFiniteNumber(value, name);
    if (value <= 0) throw new RangeError(`${name} must be strictly positive.`);
  }

  function assertProbability(value, name, { open = false } = {}) {
    assertFiniteNumber(value, name);
    if (open ? (value <= 0 || value >= 1) : (value < 0 || value > 1)) {
      throw new RangeError(`${name} must lie in ${open ? "(0, 1)" : "[0, 1]"}.`);
    }
  }

  /**
   * Wilson score confidence interval for a binomial proportion k / n.
   */
  function wilsonInterval(k, n, z = Z95) {
    assertNonNegative(k, "k");
    assertNonNegative(n, "n");
    assertPositive(z, "z");
    if (k > n) throw new RangeError("k cannot exceed n.");
    if (n === 0) return { rate: null, low: null, high: null };
    const p = k / n;
    const z2 = z * z;
    const denom = 1 + z2 / n;
    const center = (p + z2 / (2 * n)) / denom;
    const half = (z * Math.sqrt((p * (1 - p) + z2 / (4 * n)) / n)) / denom;
    return {
      rate: p,
      low: k === 0 ? 0 : Math.max(0, center - half),
      high: k === n ? 1 : Math.min(1, center + half),
    };
  }

  /**
   * Exact Vickers-Elkin net benefit at a single threshold probability p_t in (0, 1),
   * reported both per candidate window and per 100 analyst-hours of cohort capacity.
   *
   * NB(p_t) = (TP / N) - (FP / N) * (p_t / (1 - p_t))
   * NB_100h(p_t) = (6000 / minutesPerWindow) * NB(p_t)
   */
  function netBenefitAtThreshold({ tp, fp, n, threshold, minutesPerWindow = DEFAULT_MINUTES_PER_WINDOW }) {
    assertNonNegative(tp, "tp");
    assertNonNegative(fp, "fp");
    assertPositive(n, "n");
    assertProbability(threshold, "threshold", { open: true });
    assertPositive(minutesPerWindow, "minutesPerWindow");
    if (tp + fp > n + 1e-9) {
      throw new RangeError("tp + fp cannot exceed total cohort size n.");
    }
    const odds = threshold / (1 - threshold);
    const netBenefit = (tp / n) - (fp / n) * odds;
    const windowsPer100h = 6000 / minutesPerWindow;
    return {
      threshold,
      odds,
      netBenefit,
      netBenefitPer100h: netBenefit * windowsPer100h,
    };
  }

  /**
   * Operational analyst-time efficiency metrics for a triage arm.
   * Keeps corroborated, false_lead and unresolved dispositions strictly distinct.
   */
  function analystTimeMetrics({
    tp,
    fp,
    unresolved = 0,
    totalMinutes = null,
    minutesPerWindow = DEFAULT_MINUTES_PER_WINDOW,
  }) {
    assertNonNegative(tp, "tp");
    assertNonNegative(fp, "fp");
    assertNonNegative(unresolved, "unresolved");
    assertPositive(minutesPerWindow, "minutesPerWindow");

    const reviewed = tp + fp + unresolved;
    const resolved = tp + fp;
    const minutes = totalMinutes === null ? reviewed * minutesPerWindow : totalMinutes;
    assertNonNegative(minutes, "totalMinutes");
    const hours = minutes / 60;
    const avgMinutes = reviewed > 0 ? minutes / reviewed : minutesPerWindow;

    return {
      reviewed,
      resolved,
      corroborated: tp,
      falseLeads: fp,
      unresolved,
      totalMinutes: minutes,
      totalHours: hours,
      meanMinutesPerWindow: avgMinutes,
      precisionResolved: resolved > 0 ? tp / resolved : null,
      precisionConservative: reviewed > 0 ? tp / reviewed : null,
      falseLeadRateResolved: resolved > 0 ? fp / resolved : null,
      falseLeadPlusUnresolvedRate: reviewed > 0 ? (fp + unresolved) / reviewed : null,
      unresolvedShare: reviewed > 0 ? unresolved / reviewed : null,
      minutesPerCorroborated: tp > 0 ? minutes / tp : null,
      hoursPerCorroborated: tp > 0 ? hours / tp : null,
      yieldPer100SpentHours: hours > 0 ? (tp / hours) * 100 : null,
      falseLeadsPerCorroborated: tp > 0 ? fp / tp : null,
      falseLeadsPlusUnresolvedPerCorroborated: tp > 0 ? (fp + unresolved) / tp : null,
    };
  }

  /**
   * Exact workload-matched lift comparing a screening arm against a busy-location
   * baseline and against exact hypergeometric workload-matched random sampling.
   */
  function workloadMatchedLift({
    screenTp,
    screenReviewed,
    baselineTp,
    baselineReviewed,
    totalPositive = null,
    totalWindows = null,
  }) {
    assertNonNegative(screenTp, "screenTp");
    assertNonNegative(screenReviewed, "screenReviewed");
    assertNonNegative(baselineTp, "baselineTp");
    assertNonNegative(baselineReviewed, "baselineReviewed");
    if (screenTp > screenReviewed + 1e-9 || baselineTp > baselineReviewed + 1e-9) {
      throw new RangeError("Corroborated count cannot exceed reviewed count.");
    }

    const screenPrecision = screenReviewed > 0 ? screenTp / screenReviewed : null;
    const baselinePrecision = baselineReviewed > 0 ? baselineTp / baselineReviewed : null;
    const precisionLiftVsBaseline = (screenPrecision !== null && baselinePrecision !== null && baselinePrecision > 0)
      ? screenPrecision / baselinePrecision
      : null;

    let screenRecall = null;
    let baselineRecall = null;
    let recallLiftVsBaseline = null;
    if (totalPositive !== null) {
      assertNonNegative(totalPositive, "totalPositive");
      if (totalPositive > 0) {
        screenRecall = screenTp / totalPositive;
        baselineRecall = baselineTp / totalPositive;
        recallLiftVsBaseline = baselineRecall > 0 ? screenRecall / baselineRecall : null;
      }
    }

    let expectedRandomTp = null;
    let randomPrecision = null;
    let liftVsRandom = null;
    if (totalPositive !== null && totalWindows !== null) {
      assertPositive(totalWindows, "totalWindows");
      if (totalPositive > totalWindows + 1e-9) {
        throw new RangeError("totalPositive cannot exceed totalWindows.");
      }
      randomPrecision = totalPositive / totalWindows;
      expectedRandomTp = screenReviewed * randomPrecision;
      liftVsRandom = expectedRandomTp > 0 ? screenTp / expectedRandomTp : null;
    }

    const deltaTpPer100Reviews = (screenPrecision !== null && baselinePrecision !== null)
      ? 100 * (screenPrecision - baselinePrecision)
      : null;

    return {
      screenPrecision,
      baselinePrecision,
      precisionLiftVsBaseline,
      screenRecall,
      baselineRecall,
      recallLiftVsBaseline,
      expectedRandomTp,
      randomPrecision,
      liftVsRandom,
      deltaTpPer100Reviews,
    };
  }

  /**
   * Horvitz-Thompson (and stratified) estimate of missed corroborated findings
   * in unflagged windows, with Wilson 95% confidence bounds and explicit
   * verification-bias warnings when the unflagged audit sample is missing or < 20.
   */
  function horvitzThompsonMissed({
    totalUnflagged,
    auditedUnflagged,
    auditedCorroborated,
    auditedUnresolved = 0,
    strata = null,
    z = Z95,
  }) {
    assertNonNegative(totalUnflagged, "totalUnflagged");
    assertNonNegative(auditedUnflagged, "auditedUnflagged");
    assertNonNegative(auditedCorroborated, "auditedCorroborated");
    assertNonNegative(auditedUnresolved, "auditedUnresolved");
    assertPositive(z, "z");

    const warnings = [];
    if (totalUnflagged === 0) {
      return {
        totalUnflagged: 0,
        auditedUnflagged: 0,
        auditedCorroborated: 0,
        auditedUnresolved: 0,
        samplingFraction: 1,
        estimatedMissed: 0,
        estimatedMissedUpperUnresolved: 0,
        wilsonRate: { rate: 0, low: 0, high: 0 },
        ci95Wilson: [0, 0],
        fpcStandardError: 0,
        warnings: [],
      };
    }

    if (Array.isArray(strata) && strata.length > 0) {
      let popTotal = 0;
      let audTotal = 0;
      let corrTotal = 0;
      let unresTotal = 0;
      let htMissed = 0;
      let htUpper = 0;
      let htVar = 0;
      let hasUnsampledStratum = false;

      for (const s of strata) {
        assertNonNegative(s.totalUnflagged, "stratum.totalUnflagged");
        assertNonNegative(s.auditedUnflagged, "stratum.auditedUnflagged");
        assertNonNegative(s.auditedCorroborated, "stratum.auditedCorroborated");
        const sUnres = s.auditedUnresolved || 0;
        assertNonNegative(sUnres, "stratum.auditedUnresolved");
        if (s.auditedUnflagged > s.totalUnflagged) {
          throw new RangeError("Stratum auditedUnflagged cannot exceed stratum totalUnflagged.");
        }
        if (s.auditedCorroborated + sUnres > s.auditedUnflagged) {
          throw new RangeError("Stratum corroborated + unresolved cannot exceed auditedUnflagged.");
        }
        popTotal += s.totalUnflagged;
        audTotal += s.auditedUnflagged;
        corrTotal += s.auditedCorroborated;
        unresTotal += sUnres;

        if (s.totalUnflagged > 0 && s.auditedUnflagged === 0) {
          hasUnsampledStratum = true;
        } else if (s.auditedUnflagged > 0) {
          const weight = s.totalUnflagged / s.auditedUnflagged;
          const pHat = s.auditedCorroborated / s.auditedUnflagged;
          htMissed += weight * s.auditedCorroborated;
          htUpper += weight * (s.auditedCorroborated + sUnres);
          if (s.auditedUnflagged > 1 && s.totalUnflagged > 1) {
            const fpc = (s.totalUnflagged - s.auditedUnflagged) / s.totalUnflagged;
            // Unbiased finite-population sample variance for binary indicator
            const s2 = (s.auditedUnflagged * pHat * (1 - pHat)) / (s.auditedUnflagged - 1);
            htVar += (s.totalUnflagged * s.totalUnflagged) * fpc * (s2 / s.auditedUnflagged);
          }
        }
      }

      if (audTotal === 0) {
        warnings.push("NO_UNFLAGGED_AUDIT: Zero unflagged windows were audited; missed-series counts cannot be estimated without verification bias.");
        return {
          totalUnflagged: popTotal,
          auditedUnflagged: 0,
          auditedCorroborated: 0,
          auditedUnresolved: 0,
          samplingFraction: 0,
          estimatedMissed: null,
          estimatedMissedUpperUnresolved: null,
          wilsonRate: { rate: null, low: null, high: null },
          ci95Wilson: null,
          fpcStandardError: null,
          warnings,
        };
      }
      if (hasUnsampledStratum) {
        warnings.push("UNSAMPLED_STRATUM: At least one non-empty unflagged stratum had zero audited windows; Horvitz-Thompson estimate covers sampled strata only.");
      }
      if (audTotal < MIN_AUDIT_SAMPLE) {
        warnings.push(`UNDERPOWERED_UNFLAGGED_AUDIT: Only ${audTotal} unflagged windows audited (<${MIN_AUDIT_SAMPLE}); missed-series bounds are wide.`);
      }

      const se = Math.sqrt(Math.max(0, htVar));
      // Aggregate Wilson bound on effective proportion guarantees non-degenerate interval at 0 positives
      const effP = popTotal > 0 ? Math.min(1, Math.max(0, htMissed / popTotal)) : 0;
      const w = wilsonInterval(effP * audTotal, audTotal, z);
      const ciLow = Math.max(corrTotal, Math.min(htMissed, w.low * popTotal));
      const ciHigh = Math.min(popTotal, Math.max(htMissed + z * se, w.high * popTotal));
      return {
        totalUnflagged: popTotal,
        auditedUnflagged: audTotal,
        auditedCorroborated: corrTotal,
        auditedUnresolved: unresTotal,
        samplingFraction: popTotal > 0 ? audTotal / popTotal : 0,
        estimatedMissed: htMissed,
        estimatedMissedUpperUnresolved: htUpper,
        wilsonRate: w,
        ci95Wilson: [ciLow, ciHigh],
        fpcStandardError: se,
        warnings,
      };
    }

    if (auditedUnflagged > totalUnflagged) {
      throw new RangeError("auditedUnflagged cannot exceed totalUnflagged.");
    }
    if (auditedCorroborated + auditedUnresolved > auditedUnflagged) {
      throw new RangeError("auditedCorroborated + auditedUnresolved cannot exceed auditedUnflagged.");
    }
    if (auditedUnflagged === 0) {
      warnings.push("NO_UNFLAGGED_AUDIT: Zero unflagged windows were audited; missed-series counts cannot be estimated without verification bias.");
      return {
        totalUnflagged,
        auditedUnflagged: 0,
        auditedCorroborated: 0,
        auditedUnresolved: 0,
        samplingFraction: 0,
        estimatedMissed: null,
        estimatedMissedUpperUnresolved: null,
        wilsonRate: { rate: null, low: null, high: null },
        ci95Wilson: null,
        fpcStandardError: null,
        warnings,
      };
    }
    if (auditedUnflagged < MIN_AUDIT_SAMPLE) {
      warnings.push(`UNDERPOWERED_UNFLAGGED_AUDIT: Only ${auditedUnflagged} unflagged windows audited (<${MIN_AUDIT_SAMPLE}); missed-series bounds are wide.`);
    }

    const weight = totalUnflagged / auditedUnflagged;
    const pHat = auditedCorroborated / auditedUnflagged;
    const estimatedMissed = weight * auditedCorroborated;
    const estimatedMissedUpperUnresolved = weight * (auditedCorroborated + auditedUnresolved);
    const w = wilsonInterval(auditedCorroborated, auditedUnflagged, z);

    let se = 0;
    if (auditedUnflagged > 1 && totalUnflagged > 1) {
      const fpc = (totalUnflagged - auditedUnflagged) / totalUnflagged;
      const s2 = (auditedUnflagged * pHat * (1 - pHat)) / (auditedUnflagged - 1);
      se = Math.sqrt(Math.max(0, totalUnflagged * totalUnflagged * fpc * (s2 / auditedUnflagged)));
    }
    // Lower bound cannot lie below already-observed corroborated cases in the audit sample
    const ciLow = Math.max(auditedCorroborated, w.low * totalUnflagged);
    const ciHigh = Math.min(totalUnflagged, w.high * totalUnflagged);

    return {
      totalUnflagged,
      auditedUnflagged,
      auditedCorroborated,
      auditedUnresolved,
      samplingFraction: auditedUnflagged / totalUnflagged,
      estimatedMissed,
      estimatedMissedUpperUnresolved,
      wilsonRate: w,
      ci95Wilson: [ciLow, ciHigh],
      fpcStandardError: se,
      warnings,
    };
  }

  /**
   * Vickers-Elkin Decision Curve Analysis adapted to investigative triage.
   * Compares supplied screening strategies against Review-All and Review-None across
   * threshold probabilities p_t in [0.02, 0.50] (configurable).
   */
  function decisionCurve({
    totalWindows,
    strategies = [],
    thresholds = DEFAULT_THRESHOLDS,
    minutesPerWindow = DEFAULT_MINUTES_PER_WINDOW,
    prevalence = null,
    falseLeadPrevalence = null,
  }) {
    assertPositive(totalWindows, "totalWindows");
    assertPositive(minutesPerWindow, "minutesPerWindow");
    if (!Array.isArray(thresholds) || thresholds.length === 0) {
      throw new RangeError("thresholds must be a non-empty array.");
    }
    const cleanThresholds = thresholds.map((t, i) => {
      assertProbability(t, `thresholds[${i}]`, { open: true });
      return t;
    });
    for (let i = 1; i < cleanThresholds.length; i++) {
      if (cleanThresholds[i] <= cleanThresholds[i - 1]) {
        throw new RangeError("thresholds must be strictly increasing.");
      }
    }

    const windowsPer100h = 6000 / minutesPerWindow;
    const curves = {};

    // Reference: Review-None (always 0)
    curves.review_none = {
      id: "review_none",
      label: "Review None",
      netBenefit: cleanThresholds.map(() => 0),
      netBenefitPer100h: cleanThresholds.map(() => 0),
      netBenefitConservative: cleanThresholds.map(() => 0),
      netBenefitPer100hConservative: cleanThresholds.map(() => 0),
    };

    // Reference: Review-All (if cohort prevalence is known or estimable)
    let hasAll = prevalence !== null;
    if (hasAll) {
      assertProbability(prevalence, "prevalence");
      const flPrev = falseLeadPrevalence === null ? (1 - prevalence) : falseLeadPrevalence;
      assertProbability(flPrev, "falseLeadPrevalence");
      if (prevalence + flPrev > 1 + 1e-9) {
        throw new RangeError("prevalence + falseLeadPrevalence cannot exceed 1.");
      }
      const unresPrev = Math.max(0, 1 - prevalence - flPrev);
      const nb = [];
      const nb100 = [];
      const nbCons = [];
      const nb100Cons = [];
      for (const pt of cleanThresholds) {
        const odds = pt / (1 - pt);
        const v = prevalence - flPrev * odds;
        const vc = prevalence - (flPrev + unresPrev) * odds;
        nb.push(v);
        nb100.push(v * windowsPer100h);
        nbCons.push(vc);
        nb100Cons.push(vc * windowsPer100h);
      }
      curves.review_all = {
        id: "review_all",
        label: "Review All",
        prevalence,
        falseLeadPrevalence: flPrev,
        unresolvedPrevalence: unresPrev,
        netBenefit: nb,
        netBenefitPer100h: nb100,
        netBenefitConservative: nbCons,
        netBenefitPer100hConservative: nb100Cons,
      };
    }

    const summary = {};
    for (const strat of strategies) {
      if (!strat || typeof strat.id !== "string" || !strat.id) {
        throw new RangeError("Each strategy must have a non-empty string id.");
      }
      const tp = strat.tp;
      const fp = strat.fp;
      const unres = strat.unresolved || 0;
      assertNonNegative(tp, `${strat.id}.tp`);
      assertNonNegative(fp, `${strat.id}.fp`);
      assertNonNegative(unres, `${strat.id}.unresolved`);
      if (tp + fp + unres > totalWindows + 1e-9) {
        throw new RangeError(`${strat.id}: tp + fp + unresolved cannot exceed totalWindows.`);
      }

      const nb = [];
      const nb100 = [];
      const nbCons = [];
      const nb100Cons = [];
      const avoided = [];
      const hoursSaved = [];
      const posPts = [];
      const beatsAllPts = [];
      const beatsBothPts = [];

      for (let i = 0; i < cleanThresholds.length; i++) {
        const pt = cleanThresholds[i];
        const odds = pt / (1 - pt);
        const v = (tp / totalWindows) - (fp / totalWindows) * odds;
        const vc = (tp / totalWindows) - ((fp + unres) / totalWindows) * odds;
        nb.push(v);
        nb100.push(v * windowsPer100h);
        nbCons.push(vc);
        nb100Cons.push(vc * windowsPer100h);

        if (v > 1e-12) posPts.push(pt);
        if (hasAll) {
          const vAll = curves.review_all.netBenefit[i];
          const netAvoided = 100 * (v - vAll) / odds;
          avoided.push(netAvoided);
          hoursSaved.push(netAvoided * (minutesPerWindow / 60));
          if (v > vAll + 1e-12) beatsAllPts.push(pt);
          if (v > Math.max(0, vAll) + 1e-12) beatsBothPts.push(pt);
        }
      }

      // Trapezoidal area where netBenefit > 0 (dimensionless)
      let posArea = 0;
      for (let i = 1; i < cleanThresholds.length; i++) {
        const dx = cleanThresholds[i] - cleanThresholds[i - 1];
        const y0 = Math.max(0, nb[i - 1]);
        const y1 = Math.max(0, nb[i]);
        posArea += 0.5 * (y0 + y1) * dx;
      }

      curves[strat.id] = {
        id: strat.id,
        label: strat.label || strat.id,
        tp,
        fp,
        unresolved: unres,
        netBenefit: nb,
        netBenefitPer100h: nb100,
        netBenefitConservative: nbCons,
        netBenefitPer100hConservative: nb100Cons,
        netReviewsAvoidedPer100: hasAll ? avoided : null,
        analystHoursSavedPer100Windows: hasAll ? hoursSaved : null,
      };

      summary[strat.id] = {
        positiveThresholdRange: posPts.length ? [posPts[0], posPts[posPts.length - 1]] : null,
        beatsReviewAllRange: beatsAllPts.length ? [beatsAllPts[0], beatsAllPts[beatsAllPts.length - 1]] : null,
        beatsBothDefaultsRange: beatsBothPts.length ? [beatsBothPts[0], beatsBothPts[beatsBothPts.length - 1]] : null,
        areaUnderPositiveNetBenefit: posArea,
      };
    }

    return {
      totalWindows,
      minutesPerWindow,
      windowsPer100Hours: windowsPer100h,
      thresholds: cleanThresholds,
      curves,
      summary,
    };
  }

  /**
   * Computes the exact base-rate / review-cost breakeven frontier where an
   * algorithmic screen with (sensitivity, fpr) saves analyst time versus
   * Review-None and Review-All, and where false-lead fatigue wastes capacity.
   */
  function breakevenFalseLeadTolerance({
    sensitivity,
    fpr,
    threshold = 0.2,
    minutesPerWindow = DEFAULT_MINUTES_PER_WINDOW,
    maxMinutesPerFinding = null,
    baseRates = DEFAULT_BASE_RATES,
  }) {
    assertProbability(sensitivity, "sensitivity");
    assertProbability(fpr, "fpr");
    assertProbability(threshold, "threshold", { open: true });
    assertPositive(minutesPerWindow, "minutesPerWindow");
    if (maxMinutesPerFinding !== null) {
      assertPositive(maxMinutesPerFinding, "maxMinutesPerFinding");
    }

    const specificity = 1 - fpr;
    const odds = threshold / (1 - threshold);
    const maxTolerableFalseLeadsPerFinding = (1 - threshold) / threshold;
    const lrPos = fpr > 0 ? sensitivity / fpr : null;
    const lrNeg = specificity > 0 ? (1 - sensitivity) / specificity : null;

    // Minimum base rate for screen to beat Review-None: PPV(pi) > threshold
    const denomMin = threshold * fpr + (1 - threshold) * sensitivity;
    const minBaseRateBeatsNone = denomMin > 0 ? (threshold * fpr) / denomMin : null;

    // Maximum base rate for screen to beat Review-All: (1 - NPV(pi)) < threshold
    const denomMax = threshold * specificity + (1 - threshold) * (1 - sensitivity);
    const maxBaseRateBeatsAll = denomMax > 0 ? (threshold * specificity) / denomMax : null;

    const hasSkill = sensitivity > fpr + 1e-12;
    const operatingBaseRateBand = (
      hasSkill && minBaseRateBeatsNone !== null && maxBaseRateBeatsAll !== null &&
      minBaseRateBeatsNone < maxBaseRateBeatsAll
    ) ? [minBaseRateBeatsNone, maxBaseRateBeatsAll] : null;

    const windowsPer100h = 6000 / minutesPerWindow;
    const frontier = baseRates.map((pi) => {
      assertProbability(pi, "baseRate", { open: true });
      const flaggedRate = pi * sensitivity + (1 - pi) * fpr;
      const ppv = flaggedRate > 0 ? (pi * sensitivity) / flaggedRate : null;
      const falseLeadRate = ppv !== null ? 1 - ppv : null;
      const flPerFinding = (ppv !== null && ppv > 0) ? (1 - ppv) / ppv : null;
      const minutesPerFinding = (ppv !== null && ppv > 0) ? minutesPerWindow / ppv : null;
      const maxMinWindowForCap = (maxMinutesPerFinding !== null && ppv !== null)
        ? maxMinutesPerFinding * ppv
        : null;

      const nbScreen = pi * sensitivity - (1 - pi) * fpr * odds;
      const nbAll = pi - (1 - pi) * odds;
      const savesAnalystTime = nbScreen > Math.max(0, nbAll) + 1e-12;
      const worthwhileVsNone = nbScreen > 1e-12;

      return {
        baseRate: pi,
        flaggedShare: flaggedRate,
        ppv,
        falseLeadRate,
        falseLeadsPerFinding: flPerFinding,
        minutesPerFinding,
        maxMinutesPerWindowForCap: maxMinWindowForCap,
        netBenefitScreen: nbScreen,
        netBenefitAll: nbAll,
        netBenefitPer100hScreen: nbScreen * windowsPer100h,
        netBenefitPer100hAll: nbAll * windowsPer100h,
        worthwhileVsNone,
        savesAnalystTime,
      };
    });

    return {
      sensitivity,
      specificity,
      fpr,
      threshold,
      minutesPerWindow,
      maxMinutesPerFinding,
      likelihoodRatioPos: lrPos,
      likelihoodRatioNeg: lrNeg,
      hasDiscriminativeSkill: hasSkill,
      maxTolerableFalseLeadsPerFinding,
      minBaseRateBeatsNone,
      maxBaseRateBeatsAll,
      operatingBaseRateBand,
      frontier,
    };
  }

  /**
   * Combined operational evaluation helper for browser widgets and offline reports.
   */
  function evaluateOperationalValue({
    totalWindows,
    screen,
    busyBaseline = null,
    unflaggedAudit = null,
    minutesPerWindow = DEFAULT_MINUTES_PER_WINDOW,
    thresholds = DEFAULT_THRESHOLDS,
    decisionThreshold = 0.2,
  }) {
    assertPositive(totalWindows, "totalWindows");
    const screenTime = analystTimeMetrics({ ...screen, minutesPerWindow });
    const totalUnflagged = Math.max(0, totalWindows - screenTime.reviewed);
    const audit = unflaggedAudit
      ? horvitzThompsonMissed({ totalUnflagged, ...unflaggedAudit })
      : horvitzThompsonMissed({ totalUnflagged, auditedUnflagged: 0, auditedCorroborated: 0 });

    const estimatedTotalPositive = audit.estimatedMissed !== null
      ? screen.tp + audit.estimatedMissed
      : null;
    const estimatedTotalFalseLead = audit.auditedUnflagged > 0
      ? screen.fp + (totalUnflagged / audit.auditedUnflagged) *
          Math.max(0, audit.auditedUnflagged - audit.auditedCorroborated - (audit.auditedUnresolved || 0))
      : null;

    const prevalence = estimatedTotalPositive !== null
      ? Math.min(1, estimatedTotalPositive / totalWindows)
      : null;
    const falseLeadPrevalence = estimatedTotalFalseLead !== null
      ? Math.min(1 - (prevalence || 0), estimatedTotalFalseLead / totalWindows)
      : null;

    const strategies = [{
      id: "recurrence_screen",
      label: screen.label || "Recurrence Screen",
      tp: screen.tp,
      fp: screen.fp,
      unresolved: screen.unresolved || 0,
    }];

    let busyTime = null;
    let lift = null;
    if (busyBaseline) {
      busyTime = analystTimeMetrics({ ...busyBaseline, minutesPerWindow });
      strategies.push({
        id: "busy_baseline",
        label: busyBaseline.label || "Busy-Location Baseline",
        tp: busyBaseline.tp,
        fp: busyBaseline.fp,
        unresolved: busyBaseline.unresolved || 0,
      });
      lift = workloadMatchedLift({
        screenTp: screen.tp,
        screenReviewed: screenTime.reviewed,
        baselineTp: busyBaseline.tp,
        baselineReviewed: busyTime.reviewed,
        totalPositive: estimatedTotalPositive,
        totalWindows,
      });
    }

    const dca = decisionCurve({
      totalWindows,
      strategies,
      thresholds,
      minutesPerWindow,
      prevalence,
      falseLeadPrevalence,
    });

    let breakeven = null;
    if (estimatedTotalPositive !== null && estimatedTotalPositive > 0 && totalWindows > estimatedTotalPositive) {
      const se = Math.min(1, screen.tp / estimatedTotalPositive);
      const negTotal = totalWindows - estimatedTotalPositive;
      const fpr = Math.min(1, screen.fp / negTotal);
      breakeven = breakevenFalseLeadTolerance({
        sensitivity: se,
        fpr,
        threshold: decisionThreshold,
        minutesPerWindow,
      });
    }

    return {
      totalWindows,
      minutesPerWindow,
      screen: screenTime,
      busyBaseline: busyTime,
      unflaggedAudit: audit,
      estimatedTotalPositive,
      estimatedCohortPrevalence: prevalence,
      lift,
      decisionCurve: dca,
      breakeven,
      warnings: audit.warnings.slice(),
    };
  }

  const api = {
    Z95,
    DEFAULT_MINUTES_PER_WINDOW,
    MIN_AUDIT_SAMPLE,
    DEFAULT_THRESHOLDS,
    DEFAULT_BASE_RATES,
    wilsonInterval,
    netBenefitAtThreshold,
    analystTimeMetrics,
    workloadMatchedLift,
    horvitzThompsonMissed,
    decisionCurve,
    breakevenFalseLeadTolerance,
    evaluateOperationalValue,
  };

  if (root && typeof root === "object") root.InvestigativeValue = api;
  if (typeof module === "object" && module && module.exports) module.exports = api;
})(typeof globalThis === "object" ? globalThis : this);
