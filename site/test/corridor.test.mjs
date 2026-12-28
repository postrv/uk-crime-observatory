import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

import CorridorDefault, {
  VERSION,
  KM_PER_MILE,
  COARSE_SPATIAL_CAVEAT,
  UK_ARTERIAL_CORRIDORS,
  haversineKm,
  kmToMiles,
  normalizePlaceName,
  distancePointToCorridorKm,
  nearestCorridors,
  buildCentroidIndex,
  lookupPlace,
  distanceBetweenPlaces,
  analyzeMultiIncidentSpan,
} from "../corridor.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SITE_DIR = path.resolve(__dirname, "..");
const OBS_ROOT = path.resolve(SITE_DIR, "..");

const SAMPLE_CENTROIDS = [
  { place: "Poole", lat: 50.72, lng: -1.99, force: "dorset", region: "South West" },
  { place: "Wareham", lat: 50.69, lng: -2.11, force: "dorset", region: "South West" },
  { place: "Lyme Regis", lat: 50.73, lng: -2.93, force: "dorset", region: "South West" },
  { place: "Ringwood", lat: 50.85, lng: -1.79, force: "hampshire", region: "South East" },
  { place: "Basingstoke", lat: 51.26, lng: -1.09, force: "hampshire", region: "South East" },
  { place: "Reading", lat: 51.45, lng: -0.97, force: "thames-valley", region: "South East" },
  { place: "Bristol", lat: 51.45, lng: -2.59, force: "avon-and-somerset", region: "South West" },
  { place: "Newport", lat: 51.59, lng: -3.00, force: "gwent", region: "Wales" },
  { place: "King's Lynn", lat: 52.75, lng: 0.40, force: "norfolk", region: "East of England" },
  { place: "St Albans", lat: 51.75, lng: -0.34, force: "hertfordshire", region: "East of England" },
  { place: "Thetford", lat: 52.41, lng: 0.75, force: "norfolk", region: "East of England" },
  { place: "Birmingham", lat: 52.48, lng: -1.89, force: "west-midlands", region: "West Midlands" },
  { place: "Walsall", lat: 52.59, lng: -1.98, force: "west-midlands", region: "West Midlands" },
  { place: "Livingston", lat: 55.88, lng: -3.52, force: "scotland", region: "Scotland" },
  { place: "Edinburgh", lat: 55.95, lng: -3.19, force: "scotland", region: "Scotland" },
];

test("Universal export: ESM named, default, globalThis & classic browser <script> VM attachment", () => {
  assert.equal(VERSION, "0.9.0");
  assert.equal(CorridorDefault.distanceBetweenPlaces, distanceBetweenPlaces);
  assert.ok(globalThis.CorridorEngine);
  assert.equal(globalThis.CorridorEngine.COARSE_SPATIAL_CAVEAT, COARSE_SPATIAL_CAVEAT);

  const src = fs.readFileSync(path.join(SITE_DIR, "corridor.js"), "utf8");
  const win = {};
  win.window = win;
  win.globalThis = win;
  vm.runInNewContext(src, win);
  assert.ok(win.CorridorEngine);
  assert.equal(win.CorridorEngine.VERSION, "0.9.0");
  assert.equal(typeof win.CorridorEngine.analyzeMultiIncidentSpan, "function");
});

test("Haversine & km-to-miles conversions match known UK coarse town distances", () => {
  assert.equal(haversineKm(50.72, -1.99, 50.72, -1.99), 0);
  assert.ok(Number.isNaN(haversineKm("bad", 0, 50, 0)));
  // Poole to Wareham ~ 9.1 km
  const pw = haversineKm(50.72, -1.99, 50.69, -2.11);
  assert.ok(pw > 8 && pw < 10.5, `Expected Poole–Wareham ~9.1 km, got ${pw}`);
  // Reading to Bristol ~ 112 km
  const rb = haversineKm(51.45, -0.97, 51.45, -2.59);
  assert.ok(rb > 108 && rb < 116, `Expected Reading–Bristol ~112 km, got ${rb}`);
  assert.ok(Math.abs(kmToMiles(KM_PER_MILE) - 1) < 1e-12);
});

test("Place normalization handles curly apostrophes, St. abbreviations, county suffixes & all index shapes", () => {
  assert.equal(normalizePlaceName("King’s Lynn"), normalizePlaceName("King's Lynn"));
  assert.equal(normalizePlaceName("King’s Lynn"), normalizePlaceName("Kings Lynn"));
  assert.equal(normalizePlaceName("St. Albans"), normalizePlaceName("St Albans"));

  // Test all 4 supported centroid index shapes
  const shapes = [
    SAMPLE_CENTROIDS,
    { towns: SAMPLE_CENTROIDS },
    { places: Object.fromEntries(SAMPLE_CENTROIDS.map((c) => [c.place, { lat: c.lat, lng: c.lng, force: c.force }])) },
    { centroids: SAMPLE_CENTROIDS },
  ];
  for (const src of shapes) {
    const idx = buildCentroidIndex(src);
    assert.equal(idx.size, SAMPLE_CENTROIDS.length);
    const kl = lookupPlace("KING’S LYNN", idx);
    assert.equal(kl.found, true);
    assert.equal(kl.place, "King's Lynn");

    const st = lookupPlace("St. Albans, Hertfordshire", idx);
    assert.equal(st.found, true);
    assert.equal(st.place, "St Albans");
    assert.equal(st.match_type, "head_token");

    const near = lookupPlace("near Poole", idx);
    assert.equal(near.found, true);
    assert.equal(near.place, "Poole");

    const miss = lookupPlace("Atlantis", idx);
    assert.equal(miss.found, false);
  }
});

test("Arterial UK road corridor proximity & overlap detection across motorways and strategic A-roads", () => {
  assert.ok(UK_ARTERIAL_CORRIDORS.length >= 16);

  // Reading -> Bristol -> Newport sit directly on M4
  const m4Pair = distanceBetweenPlaces("Reading", "Bristol", SAMPLE_CENTROIDS);
  assert.equal(m4Pair.ok, true);
  assert.equal(m4Pair.corridor_overlap, true);
  assert.ok(m4Pair.shared_corridors.some((c) => c.code === "M4"));
  assert.equal(m4Pair.cross_force, true);
  assert.equal(m4Pair.caveat, COARSE_SPATIAL_CAVEAT);

  // Wareham & Lyme Regis share A35
  const a35Pair = distanceBetweenPlaces("Wareham", "Lyme Regis", SAMPLE_CENTROIDS);
  assert.equal(a35Pair.ok, true);
  assert.ok(a35Pair.shared_corridors.some((c) => c.code === "A35"));
  assert.equal(a35Pair.cross_force, false);

  // Livingston & Edinburgh share M8
  const m8Pair = distanceBetweenPlaces("Livingston", "Edinburgh", SAMPLE_CENTROIDS);
  assert.equal(m8Pair.ok, true);
  assert.ok(m8Pair.shared_corridors.some((c) => c.code === "M8"));

  // Birmingham & Walsall share M6
  const m6Pair = distanceBetweenPlaces("Birmingham", "Walsall", SAMPLE_CENTROIDS);
  assert.equal(m6Pair.ok, true);
  assert.ok(m6Pair.shared_corridors.some((c) => c.code === "M6"));

  // Thetford sits on A11
  const thetCorr = nearestCorridors(52.41, 0.75);
  assert.ok(thetCorr.some((c) => c.code === "A11"));

  // Unresolved place fails cleanly with caveat
  const bad = distanceBetweenPlaces("Poole", "Nonexistent Shire", SAMPLE_CENTROIDS);
  assert.equal(bad.ok, false);
  assert.equal(bad.caveat, COARSE_SPATIAL_CAVEAT);
  assert.ok(distancePointToCorridorKm(51.45, -0.97, UK_ARTERIAL_CORRIDORS.find((c) => c.code === "M4")) < 5);
});

test("analyzeMultiIncidentSpan computes bounding diameter, centroid, NN km, cross-force badge & caveat", () => {
  const incidents = [
    { id: "A1", place: "Wareham", force: "dorset" },
    { id: "A2", place: "Poole", force: "dorset" },
    { id: "A3", place: "Ringwood", force: "hampshire" },
    { id: "A4", place: "Unknown Hamlet", force: "dorset" },
  ];

  const span = analyzeMultiIncidentSpan(incidents, SAMPLE_CENTROIDS);
  assert.equal(span.ok, true);
  assert.equal(span.n_total, 4);
  assert.equal(span.n_resolved, 3);
  assert.equal(span.n_unresolved, 1);
  assert.deepEqual(span.unresolved_places, ["Unknown Hamlet"]);
  assert.equal(span.unique_places_count, 3);
  assert.equal(span.is_cross_force, true);
  assert.deepEqual(span.forces, ["dorset", "hampshire"]);
  // Farthest pair must be Wareham <-> Ringwood (~28.7 km)
  assert.ok(span.bounding_diameter_km > 25 && span.bounding_diameter_km < 33);
  assert.ok(span.bounding_diameter_miles > 15 && span.bounding_diameter_miles < 21);
  assert.ok(span.nearest_neighbour_mean_km > 0 && span.nearest_neighbour_mean_km < span.bounding_diameter_km);
  assert.ok(span.shared_corridors.some((c) => c.code === "A31" || c.code === "A35"));
  assert.match(span.corridor_badge, /Cross-force/);
  assert.equal(span.caveat, COARSE_SPATIAL_CAVEAT);

  // Single published town -> 0 km diameter
  const single = analyzeMultiIncidentSpan([{ place: "Poole", force: "dorset" }, { place: "Poole", force: "dorset" }], SAMPLE_CENTROIDS);
  assert.equal(single.ok, true);
  assert.equal(single.bounding_diameter_km, 0);
  assert.equal(single.unique_places_count, 1);
  assert.equal(single.is_cross_force, false);
  assert.match(single.corridor_badge, /Single published town/);

  // Empty / all-unresolved incidents fail gracefully
  const empty = analyzeMultiIncidentSpan([{ place: "Nowhere" }], SAMPLE_CENTROIDS);
  assert.equal(empty.ok, false);
  assert.equal(empty.n_resolved, 0);
  assert.equal(empty.caveat, COARSE_SPATIAL_CAVEAT);
});

test("Real integration check against data/uk_town_centroids.json & site/data/appeals.json when available", (t) => {
  const centroidsPath = path.join(OBS_ROOT, "data", "uk_town_centroids.json");
  if (!fs.existsSync(centroidsPath)) {
    t.skip("data/uk_town_centroids.json not yet landed by @data-sources");
    return;
  }
  const centroids = JSON.parse(fs.readFileSync(centroidsPath, "utf8"));
  const appealsDoc = JSON.parse(fs.readFileSync(path.join(SITE_DIR, "data", "appeals.json"), "utf8"));
  const items = appealsDoc.items || appealsDoc.appeals || [];
  const places = [...new Set(items.map((x) => x.place).filter(Boolean))];
  const idx = buildCentroidIndex(centroids);

  const unresolved = places.filter((p) => !lookupPlace(p, idx).found);
  assert.deepEqual(unresolved, [], `Every appeals.json place must resolve in uk_town_centroids.json; missing: ${unresolved.join(", ")}`);

  // Verify top-level aliases wired cleanly (e.g., Hull, Derry, Wimborne)
  assert.equal(lookupPlace("Hull", idx).found, true);
  assert.equal(lookupPlace("Derry", idx).found, true);
  assert.equal(lookupPlace("Wimborne", idx).found, true);

  const dorsetHants = items.filter((x) => x.force === "dorset" || x.force === "hampshire");
  if (dorsetHants.length >= 2) {
    const span = analyzeMultiIncidentSpan(dorsetHants, idx);
    assert.equal(span.ok, true);
    assert.equal(span.n_unresolved, 1);
    assert.deepEqual(span.unresolved_places, ["Hayling Island"]);
    assert.equal(span.is_cross_force, true);
    assert.ok(span.bounding_diameter_km > 10);
    assert.equal(span.caveat, COARSE_SPATIAL_CAVEAT);
  }
});

test("The offline kit, browser and API apply the same road buffers and respect exclusions", () => {
  const doc = JSON.parse(fs.readFileSync(path.join(SITE_DIR, "data", "uk_town_centroids.json"), "utf8"));
  assert.equal(lookupPlace("West Moors", doc).force, "Dorset");
  assert.equal(distanceBetweenPlaces("Poole", "Wealden", doc).ok, false);
  assert.equal(analyzeMultiIncidentSpan([{place:"Poole", force:"kent"}],doc).n_resolved, 0);
  assert.deepEqual(analyzeMultiIncidentSpan(["Poole","Poole"],doc).shared_corridors, []);
  assert.deepEqual(distanceBetweenPlaces("Poole","West Moors",doc,{thresholdKm:0}).shared_corridors, []);
  for (const town of Object.values(doc.towns)) {
    if (town.proxy) continue;
    const codes = nearestCorridors(town.lat,town.lng,{includeNearestFallback:false,maxResults:40}).map(c=>c.code);
    assert.deepEqual(codes.sort(),[...town.corridors].sort(),town.name);
  }
});
