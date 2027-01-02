// v0.10.0 checks: on-demand loading, deep links, history, shared navigation and failure states.
// Run against a local Worker. Off-origin requests are answered locally or blocked.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium } = require("playwright");

const base = new URL(process.argv[2] || process.env.OBS_URL || "http://127.0.0.1:8794/");
const url = (path) => new URL(path, base).href;
const NAV = ["/", "/dossier/", "/find/", "/recover/", "/sources/", "/evidence/", "/about/"];

async function open(browser, width = 1360) {
  const ctx = await browser.newContext({ viewport: { width, height: 900 }, acceptDownloads: true });
  const p = await ctx.newPage();
  p.setDefaultTimeout(15000);
  const errors = [], paths = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("console", (m) => { if (m.type() === "error" && /Content Security Policy/i.test(m.text())) errors.push(m.text()); });
  p.on("request", (r) => { const u = new URL(r.url()); if (u.origin === base.origin) paths.push(u.pathname); });
  let force = "west-yorkshire";
  await p.route("**/*", (r) => {
    const u = new URL(r.request().url());
    if (u.origin === base.origin || !u.protocol.startsWith("http")) return r.continue();
    if (u.host === "data.police.uk") {
      if (u.pathname.includes("locate-neighbourhood")) return r.fulfill({ json: { force, neighbourhood: "TEST" } });
      const month = u.searchParams.get("date");
      return r.fulfill({ json: [{ id: Number(month.replace("-", "")), category: "burglary", month,
        location: { latitude: u.searchParams.get("lat"), longitude: u.searchParams.get("lng"), street: { id: 400, name: "On or near sample street" } },
        outcome_status: null }] });
    }
    if (u.host === "tile.openstreetmap.org") return r.fulfill({ contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>' });
    return r.abort();
  });
  return { ctx, p, errors, paths, setForce: (f) => { force = f; } };
}
const param = (p, k) => new URL(p.url()).searchParams.get(k);
const waitParam = (p, k, v) => p.waitForFunction(([k, v]) => new URL(location.href).searchParams.get(k) === v, [k, v]);
const fit = async (p, label) => assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), "Overflow: " + label);

async function loading(browser) {
  const { ctx, p, errors, paths } = await open(browser);
  await p.goto(url("/"));
  await p.waitForSelector("#quarters .quarter");
  await p.waitForLoadState("networkidle");
  for (const lazy of ["/data/foi_bundle.json", "/data/code_index.json", "/data/historical_summary.json", "/data/cost_bundle.json",
    "/interrogate_engine.js", "/justice_ui.js", "/synthetic_control.js", "/causal_validation_ui.js"]) {
    assert.ok(!paths.includes(lazy), lazy + " should load on demand");
  }
  assert.equal(paths.filter((x) => x === "/data/all_crime_bundle.json").length, 1, "Core data fetched once");
  assert.equal(await p.locator("#outcomes-tbody tr").count(), 0);

  await p.click("#force-hist-details summary");
  await p.waitForSelector("#force-hist-details[open] svg");

  // Every tab opens and records its state in the address.
  const ready = { outcomes: "#outcomes-tbody tr", justice: "#jh-scatter-svg", nations: "#nat-area", interventions: "#causal-svg-wrap svg",
    research: "#r6-output", evaluation: "#ev-group", experiments: "#xp-result", accountability: "#predictions-v2-tbody tr",
    health: ".gap-matrix", foi: ".campaign-card", architecture: ".tier-card", map: "#quarters .quarter" };
  for (const [tab, sel] of Object.entries(ready)) {
    await p.click("#tab-btn-" + tab);
    await p.waitForSelector(sel);
    assert.equal(new URL(p.url()).hash, "#" + tab);
    assert.equal(await p.locator(`#panel-${tab} .panel-status`).count(), 0, tab);
    assert.doesNotMatch(await p.innerText("#panel-" + tab), /\b(undefined|NaN)\b|Lag: d\b|\[object Object\]/, tab);
  }
  assert.ok(!paths.includes("/synthetic_control.js"));

  // Back and forward move between tabs.
  await p.goBack();
  await p.waitForSelector("#panel-architecture.is-active");
  await p.goBack();
  await p.waitForSelector("#panel-foi.is-active");
  await p.goForward();
  await p.waitForSelector("#panel-architecture.is-active");

  // The skip link keeps the current tab.
  await p.focus(".skip-link");
  await p.keyboard.press("Enter");
  assert.ok(await p.isVisible("#panel-architecture"));
  assert.equal(await p.evaluate(() => document.activeElement.id), "main-content");
  assert.deepEqual(errors, []);
  await ctx.close();
}

async function links(browser) {
  const { ctx, p, errors } = await open(browser);
  await p.goto(url("/?view=courts#justice"));
  await p.waitForSelector('#jh-subtab-courts[aria-selected="true"]');
  await p.focus("#jh-subtab-courts");
  await p.keyboard.press("ArrowRight");
  await waitParam(p, "view", "poca");
  // The largest asset recovery value fits inside the chart.
  const top = await p.$$eval("#justice-view-stage svg text", (t) => t.map((x) => x.textContent).filter((x) => /^£[\d,]+m$/.test(x)).pop());
  assert.ok(Number(top.replace(/\D/g, "")) >= 1891, "Axis clips the largest value: " + top);
  await p.click("#jh-subtab-harm");
  await p.focus('.jh-pt[data-force-slug="kent"]');
  await p.keyboard.press("Enter");
  await waitParam(p, "force", "kent");
  assert.equal(await p.evaluate(() => document.activeElement.dataset.forceSlug), "kent");
  await p.reload();
  await p.waitForSelector('#jh-force-inspector a[href*="force=kent"]');

  // In-page links keep the document.
  await p.evaluate(() => { window.sameDocument = true; });
  await p.click('#jh-force-inspector a[href*="#outcomes"]');
  await p.waitForSelector("#outcomes-tbody tr");
  assert.equal(await p.inputValue("#sel-force"), "Kent");
  assert.ok(await p.evaluate(() => window.sameDocument));
  const dl = p.waitForEvent("download");
  await p.click("#btn-outcomes-export");
  const csv = fs.readFileSync(await (await dl).path(), "utf8").trim().split("\r\n");
  assert.equal(csv.length, 44);
  assert.ok(csv.slice(1).filter((row) => row.split(",").filter(Boolean).length >= 15).length >= 40, "CSV columns are populated");
  await p.click('.inspector-links a[href*="#map"]');
  await p.waitForSelector("#panel-map.is-active");
  assert.equal(await p.inputValue("#map-force-jump"), "Kent");

  // Devolved areas open their own series.
  await p.selectOption("#map-force-jump", "Police Scotland");
  await p.click("#read-map a");
  await p.waitForSelector('[data-source="annual"][aria-pressed="true"]');
  await waitParam(p, "source", "annual");
  await p.waitForSelector("#nat-area");
  await p.selectOption("#nat-area", "Fife");
  await waitParam(p, "area", "Fife");

  await p.goto(url("/?view=future#evaluation"));
  await p.waitForSelector("#ev-page-future");
  await p.goto(url("/?view=scan#research"));
  await p.waitForSelector('[data-r6-view="scan"][aria-pressed="true"]');
  await p.goto(url("/?intervention=INT-2024-SDS40#interventions"));
  await p.waitForSelector("#causal-svg-wrap svg");
  assert.equal(await p.inputValue("#int-causal-select"), "INT-2024-SDS40");
  await p.selectOption("#int-causal-select", "INT-2023-WETHERSFIELD");
  await waitParam(p, "intervention", "INT-2023-WETHERSFIELD");
  await p.goto(url("/?campaign=CAMP-07&authority=dorset_police#foi"));
  await p.waitForSelector('.auth-btn.is-active[data-slug="dorset_police"]');
  await p.goto(url("/?force=dorset&code=46#map"));
  await p.waitForSelector("#code-note button");
  assert.equal(await p.inputValue("#map-force-jump"), "Dorset");
  await p.goto(url("/?code=NOPE#map"));
  await p.waitForFunction(() => /unavailable/.test(document.querySelector("#code-note").textContent));

  // Quick jump reaches every tab and ranks exact codes first.
  await p.keyboard.press("/");
  await p.fill("#cmd-palette-input", "2");
  await p.waitForFunction(() => document.querySelector(".cmd-item .cmd-item-tag")?.textContent === "Code 2");
  await p.fill("#cmd-palette-input", "data quality");
  await p.keyboard.press("Enter");
  await p.waitForSelector("#panel-health.is-active .gap-matrix");
  assert.deepEqual(errors, []);
  await ctx.close();
}

async function local(browser) {
  const { ctx, p, errors, setForce } = await open(browser);
  await p.goto(url("/"));
  await p.waitForSelector("#quarters .quarter");
  await p.click("#btn-drawer-interrogate");
  await p.waitForSelector("#map-controls-interrogate");
  assert.equal(await p.inputValue("#int-category"), "all-crime");
  const box = await p.locator("#uk-map").boundingBox();
  await p.mouse.click(box.x + box.width * 0.55, box.y + box.height * 0.4);
  await p.waitForSelector("#btn-dos-json");
  // All-crime maps to a national topic, so the button names the real recipient.
  assert.match(await p.innerText("#btn-dos-foi"), /Ministry of Justice/);

  // A point picked on the map survives a filter change.
  await p.selectOption("#int-category", "burglary");
  assert.match(await p.innerText("#map-progress"), /Filters changed/);
  await p.click("#map-controls-interrogate summary");
  await p.fill("#int-start", "2026-09-10T10:00");
  await p.fill("#int-end", "2026-09-09T10:00");
  await p.click("#btn-int-run");
  await p.waitForSelector("#btn-dos-json");
  const text = await p.innerText("#interrogate-dossier");
  assert.match(text, /time window could not be used/);
  assert.doesNotMatch(text, /undefined/);
  await p.click("#btn-dos-foi");
  await p.waitForSelector("#panel-foi.is-active .auth-btn.is-active");
  assert.equal(param(p, "campaign"), "CAMP-01");
  await p.click("#tab-btn-map");

  setForce("devon-and-cornwall");
  await p.goto(url("/dossier/?force=devon-and-cornwall"));
  await p.click('a[href*="#map"]');
  await p.waitForSelector("#btn-drawer-interrogate");
  await p.click("#btn-drawer-interrogate");
  await p.waitForSelector("#map-controls-interrogate");
  await p.waitForTimeout(300);
  const b2 = await p.locator("#uk-map").boundingBox();
  await p.mouse.click(b2.x + b2.width / 2, b2.y + b2.height / 2);
  await p.waitForSelector(".gate-notes");
  assert.match(await p.innerText(".gate-notes"), /unreliable/);
  assert.deepEqual(errors, []);
  await ctx.close();
}

async function pages(browser, width) {
  const { ctx, p, errors, paths } = await open(browser, width);
  let labels = null;
  for (const path of NAV.slice(1)) {
    await p.goto(url(path));
    await p.waitForLoadState("networkidle");
    const nav = await p.$$eval(".obs-nav a", (a) => a.map((x) => [x.getAttribute("href"), x.textContent]));
    assert.deepEqual(nav.map((x) => x[0]), NAV, path);
    labels ??= JSON.stringify(nav);
    assert.equal(JSON.stringify(nav), labels, path);
    assert.equal(await p.getAttribute('.obs-nav [aria-current="page"]', "href"), path);
    await fit(p, path + " " + width);
    if (path === "/dossier/") {
      assert.ok(!paths.includes("/data/dossier_context.json") && !paths.includes("/v1/appeals"), "Directory loads one file");
      await p.fill("#dir-search", "city of london police");
      assert.equal(await p.locator(".dir-card").count(), 1);
      await p.fill("#dir-search", "zzzz");
      await p.click("#dir-reset");
      assert.equal(await p.locator(".dir-card").count(), 46);
    }
  }
  await p.goto(url("/dossier/?force=scotland"));
  await p.waitForSelector('#dossier-root a[href*="source=annual"]');
  await p.goto(url("/dossier/?force=dorset"));
  await p.waitForSelector("#btn-dos-export-json");
  await fit(p, "dossier " + width);
  const narrow = await p.$$eval(".appeals-table td", (c) => c.filter((x) => x.getBoundingClientRect().width < 60).length);
  assert.equal(narrow, 0, "Appeal table columns collapsed");
  await p.click('.foi-tile a >> nth=0');
  await p.waitForSelector('.auth-btn.is-active[data-slug="dorset_police"]');
  await p.goto(url("/find/#force=kent"));
  await p.waitForSelector("#grid");
  assert.equal(await p.inputValue("#force"), "kent");
  await p.goto(url("/sources/#kent"));
  await p.waitForSelector('details[data-slug="kent"][open]');
  const missing = await p.goto(url("/no-such-page"));
  assert.equal(missing.status(), 404);
  assert.match(await p.innerText("h1"), /find that page/);
  await fit(p, "404 " + width);
  await p.goto(url("/#outcomes"));
  await p.waitForSelector("#outcomes-tbody tr");
  await fit(p, "outcomes " + width);
  assert.ok(await p.isVisible('.header-links a[href="/dossier/"]'));
  assert.deepEqual(errors, []);
  await ctx.close();
}

async function failures(browser) {
  const { ctx, p, errors } = await open(browser);
  let block = true;
  await p.route(/\/data\/(cost_bundle|justice_bundle|search_index)\.json$/, (r) => (block ? r.fulfill({ status: 503, body: "" }) : r.continue()));
  await p.goto(url("/#architecture"));
  await p.waitForSelector("#panel-architecture .panel-status button");
  await p.click("#tab-btn-justice");
  await p.waitForSelector("#justice-load-status button");
  assert.doesNotMatch(await p.innerText("#panel-justice"), /Loading/);
  await p.keyboard.press("/");
  await p.waitForFunction(() => /unavailable/.test(document.querySelector("#cmd-palette-count").textContent));
  await p.keyboard.press("Escape");
  block = false;
  await p.click("#justice-load-status button");
  await p.waitForSelector("#jh-scatter-svg");
  await p.click("#tab-btn-architecture");
  await p.waitForSelector(".tier-card");
  await p.keyboard.press("/");
  await p.fill("#cmd-palette-input", "dorset");
  await p.waitForFunction(() => /Dorset/.test(document.querySelector(".cmd-item")?.textContent || ""));
  await p.keyboard.press("Escape");

  // Self-contained workspaces still open when the core statistics fail.
  await p.route("**/data/all_crime_bundle.json", (r) => r.fulfill({ status: 503, body: "" }));
  await p.goto(url("/?x=1#experiments"));
  await p.waitForSelector("#load-status button");
  await p.waitForSelector("#xp-result");
  await p.click("#tab-btn-outcomes");
  assert.equal(await p.locator("#panel-outcomes .panel-status").count(), 0);
  assert.deepEqual(errors, []);
  await ctx.close();
}

// Runs against a static preview as well as the Worker.
async function study(browser) {
  for (const width of [1360, 360]) {
    const { ctx, p, errors } = await open(browser, width);
    await p.goto(url("/accommodation/"));
    await p.waitForSelector("#results:not([hidden])");
    assert.match(await p.innerText(".purpose"), /must not be used to identify, target or harass/);
    for (const id of ["within", "between", "hmo"]) assert.equal(await p.locator(`#${id}-chart .row:not(.scale)`).count(), 6, id);
    assert.equal(await p.locator("#within-table tbody tr").count(), 12);
    const before = await p.innerText("#between-chart");
    await p.click('[data-exposure="hotel"]');
    assert.equal(await p.getAttribute('[data-exposure="hotel"]', "aria-pressed"), "true");
    assert.notEqual(await p.innerText("#between-chart"), before);
    const outside = await p.$$eval(".est b", (dots) => dots.filter((d) => {
      const a = d.getBoundingClientRect(), t = d.closest(".track").getBoundingClientRect();
      return a.left < t.left - 10 || a.right > t.right + 10;
    }).length);
    assert.equal(outside, 0, "Estimate drawn outside its chart");
    await p.click("#asylum summary");
    assert.doesNotMatch(await p.innerText("main"), /\b(undefined|NaN|null)\b/);
    await fit(p, "study " + width);
    assert.deepEqual(errors, []);
    await ctx.close();
  }
  const { ctx, p } = await open(browser);
  let block = true;
  await p.route("**/data/accommodation.json", (r) => (block ? r.fulfill({ status: 503, body: "" }) : r.continue()));
  await p.goto(url("/accommodation/#hmo"));
  await p.waitForSelector("#status button");
  block = false;
  await p.click("#status button");
  await p.waitForSelector("#hmo-chart .row");
  assert.ok(await p.evaluate(() => scrollY > 200), "Fragment target is in view");
  await p.goto(url("/#interventions"));
  await p.click('.study-link a[href="/accommodation/"]');
  await p.waitForSelector("#results:not([hidden])");
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch({ channel: process.env.OBS_BROWSER || "chrome" });
  const only = process.env.OBS_ONLY;
  try {
    for (const [name, run] of [["loading", loading], ["links", links], ["local", local],
      ["pages", (b) => pages(b, 1360)], ["mobile", (b) => pages(b, 360)], ["failures", failures], ["study", study]]) {
      if (only && only !== name) continue;
      await run(browser);
      console.log(name + " passed");
    }
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exitCode = 1; });
