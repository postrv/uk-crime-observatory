/* Check the whole search footprint against the bundled, simplified force map.
 * This checks territorial uploads only. Callers must also mask failed or
 * incomplete local queries. No incident or personal data is required. */
(function (root) {
  "use strict";

  // A force boundary can pass through the area without containing any of
  // its vertices. Clip each boundary segment against the convex query polygon.
  // This also catches an entire small force contained inside the query.
  function touchesOctagon(a, b, ring) {
    let start = 0, end = 1;
    for (let i = 1; i < ring.length; i++) {
      const [x, y] = ring[i - 1], [u, v] = ring[i];
      // The Police.uk query octagon runs clockwise in [longitude, latitude].
      const side = p => (u - x) * (p[1] - y) - (v - y) * (p[0] - x) - 1e-12;
      const s = side(a), t = side(b);
      if (s > 0 && t > 0) return false;
      if (s > 0) start = Math.max(start, s / (s - t));
      if (t > 0) end = Math.min(end, s / (s - t));
      if (start > end) return false;
    }
    return true;
  }

  function boundaryTest(engine, lat, lng, radius) {
    const mile = Math.round(radius * 1000) === 1609;
    const km = mile ? 1.609344 : radius;
    const ring = mile ? null : engine.buildOctagonPolygon(lat, lng, km).geojsonRing;
    // Conservative bounding box for UK latitudes. Only nearby edges need
    // the more expensive segment check.
    const dx = km / 45, dy = km / 100;
    return (a, b) => {
      if (Math.min(a[0], b[0]) > lng + dx || Math.max(a[0], b[0]) < lng - dx ||
          Math.min(a[1], b[1]) > lat + dy || Math.max(a[1], b[1]) < lat - dy) return false;
      if (!mile) return touchesOctagon(a, b, ring);

      // Native one-mile circle. Find the nearest point along the short
      // straight GeoJSON edge, rather than testing distances to its ends.
      const distance = t => engine.haversineKm(lat, lng,
        a[1] + t * (b[1] - a[1]), a[0] + t * (b[0] - a[0]));
      let lo = 0, hi = 1;
      for (let i = 0; i < 48; i++) {
        const third = (hi - lo) / 3;
        if (distance(lo + third) <= distance(hi - third)) hi -= third;
        else lo += third;
      }
      return distance((lo + hi) / 2) <= km + 1e-7;
    };
  }

  function validRing(ring) {
    return Array.isArray(ring) && ring.length >= 4 &&
      ring.every(p => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1])) &&
      ring[0][0] === ring.at(-1)[0] && ring[0][1] === ring.at(-1)[1];
  }

  const validMonth = m => typeof m === "string" && /^\d{4}-(0[1-9]|1[0-2])$/.test(m);
  function check({ query, boundaries, health, engine, neighbourhood, forceId } = {}) {
    const { lat, lng, radius_km: radius, target_month: target } = query || {};
    const months = Array.isArray(query?.months) ? [...new Set(query.months)].sort() : [];
    const forces = new Set(), warnings = [];
    const result = excluded => ({
      included: months.filter(m => !excluded.has(m)),
      excluded: months.filter(m => excluded.has(m)),
      forces: [...forces].sort(), warnings
    });
    const stop = warning => {
      warnings.push(warning);
      return result(new Set(months));
    };
    if (!engine || !Number.isFinite(lat) || lat < 49 || lat > 61.5 ||
        !Number.isFinite(lng) || lng < -9 || lng > 2.5 ||
        !Number.isFinite(radius) || radius < 0.1 || radius > 10 ||
        !validMonth(target) || !months.length || !months.every(m => validMonth(m) && m <= target)) {
      return stop("The search area or reporting period could not be verified.");
    }
    const features = boundaries?.features;
    if (!Array.isArray(features) || !features.length ||
        (boundaries.metadata?.features_count != null && boundaries.metadata.features_count !== features.length)) {
      return stop("The force boundary map is missing or incomplete.");
    }
    const slug = value => engine.normalizeForceRecord(value)?.police_uk_id;
    const touches = boundaryTest(engine, lat, lng, radius);
    const centres = new Set();
    for (const feature of features) {
      const g = feature?.geometry;
      const parts = g?.type === "Polygon" ? [g.coordinates] : g?.type === "MultiPolygon" ? g.coordinates : null;
      if (!Array.isArray(parts) || !parts.length ||
          !parts.every(p => Array.isArray(p) && p.length && p.every(validRing))) {
        return stop("A force boundary could not be checked.");
      }
      const centre = parts.some(p => engine.pointInPolygon(lng, lat, p));
      if (!centre && !parts.some(p => p.some(r => r.some((b, i) => i && touches(r[i - 1], b))))) continue;
      // Prefer a declared Police.uk ID. Never reinterpret an unknown ID
      // as a known force merely because its display name resembles one.
      const id = slug(feature.properties?.police_uk_id ?? feature.properties);
      if (!id || id === "btp") return stop("A boundary has no known territorial force.");
      if (centre) centres.add(id);
      forces.add(id);
    }
    if (!centres.size) return stop("The search centre lies outside the mapped territorial forces.");

    // A neighbourhood lookup can disagree with a simplified boundary. Require
    // coverage in both authorities rather than choosing the more complete one.
    const anchor = slug(forceId);
    for (const raw of [forceId, neighbourhood?.force]) {
      if (raw == null) continue;
      const id = slug(raw);
      if (!id || id === "btp") return stop("The territorial force at the centre could not be verified.");
      forces.add(id);
      if ((!centres.has(id) || (anchor && anchor !== id)) && !warnings.length) {
        warnings.push("The centre has conflicting force assignments. Both are checked.");
      }
    }
    const h = health?.police_uk;
    if (!Array.isArray(h?.force_rows) || !validMonth(h.latest_month) || !Array.isArray(h.months)) {
      return stop("The territorial upload audit is unavailable.");
    }
    const excluded = new Set(months.filter(m => !h.months.includes(m) || m > h.latest_month));
    if (excluded.size) warnings.push("Months outside the published audit window are excluded.");
    if (forces.size > 1) warnings.push("The area may span several forces. Each must have uploaded for a month to count.");
    for (const id of forces) {
      if (id === "police-scotland") return stop("Police Scotland has no territorial street feed on Police.uk.");
      const rows = h.force_rows.filter(r => r?.id === id);
      if (rows.length !== 1) return stop("An intersecting force has no reliable upload audit.");
      const gate = engine.checkDataHealthGate(id, target, health, { months });
      const missing = gate.missing_months_in_window;
      const unaudited = (gate.unaudited_months_in_window || []).filter(m => h.months.includes(m));
      for (const m of [...missing, ...unaudited]) excluded.add(m);
      if (unaudited.length) warnings.push(`${gate.force_name} has unverified months. These are excluded.`);
      if (missing.length) {
        warnings.push(missing.length <= 3
          ? `${gate.force_name} has missing uploads in ${missing.join(", ")}.`
          : `${gate.force_name} has ${missing.length} missing monthly uploads in the period.`);
      }
    }
    const rail = h.force_rows.find(r => r?.id === "btp");
    const states = months.filter(m => !excluded.has(m)).map(m => rail?.by_month?.[m]?.s);
    if (states.includes("missing") && states.some(s => s && s !== "missing")) {
      warnings.push("British Transport Police coverage changes during this period. Check comparisons near rail stations.");
    }
    return result(excluded);
  }

  root.AreaCoverage = { check };
  if (typeof module === "object" && module.exports) module.exports = root.AreaCoverage;
})(globalThis);
