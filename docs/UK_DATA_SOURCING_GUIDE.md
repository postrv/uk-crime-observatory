# UK Crime & Justice Open-Data Sourcing Guide

**Operational Manual for Solo-Engineered, Zero-Acquisition-Cost Multi-Nation Evidence**  
**Platform:** UK Crime & Justice Open Observatory (`<£100/mo` infrastructure; **£0/mo** data acquisition)  
**Verified Snapshot:** 27 December 2026 · **Jurisdictions:** England & Wales · Scotland · Northern Ireland · UK-wide

---

## 1. Philosophy: Fast, Auditable, £0 Data Acquisition

A solo engineer running a national UK crime and justice observatory does **not** need commercial data brokers, scraped police websites, or expensive ETL warehouses. Every core statistical series across policing, criminal courts, prisons, prosecutions, asset recovery, immigration returns, and corporate registers is published directly by UK public authorities at **£0** under the **Open Government Licence v3.0 (OGL v3.0)** — provided you respect each source's cadence, schema contract, rate limit, and statistical unit.

**Core engineering rules:**
1. **Pin official releases by SHA-256 and vintage date.** Never overwrite historical spreadsheets silently; Home Office, ONS, PSNI, and Scottish Government releases revise prior cohorts as pending investigations close.
2. **Give every source its own clock.** Display four timestamps separately wherever applicable: *(a)* offence/period dates, *(b)* official publication date, *(c)* pipeline ingestion timestamp, and *(d)* data vintage/release label.
3. **Separate failure states explicitly.** Distinguish `missing` (force omitted an upload), `backfilled_late` (missing at initial release, filled months later), `blocked` (HTTP 403 WAF / 401 auth required), `empty` (valid zero), `stale`, `schema_changed`, and `withdrawn`.
4. **Never bypass WAFs, bot challenges, or CAPTCHAs.** If an endpoint returns HTTP `403` to automated clients (e.g., Single Online Home police sites, unauthenticated eBay endpoints, or WhatDoTheyKnow scraping), record the HTTP status honestly and switch to a sanctioned access route (official bulk files, permitted RSS feeds, OAuth APIs, or browser launch URLs).
5. **Enforce strict comparability tags (`exact`, `partial`, `incompatible`).** Any downstream chart, API response, or brief must reject arithmetic operations across `incompatible` series.

---

## 2. The Four-Nation Architecture & Multi-Module Source Map

The machine-readable registry in [`sources_catalog.json`](../data/sources_catalog.json) catalogues **42 sources** across seven modules (`£0/mo` acquisition cost). Fourteen were added in v0.10.0 from facts already recorded in the repository's manifests. Where no HTTP status, cadence or lag was recorded, the field is `null`.

| Jurisdiction | Primary Crime & Outcomes Sources | Comparability vs E&W | Cadence & Typical Lag |
| :--- | :--- | :--- | :--- |
| **England & Wales (43 territorial forces + BTP)** | Home Office PRC & Outcomes Open Data Tables (pinned XLSX); ONS CSEW + Appendix & PFA Tables; Home Office MSF July 2026 Annexes; ONS Crime Severity Score; Greater Manchester Police neighbourhood crime | `exact` (within E&W HO/ONS PRC) · `partial` (CSEW vs PRC) | Quarterly (~114 days lag) |
| **England, Wales & NI (Street-Level)** | Police.uk REST API (`/crimes-street-dates`, `/forces`, `/crime-last-updated`) + `/changelog/` + Bulk CSVs | `partial` (anonymised map points; excludes Scotland; includes PSNI) | Monthly (~57 days lag; Oct 2026 latest on 27 Dec 2026) |
| **Scotland (Police Scotland / 32 LAs)** | Scottish Government Recorded Crime (Rolling Quarterly + Annual June Clear-Up Rates + open data); Police Scotland ward management data | **`incompatible`** (SCRS counting rules; crimes vs offences; period-flow clear-up rates) | Quarterly (~55d lag) / Annual clear-ups (June) |
| **Northern Ireland (PSNI)** | PSNI Monthly Recorded Crime Tables & Annual Outcomes Bulletin (`psni.police.uk`) | `partial` (HOCR framework, separate NI law & PPS; **anti-double-count warning with Police.uk**) | Monthly (~17d lag — fastest in UK!) / Annual outcomes (Nov) |
| **England & Wales Justice / Custody** | MoJ CJS Quarterly; MoJ CJS Delivery Dashboard; CPS Quarterly Data Summaries; HMPPS Weekly Prison Estate ODS (`11 KB`); MoJ Crown Court and offender management statistics | **`incompatible`** across police→court units (`exact` for HMPPS custody stock) | Weekly (HMPPS, ~6d lag) / Quarterly (MoJ & CPS) |
| **UK-wide / E&W+NI Economic & Immigration** | Home Office POCA Asset Recovery (E&W+NI); NCA Operation Machinize & NSA 2026; Companies House `BasicCompanyData` Bulk ZIP (`469 MB`) + REST API; Home Office Immigration Returns (`Ret_D03`) | `exact` (POCA cash vs denial kept separate; CH register) · **`incompatible`** (FNO returns; NCA raids) | Monthly (CH bulk) / Quarterly (HO Returns) / Annual (POCA, NSA) |
| **Geography** | ONS police force boundaries and built-up areas; OS Open Names via Postcodes.io; GeoNames for Northern Ireland | `exact` (boundaries) · `partial` (approximate places) | Fixed editions or unrecorded |

---

## 3. How to Avoid the 7 Classic UK Crime-Data Traps

Every trap below has repeatedly misled journalists, campaigners, and commercial crime dashboards in the UK. Our pipelines (`check_police_uk_gaps.py`, `ingest_uk_macro.py`, and `national_observatory_model.py`) build automated guards against all seven.

### Trap 1: Case-Mix Distortion & Denominator Confusion (The Dorset Burglary Reversal)
- **The mistake:** Ranking police forces on raw "All Burglary" undetected rates (Outcome 18) or mixing up the three distinct denominators in the Home Office release.
- **Live 2026 proof (YE June 2026, Home Office 22 Oct 2026 release):**
  - Dorset Police's raw All Burglary Outcome 18 rate is **74.4%** (`1,736 / 2,333` recorded offences), above the 43-force pooled average (**71.74%**, `159,246 / 221,968`).
  - However, **25.6%** of Dorset's recorded burglaries are in *unconnected residential buildings* (sheds, garages, outbuildings — where nationwide Outcome 18 averages **86.64%**) compared to **17.4%** across the 42-force reference pool.
  - Direct standardisation to the same national burglary mix drops Dorset from **74.4% to 71.3%** — *below* the 42-force pooled rate of **71.9%**. The headline flips sign! Only when you disaggregate by exact offence code and quarter does a genuine, persistent outlier emerge in unconnected residential buildings (**92.3%** vs **86.7%** other-41 expected and **85.0%** MSF 7-peer expected).
  - **Three distinct denominators** yield three different answers for the same force and year (Dorset All Burglary YE June 2026):
    1. *All offences recorded in year (Col L, incl. Outcome 0 pending):* `1,736 / 2,333 = 74.4%` no-suspect; `123 / 2,333 = 5.3%` charge.
    2. *Assigned outcomes only (Col L minus Outcome 0):* `1,736 / 2,170 = 80.0%` no-suspect; `123 / 2,170 = 5.7%` charge (biases toward fast-closing outcomes).
    3. *Investigations closed during the year (Col M, incl. prior years' offences):* `1,830 / 2,438 = 75.1%` no-suspect; `199 / 2,438 = 8.2%` charge.
- **Engineering fix:** Always preserve exact Home Office offence codes, run direct/indirect standardisation alongside raw rates, and carry `(period, geography, denominator_basis, release_date)` on every API payload and chart subtitle.

### Trap 2: Impossible Source Cells (Humberside Negative Pending) & Immature Cohorts
- **The mistake:** Blindly summing or computing percentages across Home Office open data workbooks without checking for negative source cells or high pending shares (Outcome 0).
- **Live 2026 proof:**
  - In the 22 October 2026 Home Office release, **Humberside Police** contains **negative counts** for Outcome 0 (pending) on residential home burglary code `28K` in **all 5 quarters** (`2025-06` through `2026-06`), plus a comparability flag in the `2024/25` workbook.
  - **Avon and Somerset** has **37.2%** of its YE June 2026 shoplifting cohort still pending (Outcome 0), suppressing naive recorded-cohort charge and no-suspect rates until investigations close.
- **Engineering fix:** Assert non-negativity on ingestion; **quarantine** flagged cells from statistical comparisons while retaining signed raw source values transparently (`qa = "Negative source cells, comparison withheld"`). For immature cohorts, always publish logical **worst-case pending bounds** (`[min_gap_pp, max_gap_pp]`) alongside point estimates.

### Trap 3: Police.uk Silent Upload Dropouts, Late Backfills & the Permanent June 2019 Court-Outcomes Blackout
- **The mistake:** Treating Police.uk monthly downloads as a complete national time series, mistaking a force's missed IT upload for a sudden "crime drop", or attempting to calculate court conviction rates from Police.uk outcomes.
- **Live 2026 proof ([`police_uk_health.json`](../data/police_uk_health.json), checked live 27 Dec 2026, latest month `2026-10`, reporting lag 57 days):**
  - **77 provider-months** across the latest 24 months (`2024-11`..`2026-10`, 45 Police.uk providers = 44 `/api/forces` + `btp`) were missing street-crime uploads at initial publication (`57` across the 44 `/api/forces` forces):
    - **48 remain unresolved (`still_missing`)**: **Greater Manchester Police (`24/24` months — chronic total blackout since July 2019)**, **British Transport Police (`20/24` months — missing Mar 2025–Oct 2026, plus omitted from `/api/forces` and missing ASB since Apr 2016)**, **Cumbria (`2`: Aug 2025, Sep 2026)**, **Nottinghamshire (`1`: Oct 2026)**, and **Sussex (`1`: Jan 2026)**.
    - **29 were backfilled late**: **Gloucestershire (`8` consecutive months Feb–Sep 2026 backfilled in Oct 2026)**, **Gwent (`8` months Sep 2025–Apr 2026 backfilled in May 2026)**, **Cumbria (`4`)**, **PSNI (`3`)**, **City of London (`2`)**, and **Humberside, Lincolnshire, North Yorkshire, Northumbria (`1` each)**.
  - **Stop & Search:** **131 / 1,032** E&W force-months are missing across the 24-month window (**15 / 43** E&W forces missing in October 2026 alone, including Metropolitan Police, West Midlands, Hampshire, GMP, and Gwent).
  - **Active Quality Known Issues:** Devon & Cornwall outcomes are officially flagged *unreliable* since its November 2022 RMS transition; Avon & Somerset is missing lat/lon on ~2,000 crimes/month since October 2015.
  - **Permanent Court-Outcomes Blackout:** Police.uk has displayed *"Court outcomes from June 2019 onwards are currently unavailable"* for **89 consecutive months** (`2019-06` to `2026-10`).
- **Engineering fix:** Run [`check_police_uk_gaps.py`](../pipeline/check_police_uk_gaps.py) (only **4 polite GET requests** — zero HTTP 429 rate-limit hits!) before any Police.uk chart or map update. Suppress national rollups whenever any force-month is missing, and use **Home Office quarterly Open Data Tables** for GMP/BTP/force-level statistical modelling.

### Trap 4: Dividing MoJ Convictions or CPS Prosecutions by Home Office Recorded Offences
- **The mistake:** Computing a fake "offence-to-conviction rate" by dividing MoJ annual convictions (`1.20m` offenders sentenced / `234,900` indictable convictions in YE June 2026) or CPS convictions (`97,170` in Q1 2026–27) by Home Office recorded offences.
- **Why it is statistically invalid (`incompatible`):**
  1. **Different statistical units:** Home Office counts *individual recorded offences*; MoJ and CPS count *defendants/offenders* on a *principal offence* basis (one defendant charged with 12 burglaries counts as 1 principal-offence defendant in MoJ, and convictions on lesser alternative charges change the offence label).
  2. **Multi-year court lags:** Crown Court caseloads stood at **92,571** live cases in Q1 2026–27 (`217,960` total CPS live caseload); convictions finalised in YE June 2026 frequently originate from offences recorded in 2023–2025.
  3. **Scope mismatch:** CPS's **81.2%** conviction rate covers *completed CPS prosecutions only* (excluding police-charged summary offences and uncharged recorded crimes); MoJ's **1.20m** sentenced total is **77% fines**, of which **78%** are summary motoring offences.
- **Engineering fix:** Display investigation outcomes (Home Office), pre-charge/prosecution outcomes (CPS), court disposals (MoJ), and custody capacity (HMPPS: **86,160** prisoners vs **89,086** usable operational capacity = **2,926** headroom / **96.72%** occupancy on 21 Dec 2026) in **strictly separate panels** with explicit units. True offence-to-conviction linkage requires an accredited linked offence cohort (e.g., ADR UK / MoJ Data First + police linkage agreement).

### Trap 5: Conflating Home Office FNO Returns with Legally Eligible Deportations
- **The mistake:** Taking the **5,995** Foreign National Offender (FNO) returns in YE September 2026 (Home Office Immigration System Statistics, published 26 Nov 2026) and dividing by the foreign-national prison population to claim a "deportation success rate", or equating FNO returns with demographic offending rates.
- **Why it fails legal and statistical scrutiny:**
  1. **Deportations are a subset:** The `5,995` FNO returns combine *enforced returns*, *voluntary returns* (including Early Removal Scheme & Facilitated Return Scheme), and *port returns* — not solely statutory deportation orders.
  2. **Missing legally eligible cohort denominator:** Point-in-time prison stock and annual return flows are completely different cohorts. Statutory custody thresholds, human-rights/asylum exceptions (Immigration Act 1971 & UK Borders Act 2007), pending appeals, and receiving-country documentation barriers govern legal removability.
  3. **Bilateral policy confounders:** Returns volumes reflect operational agreements (e.g., UK–Albania Joint Communiqué, ERS/SDS40 rules) rather than underlying offending prevalence.
- **Engineering fix:** Keep the Immigration Enforcement module strictly **aggregate and institution-focused** (tracking administrative referral-to-departure timeliness and barriers via FOI cohort requests); never generate person lists or infer criminality from nationality.

### Trap 6: Conflating NCA Targeted Enforcement Yields & POCA Freezes with Sector Prevalence or Cash Collected
- **The mistake:** *(a)* Treating NCA **Operation Machinize** raid yields (`3,029` premises visited/raided in October 2026; `£3.7m` AFOs; `£6.8m` commodity seizures; `>6,000` premises & `>1,300` arrests over 18 months) as proof of what percentage of UK barbershops, vape shops, or nail bars launder money; *(b)* adding POCA **assets denied/frozen** (`£1,053.4m` in FYE March 2026) to **assets recovered** (`£345.3m`) to invent a `£1.40bn` headline; or *(c)* treating Companies House SIC-code churn as proof of criminality.
- **Why each fails:**
  1. **Selection bias:** Machinize visits are *intelligence-led targeted inspections*, not random samples. Conditional enforcement yield (`P(breach | inspected)`) cannot estimate sector-wide prevalence (`P(breach)`).
  2. **Pipeline double-counting:** Under POCA 2002 (FYE March 2026, E&W+NI, updated 15 Sep 2026), **Proceeds Denied** (`£677.0m` restraint orders + `£376.4m` seized/frozen under forfeiture = `£1,053.4m`) and **Confiscation Impositions** (`£367.3m` court orders) are upstream stages — NOT additive with **Proceeds Recovered** (`£150.9m` confiscation receipts + `£155.9m` forfeiture receipts + `£38.5m` civil recovery = `£345.3m` actual cash collected, from which `£26.1m` went to victim compensation).
  3. **Companies House limitations:** The free monthly `BasicCompanyData` snapshot (`BasicCompanyDataAsOneFile-2026-12-26.zip`, `469 MB`) is awesome for zero-cost macro SIC-code formation/dissolution benchmarks, **but** excludes sole traders and partnerships (a huge share of cash-intensive high-street shops), relies on unverified self-declared SIC codes, and lists accountants/virtual offices as registered addresses.
- **Engineering fix:** Never add POCA freezes + recoveries; label NCA Machinize strictly as `intelligence_targeted_enforcement_yield`; aggregate Companies House CSVs via streaming DuckDB at local-authority × SIC level only (zero officer PII) with explicit sole-trader and non-attribution caveats.

### Trap 7: Mixing England & Wales, Scotland, and Northern Ireland Counting Rules (and Double-Counting PSNI)
- **The mistake:** Summing England & Wales burglary (`221,968` across 43 territorial forces, YE June 2026), Scotland housebreaking (`7,533` YE Sept 2026; `6,968` FY 2025–26), and Northern Ireland burglary (`2,690` 12m to Nov 2026) into a single "UK total", comparing Scotland's **56.7%** clear-up rate against E&W's **6.18%** burglary / **24.39%** shoplifting charge rate, or summing Police.uk totals with PSNI official bulletins.
- **Why it breaks:**
  1. **Scotland (`incompatible`):** The Scottish Crime Recording Standard (SCRS) separates *crimes* (`333,115` YE Sept 2026) from *offences* (`190,849`), defines *housebreaking* separately from E&W *burglary* (recording *theft by opening lockfast places* separately at `1,214`), and computes **clear-up rates** as a period-flow ratio (`cleared up in year / recorded in year`) that can exceed 100% (e.g., **101.8%** for murder/culpable homicide in 2025–26) and includes broader Procurator Fiscal reports and police disposals than E&W Outcome 1.
  2. **Northern Ireland (`partial` + anti-double-count):** PSNI follows Home Office Counting Rules (`95,513` recorded crimes in 12m to 30 Nov 2026; `20.6%` overall charge/summons and `15.0%` burglary charge/summons in FY 2025–26), making it closer to E&W than Scotland, **but** operates under separate Northern Ireland criminal law and the Public Prosecution Service (PPS). Crucially, **PSNI also publishes to Police.uk (`northern-ireland`)** — summing Police.uk + PSNI double-counts Northern Ireland!
- **Engineering fix:** Partition every dataset and UI panel by explicit `jurisdiction` (`england_wales`, `scotland`, `northern_ireland`, `uk_wide`) with visible comparability badges and programmatic rejection of cross-jurisdiction pooling.

---

## 4. Zero-Cost Ingestion Patterns for Solo Engineers

| Source Class | Anti-Pattern (Slow / Breaks / Costly) | Recommended `<£100/mo` Solo Pattern |
| :--- | :--- | :--- |
| **Home Office Outcomes & MSF** | Scraping HTML tables or unpinned "latest" links | Pin `assets.publishing.service.gov.uk` XLSX/ODS URLs by SHA-256 in GitHub Actions; export slim Parquet/JSON to R2 (`£0`). |
| **Police.uk Gaps** | Looping `/api/crimes-no-location` across 44 forces × 24 months (triggers HTTP `429`) | **4 polite GET calls** (`/crime-last-updated`, `/forces`, `/crimes-street-dates`, `/changelog/`) in `check_police_uk_gaps.py` (~2 seconds, `£0`). |
| **HMPPS Prison Capacity** | Manual PDF transcription | Parse weekly `11 KB` `.ods` directly from GOV.UK via Python stdlib `zipfile` + `xml.etree.ElementTree` (`£0`). |
| **PSNI Crime & Outcomes** | Scraping Police.uk for NI | Download monthly `.xlsx` (`545 KB`, 17-day lag!) and annual outcomes `.xlsx` (`227 KB`) directly from `psni.police.uk` (`£0`). |
| **Companies House Register** | Scanning millions of companies via REST API (capped at `600 req / 5 min` → weeks of `HTTP 429`) | Stream monthly `BasicCompanyDataAsOneFile-*.zip` (`469 MB`, zero rate limits, `£0`) through DuckDB on GitHub Actions to emit aggregate SIC × postcode-district counts; reserve free REST API strictly for occasional spot lookups. |
| **FOI Campaigns (WDTK)** | Automated scraping of `whatdotheyknow.com` (`HTTP 403` WAF) | Generate pre-filled citizen browser launch URLs (`<3,500` chars) with D1 anonymous slot locking to prevent Section 14 duplicate refusals. |

---

## 5. Licensing, OGL v3.0, Police RSS & Marketplace API Rules

### 5.1 Open Government Licence v3.0 (OGL v3.0)
Home Office, ONS, MoJ, HMPPS, CPS, Scottish Government, PSNI, NCA statistical/public releases, Police.uk, and Companies House bulk data are published under **OGL v3.0** (`https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/`).
- **Required attribution:** *"Contains public sector information licensed under the Open Government Licence v3.0."*
- **Required disclaimer:** Clearly state that source organisations do not endorse derived observatory calculations, models, or commentary.
- **Prohibitions:** OGL v3.0 does **not** cover personal data, third-party copyright (e.g., third-party CCTV/photographs inside appeals), or official logos/crests.

### 5.2 Police Press/Appeals RSS Feeds — Live Access & Terms Reality Check
Live HTTP verification on 27 December 2026 confirmed a sharp split across UK police digital platforms:
- **Open XML RSS (Verified `HTTP 200`):** Metropolitan Police Service via Mynewsdesk (`https://news.met.police.uk/rss/source/60923/news` and `/pressreleases`, `application/xml`). The observatory does not poll this feed. The [appeal source registry](../site/data/appeal-sources.json) treats the Metropolitan Police as manual only because the newsroom is intended for press and media.
- **Open HTML Newsrooms (Verified `HTTP 200`, no standard RSS):** Police Scotland (`scotland.police.uk/what-s-happening/news/`), PSNI (`psni.police.uk/latest-news`), and NPCC (`news.npcc.police.uk`).
- **Single Online Home (SOH) Forces (`HTTP 403` WAF on automated clients + variable Terms):** West Yorkshire (`westyorkshire.police.uk/rss-feeds`), Dorset (`dorset.police.uk/hyg/terms-conditions/`), Cumbria, GMP, and City of London return `HTTP 403 Forbidden` to automated Python HTTP clients. Furthermore, **Dorset Police's Terms & Conditions restrict content reuse** (not blanket OGL v3.0).
- **Feeds in use:** The Worker checks three advertised feeds about every six hours: West Yorkshire's appeal RSS, Cumbria's news RSS and the Civil Nuclear Constabulary's GOV.UK Atom feed. It queues link hashes for private review. Every published entry needs human approval. See the [intake policy](INTAKE7.md).
- **Rule:** Never bypass WAF `403` controls or republish force appeal images without permission. Link out to official pages and obtain written feed consent during any force pilot.

### 5.3 Stolen Property Registers & Marketplace APIs (UK GDPR Art. 10 Boundary)
- **eBay Buy Browse API (`developer.ebay.com` / `api.ebay.com/buy/browse/v1/`):** Free developer programme with OAuth 2.0 application tokens (unauthenticated automated probes return `HTTP 403`; production Buy API search requires approval). Restricted strictly to **partner-operated object recovery queues** — never run public accusations or automated seller targeting. Never infer an empty market when an API returns `403`, `429`, or outages.
- **BikeRegister BikeChecker (`bikeregister.com/bike-checker`) & Immobilise / CheckMEND (`immobilise.com`, `checkmend.com/uk/`):** Public web lookup tools (`HTTP 200`) backed by the police National Mobile Property Register (NMPR). **No open public bulk scraping API exists.** Programmatic bulk lookup is restricted to accredited police/insurance/trade partners. The public observatory links victims and buyers directly to these official checkers rather than scraping.
- **Public vs. Restricted Plane Rule:** Keep the public `<£100/mo` observatory strictly limited to **aggregate official statistics, data-health diagnostics, public register benchmarks, and zero-PII FOI coordination**. Any identifiable allegation, suspect photo, or marketplace matching queue engages **UK GDPR Article 10 / DPA 2018 Schedule 1** criminal offence data rules and must live exclusively in a partner-hosted, DPIA-approved restricted environment.

---

## 6. Reproducing Verification Locally

Run these commands from the repository root with the dependencies in `requirements.txt` installed.

```bash
# 1. Refresh live Police.uk 44-force (+BTP) x 24-month gap matrix (4 spaced GET calls)
python pipeline/check_police_uk_gaps.py

# 2. Refresh multi-nation macro benchmarks (HMPPS live ODS, PSNI live XLSX, CH bulk, E&W outcomes)
python pipeline/ingest_uk_macro.py
```

The scripts write `build/police_uk_health.json` and `build/uk_macro_context.json`. The reviewed snapshots stay unchanged until a maintainer replaces them:

- [`data/police_uk_health.json`](../data/police_uk_health.json)
- [`data/uk_macro_context.json`](../data/uk_macro_context.json)
- [`data/sources_catalog.json`](../data/sources_catalog.json), which is maintained by hand
