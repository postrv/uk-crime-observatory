# How to ask for missing information

The request builder supplies six draft questions. Use one where it addresses a gap you have checked. It never sends correspondence.

1. Look for an existing answer on the authority's website, its disclosure log and [WhatDoTheyKnow](https://www.whatdotheyknow.com/). Check nearby reporting years and equivalent requests. The shared status represents activity recorded here only.
2. Select the relevant campaign, authority and statutory regime. Confirm the data gap and reserve the slot if available. Coordination lasts **72 hours** unless released or marked submitted. Losing browser storage can prevent management of a reservation.
3. Read and edit the draft. Ask for existing recorded information, the minimum useful period and appropriately aggregated counts. Remove personal circumstances, names of third parties and case references. If a prefilled link fails, copy the subject and text into the authority's own route.
4. WhatDoTheyKnow publishes requests, correspondence and requester names. Read its [privacy notice](https://www.whatdotheyknow.com/help/privacy) before deciding whether to submit there. Never include your contact details in a public letter. Only you decide whether to send it.
5. If sent, follow the instructions in the builder for updating the slot. Otherwise release it. A status is a user report. Check the public source before treating it as evidence.
6. For a refusal or missing data, first ask which narrow aggregate or existing standard report is obtainable. Avoid duplicate campaigns and coordinated bursts. Check the applicable review process and deadline in the authority's reply.

## Practical limits

A reservation does not bind a public authority. A carefully scoped request can still be refused. See ICO guidance on [cost](https://ico.org.uk/for-organisations/foi/freedom-of-information-and-environmental-information-regulations/section-12-requests-where-the-cost-of-compliance-exceeds-the-appropriate-limit/), [repeat requests](https://ico.org.uk/for-organisations/foi/freedom-of-information-and-environmental-information-regulations/dealing-with-repeat-requests/) and [vexatious requests](https://ico.org.uk/for-organisations/foi/guide-to-managing-an-foi-request/vexatious-and-repeated-requests/). Scottish public authorities have [separate legislation and guidance](https://www.foi.scot/). The builder excludes the NCA from the ordinary FOI routes. Check the current rules for the chosen body and topic. These drafts are starting points, with no assurance of disclosure.

## Reviewing returns

Keep any attachments outside the public checkout. Inspect licensing, publication rights, disclosure risk, definitions, missing cells, suppression, totals, periods and original counting units. Preserve the source and temporal context of every decision. Suppressed numbers are unknown. Do not infer them from related totals. Do not put correspondence or private details in GitHub issues.

The local Python helper has CSV, XLSX and ODS tests and quarantines PDFs for review. No external document processing account is needed. Automated parsing is a triage aid. An independent human should check the original and approve any new aggregate before publication.

```sh
python foi/wdtk_engine.py self-test
python foi/wdtk_engine.py parse --help
```
