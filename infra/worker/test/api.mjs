/** Offline integration tests use the real D1 SQL, published assets and a disposable
 * SQLite database. No requests leave this process. Run with Node 22.13 or newer. */
import { test } from "node:test";
import { strict as assert } from "node:assert";
import { DatabaseSync } from "node:sqlite";
import { existsSync, readFileSync } from "node:fs";
import worker from "../src/index.js";

function setup(t) {
  const db = new DatabaseSync(":memory:");
  const schema = readFileSync(new URL("../../d1_schema.sql", import.meta.url), "utf8");
  db.exec(schema);
  db.exec(schema);
  const DB = {
    prepare(sql) {
      const statement = db.prepare(sql);
      return {
        bind(...args) {
          this.args = args;
          return this;
        },
        all() {
          return { results: statement.all(...(this.args || [])) };
        },
        first() {
          return statement.get(...this.args) || null;
        },
        run() {
          return { meta: statement.run(...(this.args || [])) };
        },
      };
    },
    batch(items) {
      db.exec("BEGIN");
      try {
        const values = items.map((i) => i.run());
        db.exec("COMMIT");
        return values;
      } catch (e) {
        db.exec("ROLLBACK");
        throw e;
      }
    },
  };
  const env = {
    DB,
    CLAIM_HMAC_SALT: crypto.randomUUID(),
    ASSETS: {
      fetch(request) {
        const url = new URL(request.url);
        const fileUrl = new URL("../../../site" + url.pathname, import.meta.url);
        if (!existsSync(fileUrl)) return new Response("Not found", { status: 404 });
        return new Response(readFileSync(fileUrl));
      },
    },
  };
  t.after(() => db.close());
  const api = (path, method = "GET", body, token, headers = {}) =>
    worker.fetch(
      new Request("https://test.local/v1/" + path, {
        method,
        headers: {
          "Content-Type": "application/json",
          ...(token ? { "X-Claim-Token": token } : {}),
          ...headers,
        },
        body: body && JSON.stringify(body),
      }),
      env,
    );
  return { db, env, api };
}
const claim = "foi/claims";
const slot = { campaign_id: "CAMP-01", authority_slug: "dorset_police" };
const asset = (name) => JSON.parse(readFileSync(new URL("../../../site/data/" + name + ".json", import.meta.url), "utf8"));

// Mirrors Alaveteli's track/atom_feed.atom.erb and _request_listing_via_event.html.erb.
const WDTK = "https://www.whatdotheyknow.com";
const SUBJECT = "Burglary reporting lag, scene attendance & outcomes by premises type";
const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
function wdtkEntry({ id = 21101700, title = SUBJECT, body = "dorset_police", kind = "sent", status = "waiting_response", desc = "Please provide figures." } = {}) {
  const b = `<a href="${WDTK}/body/${body}">Some Police</a>`;
  const u = `<a href="${WDTK}/user/private_name">private_name</a>`;
  const line = kind === "response" ? `Response by ${b} to ${u} on 1 May.` : `Request sent to ${b} by ${u} on 1 May.`;
  const html = `<div class="request_listing">\n  <div class="request_left">\n    \n\n    <div class="requester">\n      ${line}\n    </div>\n\n    <p>\n      <i class="icon-standalone icon_${status}"></i>\n      <strong>\n        Status\n      </strong>\n    </p>\n    </span>\n  </div>\n  <div class="request_right">\n    <span class="desc" data-nosnippet>\n      ${esc(desc)}\n    </span>\n  </div>\n</div>`;
  return `<entry>\n<id>tag:www.whatdotheyknow.com,2005:InfoRequestEvent/${id}</id>\n<published>2026-12-24T17:07:38+00:00</published>\n<link type="text/html" rel="alternate" href="${WDTK}/request_event/${id}"/>\n<title type="html">${esc(esc(title))}</title>\n<content type="html">${esc(html)}</content>\n</entry>`;
}
const wdtkFeed = (path, ...entries) =>
  new Response(`<?xml version="1.0" encoding="UTF-8"?>\n<feed xml:lang="en-US" xmlns="http://www.w3.org/2005/Atom">\n<id>tag:www.whatdotheyknow.com,2005:${path}</id>\n<link type="text/html" rel="alternate" href="${WDTK}"/>\n<link type="application/atom+xml" rel="self" href="${WDTK}${path}"/>\n<title>Feed</title>\n${entries.join("\n")}\n</feed>`, { headers: { "Content-Type": "application/atom+xml" } });

test("static outcomes, exact denominator, exclusions, release and jurisdictions", async (t) => {
  const { api } = setup(t);
  for (const [basis, n] of [
    ["recorded", 2333],
    ["assigned", 2170],
    ["closures", 2438],
  ]) {
    const out = await api("outcomes?offence=all_burglary&area=dorset&basis=" + basis);
    const json = await out.json();
    assert.equal(json.count, 1);
    assert.equal(json.records[0].rates_pct.denominator, n);
    assert.equal(json.records[0].counts.no_suspect, 1736);
    assert.equal(json.lineage.sha256_digest.length, 64);
    assert.equal(
      (
        await api("outcomes?offence=all_burglary&area=dorset&basis=" + basis, "GET", null, null, {
          "If-None-Match": out.headers.get("etag"),
        })
      ).status,
      304,
    );
  }
  assert.equal((await (await api("outcomes")).json()).count, 301);
  assert.equal((await api("outcomes?release=2020-01-01")).status, 404);
  assert.equal((await api("outcomes?compare_jurisdiction=scotland")).status, 422);
  assert.equal((await api("outcomes?basis=convictions")).status, 400);
  assert.equal((await api("outcomes?year_end=2025-06")).status, 404);
  assert.equal((await api("outcomes/diff?from_release=2024-05-11")).status, 404);
  const hum = (await (await api("outcomes?area=humberside&basis=assigned")).json()).records;
  assert.equal(hum.filter((r) => r.rates_pct.charge_or_summons_pct === null).length, 2);
});
test("published campaigns, predictions, accountability and gap matrix", async (t) => {
  const { api } = setup(t);
  assert.equal((await (await api("foi/campaigns")).json()).campaigns.length, 10);
  assert.equal((await (await api("predictions")).json()).count, 10);
  assert.ok((await (await api("accountability")).json()).count > 0);
  assert.equal((await (await api("gaps")).json()).matrix.force_rows.length, 45);
  assert.equal((await (await api("health")).json()).status, "awaiting_probe");
  assert.equal((await api("missing")).status, 404);
});
test("72-hour reservation, concurrent duplicate, release and expiry", async (t) => {
  const { api, db } = setup(t);
  const [first, second] = (await Promise.all([api(claim, "POST", slot), api(claim, "POST", slot)])).sort(
    (a, b) => a.status - b.status,
  );
  assert.equal(first.status, 201);
  assert.equal(second.status, 409);
  const { claim_id, claim_token, expires_at } = await first.json();
  assert.ok(Math.abs((Date.parse(expires_at) - Date.now()) / 3600000 - 72) < 0.01);
  const active = await api(claim + "?campaign_id=CAMP-01");
  assert.equal(active.headers.get("Cache-Control"), "no-store");
  const opened = await active.json();
  assert.equal(opened.claims.length, 1);
  assert.ok(!JSON.stringify(opened).includes("token"));
  assert.equal(
    (await api(claim, "DELETE", { claim_id }, crypto.randomUUID().replaceAll("-", "").repeat(2))).status,
    403,
  );
  assert.equal((await api(claim, "DELETE", { claim_id }, claim_token)).status, 200);
  const renewed = await (await api(claim, "POST", slot)).json();
  db.exec("UPDATE foi_claims SET expires_at='2000-01-01T00:00:00Z'");
  assert.equal((await (await api(claim)).json()).claims.length, 0);
  assert.equal(
    (await api(claim, "DELETE", { claim_id: renewed.claim_id }, renewed.claim_token)).status,
    409,
  );
  assert.equal((await api(claim, "POST", slot)).status, 201);
});
test("catalogue validation, payload and rate bounds", async (t) => {
  const { api, env } = setup(t);
  assert.equal((await api(claim, "POST", { ...slot, authority_slug: "nca" })).status, 404);
  assert.equal((await api(claim, "POST", { ...slot, email: "example" })).status, 400);
  assert.equal((await api(claim, "POST", { ...slot, authority_slug: "a".repeat(4600) })).status, 400);
  assert.equal((await api(claim, "POST", slot, null, { Origin: "https://other.example" })).status, 403);
  env.RATE_LIMIT_CLAIMS_PER_HOUR = "1";
  assert.equal((await api(claim, "POST", slot)).status, 201);
  assert.equal((await api(claim, "POST", slot)).status, 429);
  delete env.CLAIM_HMAC_SALT;
  assert.equal((await api(claim, "POST", slot)).status, 503);
});
test("submission confirmation verifies source authority and original campaign title", async (t) => {
  const { api } = setup(t);
  const { claim_id, claim_token } = await (await api(claim, "POST", slot)).json();
  const confirm = (wdtk_request_url) => api(claim, "PATCH", { claim_id, wdtk_request_url }, claim_token);
  assert.equal((await confirm("https://invalid.example/request/abc")).status, 400);
  const url = "https://www.whatdotheyknow.com/request/test_req";
  let authority = "wrong";
  t.mock.method(globalThis, "fetch", async (input) =>
    String(input).endsWith(".json")
      ? Response.json({
          title: "Burglary reporting lag, scene attendance & outcomes by premises type",
          url_title: "test_req",
          public_body: { url_name: authority },
        })
      : new Response("<feed></feed>"),
  );
  assert.equal((await confirm(url)).status, 422);
  authority = "dorset_police";
  assert.equal((await confirm(url)).status, 200);
  assert.equal((await (await api(claim)).json()).claims[0].status, "submitted");
  assert.equal((await api(claim, "DELETE", { claim_id }, claim_token)).status, 409);
});
test("scheduled checks keep only latest aggregates, represent blocked and unavailable honestly", async (t) => {
  const { env, api, db } = setup(t);
  let fail = false;
  t.mock.method(globalThis, "fetch", async (input) => {
    if (fail) return new Response("blocked", { status: 403 });
    if (String(input).includes("data.police.uk")) return Response.json({ date: "2026-10-01" });
    if (String(input).includes("raw.githubusercontent"))
      return Response.json({
        schema_version: 1,
        checked_at: new Date().toISOString(),
        police_uk: { status: "ok", latest_month: "2026-10", latest_gap_slugs: ["btp"] },
        home_office: { status: "ok", newest_period: "2026-06", review_required: false },
        wdtk: { status: "ok", events: 80 },
      });
    return new Response(
      '<feed><entry><content>&lt;div class="requester"&gt;Response by private_name&lt;/div&gt;</content></entry></feed>',
    );
  });
  const controller = { scheduledTime: Date.now() };
  await worker.scheduled(controller, env);
  const data = await (await api("health")).json();
  assert.equal(
    data.sources.find((r) => r.source_id === "police_uk_street_dates").missing_force_count,
    1,
  );
  assert.equal(data.sources.find((r) => r.source_id === "wdtk_public_feed").detail.response_count, 1);
  assert.equal(data.daily_summary.home_office.review_required, false);
  assert.ok(!JSON.stringify(data).includes("private_name"));
  fail = true;
  await worker.scheduled(controller, env);
  const blocked = await (await api("health")).json();
  assert.equal(blocked.status, "degraded");
  assert.equal(blocked.failure_state_counts.blocked, 3);
  assert.equal(db.prepare("SELECT count(*) AS n FROM source_health").get().n, 3);
});

test("public Atom fallback validates a submission and a later response updates the shared ledger", async (t) => {
  const { api, env, db } = setup(t);
  const { claim_id, claim_token } = await (await api(claim, "POST", slot)).json();
  const url = "https://www.whatdotheyknow.com/request/test_req";
  let entries = [wdtkEntry()];
  t.mock.method(globalThis, "fetch", async (input) => {
    if (input === url + ".json") return new Response("blocked", { status: 403 });
    if (input === url + "/feed") return wdtkFeed("/request/test_req/feed", ...entries);
    if (input.includes("/api/crime-last-updated")) return Response.json({ date: "2026-10-01" });
    return new Response("unavailable", { status: 503 });
  });
  assert.equal(
    (await api(claim, "PATCH", { claim_id, wdtk_request_url: url }, claim_token)).status,
    200,
  );
  entries = [wdtkEntry({ id: 21101701, kind: "response", status: "waiting_classification", desc: "Please find attached our response." }), ...entries];
  await worker.scheduled({ scheduledTime: Date.UTC(2026, 11, 25, 0, 13) }, env);
  assert.equal((await (await api(claim)).json()).claims[0].status, "responded");
  const state = await (await api("health")).json();
  assert.equal(
    state.sources.find((r) => r.source_id === "police_uk_street_dates").missing_force_count,
    3,
  );
  assert.ok(!JSON.stringify(state).includes(url));
  assert.equal(db.prepare("SELECT count(*) AS n FROM foi_responses").get().n, 0);
});

test("v0.2.0 all-crime outcomes: rape, vehicle_offences (disjoint 2025-06), Humberside QA & per-100k", async (t) => {
  const { api } = setup(t);
  const rapeRes = await api("outcomes?scope=all_crime&offence=rape");
  assert.equal(rapeRes.status, 200);
  const rape = await rapeRes.json();
  assert.equal(rape.contract_version, "2.0");
  assert.equal(rape.scope, "all_crime");
  assert.equal(rape.count, 43);
  assert.equal(rape.lineage.object_key, "/data/all_crime_outcomes.json");
  assert.equal(rape.lineage.sha256_digest.length, 64);
  assert.equal(
    (
      await api("outcomes?scope=all_crime&offence=rape", "GET", null, null, {
        "If-None-Match": rapeRes.headers.get("etag"),
      })
    ).status,
    304,
  );
  const dorsetRape = rape.records.find((r) => r.force === "Dorset");
  assert.equal(dorsetRape.counts.recorded, 824);
  assert.equal(dorsetRape.counts.evidential_victim_nosupport, 457);
  assert.equal(dorsetRape.counts.evidential_suspect_id, 67);
  assert.ok(dorsetRape.rates_pct.evidential_victim_nosupport_pct > 50);
  assert.ok(dorsetRape.per_100k.rate_per_100k_population > 0);
  assert.equal(dorsetRape.per_100k.suppress_per_capita_default, false);
  const cityRape = rape.records.find((r) => r.force === "London, City of");
  assert.equal(cityRape.per_100k.suppress_per_capita_default, true);
  assert.equal(cityRape.per_100k.rate_per_100k_population, null);

  // Auto-routes v0.2.0-only offence without explicit scope=all_crime
  const autoRape = await (await api("outcomes?offence=rape&area=dorset")).json();
  assert.equal(autoRape.scope, "all_crime");
  assert.equal(autoRape.count, 1);

  // Disjoint prior year (June 2025) for vehicle offences
  const vehRes = await api("outcomes?scope=all_crime&offence=vehicle_offences&year_end=2025-06");
  assert.equal(vehRes.status, 200);
  const veh = await vehRes.json();
  assert.equal(veh.query.year_end, "June 2025");
  assert.equal(veh.count, 43);
  assert.equal(veh.records[0].offence, "Vehicle offences");

  // Humberside QA withholding on newly flagged public order code 62A
  const humPo = await (
    await api("outcomes?scope=all_crime&area=humberside&offence=public_order&basis=assigned")
  ).json();
  assert.equal(humPo.count, 1);
  assert.equal(humPo.records[0].comparison_withheld, true);
  assert.equal(humPo.records[0].rates_pct.charge_or_summons_pct, null);
  assert.equal((await api("outcomes?scope=invalid")).status, 400);
});

test("v0.2.0 static-asset read endpoints: /v1/taxonomy, /v1/boundaries and /v1/forces", async (t) => {
  const { api } = setup(t);
  const taxRes = await api("taxonomy");
  assert.equal(taxRes.status, 200);
  const tax = await taxRes.json();
  assert.equal(tax.total_categories, 28);
  assert.equal(tax.categories.length, 28);
  assert.equal(tax.atomic_categories, 23);
  assert.equal(tax.composite_categories, 5);
  assert.equal(
    (await api("taxonomy", "GET", null, null, { "If-None-Match": taxRes.headers.get("etag") })).status,
    304,
  );

  const bndRes = await api("boundaries");
  assert.equal(bndRes.status, 200);
  assert.ok((bndRes.headers.get("Content-Type") || "").startsWith("application/geo+json"));
  const bnd = await bndRes.json();
  assert.equal(bnd.type, "FeatureCollection");
  assert.equal(bnd.features.length, 45);
  assert.equal(
    (await api("boundaries", "GET", null, null, { "If-None-Match": bndRes.headers.get("etag") })).status,
    304,
  );

  const fRes = await api("forces");
  assert.equal(fRes.status, 200);
  const fJson = await fRes.json();
  assert.equal(fJson.count, 46);
  assert.equal(fJson.totals.england_and_wales_population_mid2025, 62010000);
  const dorset = fJson.forces.find((f) => f.force_name === "Dorset");
  assert.equal(dorset.msf_n_peers, 7);
  assert.equal(dorset.wdtk_slug, "dorset_police");
  const city = fJson.forces.find((f) => f.force_name === "London, City of");
  assert.equal(city.suppress_per_capita_default, true);
  assert.equal(
    (await (await api("forces?jurisdiction=scotland")).json()).forces[0].force_name,
    "Police Scotland",
  );
  assert.equal((await (await api("forces?force=dorset")).json()).count, 1);
  assert.equal((await api("forces?force=unknown_force")).status, 404);

  const predV2Res = await api("predictions?version=v2");
  assert.equal(predV2Res.status, 200);
  const predV2 = await predV2Res.json();
  assert.equal(predV2.register_version, "v2");
  assert.equal(predV2.count, 10);
  assert.equal(predV2.register_root_sha256.length, 64);
  assert.equal((await api("predictions?version=v99")).status, 400);
});

test("v0.2.0 CAMP-07 through CAMP-10 reservations, FOISA 2002 and NCA statutory block", async (t) => {
  const { api } = setup(t);
  for (const [cid, slug, expectedStatute] of [
    ["CAMP-07", "police_scotland", "FOISA_2002"],
    ["CAMP-08", "wmp", "FOIA_2000"],
    ["CAMP-09", "dorset_police", "FOIA_2000"],
    ["CAMP-10", "home_office", "FOIA_2000"],
  ]) {
    const res = await api(claim, "POST", { campaign_id: cid, authority_slug: slug });
    assert.equal(res.status, 201, `Expected 201 for ${cid}:${slug}`);
    const body = await res.json();
    assert.equal(body.statute, expectedStatute);
  }
  // NCA is statutorily FOIA-exempt (s.23 FOIA / Crime and Courts Act 2013) on CAMP-10
  assert.equal(
    (await api(claim, "POST", { campaign_id: "CAMP-10", authority_slug: "nca" })).status,
    404,
  );
  const active = await (await api(claim)).json();
  assert.equal(active.active_claims_count, 4);
});

test("individual code index keeps distinct outcomes, unavailable values and BTP scope", async (t) => {
  const { api } = setup(t);
  const result = await api("codes");
  assert.equal(result.status, 200);
  const index = await result.json();
  assert.equal(index.count, 176);
  assert.equal(index.lineage.object_key, "/data/code_index.json");
  assert.equal(index.lineage.sha256_digest.length, 64);
  assert.equal(index.forces.at(-1), "British Transport Police");
  const valid = index.codes.filter((entry) => !entry.expired);
  assert.equal(valid.length, 144);
  const period = index.periods.indexOf("June 2026");
  const sum = key => valid.reduce((s, e) => s + e.totals[period][index.fields.indexOf(key)], 0);
  assert.equal(sum("recorded"), 5152584);
  assert.equal(sum("o14"), 266114);
  assert.equal(sum("o16"), 981306);
  assert.equal(sum("oocd"), 221467);
  assert.equal(valid.reduce((s, e) => s + e.rows[period].at(-1)[0], 0), 94066);
  for (const e of index.codes.filter((e) => e.expired)) {
    assert.equal(e.totals[period], null);
    assert.ok(e.rows[period].every((row) => row === null));
  }
  const flagged = valid.find((e) => e.code === "28K");
  assert.deepEqual(flagged.qa[period], [index.forces.indexOf("Humberside")]);
  const conditional = await api("codes", "GET", null, null, { "If-None-Match": result.headers.get("etag") });
  assert.equal(conditional.status, 304);
});

test("code queries preserve punctuation and reject unsupported filters", async (t) => {
  const { api } = setup(t);
  for (const [query, code] of [
    ["q=stalking", "8Q"], ["code=8q", "8Q"], ["code=37.2", "37.2"],
    ["code=1%2F4.1%2F4.10%2F4.2", "1/4.1/4.10/4.2"],
  ]) {
    const data = await (await api("codes?" + query)).json();
    assert.equal(data.count, 1);
    assert.equal(data.codes[0].code, code);
  }
  for (const query of ["code=372", "code=8Q&q=vehicle", "release=2001-01-01"]) {
    assert.equal((await api("codes?" + query)).status, 404);
  }
  for (const query of ["q=", "code=", "code=46&code=8Q", "area=unavailable"]) {
    assert.equal((await api("codes?" + query)).status, 400);
  }
});

test("broad names cannot silently narrow the requested offence population", async (t) => {
  const { api } = setup(t);
  for (const name of ["indictable", "sexual_offences", "weapons", "criminal_damage", "stalking"]) {
    assert.equal((await api("outcomes?scope=all_crime&offence=" + name)).status, 404);
  }
  for (const [query, expected] of [
    ["offence=robbery", "Robbery of personal property"],
    ["scope=all_crime&offence=robbery", "All robbery"],
    ["scope=all_crime&offence=other_sexual_offences", "Other sexual offences"],
    ["scope=all_crime&offence=indictable_serious_composite", "Indictable & serious offence composite"],
  ]) {
    const data = await (await api("outcomes?" + query)).json();
    assert.equal(data.count, 43);
    assert.ok(data.records.every(r => r.offence === expected));
  }
});

test("every published category ID returns its own series", async (t) => {
  const { api } = setup(t);
  const { categories } = await (await api("taxonomy")).json();
  for (const { id, name } of categories) {
    const res = await api("outcomes?scope=all_crime&area=kent&offence=" + id);
    const result = await res.json();
    assert.equal(res.status, 200, id);
    assert.equal(result.count, 1);
    assert.equal(result.records[0].offence, name);
  }
  for (const id of ["burglary_unconnected", "burglary_business", "robbery_personal"]) {
    const result = await (await api("outcomes?area=kent&offence=" + id)).json();
    assert.equal(result.scope, "all_crime");
    assert.equal(result.count, 1);
  }
});

test("v0.3.0 /v1/interventions serves verified register, filters cleanly and keeps Art. 10 custody offline", async (t) => {
  const { api } = setup(t);
  const allRes = await api("interventions");
  assert.equal(allRes.status, 200);
  const all = await allRes.json();
  assert.equal(all.count, 10);
  assert.equal(all.lineage.object_key, "/data/intervention_register.json");
  assert.equal(all.lineage.sha256_digest.length, 64);
  assert.equal(
    (await api("interventions", "GET", null, null, { "If-None-Match": allRes.headers.get("etag") })).status,
    304,
  );

  const sds = await (await api("interventions?id=INT-2024-SDS40")).json();
  assert.equal(sds.count, 1);
  assert.equal(sds.interventions[0].effective_date, "2024-09-10");

  const pubOnly = await (await api("interventions?public_only=true")).json();
  assert.equal(pubOnly.count, 9);
  assert.ok(pubOnly.interventions.every((x) => x.public_data_eligible === true));

  const offline = await (await api("interventions?public_only=false")).json();
  assert.equal(offline.count, 1);
  assert.equal(offline.interventions[0].id, "INT-OFFLINE-CUSTODY");

  assert.equal((await api("interventions?id=INT-MISSING")).status, 404);
  assert.equal((await api("interventions?unknown=1")).status, 400);
  assert.equal((await api("interventions?public_only=maybe")).status, 400);
});

test("v0.3.0 /v1/historical serves 14-yr PFA, 18-yr knife and 9-yr Police.uk series with null missingness", async (t) => {
  const { api } = setup(t);
  const overviewRes = await api("historical");
  assert.equal(overviewRes.status, 200);
  const overview = await overviewRes.json();
  assert.equal(overview.pfa_quarterly.quarters.length, 57);
  assert.equal(overview.knife_quarterly.quarters.length, 73);
  assert.equal(overview.police_uk_monthly.months.length, 108);
  assert.equal(overview.csp_panel_meta.territorial_csps_count, 315);
  const coverage = overview.police_uk_monthly.coverage;
  assert.equal(coverage.forces.length, 45);
  assert.equal(coverage.forces.reduce((n,f)=>n+f.missing_months_count,0),135);
  assert.ok(coverage.forces.every(f=>f.present_months+f.missing_months_count === 108));
  for(const series of ["knife","police_uk_monthly"]) {
    assert.equal((await api("historical?series="+series+"&force=dorset&offence=robbery")).status,400);
  }
  assert.equal((await api("historical?force=")).status,400);
  assert.equal(overview.lineage.object_key, "/data/historical_summary.json");
  assert.equal(
    (await api("historical", "GET", null, null, { "If-None-Match": overviewRes.headers.get("etag") })).status,
    304,
  );

  const pfaForce = await (await api("historical?series=pfa&force=dorset&offence=shoplifting")).json();
  assert.equal(pfaForce.force, "Dorset");
  assert.equal(pfaForce.offence, "Shoplifting");
  assert.equal(pfaForce.counts.length, 57);

  const knifeForce = await (await api("historical?series=knife&force=metropolitan_police")).json();
  assert.equal(knifeForce.force, "Metropolitan Police");
  assert.equal(knifeForce.all_selected_knife.length, 73);

  // Greater Manchester has missing months in Police.uk from 2019-07 onwards — must be null, never 0!
  const gmp = await (await api("historical?series=police_uk_monthly&force=greater-manchester")).json();
  assert.equal(gmp.force, "Greater Manchester");
  assert.equal(gmp.all_crime_monthly.length, 108);
  assert.ok(gmp.all_crime_monthly.some((v) => v === null));
  assert.equal(gmp.all_crime_monthly.at(-1), null);

  assert.equal((await api("historical?series=bogus")).status, 400);
  assert.equal((await api("historical?series=pfa&force=nonexistent")).status, 404);
});

test("v0.3.0 /v1/validation serves published retrospective validation summary, sections & ETag", async (t) => {
  const { api } = setup(t);
  const res = await api("validation");
  assert.equal(res.status, 200);
  const body = await res.json();
  assert.equal(body.lineage.object_key, "/data/validation_summary.json");
  assert.equal(body.lineage.sha256_digest.length, 64);
  assert.ok(body.section_a_null_calibration);
  assert.ok(body.section_bc_injection_and_baselines);
  assert.equal(
    (await api("validation", "GET", null, null, { "If-None-Match": res.headers.get("etag") })).status,
    304,
  );
  const secRes = await api("validation?section=section_a_null_calibration");
  assert.equal(secRes.status, 200);
  const secJson = await secRes.json();
  assert.equal(secJson.section, "section_a_null_calibration");
  assert.ok(secJson.generated_at_utc);
  assert.ok(secJson.data);
  assert.equal((await api("validation?section=nonexistent")).status, 404);
  assert.equal((await api("validation?bad=1")).status, 400);
});

test("v0.6 evaluation routes expose aggregate results, exact source digests and conditional GET", async t => {
  const {api}=setup(t);
  const entries = [
    ["nations","nations",body=>assert.equal(body.panels.length,7)],
    ["research","research6",body=>assert.equal(body.fields.providers,41)],
    ["matching","evaluation7",body=>assert.ok(Object.keys(body).length>0)],
    ["matching/v8","evaluation8",body=>assert.ok(body.synthetic)],
    ["discovery","discovery8",body=>assert.ok(Object.keys(body).length>0)],
    ["experiments","experiments",body=>assert.equal(body.experiments.monthly.planted.series,1920)],
    ["evaluation", "seasonal_benchmark", body=>assert.equal(body.by_split.held_out.n_trials,1440)],
    ["prospective","prospective_events_v4", body=>{
      assert.equal(body.status,"pending");
      assert.ok(body.studies.every(s=>s.result===null));
    }],
    ["coverage-audit","coverage_audit",body=>assert.equal(body.exceptions.length,7)]
  ];
  for(const [path, name, verify] of entries){
    const reply=await api(path);
    assert.equal(reply.status,200);
    const {lineage,...values}=await reply.json();
    const raw=readFileSync(new URL("../../../site/data/"+name+".json",import.meta.url));
    assert.deepEqual(values,JSON.parse(raw));
    assert.equal(lineage.release,"v0.10.0");
    assert.equal(lineage.sha256_digest,Buffer.from(await crypto.subtle.digest("SHA-256",raw)).toString("hex"));
    verify(values);
    const etag=reply.headers.get("etag");
    assert.ok(etag);
    assert.equal((await api(path,"GET",null,null,{"If-None-Match":etag})).status,304);
    assert.equal((await api(path+"?area=invalid")).status,400);
    assert.equal((await api(path,"POST",{})).status,405);
  }
});

test("v0.9.0 /v1/justice serves unit-separated whole-system econometrics, sections & ETag", async (t) => {
  const { api } = setup(t);
  const res = await api("justice");
  assert.equal(res.status, 200);
  const body = await res.json();
  assert.equal(body.observatory_version, "v0.9.0");
  assert.equal(body.lineage.release, "v0.10.0");
  assert.equal(body.section, "all");
  assert.ok(body.unit_separation_charter.includes("STRICT UNIT-SEPARATION CHARTER"));
  assert.equal(body.harm_vs_volume.force_scorecards.length, 43);
  assert.equal(body.system_timeseries_preview.periods_count, 43);
  assert.equal(body.lineage.object_key, "/data/justice_bundle.json");
  assert.equal(body.lineage.sha256_digest.length, 64);
  assert.equal(
    (await api("justice", "GET", null, null, { "If-None-Match": res.headers.get("etag") })).status,
    304,
  );

  for (const sec of ["harm", "econometrics", "timeseries", "poca", "fno", "courts", "prisons"]) {
    const sRes = await api("justice?section=" + sec);
    assert.equal(sRes.status, 200, sec);
    const sBody = await sRes.json();
    assert.equal(sBody.section, sec);
    assert.ok(sBody.unit_separation_charter);
    assert.ok(sBody.data);
  }
  assert.equal((await api("justice?section=invalid")).status, 400);
  assert.equal((await api("justice?unknown=1")).status, 400);
  assert.equal((await api("justice", "POST", {})).status, 405);
});

test("v0.9.0 /v1/severity serves 43-force ONS CSS & harm-weighted scorecards with filters", async (t) => {
  const { api } = setup(t);
  const res = await api("severity");
  assert.equal(res.status, 200);
  const body = await res.json();
  assert.equal(body.count, 43);
  assert.equal(body.code_weight_coverage_pct, 100);
  assert.equal(
    (await api("severity", "GET", null, null, { "If-None-Match": res.headers.get("etag") })).status,
    304,
  );

  const mer = await (await api("severity?force=merseyside")).json();
  assert.equal(mer.count, 1);
  assert.equal(mer.scorecards[0].force, "Merseyside");
  assert.ok(mer.scorecards[0].harm_weighted_charge_pct > 10);

  const hiLo = await (await api("severity?quadrant=High-Volume / Low-Harm")).json();
  assert.equal(hiLo.count, 2);
  assert.ok(hiLo.scorecards.every((s) => s.quadrant === "High-Volume / Low-Harm"));

  assert.equal((await api("severity?force=nonexistent_force")).status, 404);
  assert.equal((await api("severity?force=")).status, 400);
  assert.equal((await api("severity?quadrant=---")).status, 400);
  assert.equal((await api("severity?bad=1")).status, 400);
});

test("v0.9.0 /v1/dossier serves 46-force directory and Force 360 accountability dossiers", async (t) => {
  const { api } = setup(t);
  const dirRes = await api("dossier");
  assert.equal(dirRes.status, 200);
  const dir = await dirRes.json();
  assert.equal(dir.count, 46);
  assert.ok(dir.forces.some((f) => f.slug === "dorset" && f.transparency_grade === "A"));
  assert.ok(dir.forces.some((f) => f.slug === "scotland"));
  assert.ok(dir.forces.some((f) => f.slug === "btp"));
  assert.equal(
    (await api("dossier", "GET", null, null, { "If-None-Match": dirRes.headers.get("etag") })).status,
    304,
  );

  const dorsetRes = await api("dossier?force=dorset");
  assert.equal(dorsetRes.status, 200);
  const dorset = await dorsetRes.json();
  assert.equal(dorset.slug, "dorset");
  assert.equal(dorset.force_name, "Dorset");
  assert.equal(dorset.transparency.grade, "A");
  assert.ok(dorset.cps_prosecution.cps_area === "Wessex");
  assert.ok(dorset.crown_court_2026q3.open_cases > 0);
  assert.ok(Array.isArray(dorset.recommended_foi_campaigns) && dorset.recommended_foi_campaigns.includes("CAMP-01"));
  assert.equal(dorsetRes.headers.get("cache-control"), "no-store");
  assert.equal(dorset.active_appeals.source, "unavailable");
  assert.equal(dorset.active_appeals.count, null);
  assert.equal(
    (await api("dossier?force=dorset", "GET", null, null, { "If-None-Match": dorsetRes.headers.get("etag") })).status,
    304,
  );

  const scot = await (await api("dossier?force=Police%20Scotland")).json();
  assert.equal(scot.slug, "scotland");
  assert.equal(scot.ons_crime_severity, null);

  assert.equal((await api("dossier?force=unknown-force")).status, 404);
  assert.equal((await api("dossier?force=<script>")).status, 400);
  assert.equal((await api("dossier?extra=1")).status, 400);
});

test("v0.9.0 /v1/corridors serves coarse 2dp UK town centroids and arterial corridors (zero PII)", async (t) => {
  const { api } = setup(t);
  const allRes = await api("corridors");
  assert.equal(allRes.status, 200);
  const all = await allRes.json();
  assert.equal(all.towns_count, 391);
  assert.equal(all.lineage.object_key, "/data/uk_town_centroids.json");
  assert.equal(
    (await api("corridors", "GET", null, null, { "If-None-Match": allRes.headers.get("etag") })).status,
    304,
  );

  const wareham = await (await api("corridors?town=Wareham")).json();
  assert.equal(wareham.count, 1);
  assert.equal(wareham.matches[0].force, "Dorset");
  // Verify coarse 2dp precision (no address-level coordinates)
  assert.equal(Number(wareham.matches[0].lat.toFixed(2)), wareham.matches[0].lat);

  const m1 = await (await api("corridors?corridor=M1")).json();
  assert.ok(m1.count >= 5);
  assert.ok(m1.matches.every((m) => m.corridors.includes("M1")));

  assert.equal((await api("corridors?town=AtlantisNowhere")).status, 404);
  assert.equal((await api("corridors?corridor=Z999")).status, 404);
  assert.equal((await api("corridors?town=a")).status, 400);
});

test("v0.9.0 /v1/openapi.json serves valid OpenAPI 3.1.0 spec with ETag covering all live endpoints", async (t) => {
  const { api } = setup(t);
  const res = await api("openapi.json");
  assert.equal(res.status, 200);
  assert.ok((res.headers.get("Content-Type") || "").startsWith("application/openapi+json"));
  const spec = await res.json();
  assert.equal(spec.openapi, "3.1.0");
  assert.equal(spec.info.version, "0.10.0");
  assert.ok(Object.keys(spec.paths).length >= 30);
  for (const route of [
    "/v1/health",
    "/v1/outcomes",
    "/v1/codes",
    "/v1/foi/claims",
    "/v1/interventions",
    "/v1/historical",
    "/v1/validation",
    "/v1/justice",
    "/v1/severity",
    "/v1/dossier",
    "/v1/corridors",
    "/v1/openapi.json",
  ]) {
    assert.ok(Object.hasOwn(spec.paths, route), `OpenAPI missing ${route}`);
  }
  assert.equal(
    (await api("openapi.json", "GET", null, null, { "If-None-Match": res.headers.get("etag") })).status,
    304,
  );
  assert.equal((await api("openapi.json?foo=bar")).status, 400);
});

const probeRow = (db, id, state, detail = {}) =>
  db.prepare("INSERT INTO source_health(source_id,source_name,module,jurisdiction,state,detail_json) VALUES(?,?,'foi_flywheel','uk_wide',?,?)")
    .run(id, id, state, JSON.stringify(detail));

test("confirmation separates an unavailable upstream from a genuine mismatch", async (t) => {
  const { api } = setup(t);
  const { claim_id, claim_token } = await (await api(claim, "POST", slot)).json();
  const url = WDTK + "/request/test_req";
  let json, feed;
  t.mock.method(globalThis, "fetch", async (input) => (input === url + ".json" ? json() : input === url + "/feed" ? feed() : new Response("", { status: 500 })));
  const confirm = async () => {
    const r = await api(claim, "PATCH", { claim_id, wdtk_request_url: url }, claim_token);
    return [r.status, await r.json()];
  };
  const blocked = () => new Response("blocked", { status: 403 });
  const good = (over) => () => wdtkFeed("/request/test_req/feed", wdtkEntry(over));

  json = blocked;
  for (const failure of [blocked, () => new Response("", { status: 502 }), () => { throw new Error("offline"); }, () => new Response("<html>challenge</html>")]) {
    feed = failure;
    const [status, body] = await confirm();
    assert.equal(status, 503);
    assert.equal(body.error.code, "verification_unavailable");
    assert.match(body.error.message, /WhatDoTheyKnow is currently blocking automated checks/);
    assert.match(body.error.message, /Do not send a second request/);
  }
  for (const answer of [
    good({ body: "kent_police" }),
    good({ title: "Something else" }),
    good({ body: "kent_police", desc: `<a href="${WDTK}/body/dorset_police">Dorset</a>` }),
    () => wdtkFeed("/request/other_req/feed", wdtkEntry()),
    () => new Response("", { status: 404 }),
  ]) {
    feed = answer;
    const [status, body] = await confirm();
    assert.equal(status, 422);
    assert.equal(body.error.code, "unverified_request");
  }
  json = () => Response.json({ title: SUBJECT, url_title: "test_req", public_body: { url_name: "kent_police" } });
  feed = blocked;
  assert.equal((await confirm())[0], 422);
});

test("an Atom entry without authority evidence cannot confirm a claim", async (t) => {
  const { api } = setup(t);
  const { claim_id, claim_token } = await (await api(claim, "POST", slot)).json();
  const url = WDTK + "/request/test_req";
  const bare = wdtkEntry().replace(/&lt;a href=&quot;[^&]*\/body\/[^]*?&lt;\/a&gt;/, "Dorset Police");
  assert.ok(!bare.includes("/body/"));
  t.mock.method(globalThis, "fetch", async (input) =>
    input === url + "/feed" ? wdtkFeed("/request/test_req/feed", bare) : new Response("", { status: 403 }));
  assert.equal((await api(claim, "PATCH", { claim_id, wdtk_request_url: url }, claim_token)).status, 422);
});

test("claims listing reports whether confirmation is available", async (t) => {
  const { api, db, env } = setup(t);
  const available = async () => (await (await api(claim)).json()).confirmation_available;
  assert.equal(await available(), true);
  probeRow(db, "wdtk_public_feed", "blocked");
  probeRow(db, "police_uk_street_dates", "ok");
  assert.equal(await available(), false);
  db.exec("UPDATE source_health SET checked_at='2020-01-01T00:00:00Z'");
  assert.equal(await available(), false);
  probeRow(db, "wdtk_public_feed", "missing");
  assert.equal(await available(), true);
  probeRow(db, "wdtk_public_feed", "blocked");
  const prepare = env.DB.prepare;
  env.DB.prepare = (sql) => {
    if (sql.includes("source_health")) throw new Error("lookup failed");
    return prepare(sql);
  };
  assert.equal(await available(), true);
});

test("acknowledgements do not mark a claim as responded", async (t) => {
  const { api, env } = setup(t);
  const { claim_id, claim_token } = await (await api(claim, "POST", slot)).json();
  const url = WDTK + "/request/test_req";
  let entries = [wdtkEntry()];
  t.mock.method(globalThis, "fetch", async (input) =>
    input === url + "/feed" ? wdtkFeed("/request/test_req/feed", ...entries) : new Response("", { status: 403 }));
  assert.equal((await api(claim, "PATCH", { claim_id, wdtk_request_url: url }, claim_token)).status, 200);
  const poll = async (over) => {
    entries = [wdtkEntry({ id: 2, kind: "response", ...over }), wdtkEntry()];
    await worker.scheduled({ scheduledTime: Date.now() }, env);
    return (await (await api(claim)).json()).claims[0].status;
  };
  for (const over of [
    { status: "waiting_response", desc: "Dear requester, regarding your request." },
    { status: "waiting_response_overdue", desc: "Dear requester, regarding your request." },
    { status: "waiting_classification", desc: "Thank you for your email. This mailbox is for Freedom of Information (FOI) requests only." },
    { status: "waiting_classification", desc: "Thank you for contacting the Home Office with your request. This has been assigned to a caseworker." },
    { status: "waiting_classification", desc: "Reference No: 751-2026 We have received your FOI request dated 3rd August." },
    { status: "waiting_classification", desc: "Please DO NOT reply to this email address." },
  ]) assert.equal(await poll(over), "submitted", over.desc);
  assert.equal(await poll({ status: "waiting_classification", desc: "Thank you for your email - please see attached a refined version of the data." }), "responded");
});

test("health is degraded when a daily component is unavailable", async (t) => {
  const { api, db } = setup(t);
  probeRow(db, "police_uk_street_dates", "ok");
  probeRow(db, "wdtk_public_feed", "ok");
  const status = async (police, home, wdtk = "ok") => {
    probeRow(db, "daily_release_check", "ok", { summary: { police_uk: { status: police }, home_office: { status: home }, wdtk: { status: wdtk } } });
    return (await (await api("health")).json()).status;
  };
  assert.equal(await status("ok", "ok"), "ok");
  assert.equal(await status("ok", "ok", "unavailable"), "ok");
  assert.equal(await status("unavailable", "ok"), "degraded");
  assert.equal(await status("ok", "unavailable"), "degraded");
});

test("every published corridor, town and alias is accepted", async (t) => {
  const { api } = setup(t);
  const data = asset("uk_town_centroids");
  const get = async (q) => {
    const r = await api("corridors?" + q);
    assert.equal(r.status, 200, q);
    return r.json();
  };
  const codes = new Set([...data.corridor_definitions, ...Object.values(data.towns).flatMap((v) => v.corridors)]);
  for (const code of codes) {
    const out = await get("corridor=" + encodeURIComponent(code));
    assert.ok(out.matches.every((m) => m.corridors.includes(code)), code);
  }
  for (const [key, town] of Object.entries(data.towns)) {
    for (const q of key === town.name.toLowerCase() ? [town.name] : [key, town.name]) {
      const out = await get("town=" + encodeURIComponent(q));
      assert.ok(out.matches.some((m) => m.key === key), q);
    }
  }
  for (const [name, key] of Object.entries(data.aliases)) {
    assert.equal((await get("town=" + encodeURIComponent(name))).matches[0].key, key, name);
  }
  assert.equal((await get("town=" + encodeURIComponent("King’s Lynn"))).matches[0].key, "king's lynn");
  assert.equal((await get("town=" + encodeURIComponent("Derry / Londonderry"))).matches[0].key, "londonderry");
  for (const q of ["town=" + "a".repeat(81), "town=a", "town=%3Cscript%3E", "town=--", "corridor=" + "M".repeat(21), "corridor=%3C"]) {
    assert.equal((await api("corridors?" + q)).status, 400, q);
  }
});

test("outcomes and historical accept Police.uk IDs and WhatDoTheyKnow slugs", async (t) => {
  const { api } = setup(t);
  const e = encodeURIComponent;
  const history = asset("historical_summary");
  const sig = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  let n = 0;
  for (const f of asset("forces_directory").forces) {
    // Identifiers that already equal the name take the unchanged name path.
    for (const id of new Set([f.police_uk_id, f.wdtk_slug].filter((s) => s && sig(s) !== sig(f.force_name)))) {
      if (f.jurisdiction === "England & Wales") {
        for (const q of [n++ % 2 ? "offence=shoplifting" : "scope=all_crime&offence=shoplifting"]) {
          const out = await (await api(`outcomes?${q}&area=${e(id)}`)).json();
          assert.equal(out.records?.[0].force, f.force_name, id);
        }
      }
      for (const [series, panel] of [["pfa", history.pfa_quarterly.forces], ["knife", history.knife_quarterly.forces], ["police_uk_monthly", history.police_uk_monthly.forces_all_crime]]) {
        const r = await api(`historical?series=${series}&force=${e(id)}` + (series === "pfa" ? "&offence=shoplifting" : ""));
        if (!Object.hasOwn(panel, f.force_name)) {
          assert.equal(r.status, 404, id);
          continue;
        }
        assert.equal((await r.json()).force, f.force_name, id);
      }
    }
  }
  for (const [q, echoed] of [["dorset", "dorset"], ["Metropolitan%20Police", "metropolitan police"], ["London,%20City%20of", "london city of"], ["all", "all"]]) {
    assert.equal((await (await api("outcomes?offence=shoplifting&area=" + q)).json()).query.area, echoed);
  }
});

test("older routes reject unknown, repeated and empty-normalising parameters", async (t) => {
  const { api } = setup(t);
  for (const q of [
    "outcomes?county=dorset", "outcomes?area=dorset&area=kent", "outcomes?area=!!!", "outcomes?force=%25", "outcomes?offence=--",
    "outcomes?area=dorset&force=kent", "health?x=1", "gaps?x=1", "taxonomy?x=1", "boundaries?x=1", "foi/campaigns?x=1",
    "foi/claims?campaign=CAMP-01", "foi/claims?campaign_id=CAMP-01&campaign_id=CAMP-02",
    "forces?area=dorset", "forces?force=dorset&force=kent", "forces?force=!!", "forces?jurisdiction=?",
    "predictions?v=2", "predictions?version=v1&version=v2",
    "accountability?force=dorset", "accountability?area=a&area=b", "accountability?status=!!",
  ]) {
    const r = await api(q);
    assert.equal(r.status, 400, q);
    assert.equal((await r.json()).error.code, "invalid_parameter", q);
  }
  for (const q of ["outcomes?area=dorset&offence=home_burglary", "outcomes?scope=all_crime&offence=shoplifting&area=cheshire", "predictions?version=v2", "outcomes?area=", "accountability?area=cheshire"]) {
    assert.equal((await api(q)).status, 200, q);
  }
  const byArea = await (await api("outcomes?area=dorset&offence=shoplifting")).text();
  assert.equal(await (await api("outcomes?force=dorset&offence=shoplifting")).text(), byArea);
  assert.equal(await (await api("outcomes?force=dorset&area=Dorset&offence=shoplifting")).text(), byArea);
});

test("reservation limit groups IPv6 clients by /64", async (t) => {
  const { api, env } = setup(t);
  env.RATE_LIMIT_CLAIMS_PER_HOUR = "1";
  const links = asset("foi_bundle").links;
  let n = 0;
  const take = async (ip) => {
    const { campaign_id, authority_slug } = links[n++];
    return (await api(claim, "POST", { campaign_id, authority_slug }, null, { "CF-Connecting-IP": ip })).status;
  };
  assert.equal(await take("2001:db8:1:2::1"), 201);
  assert.equal(await take("2001:0DB8:0001:0002:ffff:eeee:dddd:cccc"), 429);
  assert.equal(await take("2001:db8:1:3::1"), 201);
  assert.equal(await take("2001:db8::5"), 201);
  assert.equal(await take("2001:db8:0:0:1::"), 429);
  assert.equal(await take("192.0.2.1"), 201);
  assert.equal(await take("192.0.2.2"), 201);
  assert.equal(await take("::ffff:192.0.2.1"), 429);
});

test("static responses are cached per asset binding and D1 routes never are", async (t) => {
  const { api, env, db } = setup(t);
  const inner = env.ASSETS;
  const reads = [];
  env.ASSETS = { fetch(r) { reads.push(new URL(r.url).pathname); return inner.fetch(r); } };
  const first = await api("outcomes?scope=all_crime&area=dorset");
  const body = await first.text();
  const cold = reads.length;
  assert.ok(cold > 0);
  assert.equal(await (await api("outcomes?scope=all_crime&area=dorset")).text(), body);
  assert.equal((await api("outcomes?scope=all_crime&area=dorset", "GET", null, null, { "If-None-Match": first.headers.get("etag") })).status, 304);
  assert.equal((await (await api("outcomes?scope=all_crime&area=kent")).json()).records[0].force, "Kent");
  assert.equal(reads.length, cold);

  const other = { ...env, ASSETS: { fetch: () => new Response(JSON.stringify({ register: [{ area: "Elsewhere" }] })) } };
  await api("accountability");
  const isolated = await (await worker.fetch(new Request("https://test.local/v1/accountability"), other)).json();
  assert.deepEqual(isolated.entries, [{ area: "Elsewhere" }]);

  for (const f of ["intake", "appeals"]) db.exec(readFileSync(new URL(`../../${f}.sql`, import.meta.url), "utf8"));
  const live = ["health", "gaps", "foi/campaigns", "foi/claims", "dossier?force=dorset", "appeals", "appeal-sources"];
  const before = await Promise.all(live.map(async (p) => (await api(p)).text()));
  await api(claim, "POST", slot);
  probeRow(db, "police_uk_street_dates", "ok");
  const day = new Date().toISOString().slice(0, 10);
  const item = { ...asset("appeals").items[0], force: "dorset", checked: day, expires: day };
  db.prepare("INSERT INTO appeals_public(source_key,slug,checked,expires,state,document) VALUES(?,'dorset',?,?,'active',?)").run("a".repeat(64), day, day, JSON.stringify([item]));
  for (const [i, p] of live.entries()) assert.notEqual(await (await api(p)).text(), before[i], p);
});

test("HEAD, Allow, exposed ETag and If-None-Match lists", async (t) => {
  const { api } = setup(t);
  for (const p of ["taxonomy", "boundaries", "health", "foi/claims", "outcomes?basis=nope", "missing"]) {
    const get = await api(p);
    const head = await api(p, "HEAD");
    assert.equal(head.status, get.status, p);
    assert.deepEqual([...head.headers], [...get.headers], p);
    assert.equal(await head.text(), "");
  }
  const etag = (await api("taxonomy")).headers.get("etag");
  const listed = await api("taxonomy", "GET", null, null, { "If-None-Match": `W/"other", ${etag}` });
  assert.equal(listed.status, 304);
  assert.equal(listed.headers.get("access-control-expose-headers"), "ETag");
  assert.equal((await api("taxonomy", "HEAD", null, null, { "If-None-Match": etag })).status, 304);
  assert.equal((await api("taxonomy", "GET", null, null, { "If-None-Match": 'W/"a", W/"b"' })).status, 200);
  assert.equal((await api("taxonomy", "POST", {})).headers.get("allow"), "GET, HEAD, OPTIONS");
  assert.match((await api(claim, "PUT", {})).headers.get("allow"), /PATCH/);
});

function conforms(spec, schema, value, at = "$") {
  if (schema.$ref) return conforms(spec, schema.$ref.slice(2).split("/").reduce((o, k) => o[k], spec), value, at);
  if (schema.oneOf) {
    const passed = schema.oneOf.filter((s) => { try { conforms(spec, s, value, at); return true; } catch { return false; } });
    assert.equal(passed.length, 1, `${at} must match exactly one schema`);
    return;
  }
  if ("const" in schema) assert.equal(value, schema.const, at);
  if (schema.enum) assert.ok(schema.enum.includes(value), `${at}: ${value}`);
  if (schema.type) {
    const actual = value === null ? "null" : Array.isArray(value) ? "array" : typeof value;
    const types = [schema.type].flat();
    assert.ok(types.includes(actual) || (types.includes("integer") && Number.isInteger(value)), `${at}: ${actual} is not ${types}`);
  }
  if (value && typeof value === "object" && !Array.isArray(value)) {
    for (const k of schema.required || []) assert.ok(Object.hasOwn(value, k), `${at}.${k} missing`);
    for (const [k, s] of Object.entries(schema.properties || {})) if (Object.hasOwn(value, k)) conforms(spec, s, value[k], `${at}.${k}`);
  }
  if (Array.isArray(value) && schema.items) value.forEach((v, i) => conforms(spec, schema.items, v, `${at}[${i}]`));
}

test("OpenAPI routes exist and responses satisfy their documented schemas", async (t) => {
  const { api, db } = setup(t);
  for (const f of ["intake", "appeals"]) db.exec(readFileSync(new URL(`../../${f}.sql`, import.meta.url), "utf8"));
  const spec = asset("openapi");
  assert.equal(Object.keys(spec.paths).length, 31);
  const check = async (method, path, res) => {
    const [route] = ("/v1/" + path).split("?");
    let doc = spec.paths[route][method].responses[res.status];
    assert.ok(doc, `${method} ${path} returned undocumented ${res.status}`);
    if (doc.$ref) doc = spec.components.responses[doc.$ref.split("/").pop()];
    const [type, media] = Object.entries(doc.content)[0];
    assert.ok(res.headers.get("content-type").startsWith(type), path);
    const body = await res.json();
    conforms(spec, media.schema, body, path);
    return body;
  };

  const day = new Date().toISOString().slice(0, 10);
  const item = { ...asset("appeals").items[0], checked: day, expires: day };
  db.prepare("INSERT INTO appeals_public(source_key,slug,checked,expires,state,document) VALUES(?,?,?,?,'active',?)").run("b".repeat(64), item.force, day, day, JSON.stringify([item]));
  probeRow(db, "police_uk_street_dates", "ok", { missing_forces: ["btp"] });
  const created = await check("post", claim, await api(claim, "POST", slot));
  assert.equal((await check("post", claim, await api(claim, "POST", slot))).error.code, "slot_taken");

  for (const [route, { get }] of Object.entries(spec.paths)) {
    const path = route.slice(4);
    const res = await api(path);
    if (!get.responses["200"]) {
      assert.equal((await check("get", path, res)).error.code, "vintage_pair_not_found");
      continue;
    }
    assert.equal(res.status, 200, route);
    assert.ok(get.responses["304"] && res.headers.get("etag"), route);
    await check("get", path, res);
    assert.equal((await check("get", path, await api(path + "?undocumented=1"))).error.code, "invalid_parameter", route);
  }
  for (const path of [
    "outcomes?scope=all_crime&area=dorset", "historical?force=dorset", "historical?series=knife&offence=robbery",
    "historical?series=police_uk_monthly&force=dorset", "validation?section=source", "justice?section=courts",
    "dossier?force=dorset", "dossier?force=scotland", "corridors?town=leeds", "predictions?version=v2",
  ]) await check("get", path, await api(path));

  const link = { claim_id: created.claim_id, wdtk_request_url: WDTK + "/request/test_req" };
  let up = false;
  t.mock.method(globalThis, "fetch", async () => up
    ? Response.json({ title: SUBJECT, url_title: "test_req", public_body: { url_name: "dorset_police" } })
    : new Response("", { status: 403 }));
  await check("patch", claim, await api(claim, "PATCH", link, created.claim_token));
  up = true;
  await check("patch", claim, await api(claim, "PATCH", link, created.claim_token));
  const second = await (await api(claim, "POST", { ...slot, campaign_id: "CAMP-02" })).json();
  await check("delete", claim, await api(claim, "DELETE", { claim_id: second.claim_id }, second.claim_token));
});
