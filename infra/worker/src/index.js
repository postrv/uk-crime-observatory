/**
 * UK Crime Observatory. Public metadata from static assets, aggregate probes and
 * time-limited shared coordination in D1. No FOI is sent by this application.
 */
import {SITE_RELEASE, activeRegister, expireReviews, publicCoverage} from "./active.js";
import {intakeStatus, runIntake} from "./intake.js";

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

const PILOT_OFFENCES = new Set([
  "All burglary",
  "Home burglary",
  "Burglary of an unconnected building",
  "Business and community burglary",
  "Shoplifting",
  "Theft from the person",
  "Robbery of personal property",
]);

const ALL_CRIME_OFFENCE_ALIASES = Object.freeze({
  ...OFFENCE_ALIASES,
  // Only a request explicitly scoped to all_crime can override the legacy
  // pilot's personal-property robbery shorthand.
  robbery: "All robbery",
  all_recorded_crime: "All recorded crime (excl. fraud)",
  "all recorded crime": "All recorded crime (excl. fraud)",
  "all recorded crime (excl. fraud)": "All recorded crime (excl. fraud)",
  indictable_serious_composite: "Indictable & serious offence composite",
  homicide: "Homicide",
  unlawful_driving_death_injury: "Death or serious injury - unlawful driving",
  violence_with_injury: "Violence with injury",
  "violence with injury": "Violence with injury",
  violence_without_injury: "Violence without injury",
  "violence without injury": "Violence without injury",
  stalking_and_harassment: "Stalking and harassment",
  rape: "Rape",
  other_sexual_offences: "Other sexual offences",
  all_robbery: "All robbery",
  robbery_personal: "Robbery of personal property",
  robbery_business: "Robbery of business property",
  business_robbery: "Robbery of business property",
  burglary_unconnected: "Burglary of an unconnected building",
  burglary_business: "Business and community burglary",
  vehicle_offences: "Vehicle offences",
  vehicle_crime: "Vehicle offences",
  "vehicle-crime": "Vehicle offences",
  "theft-from-the-person": "Theft from the person",
  bicycle_theft: "Bicycle theft",
  "bicycle-theft": "Bicycle theft",
  other_theft: "All other theft offences",
  "other-theft": "All other theft offences",
  criminal_damage_and_arson: "Criminal damage and arson",
  "criminal-damage-arson": "Criminal damage and arson",
  arson: "Arson",
  trafficking_of_drugs: "Trafficking of drugs",
  drug_trafficking: "Trafficking of drugs",
  possession_of_drugs: "Possession of drugs",
  drug_possession: "Possession of drugs",
  possession_of_weapons: "Possession of weapons offences",
  "possession-of-weapons": "Possession of weapons offences",
  public_order: "Public order offences",
  "public-order": "Public order offences",
  misc_crimes_against_society: "Miscellaneous crimes against society",
  miscellaneous: "Miscellaneous crimes against society",
});

const YEAR_END_ALIASES = Object.freeze({
  "2026-06": "June 2026",
  "june 2026": "June 2026",
  "2026-03": "March 2026",
  "march 2026": "March 2026",
});

const ALL_CRIME_YEAR_END_ALIASES = Object.freeze({
  ...YEAR_END_ALIASES,
  "2025-06": "June 2025",
  "june 2025": "June 2025",
  "2025-03": "March 2025",
  "march 2025": "March 2025",
});

const RESIDENTIAL_BURGLARY_OFFENCES = new Set([
  "Home burglary",
  "Burglary of an unconnected building",
]);

const MAX_STATIC_ASSET_BYTES = 2 * 1024 * 1024;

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
async function rawAsset(env, assetPath, maxBytes = MAX_STATIC_ASSET_BYTES) {
  const response = await env.ASSETS.fetch(new Request("https://assets.local" + assetPath));
  if (!response.ok) return null;
  return readBoundedText(response.body, maxBytes);
}
async function dataset(env, name, maxBytes = MAX_STATIC_ASSET_BYTES) {
  const raw = await rawAsset(env, "/data/" + name + ".json", maxBytes);
  if (raw == null) throw new Error("asset unavailable");
  return { data: JSON.parse(raw), raw };
}

const signature = (name) =>
  String(name || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
const rate = (num, den) => (den > 0 ? Number(((100 * num) / den).toFixed(2)) : null);
const perUnit = (num, denom, scale) =>
  denom > 0 ? Number(((scale * num) / denom).toFixed(2)) : null;
const alias = (map, k) => (Object.hasOwn(map, k) ? map[k] : k);
const ALL_CRIME_SIG_MAP = Object.freeze(
  Object.fromEntries(
    Object.values(ALL_CRIME_OFFENCE_ALIASES).map((name) => [signature(name), name]),
  ),
);

function resolveAllCrimeOffence(rawParam) {
  if (!rawParam) return "";
  const lower = rawParam.toLowerCase().trim();
  if (lower === "all") return "all";
  if (Object.hasOwn(ALL_CRIME_OFFENCE_ALIASES, lower)) return ALL_CRIME_OFFENCE_ALIASES[lower];
  const sig = signature(lower);
  return Object.hasOwn(ALL_CRIME_SIG_MAP, sig) ? ALL_CRIME_SIG_MAP[sig] : lower;
}

async function allCrimeOutcomes(request, env, { area, offence, basis, yearParam, jurisdiction }) {
  const year = alias(ALL_CRIME_YEAR_END_ALIASES, yearParam);
  const [loaded, dirRaw] = await Promise.all([
    dataset(env, "all_crime_outcomes"),
    rawAsset(env, "/data/forces_directory.json"),
  ]);
  const { data, raw } = loaded;
  if (!Object.hasOwn(data.periods || {}, year)) {
    return errorResponse(
      request,
      env,
      404,
      "period_unavailable",
      "Choose 2025-03, 2025-06, 2026-03 or 2026-06.",
    );
  }
  const forceMeta = new Map();
  if (dirRaw) {
    try {
      const dir = JSON.parse(dirRaw);
      for (const f of dir.forces || []) forceMeta.set(f.force_name, f);
    } catch {
      // Optional directory enrichment; outcomes still serve cleanly without per-100k metadata.
    }
  }
  const records = [];
  for (const [category, forces] of Object.entries(data.periods[year])) {
    if (offence && offence !== "all" && signature(category) !== signature(offence)) continue;
    for (const [force, values] of Object.entries(forces)) {
      if (area && area !== "all" && area !== signature(force)) continue;
      const [
        recorded,
        pending,
        charge,
        oocd,
        evidential_victim_nosupport,
        evidential_suspect_id,
        no_suspect,
        other_outcomes,
        closures,
        closures_charge,
        closures_oocd,
        closures_victim_nosupport,
        closures_suspect_id,
        closures_no_suspect,
        closures_other,
        expected_no_suspect_count,
        expected_charge_count,
        expected_victim_nosupport_count,
        expected_suspect_id_count,
        expected_pending_count,
        qa,
      ] = values;
      const assigned = recorded - pending;
      const bad = typeof qa === "string" && qa !== "OK" && /negative/i.test(qa);
      const close = basis === "closures";
      const denominator = close ? closures : basis === "assigned" ? assigned : recorded;
      const suppressed = bad && !close;
      const pop = forceMeta.get(force);
      const suppressCapita = Boolean(pop?.suppress_per_capita_default);
      const per100k = pop
        ? {
            rate_per_100k_population:
              suppressCapita || !pop.population_mid2025
                ? null
                : perUnit(recorded, pop.population_mid2025, 100000),
            ...(RESIDENTIAL_BURGLARY_OFFENCES.has(category)
              ? {
                  rate_per_10k_households:
                    suppressCapita || !pop.households_2025_proj
                      ? null
                      : perUnit(recorded, pop.households_2025_proj, 10000),
                }
              : {}),
            population_mid2025: pop.population_mid2025 ?? null,
            suppress_per_capita_default: suppressCapita,
            denominator_caveat: pop.denominator_caveat ?? null,
          }
        : null;
      records.push({
        year_ending: year,
        offence: category,
        force,
        comparison_withheld: suppressed,
        qa_status: qa || "OK",
        counts: {
          recorded,
          pending,
          assigned,
          charge,
          oocd,
          evidential_victim_nosupport,
          evidential_suspect_id,
          no_suspect,
          other_outcomes,
          closures,
          closures_charge,
          closures_oocd,
          closures_victim_nosupport,
          closures_suspect_id,
          closures_no_suspect,
          closures_other,
        },
        rates_pct: {
          basis,
          denominator,
          charge_or_summons_pct: suppressed ? null : rate(close ? closures_charge : charge, denominator),
          oocd_pct: suppressed ? null : rate(close ? closures_oocd : oocd, denominator),
          evidential_victim_nosupport_pct: suppressed
            ? null
            : rate(close ? closures_victim_nosupport : evidential_victim_nosupport, denominator),
          evidential_suspect_id_pct: suppressed
            ? null
            : rate(close ? closures_suspect_id : evidential_suspect_id, denominator),
          outcome_18_no_suspect_pct: suppressed
            ? null
            : rate(close ? closures_no_suspect : no_suspect, denominator),
          other_outcomes_pct: suppressed
            ? null
            : rate(close ? closures_other : other_outcomes, denominator),
          pending_share_pct: bad ? null : rate(pending, recorded),
        },
        per_100k: per100k,
        reference_sets:
          basis === "recorded" && !bad && expected_charge_count != null
            ? {
                expected_no_suspect_count,
                expected_charge_count,
                expected_victim_nosupport_count,
                expected_suspect_id_count,
                expected_pending_count,
              }
            : null,
      });
    }
  }
  if (!records.length) {
    return errorResponse(
      request,
      env,
      404,
      "no_matching_series",
      "No exact area and offence match in this release.",
    );
  }
  return jsonResponse(request, env, {
    contract_version: "2.0",
    scope: "all_crime",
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
        recorded: "Offences recorded during this year, including pending (Outcome 0).",
        assigned: "Recorded offences with an assigned outcome (excluding Outcome 0).",
        closures: "Investigations closed during this year, including earlier offences.",
      }[basis],
      caveats: [
        "Charge or summons (Outcome 1) includes alternative offences. Convictions are a separate MoJ/CPS measure.",
        "Out-of-court disposals cover Outcomes 2, 3, 6, 7 and 8. Taken into consideration (4) is grouped with other outcomes.",
        "The selected serious offence composite is a custom group. These tables do not specify mode of trial.",
        "Territorial counts exclude British Transport Police. Categories overlap and must not be summed.",
        "Evidential difficulties distinguish victim non-support (Outcomes 14+16) from suspect-identified evidential barriers (Outcome 15) and no-suspect closures (Outcome 18).",
        "City of London resident population (~15,600) understates daytime exposure; per-100k rates are suppressed by default.",
      ],
    },
    lineage: {
      source_url:
        "https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables",
      licence: "OGL-v3.0",
      release_date: RELEASE,
      object_key: "/data/all_crime_outcomes.json",
      sha256_digest: await sha256Hex(raw),
      served_from: "static_assets",
    },
    count: records.length,
    records,
  });
}

async function outcomes(request, env, url) {
  const q = url.searchParams;
  const basis = q.get("basis") || "recorded";
  const jurisdiction = q.get("jurisdiction") || "england_wales";
  const scope = (q.get("scope") || "").trim().toLowerCase();
  if (scope && !["pilot", "v01", "all_crime"].includes(scope)) {
    return errorResponse(request, env, 400, "invalid_scope", "Choose pilot or all_crime.");
  }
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
  const yearParam = (q.get("year_end") || "2026-06").trim().toLowerCase();
  const area = signature(q.get("area"));
  const rawOffence = (q.get("offence") || "").trim();
  const offence = alias(OFFENCE_ALIASES, rawOffence.toLowerCase());
  const resolvedAllCrime = resolveAllCrimeOffence(rawOffence);
  const recognizedByPilot = [...PILOT_OFFENCES].some(name => signature(name) === signature(offence));
  const isV2OnlyOffence = Boolean(
    resolvedAllCrime &&
      resolvedAllCrime !== "all" &&
      Object.hasOwn(ALL_CRIME_SIG_MAP, signature(resolvedAllCrime)) &&
      !recognizedByPilot,
  );
  if (scope === "all_crime" || (scope !== "pilot" && scope !== "v01" && isV2OnlyOffence)) {
    return allCrimeOutcomes(request, env, {
      area,
      offence: resolvedAllCrime,
      basis,
      yearParam,
      jurisdiction,
    });
  }
  const year = alias(YEAR_END_ALIASES, yearParam);
  const { data, raw } = await dataset(env, "outcomes");
  if (!Object.hasOwn(data, year))
    return errorResponse(
      request,
      env,
      404,
      "period_unavailable",
      "Choose 2026-03 or 2026-06, or pass scope=all_crime for 2025-03 / 2025-06.",
    );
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
    " ORDER BY campaign_id,authority_slug LIMIT 500";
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

async function offenceCodes(request, env, query) {
  for (const key of query.keys()) {
    if (!["code", "q", "release"].includes(key) || query.getAll(key).length > 1) {
      return errorResponse(request, env, 400, "invalid_parameter",
        "Use code for an exact Home Office code, q for text search, or release to specify the release.");
    }
  }
  if (query.has("release") && query.get("release") !== RELEASE) {
    return errorResponse(request, env, 404, "vintage_unavailable", "Only the release of 22 October 2026 is available.");
  }
  const exact = query.get("code")?.trim().toUpperCase();
  const term = query.get("q")?.trim().toLowerCase();
  if (exact === "" || term === "" || exact?.length > 32 || term?.length > 200) {
    return errorResponse(request, env, 400, "invalid_search",
      "Supply a non-empty code up to 32 characters or search text up to 200 characters.");
  }
  // Codes include both decimal points and slashes. The punctuation-insensitive
  // comparison used for names would silently merge distinct code searches.
  const { data, raw } = await dataset(env, "code_index");
  const codes = data.codes.filter(entry =>
    (!exact || exact === entry.code) &&
    (!term || (entry.code + " " + entry.title).toLowerCase().includes(term))
  );
  if (!codes.length) {
    return errorResponse(request, env, 404, "no_matching_code", "No matching Home Office code in this release.");
  }
  return jsonResponse(request, env, {
    ...data,
    codes,
    count: codes.length,
    definitions: {
      rows: "Indices follow periods, then forces, then fields. Each row counts offences recorded in the year.",
      totals: "Signed counts for the 43 territorial forces. The separate British Transport Police row is excluded.",
      qa: "For each period, force indices with negative source cells. Avoid rate comparisons for those cells.",
      expired: "The workbook marks the code as expired. Recorded counts are unavailable and shown as null.",
      o14: "Evidential difficulties, suspect not identified and victim support unavailable.",
      o15: "Evidential difficulties, suspect identified and victim supports action.",
      o16: "Evidential difficulties, suspect identified and victim support unavailable.",
      oocd: "Out-of-court disposals (2, 3, 6, 7 and 8). Outcome 4 is in other.",
      no_suspect: "Investigation complete, no suspect identified (18).",
    },
    lineage: {
      object_key: "/data/code_index.json",
      source_url: "https://www.gov.uk/government/statistical-data-sets/police-recorded-crime-and-outcomes-open-data-tables",
      licence: "OGL-v3.0",
      sha256_digest: await sha256Hex(raw),
      served_from: "static_assets",
    },
  }, { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" });
}

async function interventions(request, env, query) {
  for (const key of query.keys()) {
    if (!["domain", "id", "public_only"].includes(key) || query.getAll(key).length > 1) {
      return errorResponse(
        request,
        env,
        400,
        "invalid_parameter",
        "Use domain, id or public_only=true|false.",
      );
    }
  }
  const idFilter = (query.get("id") || "").trim().toUpperCase();
  const domainFilter = signature(query.get("domain"));
  const publicOnlyRaw = (query.get("public_only") || "").trim().toLowerCase();
  if (publicOnlyRaw && !["true", "false"].includes(publicOnlyRaw)) {
    return errorResponse(request, env, 400, "invalid_parameter", "public_only must be true or false.");
  }
  const { data, raw } = await dataset(env, "intervention_register");
  const items = (data.interventions || []).filter((item) => {
    if (idFilter && String(item.id || "").toUpperCase() !== idFilter) return false;
    if (domainFilter && signature(item.domain) !== domainFilter) return false;
    if (publicOnlyRaw === "true" && item.public_data_eligible !== true) return false;
    if (publicOnlyRaw === "false" && item.public_data_eligible !== false) return false;
    return true;
  });
  if ((idFilter || domainFilter || publicOnlyRaw) && !items.length) {
    return errorResponse(
      request,
      env,
      404,
      "no_matching_intervention",
      "No registered intervention matched the requested filter.",
    );
  }
  return jsonResponse(
    request,
    env,
    {
      ...data,
      count: items.length,
      interventions: items,
      lineage: {
        object_key: "/data/intervention_register.json",
        sha256_digest: await sha256Hex(raw),
        served_from: "static_assets",
      },
    },
    { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
  );
}

async function historical(request, env, query) {
  for (const key of query.keys()) {
    if (!["series", "force", "offence"].includes(key) || query.getAll(key).length > 1) {
      return errorResponse(
        request,
        env,
        400,
        "invalid_parameter",
        "Use series (pfa, knife, police_uk_monthly, all), force or offence.",
      );
    }
  }
  const series = (query.get("series") || "all").trim().toLowerCase();
  if (!["all", "pfa", "knife", "police_uk_monthly"].includes(series)) {
    return errorResponse(
      request,
      env,
      400,
      "invalid_series",
      "Choose series pfa, knife, police_uk_monthly or all.",
    );
  }
  const forceParam = (query.get("force") || "").trim();
  const forceSig = signature(forceParam);
  const offenceParam = (query.get("offence") || "").trim();
  const resolvedOffence = offenceParam ? resolveAllCrimeOffence(offenceParam) : "";
  const offenceSig = signature(resolvedOffence || offenceParam);
  if ((query.has("force") && !forceSig) || (query.has("offence") && !offenceSig)) {
    return errorResponse(request, env, 400, "invalid_parameter", "Provide a non-empty force or offence.");
  }
  if (forceSig && offenceSig && (series === "knife" || series === "police_uk_monthly")) {
    return errorResponse(request, env, 400, "unsupported_cross_tabulation",
      "This summary supports a force total or a category total separately. Use the downloadable table for both filters.");
  }
  const { data, raw } = await dataset(env, "historical_summary");
  const lineage = {
    object_key: "/data/historical_summary.json",
    licence: "OGL-v3.0",
    sha256_digest: await sha256Hex(raw),
    served_from: "static_assets",
  };
  if (series === "all" && !forceSig && !offenceSig) {
    return jsonResponse(
      request,
      env,
      {
        schema_version: data.schema_version,
        generated_at_utc: data.generated_at_utc,
        release_date: data.release_date,
        series: "all",
        pfa_quarterly: {
          quarters: data.pfa_quarterly.quarters,
          offences: Object.keys(data.pfa_quarterly.national_ew43 || {}),
          national_ew43: data.pfa_quarterly.national_ew43,
          forces_count: Object.keys(data.pfa_quarterly.forces || {}).length,
        },
        knife_quarterly: {
          quarters: data.knife_quarterly.quarters,
          offences: Object.keys(data.knife_quarterly.national_ew43 || {}),
          national_ew43: data.knife_quarterly.national_ew43,
          ndqis_methodology_note: data.knife_quarterly.ndqis_methodology_note,
          forces_count: Object.keys(data.knife_quarterly.forces || {}).length,
        },
        police_uk_monthly: {
          months: data.police_uk_monthly.months,
          categories: Object.keys(data.police_uk_monthly.national_reported_sum || {}),
          national_reported_sum: data.police_uk_monthly.national_reported_sum,
          coverage: data.police_uk_monthly.coverage,
        },
        csp_panel_meta: data.csp_panel_meta,
        downloads: data.downloads,
        lineage,
      },
      { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
    );
  }
  const matchKey = (obj, sig) =>
    Object.keys(obj || {}).find((k) => signature(k) === sig) || null;
  if (series === "pfa" || (series === "all" && (forceSig || offenceSig))) {
    const pfa = data.pfa_quarterly;
    const out = { quarters: pfa.quarters, series: "pfa", downloads: data.downloads };
    if (forceSig) {
      const fKey = matchKey(pfa.forces, forceSig);
      if (!fKey) {
        return errorResponse(request, env, 404, "no_matching_series", "No matching force in PFA historical panel.");
      }
      const fMap = pfa.forces[fKey];
      if (offenceSig) {
        const oKey = matchKey(fMap, offenceSig) || matchKey(fMap, signature(offenceParam));
        if (!oKey) {
          return errorResponse(request, env, 404, "no_matching_series", "No matching offence in PFA historical panel.");
        }
        out.force = fKey;
        out.offence = oKey;
        out.counts = fMap[oKey];
      } else {
        out.force = fKey;
        out.offences = fMap;
      }
    } else if (offenceSig) {
      const oKey = matchKey(pfa.national_ew43, offenceSig) || matchKey(pfa.national_ew43, signature(offenceParam));
      if (!oKey) {
        return errorResponse(request, env, 404, "no_matching_series", "No matching offence in PFA historical panel.");
      }
      out.offence = oKey;
      out.national_ew43 = pfa.national_ew43[oKey];
      out.forces = Object.fromEntries(
        Object.entries(pfa.forces)
          .filter(([, m]) => Object.hasOwn(m, oKey))
          .map(([f, m]) => [f, m[oKey]]),
      );
    } else {
      out.national_ew43 = pfa.national_ew43;
      out.forces = pfa.forces;
    }
    return jsonResponse(request, env, { ...out, lineage }, { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" });
  }
  if (series === "knife") {
    const knife = data.knife_quarterly;
    const out = {
      quarters: knife.quarters,
      series: "knife",
      ndqis_methodology_note: knife.ndqis_methodology_note,
      downloads: data.downloads,
    };
    if (forceSig) {
      const fKey = matchKey(knife.forces, forceSig);
      if (!fKey) {
        return errorResponse(request, env, 404, "no_matching_series", "No matching force in knife historical panel.");
      }
      out.force = fKey;
      out.all_selected_knife = knife.forces[fKey];
    } else if (offenceSig) {
      const oKey = matchKey(knife.national_ew43, signature(offenceParam));
      if (!oKey) {
        return errorResponse(request, env, 404, "no_matching_series", "No matching knife offence breakdown.");
      }
      out.offence = oKey;
      out.national_ew43 = knife.national_ew43[oKey];
    } else {
      out.national_ew43 = knife.national_ew43;
      out.forces = knife.forces;
    }
    return jsonResponse(request, env, { ...out, lineage }, { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" });
  }
  // series === "police_uk_monthly"
  const puk = data.police_uk_monthly;
  const out = {
    months: puk.months,
    series: "police_uk_monthly",
    missing_value_policy: "Missing provider-month uploads are represented strictly as null, never zero.",
    coverage: puk.coverage,
    downloads: data.downloads,
  };
  if (forceSig) {
    const fKey =
      matchKey(puk.forces_all_crime, forceSig) ||
      (puk.coverage?.forces || []).find((f) => signature(f.id) === forceSig)?.name ||
      null;
    if (!fKey || !Object.hasOwn(puk.forces_all_crime, fKey)) {
      return errorResponse(request, env, 404, "no_matching_series", "No matching force in Police.uk 9-year panel.");
    }
    out.force = fKey;
    out.all_crime_monthly = puk.forces_all_crime[fKey];
  } else if (offenceSig) {
    const oKey = matchKey(puk.national_reported_sum, signature(offenceParam));
    if (!oKey) {
      return errorResponse(request, env, 404, "no_matching_series", "No matching Police.uk crime category.");
    }
    out.category = oKey;
    out.national_reported_sum = puk.national_reported_sum[oKey];
  } else {
    out.national_reported_sum = puk.national_reported_sum;
    out.forces_all_crime = puk.forces_all_crime;
  }
  return jsonResponse(request, env, { ...out, lineage }, { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" });
}

async function validation(request, env, query) {
  for (const key of query.keys()) {
    if (key !== "section" || query.getAll(key).length > 1) {
      return errorResponse(
        request,
        env,
        400,
        "invalid_parameter",
        "Use optional section parameter.",
      );
    }
  }
  const raw = await rawAsset(env, "/data/validation_summary.json");
  if (raw == null) {
    return errorResponse(
      request,
      env,
      404,
      "validation_unavailable",
      "Retrospective validation summary has not yet been published.",
    );
  }
  const data = JSON.parse(raw);
  const section = (query.get("section") || "").trim();
  if (section && section !== "all") {
    if (!Object.hasOwn(data, section)) {
      return errorResponse(request, env, 404, "unknown_section", `Validation section '${section}' not found.`);
    }
    return jsonResponse(
      request,
      env,
      {
        schema_version: data.schema_version,
        generated_at_utc: data.generated_at_utc || data.generated_utc || null,
        section,
        data: data[section],
        lineage: {
          object_key: "/data/validation_summary.json",
          sha256_digest: await sha256Hex(raw),
          served_from: "static_assets",
        },
      },
      { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
    );
  }
  return jsonResponse(
    request,
    env,
    {
      ...data,
      lineage: {
        object_key: "/data/validation_summary.json",
        sha256_digest: await sha256Hex(raw),
        served_from: "static_assets",
      },
    },
    { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
  );
}

const JUSTICE_SECTIONS = Object.freeze({
  harm: (d) => d.harm_vs_volume,
  econometrics: (d) => d.bottleneck_econometrics,
  timeseries: (d) => d.system_timeseries_preview,
  poca: (d) => d.bottleneck_econometrics?.test_4_poca_economic_crime_funnel ?? null,
  fno: (d) => d.bottleneck_econometrics?.test_5_fno_returns_structural_audit ?? null,
  courts: (d) => d.bottleneck_econometrics?.test_2_crown_court_backlog_and_timeliness ?? null,
  prisons: (d) => d.bottleneck_econometrics?.test_1_prison_remand_and_backlog ?? null,
});

const FORCE_QUERY_RE = /^[a-z0-9 ,.&_-]{2,80}$/i;
const TOWN_QUERY_RE = /^[a-z0-9 '._-]{2,80}$/i;
const CORRIDOR_QUERY_RE = /^[a-z0-9()-]{1,20}$/i;

async function justicePipeline(request, env, query) {
  for (const key of query.keys()) {
    if (key !== "section" || query.getAll(key).length > 1) {
      return errorResponse(
        request,
        env,
        400,
        "invalid_parameter",
        "Use optional section (all, harm, econometrics, timeseries, poca, fno, courts, prisons).",
      );
    }
  }
  const section = (query.get("section") || "all").trim().toLowerCase();
  if (section !== "all" && !Object.hasOwn(JUSTICE_SECTIONS, section)) {
    return errorResponse(
      request,
      env,
      400,
      "invalid_section",
      "Choose section: all, harm, econometrics, timeseries, poca, fno, courts or prisons.",
    );
  }
  const { data, raw } = await dataset(env, "justice_bundle");
  const charter = data.metadata?.unit_separation_charter || null;
  const lineage = {
    object_key: "/data/justice_bundle.json",
    release: SITE_RELEASE,
    licence: "OGL-v3.0",
    sha256_digest: await sha256Hex(raw),
    served_from: "static_assets",
  };
  if (section === "all") {
    return jsonResponse(
      request,
      env,
      { ...data, section: "all", unit_separation_charter: charter, lineage },
      { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
    );
  }
  return jsonResponse(
    request,
    env,
    {
      schema_version: data.schema_version,
      observatory_version: data.observatory_version,
      generated_at_utc: data.generated_at_utc,
      section,
      unit_separation_charter: charter,
      data: JUSTICE_SECTIONS[section](data),
      downloads: data.downloads,
      lineage,
    },
    { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
  );
}

async function severityScorecards(request, env, query) {
  for (const key of query.keys()) {
    if (!["force", "quadrant"].includes(key) || query.getAll(key).length > 1) {
      return errorResponse(
        request,
        env,
        400,
        "invalid_parameter",
        "Use optional force or quadrant filters.",
      );
    }
  }
  const forceRaw = query.has("force") ? query.get("force").trim() : null;
  const quadRaw = query.has("quadrant") ? query.get("quadrant").trim() : null;
  if (forceRaw !== null && (!FORCE_QUERY_RE.test(forceRaw) || !signature(forceRaw))) {
    return errorResponse(request, env, 400, "invalid_force", "Supply a valid force slug or name.");
  }
  if (quadRaw !== null && (!signature(quadRaw) || quadRaw.length < 2 || quadRaw.length > 60)) {
    return errorResponse(request, env, 400, "invalid_quadrant", "Supply a valid quadrant label.");
  }
  const { data, raw } = await dataset(env, "justice_bundle");
  const hv = data.harm_vs_volume || {};
  const fSig = forceRaw ? signature(forceRaw) : "";
  const qSig = quadRaw ? signature(quadRaw) : "";
  const scorecards = (hv.force_scorecards || []).filter((row) => {
    if (
      fSig &&
      signature(row.slug) !== fSig &&
      signature(row.force) !== fSig &&
      signature(row.wdtk_slug) !== fSig
    ) {
      return false;
    }
    if (qSig && signature(row.quadrant) !== qSig) return false;
    return true;
  });
  if ((fSig || qSig) && !scorecards.length) {
    return errorResponse(
      request,
      env,
      404,
      "no_matching_force",
      "No ONS Crime Severity / Harm-Weighted scorecard matched the requested filter.",
    );
  }
  return jsonResponse(
    request,
    env,
    {
      period: hv.period,
      ons_css_reference_fy: hv.ons_css_reference_fy,
      active_offence_codes_matched: hv.active_offence_codes_matched,
      code_weight_coverage_pct: hv.code_weight_coverage_pct,
      national_ew_benchmark_clean42: hv.national_ew_benchmark_clean42,
      correlation_volume_vs_harm_clean42: hv.correlation_volume_vs_harm_clean42,
      quadrant_counts_clean42: hv.quadrant_counts_clean42,
      unit_separation_charter: data.metadata?.unit_separation_charter || null,
      count: scorecards.length,
      scorecards,
      lineage: {
        object_key: "/data/justice_bundle.json",
        release: SITE_RELEASE,
        licence: "OGL-v3.0",
        sha256_digest: await sha256Hex(raw),
        served_from: "static_assets",
      },
    },
    { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
  );
}

async function resolveActiveAppealsForForce(env, slug) {
  // An empty register is authoritative. Failure must never restore a withdrawn page.
  try {
    const {data} = await activeRegister(env.DB);
    const matching = data.items.filter(item => item.force === slug);
    return {
      count: matching.length,
      source: "d1_active_register",
      checked: matching.length ? matching.map(x => x.checked).sort().at(-1) : null,
      categories: [...new Set(matching.map(x => x.category))].sort(),
    };
  } catch {
    return { count: null, source: "unavailable", checked: null, categories: [] };
  }
}

async function forceDossier(request, env, query) {
  for (const key of query.keys()) {
    if (key !== "force" || query.getAll(key).length > 1) {
      return errorResponse(request, env, 400, "invalid_parameter", "Use optional force slug or name.");
    }
  }
  const { data, raw } = await dataset(env, "dossiers_bundle");
  const lineage = {
    object_key: "/data/dossiers_bundle.json",
    release: SITE_RELEASE,
    licence: "OGL-v3.0",
    sha256_digest: await sha256Hex(raw),
    served_from: "static_assets",
  };
  if (!query.has("force")) {
    return jsonResponse(
      request,
      env,
      {
        schema_version: data.schema_version,
        observatory_version: data.observatory_version,
        generated_at_utc: data.generated_at_utc,
        unit_separation_charter: data.unit_separation_charter,
        count: (data.directory || []).length,
        forces: data.directory || [],
        lineage,
      },
      { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
    );
  }
  const forceRaw = query.get("force").trim();
  if ((!FORCE_QUERY_RE.test(forceRaw) || !signature(forceRaw))) {
    return errorResponse(request, env, 400, "invalid_force", "Supply a valid force slug or name (2-80 chars).");
  }
  const fSig = signature(forceRaw);
  const dossiers = data.dossiers || {};
  let match = Object.hasOwn(dossiers, forceRaw.toLowerCase()) ? dossiers[forceRaw.toLowerCase()] : null;
  if (!match) {
    match =
      Object.values(dossiers).find(
        (d) =>
          signature(d.slug) === fSig ||
          signature(d.force_name) === fSig ||
          signature(d.wdtk_slug) === fSig,
      ) || null;
  }
  if (!match) {
    return errorResponse(request, env, 404, "no_matching_force", "No Force 360-degree Dossier found for that force.");
  }
  const activeAppeals = await resolveActiveAppealsForForce(env, match.slug);
  return jsonResponse(
    request,
    env,
    {
      ...match,
      active_appeals: activeAppeals,
      lineage,
    },
    { cacheControl: "no-store" },
  );
}

async function corridors(request, env, query) {
  for (const key of query.keys()) {
    if (!["town", "corridor"].includes(key) || query.getAll(key).length > 1) {
      return errorResponse(request, env, 400, "invalid_parameter", "Use optional town or corridor query parameters.");
    }
  }
  const townRaw = query.has("town") ? query.get("town").trim() : null;
  const corridorRaw = query.has("corridor") ? query.get("corridor").trim() : null;
  if (townRaw !== null && (!TOWN_QUERY_RE.test(townRaw) || !signature(townRaw))) {
    return errorResponse(request, env, 400, "invalid_town", "Supply a valid UK town name (2-80 chars).");
  }
  if (corridorRaw !== null && !CORRIDOR_QUERY_RE.test(corridorRaw)) {
    return errorResponse(request, env, 400, "invalid_corridor", "Supply a valid corridor code (e.g. M1, A303).");
  }
  const { data, raw } = await dataset(env, "uk_town_centroids");
  const lineage = {
    object_key: "/data/uk_town_centroids.json",
    release: SITE_RELEASE,
    licence: "Mixed open licences. See sources.",
    sha256_digest: await sha256Hex(raw),
    served_from: "static_assets",
  };
  if (townRaw === null && corridorRaw === null) {
    return jsonResponse(
      request,
      env,
      { ...data, lineage },
      { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
    );
  }
  const townsObj = data.towns || {};
  const aliases = data.aliases || {};
  let matches = [];
  if (townRaw !== null) {
    const low = townRaw.toLowerCase();
    const aliased = Object.hasOwn(aliases, low) ? aliases[low] : low;
    if (Object.hasOwn(townsObj, aliased)) {
      matches = [{ key: aliased, ...townsObj[aliased] }];
    } else {
      const qSig = signature(aliased);
      const exactSig = Object.entries(townsObj).filter(
        ([k, v]) => signature(k) === qSig || signature(v.name) === qSig,
      );
      const list = exactSig.length
        ? exactSig
        : Object.entries(townsObj).filter(
            ([k, v]) => signature(k).includes(qSig) || signature(v.name).includes(qSig),
          );
      matches = list.map(([key, v]) => ({ key, ...v }));
    }
  } else {
    matches = Object.entries(townsObj).map(([key, v]) => ({ key, ...v }));
  }
  if (corridorRaw !== null) {
    const cUp = corridorRaw.toUpperCase();
    matches = matches.filter((m) => (m.corridors || []).some((c) => String(c).toUpperCase() === cUp));
  }
  if (!matches.length) {
    return errorResponse(
      request,
      env,
      404,
      townRaw !== null ? "no_matching_town" : "no_matching_corridor",
      "No coarse UK town centroid matched the requested query.",
    );
  }
  return jsonResponse(
    request,
    env,
    {
      schema_version: data.schema_version,
      precision: data.precision,
      sources: data.sources,
      privacy_and_epistemic_notice: data.privacy_and_epistemic_notice,
      query: { ...(townRaw !== null ? { town: townRaw } : {}), ...(corridorRaw !== null ? { corridor: corridorRaw.toUpperCase() } : {}) },
      count: matches.length,
      matches,
      lineage,
    },
    { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
  );
}

async function openApiSpec(request, env, query) {
  if (query.size) {
    return errorResponse(request, env, 400, "invalid_parameter", "No parameters accepted.");
  }
  const raw = await rawAsset(env, "/data/openapi.json");
  if (raw == null) {
    return errorResponse(request, env, 404, "openapi_unavailable", "OpenAPI specification not published.");
  }
  const headers = new Headers(buildCorsHeaders(env));
  headers.set("Content-Type", "application/openapi+json; charset=utf-8");
  headers.set("Cache-Control", "public, max-age=3600, stale-while-revalidate=86400");
  const etag = `W/"${(await sha256Hex(raw)).slice(0, 32)}"`;
  headers.set("ETag", etag);
  if ((request.headers.get("If-None-Match") || "").trim() === etag) {
    return new Response(null, { status: 304, headers });
  }
  return new Response(raw, { status: 200, headers });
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
  if (path === "/v1/codes") return offenceCodes(request, env, url.searchParams);
  if (path === "/v1/interventions") return interventions(request, env, url.searchParams);
  if (path === "/v1/historical") return historical(request, env, url.searchParams);
  if (path === "/v1/validation") return validation(request, env, url.searchParams);
  if (path === "/v1/justice") return justicePipeline(request, env, url.searchParams);
  if (path === "/v1/severity") return severityScorecards(request, env, url.searchParams);
  if (path === "/v1/dossier") return forceDossier(request, env, url.searchParams);
  if (path === "/v1/corridors") return corridors(request, env, url.searchParams);
  if (path === "/v1/openapi.json") return openApiSpec(request, env, url.searchParams);
  if (path === "/v1/appeals" || path === "/v1/appeal-sources") {
    if (url.searchParams.size) return errorResponse(request,env,400,"invalid_parameter","No parameters accepted.");
    const {data,versions} = await activeRegister(env.DB);
    const payload = path === "/v1/appeals"
      ? {...data,lineage:{object_key:"d1/appeals_public",release:SITE_RELEASE,
          sha256_digest:await sha256Hex(JSON.stringify(data)),version:await sha256Hex(JSON.stringify(versions))}}
      : publicCoverage(await intakeStatus(env),data);
    return jsonResponse(request,env,payload,{cacheControl:"no-store"});
  }
  const evaluationAssets = new Map([
    ["/v1/nations", "nations"],
    ["/v1/research", "research6"],
    ["/v1/matching", "evaluation7"],
    ["/v1/matching/v8", "evaluation8"],
    ["/v1/discovery", "discovery8"],
    ["/v1/evaluation", "seasonal_benchmark"],
    ["/v1/experiments", "experiments"],
    ["/v1/prospective", "prospective_events_v4"],
    ["/v1/coverage-audit", "coverage_audit"],
  ]);
  if (evaluationAssets.has(path)) {
    if (url.searchParams.size) return errorResponse(request, env, 400, "invalid_parameter", "No parameters accepted.");
    const name = evaluationAssets.get(path);
    const { data, raw } = await dataset(env, name);
    return jsonResponse(request, env, {
      ...data,
      lineage: { object_key: "/data/" + name + ".json", sha256_digest: await sha256Hex(raw), release: SITE_RELEASE },
    }, { cacheControl: "public, max-age=300, must-revalidate" });
  }
  if (path === "/v1/taxonomy") {
    const { data, raw } = await dataset(env, "offence_taxonomy");
    return jsonResponse(
      request,
      env,
      {
        ...data,
        lineage: {
          object_key: "/data/offence_taxonomy.json",
          sha256_digest: await sha256Hex(raw),
          served_from: "static_assets",
        },
      },
      { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
    );
  }
  if (path === "/v1/boundaries") {
    const raw = await rawAsset(env, "/data/uk_pfa_boundaries.geojson");
    if (raw == null) {
      return errorResponse(request, env, 404, "boundaries_unavailable", "Boundaries GeoJSON not published.");
    }
    const headers = new Headers(buildCorsHeaders(env));
    headers.set("Content-Type", "application/geo+json; charset=utf-8");
    headers.set("Cache-Control", "public, max-age=3600, stale-while-revalidate=86400");
    const etag = `W/"${(await sha256Hex(raw)).slice(0, 32)}"`;
    headers.set("ETag", etag);
    if ((request.headers.get("If-None-Match") || "").trim() === etag) {
      return new Response(null, { status: 304, headers });
    }
    return new Response(raw, { status: 200, headers });
  }
  if (path === "/v1/forces") {
    const { data, raw } = await dataset(env, "forces_directory");
    const q = url.searchParams;
    const jFilter = signature(q.get("jurisdiction"));
    const fFilter = signature(q.get("force"));
    const forces = (data.forces || []).filter((f) => {
      if (jFilter && signature(f.jurisdiction) !== jFilter) return false;
      if (
        fFilter &&
        signature(f.force_name) !== fFilter &&
        signature(f.police_uk_id) !== fFilter &&
        signature(f.wdtk_slug) !== fFilter
      ) {
        return false;
      }
      return true;
    });
    if ((jFilter || fFilter) && !forces.length) {
      return errorResponse(request, env, 404, "no_matching_force", "No force matched the requested filter.");
    }
    return jsonResponse(
      request,
      env,
      {
        ...data,
        count: forces.length,
        forces,
        lineage: {
          object_key: "/data/forces_directory.json",
          sha256_digest: await sha256Hex(raw),
          served_from: "static_assets",
        },
      },
      { cacheControl: "public, max-age=3600, stale-while-revalidate=86400" },
    );
  }
  if (path === "/v1/foi/campaigns") return campaigns(request, env);
  if (path === "/v1/predictions") {
    const ver = (url.searchParams.get("version") || "v1").trim().toLowerCase();
    if (!["v1", "v2"].includes(ver)) {
      return errorResponse(request, env, 400, "invalid_version", "Choose version v1 or v2.");
    }
    const name = ver === "v2" ? "prospective_predictions_v2" : "prospective_predictions";
    const raw = await rawAsset(env, "/data/" + name + ".json");
    if (raw == null) {
      return errorResponse(request, env, 404, "register_unavailable", `Prediction register '${ver}' not published.`);
    }
    const data = JSON.parse(raw);
    return jsonResponse(request, env, {
      ...data,
      register_version: ver,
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
    const path = url.pathname === "/data/appeals.json" ? "/v1/appeals" : url.pathname.replace(/\/+$/, "") || "/";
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
    if (controller.cron === "*/5 * * * *") {
      await expireReviews(env.DB);
      const result=await runIntake(env);
      console.log(JSON.stringify({event:"appeals_checked",attempted:result.attempted,successful:result.successful,failed:result.failed}));
      return;
    }
    await runProbes(controller, env);
  },
};
