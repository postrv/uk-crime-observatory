/** Offline integration tests use the real D1 SQL, published assets and a disposable
 * SQLite database. No requests leave this process. Run with Node 22.13 or newer. */
import { test } from "node:test";
import { strict as assert } from "node:assert";
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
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
        return new Response(readFileSync(new URL("../../../site" + url.pathname, import.meta.url)));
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
  assert.equal((await (await api("foi/campaigns")).json()).campaigns.length, 6);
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
          title: "Burglary reporting delay & outcomes by premises type (YE Jun 2026)",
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
  t.mock.method(globalThis, "fetch", async (input) => {
    if (input === url + ".json") return new Response("blocked", { status: 403 });
    if (input.endsWith("/feed/body/dorset_police"))
      return new Response(
        '<feed><entry><title>Burglary reporting delay &amp; outcomes by premises type (YE Jun 2026)</title><link rel="alternate" href="' +
          url +
          '"/></entry></feed>',
      );
    if (input.endsWith("/feed/request/test_req"))
      return new Response(
        "<feed><entry><content>&lt;div class=&quot;requester&quot;&gt;Response by authority&lt;/div&gt;</content></entry></feed>",
      );
    if (input.includes("/api/crime-last-updated")) return Response.json({ date: "2026-10-01" });
    return new Response("unavailable", { status: 503 });
  });
  assert.equal(
    (await api(claim, "PATCH", { claim_id, wdtk_request_url: url }, claim_token)).status,
    200,
  );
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
