// Conditional, area-level recurrence screen for the audited Police.uk window.
// The unit is an unordered pair of reports. Several pairs can share a report.
// No identifiers, point coordinates or individual rankings leave this calculation.
(function (root) {
  "use strict";
  const DRAWS = 999;
  const CATEGORIES = new Set([
    "anti-social-behaviour", "bicycle-theft", "burglary", "criminal-damage-arson",
    "drugs", "other-crime", "other-theft", "possession-of-weapons", "public-order",
    "robbery", "shoplifting", "theft-from-the-person", "vehicle-crime", "violent-crime",
  ]);
  const choose2 = n => n * (n - 1) / 2;
  const serial = m => Number(m.slice(0, 4)) * 12 + Number(m.slice(5));

  // Mulberry32 with a fixed seed. Canonical input order keeps results invariant
  // to the ordering of API responses. Used only for Monte Carlo shuffling.
  function generator() {
    let seed = 0x5e1734ad;
    return function random() {
      seed = (seed + 0x6d2b79f5) | 0;
      let x = Math.imul(seed ^ seed >>> 15, 1 | seed);
      x ^= x + Math.imul(x ^ x >>> 7, 61 | x);
      return ((x ^ x >>> 14) >>> 0) / 4294967296;
    };
  }

  function group(incidents, months) {
    const indices = new Map(months.map((m, i) => [m, i]));
    const reports = new Map();
    for (const inc of incidents) {
      if (!indices.has(inc?.month) || !CATEGORIES.has(inc.category)) continue;
      // Names are nonunique and snapped coordinates can pool unrelated sites.
      const raw = inc.street_id ?? inc.location?.street?.id;
      if (typeof raw !== "number" && !(typeof raw === "string" && /^\d+$/.test(raw))) continue;
      const street = Number(raw);
      if (!Number.isSafeInteger(street) || street <= 0) continue;
      const month = indices.get(inc.month);
      const pid = typeof inc.persistent_id === "string" && inc.persistent_id.trim();
      const id = typeof inc.id === "number" || typeof inc.id === "string" ? String(inc.id).trim() : "";
      // Use the same within-month identity rule as the local fetcher. If the
      // same key carries conflicting facts, discard the entire conflicting key.
      const key = pid ? month + ":pid:" + pid : id ? month + ":id:" + id : Symbol();
      const category = inc.category;
      if (!reports.has(key)) reports.set(key, { category, street, month });
      else {
        const old = reports.get(key);
        if (old && (street !== old.street || category !== old.category)) reports.set(key, null);
      }
    }
    const groups = new Map(), populated = new Map(), sites = new Map();
    let used = 0;
    for (const row of reports.values()) {
      if (!row) continue;
      const { street, category, month } = row;
      if (!groups.has(category)) groups.set(category, new Map());
      const rows = groups.get(category);
      if (!rows.has(street)) rows.set(street, new Uint16Array(months.length));
      rows.get(street)[month]++;
      if (!sites.has(street)) sites.set(street, {
        n: 0, soleMonths: 0, observed: [0, 0], removedExpected: [0, 0],
      });
      sites.get(street).n++;
      if (!populated.has(month)) populated.set(month, street);
      else if (populated.get(month) !== street) populated.set(month, null);
      used++;
    }
    for (const street of populated.values()) {
      if (street !== null) sites.get(street).soleMonths++;
    }
    return { groups, populated, sites, used };
  }

  // One stratum per category. Preserve its street totals and its monthly totals.
  // A one-slot gap between nonconsecutive months prevents pairing across gaps.
  function stratum(category, rows, months, slots, tests, windows, deletions) {
    const totals = new Uint16Array(months.length), sizes = [];
    const cells = [];
    for (let i = 0; i < months.length; i++) {
      cells.push({ i, j: i, left: 0, right: 0, pairs: 0, sites: 0 });
      if (slots[i + 1] === slots[i] + 1)
        cells.push({ i, j: i + 1, left: 0, right: 0, pairs: 0, sites: 0 });
    }
    let all = 0, streetPairs = 0;
    for (const counts of rows.values()) {
      let size = 0;
      for (let i = 0; i < counts.length; i++) {
        totals[i] += counts[i];
        size += counts[i];
      }
      all += size;
      if (size < 2) continue;
      sizes.push(size);
      streetPairs += choose2(size);
      for (const cell of cells) {
        const { i, j } = cell;
        const pairs = i === j ? choose2(counts[i]) : counts[i] * counts[j];
        if (pairs === 0) continue;
        cell.sites++;
        cell.pairs += pairs;
        cell.left += counts[i];
        if (i !== j) cell.right += counts[j];
      }
    }
    if (!streetPairs) return null;
    for (const { i, j, left, right, pairs, sites } of cells) {
      const monthPairs = i === j ? choose2(totals[i]) : totals[i] * totals[j];
      // Every within-street pair has probability monthPairs / choose2(all)
      // of falling into this window under conditional exchangeability.
      const expected = streetPairs * (monthPairs / choose2(all));
      const test = tests[i === j ? 0 : 1];
      test.observed += pairs;
      test.expected += expected;
      if (sites >= 3 && left >= 5 && (i === j || right >= 5) && pairs > expected + 1e-8) {
        windows.push({ category, from: months[i], to: months[j], reports: left + right,
          pairs, expected, sites });
      }
    }
    // Recalculate both margins after dropping a point. In mixed searches,
    // changes from all categories sharing the point accumulate on one key.
    // Singleton points affect the margins even though they make no pairs.
    for (const [street, counts] of rows) {
      const d = deletions.get(street);
      const n = counts.reduce((sum, a) => sum + a, 0);
      const after = all - n < 2 ? 0 : (streetPairs - choose2(n)) / choose2(all - n);
      for (const { i, j } of cells) {
        const k = i === j ? 0 : 1;
        const a = totals[i] - counts[i], b = totals[j] - counts[j];
        d.observed[k] += i === j ? choose2(counts[i]) : counts[i] * counts[j];
        const beforePairs = i === j ? choose2(totals[i]) : totals[i] * totals[j];
        const afterPairs = i === j ? choose2(a) : a * b;
        d.removedExpected[k] += streetPairs * (beforePairs / choose2(all)) - after * afterPairs;
      }
    }
    const labels = new Uint8Array(all);
    let k = 0;
    for (let i = 0; i < months.length; i++) {
      labels.fill(slots[i], k, k + totals[i]);
      k += totals[i];
    }
    return { labels, sizes: Uint16Array.from(sizes.sort((a, b) => b - a)) };
  }

  // Descriptive sensitivity only, without additional significance tests.
  // Withhold the whole range if any removal breaches a minimum or yields
  // an undefined ratio, rather than silently omitting the influential point.
  function sensitivity(test, k, sites, used, populated) {
    if (sites.size < 4 || test.p === null) return null;
    let low = Infinity, high = -Infinity;
    for (const d of sites.values()) {
      const expected = test.expected - d.removedExpected[k];
      if (used - d.n < 20 || populated - d.soleMonths < 3 || expected < 1e-8) return null;
      const ratio = (test.observed - d.observed[k]) / expected;
      low = Math.min(low, ratio);
      high = Math.max(high, ratio);
    }
    return [low, high];
  }

  function simulate(strata, tests, length) {
    const random = generator(), counts = new Uint16Array(length);
    const exceed = [0, 0], varied = [false, false];
    for (let b = 0; b < DRAWS; b++) {
      let same = 0, adjacent = 0;
      for (const { labels, sizes } of strata) {
        let k = 0;
        for (let r = 0; r < sizes.length; r++) {
          counts.fill(0);
          // Partial Fisher-Yates. The unallocated labels go to singleton
          // streets, which cannot make a pair. No N-by-N pair matrix.
          const end = k + sizes[r];
          while (k < end) {
            const j = k + Math.floor(random() * (labels.length - k));
            const t = labels[j];
            labels[j] = labels[k];
            labels[k++] = t;
            same += counts[t]++;
            adjacent += counts[t - 1] + counts[t + 1];
          }
        }
      }
      const draw = [same, adjacent];
      for (let i = 0; i < 2; i++) {
        if (draw[i] >= tests[i].observed) exceed[i]++;
        if (draw[i] !== tests[i].observed) varied[i] = true;
      }
    }
    tests.forEach((test, i) => {
      test.ratio = test.expected > 0 ? test.observed / test.expected : null;
      test.p = varied[i] ? (exceed[i] + 1) / (DRAWS + 1) : null;
      test.adjusted = null;
      test.flagged = false;
    });
    // Holm step-down within the two prespecified upper-tail tests. Keep the
    // family at two even when a statistic has no variation and is withheld.
    let previous = 0;
    const ordered = tests.slice().sort((a, b) => (a.p ?? 1) - (b.p ?? 1));
    ordered.forEach((test, i) => {
      if (test.p === null) return;
      previous = Math.min(1, Math.max(previous, (2 - i) * test.p));
      test.adjusted = previous;
      test.flagged = previous <= 0.05 && test.observed > test.expected;
    });
  }

  function review({ incidents, months } = {}) {
    if (!Array.isArray(incidents)) incidents = [];
    const length = incidents.length;
    function withhold(reason, used = 0) {
      return { ok: false, reason, used, excluded: length - used, permutations: 0, tests: [], windows: [] };
    }
    if (length > 15000) return withhold("More than 15,000 reports. Choose a smaller area or a single category.");
    if (!Array.isArray(months) || !months.length || months.length > 60 ||
        !months.every(m => typeof m === "string" && /^\d{4}-(0[1-9]|1[0-2])$/.test(m)))
      return withhold("Use a valid list of audited months, up to 60 months.");
    months = [...new Set(months)].sort();
    const { groups, populated, sites, used } = group(incidents, months);
    if (used < 20 || sites.size < 3 || populated.size < 3)
      return withhold("At least 20 usable reports, three populated months and three published street locations are needed.", used);
    const slots = [1];
    for (let i = 1; i < months.length; i++)
      slots.push(slots[i - 1] + (serial(months[i]) === serial(months[i - 1]) + 1 ? 1 : 2));
    const tests = ["same", "adjacent"].map(key => ({ key, observed: 0, expected: 0 }));
    const windows = [], strata = [];
    for (const category of [...groups.keys()].sort()) {
      const input = stratum(category, groups.get(category), months, slots, tests, windows, sites);
      if (input) strata.push(input);
    }
    if (!strata.length) return withhold("No street location has multiple reports in the same category.", used);
    simulate(strata, tests, slots[slots.length - 1] + 2);
    if (tests.every(t => t.p === null))
      return withhold("Neither pair count varied when months were shuffled within categories.", used);
    tests.forEach((test, k) => {
      test.leaveOneOut = sensitivity(test, k, sites, used, populated.size);
    });
    // Descriptive contributors only. These windows are selected after looking
    // at counts, so no per-window significance or link probability is returned.
    windows.sort((a, b) => (b.pairs - b.expected) - (a.pairs - a.expected));
    return { ok: true, reason: null, used, excluded: length - used, permutations: DRAWS,
      tests, windows: windows.slice(0, 5) };
  }

  const api = { review };
  root.Recurrence = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(globalThis);
