import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

import InterrogatorDefault, {
  ENGINE_VERSION,
  PROXIMITY_GUARDRAIL_NOTICE,
  DISCRETIZATION_CAVEAT,
  COURT_BLACKOUT_CAVEAT,
  OUTCOME_BUCKETS,
  haversineKm,
  haversineMeters,
  pointInRing,
  pointInPolygon,
  resolvePointToForce,
  validatePostcode,
  lookupPostcode,
  checkDataHealthGate,
  buildOctagonPolygon,
  fetchLocalCrimeWindow,
  analyzeSpatial,
  computeGini,
  computeMinDetectableIRR,
  analyzeTemporal,
  classifyPoliceUkOutcome,
  lookupForceBenchmark,
  exactBinomialTest,
  exactOneSamplePoissonP,
  fisherExactTest2x2,
  clopperPearsonCI,
  analyzeOutcomes,
  analyzeProximityAndSensitivity,
  analyzeAoristic,
  computeEvidentialVoI,
  resolveRecommendedFOI,
  buildStatisticalDossier,
  runShowcaseFixture,
  dossierToMarkdown,
  generateMonthRange,
  monthsBetween,
} from "../interrogate_engine.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SITE_DIR = path.resolve(__dirname, "..");
const OBS_ROOT = path.resolve(SITE_DIR, "..");

function loadObsJson(relPath) {
  return JSON.parse(fs.readFileSync(path.join(OBS_ROOT, relPath), "utf8"));
}

// ============================================================================
// 1. Universal Module & Self-Hosted Leaflet 1.9.4 Integrity
// ============================================================================

test("Universal export: ESM named, default, globalThis & classic browser <script> VM attachment", () => {
  assert.equal(ENGINE_VERSION, "0.2.0");
  assert.equal(typeof InterrogatorDefault.buildStatisticalDossier, "function");
  assert.equal(InterrogatorDefault.analyzeSpatial, analyzeSpatial);
  assert.ok(globalThis.UKCrimeInterrogator, "globalThis.UKCrimeInterrogator must be attached");
  assert.equal(globalThis.UKCrimeInterrogator.ENGINE_VERSION, "0.2.0");
  assert.equal(globalThis.UKCrimeInterrogator.resolvePointToForce, resolvePointToForce);

  // Classic browser <script src="./interrogate_engine.js"> simulation (no module/exports)
  const src = fs.readFileSync(path.join(SITE_DIR, "interrogate_engine.js"), "utf8");
  const win = {};
  win.window = win;
  win.globalThis = win;
  vm.runInNewContext(src, win);
  assert.ok(win.UKCrimeInterrogator, "Browser window.UKCrimeInterrogator must be defined");
  assert.equal(win.UKCrimeInterrogator.ENGINE_VERSION, "0.2.0");
  assert.equal(typeof win.UKCrimeInterrogator.runShowcaseFixture, "function");
  assert.equal(typeof win.UKCrimeInterrogator.dossierToMarkdown, "function");
  assert.equal(win.UKCrimeInterrogator.haversineKm(51.5, -0.1, 51.5, -0.1), 0);
});

test("Bundled Leaflet 1.9.4 files match official SHA-256 manifest", () => {
  const vendorDir = path.join(SITE_DIR, "vendor", "leaflet");
  const manifest = JSON.parse(fs.readFileSync(path.join(vendorDir, "MANIFEST.json"), "utf8"));
  assert.equal(manifest.version, "1.9.4");
  assert.equal(manifest.license, "BSD-2-Clause");
  for (const [relFile, meta] of Object.entries(manifest.files)) {
    const abs = path.join(vendorDir, relFile);
    assert.ok(fs.existsSync(abs), `Missing vendored Leaflet asset: ${relFile}`);
    const hash = crypto.createHash("sha256").update(fs.readFileSync(abs)).digest("hex");
    assert.equal(hash, meta.sha256, `SHA-256 mismatch for ${relFile}`);
  }
  const jsHead = fs.readFileSync(path.join(vendorDir, "leaflet.js"), "utf8").slice(0, 200);
  assert.match(jsHead, /Leaflet 1\.9\.4/);
});

// ============================================================================
// 2. Section A: Haversine, Point-in-Polygon, Postcode & Data-Health Gate
// ============================================================================

test("Haversine distance accuracy (London–Edinburgh, 1 deg meridian, zero, invalid)", () => {
  assert.equal(haversineKm(51.5, -0.1, 51.5, -0.1), 0);
  assert.equal(haversineMeters(51.5, -0.1, 51.5, -0.1), 0);
  // 1 degree of latitude on IUGG sphere ~ 111.195 km
  const degLat = haversineKm(50, 0, 51, 0);
  assert.ok(Math.abs(degLat - 111.195) < 0.02, `Expected ~111.195 km, got ${degLat}`);
  // Westminster to Edinburgh Castle ~ 534 km
  const lonEdi = haversineKm(51.501, -0.141, 55.9486, -3.1999);
  assert.ok(lonEdi > 530 && lonEdi < 538, `Expected ~534 km, got ${lonEdi}`);
  assert.ok(Number.isNaN(haversineKm("bad", 0, 51, 0)));
});

test("Ray-casting point-in-polygon supports Polygon holes, MultiPolygon & enclave precedence", () => {
  // Outer square [0,0]..[10,10] with hole [3,3]..[7,7]
  const outer = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]];
  const hole = [[3, 3], [7, 3], [7, 7], [3, 7], [3, 3]];
  assert.equal(pointInRing(5, 5, outer), true);
  assert.equal(pointInPolygon(1, 1, [outer, hole]), true);
  assert.equal(pointInPolygon(5, 5, [outer, hole]), false, "Point inside hole must be excluded");
  assert.equal(pointInPolygon(12, 5, [outer, hole]), false);

  // Enclave precedence: inner polygon inside outer polygon without hole
  const syntheticGeo = {
    type: "FeatureCollection",
    features: [
      {
        type: "Feature",
        properties: { force_name: "Metropolitan Police", police_uk_id: "metropolitan" },
        geometry: { type: "Polygon", coordinates: [outer] },
      },
      {
        type: "Feature",
        properties: { force_name: "London, City of", police_uk_id: "city-of-london" },
        geometry: {
          type: "MultiPolygon",
          coordinates: [[[[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]]],
        },
      },
    ],
  };
  const innerHit = resolvePointToForce(5, 5, syntheticGeo);
  assert.equal(innerHit.matched, true);
  assert.equal(innerHit.force_name, "London, City of");
  const outerHit = resolvePointToForce(1, 1, syntheticGeo);
  assert.equal(outerHit.force_name, "Metropolitan Police");
  const miss = resolvePointToForce(15, 15, syntheticGeo);
  assert.equal(miss.matched, false);
});

test("Real ONS uk_pfa_boundaries.geojson resolves all UK nations & City of London enclave", () => {
  const geo = loadObsJson("data/uk_pfa_boundaries.geojson");
  assert.equal(geo.features.length, 45);

  const checks = [
    { label: "Westminster", lat: 51.5152, lng: -0.1419, force: "Metropolitan Police", id: "metropolitan", wdtk: "the_met" },
    { label: "City of London (Bank)", lat: 51.5136, lng: -0.0886, force: "London, City of", id: "city-of-london", wdtk: "city_of_london_police", suppress: true },
    { label: "Manchester Piccadilly", lat: 53.4774, lng: -2.2309, force: "Greater Manchester", id: "greater-manchester", wdtk: "gmp" },
    { label: "Birmingham Digbeth", lat: 52.476, lng: -1.8895, force: "West Midlands", id: "west-midlands", wdtk: "wmp" },
    { label: "Leeds Centre", lat: 53.7997, lng: -1.5492, force: "West Yorkshire", id: "west-yorkshire", wdtk: "west_yorkshire_police" },
    { label: "Bristol Broadmead", lat: 51.4584, lng: -2.5879, force: "Avon and Somerset", id: "avon-and-somerset", wdtk: "avon_and_somerset_police" },
    { label: "Newcastle Centre", lat: 54.9738, lng: -1.6132, force: "Northumbria", id: "northumbria", wdtk: "northumbria_police" },
    { label: "Cardiff", lat: 51.4816, lng: -3.1791, force: "South Wales", id: "south-wales", wdtk: "south_wales_police" },
    { label: "Edinburgh (Scotland)", lat: 55.9533, lng: -3.1883, force: "Police Scotland", id: null, wdtk: "police_scotland", jur: "Scotland" },
    { label: "Belfast (NI)", lat: 54.5973, lng: -5.9301, force: "Police Service of Northern Ireland", id: "northern-ireland", wdtk: "psni", jur: "Northern Ireland" },
  ];

  for (const c of checks) {
    const res = resolvePointToForce(c.lat, c.lng, geo);
    assert.equal(res.matched, true, `${c.label} should match`);
    assert.equal(res.force_name, c.force, `${c.label} force mismatch`);
    assert.equal(res.police_uk_id, c.id, `${c.label} police_uk_id mismatch`);
    assert.equal(res.wdtk_slug, c.wdtk, `${c.label} wdtk_slug mismatch`);
    if (c.jur) assert.equal(res.jurisdiction, c.jur);
    if (c.suppress) assert.equal(res.suppress_per_capita_default, true);
  }

  // Outside UK (Paris) must not match
  const paris = resolvePointToForce(48.8566, 2.3522, geo);
  assert.equal(paris.matched, false);
});

test("UK Postcode validation and lookupPostcode (200, 404, invalid, network error)", async () => {
  assert.equal(validatePostcode("  sw1a1aa ").valid, true);
  assert.equal(validatePostcode("sw1a1aa").normalized, "SW1A 1AA");
  assert.equal(validatePostcode("GIR 0AA").valid, true);
  assert.equal(validatePostcode("INVALID").valid, false);
  assert.equal(validatePostcode("12345").valid, false);

  const okRes = await lookupPostcode("w1b 3ag", {
    fetchImpl: async (url) => {
      assert.match(url, /postcodes\.io\/postcodes\/W1B3AG$/);
      return {
        ok: true,
        status: 200,
        json: async () => ({
          status: 200,
          result: {
            postcode: "W1B 3AG",
            latitude: 51.5152,
            longitude: -0.1419,
            country: "England",
            region: "London",
            admin_district: "Westminster",
            pfa: "Metropolitan Police",
          },
        }),
      };
    },
  });
  assert.equal(okRes.ok, true);
  assert.equal(okRes.lat, 51.5152);
  assert.equal(okRes.police_uk_id, "metropolitan");

  const notFound = await lookupPostcode("SW1A 1AA", {
    fetchImpl: async () => ({
      ok: false,
      status: 404,
      json: async () => ({ status: 404, error: "Postcode not found" }),
    }),
  });
  assert.equal(notFound.ok, false);
  assert.equal(notFound.status, 404);

  const badInput = await lookupPostcode("NOT_A_PC");
  assert.equal(badInput.ok, false);
  assert.equal(badInput.status, 400);

  const netErr = await lookupPostcode("M1 2PB", {
    fetchImpl: async () => {
      throw new Error("DNS failure");
    },
  });
  assert.equal(netErr.ok, false);
  assert.match(netErr.error, /DNS failure/);
});

test("Data-Health Gate flags GMP blackout, BTP, Notts gap, Police Scotland & works on both raw and slim bundles", () => {
  const rawHealth = loadObsJson("data/police_uk_health.json");
  const slimHealth = loadObsJson("site/data/health_bundle.json");
  const win6 = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"];

  for (const [label, bundle] of [
    ["raw police_uk_health.json", rawHealth],
    ["slim health_bundle.json", slimHealth],
  ]) {
    // GMP: 24/24 missing -> critical BLACKOUT_MISSING
    const gmp = checkDataHealthGate("greater-manchester", "2026-10", bundle, { months: win6 });
    assert.equal(gmp.status, "BLACKOUT_MISSING", `${label} GMP status`);
    assert.equal(gmp.severity, "critical");
    assert.equal(gmp.allow_zero_crime_interpretation, false);
    assert.equal(gmp.missing_count_24m, 24);
    assert.equal(gmp.missing_months_in_window.length, 6);

    // BTP: 20/24 missing -> critical BLACKOUT_MISSING
    const btp = checkDataHealthGate("btp", "2026-10", bundle, { months: win6 });
    assert.equal(btp.status, "BLACKOUT_MISSING", `${label} BTP status`);
    assert.equal(btp.allow_zero_crime_interpretation, false);

    // Nottinghamshire: missing 2026-10 specifically
    const nottsOct = checkDataHealthGate("nottinghamshire", "2026-10", bundle, { months: win6 });
    assert.equal(nottsOct.status, "TARGET_MONTH_MISSING", `${label} Notts Oct`);
    assert.equal(nottsOct.allow_zero_crime_interpretation, false);
    assert.deepEqual(nottsOct.missing_months_in_window, ["2026-10"]);

    // Metropolitan Police: clean uploads
    const met = checkDataHealthGate("metropolitan", "2026-10", bundle, { months: win6 });
    assert.equal(met.status, "OK", `${label} Met status`);
    assert.equal(met.allow_zero_crime_interpretation, true);

    // Police Scotland: excluded jurisdiction
    const scot = checkDataHealthGate("Police Scotland", "2026-10", bundle, { months: win6 });
    assert.equal(scot.status, "UNSUPPORTED_JURISDICTION", `${label} Scotland`);
    assert.equal(scot.allow_zero_crime_interpretation, false);

    // Unpublished future month
    const future = checkDataHealthGate("metropolitan", "2027-02", bundle, { months: ["2027-02"] });
    assert.equal(future.status, "NOT_YET_PUBLISHED", `${label} future month`);
    assert.equal(future.allow_zero_crime_interpretation, false);

    // Devon & Cornwall known issue caveat surfaced
    const dc = checkDataHealthGate("devon-and-cornwall", "2026-10", bundle, { months: ["2026-10"] });
    assert.ok(dc.caveats.some((c) => /Devon and Cornwall/i.test(c)));
  }
});

// ============================================================================
// 3. Section B: Octagon Polygon & Throttled Multi-Month Fetcher
// ============================================================================

test("buildOctagonPolygon produces exact 8 spherical vertices and Police.uk poly= string", () => {
  for (const r of [0.5, 1.0, 2.0, 3.0]) {
    const poly = buildOctagonPolygon(51.5152, -0.1419, r);
    assert.equal(poly.vertices.length, 8);
    assert.equal(poly.geojsonRing.length, 9);
    assert.deepEqual(poly.geojsonRing[0], poly.geojsonRing[8]);
    const pairs = poly.polyParam.split(":");
    assert.equal(pairs.length, 8);
    for (const v of poly.vertices) {
      const d = haversineKm(51.5152, -0.1419, v.lat, v.lng);
      assert.ok(Math.abs(d - r) < 0.005, `Vertex distance ${d} km != radius ${r} km`);
    }
    const expectedArea = 2 * Math.SQRT2 * r * r;
    assert.ok(Math.abs(poly.area_km2 - expectedArea) < 1e-4);
  }
});

test("fetchLocalCrimeWindow enforces <=3 concurrency, retries 429, reports partial 503 failure & supports AbortSignal", async () => {
  let inFlight = 0;
  let peakInFlight = 0;
  let retryHits = 0;
  const progressEvents = [];

  const mockFetch = async (url) => {
    inFlight += 1;
    if (inFlight > peakInFlight) peakInFlight = inFlight;
    await new Promise((r) => setTimeout(r, 10));
    inFlight -= 1;

    if (url.includes("locate-neighbourhood")) {
      return { ok: true, status: 200, json: async () => ({ force: "metropolitan", neighbourhood: "E05013806" }) };
    }
    if (url.includes("crimes-street/burglary") && url.includes("date=2026-08") && retryHits === 0) {
      retryHits += 1;
      return { ok: false, status: 429, headers: new Map([["retry-after", "0.02"]]) };
    }
    if (url.includes("crimes-street/all-crime") && url.includes("date=2026-10")) {
      return { ok: false, status: 503, json: async () => ({}) };
    }
    const m = /date=(\d{4}-\d{2})/.exec(url)[1];
    const isAll = url.includes("all-crime");
    return {
      ok: true,
      status: 200,
      json: async () => [
        {
          id: Number(`${m.replace("-", "")}${isAll ? 2 : 1}`),
          category: isAll ? "shoplifting" : "burglary",
          month: m,
          location: { latitude: "51.5152", longitude: "-0.1419", street: { id: 101, name: "On or near High Street" } },
          outcome_status: { category: "Investigation complete; no suspect identified", date: m },
        },
      ],
    };
  };

  const out = await fetchLocalCrimeWindow({
    lat: 51.5152,
    lng: -0.1419,
    category: "burglary",
    months: ["2026-08", "2026-09", "2026-10"],
    radiusKm: 1.0,
    spacingMs: 5,
    maxConcurrent: 3,
    fetchImpl: mockFetch,
    onProgress: (ev) => progressEvents.push(ev),
  });

  assert.ok(peakInFlight <= 3, `Expected peak concurrency <= 3, got ${peakInFlight}`);
  assert.equal(retryHits, 1, "Should have retried HTTP 429 once");
  assert.equal(out.neighbourhood.force, "metropolitan");
  assert.equal(out.target_incidents.length, 3);
  assert.deepEqual(out.succeeded_months, ["2026-08", "2026-09", "2026-10"]);
  assert.equal(out.partial_failure, true);
  assert.deepEqual(out.all_crime_failed_months, ["2026-10"]);
  assert.equal(out.failures.length, 1);
  assert.equal(out.failures[0].status, 503);
  assert.equal(progressEvents.length, 7); // 1 neighbourhood + 3 target + 3 all-crime

  // AbortSignal cancellation test
  const ac = new AbortController();
  ac.abort();
  await assert.rejects(
    fetchLocalCrimeWindow({
      lat: 51.5152,
      lng: -0.1419,
      category: "burglary",
      months: ["2026-10"],
      signal: ac.signal,
      fetchImpl: mockFetch,
    }),
    (err) => err && err.name === "AbortError"
  );
});

// ============================================================================
// 4. Section C: Spatial Point-Process (Clark–Evans R) & Repeat-Location Gini
// ============================================================================

test("Gini coefficient mathematical edge cases & exact closed-form values", () => {
  assert.equal(computeGini([]), null);
  assert.equal(computeGini([10]), 0);
  assert.equal(computeGini([5, 5, 5, 5]), 0);
  // [0, 0, 0, 10] -> G = 1 - 1/4 = 0.75
  assert.ok(Math.abs(computeGini([0, 0, 0, 10]) - 0.75) < 1e-12);
  // [1, 2, 3, 4] -> sum(i)=10, weighted = (-3*1 - 1*2 + 1*3 + 3*4)=10 -> 10/(4*10)=0.25
  assert.ok(Math.abs(computeGini([4, 1, 3, 2]) - 0.25) < 1e-12);
});

test("analyzeSpatial detects clustering vs regularity, bands, zero-ties & Top-8 hotspots", () => {
  const anchor = { lat: 51.5, lng: -0.1 };

  // Tightly clustered synthetic incidents across 10 streets (1 dominant street with 41 incidents, 9 streets with 1 each)
  const clustered = [];
  for (let i = 0; i < 41; i++) {
    clustered.push({
      id: i + 1,
      month: "2026-10",
      location: { latitude: "51.5005", longitude: "-0.1000", street: { id: 1, name: "On or near Station Rd" } },
      outcome_status: { category: i < 35 ? "Investigation complete; no suspect identified" : "Under investigation" },
    });
  }
  const offsets = [0.001, 0.002, 0.003, 0.004, 0.006, 0.008, 0.011, 0.014, 0.018];
  offsets.forEach((off, idx) => {
    clustered.push({
      id: 100 + idx,
      month: "2026-10",
      location: { latitude: String(51.5 + off), longitude: "-0.1000", street: { id: idx + 2, name: `Street ${idx + 2}` } },
      outcome_status: { category: "Awaiting court outcome" },
    });
  });

  const sp = analyzeSpatial(clustered, anchor, { radiusKm: 2.0 });
  assert.equal(sp.n_total, 50);
  assert.equal(sp.n_geolocated, 50);
  assert.equal(sp.concentration.unique_streets, 10);
  assert.equal(sp.concentration.top_10pct_street_count, 1);
  assert.equal(sp.concentration.top_10pct_streets_share_pct, 82); // 41/50 = 82%
  assert.ok(sp.concentration.gini > 0.7, `Expected high Gini > 0.7, got ${sp.concentration.gini}`);
  assert.ok(sp.clark_evans.R < 0.4, `Expected clustered R < 0.4, got ${sp.clark_evans.R}`);
  assert.equal(sp.clark_evans.z_score, null);
  assert.equal(sp.clark_evans.p_value, null, "Continuous CSR p-values are invalid for snapped locations");
  assert.equal(sp.clark_evans.zero_distance_ties_count, 41);
  assert.equal(sp.clark_evans.discretization_caveat, DISCRETIZATION_CAVEAT);
  assert.equal(sp.top_hotspots.length, 8);
  assert.equal(sp.top_hotspots[0].street_id, 1);
  assert.equal(sp.top_hotspots[0].count, 41);
  assert.ok(Math.abs(sp.top_hotspots[0].no_suspect_rate_pct - (100 * 35) / 41) < 0.05);
  assert.equal(sp.distance_bands.reduce((a, b) => a + b.count, 0), 50);

  // Regular lattice points -> R > 1.5 (dispersed relative to CSR)
  const regular = [];
  let rid = 1;
  for (let gx = 0; gx < 5; gx++) {
    for (let gy = 0; gy < 5; gy++) {
      regular.push({
        id: rid++,
        lat: 51.5 + gy * 0.0045, // ~0.5 km spacing
        lng: -0.1 + gx * 0.0072, // ~0.5 km spacing at lat 51.5
        street_id: rid,
        street_name: `Grid ${gx}-${gy}`,
      });
    }
  }
  // 5x5 grid with 0.5 km spacing covers 2.5 x 2.5 = 6.25 km^2
  const spReg = analyzeSpatial(regular, anchor, { studyAreaKm2: 6.25 });
  assert.ok(spReg.clark_evans.R > 1.7, `Expected lattice R ~ 2.0, got ${spReg.clark_evans.R}`);
  assert.equal(spReg.clark_evans.z_score, null);
  assert.equal(spReg.clark_evans.p_value, null);
});

// ============================================================================
// 5. Section D: Temporal IRR, Overdispersion NB2 CI, CUSUM & Small-n Power
// ============================================================================

test("analyzeTemporal computes exact Poisson p, wider NB2 CI under overdispersion, CUSUM & small-n warning", () => {
  const months = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"];

  // Case 1: Equidispersed baseline [20,20,20,20,20] vs target 40 -> IRR = 2.0, phi = 0 -> phiEff = 1
  const eqSeries = months.map((m, i) => ({ month: m, count: i === 5 ? 40 : 20 }));
  const tEq = analyzeTemporal(eqSeries, months, "2026-10");
  assert.equal(tEq.irr, 2);
  assert.equal(tEq.dispersion_phi, 0);
  assert.equal(tEq.overdispersed, false);
  // Conditional exact Poisson test: Binom(40, 140, 1/6)
  const expectedP = exactBinomialTest(40, 140, 1 / 6).p_value;
  assert.ok(Math.abs(tEq.poisson_p_value - expectedP) < 1e-12);
  assert.ok(tEq.poisson_p_value < 0.001);
  // When phi <= 1, NB2 CI equals Poisson CI
  assert.deepEqual(tEq.nb2_ci95, tEq.poisson_ci95);
  assert.equal(tEq.power.small_n_warning, false);

  // Case 2: Strongly overdispersed baseline [5, 35, 10, 30, 20] (mean=20, var=162.5, phi=8.125) vs target 40
  const odCounts = [5, 35, 10, 30, 20, 40];
  const odSeries = months.map((m, i) => ({ month: m, count: odCounts[i] }));
  const tOd = analyzeTemporal(odSeries, months, "2026-10");
  assert.equal(tOd.irr, 2);
  assert.ok(Math.abs(tOd.dispersion_phi - 8.125) < 1e-3);
  assert.equal(tOd.overdispersed, true);
  assert.ok(tOd.nb2_ci95[0] < tOd.poisson_ci95[0], "NB2 lower CI must widen below Poisson lower CI");
  assert.ok(tOd.nb2_ci95[1] > tOd.poisson_ci95[1], "NB2 upper CI must widen above Poisson upper CI");
  assert.ok(tOd.nb2_p_value > tOd.poisson_p_value, "Overdispersed p-value must be more conservative");

  // Case 3: Small-n counts trigger power warning with MDIRR80 > 2.5
  const smallCounts = [1, 2, 1, 2, 1, 4];
  const tSmall = analyzeTemporal(months.map((m, i) => ({ month: m, count: smallCounts[i] })), months, "2026-10");
  assert.equal(tSmall.power.small_n_warning, true);
  assert.ok(tSmall.power.min_detectable_irr_80 > 2.5);
  assert.match(tSmall.power.warning_message, /Small-n power warning/i);

  // Case 4: Zero target count never produces NaN
  const zeroSeries = months.map((m, i) => ({ month: m, count: i === 5 ? 0 : 20 }));
  const tZero = analyzeTemporal(zeroSeries, months, "2026-10");
  assert.equal(tZero.irr, 0);
  assert.equal(tZero.poisson_ci95[0], 0);
  assert.ok(Number.isFinite(tZero.poisson_ci95[1]) && tZero.poisson_ci95[1] > 0);
  assert.ok(Number.isFinite(tZero.nb2_ci95[1]));

  // Case 5: Sustained upward shift triggers CUSUM alert (>= 4.0)
  const driftMonths = generateMonthRange("2026-10", 8);
  const driftCounts = [10, 10, 10, 10, 22, 24, 26, 28];
  const tDrift = analyzeTemporal(driftMonths.map((m, i) => ({ month: m, count: driftCounts[i] })), driftMonths, "2026-10");
  assert.ok(tDrift.cusum.cusum_z > 4.0, `Expected CUSUM alert z > 4, got ${tDrift.cusum.cusum_z}`);
  assert.equal(tDrift.cusum.alert, true);

  // Check helper functions
  assert.deepEqual(generateMonthRange("2026-02", 4), ["2025-11", "2025-12", "2026-01", "2026-02"]);
  assert.equal(monthsBetween("2026-05", "2026-10"), 5);
  assert.ok(computeMinDetectableIRR(100, 5, 1) < computeMinDetectableIRR(5, 5, 1));
  assert.ok(exactOneSamplePoissonP(10, 10) > 0.9);
});

// ============================================================================
// 6. Section E: Exact Binomial, Fisher Exact, Outcome Buckets & Survival S(m)
// ============================================================================

test("Exact Binomial, Clopper-Pearson CI & Fisher 2x2 match analytical benchmarks", () => {
  // Exact Binomial: k=8, n=10, p0=0.5 -> p = 2 * (1 + 10 + 45) / 1024 = 0.109375
  const bt = exactBinomialTest(8, 10, 0.5);
  assert.ok(Math.abs(bt.p_value - 0.109375) < 1e-10, `Expected 0.109375, got ${bt.p_value}`);
  // Clopper-Pearson 95% CI for 8/10: [0.4439045, 0.9747893]
  const cp = clopperPearsonCI(8, 10, 0.05);
  assert.ok(Math.abs(cp.low - 0.4439045) < 1e-4, `Expected ~0.4439, got ${cp.low}`);
  assert.ok(Math.abs(cp.high - 0.9747893) < 1e-4, `Expected ~0.9748, got ${cp.high}`);

  // Fisher Exact 2x2: classic [[1, 9], [11, 3]] -> exact two-sided p = 0.002759456185...
  const fe = fisherExactTest2x2(1, 9, 11, 3);
  assert.ok(Math.abs(fe.p_value - 0.002759456185226761) < 1e-10, `Expected 0.002759456, got ${fe.p_value}`);
  assert.ok(Math.abs(fe.odds_ratio - (1 * 3) / (9 * 11)) < 1e-10);

  // Symmetric 2x2 table -> p = 1.0
  const feSym = fisherExactTest2x2(10, 10, 10, 10);
  assert.ok(Math.abs(feSym.p_value - 1.0) < 1e-10);
});

test("Outcome labels, ASB exclusions, descriptive benchmark and crime-month cohorts", () => {
  assert.equal(classifyPoliceUkOutcome({ category: "Investigation complete; no suspect identified" }), "No suspect identified");
  assert.equal(classifyPoliceUkOutcome({ category: "Unable to prosecute suspect" }), "Unable to prosecute");
  assert.equal(classifyPoliceUkOutcome({ category: "Under investigation" }), "Under investigation");
  assert.equal(classifyPoliceUkOutcome({ category: "Awaiting court outcome" }), "Awaiting court / Formal");
  assert.equal(classifyPoliceUkOutcome({ category: "Offender given a caution" }), "Out-of-court disposal");
  assert.equal(classifyPoliceUkOutcome(null), "Other / No outcome recorded");
  assert.equal(OUTCOME_BUCKETS.length, 6);

  // Build 40 burglary incidents across 2026-08..2026-10: older months mostly closed, latest month mostly open
  const target = [];
  for (let i = 0; i < 20; i++) {
    target.push({
      id: i + 1,
      category: "burglary",
      month: "2026-08",
      outcome_status: { category: i < 18 ? "Investigation complete; no suspect identified" : "Under investigation" },
    });
  }
  for (let i = 0; i < 20; i++) {
    target.push({
      id: 100 + i,
      category: "burglary",
      month: "2026-10",
      outcome_status: { category: i < 14 ? "Under investigation" : "Investigation complete; no suspect identified" },
    });
  }
  // Matched-control all-crime includes 20 shoplifting (high formal, low no-suspect) + 15 ASB (must be excluded!)
  const allInc = [
    ...target,
    ...Array.from({ length: 20 }, (_, i) => ({
      id: 200 + i,
      category: "shoplifting",
      month: "2026-08",
      outcome_status: { category: i < 12 ? "Awaiting court outcome" : "Investigation complete; no suspect identified" },
    })),
    ...Array.from({ length: 15 }, (_, i) => ({
      id: 300 + i,
      category: "anti-social-behaviour",
      month: "2026-08",
      outcome_status: null,
    })),
  ];

  // Lookup real v0.2 all_crime_outcomes.json benchmark for Dorset All burglary
  const aco = loadObsJson("data/all_crime_outcomes/all_crime_outcomes.json");
  const bench = lookupForceBenchmark("Dorset", "burglary", aco, "June 2026");
  assert.ok(bench, "Must resolve Dorset burglary from v0.2 all_crime_outcomes.json");
  assert.equal(bench.force_name, "Dorset");
  assert.equal(bench.offence_name, "All burglary");
  assert.ok(Math.abs(bench.no_suspect_pct - 74.41) < 0.1, `Expected Dorset All burglary ~74.41%, got ${bench.no_suspect_pct}`);

  // Also verify v0.1 outcomes_bundle.json adapter parity
  const v1Bundle = loadObsJson("site/data/outcomes_bundle.json");
  const benchV1 = lookupForceBenchmark("dorset", "burglary", v1Bundle, "June 2026");
  assert.ok(benchV1);
  assert.ok(Math.abs(benchV1.no_suspect_pct - bench.no_suspect_pct) < 0.1);

  const oc = analyzeOutcomes(target, allInc, bench, { referenceMonth: "2026-10", targetCategory: "burglary" });
  assert.equal(oc.summary.n, 40);
  assert.equal(oc.benchmark_test.observed_k, 24); // 18 + 6
  assert.equal(oc.benchmark_test.n, 40);
  assert.equal(oc.matched_control.control_n, 20, "Must exclude all 15 ASB records from matched control");
  assert.equal(oc.matched_control.excluded_asb_count, 15);
  assert.ok(oc.matched_control.formal.p_value < 0.001, "Formal rate 0% vs 60% must be highly significant");
  // Independent crime months: m=1 (2026-10) = 14/20 = 70% open; m=3 (2026-08) = 2/20 = 10% open
  const m1 = oc.survival_curve.points.find((p) => p.age_months === 1);
  const m3 = oc.survival_curve.points.find((p) => p.age_months === 3);
  assert.equal(m1.survival_pct, 70);
  assert.equal(m3.survival_pct, 10);
  assert.ok(oc.caveats.includes(COURT_BLACKOUT_CAVEAT));
});

// ============================================================================
// 7. Section F: Exploratory Proximity & Specification-Curve Sensitivity
// ============================================================================

test("analyzeProximityAndSensitivity validates exact kernel, full 18-config & 12-config stability & mandatory guardrail", () => {
  const anchor = { id: 1, lat: 51.5, lng: -0.1, month: "2026-10", category: "burglary", street_id: 100 };
  const incidents = [
    anchor, // must be excluded when anchoring on incident id=1
    // Clear #1 neighbour: exact same street, same month
    { id: 2, lat: 51.5, lng: -0.1, month: "2026-10", category: "burglary", street_id: 100, street_name: "Anchor St" },
    // Very close, 1 month prior
    { id: 3, lat: 51.5005, lng: -0.1, month: "2026-09", category: "burglary", street_id: 101, street_name: "Next St" },
    // Distant, 5 months prior
    { id: 4, lat: 51.52, lng: -0.12, month: "2026-05", category: "burglary", street_id: 102, street_name: "Far Rd" },
    { id: 5, lat: 51.501, lng: -0.101, month: "2026-10", category: "burglary", street_id: 103, street_name: "Close Ave" },
    { id: 6, lat: 51.502, lng: -0.102, month: "2026-09", category: "burglary", street_id: 104, street_name: "Mid Ln" },
    { id: 7, lat: 51.515, lng: -0.115, month: "2026-06", category: "burglary", street_id: 105, street_name: "Outer Way" },
  ];

  // Default full-factorial 3x3x2 = 18 configs
  const full = analyzeProximityAndSensitivity(anchor, incidents);
  assert.equal(full.n_candidates, 6, "Anchor incident itself must be excluded");
  assert.equal(full.n_configs, 18);
  assert.equal(full.guardrail_notice, PROXIMITY_GUARDRAIL_NOTICE);
  const top1 = full.top_neighbours[0];
  assert.equal(top1.id, 2);
  assert.equal(top1.top5_count, 18);
  assert.equal(top1.top5_stability_label, "18/18");
  assert.equal(top1.median_rank, 1);
  assert.deepEqual(top1.rank_range, [1, 1]);
  // Exact baseline score at d=0, dt=0, same_street=true, w_street=0.25 => exp(0)*exp(0) + 0.25 = 1.25
  assert.equal(top1.baseline_score, 1.25);

  // Custom 12-config grid (sigmaD: 3 x sigmaT: 2 x wStreet: 2 = 12)
  const spec12 = analyzeProximityAndSensitivity(anchor, incidents, { sigmaT: [1, 3] });
  assert.equal(spec12.n_configs, 12);
  assert.equal(spec12.top_neighbours[0].top5_stability_label, "12/12");
  assert.equal(spec12.guardrail_notice, PROXIMITY_GUARDRAIL_NOTICE);
});

// ============================================================================
// 8. Section G: Aoristic Temporal Profile & Bayesian VoI Advisor
// ============================================================================

test("analyzeAoristic exact analytical shift overlaps & weekday/weekend splits", () => {
  // Thu 2026-10-15 22:00 -> Fri 2026-10-16 06:00 (8h total: 2h Evening + 6h Night, 100% weekday)
  const a1 = analyzeAoristic("2026-10-15T22:00", "2026-10-16T06:00");
  assert.equal(a1.valid, true);
  assert.equal(a1.duration_hours, 8);
  assert.equal(a1.dominant_shift, "00–06 Night");
  assert.equal(a1.shifts.find((s) => s.id === "night").share_pct, 75);
  assert.equal(a1.shifts.find((s) => s.id === "evening").share_pct, 25);
  assert.equal(a1.shifts.find((s) => s.id === "morning").share_pct, 0);
  assert.equal(a1.shifts.find((s) => s.id === "afternoon").share_pct, 0);
  assert.equal(a1.weekday_pct, 100);
  assert.equal(a1.weekend_pct, 0);

  // Fri 2026-10-16 18:00 -> Sun 2026-10-18 18:00 (48h: 6h Fri = 12.5% weekday, 42h Sat+Sun = 87.5% weekend)
  const a2 = analyzeAoristic("2026-10-16T18:00:00Z", "2026-10-18T18:00:00Z");
  assert.equal(a2.valid, true);
  assert.equal(a2.duration_hours, 48);
  assert.equal(a2.weekday_pct, 12.5);
  assert.equal(a2.weekend_pct, 87.5);
  for (const s of a2.shifts) {
    assert.equal(s.share_pct, 25, `Each shift should be exact 25% over 48h, got ${s.share_pct}`);
  }

  // Exact 14-day multi-week window (O(1) week decomposition): 25% per shift, 5/7 weekday, 2/7 weekend
  const a3 = analyzeAoristic("2026-10-01T00:00:00Z", "2026-10-15T00:00:00Z");
  assert.equal(a3.valid, true);
  assert.ok(Math.abs(a3.weekday_fraction - 5 / 7) < 1e-5);
  assert.ok(Math.abs(a3.weekend_fraction - 2 / 7) < 1e-5);

  // Zero-duration point timestamp on Saturday 14:30
  const aPoint = analyzeAoristic("2026-10-17T14:30", "2026-10-17T14:30");
  assert.equal(aPoint.valid, true);
  assert.equal(aPoint.is_point_estimate, true);
  assert.equal(aPoint.dominant_shift, "12–18 Afternoon");
  assert.equal(aPoint.weekend_pct, 100);

  // Reversed window rejected cleanly
  const aBad = analyzeAoristic("2026-10-18T10:00", "2026-10-17T10:00");
  assert.equal(aBad.valid, false);
});

test("computeEvidentialVoI dynamically re-ranks levers by force Home Office attrition profile", () => {
  // 1. Violent crime in a high victim-attrition force (O14+16 = 52%) -> Victim Support & BWV #1
  const vViol = computeEvidentialVoI({
    category: "violent-crime",
    forceBenchmark: { no_suspect_pct: 12, victim_nosupport_pct: 52, suspect_id_pct: 20 },
  });
  assert.equal(vViol.rankings.length, 6);
  assert.equal(vViol.dominant_force_bottleneck, "victim_attrition_O14_16");
  assert.equal(vViol.rankings[0].id, "victim_support_bwv");
  assert.ok(vViol.rankings[0].voi_bits_low <= vViol.rankings[0].voi_bits);
  assert.ok(vViol.rankings[0].voi_bits <= vViol.rankings[0].voi_bits_high);

  // 2. Vehicle crime in high O18 force (85% no_suspect) -> ANPR Corridor #1
  const vVeh = computeEvidentialVoI({
    category: "vehicle-crime",
    forceBenchmark: { no_suspect_pct: 85, victim_nosupport_pct: 3, suspect_id_pct: 5 },
  });
  assert.equal(vVeh.dominant_force_bottleneck, "no_suspect_O18");
  assert.equal(vVeh.rankings[0].id, "anpr_corridor");

  // 3. Theft from the person -> IMEI / Serial Tracking #1
  const vTfp = computeEvidentialVoI({
    category: "theft-from-the-person",
    forceBenchmark: { no_suspect_pct: 86, victim_nosupport_pct: 4, suspect_id_pct: 4 },
  });
  assert.equal(vTfp.rankings[0].id, "imei_serial_tracking");

  // 4. High Gini boosts repeat_location_intel VoI relative to Gini=0
  const vLowGini = computeEvidentialVoI({
    category: "shoplifting",
    forceBenchmark: { no_suspect_pct: 55, victim_nosupport_pct: 8, suspect_id_pct: 10 },
    spatialSummary: { concentration: { gini: 0.05 } },
  });
  const vHighGini = computeEvidentialVoI({
    category: "shoplifting",
    forceBenchmark: { no_suspect_pct: 55, victim_nosupport_pct: 8, suspect_id_pct: 10 },
    spatialSummary: { concentration: { gini: 0.78 } },
  });
  const rLow = vLowGini.rankings.find((r) => r.id === "repeat_location_intel").voi_bits;
  const rHigh = vHighGini.rankings.find((r) => r.id === "repeat_location_intel").voi_bits;
  assert.ok(rHigh > rLow, `High Gini should boost repeat_location_intel VoI (${rHigh} vs ${rLow})`);
});

// ============================================================================
// 9. Section H & Full End-to-End Integration on ALL 6 Real Live UK Fixtures
// ============================================================================

test("End-to-end integration across ALL 6 real interrogate_showcase_fixtures + real GeoJSON, health, outcomes & FOI", () => {
  const geo = loadObsJson("data/uk_pfa_boundaries.geojson");
  const health = loadObsJson("data/police_uk_health.json");
  const aco = loadObsJson("data/all_crime_outcomes/all_crime_outcomes.json");
  const foi = loadObsJson("data/foi_campaigns.json");
  const fixturesDoc = loadObsJson("data/interrogate_showcase_fixtures.json");

  assert.equal(fixturesDoc.fixtures.length, 6);

  const bundles = {
    boundariesGeoJson: geo,
    healthBundle: health,
    allCrimeOutcomesBundle: aco,
    foiCampaignsBundle: foi,
  };

  for (const fx of fixturesDoc.fixtures) {
    const t0 = performance.now();
    const dossier = runShowcaseFixture(fx, bundles, {
      startISO: "2026-10-15T20:00",
      endISO: "2026-10-16T04:00",
    });
    const elapsedMs = performance.now() - t0;

    // Speed check: even 5,341-incident Westminster fixture must stay snappy (< 2,500ms)
    assert.ok(elapsedMs < 2500, `Fixture ${fx.fixture_id} took too long: ${elapsedMs.toFixed(1)} ms`);

    // Force resolution parity with fixture metadata
    assert.equal(dossier.jurisdiction_and_force.matched, true, `${fx.fixture_id} must match PFA polygon`);
    assert.equal(dossier.jurisdiction_and_force.force_name, fx.force_name, `${fx.fixture_id} force mismatch`);

    // Recommended FOI campaign parity with @foi-flywheel's offence_to_campaign_map
    assert.equal(
      dossier.recommended_foi.campaign_id,
      fx.recommended_foi_campaign,
      `${fx.fixture_id} FOI campaign mismatch`
    );

    // Home Office benchmark resolved cleanly from v0.2 all_crime_outcomes.json
    assert.ok(dossier.home_office_benchmark, `${fx.fixture_id} should have Home Office force benchmark`);
    assert.equal(dossier.home_office_benchmark.force_name, fx.force_name);

    // Mandatory guardrails & zero NaN JSON roundtrip
    assert.equal(dossier.proximity_sensitivity.guardrail_notice, PROXIMITY_GUARDRAIL_NOTICE);
    const jsonStr = JSON.stringify(dossier);
    assert.ok(!jsonStr.includes("NaN"), `${fx.fixture_id} dossier JSON must never contain NaN`);

    // Markdown export contains key sections and guardrails
    const md = dossierToMarkdown(dossier);
    assert.match(md, /Local Statistical Interrogation Dossier/);
    assert.match(md, /Exploratory spatio-temporal proximity only/);
    assert.match(md, new RegExp(fx.recommended_foi_campaign));

    if (fx.fixture_id === "manchester_piccadilly_gmp_missing_gate") {
      assert.equal(dossier.data_health_gate.status, "BLACKOUT_MISSING");
      assert.equal(dossier.data_health_gate.allow_zero_crime_interpretation, false);
      assert.equal(dossier.spatial.n_total, 0);
      assert.match(md, /CRITICAL DATA-HEALTH GATE/);
      assert.match(md, /NEVER be interpreted as zero crime/i);
    } else {
      assert.ok(dossier.spatial.n_geolocated > 0, `${fx.fixture_id} should have geolocated incidents`);
      assert.ok(dossier.spatial.clark_evans.R !== null);
      assert.ok(dossier.spatial.concentration.gini !== null);
      assert.ok(dossier.outcomes.benchmark_test, `${fx.fixture_id} should display contextual force and local estimates`);
      assert.ok(dossier.outcomes.matched_control, `${fx.fixture_id} should contrast other categories`);
      assert.ok(dossier.outcomes.survival_curve.points.length >= 1, `${fx.fixture_id} should compute cross-sectional cohort status`);
      assert.equal(dossier.proximity_sensitivity.n_configs, 18);
      assert.ok(dossier.proximity_sensitivity.top_neighbours.length > 0);
    }
  }
});

test("resolveRecommendedFOI covers all 15 Police.uk categories against real foi_campaigns.json", () => {
  const foi = loadObsJson("data/foi_campaigns.json");
  const expected = foi.offence_to_campaign_map.police_uk_categories;
  for (const [slug, spec] of Object.entries(expected)) {
    const rec = resolveRecommendedFOI(slug, { display_name: "Dorset Police", wdtk_slug: "dorset_police", jurisdiction: "England & Wales" }, foi);
    assert.equal(rec.campaign_id, spec.primary_campaign_id, `Mismatch for ${slug}`);
    assert.equal(rec.wdtk_slug, "dorset_police");
  }
  // Scotland FOISA 2002 regime check
  const recScot = resolveRecommendedFOI("burglary", { display_name: "Police Scotland", wdtk_slug: "police_scotland", jurisdiction: "Scotland" }, foi);
  assert.match(recScot.statutory_regime, /FOISA 2002/);
});

test("buildStatisticalDossier gracefully handles empty / minimal inputs without crashing", () => {
  const emptyDossier = buildStatisticalDossier({
    query: { lat: 51.5, lng: -0.1, category: "burglary", targetMonth: "2026-10" },
    targetIncidents: [],
    generatedAtISO: "2026-12-27T12:00:00Z",
  });
  assert.equal(emptyDossier.generated_at_utc, "2026-12-27T12:00:00Z");
  assert.equal(emptyDossier.spatial.n_total, 0);
  assert.equal(emptyDossier.proximity_sensitivity.guardrail_notice, PROXIMITY_GUARDRAIL_NOTICE);
  const md = dossierToMarkdown(emptyDossier);
  assert.match(md, /Local Statistical Interrogation Dossier/);
});

test("Rate ratio conditions on both counts, handles boundary events and excludes future months", () => {
  // Independent reference values from scipy.stats.binomtest and
  // proportion_ci(method='exact'), transforming both interval endpoints.
  const months = generateMonthRange("2026-04", 4);
  const from = values => analyzeTemporal(values.map((count, i) => ({
    month: months[i] || "2026-05", count
  })), [...months, months[0], "2026-05"], "2026-04");
  const zero = from([2, 1, 4, 0, 500]);
  assert.equal(zero.baseline_sum, 7);
  assert.equal(zero.total_count, 7);
  assert.equal(zero.baseline_days, 90);
  assert.deepEqual(zero.poisson_ci95, [0, 2.0814]);
  assert.ok(Math.abs(zero.poisson_p_value - 0.20404052734375) < 1e-12);
  const small = from([2, 1, 2, 3]);
  assert.deepEqual(small.poisson_ci95, [0.2795, 9.2517]);
  assert.equal(small.daily_irr, 1.8);
  assert.equal(from([0, 0, 0, 1]).poisson_ci95_upper_unbounded, true);
  assert.equal(from([0, 0, 0, 0]).poisson_p_value, null);
  assert.ok(Math.abs(exactBinomialTest(1, 100001, 0.00002).p_value - 0.729326726838343) < 1e-9);
  const sparse = from([1, 26, 3, 0]);
  assert.deepEqual(sparse.nb2_ci95, [null, null]);
  assert.equal(sparse.nb2_p_value, null);
  assert.equal(from([2, -1, null, 4]).baseline_months_count, 1);
  assert.equal(from([2, -1, null, 4]).power.min_detectable_irr_80, null);
  assert.equal(from([2, 3, 4, null]).target_count, null);
});

test("Coverage mask excludes failed, unaudited and missing months across all local panels", () => {
  const healthBundle = loadObsJson("site/data/health_bundle.json");
  const months = ["2023-02", "2026-07", "2026-08", "2026-09", "2026-10"];
  const inputs = {
    query: {lat: 52.95, lng: -1.15, category: "burglary", months},
    resolvedForce: {police_uk_id: "nottinghamshire"},
    healthBundle,
    targetIncidents: months.map((month, id) => ({id, lat: 52.95, lng: -1.15, month, category: "burglary"})),
    allIncidents: months.map((month, id) => ({id: 100 + id, month, category: "shoplifting"})),
    fetchMeta: {failed_months: ["2026-08"], all_crime_failed_months: ["2026-09"], partial_failure:true}
  };
  const d = buildStatisticalDossier(inputs);
  assert.deepEqual(d.coverage.included_months, ["2026-07", "2026-09"]);
  assert.deepEqual(d.coverage.comparison_months, ["2026-07"]);
  assert.deepEqual(d.temporal.series.map(s => s.count), [null, 1, null, 1, null]);
  assert.equal(d.temporal.target_count, null);
  assert.equal(d.temporal.irr, null);
  assert.equal(d.outcomes.summary.n, 2);
  assert.equal(d.outcomes.matched_control.target_n, 1);
  assert.equal(d.outcomes.matched_control.control_n, 1);
  assert.equal(d.spatial.n_total, 2);
  assert.equal(d.proximity_sensitivity.n_candidates, 2);
  assert.equal(d.data_health_gate.is_target_month_available, false);
  const blank = buildStatisticalDossier({...inputs, fetchMeta:{succeeded_months: []}});
  assert.equal(blank.coverage.unavailable, true);
  assert.equal(blank.temporal.target_count, null);
  assert.equal(blank.outcomes.matched_control, null);
  assert.doesNotMatch(dossierToMarkdown(blank), /Incidence Rate Ratio|Monthly count ratio/);
  assert.equal(buildStatisticalDossier({...inputs, healthBundle: null}).coverage.unavailable, true);
  // A provider can have gaps outside the chosen window.
  assert.equal(checkDataHealthGate("btp", "2025-01", healthBundle).is_target_month_available, true);
});

test("Unknown statuses and ASB cannot inflate open investigations or shrink the outcome rate", () => {
  const months = "2026-09";
  const entries = [null, "Status update unavailable", "Under investigation", "Investigation complete; no suspect identified"]
    .map((category, id) => ({category: "shoplifting", id, month: months, outcome_status: category ? {category} : null}));
  entries.push({category: "anti-social-behaviour", id: 6, month: months});
  const r = analyzeOutcomes(entries, null, {no_suspect_pct: 1}, {targetCategory: "all-crime"});
  assert.equal(r.summary.n, 4);
  assert.equal(r.summary.unknown_status_count, 2);
  assert.equal(r.summary.excluded_asb_count, 1);
  assert.deepEqual(r.summary.no_suspect_sensitivity_pct, [25, 100]);
  assert.equal(r.benchmark_test.p_value, null);
  assert.equal(r.benchmark_test.diff_pp, null);
  assert.equal(r.benchmark_test.method, "descriptive_local_wilson");
  assert.equal(r.survival_curve.points[0].n_open, 1);
  assert.equal(r.survival_curve.points[0].under_investigation_pct, 25);
  assert.equal(r.survival_curve.points[0].n_no_outcome_recorded, 2);
  const asb = analyzeOutcomes(entries.slice(-1), entries, {no_suspect_pct: 40}, {targetCategory: "anti-social-behaviour"});
  assert.equal(asb.benchmark_test, null);
  assert.equal(asb.matched_control, null);
  assert.equal(asb.summary.no_suspect_rate_pct, null);
});

test("Direct standardisation removes a spurious difference caused entirely by month mix", () => {
  const rows = (category, nEarly) => Array.from({length: 10}, (_, i) => ({
    category,
    month: i < nEarly ? "2026-03" : "2026-04",
    outcome_status: {category: i < nEarly ? "Investigation complete; no suspect identified" : "Under investigation"}
  }));
  const result = analyzeOutcomes(rows("burglary", 9), rows("shoplifting", 1));
  assert.equal(result.matched_control.no_suspect.diff_pp, 80);
  assert.equal(result.matched_control.month_standardised_no_suspect.diff_pp, 0);
});

test("Pooled violence and drug force context totals are built from disjoint integer counts", () => {
  const raw = loadObsJson("site/data/all_crime_outcomes.json");
  for (const [category, size] of [["violent-crime", 7], ["drugs", 2]]) {
    const r = lookupForceBenchmark("West Yorkshire", category, raw);
    assert.equal(r.component_groups.length, size);
    const cells = r.component_groups.map(g => raw.periods["June 2026"][g]["West Yorkshire"]);
    const n = cells.reduce((a, b) => a + b[0], 0);
    const k = cells.reduce((a, b) => a + b[6], 0);
    assert.equal(r.recorded, n);
    assert.equal(r.no_suspect_pct, Math.round(10000 * k / n) / 100);
  }
  const reduced = loadObsJson("site/data/outcomes_bundle.json");
  assert.equal(lookupForceBenchmark("Dorset", "all-crime", reduced), null);
});

test("Tied proximity scores share the last places regardless of API ID ordering", () => {
  const anchor = {lat: 52.15, lng: 1, month: "2026-08"};
  const rows = Array.from({length: 10}, (_, id) => ({...anchor, id}));
  const out = analyzeProximityAndSensitivity(anchor, rows);
  assert.equal(out.top_neighbours.length, 10);
  for (const item of out.top_neighbours) {
    assert.equal(item.top5_stability_pct, 50);
    assert.equal(item.median_rank, 5.5);
  }
});

test("HTTP 200 with the wrong shape, period or category leaves a gap, while [] is observed", async () => {
  for (const payload of [{}, [{category: "burglary", month: "2025-10"}], [{category: "drugs", month: "2026-10"}], []]) {
    const result = await fetchLocalCrimeWindow({
      lat: 51.51, lng: -0.12, months: ["2026-10"], category: "burglary",
      includeAllCrime: false, includeNeighbourhood: false,
      fetchImpl: async () => ({ok: true, status: 200, json: async () => payload})
    });
    assert.equal(result.partial_failure, payload.length !== 0);
    assert.equal(result.succeeded_months.length, payload.length === 0 ? 1 : 0);
  }
  const pos = InterrogatorDefault.normalizePoliceUkIncident({location: {latitude: null, longitude: null}});
  assert.equal(analyzeSpatial([pos], {lat: 51.51, lng: -0.12}).n_geolocated, 0);
});
