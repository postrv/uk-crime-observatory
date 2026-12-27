#!/usr/bin/env python3
"""
WhatDoTheyKnow (WDTK) Citizen FOI Flywheel Engine
=================================================
UK Crime & Justice Open Observatory (<£100/mo solo platform).

Capabilities:
1. Pre-filled WhatDoTheyKnow deep-link generator & validator (<3,500 chars,
   UTF-8 RFC 3986 percent-encoding, FOIA 2000 vs FOISA 2002 variant selection,
   statutory exemption enforcement e.g. NCA s.23 FOIA exemption).
2. Section 14 Anti-Vexatious / Anti-Campaign-Spam claim-slot coordinator
   (max 1 active request per authority x campaign x 12-month cycle, zero PII).
3. Live read-only WDTK Atom/JSON feed poller (`poll_wdtk`) with polite
   rate-limit handling, status normalisation, zero-PII requester scrubbing,
   and attachment URL / attachment-mention extraction. Never bypasses HTTP 403
   or anti-bot challenges.
4. Deterministic disclosure parser & PDF quarantine pipeline (`parse_disclosure`)
   supporting CSV, XLSX, ODS (stdlib), and PDF quarantine with exact
   token-budget & GBP cost estimates + mandatory human sign-off + SHA-256
   provenance hashing.
5. Built-in end-to-end self-test suite (`--self-test`).

Usage:
    python3 wdtk_engine.py generate-links
    python3 wdtk_engine.py smoke-test
    python3 wdtk_engine.py parse --file disclosure.csv --campaign CAMP-01 --authority dorset_police
    python3 wdtk_engine.py self-test
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import math
import re
import sys
import tempfile
import time
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

try:
    import openpyxl  # type: ignore
except ImportError:
    openpyxl = None

try:
    import pdfplumber  # type: ignore
except ImportError:
    pdfplumber = None


# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
DEFAULT_AUTHORITIES_PATH = DATA_DIR / "wdtk_authorities.json"
DEFAULT_CAMPAIGNS_PATH = DATA_DIR / "foi_campaigns.json"
DEFAULT_LINKS_OUT_PATH = DATA_DIR / "foi_campaign_links.json"
DEFAULT_SMOKE_OUT_PATH = DATA_DIR / "wdtk_live_smoke_test.json"

WDTK_BASE_URL = "https://www.whatdotheyknow.com"
MAX_DEEP_LINK_LENGTH = 3500
POLITE_USER_AGENT = (
    "UKCrimeObservatory-FOI-Flywheel/1.0 "
    "(civic open-data research; strictly read-only feed polling)"
)

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}

STATUS_ICON_MAP = {
    "icon_successful": "successful",
    "icon_partially_successful": "partially_successful",
    "icon_waiting_response": "awaiting_response",
    "icon_waiting_classification": "awaiting_classification",
    "icon_rejected": "refused",
    "icon_not_held": "not_held",
    "icon_overdue": "overdue",
    "icon_very_overdue": "overdue",
    "icon_internal_review": "internal_review",
    "icon_waiting_clarification": "awaiting_clarification",
    "icon_user_withdrawn": "withdrawn",
    "icon_gone_postal": "postal_response",
    "icon_error_message": "delivery_error",
}

SUPPRESSION_TOKENS = {
    "<5", "<=5", "<3", "<10", "*", "**", "[c]", "[z]", "c", "x", "n/a",
    "na", "nil", "suppressed", "redacted", "-", "--", "—", "not held",
    "not recorded", "unknown", ""
}

ATTACHMENT_EXT_RE = re.compile(
    r"https?://[^\s\"'<>]+\.(?:csv|xlsx|xls|ods|pdf)(?:\?[^\s\"'<>]*)?",
    re.IGNORECASE,
)
ATTACHMENT_MENTION_RE = re.compile(
    r"\b(?:attached|attachment|enclosed|spreadsheet|excel|csv|table\s+attached|appendix)\b",
    re.IGNORECASE,
)
# Zero-PII redaction patterns for public feed snippets
SALUTATION_RE = re.compile(
    r"\b(Dear|Hello|Hi|FAO|Attention)\s+(?:Mr|Mrs|Ms|Miss|Mx|Dr|Prof|Sir|Dame)?\.?\s*[A-Z][a-zA-Z'’-]+(?:\s+[A-Z][a-zA-Z'’-]+){0,2}",
    re.UNICODE,
)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"\b(?:\+44\s?|0)\d{2,4}[\s-]?\d{3,4}[\s-]?\d{3,4}\b")

# Low-cost structured PDF table extraction pricing (conservative 2026 Gemini Flash / GPT-4o-mini blend)
LLM_INPUT_USD_PER_1M = 0.30
LLM_OUTPUT_USD_PER_1M = 0.60
USD_TO_GBP = 0.79
IMAGE_PAGE_TOKENS = 1290


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sanitise_public_snippet(raw_text: str, max_len: int = 240) -> str:
    """Scrub personal salutations, emails, and phone numbers from feed excerpts."""
    text = html.unescape(raw_text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = SALUTATION_RE.sub(r"\1 [REDACTED_REQUESTER]", text)
    text = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = PHONE_RE.sub("[REDACTED_PHONE]", text)
    if len(text) > max_len:
        text = text[: max_len - 3].rstrip() + "..."
    return text


def normalise_header(name: Any) -> str:
    s = str(name or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_")


# ---------------------------------------------------------------------------
# 1. Pre-filled WDTK Deep-Link Generator & Validator
# ---------------------------------------------------------------------------

def load_authorities(path: Path = DEFAULT_AUTHORITIES_PATH) -> Dict[str, Dict[str, Any]]:
    with path.open(encoding="utf-8") as f:
        doc = json.load(f)
    return {a["id"]: a for a in doc["authorities"]}


def load_campaigns(path: Path = DEFAULT_CAMPAIGNS_PATH) -> Dict[str, Any]:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def select_statute_variant(
    campaign: Dict[str, Any], authority: Dict[str, Any]
) -> Tuple[str, Dict[str, Any]]:
    """Select the exact statutory template variant matching authority id, category, statute & jurisdiction."""
    variants = campaign.get("statute_variants", {})
    auth_id = authority["id"]
    auth_cat = authority.get("category")
    auth_statute = authority["statutory_regime"]
    auth_juris = authority["jurisdiction"]

    # Priority 1: Explicit authority_ids match (e.g. CPS in CAMP-07, Home Office in CAMP-10)
    for key, var in variants.items():
        if auth_id in var.get("authority_ids", []):
            return key, var

    # Priority 2: Explicit categories + statute + jurisdiction match
    for key, var in variants.items():
        cats = var.get("categories")
        if (
            cats
            and auth_cat in cats
            and var.get("statute") == auth_statute
            and auth_juris in var.get("jurisdictions", [])
        ):
            return key, var

    # Priority 3: Exact match on both statute and jurisdiction (without incompatible authority_ids/categories)
    for key, var in variants.items():
        if var.get("authority_ids") or var.get("categories"):
            continue
        if var.get("statute") == auth_statute and auth_juris in var.get("jurisdictions", []):
            return key, var

    # Priority 4: Match on statute only
    for key, var in variants.items():
        if var.get("authority_ids") or var.get("categories"):
            continue
        if var.get("statute") == auth_statute:
            return key, var

    # Fallback to top-level template
    return "DEFAULT", {
        "statute": auth_statute,
        "jurisdictions": [auth_juris],
        "subject_template": campaign["subject_template"],
        "body_template": campaign["body_template"],
    }


def recommend_campaign_for_offence(
    offence_or_category: str,
    campaigns_doc: Optional[Dict[str, Any]] = None,
    links_doc: Optional[Dict[str, Any]] = None,
    authority_slug: Optional[str] = None,
) -> Dict[str, Any]:
    """Resolve any Police.uk street-crime slug or Home Office offence group to its FOI campaign & WDTK link."""
    if campaigns_doc is None:
        campaigns_doc = load_campaigns()
    mapping = campaigns_doc.get("offence_to_campaign_map", {})
    puk = mapping.get("police_uk_categories", {})
    ho = mapping.get("home_office_offences", {})

    key_clean = offence_or_category.strip()
    key_low = key_clean.lower()

    entry = puk.get(key_low) or ho.get(key_clean)
    matched_source = "police_uk_categories" if key_low in puk else ("home_office_offences" if key_clean in ho else None)
    if entry is None:
        for k, v in ho.items():
            if k.lower() == key_low:
                entry = v
                matched_source = "home_office_offences"
                break
    if entry is None:
        entry = {"primary_campaign_id": "CAMP-04", "secondary_campaign_ids": ["CAMP-01"]}
        matched_source = "fallback"

    primary_id = entry["primary_campaign_id"]
    secondary_ids = list(entry.get("secondary_campaign_ids", []))
    matched_link = None
    if links_doc is not None and authority_slug:
        links = links_doc.get("links", [])
        for cid in [primary_id] + secondary_ids:
            matched_link = next(
                (l for l in links if l["campaign_id"] == cid and l["wdtk_slug"] == authority_slug),
                None,
            )
            if matched_link is not None:
                break
        if matched_link is None:
            matched_link = next((l for l in links if l["campaign_id"] == primary_id), None)

    return {
        "query": offence_or_category,
        "matched_source": matched_source,
        "primary_campaign_id": primary_id,
        "secondary_campaign_ids": secondary_ids,
        "rationale": entry.get("rationale"),
        "recommended_link": matched_link,
    }


def build_wdtk_deep_link(
    wdtk_slug: str,
    title: str,
    default_letter: str,
    tags: str,
    max_length: int = MAX_DEEP_LINK_LENGTH,
) -> Dict[str, Any]:
    """Build and strictly validate a UTF-8 RFC 3986 percent-encoded WDTK deep link."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", wdtk_slug):
        raise ValueError(f"Invalid WDTK authority slug: {wdtk_slug!r}")

    params = [
        ("title", title.strip()),
        ("default_letter", default_letter.strip()),
        ("tags", tags.strip()),
    ]
    query = urllib.parse.urlencode(params, quote_via=urllib.parse.quote, encoding="utf-8")
    url = f"{WDTK_BASE_URL}/new/{wdtk_slug}?{query}"

    url_len = len(url)
    if url_len >= max_length:
        raise ValueError(
            f"Deep link for {wdtk_slug} exceeds safe length limit ({url_len} >= {max_length} chars)"
        )

    # Round-trip decode verification
    parsed = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qs(parsed.query, strict_parsing=True)
    assert parsed.scheme == "https"
    assert parsed.netloc == "www.whatdotheyknow.com"
    assert parsed.path == f"/new/{wdtk_slug}"
    assert qs["title"][0] == title.strip()
    assert qs["default_letter"][0] == default_letter.strip()
    assert qs["tags"][0] == tags.strip()

    return {
        "launch_url": url,
        "url_length": url_len,
        "within_safe_limit": url_len < max_length,
        "encoding": "UTF-8 RFC3986 (%20)",
    }


def build_wdtk_precheck_search_url(authority_slug: str, campaign_slug: str, title: str) -> str:
    """Build a read-only WDTK search URL so citizens check existing disclosures first (s.14 safeguard)."""
    keywords = " ".join(title.split()[:4])
    q = f"body:{authority_slug} {keywords}"
    return f"{WDTK_BASE_URL}/list/all?query={urllib.parse.quote(q, encoding='utf-8')}"


def generate_campaign_links(
    authorities_path: Path = DEFAULT_AUTHORITIES_PATH,
    campaigns_path: Path = DEFAULT_CAMPAIGNS_PATH,
    output_path: Optional[Path] = DEFAULT_LINKS_OUT_PATH,
) -> Dict[str, Any]:
    """Generate and validate pre-filled WDTK deep links for all campaign x authority pairs."""
    authorities = load_authorities(authorities_path)
    campaigns_doc = load_campaigns(campaigns_path)

    links: List[Dict[str, Any]] = []
    exempt_notices: List[Dict[str, Any]] = []
    campaign_counts: Dict[str, int] = {}

    for camp in campaigns_doc["campaigns"]:
        cid = camp["id"]
        c_count = 0
        cycle = camp.get("cycle_year", "2026-2027")

        for auth_id in camp["target_authority_ids"]:
            if auth_id not in authorities:
                raise KeyError(
                    f"Campaign {cid} references unknown authority_id {auth_id!r} not in {authorities_path}"
                )
            auth = authorities[auth_id]

            # Statutory exemption gate (e.g., NCA under s.23 FOIA / Crime and Courts Act 2013)
            if not auth.get("foi_subject", True):
                exempt_notices.append({
                    "campaign_id": cid,
                    "authority_id": auth_id,
                    "official_name": auth["official_name"],
                    "statutory_regime": auth["statutory_regime"],
                    "reason": auth.get("statutory_notes", "Authority is exempt from FOIA 2000."),
                    "alternative_routes": auth.get("alternative_routes", []),
                })
                continue

            variant_key, variant = select_statute_variant(camp, auth)
            subject = variant["subject_template"]
            body = variant["body_template"]
            # Append per-authority machine tag alongside campaign tag for exact Atom feed matching
            tags = f"{camp['machine_tag']} auth:{auth['wdtk_slug']}"

            link_meta = build_wdtk_deep_link(
                wdtk_slug=auth["wdtk_slug"],
                title=subject,
                default_letter=body,
                tags=tags,
            )

            slot_key = f"{cid}:{auth['wdtk_slug']}:{cycle}"
            links.append({
                "slot_key": slot_key,
                "campaign_id": cid,
                "campaign_title": camp["title"],
                "module": camp["module"],
                "authority_id": auth_id,
                "wdtk_slug": auth["wdtk_slug"],
                "official_name": auth["official_name"],
                "home_office_force_name": auth.get("home_office_force_name"),
                "jurisdiction": auth["jurisdiction"],
                "statutory_regime": auth["statutory_regime"],
                "statute_variant": variant_key,
                "cost_limit_gbp": auth["cost_limit_gbp"],
                "response_deadline_working_days": auth["response_deadline_working_days"],
                "regulator": auth["regulator"],
                "subject": subject,
                "body_preview": body,
                "tags": tags,
                "launch_url": link_meta["launch_url"],
                "url_length": link_meta["url_length"],
                "precheck_search_url": build_wdtk_precheck_search_url(
                    auth["wdtk_slug"], camp["slug"], subject
                ),
                "wdtk_body_url": auth["wdtk_body_url"],
                "wdtk_atom_feed_url": auth["wdtk_atom_feed_url"],
                "section14_status": "open_unclaimed",
                "cycle_year": cycle,
            })
            c_count += 1

        # Also preserve campaign-level documented exemptions (like NCA in CAMP-06)
        for ex in camp.get("exempt_authorities_noted", []):
            exempt_notices.append({
                "campaign_id": cid,
                "authority_id": ex["authority_id"],
                "official_name": ex["official_name"],
                "statutory_regime": "EXEMPT_FOIA_2000",
                "reason": ex["reason"],
                "alternative_routes": ex.get("lawful_alternative_routes", []),
            })

        campaign_counts[cid] = c_count

    max_len = max((x["url_length"] for x in links), default=0)
    min_len = min((x["url_length"] for x in links), default=0)

    payload = {
        "schema_version": "1.0.0",
        "generated_at_utc": utc_now_iso(),
        "url_length_limit": MAX_DEEP_LINK_LENGTH,
        "summary": {
            "total_links": len(links),
            "total_exempt_notices": len(exempt_notices),
            "all_urls_under_limit": all(x["url_length"] < MAX_DEEP_LINK_LENGTH for x in links),
            "min_url_length": min_len,
            "max_url_length": max_len,
            "links_by_campaign": campaign_counts,
            "links_by_statute": {
                "FOIA 2000": sum(1 for x in links if x["statutory_regime"] == "FOIA 2000"),
                "FOISA 2002": sum(1 for x in links if x["statutory_regime"] == "FOISA 2002"),
            },
        },
        "exempt_notices": exempt_notices,
        "links": links,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

    return payload


# ---------------------------------------------------------------------------
# 2. Section 14 Claim-Slot Lock Coordinator (Zero PII)
# ---------------------------------------------------------------------------

@dataclass
class ClaimSlot:
    slot_key: str
    campaign_id: str
    authority_slug: str
    cycle_year: str
    status: str  # claimed | submitted | completed | released
    claim_token_hash: str  # SHA-256 of anonymous client token; zero PII
    claimed_at_utc: str
    expires_at_utc: str
    wdtk_request_url: Optional[str] = None


class ClaimSlotStore:
    """Anti-Section-14 duplicate-prevention store (1 coordinated request per authority x campaign x cycle)."""

    def __init__(self, ttl_hours: int = 72):
        self.ttl_hours = ttl_hours
        self.slots: Dict[str, ClaimSlot] = {}

    def _is_active(self, slot: ClaimSlot, now: datetime) -> bool:
        if slot.status in ("submitted", "completed"):
            return True
        if slot.status == "claimed":
            exp = datetime.fromisoformat(slot.expires_at_utc.replace("Z", "+00:00"))
            return now < exp
        return False

    def claim(
        self,
        campaign_id: str,
        authority_slug: str,
        cycle_year: str,
        raw_client_token: str,
        now: Optional[datetime] = None,
    ) -> Tuple[bool, str, Optional[ClaimSlot]]:
        now = now or datetime.now(timezone.utc)
        slot_key = f"{campaign_id}:{authority_slug}:{cycle_year}"
        existing = self.slots.get(slot_key)
        if existing and self._is_active(existing, now):
            return (
                False,
                f"Reservation for slot {slot_key} is already {existing.status} "
                f"(please check existing requests).",
                existing,
            )

        token_hash = sha256_bytes(raw_client_token.encode("utf-8"))
        expires = now + timedelta(hours=self.ttl_hours)
        slot = ClaimSlot(
            slot_key=slot_key,
            campaign_id=campaign_id,
            authority_slug=authority_slug,
            cycle_year=cycle_year,
            status="claimed",
            claim_token_hash=token_hash,
            claimed_at_utc=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            expires_at_utc=expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        self.slots[slot_key] = slot
        return True, f"Claim lock acquired (valid for {self.ttl_hours} hours).", slot

    def confirm_submitted(
        self, slot_key: str, raw_client_token: str, wdtk_request_url: str
    ) -> Tuple[bool, str]:
        slot = self.slots.get(slot_key)
        if not slot:
            return False, "Slot not found."
        if slot.claim_token_hash != sha256_bytes(raw_client_token.encode("utf-8")):
            return False, "Invalid claim token."
        if not wdtk_request_url.startswith(f"{WDTK_BASE_URL}/request/"):
            return False, "URL must be a canonical public WhatDoTheyKnow request URL."
        slot.status = "submitted"
        slot.wdtk_request_url = wdtk_request_url
        return True, "Submission confirmed; slot locked for 12-month cycle."


# ---------------------------------------------------------------------------
# 3. Live Read-Only WDTK Atom/JSON Feed Poller (`poll_wdtk`)
# ---------------------------------------------------------------------------

def _classify_event_type(plain_requester_line: str) -> str:
    low = plain_requester_line.lower()
    if low.startswith("response by"):
        return "response"
    if low.startswith("follow up sent"):
        return "follow_up"
    if "annotated by" in low:
        return "annotation"
    if "internal review" in low:
        return "internal_review"
    if low.startswith("request sent to"):
        return "request_sent"
    return "update"


def _normalise_status_from_classes(classes: List[str], status_text: str) -> str:
    for cls in classes:
        for token in cls.split():
            if token in STATUS_ICON_MAP:
                return STATUS_ICON_MAP[token]
    low = status_text.strip().lower()
    if "partially successful" in low:
        return "partially_successful"
    if "successful" in low:
        return "successful"
    if "refused" in low or "rejected" in low:
        return "refused"
    if "not held" in low:
        return "not_held"
    if "overdue" in low:
        return "overdue"
    if "awaiting response" in low:
        return "awaiting_response"
    if "awaiting classification" in low:
        return "awaiting_classification"
    if "internal review" in low:
        return "internal_review"
    return "unknown"


def parse_atom_feed(xml_text: str, source_url: str) -> Dict[str, Any]:
    """Parse a WhatDoTheyKnow Atom XML feed into structured, zero-PII event records."""
    root = ET.fromstring(xml_text)
    feed_title = (root.findtext("atom:title", default="", namespaces=ATOM_NS) or "").strip()
    entries_out: List[Dict[str, Any]] = []

    for entry in root.findall("atom:entry", ATOM_NS):
        raw_id = entry.findtext("atom:id", default="", namespaces=ATOM_NS) or ""
        m_id = re.search(r"InfoRequestEvent/(\d+)", raw_id)
        event_id = m_id.group(1) if m_id else raw_id
        published = (entry.findtext("atom:published", default="", namespaces=ATOM_NS) or "").strip()
        title = html.unescape((entry.findtext("atom:title", default="", namespaces=ATOM_NS) or "").strip())
        link_el = entry.find("atom:link", ATOM_NS)
        event_url = link_el.attrib.get("href", "") if link_el is not None else ""
        content_html = entry.findtext("atom:content", default="", namespaces=ATOM_NS) or ""

        # Extract authority slug & name (never requester name/profile URL!)
        auth_match = re.search(
            r'href="https://www\.whatdotheyknow\.com/body/([a-z0-9_-]+)"[^>]*>([^<]+)</a>',
            content_html,
            re.IGNORECASE,
        )
        authority_slug = auth_match.group(1) if auth_match else None
        authority_name = html.unescape(auth_match.group(2).strip()) if auth_match else None

        # Extract event type from requester div (discarding requester PII immediately)
        req_div_match = re.search(
            r'<div class="requester">(.*?)</div>', content_html, re.DOTALL | re.IGNORECASE
        )
        req_plain = re.sub(r"<[^>]+>", " ", req_div_match.group(1)) if req_div_match else ""
        req_plain = re.sub(r"\s+", " ", html.unescape(req_plain)).strip()
        event_type = _classify_event_type(req_plain)

        # Extract status icon class + label
        classes = re.findall(r'class="([^"]+)"', content_html)
        strong_match = re.search(r"<strong>(.*?)</strong>", content_html, re.DOTALL | re.IGNORECASE)
        status_label = re.sub(r"\s+", " ", strong_match.group(1)).strip() if strong_match else ""
        status = _normalise_status_from_classes(classes, status_label)

        # Extract description excerpt & scrub PII
        desc_match = re.search(
            r'<span class="desc"[^>]*>(.*?)</span>', content_html, re.DOTALL | re.IGNORECASE
        )
        raw_desc = desc_match.group(1) if desc_match else ""
        snippet = sanitise_public_snippet(raw_desc)

        # Extract direct attachment URLs (.csv/.xlsx/.ods/.pdf) if present in feed content
        attachment_urls = sorted(set(ATTACHMENT_EXT_RE.findall(content_html)))
        mentions_attachment = bool(ATTACHMENT_MENTION_RE.search(raw_desc))

        entries_out.append({
            "event_id": event_id,
            "event_url": event_url,
            "title": title,
            "authority_slug": authority_slug,
            "authority_name": authority_name,
            "event_type": event_type,
            "status": status,
            "status_label_raw": status_label,
            "published_at": published,
            "response_date": published[:10] if event_type == "response" and len(published) >= 10 else None,
            "attachment_urls": attachment_urls,
            "mentions_attachment": mentions_attachment,
            "has_pending_attachment_fetch": mentions_attachment and len(attachment_urls) == 0,
            "snippet_pii_scrubbed": snippet,
        })

    status_breakdown: Dict[str, int] = {}
    for e in entries_out:
        status_breakdown[e["status"]] = status_breakdown.get(e["status"], 0) + 1

    return {
        "source_url": source_url,
        "feed_format": "atom_xml",
        "feed_title": feed_title,
        "entry_count": len(entries_out),
        "status_breakdown": status_breakdown,
        "entries": entries_out,
    }


def parse_json_feed(payload: Any, source_url: str) -> Dict[str, Any]:
    """Parse an Alaveteli/WDTK JSON request or listing payload (when authorised/provided)."""
    items = payload if isinstance(payload, list) else [payload]
    entries_out: List[Dict[str, Any]] = []

    for obj in items:
        if not isinstance(obj, dict):
            continue
        req_id = str(obj.get("id", ""))
        url_title = obj.get("url_title", "")
        title = obj.get("title", "")
        raw_state = str(obj.get("described_state") or obj.get("display_status") or "unknown").lower()
        state_map = {
            "successful": "successful",
            "partially_successful": "partially_successful",
            "waiting_response": "awaiting_response",
            "waiting_classification": "awaiting_classification",
            "rejected": "refused",
            "not_held": "not_held",
            "overdue": "overdue",
            "very_overdue": "overdue",
            "internal_review": "internal_review",
        }
        status = state_map.get(raw_state, raw_state)
        body_obj = obj.get("public_body") or {}
        authority_slug = body_obj.get("url_name")
        authority_name = body_obj.get("name")

        attachment_urls: List[str] = []
        latest_response_date: Optional[str] = None
        for msg in obj.get("incoming_messages", []):
            sent_at = msg.get("sent_at") or msg.get("created_at")
            if sent_at and (latest_response_date is None or sent_at > latest_response_date):
                latest_response_date = str(sent_at)[:10]
            for att in msg.get("foi_attachments", []):
                u = att.get("url") or att.get("download_url") or ""
                if u and ATTACHMENT_EXT_RE.search(u):
                    attachment_urls.append(u)

        entries_out.append({
            "request_id": req_id,
            "request_url": f"{WDTK_BASE_URL}/request/{url_title}" if url_title else source_url,
            "title": title,
            "authority_slug": authority_slug,
            "authority_name": authority_name,
            "status": status,
            "updated_at": obj.get("updated_at"),
            "response_date": latest_response_date,
            "attachment_urls": sorted(set(attachment_urls)),
            "tags": [t[0] if isinstance(t, list) else str(t) for t in obj.get("tags", [])],
        })

    return {
        "source_url": source_url,
        "feed_format": "wdtk_json",
        "entry_count": len(entries_out),
        "entries": entries_out,
    }


def poll_wdtk(
    feed_url: str,
    timeout: int = 20,
    max_retries_429: int = 2,
) -> Dict[str, Any]:
    """
    Poll a live public WhatDoTheyKnow Atom or JSON feed (strictly read-only).
    Respects HTTP 429 Retry-After politely and NEVER bypasses HTTP 403/Cloudflare blocks.
    """
    headers = {"User-Agent": POLITE_USER_AGENT}
    fetched_at = utc_now_iso()

    for attempt in range(max_retries_429 + 1):
        resp = requests.get(feed_url, headers=headers, timeout=timeout)
        fetched_at = utc_now_iso()
        if resp.status_code == 429 and attempt < max_retries_429:
            retry_after = resp.headers.get("Retry-After", "10")
            wait_s = int(retry_after) if str(retry_after).isdigit() else 10
            time.sleep(min(wait_s, 30))
            continue
        break

    content_type = resp.headers.get("content-type", "")
    result: Dict[str, Any] = {
        "url": feed_url,
        "http_status": resp.status_code,
        "content_type": content_type,
        "bytes_received": len(resp.content),
        "fetched_at_utc": fetched_at,
    }

    if resp.status_code == 403:
        result["status"] = "blocked_bot_challenge"
        result["note"] = (
            "Endpoint returned HTTP 403 (Cloudflare protection). "
            "Observatory strictly respects access controls and uses open /feed/* Atom endpoints."
        )
        return result

    if resp.status_code != 200:
        result["status"] = f"http_error_{resp.status_code}"
        return result

    if "xml" in content_type or resp.text.lstrip().startswith("<?xml"):
        parsed = parse_atom_feed(resp.text, feed_url)
        result["status"] = "ok"
        result.update(parsed)
    elif "json" in content_type or resp.text.lstrip().startswith(("{", "[")):
        parsed = parse_json_feed(resp.json(), feed_url)
        result["status"] = "ok"
        result.update(parsed)
    else:
        result["status"] = "unexpected_content_type"

    return result


def run_live_smoke_test(output_path: Path = DEFAULT_SMOKE_OUT_PATH) -> Dict[str, Any]:
    """Run a polite, strictly read-only smoke test against live public WDTK feeds."""
    targets = [
        ("dorset_police_body_atom", f"{WDTK_BASE_URL}/feed/body/dorset_police"),
        ("home_office_body_atom", f"{WDTK_BASE_URL}/feed/body/home_office"),
        ("police_scotland_body_atom", f"{WDTK_BASE_URL}/feed/body/police_scotland"),
        ("burglary_successful_search_atom", f"{WDTK_BASE_URL}/feed/search/burglary%20status:successful"),
        ("observatory_tag_search_atom", f"{WDTK_BASE_URL}/feed/search/tag:ukcrimeobs"),
        ("body_json_probe_honest_check", f"{WDTK_BASE_URL}/body/dorset_police.json"),
    ]

    feeds: Dict[str, Any] = {}
    for idx, (label, url) in enumerate(targets):
        if idx > 0:
            time.sleep(2.2)  # Polite rate limiting for mySociety infrastructure
        feeds[label] = poll_wdtk(url)

    atom_ok = [v for k, v in feeds.items() if k.endswith("_atom") and v.get("http_status") == 200]
    total_events = sum(v.get("entry_count", 0) for v in atom_ok)
    total_responses = sum(
        sum(1 for e in v.get("entries", []) if e.get("event_type") == "response")
        for v in atom_ok
    )
    total_attachment_mentions = sum(
        sum(1 for e in v.get("entries", []) if e.get("mentions_attachment"))
        for v in atom_ok
    )

    report = {
        "schema_version": "1.0.0",
        "executed_at_utc": utc_now_iso(),
        "mode": "strictly_read_only_live_poll",
        "pii_scrubbing": "enabled (requester names, profile handles, salutations, emails & phone numbers stripped)",
        "summary": {
            "atom_feeds_tested": 5,
            "atom_feeds_http_200": len(atom_ok),
            "json_probe_http_status": feeds["body_json_probe_honest_check"]["http_status"],
            "total_live_events_parsed": total_events,
            "total_response_events_parsed": total_responses,
            "responses_mentioning_attachments": total_attachment_mentions,
        },
        "feeds": feeds,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    return report


# ---------------------------------------------------------------------------
# 4. Deterministic Disclosure Parser & PDF Quarantine Pipeline
# ---------------------------------------------------------------------------

def _read_csv_matrix(raw_bytes: bytes) -> List[List[str]]:
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Unable to decode CSV bytes")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    return [[cell.strip() for cell in row] for row in reader if any(c.strip() for c in row)]


def _read_xlsx_matrix(raw_bytes: bytes) -> List[List[str]]:
    if openpyxl is None:
        raise RuntimeError("openpyxl is required to parse .xlsx disclosures")
    wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
    best_rows: List[List[str]] = []
    for ws in wb.worksheets:
        rows: List[List[str]] = []
        for row in ws.iter_rows(values_only=True):
            cleaned = ["" if v is None else str(v).strip() for v in row]
            if any(cleaned):
                rows.append(cleaned)
        if len(rows) > len(best_rows):
            best_rows = rows
    wb.close()
    return best_rows


def _read_ods_matrix(raw_bytes: bytes) -> List[List[str]]:
    """Zero-dependency OpenDocument Spreadsheet (.ods) parser using stdlib zipfile + XML."""
    ns_table = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
    ns_text = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
    ns_office = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"

    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        content_xml = zf.read("content.xml")

    root = ET.fromstring(content_xml)
    best_rows: List[List[str]] = []

    for table in root.iter(f"{{{ns_table}}}table"):
        rows: List[List[str]] = []
        for tr in table.findall(f"{{{ns_table}}}table-row"):
            row_repeat = int(tr.attrib.get(f"{{{ns_table}}}number-rows-repeated", "1"))
            row_vals: List[str] = []
            for cell in tr.findall(f"{{{ns_table}}}table-cell"):
                col_repeat = int(cell.attrib.get(f"{{{ns_table}}}number-columns-repeated", "1"))
                # Prefer office:value for numeric cells, else concatenated text:p
                val = cell.attrib.get(f"{{{ns_office}}}value")
                if val is None:
                    paras = ["".join(p.itertext()).strip() for p in cell.findall(f"{{{ns_text}}}p")]
                    val = " ".join(p for p in paras if p).strip()
                # Avoid blowing up trailing empty repeated columns
                if not val and col_repeat > 50:
                    continue
                row_vals.extend([str(val)] * min(col_repeat, 100))
            while row_vals and row_vals[-1] == "":
                row_vals.pop()
            if any(row_vals):
                for _ in range(min(row_repeat, 500)):
                    rows.append(list(row_vals))
        if len(rows) > len(best_rows):
            best_rows = rows
    return best_rows


def _build_alias_lookup(expected_schema: Dict[str, Any]) -> Dict[str, str]:
    lookup: Dict[str, str] = {}
    for col in expected_schema.get("required_columns", []) + expected_schema.get("optional_columns", []):
        lookup[normalise_header(col)] = col
    for canonical, aliases in expected_schema.get("column_aliases", {}).items():
        lookup[normalise_header(canonical)] = canonical
        for alias in aliases:
            lookup[normalise_header(alias)] = canonical
    return lookup


def _detect_header_row(
    matrix: List[List[str]], alias_lookup: Dict[str, str], max_scan: int = 12
) -> Tuple[int, Dict[int, str]]:
    """Find the header row (skipping FOI cover/title rows) maximising matched schema columns."""
    best_idx = 0
    best_map: Dict[int, str] = {}
    for idx, row in enumerate(matrix[:max_scan]):
        col_map: Dict[int, str] = {}
        for col_i, raw_h in enumerate(row):
            nh = normalise_header(raw_h)
            if nh in alias_lookup and alias_lookup[nh] not in col_map.values():
                col_map[col_i] = alias_lookup[nh]
        if len(col_map) > len(best_map):
            best_idx = idx
            best_map = col_map
    return best_idx, best_map


def _parse_numeric_or_suppressed(raw_val: str) -> Tuple[Optional[float], bool, Optional[str]]:
    """Return (numeric_value, is_suppressed, error_reason)."""
    cleaned = raw_val.strip()
    low = cleaned.lower()
    if low in SUPPRESSION_TOKENS or re.fullmatch(r"<\s*\d+", low):
        return None, True, None
    # Strip commas, currency signs, percent signs
    num_str = cleaned.replace(",", "").replace("£", "").replace("%", "").strip()
    try:
        val = float(num_str)
        if val < 0:
            return None, False, f"negative_count:{cleaned}"
        return (int(val) if val.is_integer() else val), False, None
    except ValueError:
        return None, False, f"non_numeric:{cleaned}"


def _quarantine_pdf(
    raw_bytes: bytes,
    filename: str,
    campaign_id: str,
    authority_slug: str,
    provenance_sha256: str,
) -> Dict[str, Any]:
    """Inspect a PDF disclosure and route to quarantine queue with exact LLM token/cost budget."""
    page_count = 0
    total_chars = 0
    scanned_pages = 0
    tables_detected = 0
    extraction_engine = "fallback_byte_scan"

    if pdfplumber is not None:
        try:
            with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
                extraction_engine = "pdfplumber"
                page_count = len(pdf.pages)
                for page in pdf.pages:
                    txt = page.extract_text() or ""
                    total_chars += len(txt)
                    if len(txt.strip()) < 40:
                        scanned_pages += 1
                    tbls = page.extract_tables() or []
                    tables_detected += len(tbls)
        except Exception as exc:
            extraction_engine = f"pdfplumber_error:{type(exc).__name__}"

    if page_count == 0:
        page_count = max(1, raw_bytes.count(b"/Type /Page") - raw_bytes.count(b"/Type /Pages"))
        scanned_pages = page_count

    is_scanned = scanned_pages > 0
    est_text_tokens = math.ceil(total_chars / 4) if total_chars > 0 else 0
    est_input_tokens = est_text_tokens + (scanned_pages * IMAGE_PAGE_TOKENS) + 450  # prompt overhead
    est_rows = max(10, page_count * 25)
    est_output_tokens = est_rows * 45

    est_usd = (
        (est_input_tokens / 1_000_000) * LLM_INPUT_USD_PER_1M
        + (est_output_tokens / 1_000_000) * LLM_OUTPUT_USD_PER_1M
    )
    est_gbp = round(est_usd * USD_TO_GBP, 6)

    return {
        "status": "quarantined_pdf_review",
        "campaign_id": campaign_id,
        "authority_slug": authority_slug,
        "source_filename": filename,
        "file_format": "pdf",
        "provenance_sha256": provenance_sha256,
        "bytes_size": len(raw_bytes),
        "processed_at_utc": utc_now_iso(),
        "quarantine_reason": (
            "Scanned/image PDF requiring OCR + LLM table extraction"
            if is_scanned
            else "Tabular/narrative PDF requiring verified LLM table extraction"
        ),
        "pdf_diagnostics": {
            "engine": extraction_engine,
            "page_count": page_count,
            "extracted_text_chars": total_chars,
            "scanned_image_pages": scanned_pages,
            "native_tables_detected": tables_detected,
            "is_scanned_ocr_needed": is_scanned,
        },
        "llm_extraction_budget": {
            "recommended_model_tier": "gemini-2.5-flash / gpt-4o-mini",
            "estimated_input_tokens": est_input_tokens,
            "estimated_output_tokens": est_output_tokens,
            "estimated_cost_usd": round(est_usd, 6),
            "estimated_cost_gbp": est_gbp,
            "within_micro_budget_cap": est_gbp <= 0.10,
        },
        "human_signoff_required": True,
        "human_signoff_status": "pending",
        "merge_eligible": False,
        "normalized_rows": [],
    }


def parse_disclosure(
    file_path: Path,
    campaign_id: str,
    authority_slug: str,
    reporting_period: str = "2025-07-01/2026-06-30",
    campaigns_path: Path = DEFAULT_CAMPAIGNS_PATH,
    source_url: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Deterministically parse clean CSV/XLSX/ODS disclosures into normalised observatory rows
    with SHA-256 provenance, or route PDFs / malformed files into structured quarantine.
    """
    campaigns_doc = load_campaigns(campaigns_path)
    camp = next((c for c in campaigns_doc["campaigns"] if c["id"] == campaign_id), None)
    if camp is None:
        raise ValueError(f"Unknown campaign_id: {campaign_id!r}")

    expected_schema = camp["expected_schema"]
    raw_bytes = file_path.read_bytes()
    digest = sha256_bytes(raw_bytes)
    ext = file_path.suffix.lower()

    if ext == ".pdf":
        res = _quarantine_pdf(raw_bytes, file_path.name, campaign_id, authority_slug, digest)
        res["source_url"] = source_url
        return res

    if ext in (".csv", ".tsv"):
        matrix = _read_csv_matrix(raw_bytes)
        fmt = ext.lstrip(".")
    elif ext == ".xlsx":
        matrix = _read_xlsx_matrix(raw_bytes)
        fmt = "xlsx"
    elif ext == ".ods":
        matrix = _read_ods_matrix(raw_bytes)
        fmt = "ods"
    else:
        return {
            "status": "quarantined_unsupported_format",
            "campaign_id": campaign_id,
            "authority_slug": authority_slug,
            "source_filename": file_path.name,
            "file_format": ext.lstrip(".") or "unknown",
            "provenance_sha256": digest,
            "processed_at_utc": utc_now_iso(),
            "human_signoff_required": True,
            "human_signoff_status": "pending",
            "merge_eligible": False,
            "normalized_rows": [],
        }

    if len(matrix) < 2:
        return {
            "status": "quarantined_empty_table",
            "campaign_id": campaign_id,
            "authority_slug": authority_slug,
            "source_filename": file_path.name,
            "file_format": fmt,
            "provenance_sha256": digest,
            "processed_at_utc": utc_now_iso(),
            "human_signoff_required": True,
            "human_signoff_status": "pending",
            "merge_eligible": False,
            "normalized_rows": [],
        }

    alias_lookup = _build_alias_lookup(expected_schema)
    header_idx, col_map = _detect_header_row(matrix, alias_lookup)
    mapped_cols = set(col_map.values())

    # authority_slug and reporting_period can be injected from metadata if omitted in raw table
    auto_injected = {"authority_slug", "reporting_period"}
    missing_required = [
        c for c in expected_schema["required_columns"]
        if c not in mapped_cols and c not in auto_injected
    ]

    if missing_required:
        return {
            "status": "quarantined_schema_mismatch",
            "campaign_id": campaign_id,
            "authority_slug": authority_slug,
            "source_filename": file_path.name,
            "file_format": fmt,
            "provenance_sha256": digest,
            "processed_at_utc": utc_now_iso(),
            "quarantine_reason": f"Missing required columns: {missing_required}",
            "detected_headers": matrix[header_idx],
            "mapped_columns": sorted(mapped_cols),
            "missing_required_columns": missing_required,
            "human_signoff_required": True,
            "human_signoff_status": "pending",
            "merge_eligible": False,
            "normalized_rows": [],
        }

    numeric_cols = {
        c for c in expected_schema["required_columns"] + expected_schema.get("optional_columns", [])
        if (
            any(tok in c for tok in (
                "count", "gbp", "pct", "shoplifting", "units", "cases",
                "submissions", "inspected", "breaches", "orders", "days",
                "referrals", "disrupted", "recovered", "stolen",
            ))
            or c.startswith("outcome_")
        )
        and c not in (
            "unit_type", "formal_value_threshold_policy", "imei_field_held",
            "tracking_flag_held", "tracker_field_held", "outcome_stage",
            "median_or_band_days", "post_barrier_cleared_latency_band",
        )
    }

    normalized_rows: List[Dict[str, Any]] = []
    suppressed_cells = 0
    validation_errors: List[str] = []

    for row_num, raw_row in enumerate(matrix[header_idx + 1 :], start=header_idx + 2):
        # Skip footer/total note lines that have only 1 non-empty cell
        non_empty = [c for c in raw_row if c.strip()]
        if len(non_empty) <= 1:
            continue

        rec: Dict[str, Any] = {
            "authority_slug": authority_slug,
            "reporting_period": reporting_period,
            "provenance_sha256": digest,
            "suppressed_flag": False,
        }
        for col_i, canonical in col_map.items():
            raw_val = raw_row[col_i] if col_i < len(raw_row) else ""
            if canonical in numeric_cols:
                val, is_supp, err = _parse_numeric_or_suppressed(raw_val)
                if err:
                    validation_errors.append(f"row {row_num} col {canonical}: {err}")
                if is_supp:
                    rec["suppressed_flag"] = True
                    suppressed_cells += 1
                rec[canonical] = val
            else:
                rec[canonical] = raw_val.strip()

        normalized_rows.append(rec)

    if validation_errors or not normalized_rows:
        return {
            "status": "quarantined_value_validation_error",
            "campaign_id": campaign_id,
            "authority_slug": authority_slug,
            "source_filename": file_path.name,
            "file_format": fmt,
            "provenance_sha256": digest,
            "processed_at_utc": utc_now_iso(),
            "validation_errors": validation_errors[:25],
            "human_signoff_required": True,
            "human_signoff_status": "pending",
            "merge_eligible": False,
            "normalized_rows": [],
        }

    return {
        "status": "parsed_clean",
        "campaign_id": campaign_id,
        "target_table": expected_schema["table_name"],
        "authority_slug": authority_slug,
        "source_filename": file_path.name,
        "source_url": source_url,
        "file_format": fmt,
        "provenance_sha256": digest,
        "processed_at_utc": utc_now_iso(),
        "header_row_index": header_idx,
        "mapped_columns": sorted(mapped_cols),
        "row_count": len(normalized_rows),
        "suppressed_cells_count": suppressed_cells,
        "human_signoff_required": True,
        "human_signoff_status": "ready_for_fast_track_review",
        "merge_eligible": True,
        "normalized_rows": normalized_rows,
    }


# ---------------------------------------------------------------------------
# 5. Built-in Self-Test Suite (CSV, XLSX, ODS, Malformed, PDF Quarantine, s.14)
# ---------------------------------------------------------------------------

def _make_minimal_pdf_bytes(text_line: str) -> bytes:
    """Create a minimal valid single-page PDF 1.4 in pure Python for self-testing."""
    stream = f"BT /F1 10 Tf 50 750 Td ({text_line}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(out)


def _make_minimal_ods_bytes(rows: List[List[str]]) -> bytes:
    """Create a valid minimal .ods spreadsheet using stdlib zipfile + OpenDocument XML."""
    row_xml_parts = []
    for row in rows:
        cells = []
        for val in row:
            esc = html.escape(str(val))
            cells.append(f'<table:table-cell office:value-type="string"><text:p>{esc}</text:p></table:table-cell>')
        row_xml_parts.append(f"<table:table-row>{''.join(cells)}</table:table-row>")
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.2">'
        "<office:body><office:spreadsheet>"
        f'<table:table table:name="Disclosure">{"".join(row_xml_parts)}</table:table>'
        "</office:spreadsheet></office:body></office:document-content>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        zf.writestr("content.xml", content.encode("utf-8"))
    return buf.getvalue()


def run_self_tests() -> Dict[str, Any]:
    """Run deterministic self-tests across CSV, XLSX, ODS, malformed CSV, PDF quarantine, s.14 locks & feeds."""
    results: Dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="ukcrimeobs_foi_test_") as tmp:
        tmp_dir = Path(tmp)

        # Test 1: Synthetic Dorset Police CAMP-01 CSV with preamble lines & <5 suppression
        csv_path = tmp_dir / "dorset_camp01_mock.csv"
        csv_path.write_text(
            "Dorset Police FOI Disclosure 2026-0412\n"
            "Year Ending 30 June 2026 - Anonymised Aggregate Totals\n"
            "Premises Type,Reporting Delay,Recorded,Outcome 1,Outcome 18,Pending\n"
            "Residential Home (28I-28L 29B),0-24 hours,612,58,340,42\n"
            "Residential Home (28I-28L 29B),1-7 days,195,10,145,28\n"
            "Unconnected Residential Building (28M-28P 29C),0-24 hours,210,<5,192,8\n"
            "Unconnected Residential Building (28M-28P 29C),>7 days,185,<5,176,<5\n",
            encoding="utf-8",
        )
        r_csv = parse_disclosure(csv_path, "CAMP-01", "dorset_police")
        assert r_csv["status"] == "parsed_clean", r_csv
        assert r_csv["row_count"] == 4
        assert r_csv["suppressed_cells_count"] == 3
        assert len(r_csv["provenance_sha256"]) == 64
        results["csv_camp01_clean"] = {
            "pass": True,
            "rows": r_csv["row_count"],
            "suppressed_cells": r_csv["suppressed_cells_count"],
            "sha256": r_csv["provenance_sha256"][:16],
        }

        # Test 2: Synthetic WMP CAMP-03 XLSX via openpyxl
        xlsx_path = tmp_dir / "wmp_camp03_mock.xlsx"
        assert openpyxl is not None
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "PhoneTheft"
        ws.append(["West Midlands Police - Property Flag Extract FY 25/26"])
        ws.append(["Offence Group", "Unit", "Mobile Phones Stolen", "Charge Summons Count", "No Suspect Count", "Recovered"])
        ws.append(["Theft from the person", "offences", 4820, 74, 4110, 62])
        ws.append(["Robbery of personal property", "offences", 1910, 185, 1340, 118])
        ws.append(["Burglary", "offences", 640, 42, 510, 29])
        wb.save(xlsx_path)
        wb.close()
        r_xlsx = parse_disclosure(xlsx_path, "CAMP-03", "wmp")
        assert r_xlsx["status"] == "parsed_clean", r_xlsx
        assert r_xlsx["row_count"] == 3
        results["xlsx_camp03_clean"] = {
            "pass": True,
            "rows": r_xlsx["row_count"],
            "sha256": r_xlsx["provenance_sha256"][:16],
        }

        # Test 3: Synthetic Police Scotland CAMP-01 ODS (zero-dependency parser)
        ods_path = tmp_dir / "police_scotland_camp01_mock.ods"
        ods_path.write_bytes(
            _make_minimal_ods_bytes([
                ["Building Type", "Delay Group", "Total Offences", "Detected", "Undetected"],
                ["Dwelling house", "0-24h", "3120", "490", "2410"],
                ["Non-dwelling outbuilding", ">7 days", "980", "24", "910"],
            ])
        )
        r_ods = parse_disclosure(ods_path, "CAMP-01", "police_scotland")
        assert r_ods["status"] == "parsed_clean", r_ods
        assert r_ods["row_count"] == 2
        results["ods_camp01_clean"] = {
            "pass": True,
            "rows": r_ods["row_count"],
            "sha256": r_ods["provenance_sha256"][:16],
        }

        # Test 4: Malformed schema CSV -> quarantined_schema_mismatch
        bad_csv = tmp_dir / "bad_schema.csv"
        bad_csv.write_text("Random Col A,Random Col B\nfoo,bar\n", encoding="utf-8")
        r_bad = parse_disclosure(bad_csv, "CAMP-01", "dorset_police")
        assert r_bad["status"] == "quarantined_schema_mismatch"
        assert r_bad["merge_eligible"] is False
        results["malformed_csv_quarantine"] = {"pass": True, "status": r_bad["status"]}

        # Test 5: Synthetic PDF -> quarantined_pdf_review + exact token/GBP budget + human sign-off
        pdf_path = tmp_dir / "home_office_camp05_mock.pdf"
        pdf_path.write_bytes(
            _make_minimal_pdf_bytes("Home Office FOI 88214 - Aggregate FNO Referral Cohort FY 2024/25 Table 1")
        )
        r_pdf = parse_disclosure(pdf_path, "CAMP-05", "home_office")
        assert r_pdf["status"] == "quarantined_pdf_review", r_pdf
        assert r_pdf["human_signoff_required"] is True
        assert r_pdf["merge_eligible"] is False
        assert r_pdf["llm_extraction_budget"]["estimated_input_tokens"] > 0
        results["pdf_camp05_quarantine"] = {
            "pass": True,
            "status": r_pdf["status"],
            "estimated_input_tokens": r_pdf["llm_extraction_budget"]["estimated_input_tokens"],
            "estimated_cost_gbp": r_pdf["llm_extraction_budget"]["estimated_cost_gbp"],
        }

        # Test 6: Section 14 Claim-Slot Coordinator (dedup lock + expiry + zero PII)
        store = ClaimSlotStore(ttl_hours=72)
        t0 = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
        ok1, _, slot1 = store.claim("CAMP-01", "dorset_police", "2026-2027", "anon-token-A", now=t0)
        ok2, msg2, _ = store.claim("CAMP-01", "dorset_police", "2026-2027", "anon-token-B", now=t0 + timedelta(hours=71))
        ok3, _, _ = store.claim("CAMP-01", "dorset_police", "2026-2027", "anon-token-B", now=t0 + timedelta(hours=73))
        assert ok1 is True and ok2 is False and ok3 is True
        assert "Reservation" in msg2
        assert slot1 is not None and len(slot1.claim_token_hash) == 64
        ok_conf, _ = store.confirm_submitted(
            "CAMP-01:dorset_police:2026-2027",
            "anon-token-B",
            "https://www.whatdotheyknow.com/request/burglary_reporting_delay_dorset",
        )
        ok4, _, _ = store.claim("CAMP-01", "dorset_police", "2026-2027", "anon-token-C", now=t0 + timedelta(days=30))
        assert ok_conf is True and ok4 is False
        results["section14_claim_lock"] = {"pass": True, "blocks_duplicate_after_submit": True}

        # Test 7: WDTK JSON parser + PII scrubbing verification
        mock_json = {
            "id": 999001,
            "url_title": "burglary_delay_dorset_2026",
            "title": "Burglary reporting delay & outcomes by premises type",
            "described_state": "successful",
            "updated_at": "2026-12-27T01:00:00Z",
            "public_body": {"url_name": "dorset_police", "name": "Dorset Police"},
            "tags": [["ukcrimeobs"], ["camp01"]],
            "incoming_messages": [
                {
                    "sent_at": "2026-12-26T14:22:00Z",
                    "foi_attachments": [
                        {"url": "https://www.whatdotheyknow.com/request/999001/response/1/attach/2/burglary_delay.csv"},
                        {"url": "https://www.whatdotheyknow.com/request/999001/response/1/attach/3/cover_letter.pdf"},
                    ],
                }
            ],
        }
        parsed_j = parse_json_feed(mock_json, "https://www.whatdotheyknow.com/request/burglary_delay_dorset_2026.json")
        assert parsed_j["entry_count"] == 1
        assert len(parsed_j["entries"][0]["attachment_urls"]) == 2
        scrubbed = sanitise_public_snippet("Dear Jane Doe, email jane@example.com or call 01202 555123.")
        assert "Jane Doe" not in scrubbed and "jane@example.com" not in scrubbed and "01202" not in scrubbed
        results["json_parser_and_pii_scrub"] = {"pass": True, "attachments_extracted": 2}

        # Test 8: v0.2.0 CAMP-07..10 variant routing, NCA exemption & offence_to_campaign_map
        camps_doc = load_campaigns()
        auths = load_authorities()
        camp07 = next(c for c in camps_doc["campaigns"] if c["id"] == "CAMP-07")
        camp10 = next(c for c in camps_doc["campaigns"] if c["id"] == "CAMP-10")
        v_cps, _ = select_statute_variant(camp07, auths["cps"])
        v_ew, _ = select_statute_variant(camp07, auths["west_yorkshire_police"])
        v_scot, _ = select_statute_variant(camp07, auths["police_scotland"])
        v_ho10, _ = select_statute_variant(camp10, auths["home_office"])
        assert v_cps == "FOIA_2000_CPS" and v_ew == "FOIA_2000_EW_POLICE" and v_scot == "FOISA_2002_SCOTLAND"
        assert v_ho10 == "FOIA_2000_HOME_OFFICE"
        assert "nca" not in camp10["target_authority_ids"]
        assert any(e["authority_id"] == "nca" for e in camp10["exempt_authorities_noted"])
        puk_cats = camps_doc["offence_to_campaign_map"]["police_uk_categories"]
        ho_offs = camps_doc["offence_to_campaign_map"]["home_office_offences"]
        assert len(puk_cats) >= 14 and "all-crime" in puk_cats
        assert recommend_campaign_for_offence("vehicle-crime", camps_doc)["primary_campaign_id"] == "CAMP-09"
        assert recommend_campaign_for_offence("Rape", camps_doc)["primary_campaign_id"] == "CAMP-07"
        assert recommend_campaign_for_offence("possession-of-weapons", camps_doc)["primary_campaign_id"] == "CAMP-08"
        assert recommend_campaign_for_offence("Trafficking of drugs", camps_doc)["primary_campaign_id"] == "CAMP-10"
        results["v020_variant_routing_and_offence_map"] = {
            "pass": True,
            "police_uk_categories_mapped": len(puk_cats),
            "home_office_offences_mapped": len(ho_offs),
        }

        # Test 9: Synthetic CAMP-07 RASSO & CAMP-09 Vehicle Recovery CSV parsing
        rasso_csv = tmp_dir / "wyp_camp07_mock.csv"
        rasso_csv.write_text(
            "Offence Group,Recorded,Outcome 1,Outcome 14 16,Outcome 15,Outcome 18,CPS Referrals,Median Days To Referral\n"
            "Rape,1840,72,980,460,110,195,214\n"
            "Other Sexual Offences,3120,245,1410,720,380,410,162\n",
            encoding="utf-8",
        )
        r_rasso = parse_disclosure(rasso_csv, "CAMP-07", "west_yorkshire_police")
        assert r_rasso["status"] == "parsed_clean", r_rasso
        assert r_rasso["row_count"] == 2 and r_rasso["normalized_rows"][0]["median_days_report_to_referral"] == 214
        veh_csv = tmp_dir / "wmp_camp09_mock.csv"
        veh_csv.write_text(
            "Stolen Vehicles,Vehicles Recovered,Outcome 1,Outcome 18,Chop Shops\n"
            "7420,2180,142,6110,19\n",
            encoding="utf-8",
        )
        r_veh = parse_disclosure(veh_csv, "CAMP-09", "wmp")
        assert r_veh["status"] == "parsed_clean", r_veh
        assert r_veh["normalized_rows"][0]["chop_shops_disrupted_count"] == 19
        results["v020_camp07_and_camp09_parse"] = {
            "pass": True,
            "camp07_rows": r_rasso["row_count"],
            "camp09_rows": r_veh["row_count"],
        }

    all_passed = all(v.get("pass") for v in results.values())
    return {"all_passed": all_passed, "tests_run": len(results), "results": results}


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="UK Crime Observatory WDTK FOI Flywheel Engine")
    sub = parser.add_subparsers(dest="command", required=True)

    p_gen = sub.add_parser("generate-links", help="Generate & validate all WDTK deep links")
    p_gen.add_argument("--authorities", type=Path, default=DEFAULT_AUTHORITIES_PATH)
    p_gen.add_argument("--campaigns", type=Path, default=DEFAULT_CAMPAIGNS_PATH)
    p_gen.add_argument("--out", type=Path, default=DEFAULT_LINKS_OUT_PATH)

    p_smoke = sub.add_parser("smoke-test", help="Run live read-only WDTK Atom/JSON smoke test")
    p_smoke.add_argument("--out", type=Path, default=DEFAULT_SMOKE_OUT_PATH)

    p_poll = sub.add_parser("poll", help="Poll a single public WDTK Atom/JSON feed URL")
    p_poll.add_argument("--url", required=True)

    p_parse = sub.add_parser("parse", help="Parse a CSV/XLSX/ODS disclosure or quarantine a PDF")
    p_parse.add_argument("--file", type=Path, required=True)
    p_parse.add_argument("--campaign", required=True)
    p_parse.add_argument("--authority", required=True)
    p_parse.add_argument("--period", default="2025-07-01/2026-06-30")

    sub.add_parser("self-test", help="Run built-in deterministic parser, quarantine & s.14 tests")

    args = parser.parse_args(argv)

    if args.command == "generate-links":
        res = generate_campaign_links(args.authorities, args.campaigns, args.out)
        print(json.dumps(res["summary"], indent=2))
        return 0
    if args.command == "smoke-test":
        res = run_live_smoke_test(args.out)
        print(json.dumps(res["summary"], indent=2))
        return 0
    if args.command == "poll":
        res = poll_wdtk(args.url)
        print(json.dumps(res, indent=2))
        return 0
    if args.command == "parse":
        res = parse_disclosure(args.file, args.campaign, args.authority, args.period)
        print(json.dumps(res, indent=2))
        return 0
    if args.command == "self-test":
        res = run_self_tests()
        print(json.dumps(res, indent=2))
        return 0 if res["all_passed"] else 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
