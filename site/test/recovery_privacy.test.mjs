import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { PROFILES, detectPrivacyRisk, buildWatchLinks, generateEvidenceSheet } from "../recover/recovery_engine.js";

const flagged = (text) => detectPrivacyRisk(text).hasRisk;
const appeals = JSON.parse(readFileSync(new URL("../data/appeals.json", import.meta.url), "utf8")).items;

test("Every distinct crime or incident reference in the appeal fixture is caught", () => {
  const refs = new Map(appeals.map((a) => [a.ref, a.refType]));
  assert.ok(refs.size > 40);
  const missed = [];
  for (const [ref, type] of refs) {
    // Operation names are public campaign labels, and "Op ..." is ordinary wording for medals.
    if (type === "Operation name") continue;
    if (!flagged(ref) || !flagged(`black laptop ${ref} boxed`)) missed.push(ref);
  }
  assert.deepEqual(missed, []);
  assert.equal(flagged("Op Herrick medal"), false);
});

test("Other crime reference spellings, VINs and separated IMEIs are caught", () => {
  for (const text of [
    "01/1234567/26", "36/123/2026", "1234 of 3rd March", "2210 of Sat 5 Sept 2026", "77 of 1/2/26",
    "crime ref 123456", "Crime reference: CJ12345", "incident no. 4411", "police ref 99887",
    "WVWZZZ1JZXW000001", "vin wf0xxxttgxka12345", "SALGA2BE8LA123456",
    "35-209900-176148-1", "35 209900 176148 1", "35/209900/176148/1", "352099-00-176148-1",
    "35209900 176148 1", "iPhone 15 35 209900 176148 1", "35.209900.176148.1",
  ]) assert.equal(flagged(text), true, text);

  const q = { profileId: "vehicles", brand: "Ford", keywords: "WVWZZZ1JZXW000001" };
  assert.ok(buildWatchLinks(q).marketplace_links.every((l) => !l.ready));
  assert.doesNotMatch(generateEvidenceSheet(q).text, /ebay\.co\.uk/);
});

test("Genuine UK postcodes in every format are still caught", () => {
  for (const pc of [
    "M1 1AE", "M60 1NW", "CR2 6XH", "DN55 1PT", "W1A 0AX", "EC1A 1BB", "SW1A 1AA", "sw1a1aa",
    "B5 6DR", "BS1 3EA", "DA15 0HH", "BT1 5GS", "GIR 0AA", "ZE1 0AA", "LS1 5DL", "NE1 5DL", "W1B 3AG", "LS1 4GB", "sw1a 2ah", "M11TB",
  ]) {
    assert.ok(detectPrivacyRisk(`taken near ${pc}`).flags.some((f) => /postcode/i.test(f)), pc);
  }
  // A unit spec earlier in the text must not hide a later postcode.
  assert.equal(flagged("M18 5Ah near M1 1AE"), true);
});

test("Ordinary product descriptions and unit specs pass", () => {
  for (const text of [
    "Milwaukee M18 5Ah battery", "M18 5AH", "DeWalt DCD796 5Ah", "Sony PS5 1TB", "MacBook Air M2 8GB",
    "Dell i7 8GB", "Samsung T7 2TB", "S23 1TB", "iPhone 15 Pro 256GB titanium", "Sony Alpha A7 IV 24-70mm GM lens",
    "Rolex Submariner 16610", "Rolex ref 126610LN", "Omega Seamaster 210.30.42.20.01.001", "Seiko SKX007",
    "1939-45 Star", "1914/15 Star", "1914-1918 British War Medal", "set of 3 medals", "1 of 500 limited edition",
    "18ct gold 0.5ct solitaire", "size 56 Shimano 105", "Brompton C Line Explore 6 speed",
    "Ford Transit Custom 2019 2.0", "Defender 110", "Yamaha MT-07", "225/45/17 tyres", "John Deere StarFire 6000",
    "1914 1918 1939 1945", "100 200 300 400 500", "police whistle", "blackleatherstrap",
  ]) assert.deepEqual(detectPrivacyRisk(text).flags, [], text);

  for (const p of PROFILES) {
    for (const key of ["placeholder_brand", "placeholder_model", "placeholder_features"]) {
      assert.deepEqual(detectPrivacyRisk(p[key]).flags, [], p[key]);
    }
  }
});
