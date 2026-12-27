/* Local event contrasts on aggregate monthly counts. No date or area is selected by fit. */
(function () {
  "use strict";

  function ordinal(month) {
    if (typeof month !== "string" || !/^[1-9]\d{3}-(0[1-9]|1[0-2])$/.test(month)) {
      throw new RangeError("Use a calendar month in YYYY-MM format.");
    }
    return Number(month.slice(0, 4)) * 12 + Number(month.slice(5)) - 1;
  }

  function label(index) {
    return Math.floor(index / 12) + "-" + String(1 + index % 12).padStart(2, "0");
  }

  function days(index) {
    return new Date(Date.UTC(Math.floor(index / 12), index % 12 + 1, 0)).getUTCDate();
  }

  function isCount(n) {
    // Each period sums at most six months. Keep these totals exact.
    return Number.isSafeInteger(n) && n >= 0 && n <= Number.MAX_SAFE_INTEGER / 6;
  }

  // Each complete pair contributes a 2 x 2 table [[a,b],[c,d]], rows focus/ring
  // and columns later/earlier. The ratio of the two changes in reports per day
  // is ad/bc. Both areas have the same days in each month so those terms cancel.
  // Mantel–Haenszel pools sum(a*d/N) / sum(b*c/N), allowing a separate baseline
  // and a different common time shock in each pair. It estimates one common ratio.
  function estimate(tables) {
    const r = tables.reduce((sum, t) => sum + t.r, 0);
    const s = tables.reduce((sum, t) => sum + t.s, 0);
    return { r, s, ratio: r > 0 && s > 0 ? r / s : null };
  }

  // Robins, Breslow & Greenland (Biometrics 1986, 42:311–323), independent counts.
  // R = sum r_i, S = sum s_i, p_i = (a_i + d_i)/N_i, q_i = (b_i + c_i)/N_i.
  // 2 Var(log MH) = sum[p_i r_i/R² + (p_i s_i + q_i r_i)/(RS) + q_i s_i/S²].
  // These limits omit serial dependence, reporting changes and selection effects.
  function limits(tables, { r, s, ratio }) {
    let twiceVariance = 0;
    for (const t of tables) {
      twiceVariance += (t.p * t.r) / (r * r) + (t.p * t.s + t.q * t.r) / (r * s) + (t.q * t.s) / (s * s);
    }
    const factor = Math.exp(1.959963984540054 * Math.sqrt(twiceVariance / 2));
    return [ratio / factor, ratio * factor];
  }

  function deletionRange(tables) {
    if (tables.length < 3) return null;
    const ratios = tables.map((_, i) => estimate(tables.filter((_, j) => i !== j)).ratio);
    // A failed refit must not narrow the range.
    return ratios.includes(null) ? null : [Math.min(...ratios), Math.max(...ratios)];
  }

  function contrast(byMonth, offsets) {
    const pairs = [], omitted = [], tables = [];
    let beforeDays = 0, afterDays = 0;
    let focusBefore = 0, focusAfter = 0, comparisonBefore = 0, comparisonAfter = 0;
    for (const [earlier, later] of offsets) {
      const pair = { before: label(earlier), after: label(later) };
      const missing = [earlier, later].filter(index => !byMonth.has(index)).map(label);
      if (missing.length) {
        omitted.push({ ...pair, missing });
        continue;
      }

      const { focus: a, comparison: c } = byMonth.get(later);
      const { focus: b, comparison: d } = byMonth.get(earlier);
      pairs.push(pair);
      beforeDays += days(earlier);
      afterDays += days(later);
      focusBefore += b;
      focusAfter += a;
      comparisonBefore += d;
      comparisonAfter += c;

      // Empty margins count towards the descriptive totals but have no information
      // on the within-pair contrast. Keep observed zero cells without adding 0.5.
      if (a * d + b * c > 0) {
        const total = a + b + c + d;
        tables.push({ a, b, c, d, r: a * d / total, s: b * c / total,
          p: (a + d) / total, q: (b + c) / total });
      }
    }

    const n = pairs.length;
    function area(before, after) {
      return {
        before: n ? before : null, after: n ? after : null, beforeDays, afterDays,
        rateRatio: before > 0 ? (after / afterDays) / (before / beforeDays) : null,
      };
    }
    const focus = area(focusBefore, focusAfter);
    const comparison = area(comparisonBefore, comparisonAfter);
    const pooledRatio = focus.rateRatio !== null && comparison.rateRatio > 0
      ? focus.rateRatio / comparison.rateRatio : null;

    const fit = estimate(tables);
    const informative = tables.length;
    // Unweighted direction check. A large month can dominate the pooled change.
    // Empty margins contribute no direction, including months with no reports.
    const higher = tables.filter(t => t.r > t.s).length;
    const lower = tables.filter(t => t.r < t.s).length;
    const directions = {higher, lower, equal:informative - higher - lower};
    // Conservative display rules, not a guarantee of nominal interval coverage.
    const sparse = informative < 3 || Math.min(fit.r, fit.s) < 5 ||
      ["a", "b", "c", "d"].some(k => tables.reduce((sum, t) => sum + t[k], 0) < 10);
    return {
      pairs, omitted, n, informative, directions, focus, comparison, pooledRatio,
      ratio: fit.ratio, sparse, interval: sparse ? null : limits(tables, fit),
      leaveOneOut: deletionRange(tables),
    };
  }

  function analyse({ series, eventMonth }) {
    const event = ordinal(eventMonth);
    if (!Array.isArray(series)) throw new TypeError("Expected an array of monthly counts.");
    const byMonth = new Map(), seen = new Set();
    for (const row of series) {
      const index = ordinal(row?.month);
      if (seen.has(index)) throw new RangeError("Duplicate month " + row.month + ".");
      seen.add(index);
      if ([row.focus, row.comparison].some(n => n !== null && !isCount(n))) {
        throw new RangeError("Use non-negative integer counts or null for missing data.");
      }
      if (row.focus !== null && row.comparison !== null) byMonth.set(index, row);
    }

    // Exact calendar offsets, including across gaps. Never reuse the event month.
    // Five pre-event checks avoid sharing month -6 with the seasonal baseline.
    const post = [1, 2, 3, 4, 5, 6].map(i => event + i);
    const pre = [-5, -4, -3, -2, -1].map(i => event + i);
    const priorYear = month => [month - 12, month];
    const seasonal = contrast(byMonth, post.map(priorYear));
    const immediate = contrast(byMonth, post.map(month => [2 * event - month, month]));
    const pretrend = contrast(byMonth, pre.map(priorYear));

    const warnings = [];
    if (seasonal.n < 6) warnings.push("Some year-on-year pairs lie outside coverage or have missing data.");
    if (seasonal.informative < 3) {
      warnings.push("Fewer than three year-on-year pairs inform the comparison.");
    } else if (seasonal.sparse) {
      warnings.push("Counts are too sparse for a year-on-year interval.");
    }
    if (pretrend.informative < 3 || pretrend.ratio === null) {
      warnings.push("There is too little information to check earlier relative changes.");
    }
    if (seasonal.informative >= 3 && seasonal.ratio !== null) {
      const range = seasonal.leaveOneOut;
      if (!range || (range[0] < 1 && range[1] > 1)) {
        warnings.push("Removing one month pair can reverse the comparison or make it unavailable.");
      }
    }
    return { eventMonth, seasonal, immediate, pretrend, warnings };
  }

  const api = { analyse };
  if (typeof globalThis === "object") globalThis.EventStudy = api;
  if (typeof module === "object" && module && module.exports) module.exports = api;
})();
