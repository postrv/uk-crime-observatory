import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

import RecoveryDefault, {
  VERSION,
  MAX_QUERY_LEN,
  SAFETY_NOTICE,
  PRIVACY_NOTICE,
  EPISTEMIC_CAVEAT,
  ALLOWED_OUTBOUND_HOSTS,
  PROFILES,
  RESURFACING_HORIZONS,
  getProfile,
  listProfiles,
  sanitizeKeywords,
  detectPrivacyRisk,
  isAllowedHttpsUrl,
  buildQueryVariants,
  buildWatchLinks,
  getResurfacingGuide,
  generateEvidenceSheet,
} from "../recover/recovery_engine.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SITE_DIR = path.resolve(__dirname, "..");

test("Universal export: ESM named, default, globalThis & classic browser <script> VM attachment", () => {
  assert.equal(VERSION, "0.10.0");
  assert.equal(RecoveryDefault.buildWatchLinks, buildWatchLinks);
  assert.ok(globalThis.RecoveryEngine);
  assert.equal(globalThis.RecoveryEngine.VERSION, "0.10.0");

  const src = fs.readFileSync(path.join(SITE_DIR, "recover", "recovery_engine.js"), "utf8");
  const win = {};
  win.window = win;
  win.globalThis = win;
  vm.runInNewContext(src, win);
  assert.ok(win.RecoveryEngine);
  assert.equal(win.RecoveryEngine.PROFILES.length, 7);
  assert.equal(typeof win.RecoveryEngine.generateEvidenceSheet, "function");
});

test("All 7 UK Forensic Property Profiles are complete, well-structured & allowlist-safe", () => {
  const expectedIds = [
    "watches",
    "medals",
    "jewellery",
    "bicycles",
    "electronics",
    "tools_rural",
    "vehicles",
  ];
  assert.equal(PROFILES.length, 7);
  assert.deepEqual(
    listProfiles().map((p) => p.id),
    expectedIds
  );

  for (const id of expectedIds) {
    const p = getProfile(id);
    assert.ok(p, `Missing profile ${id}`);
    assert.ok(p.name.length > 5);
    assert.ok(p.summary.length > 20);
    assert.ok(p.key_identifiers.length >= 5, `${id} should list >=5 key identifiers`);
    assert.ok(p.checklist.length >= 4, `${id} should list >=4 checklist steps`);
    assert.ok(p.marketplace_ids.length >= 3, `${id} should include >=3 marketplace channels`);
    assert.ok(p.registry_ids.length >= 3, `${id} should include >=3 official registries`);

    const links = buildWatchLinks({
      profileId: id,
      brand: "TestBrand",
      model: "Model X1",
      keywords: "blue mark",
    });
    assert.equal(links.profile_id, id);
    assert.equal(links.queries.hasQuery, true);
    assert.equal(links.queries.hasDistinctBroadAndNarrow, true);
    for (const ch of links.marketplace_links) {
      assert.equal(ch.ready, true);
      assert.ok(isAllowedHttpsUrl(ch.url), `Disallowed marketplace URL on ${id}/${ch.channel_id}: ${ch.url}`);
      if (ch.broad_url) {
        assert.ok(isAllowedHttpsUrl(ch.broad_url), `Disallowed broad URL on ${id}/${ch.channel_id}`);
      }
    }
    for (const reg of links.official_portals) {
      assert.ok(isAllowedHttpsUrl(reg.url), `Disallowed registry URL on ${id}/${reg.id}: ${reg.url}`);
    }
  }
});

test("URL encoding safety: resists XSS, protocol smuggling, query parameter injection & overlong input", () => {
  const hostile = `<script>alert(1)</script> javascript:evil() &LH_Sold=0 "quotes" \x00\x1F ${"A".repeat(300)}`;
  const cleaned = sanitizeKeywords(hostile);
  assert.ok(cleaned.length <= MAX_QUERY_LEN);
  assert.ok(!cleaned.includes("<") && !cleaned.includes(">"));
  assert.ok(!/javascript:/i.test(cleaned));
  assert.ok(!/[\u0000-\u001F]/.test(cleaned));

  const watch = buildWatchLinks({
    profileId: "watches",
    brand: "<img src=x onerror=alert(1)> Omega",
    model: "Seamaster &foo=bar#frag",
    keywords: "javascript:alert(2) blue",
  });
  for (const ch of watch.marketplace_links) {
    assert.ok(ch.url.startsWith("https://"));
    assert.ok(isAllowedHttpsUrl(ch.url));
    assert.ok(!ch.url.includes("<") && !ch.url.includes(">"));
    assert.ok(!/javascript:/i.test(ch.url));
    // Ampersand & hash from user input must be percent-encoded, NOT split into extra query params!
    const parsed = new URL(ch.url);
    assert.equal(parsed.hash, "");
    assert.equal(parsed.searchParams.get("foo"), null, "Injected &foo=bar must remain encoded inside query term");
  }

  // Reject unsafe URLs explicitly
  assert.equal(isAllowedHttpsUrl("javascript:alert(1)"), false);
  assert.equal(isAllowedHttpsUrl("http://www.ebay.co.uk/sch/i.html"), false);
  assert.equal(isAllowedHttpsUrl("https://evil.example.test/?q=omega"), false);
  assert.equal(isAllowedHttpsUrl("data:text/html,hi"), false);
  assert.ok(ALLOWED_OUTBOUND_HOSTS.includes("www.ebay.co.uk"));
  assert.ok(ALLOWED_OUTBOUND_HOSTS.includes("noonans.co.uk"));
  assert.ok(ALLOWED_OUTBOUND_HOSTS.includes("www.immobilise.com"));
});

test("Empty input handling keeps marketplace searches inactive while exposing official registries", () => {
  const empty = buildWatchLinks({ profileId: "medals", brand: "   ", model: "", keywords: "" });
  assert.equal(empty.queries.hasQuery, false);
  assert.equal(empty.queries.primaryQuery, "");
  assert.ok(empty.marketplace_links.length >= 4);
  for (const ch of empty.marketplace_links) {
    assert.equal(ch.ready, false);
    assert.equal(ch.url, null);
  }
  assert.ok(empty.official_portals.length >= 4);
  for (const reg of empty.official_portals) {
    assert.ok(isAllowedHttpsUrl(reg.url));
  }
});

test("Local privacy hygiene detector flags emails, postcodes & UK mobile numbers without network calls", () => {
  assert.equal(detectPrivacyRisk("Omega Seamaster 300M blue dial").hasRisk, false);
  const emailHit = detectPrivacyRisk("contact person@example.test");
  assert.equal(emailHit.hasRisk, true);
  assert.ok(emailHit.flags.some((f) => /email/i.test(f)));

  const pcHit = detectPrivacyRisk("taken near SW1A 1AA");
  assert.equal(pcHit.hasRisk, true);
  assert.ok(pcHit.flags.some((f) => /postcode/i.test(f)));

  const phoneHit = detectPrivacyRisk("call 07700 900123");
  assert.equal(phoneHit.hasRisk, true);
  assert.ok(phoneHit.flags.some((f) => /phone/i.test(f)));
});

test("Search suggestions avoid claiming empirical recovery timings", () => {
  assert.equal(RESURFACING_HORIZONS.length, 3);
  for (const p of PROFILES) {
    const guide = getResurfacingGuide(p.id);
    assert.equal(guide.profile_id, p.id);
    assert.equal(guide.horizons.length, 3);
    assert.deepEqual(
      guide.horizons.map((h) => h.window),
      ["First steps", "Search", "Follow up"]
    );
    for (const h of guide.horizons) {
      assert.ok(h.profile_note.length > 25);
      // Must NEVER fabricate unconditional recovery percentages
      assert.doesNotMatch(h.profile_note, /\b\d{1,3}%/);
    }
    assert.equal(guide.epistemic_caveat, EPISTEMIC_CAVEAT);
    assert.equal(guide.safety_notice, SAFETY_NOTICE);
  }
});

test("Forensic evidence sheet generator produces complete offline .txt handoff with privacy & safety reminders", () => {
  const sheet = generateEvidenceSheet({
    profileId: "medals",
    brand: "General Service Medal",
    model: "Northern Ireland clasp",
    keywords: "court mounted",
    incidentDate: "12 Oct 2026",
    forceName: "Dorset Police",
    generatedDate: "2026-12-28",
  });
  assert.equal(sheet.filename, "uk-property-evidence-sheet-medals.txt");
  assert.match(sheet.text, /FORENSIC PROPERTY EVIDENCE & WATCH SHEET/);
  assert.match(sheet.text, /Prepared locally: 2026-12-28/);
  assert.match(sheet.text, /Omit your personal home address/);
  assert.match(sheet.text, /Never contact or confront a suspected seller/);
  assert.match(sheet.text, /General Service Medal/);
  assert.match(sheet.text, /https:\/\/noonans\.co\.uk\/archive\/lot-archive\/results\//);
  assert.match(sheet.text, /https:\/\/www\.spink\.com\/search\/index\?keyword=/);
  assert.match(sheet.text, /https:\/\/www\.immobilise\.com\//);
  assert.match(sheet.text, /SUGGESTED SEARCH ROUTINE/);
  assert.doesNotMatch(sheet.text, /empirical|resurfacing windows/i);
  assert.equal(PRIVACY_NOTICE.includes("zero network requests"), true);

  // Empty keywords still produces valid printable sheet
  const blankSheet = generateEvidenceSheet({ profileId: "bicycles", generatedDate: "2026-12-28" });
  assert.match(blankSheet.text, /BikeRegister/);
  assert.match(blankSheet.text, /No brand\/model keywords entered yet/);
});

test("/recover/ enforces strict connect-src 'none' CSP, zero network APIs & /find/ links statically", () => {
  const recoverHtml = fs.readFileSync(path.join(SITE_DIR, "recover", "index.html"), "utf8");
  const recoverJs = fs.readFileSync(path.join(SITE_DIR, "recover", "recover.js"), "utf8");
  const engineJs = fs.readFileSync(path.join(SITE_DIR, "recover", "recovery_engine.js"), "utf8");
  const findHtml = fs.readFileSync(path.join(SITE_DIR, "find", "index.html"), "utf8");

  assert.match(
    recoverHtml,
    /content="default-src 'self'; img-src 'self' data:; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"/
  );
  // Zero network or storage primitives inside /recover/ scripts
  for (const [name, src] of [
    ["recover.js", recoverJs],
    ["recovery_engine.js", engineJs],
  ]) {
    assert.doesNotMatch(src, /\bfetch\s*\(/, `${name} must not call fetch()`);
    assert.doesNotMatch(src, /\bXMLHttpRequest\b/, `${name} must not use XMLHttpRequest`);
    assert.doesNotMatch(src, /\blocalStorage\b/, `${name} must not persist inputs to localStorage`);
    assert.doesNotMatch(src, /\bsessionStorage\b/, `${name} must not use sessionStorage`);
  }
  // /find/index.html links to /recover/ strictly via static <a> without adding scripts/CSS
  assert.match(findHtml, /href="\/recover\/"/);
  assert.doesNotMatch(findHtml, /recovery_engine\.js|recover\.js|recover\.css/);
});

test("Potential private identifiers disable links in the UI and the exported sheet", () => {
  for (const keywords of ["SW1A1AA", "user@example.org", "020 7946 0000", "07700-900-111", "123456789012345"]) {
    const q = { brand: "Test", keywords };
    const watch = buildWatchLinks(q);
    assert.equal(watch.queries.privacy.hasRisk, true, keywords);
    assert.ok(watch.marketplace_links.every(link => !link.ready && !link.url && !link.broad_url));
    assert.doesNotMatch(generateEvidenceSheet(q).text, /www\.ebay\.co\.uk/);
  }
});

test("Checked steps survive export while sheet-only notes stay out of search URLs", () => {
  const q = { brand: "T".repeat(59) + "🚲", additionalNotes: "Private example",
    checkedIdentifiers: [true], checkedSteps: [true] };
  const {text} = generateEvidenceSheet(q);
  assert.equal((text.match(/^\[x\]/gm) || []).length, 2);
  assert.match(text, /Private example/);
  assert.doesNotMatch(text, /https:\/\/.*Private/);
  assert.match(text, /Opening a search sends/);
});

test("Privacy detector catches crime references, VINs and split IMEIs but allows product specs", () => {
  for (const keywords of ["20/443858/26", "26*672972", "480 07/12/26", "830 of 21 November",
    "WVWZZZ1JZXW000001", "35-209900-176148-1", "35 209900 176148 1"]) {
    const watch = buildWatchLinks({ brand: "Test", keywords });
    assert.equal(watch.queries.privacy.hasRisk, true, keywords);
    assert.ok(watch.marketplace_links.every((link) => !link.ready && !link.url));
  }
  for (const model of ["M18 5Ah", "PS5 1TB", "M2 8GB", "Submariner ref 16610"]) {
    assert.equal(buildWatchLinks({ brand: "Test", model }).queries.privacy.hasRisk, false, model);
  }
});
