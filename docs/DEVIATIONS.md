# Deviations from the analysis plan

Study 27. This file was empty at registration (v0.1.0); every entry below is a post-registration change.

**Convention.** After the plan is frozen, every change to a rule, a model, a source, a search or a data table is logged
here before it is used, one row per change, in date order, with a running id (DEV-1, DEV-2, ...). Each row states the
date, the change, whether results had been seen when it was made (yes or no, and which), and the reason. A change made
after results were seen says what the results were. A data addition that changes no rule (for example a CAS number or
an alias for a name the tables did not know) is logged in the same way. Nothing in the frozen plan is edited; the plan
is read together with this log.

| id | date | change | results seen (yes/no) | reason |
|---|---|---|---|---|
| DEV-1 | 17 December 2026 | The hand search lists only the items of the five journals that match the pesticide block of the registered `main_pubmed` string (the India and outcome blocks are dropped): 347 records, not the 40,948 in the five journals. | no (counts only; no record retrieved) | Screening 40,948 records twice is not possible within this study's budget; the two dropped blocks are the ones that could wrongly drop a poorly indexed Indian study. This can only lower the number of included studies, which moves the primary measure towards the study's own hypothesis. |
| DEV-2 | 17 December 2026 | The journal listing is taken from PubMed, by each journal's print and online ISSN, for all five journals, including IJMR and APJCP, whose own sites did not refuse automated access. The plan allows PubMed only where the journal's site refuses. | no | One method for all five keeps the listing uniform and reproducible. Items PubMed does not hold cannot be listed, and an issue with no matching item cannot be told from an unindexed one, so the plan's duty to log an unlistable issue cannot be met as written. Both losses move the primary measure towards the study's own hypothesis. |
| DEV-3 | 17 December 2026 | The PubMed biomarker search has no deposited count; its Phase 2 baseline is 1,230, counted live on 17 December 2026, and is not a registered figure. | no (count only; no record retrieved) | The Zenodo deposit records three counts (`main_pubmed` 1,810, `main_europepmc` 1,796, `biomarker_europepmc` 1,142) and none for `biomarker_pubmed`. |

| DEV-4 | 17 December 2026 | Four pass-2 decisions carry the reason word `no_pesticide_exposure`, which is not one of the nine frozen codes in `pem.screen.TA_REASONS`. The frozen vocabulary is not changed and the four records are excluded, as both readers excluded them; for the PRISMA exclusion table they are counted as a tenth, separately labelled reason, 'no pesticide exposure studied'. `src/04_ta_batches.py collect` reads a normalised copy of each pass folder in which that one word is carried by the frozen code `out_of_scope_outcome` with the reader's own word kept as the note (`out_of_scope_outcome: no_pesticide_exposure`); the readers' files are not edited, and any other word outside the nine codes is still refused. | yes (the two passes were complete: 3,160 paired decisions, 97.91% agreement, kappa 0.820) | The frozen code list has no word for a record that studies no pesticide at all, which a search with a 272-name molecule arm will certainly retrieve. The second reader flagged the gap rather than forcing a wrong code; the first reader forced three into `out_of_scope_outcome` (wrong: the outcome is in scope, the exposure is absent) and one into `animal_or_in_vitro` (wrong: it is a human taxonomy note). No record's include/exclude changes, and `pem.review.ta_route` inspects reasons only for poisoning words, so routing is unaffected. |
| DEV-5 | 17 December 2026 | The retraction check is wider than the plan's. (a) Crossref is asked for every record that has a DOI, not only for records with no PMID; for a record with a PMID that query is *supplementary* (its failure does not stop a clean PubMed answer from clearing the record, and a retraction it finds always stands), while PubMed (for a record with a PMID) and Crossref (for a record with a DOI and no PMID) are the *required* queries. (b) Two signals are added to the plan's PubMed types: the `CommentsCorrections` link types `RetractionIn` (this record has been retracted) and `RetractionOf` (this record is a notice), and PubMed's current label `Retraction Notice` beside the plan's older `Retraction of Publication`. (c) For Crossref, `updated-by` and `update-to` entries of type retraction and the work type `retraction` are read, not only the record. All three change which records are flagged only by adding detection. | no (the PubMed XML of two known public records, PMID 9500320 and PMID 20137807, neither in this study's pool, was read to see the live label strings; no kept record's retraction status was retrieved) | All three run in the direction of finding MORE retractions, never fewer: each adds a way for a record to be flagged and none removes one. A retracted paper leaves the study as `retracted`; a notice is not a study. The `signal` column of `outputs/retractions.csv` names the signal that fired, so a paper and a notice are told apart. A record is `not_retracted` only if every required query answered. |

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
of the 272 molecule names. Such a paper would not be retrievable by any term-based search of these journals, this one or
the registered database searches, and a reader could sometimes recognise it only from context outside its title and
abstract. The backward-citation round is the remaining net.

## DEV-2 in full

**The listing is taken from PubMed, by ISSN, for all five journals.** 17 December 2026. Results seen: no.

The plan (`docs/ANALYSIS_PLAN.md`, "Literature") lists the contents of every issue "from the journal's own site or, where
it refuses automated access, from the PubMed or Europe PMC listing for the journal's ISSNs". PubMed is therefore a
**fallback for a journal whose own site refuses**, not a free choice. Three of the five publisher sites did refuse
(*Indian Journal of Occupational and Environmental Medicine*, *Indian Journal of Community Medicine* and *Neurology
India*; `issn_source` in `data/search/evidence_map.yaml` records this). The other two, IJMR and APJCP, did not refuse:
their ISSNs were read from their own sites. All five are nonetheless listed from PubMed, by the print and online ISSN
taken from that file, because one method for all five keeps the listing uniform and reproducible. This is a wider
departure than the three refusals alone would be, and it is logged as such.

What follows from it:

- An item PubMed does not hold **cannot be listed at all**, so coverage of each journal is bounded by PubMed's indexing
  of it. The journal's own site would have shown items PubMed lacks.
- `n_items` in `outputs/handsearch_log.csv` is the number of **pesticide-matching** items in that issue (DEV-1), not the
  size of the issue. An issue with no matching item does not appear in the log.
- "No pesticide-matching item in this issue" and "this issue is not indexed in PubMed" are **indistinguishable** in the
  log. The plan's duty to log an issue that cannot be listed with its reason, and to report the number of such issues,
  **cannot be met as written** under this method. No such count is reported; this deviation is the disclosure.
- Volume and issue come from the PubMed record. A record with neither (online first) is logged as an issue of its own,
  with empty volume and issue, and is still entered into the pool.

**Direction of the effect.** Both losses reduce the studies found and move the study's primary measure **towards** its own
hypothesis. They are disclosed in the paper beside the headline, as DEV-1 is.

## DEV-3 in full

**The PubMed biomarker count was never deposited.** 17 December 2026. Results seen: no (count only; no record was
retrieved).

The Zenodo deposit (doi 10.5281/zenodo.25323584) records three search counts: `main_pubmed` 1,810, `main_europepmc`
1,796 and `biomarker_europepmc` 1,142. It records **no PubMed biomarker count**. The Phase 2 baseline for
`biomarker_pubmed` is **1,230**, counted live on 17 December 2026 with `rettype=count`. It is not a registered figure
and must never be described as one. The search runner keeps the two apart: `REGISTERED_COUNTS` holds the three deposited
counts and `PHASE2_BASELINE_COUNTS` holds the 1,230, and the search log marks it `count_provenance = phase2_baseline`.

## DEV-4 in full

**The frozen exclusion vocabulary has no code for "no pesticide exposure studied".** 17 December 2026. Results seen:
yes — both screening passes were complete when this was found.

The four records are R2985 (`pmid:34866998`, CCND1 protein and antioxidant enzymes in oral squamous cell carcinoma),
R1357 (`pmid:33130928`, EZHIP expression in posterior fossa ependymoma), R2014 (`pmid:36707609`, metal contamination in
fish, water and sediment in the East Kolkata Wetlands) and R1355 (`pmid:680897`, a short communication on *Anopheles
varuna* in Rameswaram). None studies a pesticide exposure. They were retrieved because the registered strings carry a
272-name molecule arm and a broad outcome arm, not because they are near-misses.

Both readers excluded all four, so no record's fate turns on this and the primary measure cannot move. What the gap
does affect is the PRISMA exclusion table, where a reason word is reported. The first reader's labels for these four are
wrong in a way the second reader's is not, which is the reverse of what the model tiers would predict and is recorded
here for that reason.

**How `collect` takes the four.** `pem.screen.collect` (frozen) refuses any exclusion reason whose first word is not one of
the nine codes, but it already accepts a free note after the code. `src/04_ta_batches.py` therefore holds a map,
`REASON_ALIASES = {"no_pesticide_exposure": "out_of_scope_outcome: no_pesticide_exposure"}`, and before reading a pass it writes a
normalised copy of that pass's decision CSVs to `data_raw/screening/decisions_normalised/pass{N}/`. The copy is byte-identical to the
original except that, on an exclusion whose reason starts with the aliased word, the word is replaced by the carrier text: the
carrier code is `out_of_scope_outcome` and the reader's own word survives as the note. `collect` reads the copies. The raw files under
`data_raw/screening/decisions/` are never edited (the audit record of what each reader wrote), `src/pem/` and `TA_REASONS` are not
changed, and the batch index is not touched. The reason written to `data/screening/ta_routes.csv` is the normalised string, so the four
records can be separated into their own PRISMA row by looking for the note `no_pesticide_exposure`. The collect summary prints how many
decisions had an alias applied and which words (zero is printed as zero). The map holds this one word only; any other reason outside
the nine codes still stops collection, naming the file and the id. The change is label-only: both readers excluded all four, and
routing looks only for poisoning words in the reason, so no decision and no route moves.

`pem.screen.TA_REASONS` is frozen Phase 1 code and is NOT edited. In `ta_routes.csv` the four rows carry the carrier code `out_of_scope_outcome`, so a count of that code alone would include them; the exclusion table reports the four as their own row (found by the note `no_pesticide_exposure`) and subtracts them from `out_of_scope_outcome`, so the published count of each of the nine registered reasons stays exactly what the readers wrote.

## DEV-5 in full

**The retraction check reads more than the plan names, and asks Crossref more widely.** 17 December 2026. Results seen: no.
Two known public PubMed records (PMID 9500320, a retracted paper, and PMID 20137807, a retraction notice) were fetched only to
read the strings PubMed uses; neither is in this study's pool, and no kept record's retraction status was retrieved.

The plan (Retractions) checks each record that passes title and abstract by PMID against the PubMed publication types
"Retracted Publication" and "Retraction of Publication", and by DOI, for records with no PMID, against Crossref. Live PubMed
serves a retracted paper as `Retracted Publication` (UI D016441) with a `CommentsCorrections` link `RefType="RetractionIn"`,
and a retraction notice as `Retraction Notice` (UI D016440) with `RefType="RetractionOf"`. The plan's "Retraction of
Publication" is the older label for the notice. The check therefore reads, for PubMed: the three publication types and the
two link types; for Crossref: the work `type` `retraction`, and `updated-by` (this work was retracted) and `update-to` (this
work is a notice) entries of type retraction. It asks Crossref for every record that has a DOI.

**Required and supplementary queries.** The required queries are the plan's: PubMed for a record with a PMID, Crossref for a
record with a DOI and no PMID. The Crossref query for a record that already has a PMID is supplementary. A record is
`not_retracted` only if every required query answered and none said retracted; a required query that fails makes it
`unreachable` (it stays in the study and is checked again). A supplementary query that fails is written to `source`
(`failed:crossref(supplementary)`) and does not change the verdict, so a Crossref outage cannot make the record set look less
known than the plan's own check leaves it; a supplementary query that finds a retraction always stands. A Crossref 404 (it
does not hold the DOI) is an answer, recorded as `crossref(not_held)`. A reply about a different PMID or DOI is not an answer.

**Direction.** All of this runs towards finding MORE retractions: the wider Crossref coverage, the two PubMed link signals, the
`Retraction Notice` label, and the Crossref `updated-by` and `update-to` relations can each only flag a record the plan's
wording would have passed. None can pass a record the plan would flag. The paper reports the retracted line and the notice line
of the PRISMA flow with these signals and the `unreachable` and `not_held` residue stated beside the count.
