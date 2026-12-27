# Offline custody-interval evaluation protocol (authorised environments only)

> **STRICT LEGAL & DATA-PROTECTION BOUNDARY (DPA 2018 / UK GDPR Article 10):**
> Individual custody dates, remand histories, release dates, offender identifiers and operational case files constitute criminal-offence data under **UK GDPR Article 10** and **Data Protection Act 2018 Part 3 (Law Enforcement Processing)**.
> **NEVER** upload custody timelines, offender names, PNC references, home addresses, case narratives or small-cell incident extracts to the public Observatory website, GitHub, Cloudflare, or any unsanctioned cloud tool.

This document is a **strictly offline template protocol** for authorised police analysts and Home Office / HMPPS researchers evaluating whether local recorded crime volumes changed around the independently documented start or end of **continuous custody** within a secure analytical environment. It implements the methodological guardrails in [Local pattern review](PATTERN_REVIEW.md#before-opening-the-results) and connects directly to the offline CLI tools bundled in the Observatory Analyst Kit.

---

## 1. Why public sentencing dates cannot be used directly

1. **Remand vs sentence date:** A Crown Court or Magistrates' Court sentencing date frequently occurs months after an individual entered continuous remand custody. Using the sentencing date as month zero misplaces the onset of incapacitation and contaminates the "pre-event" baseline with custody months.
2. **Regression to the mean (selection on spikes):** Never select a study footprint or start date *because* crime spiked immediately before arrest. A spontaneous reversion towards ordinary local levels mimics a post-custody reduction even when incapacitation had zero effect.
3. **Coincident policing & reporting shifts:** Arrests commonly coincide with proactive operations, intensified patrols, media appeals, victim-hardening advice, or arrests of co-offenders. An aggregate decline after a custody date **cannot establish who committed earlier offences** and must never be used as investigative or evidential proof of guilt.
4. **Spatial displacement & replacement:** Offending may shift to neighbouring beats or be replaced by other actors; conversely, a true incapacitation reduction may spill over across beat boundaries.

---

## 2. Pre-specified offline analysis plan (freeze before inspecting post-event counts)

Record and timestamp the following protocol **inside the secure environment** before extracting post-custody counts:

| Field | Pre-specified requirement |
| --- | --- |
| **Authorised purpose & lawful basis** | Document DPA 2018 Part 3 / research governance sign-off and data-retention period. |
| **Event date definition** | Verified start of **continuous custody** (earliest remand entry without subsequent bail release) or verified **release date**, sourced from official custody / HMPPS records — never estimated from crime spikes. |
| **Primary offence category** | Pre-specified single offence group matching the hypothesis (e.g. residential burglary, theft of motor vehicle). |
| **Negative-control offence** | At least one unrelated local offence category expected to respond to the same recording / patrol / seasonal shifts but **not** plausibly linked to the custody event (e.g. shoplifting or criminal damage when studying residential burglary). |
| **Study footprint** | Pre-defined beat, ward or 1-mile polygon fixed from prior geography — never drawn tightly around observed crime points post hoc. |
| **Excluded spillover buffer** | Contiguous beats/wards immediately adjacent to the study footprint (excluded from the donor pool and checked separately for spatial displacement or diffusion of benefits). |
| **Donor / comparison pool** | At least **3–10 geographically disjoint comparison footprints** inside the same force (same recording system, similar land use, baseline volume and seasonality), selected **strictly on pre-event characteristics** before viewing post-event outcomes. |
| **Pre- and post-event horizons** | Ideally **24+ complete months** (at least 12–18 pre-event months and 6 post-event months), omitting event month `0` to avoid partial-month distortion. |
| **Falsification & stop rules** | Define up front what results would **weaken** or **refute** an incapacitation effect (e.g. matched decline in the negative-control offence, significant pre-trend divergence, in-time placebo jump, or reversal across comparison areas). |

---

## 3. Step-by-step offline workflow (zero network calls)

Extract **aggregate monthly counts only** (`month,inner_reports,outer_reports,event_month`) inside the secure environment — zero incident IDs, zero coordinates, zero offender attributes. Keep every CSV outside synced folders and outside any code repository.

### Step A — Check data completeness & recording breaks
Confirm every included month has complete RMS recording with no system migrations, bulk historic-crime uploads or boundary changes across the study and donor footprints. Leave any incomplete month **blank** (never fabricate `0`).

### Step B — Run matched seasonal & synthetic-control contrast offline
Using the Observatory Analyst Kit offline CLI ([`stats/compare_areas.cjs`](../stats/compare_areas.cjs), documented in [Compare areas](COMPARE_AREAS.md)):

```sh
# 1. Mantel-Haenszel seasonal, pre-trend and immediate contrasts across every preselected donor
node stats/compare_areas.cjs --month YYYY-MM --checked-areas \
  local_study.csv local_donor_1.csv local_donor_2.csv local_donor_3.csv

# 2. Repeat identically on the pre-specified negative-control offence
node stats/compare_areas.cjs --month YYYY-MM --checked-areas \
  local_study_negctrl.csv local_donor_1_negctrl.csv local_donor_2_negctrl.csv local_donor_3_negctrl.csv
```

When `--synthetic-control` is available with 3+ disjoint donors, also inspect:
- **Pre-intervention RMSPE & pre-fit quality** (do not interpret post-event gaps when pre-fit is poor).
- **In-space placebo rank $p$-value** across all well-fitting donors (`maxPreRmspeMultiple = 5`).
- **In-time placebo check** (backdating the custody month by 6–12 months inside the pre-period to verify no spurious jump).
- **Leave-one-donor-out (LODO) sensitivity envelope** to confirm the estimated gap does not depend on a single control area.

### Step C — Check spillover & alternative explanations
Run the exact same command replacing `local_study.csv` with the pre-specified **contiguous spillover ring** against the same non-contiguous donors:
- **Consistent with localised reduction without displacement:** Study falls relative to donors; spillover ring is flat or also declines; negative-control offence is flat; pre-trend is flat.
- **Consistent with displacement:** Study falls while contiguous spillover ring rises by a comparable magnitude.
- **Consistent with force-wide / recording artefact:** Negative-control offence moves in the same direction, or pre-event trend already diverged.

### Step D — Log every null and conflicting result
Record all runs — including null results, increases, reversals across controls and failed pre-trend checks — in an internal analytical log to prevent selective reporting. Never extrapolate an aggregate area-month change into an attribution of individual offences.

---

## 4. Disclosure control before sharing internal summaries

Before circulating any aggregate summary even internally across units:
- Suppress or round small cell counts in line with force Statistical Disclosure Control policy (typically counts `< 5` or `< 10` in small beats).
- Omit exact custody dates, custody numbers, home addresses and identifiable street names from summary tables; report relative event-time (`t = -12 ... +6`) and aggregate ratios/envelopes only.
- Keep raw extracts, donor keys and analysis notes strictly inside the authorised system.
