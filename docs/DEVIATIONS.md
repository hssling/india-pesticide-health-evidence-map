# Deviations from the analysis plan

Study 27. This file is empty at registration (v0.1.0).

**Convention.** After the plan is frozen, every change to a rule, a model, a source, a search or a data table is logged
here before it is used, one row per change, in date order, with a running id (DEV-1, DEV-2, ...). Each row states the
date, the change, whether results had been seen when it was made (yes or no, and which), and the reason. A change made
after results were seen says what the results were. A data addition that changes no rule (for example a CAS number or
an alias for a name the tables did not know) is logged in the same way. Nothing in the frozen plan is edited; the plan
is read together with this log.

| id | date | change | results seen (yes/no) | reason |
|---|---|---|---|---|
| DEV-1 | 17 December 2026 | The hand search lists only the items of the five journals that match the pesticide block of the registered `main_pubmed` string (the India and outcome blocks are dropped): 347 records, not the 40,948 in the five journals. | no (counts only; no record retrieved) | Screening 40,948 records twice is not possible within this study's budget; the two dropped blocks are the ones that could wrongly drop a poorly indexed Indian study. |
| DEV-2 | 17 December 2026 | The journal listing is taken from PubMed, searched by each journal's print and online ISSN, not from the journals' own sites. | no | The plan allows the PubMed or Europe PMC listing where a site refuses automated access, and three of the five publisher sites do (recorded as `issn_source` in `data/search/evidence_map.yaml`). |
| DEV-3 | 17 December 2026 | The PubMed biomarker search has no deposited count; its Phase 2 baseline is 1,230, counted live on 17 December 2026, and is not a registered figure. | no (count only; no record retrieved) | The Zenodo deposit records three counts (`main_pubmed` 1,810, `main_europepmc` 1,796, `biomarker_europepmc` 1,142) and none for `biomarker_pubmed`. |

## DEV-1 in full

**The hand search is restricted to the pesticide block.** 17 December 2026. Results seen: no (counts only; no record was
retrieved).

The frozen plan says that the contents of every issue of five journals, from each journal's first issue to the search
date, enter the two-pass screening. Those five journals hold 40,948 records in PubMed: *Indian Journal of Occupational
and Environmental Medicine* 807, *Indian Journal of Medical Research* 15,010, *Indian Journal of Community Medicine*
2,367, *Asian Pacific Journal of Cancer Prevention* 13,820 and *Neurology India* 8,944. Screening 40,948 records twice
is not possible within this study's budget.

The hand search therefore lists only the items that match the **pesticide block alone**: the `pesticides` and
`molecules` term lists and `"Pesticides"[Mesh]`, exactly as they appear in the registered `main_pubmed` string (the
leading group of that string, up to its first top-level `) AND (`; `pem.handsearch.pesticide_block` reads it from the
string and does not rebuild it). The India block and the outcome block are dropped, because those are the two that could
wrongly drop a poorly indexed Indian study. That gives **347** records: *Indian Journal of Occupational and
Environmental Medicine* 27, *Indian Journal of Medical Research* 238, *Indian Journal of Community Medicine* 10,
*Asian Pacific Journal of Cancer Prevention* 58 and *Neurology India* 14.

**Direction of the effect.** A narrower hand search can only lower the number of included studies, which moves the
study's primary measure **towards** its own hypothesis. This is stated here, and in the paper beside the headline, so
that a reader can weigh it. What is lost is a paper whose title and abstract name no pesticide term at all, not even one
of the 272 molecule names. Such a paper could not have been identified as a pesticide study from its title and abstract
in any case. The registered database searches already index these journals, and the backward-citation round is an
independent net.

## DEV-2 in full

**The listing is taken from PubMed, by ISSN.** 17 December 2026. Results seen: no.

The plan allows the listing to come from the journal's own site or from the PubMed or Europe PMC listing for the
journal's ISSNs. Three of the five publisher sites refuse automated access, which `issn_source` in
`data/search/evidence_map.yaml` records for each journal, so all five are listed from PubMed by their print and online
ISSN, taken from that file. The consequences are these:

- `n_items` in `outputs/handsearch_log.csv` is the number of **pesticide-matching** items in that issue (DEV-1), not the
  size of the issue.
- An issue with no matching item does not appear in the log.
- Volume and issue come from the PubMed record. A record with neither (online first) is logged as an issue of its own,
  with empty volume and issue, and is still entered into the pool.

## DEV-3 in full

**The PubMed biomarker count was never deposited.** 17 December 2026. Results seen: no (count only; no record was
retrieved).

The Zenodo deposit (doi 10.5281/zenodo.25323584) records three search counts: `main_pubmed` 1,810, `main_europepmc`
1,796 and `biomarker_europepmc` 1,142. It records **no PubMed biomarker count**. The Phase 2 baseline for
`biomarker_pubmed` is **1,230**, counted live on 17 December 2026 with `rettype=count`. It is not a registered figure
and must never be described as one. The search runner keeps the two apart: `REGISTERED_COUNTS` holds the three deposited
counts and `PHASE2_BASELINE_COUNTS` holds the 1,230, and the search log marks it `count_provenance = phase2_baseline`.
