import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import engine from "../interrogate_engine.js";
import AreaCoverage from "../area_coverage.js";

const data = name => JSON.parse(readFileSync(new URL("../data/" + name, import.meta.url)));
const boundaries = data("uk_pfa_boundaries.geojson");
const health = data("health_bundle.json");
const base = { engine, health, boundaries };
const query = (lat, lng, radius_km = 1, n = 6) => ({
  lat, lng, radius_km, category: "burglary", target_month: "2026-10",
  months: engine.generateMonthRange("2026-10", n)
});
const run = (q, overrides) => AreaCoverage.check({ ...base, query: q, ...overrides });

test("The whole footprint must be covered even where the anchor has no gaps", () => {
  const q = query(53.3042, -1.2002);
  assert.equal(engine.resolvePointToForce(q.lat, q.lng, boundaries).police_uk_id, "derbyshire");
  const r = run(q, { forceId: "derbyshire" });
  assert.deepEqual(r.forces, ["derbyshire", "nottinghamshire", "south-yorkshire"]);
  assert.deepEqual(r.excluded, ["2026-10"]);
  assert.deepEqual(r.included, q.months.slice(0, 5));
  assert.match(r.warnings.join(" "), /Nottinghamshire/);

  for (const radius of [1, 1.609, 1.609344]) {
    const border = run(query(53.4603, -2.4927, radius));
    assert.deepEqual(border.forces, ["cheshire", "greater-manchester"]);
    assert.deepEqual(border.included, []);
  }
});

test("Conflicting centre and neighbourhood assignments are all checked", () => {
  const q = query(53.795378, -1.545118);
  const r = run(q, { forceId: "cheshire", neighbourhood: { force: "nottinghamshire" } });
  assert.deepEqual(r.forces, ["cheshire", "nottinghamshire", "west-yorkshire"]);
  assert.deepEqual(r.excluded, ["2026-10"]);
  assert.match(r.warnings.join(" "), /conflicting/);
  for (const force of ["gmp", "unmapped", ""]) {
    assert.deepEqual(run(q, { neighbourhood: { force } }).included, []);
  }
});

test("Rail changes warn without masking territorial months. Scotland is unsupported", () => {
  const q = query(53.795378, -1.545118, 0.5, 24);
  const r = run(q);
  assert.deepEqual(r.forces, ["west-yorkshire"]);
  assert.deepEqual(r.included, q.months);
  assert.match(r.warnings.join(" "), /Transport Police/);
  assert.deepEqual(run(query(55.9533, -3.1883)).included, []);
  assert.deepEqual(run(query(54.5973, -5.9301)).forces, ["northern-ireland"]);
});

test("Missing audit, unknown centre, incomplete map or malformed shape fails closed", () => {
  const q = query(53.795378, -1.545118);
  for (const opts of [
    { boundaries: null }, { health: null }, { boundaries: { ...boundaries, features: boundaries.features.slice(1) } },
    { boundaries: { features: [{ geometry: { type: "Polygon", coordinates: [[]] } }] } },
    { health: { police_uk: { ...health.police_uk, force_rows: [] } } }
  ]) assert.deepEqual(run(q, opts).excluded, q.months);
  assert.deepEqual(run(query(50, 0)).included, []);
  assert.deepEqual(run(query(53, -1, 0)).included, []);
});

test("Unaudited, unpublished and unrecognised audit cells cannot enter the event series", () => {
  const copy = structuredClone(health);
  const row = copy.police_uk.force_rows.find(r => r.id === "west-yorkshire");
  delete row.by_month["2026-01"];
  row.by_month["2026-02"].s = "unverified";
  const q = { ...query(53.795378, -1.545118), target_month: "2026-11", months: engine.generateMonthRange("2026-11", 26) };
  assert.deepEqual(run(q, { health: copy }).excluded, ["2024-10", "2026-01", "2026-02", "2026-11"]);
});

const box = (w, s, e, n) => [[w,s], [e,s], [e,n], [w,n], [w,s]];
const feature = (id, ...parts) => ({
  properties: { police_uk_id: id },
  geometry: { type: "MultiPolygon", coordinates: parts }
});
const outer = box(-0.1, 51.9, 0.1, 52.1);
const local = feature("derbyshire", [outer]);
const synthetic = (radius, ...extra) => run(query(52, 0, radius), {
  boundaries: { type: "FeatureCollection", features: [local, ...extra] }
});

test("A narrow crossing between query vertices, an enclosed island and a hole", () => {
  // No query vertex sits in the strip, and both ends of each long edge lie outside.
  const strip = box(-0.1, 52.001, 0.1, 52.0011);
  const island = box(0.001, 52.001, 0.002, 52.002);
  for (const radius of [1, 1.609]) {
    const r = synthetic(radius, feature("nottinghamshire", [island]),
      feature("cheshire", [box(2, 53, 3, 54)], [strip]),
      feature("greater-manchester", [outer, box(-0.04, 51.96, 0.04, 52.04)]));
    assert.deepEqual(r.forces, ["cheshire", "derbyshire", "nottinghamshire"]);
    assert.deepEqual(r.excluded, ["2026-10"]);
    assert.deepEqual(synthetic(radius, feature("no-such-force", [strip])).included, []);
  }
});

test("An island between a circle and a custom octagon only changes the circular audit", () => {
  const corner = feature("nottinghamshire", [box(0.0086, 52.0128, 0.0087, 52.0129)]);
  assert.deepEqual(synthetic(1.609, corner).excluded, ["2026-10"]);
  assert.deepEqual(synthetic(1.608, corner).excluded, []);
});

test("Browser global and all six saved examples agree with audited coverage", () => {
  const context = {};
  vm.runInNewContext(readFileSync(new URL("../area_coverage.js", import.meta.url), "utf8"), context);
  for (const f of data("showcase_fixtures_bundle.json").fixtures) {
    const q = query(f.lat, f.lng, 1.609);
    const r = context.AreaCoverage.check({ ...base, query: q, neighbourhood: f.neighbourhood });
    assert.deepEqual([...r.forces], [f.neighbourhood.force]);
    assert.deepEqual([...r.included], f.neighbourhood.force === "greater-manchester" ? [] : q.months);
  }
});
