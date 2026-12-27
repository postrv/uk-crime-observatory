# How to ask for missing information

The request builder supplies **ten national draft campaigns (`CAMP-01`–`CAMP-10`)** spanning burglary, shoplifting, mobile phone theft, justice cohort attrition, FNO deportation processing, economic crime & POCA recovery, rape & serious sexual offences (RASSO) attrition, knife/firearms disposals, vehicle theft & chop-shop recovery, and drug trafficking / county lines. Use one where it addresses a data gap you have verified. The builder never sends correspondence on your behalf.

1. Look for an existing answer on the authority's website, its disclosure log and [WhatDoTheyKnow](https://www.whatdotheyknow.com/). Check nearby reporting years and equivalent requests. The shared status represents activity recorded here only.
2. Select the relevant campaign, authority and statutory regime — or click a location and offence in the Map Interrogation Workbench to load the matched campaign automatically via `offence_to_campaign_map`. Confirm the data gap and reserve the slot if available. Coordination lasts **72 hours** unless released or marked submitted. Losing browser storage can prevent management of a reservation.
3. Read and edit the draft. Ask for existing recorded aggregate information, the minimum useful period and appropriately aggregated counts. Remove personal circumstances, names of third parties and case references. If a prefilled link fails, copy the subject and text into the authority's own route.
4. WhatDoTheyKnow publishes requests, correspondence and requester names. Read its [privacy notice](https://www.whatdotheyknow.com/help/privacy) before deciding whether to submit there. Never include your contact details in a public letter. Only you decide whether to send it.
5. If sent, follow the instructions in the builder for updating the slot with the public WhatDoTheyKnow request URL. Otherwise release it. A status is a user report. Check the public source before treating it as evidence.
6. For a refusal or missing data, first ask under Section 16 FOIA (or Section 15 FOISA) which narrow aggregate or existing standard report is obtainable within cost limits. Avoid duplicate campaigns and coordinated bursts. Check the applicable review process and deadline in the authority's reply.

## National Campaign Catalogue (`CAMP-01`–`CAMP-10`)

| Campaign | Scope & Statutory Regimes | Evidence Gap Targeted |
|---|---|---|
| `CAMP-01` | 45 territorial forces (`FOIA 2000` & `FOISA 2002`) | Residential home vs unconnected-building/outbuilding burglary reporting lag, scene attendance & Outcome 1/18 splits |
| `CAMP-02` | 45 territorial forces + BTP (`FOIA 2000` & `FOISA 2002`) | Shoplifting attendance/value-threshold policy, retail CCTV portal uploads vs reviews & repeat-offender tags |
| `CAMP-03` | 45 territorial forces + BTP (`FOIA 2000` & `FOISA 2002`) | Cross-offence mobile phone theft counts via stolen-property flags & structured IMEI/Find-My evidence recording |
| `CAMP-04` | MoJ, CPS, HMPPS (`FOIA 2000`) + COPFS (`FOISA 2002`) | Existing linked offence-to-conviction cohort tables, prosecution discontinuances & post-release recalls |
| `CAMP-05` | Home Office (`FOIA 2000`) | Aggregate FNO deportation referral cohort funnel & post-barrier-cleared removal latency (strictly no personal or nationality lists) |
| `CAMP-06` | Home Office, HMRC, 45 forces + 4 Trading Standards councils (`FOIA 2000` & `FOISA 2002`; **NCA excluded**) | High-street cash-business enforcement yields & POCA confiscation orders vs actual cash collected (kept separate from frozen sums) |
| `CAMP-07` | 45 territorial forces + CPS (`FOIA 2000` & `FOISA 2002`) | Rape & serious sexual offences Outcome 14/15/16 attrition & pre-charge CPS/COPFS/PPSNI referral delays (strict victim anonymity & `<5` suppression) |
| `CAMP-08` | 45 territorial forces (`FOIA 2000` & `FOISA 2002`) | Knife, bladed article & firearms possession charges vs Out-of-Court Disposals (OOCDs) & structured repeat weapon-offender counts |
| `CAMP-09` | 45 territorial forces (`FOIA 2000` & `FOISA 2002`) | Stolen motor vehicle recovery rates, structured GPS/telematics tracker fields, Outcome 18 attrition & historical chop-shop disruptions |
| `CAMP-10` | 45 territorial forces + Home Office (`FOIA 2000` & `FOISA 2002`; **NCA excluded**) | Drug trafficking (excluding simple possession) charges, county lines deal-line disruptions & drug-trafficking POCA cash receipts |

## Statutory & Practical Limits

- **Reservations & refusals:** A reservation does not bind a public authority, and a carefully scoped request can still be refused. Follow ICO guidance on [Section 12 cost limits](https://ico.org.uk/for-organisations/foi/freedom-of-information-and-environmental-information-regulations/section-12-requests-where-the-cost-of-compliance-exceeds-the-appropriate-limit/) (£450 / 18h for police & councils; £600 / 24h for central UK departments), [repeat requests](https://ico.org.uk/for-organisations/foi/freedom-of-information-and-environmental-information-regulations/dealing-with-repeat-requests/) and [vexatious requests (Section 14)](https://ico.org.uk/for-organisations/foi/guide-to-managing-an-foi-request/vexatious-and-repeated-requests/).
- **Scotland (`FOISA 2002`):** Police Scotland and COPFS operate under the Freedom of Information (Scotland) Act 2002 (£600 upper cap under SSI 2004/467, Section 15 duty to advise and assist, mandatory Section 20 Requirement for Review within 40 working days before appealing to the [Scottish Information Commissioner](https://www.foi.scot/)). Scottish Crime Recording Standard counts (e.g. housebreaking) are kept strictly separate from England & Wales and Northern Ireland series.
- **National Crime Agency (`nca`) statutory exclusion:** The NCA is not listed in Schedule 1 FOIA 2000 and NCA-originated material is subject to an absolute exemption under Section 23 FOIA 2000 (Crime and Courts Act 2013). The builder blocks FOIA deep links to `nca` across both `CAMP-06` and `CAMP-10` and routes requests lawfully to the Home Office (excluding s.23 material), HMRC (strictly aggregate within s.44 CRCA 2005), territorial forces and statutory local authority Trading Standards.
- **Privacy & non-profiling boundary:** All ten templates request strictly aggregate institutional statistics with standard small-cell suppression (`<5`). Never add personal data, complainant/suspect names, case references, active operational locations, or nationality/ethnicity profiling requests. These drafts are starting points, with no assurance of disclosure.

## Reviewing Returns

Keep any downloaded attachments outside the public checkout. Inspect licensing, publication rights, disclosure risk, definitions, missing cells, suppression, totals, periods and original counting units. Preserve the source and temporal context of every decision. Suppressed numbers (`<5`, `*`, `[c]`) are unknown — never infer them from related totals or replace them with `0`. Do not put correspondence or private details in GitHub issues.

The local Python helper parses CSV, XLSX and ODS tables deterministically with SHA-256 provenance and quarantines PDFs for review with an estimated extraction budget. No external document processing account is needed. Automated parsing is a triage aid; an independent human must check the original disclosure and approve any new aggregate before publication.

```sh
python foi/wdtk_engine.py generate-links
python foi/wdtk_engine.py self-test
python foi/wdtk_engine.py parse --help
```
