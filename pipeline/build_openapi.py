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
VERSION = "0.10.0"
RELEASE_TAG = "v" + VERSION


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


_TYPES = {"s": "string", "i": "integer", "n": "number", "b": "boolean", "o": "object", "a": "array"}
LINEAGE = {"$ref": "#/components/schemas/Lineage"}


def _type(code: str) -> dict[str, Any]:
    """'s' is a string, 's?' a nullable string."""
    base = _TYPES[code[0]]
    return {"type": [base, "null"] if code.endswith("?") else base}


def _obj(fields: str = "", optional: str = "", **nested: dict[str, Any]) -> dict[str, Any]:
    """Open object schema. `fields` and nested schemas are required; `optional` fields are not."""
    props: dict[str, Any] = {}
    for spec in (fields + " " + optional).split():
        name, code = spec.split(":")
        props[name] = _type(code)
    props.update(nested)
    required = [spec.split(":")[0] for spec in fields.split()] + list(nested)
    return {"type": "object", "required": required, "properties": props}


def _list(fields: str = "", **nested: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": _obj(fields, **nested)}


def _err(description: str) -> dict[str, Any]:
    return {"description": description, "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}}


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
    responses["503"] = {"$ref": "#/components/responses/ServiceUnavailable"}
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
                "Returns latest 6-hourly source probe states (Police.uk, WhatDoTheyKnow, daily release check), explicit failure-state counts, and daily snapshot summary. Overall status is degraded when any probe is unhealthy or when the daily summary reports its police_uk or home_office check as unavailable.",
                ok_schema=_obj(
                    "service:s last_probe_at:s? failure_state_counts:o daily_summary:o? release:s",
                    status={"type": "string", "enum": ["ok", "degraded", "awaiting_probe"]},
                    sources=_list("source_id:s source_name:s state:s checked_at:s detail:o missing_force_count:i?"),
                ),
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
                "Returns the reviewed 45-provider × 24-month Police.uk street-crime completeness matrix, live probe status, and permanent June 2019 court-outcomes blackout notice. The matrix is the pinned release snapshot; live_probe and daily_summary carry newer checks.",
                ok_schema=_obj("live_probe:o? daily_summary:o? matrix:o", permanent_blackouts=_list("stream:s unavailable_since:s")),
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
                "Serves England & Wales Home Office outcomes across the 7 v0.1.0 pilot burglary/theft series (default) or all 28 offence categories across 4 annual windows when scope=all_crime or a v0.2.0-only offence is requested. Rejects cross-jurisdiction pooling with HTTP 422 and withholds comparisons affected by negative source cells. Unknown or repeated parameters are rejected with HTTP 400.",
                params=[
                    _qparam("area", "Force name, Police.uk ID or WhatDoTheyKnow slug (e.g. dorset, metropolitan, the_met, metropolitan_police, all)."),
                    _qparam("force", "Alias of area. Supplying both with different values is rejected with HTTP 400."),
                    _qparam("offence", "Offence category ID, slug or name (e.g. home_burglary, rape, vehicle_offences, shoplifting)."),
                    _qparam("basis", "Outcome denominator basis.", {"type": "string", "enum": ["recorded", "assigned", "closures"], "default": "recorded"}),
                    _qparam("scope", "Dataset scope.", {"type": "string", "enum": ["pilot", "v01", "all_crime"]}),
                    _qparam("year_end", "12-month window ending YYYY-MM (2026-06, 2026-03; plus 2025-06 and 2025-03 under scope=all_crime).", {"type": "string", "default": "2026-06"}),
                    _qparam("release", "Home Office release date (YYYY-MM-DD).", {"type": "string", "default": "2026-10-22"}),
                    _qparam("jurisdiction", "Statistical jurisdiction.", {"type": "string", "default": "england_wales"}),
                    _qparam("compare_jurisdiction", "Optional comparison jurisdiction; cross-nation values are rejected with 422.", {"type": "string"}),
                ],
                ok_schema=_obj(
                    "query:o metric_contract:o count:i",
                    optional="scope:s",
                    contract_version={"type": "string", "enum": ["1.0", "2.0"]},
                    records=_list("year_ending:s offence:s force:s comparison_withheld:b qa_status:s counts:o rates_pct:o reference_sets:o?"),
                    lineage=LINEAGE,
                ),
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
            "get": {
                "tags": ["Crime Outcomes & Taxonomy"],
                "summary": "Cohort revision differences between releases (unavailable)",
                "description": "Reserved for comparing two independent Home Office releases of the same recorded cohort. Only a single pinned release (2026-10-22) is published, so this route always returns 404 vintage_pair_not_found.",
                "parameters": [
                    _qparam("from_release", "Earlier Home Office release date (YYYY-MM-DD). Ignored while unavailable."),
                    _qparam("to_release", "Later Home Office release date (YYYY-MM-DD). Ignored while unavailable."),
                ],
                "responses": {
                    "404": _err("vintage_pair_not_found: no pair of releases is available."),
                },
            }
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
                ok_schema=_obj("release:s periods:a forces:a fields:a count:i definitions:o",
                               codes=_list("code:s title:s expired:b rows:a totals:a qa:a"), lineage=LINEAGE),
                ok_example={"count": 1, "codes": [{"code": "8Q", "title": "Stalking"}]},
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/taxonomy": {
            "get": _get_op(
                "National 28-category offence taxonomy",
                "Crime Outcomes & Taxonomy",
                "Returns all 28 Home Office offence categories (23 atomic + 5 composite) mapped to 176 non-fraud codes (144 active + 32 expired), Police.uk slugs, indictable scope, and Outcome Type 0..24 definitions.",
                ok_schema=_obj("total_categories:i atomic_categories:i composite_categories:i",
                               categories=_list("id:s name:s is_composite:b"), lineage=LINEAGE),
                ok_example={"total_categories": 28, "atomic_categories": 23, "composite_categories": 5},
            )
        },
        "/v1/boundaries": {
            "get": _get_op(
                "ONS UK Police Force Area and devolved country boundaries",
                "Crime Outcomes & Taxonomy",
                "Serves simplified OGL v3.0 GeoJSON polygons (45 features: 43 E&W Police Force Areas + Scotland + Northern Ireland) for client-side choropleth maps and point-in-polygon resolution.",
                media_type="application/geo+json",
                ok_schema=_obj("type:s features:a"),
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
                ok_schema=_obj("count:i totals:o", forces=_list("force_name:s police_uk_id:s? wdtk_slug:s? jurisdiction:s"), lineage=LINEAGE),
                ok_example={"count": 46, "totals": {"england_and_wales_population_mid2025": 62010000}},
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/appeals": {
            "get": _get_op(
                "Active reviewed public police property appeals",
                "Appeals & Recovery",
                "Serves the reviewed, unexpired public projection of permitted police property appeals from Cloudflare D1 (strictly no personal victim/suspect data; no stale fallback).",
                ok_schema=_obj("checked:s expires:s", items=_list(
                    "id:s force:s nation:s place:s category:s start:s end:s published:s? ref:s refType:s url:s tags:a summary:s checked:s expires:s"),
                    lineage=LINEAGE),
                ok_example={"checked": "2026-12-27", "expires": "2027-01-25", "items": []},
            )
        },
        "/v1/appeal-sources": {
            "get": _get_op(
                "Public police appeal feed coverage and freshness",
                "Appeals & Recovery",
                "Reports per-force appeal feed availability, active item counts, categories, and upcoming expiries without exposing unpublished or rejected records.",
                ok_schema=_obj("checked:s as_of:s release:s", forces=_list(
                    "slug:s force:s enabled:b state:s last_attempt:s? last_success:s? queue:i active:i pages:i categories:a next_expiry:s? due_pages:i")),
                ok_example={"as_of": "2026-12-27", "release": RELEASE_TAG, "forces": []},
            )
        },
        "/v1/matching": {
            "get": _get_op(
                "Property matching benchmark (v0.7 evaluation)",
                "Appeals & Recovery",
                "Returns the frozen v0.7 replay of the public report search, synthetic retrieval controls and the discovery audit plan.",
                ok_schema=_obj("version:s snapshot:s register:o replay:a synthetic:o audit:a", lineage=LINEAGE),
            )
        },
        "/v1/matching/v8": {
            "get": _get_op(
                "Property matching benchmark (v0.8 evaluation)",
                "Appeals & Recovery",
                "Returns frozen v0.8 extraction and ranking results measured on synthetic descriptions and simulations.",
                ok_schema=_obj("version:s synthetic:b extraction:o experiment:o", lineage=LINEAGE),
            )
        },
        "/v1/discovery": {
            "get": _get_op(
                "Police appeal feed discovery audit (v0.8)",
                "Appeals & Recovery",
                "Returns a dated, frozen snapshot of public police feed routes across 48 forces, checked in December 2026. Use /v1/appeal-sources for current status.",
                ok_schema=_obj("checked:s scheduled:b forces:a", lineage=LINEAGE),
            )
        },
        "/v1/nations": {
            "get": _get_op(
                "Register of separate UK crime panels",
                "National & Historical Panels",
                "Returns the register of seven separate UK crime panels with their scope, period, provenance, known conflicts and SHA-256 digests. The panel data itself is published as static files under /data/nations-<id>.json.",
                ok_schema=_obj("vintage:s panels:a provenance:o conflicts:a", lineage=LINEAGE),
            )
        },
        "/v1/research": {
            "get": _get_op(
                "Publication delay, forecasting and alert research",
                "National & Historical Panels",
                "Returns precomputed research on Police.uk records: publication delays, isolated cases, rolling forecast evaluation and alert sensitivity.",
                ok_schema=_obj("schema:s fields:o rolling:o sensitivity:o query:o", lineage=LINEAGE),
            )
        },
        "/v1/experiments": {
            "get": _get_op(
                "Aggregate review and detection experiments",
                "Causal & Validation",
                "Returns eight aggregate studies covering monthly review, search radius, trend detection, source revisions and analyst workload.",
                ok_schema=_obj("schema_version:s experiments:o sources:o", lineage=LINEAGE),
            )
        },
        "/v1/evaluation": {
            "get": _get_op(
                "Seasonal baseline evaluation benchmark",
                "Causal & Validation",
                "Returns a simulated benchmark comparing five ranking methods, with results by setting, offence and area and paired uncertainty.",
                ok_schema=_obj("schema_version:s design:o overall:o by_split:o held_out:o", lineage=LINEAGE),
            )
        },
        "/v1/prospective": {
            "get": _get_op(
                "Prospective event evaluation ledger (v0.4)",
                "Causal & Validation",
                "Returns pre-registered district comparisons for 2027, their decision rules and historical replays, awaiting scoring.",
                ok_schema=_obj("schema_version:s protocol_id:s status:s studies:a", lineage=LINEAGE),
            )
        },
        "/v1/coverage-audit": {
            "get": _get_op(
                "Data coverage and reconciliation audit",
                "System Health & Meta",
                "Returns missing and partially reported Police.uk months, feed disagreements and district discrepancies.",
                ok_schema=_obj("schema_version:s provider_months:i status_counts:o exceptions:a", lineage=LINEAGE),
            )
        },
        "/v1/foi/campaigns": {
            "get": _get_op(
                "Coordinated UK FOIA 2000 / FOISA 2002 campaigns",
                "Citizen FOI Coordination",
                "Lists all 10 active national FOI campaigns (CAMP-01 through CAMP-10, 375 verified authority links, NCA statutorily excluded) with live anonymous slot counts from D1.",
                ok_schema=_obj("contract_version:s legal_notice:s", campaigns=_list(
                    "id:s campaign_id:s title:s cycle_key:s", active_slot_counts=_obj("locked:i submitted:i responded:i"))),
                ok_example={"contract_version": "1.0", "campaigns": [{"id": "CAMP-01", "active_slot_counts": {"locked": 0, "submitted": 0, "responded": 0}}]},
            )
        },
        "/v1/foi/claims": {
            "get": _get_op(
                "Active anonymous anti-Section-14 FOI slot reservations",
                "Citizen FOI Coordination",
                "Lists active locked, submitted, and responded campaign-authority slots (up to 500) to prevent duplicate Section 14 filings. Zero citizen PII or token hashes are returned. confirmation_available is false when the latest scheduled WhatDoTheyKnow probe was blocked, meaning PATCH confirmation is unlikely to succeed.",
                params=[
                    _qparam("campaign_id", "Filter by campaign ID (CAMP-01..CAMP-10)."),
                    _qparam("authority_slug", "Filter by verified WhatDoTheyKnow authority slug."),
                    _qparam("cycle_key", "Active annual cycle key (2026-2027)."),
                ],
                ok_schema=_obj("cycle_key:s active_claims_count:i", claims=_list(
                    "claim_id:s campaign_id:s authority_slug:s authority_name:s jurisdiction:s statute:s cycle_key:s status:s wdtk_request_url:s? locked_at:s expires_at:s submitted_at:s?"),
                    confirmation_available={"type": "boolean", "description": "False only when the latest wdtk_public_feed probe state is blocked."}),
                ok_example={"cycle_key": "2026-2027", "active_claims_count": 0, "claims": [], "confirmation_available": True},
            ),
            "post": {
                "tags": ["Citizen FOI Coordination"],
                "summary": "Lock an anonymous 72-hour FOI slot",
                "description": "Atomically reserves one (campaign_id, authority_slug, cycle_key) slot in D1 for 72 hours using a single-use random bearer token (stored only as SHA-256). Rate-limited per hourly salted HMAC bucket (per IPv4 address or IPv6 /64 prefix) with zero raw IPs or citizen PII stored.",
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
                    "201": _json_200("Slot reserved; returns one-time 64-hex claim_token", include_etag=False, schema=_obj(
                        "claim_id:s claim_token:s campaign_id:s authority_slug:s cycle_key:s expires_at:s status:s statute:s")),
                    "400": {"$ref": "#/components/responses/BadRequest"},
                    "403": {"description": "Cross-origin write denied", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}},
                    "404": {"$ref": "#/components/responses/NotFound"},
                    "409": {"description": "Slot already reserved or submitted (Section 14 dedup guard)", "content": {"application/json": {"schema": {"$ref": "#/components/schemas/SlotTakenResponse"}}}},
                    "415": {"$ref": "#/components/responses/UnsupportedMediaType"},
                    "429": {"$ref": "#/components/responses/RateLimited"},
                    "503": {"$ref": "#/components/responses/ServiceUnavailable"},
                },
            },
            "patch": {
                "tags": ["Citizen FOI Coordination"],
                "summary": "Confirm a public WhatDoTheyKnow request URL",
                "description": "Transitions a locked slot to submitted after verifying the private X-Claim-Token and confirming the published WhatDoTheyKnow request authority and campaign subject. Verification reads the request's JSON record or its public Atom feed (/request/<url_title>/feed). Returns 422 when WhatDoTheyKnow answers and the request does not match, and 503 verification_unavailable when neither source can be read.",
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
                    "200": _json_200("Reservation confirmed as submitted", include_etag=False,
                                     schema=_obj("claim_id:s status:s wdtk_request_url:s")),
                    "400": {"$ref": "#/components/responses/BadRequest"},
                    "401": _err("Missing X-Claim-Token"),
                    "403": _err("Invalid token or origin"),
                    "409": _err("Reservation expired, released or already submitted"),
                    "415": {"$ref": "#/components/responses/UnsupportedMediaType"},
                    "422": _err("unverified_request: the WhatDoTheyKnow request was not found or its authority or title does not match"),
                    "429": {"$ref": "#/components/responses/RateLimited"},
                    "503": _err("verification_unavailable: WhatDoTheyKnow could not be checked automatically. service_unavailable: the reservation service failed."),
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
                    "200": _json_200("Reservation released", include_etag=False, schema=_obj("claim_id:s status:s")),
                    "400": {"$ref": "#/components/responses/BadRequest"},
                    "401": _err("Missing X-Claim-Token"),
                    "403": _err("Invalid token or origin"),
                    "409": _err("Reservation no longer active"),
                    "415": {"$ref": "#/components/responses/UnsupportedMediaType"},
                    "503": {"$ref": "#/components/responses/ServiceUnavailable"},
                },
            },
        },
        "/v1/accountability": {
            "get": _get_op(
                "Public accountability register",
                "Causal & Validation",
                "Returns open research questions with denominators, alternative explanations, related FOI drafts and retest windows. Filters match whole values, ignoring case and punctuation.",
                params=[
                    _qparam("module", "Filter by topic (e.g. Rape, Shoplifting)."),
                    _qparam("status", "Filter by status (e.g. Open question)."),
                    _qparam("area", "Filter by the entry's full area label (e.g. Cheshire, England and Wales · 43 forces)."),
                ],
                ok_schema=_obj("count:i served_from:s governance_charter:o", entries=_list("id:s area:s module:s finding:s status:s")),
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
                ok_schema=_obj("register_version:s register_root_sha256:s count:i chain_integrity:o served_from:s",
                               predictions=_list("id:s status:s chain_hash:s prediction_spec:o")),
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
                    _qparam("public_only", "Filter by public aggregate data eligibility. true returns eligible entries, false returns only ineligible entries.", {"type": "string", "enum": ["true", "false"]}),
                ],
                ok_schema=_obj("count:i", interventions=_list("id:s domain:s public_data_eligible:b"), lineage=LINEAGE),
                ok_example={"count": 10, "interventions": [{"id": "INT-2024-SDS40", "effective_date": "2024-09-10"}]},
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/historical": {
            "get": _get_op(
                "9-to-18 year official historical crime panels",
                "National & Historical Panels",
                "Serves 14-year Home Office PFA quarterly series (57 quarters 2012-06..2026-06), 18.25-year knife crime quarterly series (73 quarters 2008-06..2026-06), and 9-year Police.uk monthly series (108 months 2017-11..2026-10) with missing uploads strictly represented as null. With series=all, a force or offence filter selects the pfa series.",
                params=[
                    _qparam("series", "Historical series selector.", {"type": "string", "enum": ["all", "pfa", "knife", "police_uk_monthly"], "default": "all"}),
                    _qparam("force", "Optional force name, Police.uk ID or WhatDoTheyKnow slug (e.g. dorset, metropolitan, the_met)."),
                    _qparam("offence", "Optional offence category (for knife/police_uk_monthly, do not combine with force)."),
                ],
                ok_schema=_obj("downloads:o", optional="quarters:a months:a force:s offence:s category:s",
                               series={"type": "string", "enum": ["all", "pfa", "knife", "police_uk_monthly"]}, lineage=LINEAGE),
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
                ok_schema=_obj("schema_version:s", optional="section:s", lineage=LINEAGE),
                ok_example={"schema_version": "1.0.0", "section_a_null_calibration": {}},
                extra_responses={"404": {"$ref": "#/components/responses/NotFound"}},
            )
        },
        "/v1/justice": {
            "get": _get_op(
                "Whole-system UK justice bottlenecks and econometric results (v0.9)",
                "Justice Pipeline & Harm",
                "Serves strictly unit-separated multi-agency justice pipeline metrics (ONS Crime Severity Score, MoJ Crown Court backlog & timeliness, CPS charging/convictions, HMPPS/OMSQ prison remand & capacity, POCA non-additive asset recovery funnel, and FNO 67-quarter structural audit) with Newey-West HAC econometric verdicts. observatory_version identifies the model release; lineage.release identifies the API release.",
                ok_schema=_obj("schema_version:s observatory_version:s section:s unit_separation_charter:s? downloads:o", lineage=LINEAGE),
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
                ok_schema=_obj("period:s ons_css_reference_fy:s count:i", scorecards=_list("slug:s force:s quadrant:s"), lineage=LINEAGE),
                ok_example={
                    "period": "Year ending June 2026 (with June 2025 YoY comparator)",
                    "ons_css_reference_fy": "2024-25 (Year ending March 2025)",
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
                ok_schema={"oneOf": [
                    {"title": "Directory", **_obj("count:i", forces=_list("slug:s force_name:s jurisdiction:s"), lineage=LINEAGE)},
                    {"title": "Force dossier", **_obj(
                        "slug:s force_name:s jurisdiction:s recommended_foi_campaigns:a",
                        active_appeals=_obj("count:i? checked:s? categories:a",
                                            source={"type": "string", "enum": ["d1_active_register", "unavailable"]}),
                        lineage=LINEAGE)},
                ]},
                ok_example={
                    "slug": "dorset",
                    "force_name": "Dorset",
                    "transparency": {"score_0_100": 100.0, "grade": "A"},
                    "active_appeals": {"count": 11, "source": "d1_active_register", "checked": "2026-12-28", "categories": ["burglary"]},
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
                    _qparam("town", "Case-insensitive UK town name or alias lookup (e.g. wareham, leeds, Cwmbrân, Bangor (NI), derry/londonderry).",
                            {"type": "string", "minLength": 2, "maxLength": 80}),
                    _qparam("corridor", "Arterial corridor code filter (e.g. M1, M4, A303, M1 (NI)).",
                            {"type": "string", "minLength": 1, "maxLength": 20}),
                ],
                ok_schema={"oneOf": [
                    {"title": "Full gazetteer", **_obj("precision:s sources:a towns_count:i corridor_definitions:a aliases:o towns:o", lineage=LINEAGE)},
                    {"title": "Filtered matches", **_obj("precision:s sources:a query:o count:i",
                                                         matches=_list("key:s name:s lat:n lng:n corridors:a"), lineage=LINEAGE)},
                ]},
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
                ok_schema=_obj("openapi:s info:o paths:o"),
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
                "**HTTP conventions:** Every GET route also answers HEAD with the same status and headers and an empty body. "
                "Unsupported methods return 405 with an Allow header. Unknown or repeated query parameters return 400 invalid_parameter "
                "(except on the unavailable /v1/outcomes/diff). "
                "Successful GET responses carry a weak ETag, exposed to cross-origin clients, and If-None-Match accepts a comma-separated list.\n\n"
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
                    "description": "Weak ETag, or a comma-separated list of ETags, returned by prior GET requests for conditional 304 Not Modified revalidation.",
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
                    "description": "HTTP cache directive (public max-age for static aggregate assets; no-store for live D1 reservations, appeals and force dossiers).",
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
                "SlotTakenResponse": {
                    "type": "object",
                    "required": ["error", "data_plane"],
                    "properties": {
                        "error": {"$ref": "#/components/schemas/ErrorResponse/properties/error"},
                        "existing_claim": {"type": "object", "description": "The active claim holding this slot."},
                        "data_plane": {"type": "string", "const": "open_public_aggregate_only"},
                    },
                },
                "Lineage": {
                    "type": "object",
                    "required": ["object_key", "sha256_digest"],
                    "properties": {
                        "version": {"type": "string"},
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
                "UnsupportedMediaType": _err("Request body must be application/json."),
                "ServiceUnavailable": _err("Temporary service failure. Retry later."),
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
        assert len(existing.get("paths", {})) == 31, "Expected exactly 31 paths"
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
