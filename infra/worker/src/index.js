/**
 * UK Crime Observatory. Public metadata from static assets, aggregate probes and
 * time-limited shared coordination in D1. No FOI is sent by this application.
 */
const RELEASE = "2026-10-22";
const HOUR = 3_600_000;
const WDTK = "https://www.whatdotheyknow.com";
const DAILY = "https://raw.githubusercontent.com/postrv/uk-crime-observatory/public-data/latest.json";
const MONTH = /^20\d{2}-(0[1-9]|1[0-2])$/;
const JURISDICTIONS = Object.freeze({
  "E&W": "england_wales",
  Scotland: "scotland",
  NI: "northern_ireland",
  "UK-Central": "uk_central",
});
const OFFENCE_ALIASES = Object.freeze({
  all_burglary: "All burglary",
  "all burglary": "All burglary",
  home_burglary: "Home burglary",
  "home burglary": "Home burglary",
  home: "Home burglary",
  unconnected: "Burglary of an unconnected building",
  unconnected_building: "Burglary of an unconnected building",
  outbuilding: "Burglary of an unconnected building",
  "burglary of an unconnected building": "Burglary of an unconnected building",
  business_burglary: "Business and community burglary",
  business_and_community: "Business and community burglary",
  "business and community burglary": "Business and community burglary",
  shoplifting: "Shoplifting",
  theft_from_person: "Theft from the person",
  "theft from the person": "Theft from the person",
  personal_robbery: "Robbery of personal property",
  robbery: "Robbery of personal property",
  "robbery of personal property": "Robbery of personal property",
});

const YEAR_END_ALIASES = Object.freeze({
  "2026-06": "June 2026",
  "june 2026": "June 2026",
  "2026-03": "March 2026",
  "march 2026": "March 2026",
});

const VALID_BASES = new Set(["recorded", "assigned", "closures"]);
const SLUG_RE = /^[a-z0-9][a-z0-9_-]{1,80}$/;
const CAMPAIGN_ID_RE = /^CAMP-\d{2,4}$/;

const WDTK_REQUEST_URL_RE = /^https:\/\/www\.whatdotheyknow\.com\/request\/[a-z0-9_-]{3,200}$/i;

// ---------------------------------------------------------------------------
// Utility Helpers (pure, stateless, Web Crypto based)
// ---------------------------------------------------------------------------

async function sha256Hex(input) {
  const bytes = typeof input === "string" ? new TextEncoder().encode(input) : input;
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

function generateSecureTokenHex(byteLength = 32) {
  const buf = new Uint8Array(byteLength);
  crypto.getRandomValues(buf);
  return Array.from(buf, (b) => b.toString(16).padStart(2, "0")).join("");
}

async function constantTimeEqualHex(hexA, hexB) {
  const enc = new TextEncoder();
  const [hashA, hashB] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc.encode(String(hexA || ""))),
    crypto.subtle.digest("SHA-256", enc.encode(String(hexB || ""))),
  ]);
  if (typeof crypto.subtle.timingSafeEqual === "function") {
    return crypto.subtle.timingSafeEqual(hashA, hashB);
  }
  const a = new Uint8Array(hashA);
  const b = new Uint8Array(hashB);
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) {
    diff |= a[i] ^ b[i];
  }
  return diff === 0;
}

function buildCorsHeaders(env) {
  return {
    "Access-Control-Allow-Origin": env.ALLOWED_ORIGIN || "*",
    "Access-Control-Allow-Methods": "GET, POST, PATCH, DELETE, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, If-None-Match, X-Claim-Token",
    "Access-Control-Max-Age": "86400",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Observatory-Data-Plane": env.DATA_PLANE || "open_public_aggregate_only",
  };
}

async function jsonResponse(request, env, payload, options = {}) {
  const status = options.status ?? 200;
  const cacheControl =
    options.cacheControl ??
    (request.method === "GET" ? "public, max-age=300, stale-while-revalidate=3600" : "no-store");

  const body = JSON.stringify(payload);
  const headers = new Headers(buildCorsHeaders(env));
  headers.set("Content-Type", "application/json; charset=utf-8");
  headers.set("Cache-Control", cacheControl);

  if (options.extraHeaders) {
    for (const [k, v] of Object.entries(options.extraHeaders)) {
      headers.set(k, v);
    }
  }

  if (request.method === "GET" && status >= 200 && status < 300) {
    const digest = await sha256Hex(body);
    const etag = `W/"${digest.slice(0, 32)}"`;
    headers.set("ETag", etag);
    const ifNoneMatch = request.headers.get("If-None-Match");
    if (ifNoneMatch && ifNoneMatch.trim() === etag) {
      return new Response(null, { status: 304, headers });
    }
  }

  return new Response(body, { status, headers });
}

function errorResponse(request, env, status, code, message, details = undefined) {
  const payload = {
    error: { code, message, ...(details ? { details } : {}) },
    data_plane: env.DATA_PLANE || "open_public_aggregate_only",
  };
  return jsonResponse(request, env, payload, { status, cacheControl: "no-store" });
}

async function readBoundedText(stream, maxBytes) {
  if (!stream) return "";
  const reader = stream.getReader();
  const chunks = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > maxBytes) {
        await reader.cancel();
        throw new Error(`Payload exceeds maximum allowed size of ${maxBytes} bytes`);
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const merged = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    merged.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return new TextDecoder("utf-8", { fatal: true }).decode(merged);
}

async function readBoundedJsonBody(request, maxBytes) {
  const contentLength = Number(request.headers.get("Content-Length") || 0);
  if (Number.isFinite(contentLength) && contentLength > maxBytes) {
    throw new Error(`Request body exceeds ${maxBytes} byte limit`);
  }
  const text = await readBoundedText(request.body, maxBytes);
  if (!text.trim()) return {};
  return JSON.parse(text);
}

function cycle(env) {
  return env.CLAIM_CYCLE_DEFAULT || "2026-2027";
}
async function dataset(env, name) {
  const response = await env.ASSETS.fetch(new Request("https://assets.local/data/" + name + ".json"));
  if (!response.ok) throw new Error("asset unavailable");
  const raw = await readBoundedText(response.body, 1024 * 1024);
  return { data: JSON.parse(raw), raw };
}

const signature = (name) =>
  String(name || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
const rate = (num, den) => (den > 0 ? Number(((100 * num) / den).toFixed(2)) : null);
const alias = (map, k) => (Object.hasOwn(map, k) ? map[k] : k);

async function outcomes(request, env, url) {
  const q = url.searchParams;
  const basis = q.get("basis") || "recorded";
  const jurisdiction = q.get("jurisdiction") || "england_wales";
  if (
    jurisdiction !== "england_wales" ||
    (q.get("compare_jurisdiction") || jurisdiction) !== jurisdiction
  ) {
    return errorResponse(
      request,
      env,
      422,
      "incompatible_comparison",
      "This series covers England and Wales. Other jurisdictions have separate definitions.",
    );
  }
  if (!VALID_BASES.has(basis))
    return errorResponse(request, env, 400, "invalid_basis", "Choose recorded, assigned or closures.");
  if ((q.get("release") || RELEASE) !== RELEASE)
    return errorResponse(
      request,
      env,
      404,
      "vintage_unavailable",
      "Only the release of 22 October 2026 is available.",
    );
  const year = alias(YEAR_END_ALIASES, (q.get("year_end") || "2026-06").trim().toLowerCase());
  const area = signature(q.get("area"));
  const offence = alias(OFFENCE_ALIASES, (q.get("offence") || "").toLowerCase().trim());
  const { data, raw } = await dataset(env, "outcomes");
  if (!Object.hasOwn(data, year))
    return errorResponse(request, env, 404, "period_unavailable", "Choose 2026-03 or 2026-06.");
  const records = [];
  for (const [category, forces] of Object.entries(data[year])) {
    if (offence && offence !== "all" && signature(category) !== signature(offence)) continue;
    for (const [force, values] of Object.entries(forces)) {
      if (area && area !== "all" && area !== signature(force)) continue;
      const [
        recorded,
        pending,
        no_suspect,
        charge,
        closures,
        closures_no_suspect,
        closures_charge,
        expected_no_suspect_count,
        expected_charge_count,
        expected_pending_count,
      ] = values;
      const assigned = recorded - pending;
      const bad = force === "Humberside" && ["All burglary", "Home burglary"].includes(category);
      const close = basis === "closures";
      const denominator = close ? closures : basis === "assigned" ? assigned : recorded;
      const suppressed = bad && !close;
      records.push({
        year_ending: year,
        offence: category,
        force,
        comparison_withheld: suppressed,
        qa_status: bad
          ? "Negative pending source cells in 28K"
          : expected_charge_count == null
            ? "No comparable stratum"
            : "OK",
        counts: {
          recorded,
          pending,
          assigned,
          no_suspect,
          charge,
          closures,
          closures_no_suspect,
          closures_charge,
        },
        rates_pct: {
          basis,
          denominator,
          outcome_18_no_suspect_pct: suppressed
            ? null
            : rate(close ? closures_no_suspect : no_suspect, denominator),
          charge_or_summons_pct: suppressed ? null : rate(close ? closures_charge : charge, denominator),
          pending_share_pct: bad ? null : rate(pending, recorded),
        },
        reference_sets:
          basis === "recorded" && !bad
            ? { expected_no_suspect_count, expected_charge_count, expected_pending_count }
            : null,
      });
    }
  }
  if (!records.length)
    return errorResponse(
      request,
      env,
      404,
      "no_matching_series",
      "No exact area and offence match in this release.",
    );
  return jsonResponse(request, env, {
    contract_version: "1.0",
    query: {
      area: area || "all",
      offence: offence || "all",
      basis,
      year_end: year,
      release: RELEASE,
      jurisdiction,
    },
    metric_contract: {
      basis,
      unit: "police_recorded_offences_and_outcomes",
      comparability_tag: "exact",
      definition: {
        recorded: "Offences recorded during this year, including pending.",
        assigned: "Recorded offences with an assigned outcome.",
        closures: "Investigations closed during this year, including earlier offences.",
      }[basis],
      caveats: [
        "Charge or summons includes alternative offences. Convictions are a separate measure.",
        "Counts can be revised. Inspect pending shares and QA flags.",
      ],
    },
    lineage: {
      source_url:
        "https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables",
      licence: "OGL-v3.0",
      release_date: RELEASE,
      object_key: "/data/outcomes.json",
      sha256_digest: await sha256Hex(raw),
      served_from: "static_assets",
    },
    count: records.length,
    records,
  });
}

async function getClaims(env, filter = {}) {
  const clauses = [
    "cycle_key = ?",
    "status IN ('locked','submitted','responded')",
    "(status != 'locked' OR expires_at > strftime('%Y-%m-%dT%H:%M:%SZ','now'))",
  ];
  const params = [cycle(env)];
  for (const col of ["campaign_id", "authority_slug"]) {
    if (filter[col]) {
      clauses.push(col + " = ?");
      params.push(filter[col]);
    }
  }
  const query =
    "SELECT claim_id,campaign_id,authority_slug,authority_name,jurisdiction,statute,cycle_key,status,wdtk_request_url,locked_at,expires_at,submitted_at FROM foi_claims WHERE " +
    clauses.join(" AND ") +
    " ORDER BY campaign_id,authority_slug LIMIT 250";
  return (
    await env.DB.prepare(query)
      .bind(...params)
      .all()
  ).results;
}

async function campaigns(request, env) {
  const [{ data }, claims] = await Promise.all([dataset(env, "foi_bundle"), getClaims(env)]);
  const result = data.campaigns.map((c) => {
    const counts = { locked: 0, submitted: 0, responded: 0 };
    for (const row of claims) if (row.campaign_id === c.id) counts[row.status]++;
    return { ...c, campaign_id: c.id, cycle_key: cycle(env), active_slot_counts: counts };
  });
  return jsonResponse(
    request,
    env,
    {
      contract_version: "1.0",
      campaigns: result,
      legal_notice:
        "Reservations help avoid duplicates. Search existing requests before filing. The authority determines whether it will respond.",
    },
    { cacheControl: "no-store" },
  );
}

async function takeRateLimit(request, env, scope, limit) {
  const hour = new Date().toISOString().slice(0, 13);
  const salt = env.CLAIM_HMAC_SALT;
  if (!salt || salt.length < 32) return false;
  const encoder = new TextEncoder();
  const key = await crypto.subtle.importKey(
    "raw",
    encoder.encode(salt),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const ip = request.headers.get("CF-Connecting-IP") || "local";
  const mac = await crypto.subtle.sign("HMAC", key, encoder.encode([scope, ip, hour].join("|")));
  const hash = await sha256Hex(mac);
  const result = await env.DB.prepare(
    `INSERT INTO claim_rate_limits(bucket_hash,window_hour,expires_at)
    VALUES (?, ?, strftime('%Y-%m-%dT%H:%M:%SZ','now','+2 hours'))
    ON CONFLICT(bucket_hash,window_hour) DO UPDATE SET request_count=request_count+1
    WHERE request_count<?`,
  )
    .bind(hash, hour, limit)
    .run();
  return result.meta.changes === 1;
}

async function reserve(request, env, body) {
  const { campaign_id: id, authority_slug: slug } = body;
  if (!CAMPAIGN_ID_RE.test(id) || !SLUG_RE.test(slug))
    return errorResponse(request, env, 400, "invalid_slot", "Choose a campaign and authority.");
  const { data } = await dataset(env, "foi_bundle");
  const campaign = data.campaigns.find((c) => c.id === id);
  const link = data.links.find((l) => l.slot_key === [id, slug, cycle(env)].join(":"));
  if (!campaign || !link || !Object.hasOwn(JURISDICTIONS, link.jurisdiction)) {
    return errorResponse(
      request,
      env,
      404,
      "invalid_slot",
      "This authority is outside the selected campaign.",
    );
  }
  const limit = Math.min(5, Math.max(1, Number(env.RATE_LIMIT_CLAIMS_PER_HOUR) || 5));
  if (!(await takeRateLimit(request, env, "reserve", limit)))
    return errorResponse(request, env, 429, "rate_limited", "Please try again after the next UTC hour.");
  const raw = generateSecureTokenHex();
  const claimId = crypto.randomUUID();
  const expiry = new Date(
    Date.now() + Math.min(72, Math.max(1, Number(env.CLAIM_LOCK_TTL_HOURS) || 72)) * HOUR,
  )
    .toISOString()
    .replace(/\.\d{3}Z$/, "Z");
  const db = env.DB;
  const statute = link.jurisdiction === "Scotland" ? "FOISA_2002" : "FOIA_2000";
  // Register only catalogued campaigns. D1 batches run transactionally, and the
  // partial unique index serialises competing requests for the same slot.
  const batch = await db.batch([
    db
      .prepare(
        `INSERT INTO foi_campaigns(campaign_id,title,module,machine_tag,statute_scope,cycle_key,target_authority_count,section12_safeguards)
      VALUES (?,?,?,?,'FOIA_2000_AND_FOISA_2002',?,?,?) ON CONFLICT(campaign_id) DO NOTHING`,
      )
      .bind(
        id,
        campaign.title,
        campaign.module,
        campaign.machine_tag,
        cycle(env),
        campaign.link_count,
        JSON.stringify(campaign.section12_safeguards),
      ),
    db
      .prepare(
        `DELETE FROM foi_claims WHERE campaign_id=? AND authority_slug=? AND cycle_key=? AND status='locked'
      AND expires_at<=strftime('%Y-%m-%dT%H:%M:%SZ','now')`,
      )
      .bind(id, slug, cycle(env)),
    db
      .prepare(
        `INSERT INTO foi_claims(claim_id,campaign_id,authority_slug,authority_name,jurisdiction,statute,cycle_key,claim_token_hash,expires_at)
      VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING`,
      )
      .bind(
        claimId,
        id,
        slug,
        link.authority_name,
        JURISDICTIONS[link.jurisdiction],
        statute,
        cycle(env),
        await sha256Hex(raw),
        expiry,
      ),
  ]);
  if (!batch[2].meta.changes) {
    const [existing] = await getClaims(env, body);
    return jsonResponse(
      request,
      env,
      {
        error: {
          code: "slot_taken",
          message: "This slot has already been reserved or submitted. Check existing requests.",
        },
        existing_claim: existing,
      },
      { status: 409 },
    );
  }
  return jsonResponse(
    request,
    env,
    {
      claim_id: claimId,
      claim_token: raw,
      campaign_id: id,
      authority_slug: slug,
      cycle_key: cycle(env),
      expires_at: expiry,
      status: "locked",
      statute,
    },
    { status: 201 },
  );
}
// Only fixed upstream origins and validated path segments are used. No request
// headers, submitted letters, identities or cookies are forwarded.
async function publicRead(url, bytes = 192 * 1024) {
  const start = Date.now();
  let status = null;
  try {
    const response = await fetch(url, {
      redirect: "manual",
      signal: AbortSignal.timeout(9000),
      headers: {
        "User-Agent": "UK-Crime-Observatory/1.0 (+https://github.com/postrv/uk-crime-observatory)",
        Accept: "application/atom+xml,application/json,text/plain;q=0.8",
      },
    });
    status = response.status;
    if (!response.ok) {
      await response.body?.cancel();
      return {
        status,
        state: [403, 429].includes(status) ? "blocked" : status === 410 ? "withdrawn" : "missing",
        latency: Date.now() - start,
      };
    }
    const text = await readBoundedText(response.body, bytes);
    return { status, state: text.trim() ? "ok" : "empty", latency: Date.now() - start, text };
  } catch {
    return { status, state: status === 200 ? "schema_changed" : "missing", latency: Date.now() - start };
  }
}
function asJSON(result) {
  if (result.state !== "ok") return null;
  try {
    return JSON.parse(result.text);
  } catch {
    result.state = "schema_changed";
    return null;
  }
}
function atomEntries(result) {
  if (result.state !== "ok") return [];
  if (!/<feed\b/i.test(result.text) || !/<\/feed>/i.test(result.text)) {
    result.state = "schema_changed";
    return [];
  }
  const entries = result.text.match(/<entry\b[^>]*>[\s\S]*?<\/entry>/gi) || [];
  if (!entries.length) result.state = "empty";
  return entries;
}
function titleKey(title) {
  return signature(
    String(title || "")
      .replace(/&amp;|&#38;/gi, "&")
      .replace(/&quot;/gi, '"'),
  );
}
async function verifyPublished(link, url) {
  const key = url.split("/").pop();
  const meta = asJSON(await publicRead(url + ".json", 100 * 1024));
  if (
    meta?.public_body?.url_name === link.authority_slug &&
    meta.url_title === key &&
    titleKey(meta.title) === titleKey(link.subject)
  )
    return true;
  // Alaveteli can serve public Atom feeds while JSON is unavailable.
  const result = await publicRead(WDTK + "/feed/body/" + link.authority_slug);
  return atomEntries(result).some((entry) => {
    const title = entry.match(/<title\b[^>]*>([\s\S]*?)<\/title>/i)?.[1];
    const href = entry.match(/<link\b[^>]*href=["']([^"']+)["']/i)?.[1]?.split("#")[0];
    return href === url && titleKey(title) === titleKey(link.subject);
  });
}

async function changeClaim(request, env, body) {
  const token = request.headers.get("X-Claim-Token") || "";
  if (!/^[a-f0-9]{64}$/.test(token))
    return errorResponse(
      request,
      env,
      401,
      "missing_claim_token",
      "Supply your private reservation token.",
    );
  if (!/^[a-f0-9-]{36}$/.test(body.claim_id))
    return errorResponse(request, env, 400, "invalid_claim_id", "Missing or invalid reservation ID.");
  const sql =
    "claim_id=? AND cycle_key=? AND status='locked' AND expires_at>strftime('%Y-%m-%dT%H:%M:%SZ','now')";
  const args = [body.claim_id, cycle(env)];
  const row = await env.DB.prepare(
    "SELECT claim_token_hash,campaign_id,authority_slug FROM foi_claims WHERE " + sql,
  )
    .bind(...args)
    .first();
  if (!row)
    return errorResponse(
      request,
      env,
      409,
      "inactive_claim",
      "This reservation has expired, was released or already has a request.",
    );
  if (!(await constantTimeEqualHex(await sha256Hex(token), row.claim_token_hash)))
    return errorResponse(request, env, 403, "invalid_token", "Reservation token does not match.");
  let change, status;
  if (request.method === "DELETE") {
    change = await env.DB.prepare("DELETE FROM foi_claims WHERE " + sql)
      .bind(...args)
      .run();
    status = "released";
  } else {
    const url = body.wdtk_request_url;
    if (!WDTK_REQUEST_URL_RE.test(url))
      return errorResponse(
        request,
        env,
        400,
        "invalid_url",
        "Use the public WhatDoTheyKnow request URL without any fragment or query string.",
      );
    if (!(await takeRateLimit(request, env, "confirm", 10)))
      return errorResponse(request, env, 429, "rate_limited", "Try again after the next UTC hour.");
    const { data } = await dataset(env, "foi_bundle");
    const link = data.links.find(
      (l) => l.campaign_id === row.campaign_id && l.authority_slug === row.authority_slug,
    );
    if (!link || !(await verifyPublished(link, url)))
      return errorResponse(
        request,
        env,
        422,
        "unverified_request",
        "Could not verify the authority and original campaign title on WhatDoTheyKnow. Check the link or try later. Do not send a second request.",
      );
    change = await env.DB.prepare(
      `UPDATE foi_claims SET status='submitted',wdtk_request_url=?,
      submitted_at=strftime('%Y-%m-%dT%H:%M:%SZ','now'),updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE ` +
        sql,
    )
      .bind(url, ...args)
      .run();
    status = "submitted";
  }
  if (!change.meta.changes)
    return errorResponse(request, env, 409, "inactive_claim", "Reservation is no longer active.");
  return jsonResponse(request, env, {
    claim_id: body.claim_id,
    status,
    wdtk_request_url: body.wdtk_request_url,
  });
}

async function claims(request, env, url) {
  if (!env.DB)
    return errorResponse(
      request,
      env,
      503,
      "service_unavailable",
      "Shared reservations temporarily unavailable.",
    );
  if (request.method === "GET") {
    const q = url.searchParams;
    const filter = { campaign_id: q.get("campaign_id"), authority_slug: q.get("authority_slug") };
    if (
      (filter.campaign_id && !CAMPAIGN_ID_RE.test(filter.campaign_id)) ||
      (filter.authority_slug && !SLUG_RE.test(filter.authority_slug)) ||
      (q.has("cycle_key") && q.get("cycle_key") !== cycle(env))
    )
      return errorResponse(request, env, 400, "invalid_filter", "Unsupported slot filter.");
    const rows = await getClaims(env, filter);
    return jsonResponse(
      request,
      env,
      { cycle_key: cycle(env), active_claims_count: rows.length, claims: rows },
      { cacheControl: "no-store" },
    );
  }
  if (!["POST", "PATCH", "DELETE"].includes(request.method))
    return errorResponse(request, env, 405, "method_not_allowed", "Unsupported action.");
  if (request.headers.has("Origin") && request.headers.get("Origin") !== url.origin)
    return errorResponse(
      request,
      env,
      403,
      "origin_denied",
      "Open the observatory to manage reservations.",
    );
  if (!/^application\/json\b/i.test(request.headers.get("Content-Type") || ""))
    return errorResponse(request, env, 415, "invalid_content_type", "Use application/json.");
  if (!env.CLAIM_HMAC_SALT || env.CLAIM_HMAC_SALT.length < 32)
    return errorResponse(request, env, 503, "service_unavailable", "Reservation service unavailable.");
  let body;
  try {
    body = await readBoundedJsonBody(request, 4096);
  } catch {
    return errorResponse(request, env, 400, "invalid_payload", "Expected a small JSON object.");
  }
  const allowed =
    request.method === "POST"
      ? ["campaign_id", "authority_slug"]
      : request.method === "PATCH"
        ? ["claim_id", "wdtk_request_url"]
        : ["claim_id"];
  if (
    !body ||
    typeof body !== "object" ||
    Array.isArray(body) ||
    Object.keys(body).length !== allowed.length ||
    allowed.some((k) => typeof body[k] !== "string")
  ) {
    return errorResponse(
      request,
      env,
      400,
      "invalid_payload",
      "Provide only the required fields. Never include your personal details.",
    );
  }
  return request.method === "POST" ? reserve(request, env, body) : changeClaim(request, env, body);
}

function dailySummary(probe) {
  const input = asJSON(probe);
  if (!input || input.schema_version !== 1 || !Number.isFinite(Date.parse(input.checked_at))) {
    if (probe.state === "ok") probe.state = "schema_changed";
    return null;
  }
  const snapshot = { checked_at: new Date(input.checked_at).toISOString() };
  if (Date.now() - Date.parse(input.checked_at) > 48 * HOUR) probe.state = "stale";
  for (const [key, fields] of Object.entries({
    wdtk: ["feeds_ok", "feeds_tested", "events", "responses"],
    police_uk: [
      "lag_days",
      "providers",
      "months",
      "missing_provider_months",
      "backfilled_provider_months",
    ],
    home_office: [],
  })) {
    const source = input[key] || {};
    snapshot[key] = {
      status: ["ok", "partial"].includes(source.status) ? source.status : "unavailable",
    };
    for (const f of fields)
      if (Number.isSafeInteger(source[f]) && source[f] >= 0) snapshot[key][f] = source[f];
  }
  const { police_uk: p, home_office: h } = input;
  if (MONTH.test(p?.latest_month)) snapshot.police_uk.latest_month = p.latest_month;
  if (
    Array.isArray(p?.latest_gap_slugs) &&
    p.latest_gap_slugs.length < 60 &&
    p.latest_gap_slugs.every((s) => typeof s === "string" && SLUG_RE.test(s))
  )
    snapshot.police_uk.latest_gap_slugs = p.latest_gap_slugs;
  if (MONTH.test(h?.newest_period)) snapshot.home_office.newest_period = h.newest_period;
  if (/^20\d{2}-\d\d-\d\d$/.test(h?.pinned_release))
    snapshot.home_office.pinned_release = h.pinned_release;
  if (typeof h?.review_required === "boolean") snapshot.home_office.review_required = h.review_required;
  return snapshot;
}

const probes = [
  ["police_uk_street_dates", "Police.uk street crime publication", "crime_observatory"],
  ["wdtk_public_feed", "WhatDoTheyKnow authority sample", "foi_flywheel"],
  ["daily_release_check", "Daily public source audit", "crime_observatory"],
];
const isReply = (entry) =>
  /class=(?:"|&quot;)requester(?:"|&quot;)(?:>|&gt;)\s*Response by/i.test(entry);

// Check one submitted campaign per run in oldest-checked order. Keep only the
// confirmation status. No requester, reply text or attachments enter D1.
async function pollSubmission(db, env) {
  const row = await db
    .prepare(
      "SELECT claim_id, wdtk_request_url FROM foi_claims WHERE cycle_key=? AND status='submitted' ORDER BY updated_at, claim_id LIMIT 1",
    )
    .bind(cycle(env))
    .first();
  if (!row || !WDTK_REQUEST_URL_RE.test(row.wdtk_request_url)) return null;
  const result = await publicRead(WDTK + "/feed" + new URL(row.wdtk_request_url).pathname);
  const found = atomEntries(result).some(isReply);
  if (result.state === "withdrawn") {
    await db
      .prepare("DELETE FROM foi_claims WHERE claim_id=? AND status='submitted'")
      .bind(row.claim_id)
      .run();
  } else {
    await db
      .prepare(
        "UPDATE foi_claims SET status=?,updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE claim_id=? AND status='submitted'",
      )
      .bind(found ? "responded" : "submitted", row.claim_id)
      .run();
  }
  return { state: result.state, response_observed: found };
}

async function runProbes(controller, env) {
  const db = env.DB;
  const authority = ["dorset_police", "home_office", "police_scotland", "psni"][
    Math.floor(controller.scheduledTime / (6 * HOUR)) % 4
  ];
  const [police, atom, daily, submitted] = await Promise.all([
    publicRead("https://data.police.uk/api/crime-last-updated", 8192),
    publicRead(WDTK + "/feed/body/" + authority),
    publicRead(DAILY, 16384),
    pollSubmission(db, env),
  ]);
  const snapshot = dailySummary(daily);
  const p = asJSON(police);
  const month = typeof p?.date === "string" ? p.date.slice(0, 7) : "";
  let latest = null,
    lag = null,
    gaps = null,
    gapsChecked = null;
  if (MONTH.test(month)) {
    latest = month;
    const [year, m] = month.split("-").map(Number);
    lag = Math.floor((Date.now() - Date.UTC(year, m, 0)) / (24 * HOUR));
    if (lag > 95) police.state = "stale";
    const audit = snapshot?.police_uk;
    if (audit?.status === "ok" && audit.latest_month === month && audit.latest_gap_slugs) {
      gaps = audit.latest_gap_slugs;
      gapsChecked = snapshot.checked_at;
    } else {
      // Stop-and-search omissions are not evidence of a missing street-crime upload.
      const baseline = (await dataset(env, "health_bundle")).data.police_uk;
      if (baseline.latest_month === month) {
        gaps = baseline.force_rows.filter((r) => r.by_month[month]?.s === "missing").map((r) => r.id);
        gapsChecked = baseline.checked_at;
      }
    }
  } else if (police.state === "ok") police.state = "schema_changed";
  const entries = atomEntries(atom);
  const replies = entries.filter(isReply).length;
  const values = [
    [police, latest, lag, { missing_forces: gaps, gaps_checked_at: gapsChecked }],
    [
      atom,
      null,
      null,
      {
        authority_slug: authority,
        event_count: entries.length,
        response_count: replies,
        submitted_request_probe: submitted,
      },
    ],
    [daily, snapshot?.home_office?.newest_period || null, null, { summary: snapshot }],
  ];
  // Keep the latest record per source. One indexed lookup per probe at read time.
  const writes = probes.map(([id, name, module], i) => {
    const [probe, period, days, detail] = values[i];
    return db
      .prepare(
        `INSERT INTO source_health(source_id,source_name,module,jurisdiction,state,http_status,latency_ms,latest_period,lag_days,missing_force_count,detail_json)
      VALUES (?,?,?,'uk_wide',?,?,?,?,?,?,?)`,
      )
      .bind(
        id,
        name,
        module,
        probe.state,
        probe.status,
        probe.latency,
        period,
        days,
        i === 0 ? (gaps?.length ?? 0) : 0,
        JSON.stringify(detail),
      );
  });
  await db.batch([
    ...writes,
    db.prepare(
      "DELETE FROM source_health WHERE check_id NOT IN (SELECT MAX(check_id) FROM source_health GROUP BY source_id)",
    ),
    db.prepare("DELETE FROM claim_rate_limits WHERE expires_at <= strftime('%Y-%m-%dT%H:%M:%SZ','now')"),
    db.prepare(
      "DELETE FROM foi_claims WHERE status IN ('expired','released') OR (status='locked' AND expires_at <= strftime('%Y-%m-%dT%H:%M:%SZ','now')) OR (status IN ('submitted','responded') AND submitted_at < strftime('%Y-%m-%dT%H:%M:%SZ','now','-1 year'))",
    ),
  ]);
  console.log(
    JSON.stringify({
      event: "source_probe",
      police: police.state,
      authority,
      atom: atom.state,
      daily: daily.state,
    }),
  );
}

async function health(env) {
  const list = await env.DB.prepare(
    "SELECT source_id,source_name,state,http_status,latest_period,lag_days,latency_ms,detail_json,checked_at FROM v_latest_source_health ORDER BY source_id LIMIT 20",
  ).all();
  const sources = list.results.map(({ detail_json, ...r }) => {
    const detail = JSON.parse(detail_json);
    if (Date.now() - Date.parse(r.checked_at) > 13 * HOUR) r.state = "stale";
    return { ...r, detail, missing_force_count: detail.missing_forces?.length ?? null };
  });
  const daily = sources.find((s) => s.source_id === "daily_release_check")?.detail.summary;
  const counts = {};
  for (const source of sources) counts[source.state] = (counts[source.state] || 0) + 1;
  return {
    service: "uk-crime-observatory-api",
    status: !sources.length
      ? "awaiting_probe"
      : sources.length !== probes.length || sources.some((s) => s.state !== "ok")
        ? "degraded"
        : "ok",
    last_probe_at:
      sources
        .map((s) => s.checked_at)
        .sort()
        .at(-1) || null,
    failure_state_counts: counts,
    sources,
    daily_summary: daily || null,
    release: RELEASE,
  };
}

async function api(request, env, url, path) {
  if (path === "/v1/foi/claims") return claims(request, env, url);
  if (request.method !== "GET")
    return errorResponse(request, env, 405, "method_not_allowed", "Use GET.");
  if (path === "/v1/outcomes") return outcomes(request, env, url);
  if (path === "/v1/outcomes/diff") {
    return errorResponse(
      request,
      env,
      404,
      "vintage_pair_not_found",
      "Only one release is available. Comparisons require two independent releases of the same cohort.",
    );
  }
  if (path === "/v1/health")
    return jsonResponse(request, env, await health(env), { cacheControl: "public, max-age=60" });
  if (path === "/v1/gaps") {
    const [state, asset] = await Promise.all([health(env), dataset(env, "health_bundle")]);
    return jsonResponse(request, env, {
      live_probe: state.sources.find((s) => s.source_id === "police_uk_street_dates") || null,
      daily_summary: state.daily_summary,
      matrix: asset.data.police_uk,
      permanent_blackouts: [{ stream: "police_uk_court_outcomes", unavailable_since: "2019-06" }],
    });
  }
  if (path === "/v1/foi/campaigns") return campaigns(request, env);
  if (path === "/v1/predictions") {
    const { data } = await dataset(env, "prospective_predictions");
    return jsonResponse(request, env, {
      ...data,
      register_root_sha256: data.chain_integrity.root_hash,
      count: data.predictions.length,
      served_from: "static_assets",
    });
  }
  if (path === "/v1/accountability") {
    const { data } = await dataset(env, "accountability_bundle");
    const entries = data.register.filter((row) =>
      ["module", "status", "area"].every(
        (field) =>
          !url.searchParams.has(field) ||
          signature(row[field]) === signature(url.searchParams.get(field)),
      ),
    );
    return jsonResponse(request, env, {
      entries,
      count: entries.length,
      served_from: "static_assets",
      governance_charter: { right_of_reply: true, null_results_published: true },
    });
  }
  return errorResponse(request, env, 404, "not_found", "Unknown API route.");
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";
    if (!path.startsWith("/v1/")) return env.ASSETS.fetch(request);
    if (request.method === "OPTIONS")
      return new Response(null, { status: 204, headers: buildCorsHeaders(env) });
    try {
      if (url.search.length > 1024)
        return errorResponse(request, env, 414, "query_too_long", "Shorten your query.");
      return await api(request, env, url, path);
    } catch {
      console.error(JSON.stringify({ event: "api_unavailable", method: request.method }));
      return errorResponse(
        request,
        env,
        503,
        "service_unavailable",
        "Temporary service failure. Please retry later.",
      );
    }
  },
  async scheduled(controller, env) {
    await runProbes(controller, env);
  },
};
