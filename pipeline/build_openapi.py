#!/usr/bin/env python3
"""Generate and verify the OpenAPI 3.1.0 specification for the UK Crime & Justice Open Observatory.

Usage:
  python3 pipeline/build_openapi.py          # Write site/data/openapi.json
  python3 pipeline/build_openapi.py --check  # Verify site/data/openapi.json is up to date & valid
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "data" / "openapi.json"
VERSION = "0.9.0"


def _std_headers() -> dict[str, Any]:
    return {
        "ETag": {"$ref": "#/components/headers/ETag"},
        "Cache-Control": {"$ref": "#/components/headers/CacheControl"},
        "Access-Control-Allow-Origin": {"$ref": "#/components/headers/CorsOrigin"},
        "X-Observatory-Data-Plane": {"$ref": "#/components/headers/DataPlane"},
    }


def _json_200(
    description: str,
    schema: dict[str, Any] | None = None,
    example: dict[str, Any] | None = None,
    media_type: str = "application/json",
    include_etag: bool = True,
) -> dict[str, Any]:
    media: dict[str, Any] = {"schema": schema or {"type": "object"}}
    if example is not None:
        media["example"] = example
    resp: dict[str, Any] = {
        "description": description,
        "headers": _std_headers() if include_etag else {
            "Cache-Control": {"$ref": "#/components/headers/CacheControl"},
            "Access-Control-Allow-Origin": {"$ref": "#/components/headers/CorsOrigin"},
            "X-Observatory-Data-Plane": {"$ref": "#/components/headers/DataPlane"},
        },
        "content": {media_type: media},
    }
    return resp


def _get_op(
    summary: str,
    tag: str,
    description: str,
    params: list[dict[str, Any]] | None = None,
    ok_example: dict[str, Any] | None = None,
    ok_schema: dict[str, Any] | None = None,
    media_type: str = "application/json",
    extra_responses: dict[str, Any] | None = None,
    etag: bool = True,
) -> dict[str, Any]:
    op_params = list(params or [])
    if etag:
        op_params.append({"$ref": "#/components/parameters/IfNoneMatch"})
    responses: dict[str, Any] = {
        "200": _json_200(summary, schema=ok_schema, example=ok_example, media_type=media_type, include_etag=etag),
    }
    if etag:
        responses["304"] = {"$ref": "#/components/responses/NotModified"}
    responses["400"] = {"$ref": "#/components/responses/BadRequest"}
    if extra_responses:
        responses.update(extra_responses)
    op: dict[str, Any] = {
        "tags": [tag],
        "summary": summary,
        "description": description,
        "responses": responses,
    }
    if op_params:
        op["parameters"] = op_params
    return op


def _qparam(
    name: str,
    description: str,
    schema: dict[str, Any] | None = None,
    required: bool = False,
) -> dict[str, Any]:
    return {
        "name": name,
        "in": "query",
        "required": required,
        "description": description,
        "schema": schema or {"type": "string"},
    }


def build_spec() -> dict[str, Any]:
    paths: dict[str, Any] = {
        "/v1/health": {
            "get": _get_op(
                "Observatory API and upstream source health",
                "System Health & Meta",
                "Returns latest 6-hourly source probe states (Police.uk, WhatDoTheyKnow, daily release check), explicit failure-state counts, and daily snapshot summary.",
                ok_example={
                    "service": "uk-crime-observatory-api",
                    "status": "ok",
                    "last_probe_at": "2026-12-27T20:31:00Z",
                    "failure_state_counts": {"ok": 3},
                    "release": "2026-10-22",
                },
            )
        },
        "/v1/gaps": {
            "get": _get_op(
                "Police.uk upload gap matrix and permanent blackouts",
                "System Health & Meta",
                "Returns the 45-provider × 24-month Police.uk street-crime completeness matrix, live probe status, and permanent June 2019 court-outcomes blackout notice.",
                ok_example={
                    "permanent_blackouts": [{"stream": "police_uk_court_outcomes", "unavailable_since": "2019-06"}],
                    "matrix": {"latest_month": "2026-10", "total_forces": 45},
                },
            )
        },
        "/v1/outcomes": {
            "get": _get_op(
                "Home Office police-recorded crime and outcomes",
                "Crime Outcomes & Taxonomy",
                "Serves England & Wales Home Office outcomes across the 7 v0.1.0 pilot burglary/theft series (default) or all 28 offence categories across 4 annual windows when scope=all_crime or a v0.2.0-only offence is requested. Rejects cross-jurisdiction pooling with HTTP 422 and withholds Humberside negative-pending comparisons.",
                params=[
                    _qparam("area", "Force name or slug filter (e.g. dorset, metropolitan_police, all)."),
                    _qparam("offence", "Offence category ID, slug or name (e.g. home_burglary, rape, vehicle_offences, shoplifting)."),
                    _qparam("basis", "Outcome denominator basis.", {"type": "string", "enum": ["recorded", "assigned", "closures"], "default": "recorded"}),
                    _qparam("scope", "Dataset scope.", {"type": "string", "enum": ["pilot", "v01", "all_crime"]}),
                    _qparam("year_end", "12-month window ending YYYY-MM (2026-06, 2026-03; plus 2025-06 and 2025-03 under scope=all_crime).", {"type": "string", "default": "2026-06"}),
                    _qparam("release", "Home Office release date (YYYY-MM-DD).", {"type": "string", "default": "2026-10-22"}),
                    _qparam("jurisdiction", "Statistical jurisdiction.", {"type": "string", "default": "england_wales"}),
                    _qparam("compare_jurisdiction", "Optional comparison jurisdiction; cross-nation values are rejected with 422.", {"type": "string"}),
                ],
                ok_example={
                    "contract_version": "2.0",
                    "scope": "all_crime",
                    "count": 1,
                    "records": [{"force": "Dorset", "offence": "Rape", "year_ending": "June 2026", "counts": {"recorded": 824}}],
                },
                extra_responses={
                    "404": {"$ref": "#/components/responses/NotFound"},
                    "422": {"$ref": "#/components/responses/IncompatibleComparison"},
                },
            )
        },
        "/v1/outcomes/diff": {
            "get": _get_op(
                "Cohort revision differences between releases",
                "Crime Outcomes & Taxonomy",
                "Compares two independent Home Office releases of the same recorded cohort. Returns 404 while only a single pinned release (2026-10-22) is published.",
                params=[
                    _qparam("from_release", "Earlier Home Office release date (YYYY-MM-DD)."),
                    _qparam("to_release", "Later Home Office release date (YYYY-MM-DD)."),
                ],
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/codes": {
            "get": _get_op(
                "Individual Home Office offence-code outcomes index",
                "Crime Outcomes & Taxonomy",
                "Queries all 176 individual Home Office offence codes (144 active + 32 expired) across 43 territorial forces plus British Transport Police, preserving punctuation in code IDs (e.g. 8Q, 37.2, 1/4.1/4.10/4.2).",
                params=[
                    _qparam("code", "Exact Home Office offence code (up to 32 chars, e.g. 28K, 8Q, 37.2)."),
                    _qparam("q", "Case-insensitive text search across code and title (up to 200 chars)."),
                    _qparam("release", "Pinned release date (2026-10-22)."),
                ],
                ok_example={"count": 1, "codes": [{"code": "8Q", "title": "Stalking"}]},
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/taxonomy": {
            "get": _get_op(
                "National 28-category offence taxonomy",
                "Crime Outcomes & Taxonomy",
                "Returns all 28 Home Office offence categories (23 atomic + 5 composite) mapped to 176 active non-fraud codes, Police.uk slugs, indictable scope, and Outcome Type 0..24 definitions.",
                ok_example={"total_categories": 28, "atomic_categories": 23, "composite_categories": 5},
            )
        },
        "/v1/boundaries": {
            "get": _get_op(
                "ONS UK Police Force Area and devolved country boundaries",
                "Crime Outcomes & Taxonomy",
                "Serves simplified OGL v3.0 GeoJSON polygons (45 features: 43 E&W Police Force Areas + Scotland + Northern Ireland) for client-side choropleth maps and point-in-polygon resolution.",
                media_type="application/geo+json",
                ok_example={"type": "FeatureCollection", "features": []},
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/forces": {
            "get": _get_op(
                "UK police force directory with ONS populations and MSF peers",
                "Crime Outcomes & Taxonomy",
                "Returns 46 UK police forces (43 E&W territorial forces + Police Scotland + PSNI + British Transport Police) with ONS mid-2025 populations, 2025 households, City of London per-capita suppression flags, centroids, WDTK slugs, and Home Office Most Similar Forces peers.",
                params=[
                    _qparam("jurisdiction", "Filter by jurisdiction (e.g. England & Wales, Scotland, Northern Ireland)."),
                    _qparam("force", "Filter by force name, Police.uk ID or WDTK slug."),
                ],
                ok_example={"count": 46, "totals": {"england_and_wales_population_mid2025": 62010000}},
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/appeals": {
            "get": _get_op(
                "Active reviewed public police property appeals",
                "Appeals & Recovery",
                "Serves the reviewed, unexpired public projection of permitted police property appeals from Cloudflare D1 (strictly no personal victim/suspect data; no stale fallback).",
                etag=False,
                ok_example={"checked": "2026-12-27", "expires": "2027-01-25", "items": []},
            )
        },
        "/v1/appeal-sources": {
            "get": _get_op(
                "Public police appeal feed coverage and freshness",
                "Appeals & Recovery",
                "Reports per-force appeal feed availability, active item counts, categories, and upcoming expiries without exposing unpublished or rejected records.",
                etag=False,
                ok_example={"as_of": "2026-12-27", "release": "v0.9.0", "forces": []},
            )
        },
        "/v1/matching": {
            "get": _get_op(
                "Property matching benchmark (v0.7 evaluation)",
                "Appeals & Recovery",
                "Returns precomputed aggregate evaluation metrics for object-centric stolen-property retrieval benchmarks.",
            )
        },
        "/v1/matching/v8": {
            "get": _get_op(
                "Property matching benchmark (v0.8 evaluation)",
                "Appeals & Recovery",
                "Returns v0.8 synthetic and cross-force retrieval benchmark metrics.",
            )
        },
        "/v1/discovery": {
            "get": _get_op(
                "Police appeal feed discovery audit (v0.8)",
                "Appeals & Recovery",
                "Returns live-verified public police press/appeal feed discoverability status across UK forces.",
            )
        },
        "/v1/nations": {
            "get": _get_op(
                "Four-nation separate official crime panels",
                "National & Historical Panels",
                "Returns separate England & Wales, Scotland, and Northern Ireland official macro crime panels with explicit cross-border comparability warnings.",
            )
        },
        "/v1/research": {
            "get": _get_op(
                "Cross-force longitudinal research benchmarks",
                "National & Historical Panels",
                "Returns precomputed aggregate cross-force research metrics and data-coverage summaries.",
            )
        },
        "/v1/experiments": {
            "get": _get_op(
                "Planted-series detection experiments",
                "Causal & Validation",
                "Returns aggregate planted-series sensitivity, false-positive, and timing experiment metrics.",
            )
        },
        "/v1/evaluation": {
            "get": _get_op(
                "Seasonal baseline evaluation benchmark",
                "Causal & Validation",
                "Returns held-out seasonal forecasting and anomaly-detection benchmark results.",
            )
        },
        "/v1/prospective": {
            "get": _get_op(
                "Prospective event evaluation ledger (v0.4)",
                "Causal & Validation",
                "Returns pre-registered prospective event-study protocols awaiting post-release scoring.",
            )
        },
        "/v1/coverage-audit": {
            "get": _get_op(
                "Data coverage and reconciliation audit",
                "System Health & Meta",
                "Returns documented source exceptions and reconciliation audit checks across national panels.",
            )
        },
        "/v1/foi/campaigns": {
            "get": _get_op(
                "Coordinated UK FOIA 2000 / FOISA 2002 campaigns",
                "Citizen FOI Coordination",
                "Lists all 10 active national FOI campaigns (CAMP-01 through CAMP-10, 375 verified authority links, NCA statutorily excluded) with live anonymous slot counts from D1.",
                etag=False,
                ok_example={"contract_version": "1.0", "campaigns": [{"id": "CAMP-01", "active_slot_counts": {"locked": 0, "submitted": 0, "responded": 0}}]},
            )
        },
        "/v1/foi/claims": {
            "get": _get_op(
                "Active anonymous anti-Section-14 FOI slot reservations",
                "Citizen FOI Coordination",
                "Lists active locked, submitted, and responded campaign-authority slots (up to 500) to prevent duplicate Section 14 filings. Zero citizen PII or token hashes are returned.",
                params=[
                    _qparam("campaign_id", "Filter by campaign ID (CAMP-01..CAMP-10)."),
                    _qparam("authority_slug", "Filter by verified WhatDoTheyKnow authority slug."),
                    _qparam("cycle_key", "Active annual cycle key (2026-2027)."),
                ],
                etag=False,
                ok_example={"cycle_key": "2026-2027", "active_claims_count": 0, "claims": []},
            ),
            "post": {
                "tags": ["Citizen FOI Coordination"],
                "summary": "Lock an anonymous 72-hour FOI slot",
                "description": "Atomically reserves one (campaign_id, authority_slug, cycle_key) slot in D1 for 72 hours using a single-use random bearer token (stored only as SHA-256). Rate-limited per hourly salted HMAC bucket with zero raw IPs or citizen PII stored.",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["campaign_id", "authority_slug"],
                                "additionalProperties": False,
                                "properties": {
                                    "campaign_id": {"type": "string", "pattern": "^CAMP-\\d{2,4}$"},
                                    "authority_slug": {"type": "string", "pattern": "^[a-z0-9][a-z0-9_-]{1,80}$"},
                                },
                            },
                            "example": {"campaign_id": "CAMP-01", "authority_slug": "dorset_police"},
                        }
                    },
                },
                "responses": {
                    "201": _json_200("Slot reserved; returns one-time 64-hex claim_token", include_etag=False),
                    "400": {"$ref": "#/components/responses/BadRequest"},
                    "403": {"description": "Cross-origin write denied", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}},
                    "404": {"$ref": "#/components/responses/NotFound"},
                    "409": {"description": "Slot already reserved or submitted (Section 14 dedup guard)", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}},
                    "429": {"$ref": "#/components/responses/RateLimited"},
                },
            },
            "patch": {
                "tags": ["Citizen FOI Coordination"],
                "summary": "Confirm a public WhatDoTheyKnow request URL",
                "description": "Transitions a locked slot to submitted after verifying the private X-Claim-Token and confirming the published WhatDoTheyKnow request authority and campaign subject.",
                "parameters": [{"$ref": "#/components/parameters/ClaimToken"}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["claim_id", "wdtk_request_url"],
                                "additionalProperties": False,
                                "properties": {
                                    "claim_id": {"type": "string", "format": "uuid"},
                                    "wdtk_request_url": {"type": "string", "format": "uri"},
                                },
                            }
                        }
                    },
                },
                "responses": {
                    "200": _json_200("Reservation confirmed as submitted", include_etag=False),
                    "400": {"$ref": "#/components/responses/BadRequest"},
                    "401": {"description": "Missing X-Claim-Token"},
                    "403": {"description": "Invalid token or origin"},
                    "409": {"description": "Reservation expired, released or already submitted"},
                    "422": {"description": "WhatDoTheyKnow request could not be verified"},
                    "429": {"$ref": "#/components/responses/RateLimited"},
                },
            },
            "delete": {
                "tags": ["Citizen FOI Coordination"],
                "summary": "Release an unused slot reservation",
                "description": "Deletes an active locked reservation upon constant-time verification of X-Claim-Token so another citizen can claim the authority.",
                "parameters": [{"$ref": "#/components/parameters/ClaimToken"}],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["claim_id"],
                                "additionalProperties": False,
                                "properties": {"claim_id": {"type": "string", "format": "uuid"}},
                            }
                        }
                    },
                },
                "responses": {
                    "200": _json_200("Reservation released", include_etag=False),
                    "400": {"$ref": "#/components/responses/BadRequest"},
                    "401": {"description": "Missing X-Claim-Token"},
                    "403": {"description": "Invalid token or origin"},
                    "409": {"description": "Reservation no longer active"},
                },
            },
        },
        "/v1/accountability": {
            "get": _get_op(
                "Public accountability register",
                "Causal & Validation",
                "Returns national-first accountability entries with denominators, alternative explanations, agency right-of-reply status, retest windows, and null results.",
                params=[
                    _qparam("module", "Filter by observatory module."),
                    _qparam("status", "Filter by accountability status."),
                    _qparam("area", "Filter by police force or area."),
                ],
                ok_example={"count": 6, "governance_charter": {"right_of_reply": True, "null_results_published": True}, "entries": []},
            )
        },
        "/v1/predictions": {
            "get": _get_op(
                "SHA-256 hash-chained prospective prediction registers",
                "Causal & Validation",
                "Serves the frozen v0.1.0 (10 burglary/theft predictions) or additive v0.2.0 (10 all-indictable-crime predictions) SHA-256 hash-chained pre-registered forecast registers.",
                params=[
                    _qparam("version", "Register version.", {"type": "string", "enum": ["v1", "v2"], "default": "v1"}),
                ],
                ok_example={"register_version": "v2", "count": 10, "register_root_sha256": "1e529a26..."},
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/interventions": {
            "get": _get_op(
                "Verified UK criminal-justice and local-site intervention register",
                "Causal & Validation",
                "Serves all 10 verified UK policy, enforcement, and local-site interventions with symmetric pre-specified hypotheses (increase, decrease, null), negative-control offences, contiguous-neighbour exclusions, and explicit Art. 10 offline boundary for individual custody analysis.",
                params=[
                    _qparam("id", "Exact intervention ID (e.g. INT-2024-SDS40, INT-2023-WETHERSFIELD)."),
                    _qparam("domain", "Intervention domain filter."),
                    _qparam("public_only", "Filter by public aggregate data eligibility.", {"type": "string", "enum": ["true", "false"]}),
                ],
                ok_example={"count": 10, "interventions": [{"id": "INT-2024-SDS40", "effective_date": "2024-09-10"}]},
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/historical": {
            "get": _get_op(
                "9-to-18 year official historical crime panels",
                "National & Historical Panels",
                "Serves 14-year Home Office PFA quarterly series (57 quarters 2012-06..2026-06), 18.25-year knife crime quarterly series (73 quarters 2008-06..2026-06), and 9-year Police.uk monthly series (108 months 2017-11..2026-10) with missing uploads strictly represented as null.",
                params=[
                    _qparam("series", "Historical series selector.", {"type": "string", "enum": ["all", "pfa", "knife", "police_uk_monthly"], "default": "all"}),
                    _qparam("force", "Optional force name or Police.uk ID."),
                    _qparam("offence", "Optional offence category (for knife/police_uk_monthly, do not combine with force)."),
                ],
                ok_example={"series": "pfa", "force": "Dorset", "offence": "Shoplifting", "quarters": ["2012-06"], "counts": [812]},
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/validation": {
            "get": _get_op(
                "Retrospective real-data validation and investigative-value benchmark",
                "Causal & Validation",
                "Serves empirical Police.uk null-calibration findings, whole-series injection recall/precision/AUPRC vs busy-location and random baselines, and Vickers-Elkin decision-curve operational value.",
                params=[
                    _qparam("section", "Optional top-level section key (e.g. section_a_null_calibration, section_bc_injection_and_baselines, all)."),
                ],
                ok_example={"schema_version": "1.0.0", "section_a_null_calibration": {}},
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/justice": {
            "get": _get_op(
                "Whole-system UK justice bottlenecks and econometric results (v0.9)",
                "Justice Pipeline & Harm",
                "Serves strictly unit-separated multi-agency justice pipeline metrics (ONS Crime Severity Score, MoJ Crown Court backlog & timeliness, CPS charging/convictions, HMPPS/OMSQ prison remand & capacity, POCA non-additive asset recovery funnel, and FNO 67-quarter structural audit) with Newey-West HAC econometric verdicts.",
                params=[
                    _qparam(
                        "section",
                        "Optional slice of the justice bundle.",
                        {
                            "type": "string",
                            "enum": ["all", "harm", "econometrics", "timeseries", "poca", "fno", "courts", "prisons"],
                            "default": "all",
                        },
                    )
                ],
                ok_example={
                    "observatory_version": "v0.9.0",
                    "section": "all",
                    "unit_separation_charter": "STRICT UNIT-SEPARATION CHARTER...",
                    "harm_vs_volume": {"national_ew_benchmark_clean42": {"volume_charge_pct": 8.76, "harm_weighted_charge_pct": 7.71}},
                },
            )
        },
        "/v1/severity": {
            "get": _get_op(
                "ONS Crime Severity and Harm-Weighted Clearance scorecards (v0.9)",
                "Justice Pipeline & Harm",
                "Serves 43-force England & Wales ONS Crime Severity Score, harm-weighted vs volume charge/no-suspect/victim-attrition rates, Bootstrap/Delta 95% CIs, Empirical Bayes shrunken estimates, quadrant classification, and Force Data Transparency grades.",
                params=[
                    _qparam("force", "Optional force slug or name filter (e.g. merseyside, dorset, metropolitan-police)."),
                    _qparam(
                        "quadrant",
                        "Optional quadrant filter (e.g. High-Volume / High-Harm, High-Volume / Low-Harm, Low-Volume / High-Harm, Low-Volume / Low-Harm).",
                    ),
                ],
                ok_example={
                    "period": "June 2026",
                    "ons_css_reference_fy": "2024-25",
                    "count": 43,
                    "scorecards": [{"slug": "merseyside", "volume_charge_pct": 11.06, "harm_weighted_charge_pct": 11.36, "quadrant": "High-Volume / High-Harm"}],
                },
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/dossier": {
            "get": _get_op(
                "Force 360-degree Accountability Dossier directory and detail (v0.9)",
                "Justice Pipeline & Harm",
                "Without ?force=, returns a compact directory of all 46 UK police forces (43 E&W territorial forces + BTP, Police Scotland, PSNI). With ?force=<slug_or_name>, returns the complete Force 360-degree Accountability Dossier including ONS CSS, harm-weighted clearance, CPS Area, HMCTS LCJB Crown Court backlog, POCA ARIS, Data Transparency score, active public appeals count (null when the live register is unavailable), and tailored FOI campaign IDs.",
                params=[
                    _qparam("force", "Canonical force slug, WDTK slug or force name (e.g. dorset, metropolitan-police, scotland, btp)."),
                ],
                ok_example={
                    "slug": "dorset",
                    "force_name": "Dorset",
                    "transparency": {"score_0_100": 100.0, "grade": "A"},
                    "active_appeals": {"count": 12, "source": "static_assets"},
                    "recommended_foi_campaigns": ["CAMP-01", "CAMP-02", "CAMP-03"],
                },
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/corridors": {
            "get": _get_op(
                "Coarse UK town centroids and arterial road corridors (v0.9)",
                "Appeals & Recovery",
                "Serves 391 approximate town locations rounded to two decimal places and schematic road tags used by client-side recovery and corridor context tools. Strictly coarse aggregate town points with zero PII.",
                params=[
                    _qparam("town", "Case-insensitive UK town name or alias lookup (e.g. wareham, leeds, edinburgh)."),
                    _qparam("corridor", "Arterial corridor code filter (e.g. M1, M4, A303)."),
                ],
                ok_example={
                    "precision": "coarse_2dp_approx_1km_town_centre_only",
                    "count": 1,
                    "matches": [{"key": "wareham", "name": "Wareham", "lat": 50.69, "lng": -2.11, "force": "Dorset"}],
                },
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/openapi.json": {
            "get": _get_op(
                "OpenAPI 3.1.0 machine-readable specification",
                "System Health & Meta",
                "Returns this complete OpenAPI 3.1.0 specification covering all live UK Crime & Justice Open Observatory edge API routes.",
                media_type="application/openapi+json",
                ok_example={"openapi": "3.1.0", "info": {"title": "UK Crime & Justice Open Observatory API", "version": VERSION}},
            )
        },
    }

    return {
        "openapi": "3.1.0",
        "info": {
            "title": "UK Crime & Justice Open Observatory API",
            "version": VERSION,
            "summary": "Zero-PII, read-heavy UK open crime, justice bottleneck, harm-weighted clearance, and coordinated FOI API.",
            "description": (
                "Public aggregate statistical API for the UK Crime & Justice Open Observatory. "
                "Serves reviewed official UK public sector statistics (Home Office, ONS, MoJ/HMCTS, CPS, HMPPS, Police.uk, "
                "Scottish Government, PSNI) from Cloudflare Workers Static Assets and anonymous Section-14 FOI slot reservations "
                "from Cloudflare D1 at £0/month incremental hosting cost.\n\n"
                "**Privacy & Legal Charter:** Strictly Open Public Aggregate Plane ONLY. Zero citizen PII, zero raw IP logs, "
                "and zero UK GDPR / DPA 2018 Article 10 criminal offence dossiers. Cross-jurisdiction pooling (E&W vs Scotland vs NI) "
                "and cross-unit divisions (court convictions / recorded offences, FNO returns / prison stock, POCA freezes + cash recovered) "
                "are explicitly prohibited.\n\n"
                "**Licences:** Public sector statistics licensed under Open Government Licence v3.0 (OGL v3.0); observatory software "
                "under MIT. Derived methodology, documentation and rounded GeoNames coordinates are licensed under CC BY 4.0. See sources in the corridors response."
            ),
            "license": {
                "name": "OGL v3.0 (public statistics) / MIT (code) / CC BY 4.0 (docs and GeoNames)",
                "url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
            },
            "contact": {
                "name": "UK Crime & Justice Open Observatory",
                "url": "https://github.com/postrv/uk-crime-observatory",
            },
        },
        "servers": [
            {
                "url": "https://uk-crime-observatory.laurence-avent.workers.dev",
                "description": "Cloudflare Workers public deployment",
            },
            {
                "url": "/",
                "description": "Same-origin / local preview server",
            },
        ],
        "tags": [
            {"name": "System Health & Meta", "description": "Source freshness, upload gap matrices, coverage audits, and OpenAPI schema."},
            {"name": "Crime Outcomes & Taxonomy", "description": "Home Office recorded crime outcomes across 28 categories, 176 codes, ONS boundaries, and 46 forces."},
            {"name": "Justice Pipeline & Harm", "description": "ONS Crime Severity, harm-weighted clearance, MoJ Crown Court backlog, CPS, HMPPS prisons, POCA, FNO returns, and Force 360-degree Dossiers."},
            {"name": "National & Historical Panels", "description": "Four-nation separate series and 9-to-18 year historical quarterly/monthly panels."},
            {"name": "Causal & Validation", "description": "Verified UK interventions, Synthetic Controls, Staggered Event Studies, prospective prediction registers, and retrospective validation."},
            {"name": "Appeals & Recovery", "description": "Reviewed public police appeals, feed coverage, matching evaluations, and coarse UK town corridors."},
            {"name": "Citizen FOI Coordination", "description": "Coordinated UK FOIA 2000 / FOISA 2002 campaigns and anonymous anti-Section-14 slot reservations."},
        ],
        "paths": paths,
        "components": {
            "parameters": {
                "IfNoneMatch": {
                    "name": "If-None-Match",
                    "in": "header",
                    "required": False,
                    "description": "Weak ETag returned by a prior GET request for conditional 304 Not Modified revalidation.",
                    "schema": {"type": "string"},
                },
                "ClaimToken": {
                    "name": "X-Claim-Token",
                    "in": "header",
                    "required": True,
                    "description": "64-hex single-use anonymous reservation token returned by POST /v1/foi/claims.",
                    "schema": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                },
            },
            "headers": {
                "ETag": {
                    "description": "Weak SHA-256 content validator for conditional GET.",
                    "schema": {"type": "string", "example": 'W/"9f86d081884c7d659a2feaa0c55ad015"'},
                },
                "CacheControl": {
                    "description": "HTTP cache directive (public max-age for static aggregate assets; no-store for live D1 reservations).",
                    "schema": {"type": "string", "example": "public, max-age=3600, stale-while-revalidate=86400"},
                },
                "CorsOrigin": {
                    "description": "CORS Access-Control-Allow-Origin header.",
                    "schema": {"type": "string", "example": "*"},
                },
                "DataPlane": {
                    "description": "Explicit privacy classification header confirming strictly aggregate non-PII public plane.",
                    "schema": {"type": "string", "example": "open_public_aggregate_only"},
                },
            },
            "schemas": {
                "ErrorResponse": {
                    "type": "object",
                    "required": ["error", "data_plane"],
                    "properties": {
                        "error": {
                            "type": "object",
                            "required": ["code", "message"],
                            "properties": {
                                "code": {"type": "string"},
                                "message": {"type": "string"},
                                "details": {"type": "object"},
                            },
                        },
                        "data_plane": {"type": "string", "const": "open_public_aggregate_only"},
                    },
                },
                "Lineage": {
                    "type": "object",
                    "properties": {
                        "object_key": {"type": "string"},
                        "sha256_digest": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
                        "served_from": {"type": "string"},
                        "release": {"type": "string"},
                        "licence": {"type": "string"},
                    },
                },
            },
            "responses": {
                "NotModified": {
                    "description": "Resource unchanged since the ETag supplied in If-None-Match.",
                    "headers": _std_headers(),
                },
                "BadRequest": {
                    "description": "Unsupported, duplicate or malformed query parameter or payload.",
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}},
                },
                "NotFound": {
                    "description": "Requested force, offence, town, intervention, or resource was not found.",
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}},
                },
                "IncompatibleComparison": {
                    "description": "Rejected cross-jurisdiction comparison (England & Wales, Scotland, and Northern Ireland use distinct statutory definitions).",
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}},
                },
                "RateLimited": {
                    "description": "Anonymous hourly rate limit reached; retry after the next UTC hour.",
                    "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}},
                },
            },
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify site/data/openapi.json exists, is valid OpenAPI 3.1.0, and matches deterministic output.",
    )
    opts = parser.parse_args()
    spec = build_spec()
    rendered = json.dumps(spec, indent=2, ensure_ascii=False) + "\n"

    if opts.check:
        if not OUT.is_file():
            raise SystemExit(f"Missing {OUT}; run python3 pipeline/build_openapi.py")
        existing_raw = OUT.read_text(encoding="utf-8")
        existing = json.loads(existing_raw)
        assert existing.get("openapi") == "3.1.0", "Expected OpenAPI 3.1.0"
        assert existing.get("info", {}).get("version") == VERSION
        assert len(existing.get("paths", {})) >= 29
        for required_path in (
            "/v1/health",
            "/v1/outcomes",
            "/v1/justice",
            "/v1/severity",
            "/v1/dossier",
            "/v1/corridors",
            "/v1/openapi.json",
        ):
            assert required_path in existing["paths"], f"Missing path {required_path}"
        if existing_raw != rendered:
            raise SystemExit(
                f"{OUT} is out of date with pipeline/build_openapi.py; regenerate without --check."
            )
        print(
            f"OpenAPI {existing['openapi']} verified ({len(existing['paths'])} paths, {len(rendered.encode('utf-8')):,} B)."
        )
        return 0

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(rendered, encoding="utf-8")
    print(
        f"Wrote {OUT.relative_to(ROOT)} (OpenAPI {spec['openapi']}, {len(spec['paths'])} paths, {OUT.stat().st_size:,} B)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
