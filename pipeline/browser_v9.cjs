#!/usr/bin/env node
// Comprehensive v0.9.0 Playwright + Chrome E2E verification suite across 1440px, 390px and 320px.
// Zero external network calls (aborts off-origin hosts). Tests:
//   1. /#justice (all 4 sub-views, scatter click inspector & dossier deep link)
//   2. /dossier/ (46-force directory) & /dossier/?force=dorset (verified shrunk Force % vs Bench %,
//      CorridorEngine Dorset span, Download JSON) + scotland, northern-ireland, btp, humberside, city-of-london
//   3. /recover/ (strict ZERO non-origin requests, profile switches, safe https:// links, privacy warning, .txt download)
//   4. Global Command Palette ("/" & Ctrl+K) searching "dorset", "46", "poca", Esc close & Enter navigation.
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium } = require("playwright");

const base = new URL(process.argv[2] || process.env.OBS_URL || "http://127.0.0.1:8794/");
const shotPath = process.env.OBS_V9_SHOT || "";

async function verifyViewport(browser, width) {
  const height = width >= 1000 ? 900 : width >= 380 ? 844 : 700;
  const ctx = await browser.newContext({ viewport: { width, height }, acceptDownloads: true });
  const page = await ctx.newPage();
  page.setDefaultTimeout(15000);

  const errors = [];
  const origin = base.origin;
  let offOriginOnRecover = [];
  let onRecover = false;

  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") {
      const txt = msg.text();
      // Ignore expected blocked tile warnings if any on root map
      if (!txt.includes("ERR_FAILED")) errors.push(`console.error: ${txt}`);
    }
  });

  await page.route("**/*", async (route) => {
    const reqUrl = route.request().url();
    if (reqUrl.startsWith("data:") || reqUrl.startsWith("blob:")) return route.continue();
    const u = new URL(reqUrl);
    if (u.origin === origin) return route.continue();
    if (onRecover) {
      offOriginOnRecover.push(reqUrl);
      return route.abort();
    }
    if (u.host === "tile.openstreetmap.org") {
      return route.fulfill({
        status: 200,
        contentType: "image/svg+xml",
        body: '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>',
      });
    }
    return route.abort();
  });

  const assertFit = async (label) => {
    const dims = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    assert.ok(
      dims.scrollWidth <= dims.innerWidth + 1,
      `Horizontal overflow at ${width}px [${label}]: scrollWidth=${dims.scrollWidth} > innerWidth=${dims.innerWidth}`
    );
  };

  const assertNoBadTokens = async (selector, label) => {
    const txt = await page.innerText(selector);
    assert.doesNotMatch(txt, /\b(?:undefined|NaN|Infinity)\b/, `Found NaN/undefined at ${width}px [${label}]`);
    return txt;
  };

  try {
    // ------------------------------------------------------------------
    // 1. /#justice — All 4 sub-views, scatter bubble click & dossier link
    // ------------------------------------------------------------------
    await page.goto(new URL("#justice", base).href, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("#panel-justice", { state: "visible" });
    await page.waitForSelector("#jh-scatter-svg .jh-pt");
    await assertFit("justice:harm");
    const harmTxt = await assertNoBadTokens("#panel-justice", "justice:harm");
    assert.match(harmTxt, /8\.76%/);
    assert.match(harmTxt, /7\.71%/);
    assert.match(harmTxt, /83,055/);

    // Click Merseyside scatter point and verify inspector + dossier link update
    await page.locator('#jh-scatter-svg .jh-pt[data-force-slug="merseyside"]').click({ force: true });
    const inspTxt = await assertNoBadTokens("#jh-force-inspector", "justice:inspector-merseyside");
    assert.match(inspTxt, /Merseyside/i);
    const dosHref = await page.locator('#jh-force-inspector a[href*="/dossier/?force=merseyside"]').getAttribute("href");
    assert.ok(dosHref && dosHref.includes("force=merseyside"), "Inspector missing Merseyside dossier link");

    // Sub-view 2: Courts & Prisons
    await page.locator('#justice-subtabs .jh-subtab[data-jview="courts"]').click();
    await page.waitForSelector("#justice-view-stage svg");
    await assertFit("justice:courts");
    const courtsTxt = await assertNoBadTokens("#justice-view-stage", "justice:courts");
    assert.match(courtsTxt, /83,055/);
    assert.match(courtsTxt, /TEST-01/);

    // Sub-view 3: Economic Crime (POCA)
    await page.locator('#justice-subtabs .jh-subtab[data-jview="poca"]').click();
    await page.waitForSelector("#justice-view-stage svg");
    await assertFit("justice:poca");
    const pocaTxt = await assertNoBadTokens("#justice-view-stage", "justice:poca");
    assert.match(pocaTxt, /345\.3|345\.29/);
    assert.match(pocaTxt, /TEST-04/);

    // Sub-view 4: Immigration (FNO 67q Audit)
    await page.locator('#justice-subtabs .jh-subtab[data-jview="fno"]').click();
    await page.waitForSelector("#justice-view-stage svg");
    await assertFit("justice:fno");
    const fnoTxt = await assertNoBadTokens("#justice-view-stage", "justice:fno");
    assert.match(fnoTxt, /5,995/);
    assert.match(fnoTxt, /TEST-05/);

    // ------------------------------------------------------------------
    // 2. /dossier/ Directory (46 forces) + Dorset bugfix + 5 edge forces
    // ------------------------------------------------------------------
    await page.goto(new URL("dossier/", base).href, { waitUntil: "domcontentloaded" });
    await page.waitForSelector(".dir-card");
    assert.equal(await page.locator(".dir-card").count(), 46, "Expected all 46 UK forces in /dossier/ directory");
    await assertFit("dossier:directory");
    await assertNoBadTokens("#dossier-root", "dossier:directory");

    // Dorset Force 360° Accountability Dossier — verify exact shrunk Force % vs Bench % fix
    await page.goto(new URL("dossier/?force=dorset", base).href, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("#btn-dos-export-json");
    await assertFit("dossier:dorset");
    const dorsetTxt = await assertNoBadTokens("#dossier-root", "dossier:dorset");
    assert.match(dorsetTxt, /Dorset/);
    assert.match(dorsetTxt, /Force %\s+Bench %/i);
    // Verify shrunk Dorset force rates vs national expected benchmarks (bugfix guard!)
    assert.match(dorsetTxt, /Possession of weapons offences\s+416\s+36\.5%\s+31\.0%/);
    assert.match(dorsetTxt, /Shoplifting\s+4,902\s+29\.9%\s+24\.3%/);
    assert.match(dorsetTxt, /Burglary of an unconnected building\s+598\s+1\.1%\s+2\.3%/);
    assert.match(dorsetTxt, /YE Jun 2013\s+39,133/);
    assert.match(dorsetTxt, /1,503\s*\/\s*2,076/);
    // A withdrawal or expiry must change the denominator without reviving the fixture.
    const current = await page.evaluate(async () => {
      const register = await (await fetch("/v1/appeals")).json();
      const rows = register.items.filter(a => a.force === "dorset");
      const towns = await (await fetch("/data/uk_town_centroids.json")).json();
      const span = CorridorEngine.analyzeMultiIncidentSpan(rows, CorridorEngine.buildCentroidIndex(towns));
      return {n: rows.length, km: span.ok && span.unique_places_count >= 2 ? span.bounding_diameter_km.toFixed(1) : null};
    });
    assert.ok(dorsetTxt.includes(`Active Public Appeals (${current.n})`));
    if (current.km) assert.ok(dorsetTxt.includes(`${current.km} km`));

    // A4 with 12 mm margins gives a printable width of about 703 CSS pixels.
    if (width === 1440) {
      await page.setViewportSize({width: 703, height: 1032});
      await page.emulateMedia({media: "print"});
      const broken = await page.locator(".stage-list strong").evaluateAll(cells =>
        cells.filter(cell => {
          const single = cell.textContent.trim();
          if (!/^[0-9,.]+$/.test(single)) return false;
          const range = document.createRange();
          range.selectNodeContents(cell);
          return range.getClientRects().length !== 1 || cell.scrollWidth > cell.clientWidth + 1;
        }).map(cell => cell.textContent)
      );
      assert.deepEqual(broken, [], "Printed dossier splits a number across lines");
      await assertFit("dossier:print");
      await page.emulateMedia({media: "screen"});
      await page.setViewportSize({width, height});
    }

    // Capture full-page visual verification screenshot at 1440px if requested
    if (width === 1440 && shotPath) {
      await page.screenshot({ path: shotPath, fullPage: true });
    }

    // Verify Download JSON produces valid dossier JSON for Dorset
    const dlWait = page.waitForEvent("download");
    await page.click("#btn-dos-export-json");
    const dl = await dlWait;
    const dlText = fs.readFileSync(await dl.path(), "utf8");
    await dl.delete();
    const dlJson = JSON.parse(dlText);
    assert.equal(dlJson.slug, "dorset");

    // Verify all 5 edge/devolved/special-caveat forces render cleanly with zero errors/NaN/overflow
    for (const slug of ["scotland", "northern-ireland", "btp", "humberside", "city-of-london"]) {
      await page.goto(new URL(`dossier/?force=${slug}`, base).href, { waitUntil: "domcontentloaded" });
      await page.waitForSelector("#btn-dos-export-json");
      await assertFit(`dossier:${slug}`);
      await assertNoBadTokens("#dossier-root", `dossier:${slug}`);
    }

    // ------------------------------------------------------------------
    // 3. /recover/ — Strict ZERO outbound calls, profiles, privacy & .txt
    // ------------------------------------------------------------------
    offOriginOnRecover = [];
    onRecover = true;
    await page.goto(new URL("recover/", base).href, { waitUntil: "domcontentloaded" });
    await page.waitForSelector('#profile-pills button[data-profile="watches"]');
    await assertFit("recover:start");

    // Switch Watches -> Medals -> Bicycles
    await page.click('#profile-pills button[data-profile="medals"]');
    assert.equal(await page.getAttribute('#profile-pills button[data-profile="medals"]', "aria-pressed"), "true");
    await page.click('#profile-pills button[data-profile="bicycles"]');
    assert.equal(await page.getAttribute('#profile-pills button[data-profile="bicycles"]', "aria-pressed"), "true");

    await page.fill("#inp-brand", "Trek");
    await page.fill("#inp-model", "Marlin 7");
    await page.fill("#inp-keywords", "red frame scratch");
    const httpsLinks = await page.locator('#marketplace-list a[href^="https://"]').count();
    assert.ok(httpsLinks >= 3, `Expected >=3 safe https:// watch links, got ${httpsLinks}`);
    await assertFit("recover:bicycles");

    // Privacy warning triggers on postcode / email pattern without any outbound call
    await page.fill("#inp-keywords", "red frame SW1A 1AA test@example.org");
    await page.waitForSelector("#privacy-warn:not([hidden])");
    assert.match(await page.innerText("#privacy-warn"), /postcode|email/i);
    await page.fill("#inp-keywords", "red frame scratch");
    await page.waitForSelector("#privacy-warn[hidden]", { state: "attached" });

    // Download .txt evidence sheet
    const txtWait = page.waitForEvent("download");
    await page.click("#btn-download");
    const txtDl = await txtWait;
    const sheetBody = fs.readFileSync(await txtDl.path(), "utf8");
    await txtDl.delete();
    assert.match(sheetBody, /Trek/);
    assert.match(sheetBody, /Marlin 7/);
    assert.match(sheetBody, /Never contact or confront/i);
    assert.deepEqual(offOriginOnRecover, [], `Expected ZERO off-origin requests on /recover/, saw: ${offOriginOnRecover}`);
    onRecover = false;

    // ------------------------------------------------------------------
    // 4. Global Command Palette ("/" & Ctrl+K) on "/"
    // ------------------------------------------------------------------
    await page.goto(base.href, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("#cmd-palette-trigger");
    await assertFit("home:before-palette");

    // Open via "/" keyboard shortcut
    await page.keyboard.press("/");
    await page.waitForSelector("#cmd-palette-input", { state: "visible" });
    await page.fill("#cmd-palette-input", "dorset");
    await page.waitForFunction(() => /Dorset/i.test(document.querySelector("#cmd-palette-results")?.innerText || ""));

    await page.fill("#cmd-palette-input", "46");
    await page.waitForFunction(() => /46/i.test(document.querySelector("#cmd-palette-results")?.innerText || ""));

    await page.fill("#cmd-palette-input", "poca");
    await page.waitForFunction(() => /POCA|Justice/i.test(document.querySelector("#cmd-palette-results")?.innerText || ""));

    await assertFit("home:palette-open");
    await page.keyboard.press("Escape");
    await page.waitForSelector("#cmd-palette-input", { state: "hidden" });

    // Open via Ctrl+K, search "dorset", press Enter -> navigates to /dossier/?force=dorset
    await page.keyboard.press("Control+k");
    await page.waitForSelector("#cmd-palette-input", { state: "visible" });
    await page.fill("#cmd-palette-input", "dorset");
    await page.waitForFunction(() => /Dorset/i.test(document.querySelector("#cmd-palette-results .cmd-item")?.innerText || ""));
    await Promise.all([
      page.waitForURL(/\/dossier\/\?force=dorset/),
      page.keyboard.press("Enter"),
    ]);
    await page.waitForSelector("#btn-dos-export-json");

    assert.deepEqual(errors, [], `Console/page errors at ${width}px: ${errors.join("; ")}`);
    console.log(`${width}px PASS: /#justice (4 sub-views + scatter click), /dossier/ (46 + 6 edge forces + Dorset Force%/Bench% + live register span + JSON), /recover/ (0 outbound calls + privacy + .txt), and Cmd-K palette`);
  } finally {
    await ctx.close();
  }
}

(async () => {
  const browser = await chromium.launch({ channel: process.env.OBS_BROWSER || "chrome" });
  try {
    for (const width of [1440, 390, 320]) {
      await verifyViewport(browser, width);
    }
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
