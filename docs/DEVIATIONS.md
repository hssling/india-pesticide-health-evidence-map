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
| DEV-6 | 18 December 2026 | The two extraction passes are compared, agreement and adjudication are computed, and the reported agreement is measured on the coded and numeric fields only (`src/07_extract_batches.py`: `PAPER_FIELDS`, `ASSOCIATION_FIELDS`). Not compared: the free-text columns `population`, `design`, `exposure`, `outcome`, `outcome_text` and `notes`, and the columns filled by code (`active`, `cls`, `level`, `linked_reports`). For those columns the value kept is the primary reader's (pass 1); pass 2's values stay in its raw file and in `data/extraction/pass2.csv` for audit, and no disagreement in their wording is adjudicated; but the verdict of the eligibility rule (`pem.evidence.screen`, which reads `exposure` and `outcome`) is computed on both passes and compared, and a difference in `keep`, the reason code, `layer` or `also_biomarker` goes to adjudication. | no (the extraction batches had not been sent to either reader) | The plan has two passes read each text and disagreements settled by a re-reading. Wording differs between any two readers, so comparing it would send substantially every paper to the adjudicator with no gain in accuracy. For the wording of these columns the study has one reader, not two; the paper says so. See DEV-6 in full for what the choice can and cannot move. |
| DEV-7 | 18 December 2026 | The plan defines an association record as one study x pesticide x outcome group. Where several rows of ONE paper resolve to the same molecule (for example p,p'-DDE and p,p'-DDT, both ddt) and the same outcome group, `src/09_reconcile.py` keeps every row as its own record, not one. The one-record rule still applies across the reports of a study (taken from the best-ranked report that has it). `records.csv` marks such rows (`key_group`, `key_group_size`) and the run reports how many there are; every count of records is labelled records, never studies. | no (no extraction row had been read) | The plan does not say which of two different reported estimates for one molecule to keep, and any choice would drop a finding silently. Record counts and what is derived from them change (n_records and direction tallies in Table 2, record counts in other tables, the author-check draw); the primary measure, its three sensitivity analyses and all study-level counts do not (DEV-7 in full, with the test that checks it). |
| DEV-8 | 18 December 2026 | The plan's Fig. 1 asks for the non-English count at each stage. The non-English and language-unknown counts are reported from the de-duplicated pool onwards (records screened, every later box), not for the raw per-search counts or for the duplicates removed, which carry counts alone. | yes (the searches, both screening passes and full-text retrieval were complete; the figure was being built from them) | `outputs/search_log.csv` holds one count per registered search, and the language of a record that was removed as a duplicate was never stored, and the pool's `sources` column records only the DATABASE that found a record (`pubmed`, `europepmc`, `handsearch`), never WHICH of the two searches on that database, so the raw per-search lines cannot be split from the stored data. (Re-running the searches was considered: on 18 December both registered PubMed counts were unchanged, 1,810 and 1,230, so a PubMed reconstruction would be sound; the Europe PMC counts could not be re-checked because the service was returning HTTP 503. The step was not taken, for the reason in the next sentence.) The quantity at stake is very small: of the 3,160 unique records, 3,140 are recorded `eng`, one `fre`, one `eng;por`, and 18 carry no language, so the non-English count is at most two at any stage. The unique pool is the first stage at which every record has a language field; Fig. 1's footnote and the paper say so. Language is never a reason for exclusion, so no inclusion or exclusion decision depends on it. |
| DEV-9 | 18 December 2026 | "Abstract-only" is defined once, at STUDY level: a study is abstract-only when none of its included reports has open full text (read from the retrieval table for every included paper). That one set is used for the headline's abstract-only counts (`abstract_only_share`, `n_abstract_only`, `n_abstract_only_naming_*`, `n_with_study_only_via_abstract_only`), for the `abstract_only` mark of Table 1 and for the `n_studies_abstract_only_for_molecule` column of Tables 2 and 3 (of the studies with a record on the molecule, how many are in the set). Two rules are replaced: the molecule-record rule behind the headline's `n_with_study_only_via_abstract_only` (a study counted when every record on the molecule came from an abstract-only report) and Table 1's rule (a study-outcome part marked when every one of its records came from an abstract-only report). Consequence, stated as a cost: a molecule named only in the abstract-only report of a study that ALSO has an open full-text report no longer carries an abstract-only caveat, although its record was read from an abstract alone. | no (neither `records.csv` nor `paper_status.csv` existed; no extraction row had been read) | The plan states the headline-side count at study level ("the number of included studies that are abstract-only, and how many of those name a gap-list molecule"), and two rules for one quantity let the headline, Table 1 and Table 3 disagree about the same study. A study with an open full text has had its molecule panel read, so the plan's lower-bound argument (an abstract names fewer molecules than a body that is not open) does not apply to it. What it gives up is in DEV-9 in full. |
| DEV-10 | 18 December 2026 | The plan labels a study population by the first author's surname, place and the recruitment years of the earliest report. Author names are not available to the readers: `data/search/records.csv` has no author column (it holds key, pmid, doi, title, year, journal, language, pmcid, pub_types, sources), and an `abstract_only` batch file carries only the key, the fulltext line, TITLE and ABSTRACT. Readers are therefore told to label a population by place, period and a distinguishing descriptor, and to use the first author's surname only where the text they were given prints it (which is the full-text papers, not the 127 abstract-only ones). `docs/prompts/population_group.md` reconciles the labels across readers as the plan provides. | yes (two pilot extraction batches, 10 of 199 papers, had been read on pass 1 when the gap was found; no table or count had been computed) | The convention cannot be followed for 127 of 199 papers, and a reader that invents a surname would be fabricating it. What the choice can move is bounded and stated in DEV-10 in full: it cannot change the primary measure. |
| DEV-11 | 18 December 2026 | Four full texts are replaced. `pem.fulltext.fetch` keeps the first document that parses, and `pem.fulltext.sections` reads `<body>` only; a PMC or Europe PMC file that keeps its tables in `<floats-group>`, outside the body, therefore yields a text with the running text and none of the table bodies. `src/06b_fulltext_repair.py` (with `pem/completeness.py`) fetches the NCBI PMC copy of every stored full text whose source is `epmc_oa` or `pmc` and which has a PMCID (57 records), counts the numeric tokens in the copy's `<table>` bodies, and where fewer than 10% of them appear in the stored text rebuilds the text as `sections` plus the copy's `<floats-group>` tables and figures. Of the 57, 41 were complete, 4 were repaired (pmid:23936670, pmid:27688820, pmid:29576811, pmid:37508933; 0% to 5.8% of their table numbers had been present, 100% afterwards), and 12 had no `<table>` holding a numeric token. Of those 12, seven records (pmid:25839025, 24082509, 23776322, 26500412, 25552849, 22912943, 22345990) hold 28 tables stored as images, whose numbers are in no text this pipeline can make: that loss is NOT repaired, and ALL SEVEN are included papers, carrying 19 association rows between them (12 of them from pmid:24082509 alone). The check covers the 57 XML-derived texts only; the 15 texts from open-access PDFs cannot be tested this way and were not checked. The text the first pass of readers saw is kept for each in `data_raw/fulltext/text_superseded/` (git-ignored, with the rest of `data_raw/`), and `outputs/fulltext_completeness.csv` lists all 57 with the counts before and after. `data/fulltext/status.csv` is not edited, so it still shows `epmc_oa` or `pmc` for the four: the CSV is the only record of which texts were repaired. The four were then re-read by a fresh pair of readers and a fresh adjudicator (17 association rows, three of them organochlorine odds ratios with confidence intervals taken from Table 3 of pmid:23936670); their existing extraction rows were not patched. The NCBI copies were fetched on 18 December 2026 from a live service and the XML is not archived. | yes (both extraction passes had been read and adjudication was under way; the defect was found while adjudicating pmid:37508933, whose Table 4 holds a UPDRS and Hoehn-Yahr comparison that the text did not carry; no table or count had been computed from the extraction) | The estimates in a table are the most direct evidence a molecule-level study gives, and a reader cannot extract what the text does not hold (the adjudicator of pmid:23936670 recorded dieldrin and pp'-DDE with no estimate, writing "Table 3 not in the text"). Patching the existing rows would let the first reading's omissions stand; a fresh reading of a complete text does not. Which studies are included is unchanged; what can change is the molecule and estimate content of these four records, and with it the molecule-level counts and the direction tallies, which can move either way (DEV-11 in full). The image tables are a residual loss the paper states as a limitation. |
| DEV-12 | 18 December 2026 | The author-check workbook is built so that the check can be answered, which changes what the author is shown and how one of the twelve fields is scored. (a) `outcome` is free text that `pem.check` compares by exact equality and that no independent reader reproduces, so it is scored as a verdict: the workbook shows the extracted `outcome_text` for the record and the author answers yes or no (does it describe the paper's outcome); the key for `outcome` is `yes`, and it is the only field whose extracted value is shown. (b) The internal record id (`paper | pesticide as printed | outcome group`) is not shown, because it contains the `outcome_group` answer (the outcome text that is shown, under (a), still gives most of that answer away, so `outcome_group` tests the mapping from the outcome text to its group and not an unaided reading): the author's sheet holds items numbered 1 to 80 in a seeded shuffle, with the paper and the pesticide as printed as the locator, and the real id is only in the key file; the record's layer is not shown either, because for a biomarker record it gives away the outcome group and the risk-of-bias answer. The sheet does show `text_read` (full or abstract_only), a retrieval fact and not an extracted value, because `rob_tier` is `not_assessable` by rule for an abstract-only paper and the author cannot answer it without that. (c) The 20 full-text exclusions are drawn from the exclusions a reader of the paper can audit, which leaves out `duplicate_text`, `not_obtained_text` and the two poisoning codes (the plan already says the author "is not asked to settle poisoning records"); the reason code is shown, the matched phrase is not. (d) The overall error rate is computed on eleven fields where a reader of the plan expects twelve: `outcome` is left out of it, because its key is `yes` for every record and it would dilute a rate that the plan uses as a decision input (the fallback redo); the `outcome` verdict rate is reported beside it, labelled as a verdict rate, and `outcome` still triggers its own per-field redo. The remedy is wider than the computation: when the overall rate fires, every one of the twelve fields with a disagreement is redone, `outcome` included, as the plan says (an author's "no" is a real disagreement, and where the two readings differ the one that redoes more is taken). Also, with no scoring effect: a `lists` sheet and dropdowns for the closed fields, instructions that state the conventions the key follows, answer cells formatted as text, and a refusal to score any answer cell that is not text. | no (the author has not seen the workbook; no key, answer or error rate had been produced from the real records) | The first design would have scored honest answers as errors: free text never matches word for word, the closed vocabularies (the registry parent of a molecule, `checklist` and `not_assessable` for `rob_tier`, `none` for `effect_measure`) were not told to the author, the record id gave away `outcome_group`, and a date or number that Excel converted from a typed answer was scored as a disagreement. The change was made before the workbook went to the author, on review of the code and a fixture, not after seeing any result. |
| DEV-13 | 18 December 2026 | 47 rows are added to `data/literature_aliases.csv` (44, then 3 more after the re-read of the four repaired texts of DEV-11) for pesticide names the adjudicated extraction rows printed that no deposited table placed, and `src/09_reconcile.py` gains a guard, `check_names_placed`, that refuses to write the merged tables while any `pesticide_as_named` still resolves to `unresolved`, naming every such string and the papers that print it. Three placement rules were applied: a named isomer goes to its molecule (gamma-HCH is lindane); a group term goes to its class ("total OCPs", "organophosphorus pesticide"); and a trade name with no verified Indian registration source goes to `unspecified`, never guessed to a molecule. Over the 120 distinct printed names the adjudicated rows hold, resolution moves from 63 molecule / 8 class / 6 unspecified / 43 unresolved to 90 / 12 / 18 / 0. | yes (all 190 adjudication packs had been returned, which is how the names were found; no table, figure or count had been computed from them) | A name left `unresolved` drops out of the evidence map silently, taking its molecule with it, so its pesticide is counted as having no Indian study. That error runs in the direction of the study's own hypothesis — it inflates `n_no_study`, the primary measure — and the guard turns a silent loss into a refusal to write. Each name was placed from the registry and the paper's own words, never from what the placement would do to a count; the three rules above are stated so that a reader can check every row. |
| DEV-14 | 18 December 2026 | The backward-citation round (plan lines 130-133) is run with four narrowings and two vocabulary additions. (a) **Source.** Reference lists are taken from OpenAlex `referenced_works`; the plan names no source. **Coverage, corrected 19 December 2026 (Task 17):** the included set is 129 PAPERS, not studies (the preprint doi:10.21203/rs.3.rs-1341633/v1 and its published version pmid:37322018 are two reports of one study, not yet linked; see below), (128 before the re-read of four repaired full texts was merged, DEV-11; 122 reached by adjudication and 7 by the readers' agreement), and reference lists were read for 115 of them, not all. The arm was built from the adjudicated includes only. The other 14: seven papers both readers agreed on (pmid:11574106, 21992855, 22899726, 24584466, 29027484, 33049096, 33894333), never in its source list and not fetched (counted only; a scope decision is pending); five whose OpenAlex record holds no referenced works (pmid:12974465, 1918869, 25101650, 29512547, 7729854; re-queried 19 December, `referenced_works_count` 0 for all five), logged, not chased by hand; the Research Square preprint doi:10.21203/rs.3.rs-1341633/v1, which OpenAlex resolves to its published version (pmid:37322018, itself included) with the same 50 references already held (0 new) and for which Crossref deposits none; and one identifier-less abstract (Alzheimer's & Dementia 2024), found through its PMCID as an OpenAlex conference abstract with no referenced works. See 'Coverage of the included studies' below. (b) **"The relevant reviews."** Of the 493 records that either screening pass excluded as a review, the 337 whose title or abstract names an outcome in scope were screened for relevance in ONE pass (`claude-sonnet-5-5`, instructed to answer yes when unsure), not two; 95 were relevant. All three reviews the plan names before registration (PMID 30411285, 41658654, 39717852) came out relevant on their merits. Two records the pack builder swept in carry `acute_poisoning`, not `review`; both were answered no, so no reference list was taken from them. (c) **Country prefilter.** A reference is carried forward only if its OpenAlex affiliations name India or it has no affiliation data at all (the filter kept 2,361 of the 13,107 unique references; 2,057 of those 2,361 were not already in the registered pool, the other 304 being references the four searches had already found; of those 2,057 new references the India signal was 1,363 India-linked, 661 with no affiliation data and 33 with no metadata at all). (d) **Topical prefilter.** Of those 2,057 new references, a reference is screened only if its title or abstract names a pesticide term and an outcome term, or it has no abstract to test (1,211 topical, 473 untestable, 373 dropped). **Corrected 19 December 2026 (Task 19, DEV-15): the wording "a pesticide term and an outcome term" is not what the committed verdicts show. The script that computed them was lost; the record is much closer to "a pesticide OR an outcome term" than to the AND (1,044 of the 1,211 `keep_topical` records name only one of the two classes; an inference from the counts, not a measurement), and the rule is not known. The recall of this prefilter was never measured on a reproducible set: see the correction under "The two prefilters".** (e) **Reason vocabulary.** Two words outside the frozen nine, `no_pesticide_exposure` and `not_human_study`, are carried at collection by `out_of_scope_outcome` and `animal_or_in_vitro` respectively, with the reader's own word kept as the note, exactly as DEV-4 does; no reader's file is edited. (f) **Incomplete supplied text.** A record whose supplied abstract is detectably cut off and which both passes excluded is sent to full text anyway and logged as screened on incomplete text. Result: 2,057 references not already in the 3,160-record pool, 1,652 screened after de-duplication by key, two independent passes covering the same 1,652 ids, 95.94% agreement, Cohen's kappa 0.746, and 178 records to full text under the plan's own rule that either pass keeps a record. (g) **The arm is its own table.** The 178 are written to `data/search/records_backward.csv`, never into `data/search/records.csv`; one of them has no title, year, PMID or DOI and is marked, with a guard that refuses it at retrieval (it did so on 19 December 2026: `refused_no_metadata`, no service asked); the retraction check uses the deposited verdict words (see "DEV-14 in full"). | yes, and this matters for (c) and (d): both prefilters were reported as validated against 122 papers already included, treated as Indian human studies that any sound filter must keep [† premise limited 19 December 2026: 28 of the 129 included papers rest on author affiliation alone (see "The country prefilter, re-run on a set that can be named"), so "an Indian human study" is the study's inclusion rule, not something their own title, abstract or NLM indexing says] [† the validation of the TOPICAL prefilter is withdrawn: it could not be reproduced and the filter's recall was never measured on a reproducible set; see the correction under "The two prefilters" below]. Those 122 are the adjudicated-route includes after the re-read verdict that turns pmid:37508933 to include (121 + 1), a verdict this validation anticipated before the merge existed; they omit the 7 agreed-route includes, so the validation covered 122 of the 129 now included. **This provenance is inferred, not recorded:** the validation's own list of papers was never stored; 122 equals the adjudicated-route includes after the merge and 120 testable equals the PMID-bearing ones, but no file shows which papers were tested. The country filter was reported as keeping 120 of 120 testable (0% miss) [† SUPERSEDED 19 December 2026: that figure rests on the same unrecorded list; the filter was re-run on the 129 included papers over both routes and keeps 129 of 129 included papers: 128 on a recorded Indian institution, 1 (pmid:1918869) on absent data, 0 foreign; 28 of the 129 included papers rest on author affiliation alone, the signal this filter reads, so this is a negative result (no included paper has only non-Indian affiliations), not an independent validation; the classification re-runs from the committed file `outputs/included_country_check.csv` alone, but the fetch that produced it needs a live OpenAlex service and is a snapshot of 19 December 2026 that a later run could change: see "The country prefilter, re-run on a set that can be named" below and DEV-15] and the title-and-abstract topical condition dropped 0 of 122 [† WITHDRAWN 19 December 2026: this figure belongs to a filter that cannot now be identified and was not reproduced; the topical filter's recall was never measured on a reproducible set; see the correction under "The two prefilters" below, and DEV-15]. A cheaper title-only condition was tested in the same way, dropped 6 of 122 (4.9%), and was rejected [† not reproduced either: the registered vocabulary, read as AND, drops 58 of the 129 included papers on the title alone]. | The plan asks for the backward citations of every included study (129 as now counted; 115 were reached) and 95 reviews; their reference lists hold 13,107 unique works, and screening all of them twice is not possible within this study's budget. Each narrowing was reported as measured against a known-answer set before use rather than argued for [† not so for the topical prefilter: its measurement cannot be reproduced and is withdrawn], and the one that failed that test was discarded — the six papers a title-only filter would have killed [† WITHDRAWN: the six-of-122 figure was not reproduced and belongs to a filter that cannot now be identified; see the correction under "The two prefilters" and DEV-15; the registered vocabulary, read as AND, drops 58 of the 129 included papers on the title alone, so the case against a title-only filter does not rest on the six] are exactly the kind this study exists to find ("Simple radioactive assay for the estimation of DNA breaks", "Cytogenetic study of myelodysplastic syndrome from India"). A reference with no affiliation data or no abstract is always carried forward, so missing metadata never silently excludes. The one-pass review-relevance screen is biased to yes and governs only which reference lists are opened, not which records are included; a review wrongly called irrelevant costs its reference list, which the registered searches and the other 94 lists largely cover. |
| DEV-15 | 19 December 2026 | The provenance of the backward arm is written down AFTER the arm was built, and what could not be recovered is stated. (a) **Nothing in the repository could produce the arm's inputs.** `data_raw/backward/candidates.csv`, `refs_included.csv`, `refs_reviews.csv` and `review_relevance.csv` were written by throwaway scripts that were not kept. `src/14g_backward_provenance.py` (Task 19) is a RECONSTRUCTION of the fetch-and-prefilter step, written on 19 December 2026 with the arm and its funnel already known; it is not the original and is not a record of how the 2,057 candidates were produced. It reads OpenAlex by the single-entity routes only (one request per second; the list route `works?filter=ids...` answered HTTP 429 persistently), and the same code, run offline over the committed reference files (`replay`), reproduces `candidates.csv` as follows. **The country filter and the registered-pool test reproduce it exactly**: the same 2,057 references, and the pmid, doi, year, type, countries, india_signal, abstract_source and title columns identical on all 2,057 (an affiliated reference is carried forward if an institution names India or its title names India or Indian, and a reference with no institution country at all is carried forward; sixty references fetched live on 19 December matched the committed columns on every one; the same filter keeps all 129 included papers: 128 on a recorded Indian institution, 1 on absent data, 0 foreign; 28 of the 129 included papers rest on author affiliation alone, so this is a negative result and not an independent validation; the classification re-runs from a committed file, the fetch needs a live OpenAlex service and is a snapshot of 19 December 2026: DEV-14, "The country prefilter, re-run on a set that can be named"). **The topical rule was NOT recovered, and the rule that ships is the registered vocabulary, unedited, read as an OR.** The 473 references with no abstract are `keep_no_abstract` by an exact rule (473 of 473 agree). For the other 1,584 the rule is unknown. The registered vocabulary (the generic pesticide, cancer, neurological and biomarker terms of `data/search/evidence_map.yaml`; not the 272 molecule names), read as DEV-14(d) words it (a pesticide term AND an outcome term, in the title or abstract), agrees with 499 of the 1,584 verdicts (at most 608 over the eight AND variants tried); read as an OR it agrees with 1,494 of 1,584. **The shipped rule is the OR, with no edit, and it agrees with 1,967 of the 2,057 committed verdicts and DISAGREES on 90** (41 it drops that the record kept, 49 it keeps that the record dropped; its totals are 1,219 `keep_topical`, 473 `keep_no_abstract` and 365 `drop_not_topical` against the record's 1,211, 473 and 373). The 90 are listed, with the title and both verdicts, in `outputs/backward_topical_disagreements.csv` (written by `python src/14g_backward_provenance.py replay`) and pinned by `tests/test_backward_provenance.py`. A disagreement of 90 that a reader can interpret is preferred to a smaller one that no one can. **A fitted variant was tried and REJECTED.** Seven edits to the vocabulary, chosen by a greedy search on the committed verdicts themselves (remove `neonicotinoid*`, `atrazine`, `carcinogen*`, `neurobehavio*`, `nerve conduction`; add `agricultur*`, `farm*`), brought agreement to 2,029 of 2,057 (28 disagreements, 14 each way); a 5-fold cross-validation of the same procedure agreed with 1,551 of 1,584 held-out verdicts, an optimistic figure because the candidate additions were chosen by reading the base rule's mistakes. It is not used: a rule that must delete `atrazine` and `carcinogen*` from the vocabulary of a pesticide-and-cancer evidence map is curve-fitting, not a reconstruction, and applied to new references it would drop records this study exists to find. A test fails if a registered term is removed or one is added. Measured on the 129 included papers (stored title and abstract), the shipped rule drops 0 of 129 (127 tested, 2 without an abstract kept untested), but that figure is insensitive to removing three of the four term groups (without the pesticide, neurological or biomarker group it is still 0; without the cancer group, 2) and the rule keeps 1,219 of the 1,584 testable candidates, so a 0 is close to guaranteed by its permissiveness: it is low-power and partly circular (the 129 were found by searches built on the same vocabulary), it would not notice the loss of those groups, and it is the only reproducible figure for the prefilter's recall (the earlier 0 of 122 belongs to a filter that cannot now be identified: see DEV-14, "The two prefilters"). Nothing is lost by this choice in the top-up: the topical rule decided none of its 21 (none was dropped under either variant). The abstracts of the 373 dropped references were not stored and were fetched again on 19 December 2026 (OpenAlex or PubMed, as the committed `abstract_source` says), so the replay of those rows rests on text that may differ slightly from what the original run saw. A live service also changes under a committed record: the reference https://openalex.org/W7036760393 is `no_metadata` in the committed files, as the run saw it, and OpenAlex now returns a title and year for it; the committed row is left as it is, because it records what the run saw on the day. No record's screening is changed by any of this: the 1,684 that were screened are the committed `candidates.csv`'s, not the rebuilt rule's. (b) **The agreed-route top-up (plan lines 130-133 ask for the citations of every included study).** The arm was built from the adjudicated includes only, so the 7 included papers both readers agreed on (pmid:11574106, 21992855, 22899726, 24584466, 29027484, 33049096, 33894333) were never reached (DEV-14(a)). Their reference lists were fetched on 19 December 2026: 225 unique references, 95 already held by the arm, 130 new, 24 after the country filter (14 India, 10 no affiliation, 106 foreign), 3 already in the registered pool or the arm, 21 to the topical filter, of which 14 `keep_topical`, 7 `keep_no_abstract` and none dropped. The 21 records are in `data/search/records_backward_topup.csv` (pool schema, no abstracts) and `outputs/backward_topup_log.csv`; they are disjoint from the registered pool and from the 178-record arm and are NOT yet screened, so the arm's 178 kept records, its funnel and every count that rests on them are unchanged until they are. The top-up uses the same unedited OR rule as (a); with no `drop_not_topical` among its 21 the rule did not decide any of them. (c) **Nine outputs were produced before they were tracked.** `data/fulltext/status.csv`, `outputs/retractions.csv` and the seven `data/extraction/*.csv` files (`agreed`, `disagreements`, `manifest`, `not_obtained`, `pass1`, `pass2`, `rule_unrunnable`) are labelled "committed" by `06_fulltext.py`, `05_retractions.py` and `07_extract_batches.py`, but were untracked and not ignored from the day they were written until Task 19, so a reader who cloned the repository had a pipeline whose stated outputs were missing. They hold values, ids and the readers' own short notes, not source text: the longest cell in each is 139 characters (`status.csv`, `retractions.csv`, `not_obtained.csv`), 212 (`agreed.csv`), 138 (`disagreements.csv`), 100 (`manifest.csv`), 305 (`pass1.csv`), 331 (`pass2.csv`) and 131 (`rule_unrunnable.csv`), and no cell shares a verbatim run of 15 words with any stored full text or abstract (the longest run is 12 to 14 words). `tests/test_committed_outputs_hold_no_source_text.py` now refuses a cell over 1,000 characters on every checkout and the verbatim run wherever `data_raw/` is present. | yes (the arm, its funnel and the included set were complete; the top-up counts had been measured before the run and are reproduced exactly; the shipped topical rule is the registered vocabulary with no edit, the best by agreement of 16 a-priori readings of it, and a fitted variant that agreed better was rejected; none of this is evidence that the original rule was found) | The plan asks for the backward citations of every included study and a pre-registered study that publishes its code must let a reader ask what its prefilters were; the honest answer is a reconstruction with its disagreement counted, not a clean rule. The top-up closes a gap in the first round that ran in the direction of finding fewer studies. The nine outputs were always meant to be committed, and carry no third-party text. |
| DEV-16 | 19 December 2026 | **A deposited module was edited after the deposit, undetected, and is now restored.** `src/pem/review.py` is part of the code deposited at tag `v0.1.0`, which may not be edited. Commit `3e7bf53` (17 December 2026, the title-and-abstract batches) added 23 lines to it, a function `agreement()` (percent agreement and Cohen's kappa of two reader passes), and every later commit carried it until Task 19; nothing detected the breach, because the only check was a person reading diffs. The addition was purely additive: `reconcile()`, the registered method, is byte-for-byte as deposited, and no registered behaviour changed. `agreement()` is load-bearing (it computed the backward screen's 95.94% agreement and kappa 0.746, and the registered screen's 97.91% and 0.820 through `src/04_ta_batches.py`), so it was MOVED, not deleted: it is now in the new module `src/pem/agreement.py` (a new file under `src/pem/` is allowed; the function body is copied unchanged), `src/04_ta_batches.py` and `tests/test_reconcile.py` import it from there, and `src/pem/review.py` is restored byte-identical to `v0.1.0` (`git diff v0.1.0 HEAD -- src/pem/review.py` empty after the restoring commit; the blob is `cf6f455e0da725c8bbfae43c3d06dcf9e07ccb95` and so is `git hash-object` of the working file). The file therefore HAD changed between the deposit and Task 19; this entry does not make it look as though it never had. `tests/test_deposited_files_unchanged.py` now compares every file `git ls-tree -r v0.1.0 -- src/pem docs` lists with its blob at the tag and fails on a single changed character, a deleted file, or the exact breach (checked by re-applying it in a scratch clone). It exempts `docs/DEVIATIONS.md` and nothing else: that file was deposited as the deviations log, which exists to be appended to. It runs only where the tag is reachable (the CI workflow fetches tags); in a shallow clone without the tag every test in it skips and protects nothing. | no (no result depended on it; the function's output is unchanged and its tests pass unmodified apart from the import) | A rule enforced only by a person reading diffs is not enforced: this one failed for dozens of commits. The deposited method must be the method that is run, and a reader of the published repository must be able to check that it is. |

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

## DEV-6 in full

**Agreement is measured on coded and numeric fields; the wording of the free-text columns has one reader, and the eligibility rule is run on both.** 18 December 2026. Results seen:
no (the extraction batches had not been sent to either reader).

The plan (Eligibility and extraction) says the same two passes read each text with the extraction form and disagreements are
settled by a re-reading, and (Agreement, pre-specified) that percent agreement is reported for each extracted field. As built,
`pem.review.reconcile` runs on the keys `paper`, `pesticide_as_named`, `outcome_group` and on these fields only: the coded paper
fields (language, report_type, the yes/no flags, design_group, comparison, state, period, n_total, exposure_route,
exposure_method, layer, eligibility, reason, the rob_ and bm_ fields) and the coded or numeric association fields
(effect_measure, estimate, ci_low, ci_high, direction, direction_rule). Keys are compared without case or spacing, numbers as
numbers (1.8 is 1.80, exact, no rounding) and State lists without order.

**Not compared:** `population`, `design`, `exposure`, `outcome`, `outcome_text`, `notes` (free text) and `active`, `cls`,
`level`, `linked_reports` (filled or overwritten by code); `fulltext_status` is checked against what the reader was given.
For every excluded column the value kept in `data/extraction/agreed.csv` is pass 1's. Pass 2's values are kept in its raw
file and in `data/extraction/pass2.csv`, and are available for audit. A disagreement in the wording of one of these columns is neither counted
in the agreement figures nor sent to the adjudicator, unless it changes the eligibility rule's verdict (next paragraph). **For the wording of
these columns the study has one reader, not two.**

**Why.** Two readers never word a free-text field alike; comparing wording would send substantially every paper to adjudication
and would not make the data better. Population labels have their own reconciling pass (`docs/prompts/population_group.md`).

**The rule's verdict is compared on both passes.** Because `pem.evidence.screen` reads the free-text `exposure` and `outcome` (the
poisoning rule; the classification of the outcome into the layers, the out-of-scope list and `outcome_unclassified`) and the coded
`design_group`, the code runs `screen` on each pass's paper row and compares the two verdicts (`keep`, the reason code, `layer`,
and `also_biomarker`). Any difference sends the paper to adjudication **even when every compared coded field agrees**: two readers
who code alike but describe the exposure or outcome differently enough that the rule lands in different places are caught. An error is a verdict, and the same error on both passes is no difference. But `eligible` checks the
design group and the required yes/no fields before any exclusion, so it cannot run on a paper whose readers left them blank, and for an
included paper nothing else decides eligibility. Such a paper is therefore routed to adjudication, with the error named, and its paper
rows are not in `agreed.csv`, UNLESS both readers excluded it with the same, non-blank coded reason: that exclusion stands on the readers'
own coded reason and does not depend on the rule, so it stays out of the pack. Every paper the rule cannot run on in either pass,
routed or not, is listed in `data/extraction/rule_unrunnable.csv` (the error of each pass, the readers' coded eligibility and reason, and
a `routed` column) for the PRISMA counts. The line in
`data/extraction/disagreements.csv` has the field `rule_verdict` and carries both whole verdicts, with one `rule:<part>` line for
each part that differs, so the adjudicator sees why the paper was sent; the paper then has no row in `agreed.csv`.

**What this can and cannot move.** The wording of the free-text columns is still single-reader: pass 1's wording is kept, pass 2's
is kept for audit, and a difference in wording that leaves the rule's verdict and every coded field unchanged is neither counted
nor adjudicated. The headline (`pem.linkage.headline`, `n_no_study`) is computed from the association records' `level`, `active` and
`layer` (from `outcome_group`, a compared key), the paper's `design_group` and `eligibility` (both compared). Wording can reach
those only through the rule, and the rule's verdict is now compared, so a wording difference that would change `eligibility`, `reason`
or `layer` is adjudicated and not resolved in pass 1's favour. What is genuinely lost is what no rule reads: the second reader's
wording of `population`, `design`, `outcome_text` and `notes`. `population` feeds the linking of reports into studies, which changes
counts of studies, not whether a molecule has a study. The check covers the rule as coded in `pem.evidence` and nothing else: a
paper's exposure or outcome that neither reader's wording makes the rule notice is not caught, and no direction of any residual
effect is claimed. The paper reports agreement for the compared fields, says that the wording of the free-text columns had one
reader, and says that the eligibility rule's verdict was compared on both passes for every paper.

## DEV-7 in full

**Several rows of one paper that resolve to one molecule stay separate records.** 18 December 2026. Results seen: no.

A paper that reports a DDT metabolite and the parent (p,p'-DDE and p,p'-DDT, both resolving to `ddt`), or two isomers of HCH, gives two
association rows that `pem.names.resolve` maps to one parent molecule. If they also share an outcome group, the plan's definition (one
record per study x pesticide x outcome group) would leave one record. Which one is a choice the plan does not make, and the two rows
carry different estimates; collapsing them needs a rule for conflicting estimates and directions that the plan does not give. The
code keeps both, each with its own `record_id` (the paper, the name as printed and the outcome group). Across the reports of one study
the plan's rule is applied as written: a (level, pesticide, outcome group) key is one record, taken from the best-ranked report that
has it, so a molecule named only in a non-primary report still counts for the study.

**Marker.** `data/extraction/records.csv` carries `key_group` (study, level, resolved molecule or class, outcome group) and
`key_group_size`. Records with the same `key_group` are the rows that share a study, a resolved active and an outcome group; a reader
can collapse on it (`drop_duplicates("key_group")`), and an analysis that counts records can be told from one that counts studies.
The run reports how many records sit in a key group of more than one.

**What changes, and what does not (checked, not asserted).** Changes: every count of association RECORDS and anything derived from
records: `n_records` and the `directions` tallies of Table 2 (`pem.linkage.studies_to_register`), the record counts of the tables and
figures built on records (Table 4, Fig. 2), and the size and composition of the author check's draw (the record is its unit).
Does not change: the primary measure (`headline`: `n_no_study`, `n_with_study`, `refuted`), its three pre-specified sensitivity analyses
(class, biomarker, ecological), `register_to_studies` (Table 3), `no_study_share`, `status_shares` (Fig. 3), `ecological_coverage`,
`layer_overlap`, the number of studies and `n_studies`. These are sets of study ids, so a second record of the same study, molecule
and outcome group cannot move them. The check is `tests/test_reconcile_runner.py::test_what_the_extra_records_change_and_what_they_do_not`:
it builds records from one paper with and without the second row and compares every one of those functions' output, equal for the
second list, different for `n_records` and `directions`. The direction of the change is only ever more records. **Any display item
built on association records says "records", never "studies".**

## DEV-8 in full

**The language split in Fig. 1 starts at the unique pool.** 18 December 2026. Results seen: yes (all searches and screening were
complete).

The plan (Records, screening and extraction) says the PRISMA flow reports how many records were not in English at each stage, and
that a record whose language is empty or undetermined is counted on its own line, as language unknown. Fig. 1's boxes carry both counts
from "Records screened (unique)" onwards. They do not carry them for the lines before that: the raw count of each registered search
(`main_pubmed`, `main_europepmc`, the hand search), their total, and the duplicates removed. `outputs/search_log.csv` stores one
count per search, and the pipeline kept the language of a record only once it was in the de-duplicated pool (`data/search/records.csv`).
The language of a record that was dropped as a duplicate is therefore not stored anywhere, and the only way to recover it is to run the
four registered searches again, which would not give the registered counts. The split cannot be reported for those lines, and none is
invented for them: `prisma.csv` leaves `non_english` and `language_unknown` empty on them, and Fig. 1's footnote says that the raw
per-search counts and the duplicates removed carry none.

**What this can and cannot move.** Nothing about inclusion: language is never a reason for exclusion, and every record in the unique pool
has its language counted. What is lost is the language composition of the duplicates, which are by definition copies of a record that is
in the pool. The paper reports the language split from the unique records onwards and says why not before.


## DEV-9 in full

**Abstract-only has one definition, at study level.** 18 December 2026. Results seen: no (no extraction record, paper status or table had been produced from real data).

The plan (Full text) says that a record without open full text is extracted from its abstract, that molecule-level counts from abstract-only
records are lower bounds, and that "the number of included studies that are abstract-only, and how many of those name a gap-list molecule" is
reported beside the headline. Three different rules grew up in the build. The headline's `abstract_only_share` was study level. The headline's
`n_with_study_only_via_abstract_only` (how many tier 3 targets rest only on abstract-only evidence) and the `n_studies_abstract_only_for_molecule`
columns of Tables 2 and 3 counted a study for a molecule when every record of the study on that molecule came from an abstract-only report.
Table 1's `abstract_only` mark was set when every record of a study-outcome part came from an abstract-only report. A study with one
abstract-only report and one open full-text report is a study that is not abstract-only on the first rule and can be abstract-only on the others, so a
reader could find one study marked "yes" in one place and "no" in another, and the headline could say a target rests on abstract-only studies
while Table 3 did not.

**The rule now.** `pem.tables.abstract_only_studies` returns the set of included studies none of whose included reports has open full text (the
status of every included paper is read from `data/fulltext/status.csv`, not from the records, because a full-text report whose rows all duplicated
another report's has no record of its own and still gives the study a full text). The headline counts, Table 1's mark and the molecule column of
Tables 2 and 3 are all that one set, counted in different places, and the runner hands the same set to all of them (a runner test fails if Table 1, 2, 3 or the tier 2 table is
given an empty set, and `tests/test_tables.py` holds the headline's `n_with_study_only_via_abstract_only` equal to the number of Table 3 rows whose every study is in
the set). The change was made in two steps, the headline in the first round of fixes to Task 12 and the tables in the second; neither was logged
when it was made, and both are logged here before any result exists.

**What this costs (the part that makes the paper's abstract-only caveat weaker).** Take a study with two included reports, one abstract-only and one
with open full text, where a molecule appears only in the abstract-only report. Under the earlier molecule-record rule that molecule's count was
marked abstract-only and sat inside the plan's lower-bound caveat. Under this rule it is not marked, although the record itself was read from an
abstract and not from a body. The reason it is defensible is that the study's full text was read for its molecule panel, so the molecule's absence
from the full text is information; the cost is that this record is not flagged as an abstract-level reading. Three things follow and none is
hidden. (1) The new set is a subset of what the old rules flagged: a study with no open full text has only abstract-only records, so every old rule
flagged it too, and the new rule only ever flags fewer. Every abstract-only count, the number of targets said to rest only on abstract-only
evidence, and Table 1's marks can therefore be lower than under the earlier rules, never higher, so the paper's statement of how much of the
evidence base is abstract-level is, if anything, understated. (2) What the lower-bound caveat covers is narrower than the plan's wording reads
literally ("molecule-level counts from abstract-only records"): it now covers studies, not individual records, and the paper says so. (3) The
direction of the possible bias the caveat is for is unchanged: an abstract names fewer molecules than a body, so counts of molecules with a
study can be too low, which moves the primary measure toward the study's own hypothesis; an unflagged abstract-read record of a study that has an
open full text is the one place where the flag is no longer shown.

**What does not change.** Which studies are included, which records exist, every study-level and record-level count, the primary measure
(`n_no_study`, `n_with_study`, `refuted`), its three sensitivity analyses and the number of studies: the set only labels, and nothing is excluded
or added because of it. Tier 2 (`table3_tier2.csv`) takes the same set as tier 3.


## DEV-10 in full

**What the plan says.** The population label is "the first author's surname, place and recruitment years of the earliest report"
(for example `Panda Kerala sprayers 2008-2010`). The label is the key `pem.evidence.link_reports` groups by: two reports with the
same label are one study, and `link_reports` raises on a paper with no label at all.

**Why it cannot be followed.** Author names were never collected. `data/search/records.csv` carries key, pmid, doi, title, year,
journal, language, pmcid, pub_types and sources, and nothing else; the batch builder composes an `abstract_only` file from the
key, the `fulltext:` line, the title and the abstract. So for the 127 abstract-only papers no reader can see an author's name,
and inventing one would be fabrication. The 72 full texts usually print their authors and those labels can follow the convention.

**What readers are told instead.** Label a population by place, period and a short distinguishing descriptor, consistently for
every paper from that population; use the first author's surname only where the text you were given prints it; never invent one.
The labels are then reconciled across readers by `docs/prompts/population_group.md`, which the plan already provides for.

**What this can move, and what it cannot.** The risk is over-splitting: two reports of one population given different labels
count as two studies instead of one. That changes descriptive study counts — the number of included studies, `n_molecule_studies`
in Tables 2 and 3, and the study counts in Table 1.

It CANNOT change the primary measure. `no_study_share` counts the gap-list targets with NO included main-layer, individual-level,
molecule-level study; the test is zero against non-zero. Splitting one study into two leaves a target that had a study with a
study, and leaves a target that had none with none. The three sensitivity analyses are the same test on other subsets and are
unaffected for the same reason. Under-merging can therefore make the evidence base look slightly broader than it is in the
descriptive tables, and the paper says that the labels for abstract-only papers rest on place and period rather than authorship.

## DEV-11 in full

**The defect.** `pem.fulltext.fetch` tries the author PDF, Europe PMC XML, NCBI PMC XML and an OpenAlex PDF in turn and stops at the
first that returns a document which parses. A document that parses is not necessarily complete. It was found while adjudicating
pmid:37508933, whose stored text had none of the numbers of its four tables. The cause is in the extractor, not in the order of the
sources: `pem.fulltext.sections` keeps title, abstract and `<body>` sections, and PMC files for these records keep their tables in
`<floats-group>`, a sibling of `<body>`. The stored text of pmid:23936670 is identical to what `sections` gives
for the NCBI copy (checked for all four records), so asking NCBI as well would not have helped: whichever service answered, the tables were dropped.
`pem/fulltext.py` is deposited and is not edited.

**The check.** `pem.completeness` counts the numeric tokens (one decimal point, at least four characters, digits on both sides, for
example `2.566`) inside the `<table>` bodies of the NCBI PMC copy and the share of them present in the stored text; table captions, labels
and footnotes are not counted. `src/06b_fulltext_repair.py` applies it to every record with `fulltext_status` full, a `source` of
`epmc_oa` or `pmc` and a PMCID: 57 records, one request a second to NCBI, no contact details, fetched on 18 December 2026 (the NCBI
copy is a live service and the XML is not archived). A share strictly below 10% is incomplete. The 41 complete records held at least
98.9% of their table numbers (40 of them all of them), so the line is not drawn through a crowd; the four incomplete ones were at 0.0% to
5.8%, so a 5% line would have missed two of them. Twelve records have no `<table>` with a numeric token. **The check covers the 57
XML-derived texts only (40 `epmc_oa`, 17 `pmc`). The 15 `openalex_oa` texts come from PDFs, have no XML to compare, and were not tested;
this entry does not say that all full texts were checked.**

**What the check cannot repair.** Seven of the twelve records without a numeric `<table>` hold tables stored as images (a `<table-wrap>`
whose only content is a `<graphic>`): pmid:25839025 (2 tables), pmid:24082509 (7), pmid:23776322 (3), pmid:26500412 (4), pmid:25552849 (4),
pmid:22912943 (3), pmid:22345990 (5), 28 tables in all; the other five have no table at all. The report labels them
`image_tables_unreadable` and `inapplicable_no_table`. "No table holding a numeric token" is true of the seven and does not mean
nothing was lost: the readers could not see those 28 tables, no text can carry them, and ALL SEVEN are included papers with
association rows. This is a residual, unrecovered loss; it can only be closed by someone reading the images (a decision for the author),
and the paper states it as a limitation.

**The repair.** The four incomplete records (shares 0.0%, 1.8%, 5.3%, 5.8%; 4, 110, 76 and 69 table numbers) get a text built from
`pem.fulltext.sections` plus the tables and figures of `<floats-group>` (`pem.completeness.repair_text`). The extractor is called, not
copied; the one addition is the floats-group text, and it is not applied to a record that passes the check. The replacement is accepted only if it
holds at least 90% of the table numbers and is over 200 characters; all four reached 100% (110 of 110, 69 of 69, 76 of 76, 4 of 4). The
original of each is moved to `data_raw/fulltext/text_superseded/<same name>` first and is never overwritten. `data/fulltext/status.csv`
is not edited, so a repaired record keeps the source it had (`epmc_oa` or `pmc`): `outputs/fulltext_completeness.csv` (columns include
the share before and after) is the ONLY record of which texts were repaired, and whoever writes the Methods must take it from there. A
re-run keeps the repaired rows, including when the re-run's own fetch fails (the failure is still named and the run exits 1).

**What was re-read.** Each repaired record was read again by a fresh pair of readers on the complete text and adjudicated by a fresh
adjudicator (17 association rows; for pmid:23936670 three organochlorine odds ratios with confidence intervals read from Table 3, which
the first adjudication had to leave without an estimate; pmid:37508933 gave a null row). The first pass's extraction of these records (and the adjudication notes, including "Table 3 not in the text") is not
patched or deleted; it stays in the audit record next to the superseded text it was made from.

**What this can move, and what it cannot.** Which studies are included, and the number of records in the pool, do not change. The
molecule and estimate content of the four records can: the readers may find molecules and estimates that were in the tables, so
molecule-level counts, direction tallies and the primary measure's input (a gap-list molecule with or without a study) can move, and
the direction tallies can move either way (an added row says whatever its table says; the re-read of pmid:37508933 produced a null row);
the re-read is now done, so this is measured rather than predicted: across the four records the association rows went from 10 to 17 and the rows carrying an estimate from 1 to 3, while the distinct molecules named stayed at FIVE (ddt, dieldrin, endosulfan, hch, heptachlor). What the tables held was not new molecule names but the numbers for molecules the running text already named. pmid:23936670 is a molecule-level Parkinson's case-control study, so its tables feed the primary
measure directly. The check cannot see a table that is an image (the residual above), a table whose numbers are all shorter than four characters,
or a text that holds part of its tables only partly (no repaired or passing record fell between 5.8% and 98.9%); these are limits of a
numeric-token test.


## DEV-12 in full

**What the plan says.** The author check is one hold: 60 association records stratified by layer and 20 papers excluded at full text, seed 27, twelve
fields compared with the key after verification, a field redone when its error rate is strictly above 5% on at least 20 applicable records. It says
that the author is "not asked to settle poisoning records" and that a wrong exclusion is corrected and its reason looked for across all exclusions
with the same code. It does not say what the author sees or how the free-text field is compared.

**Why the first design could not work.** (1) `outcome` is the reader's free text. `pem.check` compares by exact equality, so an independent writer's
sentence would count as an error on almost every record: a false error rate near 100% on one of the twelve fields. (2) The key holds values produced by
code (`molecule` is the registry parent, so p,p'-DDE is `ddt`; `rob_tier` is `checklist` for every biomarker record and `not_assessable` for every
abstract-only paper, otherwise an OHAT tier 1, 2 or 3; `class`, `outcome_group`, `direction`, `comparison` and `effect_measure` are closed lists, and
`effect_measure` can be the word `none`). Nothing told the author, so a faithful author would miss on most records and a field would be redone that was
never wrong. (3) The record id is `paper | pesticide | outcome group`, which hands over the `outcome_group` answer and makes about 8% of the cells
agree by construction, diluting the overall rate. (4) Excel turns a typed date into a date cell; read back it was scored as a disagreement with
nothing flagged.

**What is done.** (a) `outcome` becomes a yes/no verdict on the shown extracted text, key `yes`. (b) Items are numbered in a seeded shuffle (so
position gives nothing away), with the paper and the pesticide as printed as the locator; the real id is only in `outputs/author_check_key.csv`, and
the record's layer is not shown (for a biomarker record it gives away the outcome group and `rob_tier`). The sheet does show `text_read` (full or
abstract_only): it is a retrieval fact, not an extracted value, and `rob_tier` is `not_assessable` by rule for an abstract-only paper, so the author
cannot answer that field without it.
(c) The exclusion sample is drawn from the auditable reasons only; the reason is shown and the matched phrase is not (it adds nothing but anchoring).
(d) The overall error rate is computed on ELEVEN fields where a reader of the plan expects twelve, and the reason is that the plan makes the overall
rate a decision input and not a reported statistic ("if it is strictly above 5% and no field qualifies, every field with at least one
disagreement is redone"): the `outcome` verdict has a key that is `yes` for every record, so it almost never disagrees, and pooled it would dilute the
rate (eleven fields at 5.4% would give 4.95% over twelve and no redo, which is the "agree by construction" problem of (3) again). The overall rate
is therefore over the eleven compared fields (and the fallback is triggered by it); the `outcome` rate is reported beside it on its own `outcome_verdict` row, labelled a
verdict rate, and `outcome` still redoes on its own per-field rule (strictly above 5% with at least 20 applicable records). The two halves differ on purpose: the
overall rate is computed on eleven fields, but the remedy when it fires is the plan's "every field with at least one disagreement", all twelve, `outcome`
included. The computation drops `outcome` because a near-constant key dilutes a rate; that reasoning does not carry over to the remedy, where an author's
"no" on an outcome is a real disagreement, redoing the field costs a re-extraction we can afford, and missing it costs a wrong published value. Where
the two readings differ the one that redoes more is taken. `outcome` also keeps its own per-field rule. (e) Instrument aids that change no score: a `lists` sheet and dropdowns, the conventions in plain words in the instructions, text-formatted answer
cells, and a refusal to score any answer cell that is not text. (f) A wrong exclusion is named with its reason code in
`outputs/author_check_wrong_exclusions.csv`, and the exclusions row of the result carries a count and no rate.

**What this gives up, and what it cannot change.** The verdict on `outcome` has an acquiescence risk (a shown value can invite a yes); it is stated in
the instructions and the paper says so. The printed pesticide name is shown, which gives most of the `molecule` answer away, so that field tests whether
the name was mapped to the right parent and not whether the author can find the active unaided. The same holds for `outcome_group`: hiding the record id
removes the group from the locator, but the extracted outcome text shown for the `outcome` verdict is the text the group was derived from, so that field tests
the mapping from the outcome text to its group, and the instructions say so. The `outcome` rate is a verdict rate and is not
comparable with the other eleven. Papers excluded as duplicate text, text not obtained, or for poisoning are not audited by the author (the first two
cannot be read as the paper; the third is the plan's own instruction), and, as the plan says, nothing audits the title-and-abstract exclusions. What does
not change: seed 27, the 60 and 20, the stratification and its floor of 10, the twelve fields, the key as the value after verification, `n/a` in both as an
agreement, the 5% threshold and the floor of 20 applicable records, and the redo rule.

## DEV-13 in full

**Forty-seven alias rows, and a guard that refuses to write without them.** 18 December 2026. Results seen: yes — all 190
adjudication packs had been returned, which is how the unplaced names were found; no table, figure or count had been computed
from them.

**What happened.** `pem.names.resolve` places a printed pesticide name against the deposited registry tables. Sweeping every
`pesticide_as_named` the adjudicated rows print through it showed 120 distinct strings, of which 43 resolved to `unresolved`.
An unresolved row is not refused by anything in the Phase 1 code: it is written with an empty `active` and an empty `cls`, so
its molecule never reaches the evidence map and the pesticide it names is counted among those with no Indian study.

**What is done.** (a) `data/literature_aliases.csv` gains 44 rows, and 3 more after the re-read of DEV-11's four repaired
texts printed names of their own. (b) `src/09_reconcile.py` gains `check_names_placed`, which raises `ValueError` naming
every string still at level `unresolved` and the papers that print it, before any merged table is written. The three placement
rules, applied without exception: a named isomer resolves to its molecule (gamma-HCH to lindane); a group term resolves to its
class, never to a member ("total OCPs", "organophosphorus pesticide"); a trade name with no verified Indian registration
source resolves to `unspecified`, never guessed. Over the 120 strings, resolution moves from 63 molecule / 8 class / 6
unspecified / 43 unresolved to 90 / 12 / 18 / 0.

**Direction, and what this cannot change.** Every unresolved row inflated `n_no_study`, the primary measure, by hiding a
molecule that an Indian study had in fact examined. The defect therefore ran in the direction of the study's own hypothesis,
and fixing it can only move the headline against that hypothesis or leave it unchanged. No row's include/exclude changes, and
no estimate changes. Each name was placed from the registry and the paper's own words; no placement was chosen for what it
would do to a count, and the three rules are stated here so that every row can be checked against them.

## DEV-14 in full

**The backward-citation round, with two prefilters reported as measured († the topical prefilter's measurement is withdrawn: see the correction under "The two prefilters" and DEV-15).** 18 December 2026. Results seen: yes — the 122 adjudicated-route included studies
(by inference from the count, see the table row for (c) and (d); 129 papers are included in all) and the screening passes were complete, and the prefilters were, as reported then, validated against them († withdrawn for the topical prefilter: its recall was never measured on a reproducible set).

**What the plan asks.** Lines 130-133: "the backward citations of every included study and of the relevant reviews ... their
reference lists are screened for Indian human studies, and the reference lists of the studies found that way are not searched
in turn. 'The relevant reviews' are the three reviews named under 'What had been seen before registration' and any other
review of pesticide exposure and cancer or neurological outcomes that the four searches return."

**The scale problem.** The 115 included studies whose lists were read cite 3,655 references (2,712 unique works) and the relevant reviews cite 10,810, 13,107 unique
in all. Two independent passes over 13,107 records is roughly eight times the screening the registered searches required and
is not possible within this study's budget.

**Coverage of the included studies (corrected 19 December 2026, Task 17).** The plan asks for the backward citations of every included
study; the round did not reach every one, and this entry's earlier wording ("the 121 included studies") counted the wrong set. The
study's included set is 129 papers: 7 that both readers agreed on (they appear in `data/extraction/agreed.csv` and in no adjudication
file) and 122 adjudicated, which is 121 as first returned plus pmid:37508933, whose verdict changed from exclude to include when the
re-read of its repaired full text was merged at read time (`src/15_reread_merge.py`; no returned file was edited; all four re-read
papers are replaced wholesale, 14 rows by 21). Counting the adjudication files alone gives 121 and then 122, each seven short of the
study's 128 and 129. The arm's source list was built from the adjudicated route only. Reference lists were read for 115 of the 129. The
reason for each of the 14 that were not (`outputs/backward_unreached.csv`, computed by `src/14f_backward_coverage.py`):

| papers | reason |
|---|---|
| 7: pmid:11574106, 21992855, 22899726, 24584466, 29027484, 33049096, 33894333 | agreed route; never in the arm's source list; not attempted, and not fetched in Task 17 (a scope decision) |
| 5: pmid:12974465, 1918869, 25101650, 29512547, 7729854 | OpenAlex holds the record with no referenced works (re-queried: 0 for all five) |
| 1: doi:10.21203/rs.3.rs-1341633/v1 (Research Square preprint) | OpenAlex, queried by DOI, returns the published version (pmid:37322018, DOI 10.1038/s41598-023-35552-3), 50 references, identical to the 50 already held for that included paper: 0 new before and after both prefilters. Crossref deposits no references for the preprint |
| 1: title:associationofpesticideusewithcognition...:2024 | no PMID and no DOI, but the registered pool holds its PMCID (PMC11715679); OpenAlex lists it as a conference abstract with no referenced works |

**129 is papers, not studies.** The preprint doi:10.21203/rs.3.rs-1341633/v1 (n = 504, period 2015-2018) and pmid:37322018 (n = 455, 2015-2019)
are two reports of one study: OpenAlex resolves the preprint's DOI to the published version. Both are `include`, both have an empty
`linked_reports`, and they were adjudicated in different batches (`adj_full_01_rows.csv`, `adj_full_12_rows.csv`), so no adjudicator saw
the pair. The pair is recorded as a computed finding in `outputs/included_twin_reports.csv` (`src/14f_backward_coverage.py`) so that
verification and the author hold can see it. `linked_reports` is filled by code at reconciliation (`09_reconcile.py`, on the population
map of `08_population_map.py`), which has not been run, so every included paper's field is empty at this stage and the emptiness alone is
not evidence of a gap; but the two population labels differ ("Subramani South Indian breast cancer patients 2015-2018" and "South Indian
women breast cancer cases and controls 2015-2019"), so the grouping step has to be told. This task set no link and changed no extraction
row. Only the 14 lookups were checked for such twins, so other pairs may exist; if this one is linked the study count is at most 128.

So the backward citations of 115 of 129 included papers were screened (116 if the preprint is read through its published twin, which is
the same study); no included paper's list that exists was left unread except the seven agreed-route papers', whose size is not yet
measured. Every one of these gaps runs in the direction of finding fewer studies, as the rest of this round does.

**The two prefilters, and how they were tested rather than argued.** **† Read the correction under the table before relying on anything in this section about the TOPICAL filter: its validation could not be reproduced and is withdrawn.** A filter is sound here only if it keeps papers of the
kind the study exists to find. The 122 known-included papers (the adjudicated-route includes after the re-read merge: the 121 first returned plus pmid:37508933, a verdict this validation anticipated; the 7 agreed-route includes were not among them, and the validation's own list of papers was not stored, so this is inferred from the count) are exactly that kind — each included as a human study of
pesticide exposure and a cancer or neurological outcome, and treated as a known-positive Indian study (but 28 of the 129 included papers rest on author affiliation alone: see the country paragraph below) — so each candidate filter was, as reported at the time, run against them before use († for the topical filter this is withdrawn; see the correction under the table):

| filter | result as reported on 18 December 2026 on the 122 papers (the country row has since been re-run: see below) | verdict as reported |
|---|---|---|
| country: keep if affiliations name India, or there is no affiliation data | † SUPERSEDED. As reported 18 December 2026: keeps 120 of 120 testable, 0% miss (on an unrecorded list). Re-run 19 December 2026 on the 129 included papers: keeps 129 of 129 (128 on a recorded Indian institution, 1 on absent data, 0 foreign); 28 of the 129 included papers rest on author affiliation alone, so this is a negative result and not an independent validation (below) | accepted on 18 December 2026 † (as reported; the 18 December verdict is superseded, see below) |
| topical: pesticide term AND outcome term in TITLE ONLY | drops 6 of 122, 4.9% miss † (see correction: not reproducible; the registered vocabulary drops 58 of 129 on this test) | rejected † (see correction) |
| topical: pesticide term AND outcome term in TITLE OR ABSTRACT | drops 0 of 122, 0% miss † (see correction: belongs to a filter that cannot now be identified) | accepted † (verdict withdrawn: see correction) |

† The two topical rows are kept as the record of what was reported on 18 December 2026. They are not a validation: see the correction below.

**Correction, 19 December 2026 (Task 19, DEV-15): the two topical rows above cannot be reproduced, under any reading of the registered vocabulary, and the recall of the topical prefilter was never measured on a reproducible set.** The recall of the topical prefilter, the step that dropped 373 candidates, was never measured on a set that can be reproduced, and the earlier 0-of-122 figure belongs to a filter that cannot now be identified. The rows are left as written, because they are what the validation reported. What was found on re-examination (19 December 2026): the rows describe the condition as "pesticide term AND outcome term", and the committed verdicts are much closer to an OR than to an AND (1,044 of the 1,211 `keep_topical` references name only one of the two classes, and 41 name neither; this is an inference from those counts, not a measurement of the original rule, which was lost). More than the operator differs. The 129 included papers were read again, with their stored title and abstract, against the registered vocabulary of `data/search/evidence_map.yaml` (the generic pesticide, cancer, neurological and biomarker terms): title and abstract with AND drops 2 of the 127 that have an abstract (the log says 0 of 122); title only with AND drops 58 of 129 (the log says 6 of 122); title only with OR drops 4 of 129. Fifty-eight against six is not a near miss: the original validation used a different vocabulary as well as a different operator, so "the same vocabulary" names nothing identifiable, and neither row is re-established. The validation's list of papers was not stored either. **The one reproducible figure is that the shipped rule (the registered vocabulary, unedited, as an OR; DEV-15) drops 0 of the 129 included papers (127 tested on a stored abstract, 2 with no abstract kept untested), but that figure is insensitive to removing three of the four term groups, so it would not notice their loss, and the rule keeps 1,219 of the 1,584 testable candidates, so a 0 is close to guaranteed by its permissiveness whatever the vocabulary holds: it is low-power and partly circular, because the 129 were found by searches built on the same vocabulary.** Ablation on the 129 (abstract-less papers kept untested): the full vocabulary drops 0; without the pesticide group 0; without the neurological group 0; without the biomarker group 0; without the cancer group 2; the pesticide group alone drops 2, the cancer group alone 88, the neurological group alone 93 and the biomarker group alone 52. Only the loss of the cancer group shows, and only as 2 papers. The tests that name terms of the vocabulary and compare it with the deposited file, not this figure, are the guard on what the vocabulary holds. The topical prefilter's miss rate, among the 373 candidates it dropped and among the 2,057 candidates in all, is unmeasured; this belongs in the paper's limitations.

**† WITHDRAWN figure (see the correction above and DEV-15): the six-of-122 count, and the six papers named in this paragraph, belong to a title-only filter run that was not reproduced and cannot now be identified; the paragraph is kept as the record of what was reported on 18 December 2026. The conclusion that a title-only condition must not be used stands without it: the registered vocabulary, read as AND on the title alone, drops 58 of the 129 included papers.** The six a title-only condition would have killed [† withdrawn] are the argument against ever using one: "Simple radioactive assay for the
estimation of DNA breaks", "Cytogenetic study of myelodysplastic syndrome from India", "Morbidity profile of communities in
Bhopal city", and three further genotoxicity studies whose titles name neither a pesticide nor an outcome. Four of the six are
genotoxicity papers — the biomarker layer this study was designed to capture. A reference with no affiliation data, no
metadata, or no abstract is carried forward in every case, so missing metadata never silently excludes.

**The country prefilter, re-run on a set that can be named (19 December 2026, Task 19, DEV-15).** The 120-of-120 figure in the table rests on the same unrecorded list as the 122 (see DEV-14: "inferred, not recorded") and is superseded, not withdrawn, because unlike the topical filter this one is still in the repository: `india_signal` and `keep_country` in `src/14g_backward_provenance.py`, which DEV-15 shows reproduce the committed `candidates.csv` exactly on all 2,057 references. It was recomputed on an included set the repository can reproduce: the 129 included papers over both routes, 122 by adjudication (the 121 the adjudicated files include plus pmid:37508933 after the re-read merge flips it to include) and 7 by the readers' agreement (`load_included` and `source_papers`; 128 before the merge). Each paper's OpenAlex record was fetched by the single-entity route on 19 December 2026 and classified exactly as a reference is. The study treats every included paper as an Indian human study, so a sound filter must keep all of them and any drop of a paper with an Indian institution would have been a finding. **That premise rests on less than it sounds, and the check is partly circular.** Of the 129, 95 carry a reader's recorded `yes` on India. The other 34 have a blank `india` cell (the readers declined to assert a place the source does not state): 6 of them are settled by an India term, read as a whole word, in the paper's own title or abstract (1) or by the `India` MeSH descriptor in the PubMed record (5), and **28 of the 129 included papers rest on author affiliation alone** (26 abstract-only, 2 with full text held): nothing in their title, abstract or NLM indexing says where the study was done. The country filter's rule is itself affiliation-based, so for those 28 it keeps a paper because of the very signal that made the paper Indian. This is a second circularity, independent of the one in DEV-15 (the 129 were found by searches built on the same vocabulary the topical filter reads). The 28 was counted on 19 December 2026 from the stored title and abstract and the PubMed MeSH of the 34 (a substring reading gives 27, by matching `goa` inside the word "goal" in pmid:29576811); the permanent per-paper layer that records it is a separate, later task, and until it exists this number is stated here and not pinned to a file. Result: the country filter keeps 129 of 129 included papers (128 by an Indian institution, 1 with no affiliation data, 0 foreign, 0 with no metadata); the one with no affiliation data is pmid:1918869: OpenAlex holds a record for it (`has_metadata` yes) in which no institution carries a country, so the filter carries it forward on absent data by its own no-data rule, not on evidence that it is Indian. So the 129 of 129 is 128 kept on a recorded Indian institution, 1 kept on absent data and 0 foreign. **The check has the power it has: what survives the circularity is a negative result, that no included paper has affiliations that are all outside India.** It shows the rule is not broken (it keeps every Indian-affiliated study), not that the included papers are Indian on evidence independent of the filter, and not that no Indian study is ever affiliated only abroad. The per-paper country codes and signals (codes and a yes/no title flag, no title text) are committed in `outputs/included_country_check.csv`. `tests/test_prefilter_figures_pinned.py` recomputes every signal in that file from its country codes through the filter, on every checkout, and compares this paragraph's numbers with the file; with `data_raw/` present it also checks that the file's papers are the included set. To re-run the fetch (about 5 minutes at one request per second; needs the network and `data_raw/`): `PYTHONPATH=src python src/14g_backward_provenance.py country`. The classification (codes to signal to kept) is reproducible from the committed file alone; the fetch that produced the codes needs a live OpenAlex service, and the file is a snapshot of OpenAlex on 19 December 2026; if a later run differs (DEV-15 notes that the service changes under a committed record), the file is rewritten and this paragraph must be corrected, and the test fails until it is.

**The review-relevance screen.** Of the 493 records that either pass excluded as a review, 156 name no in-scope outcome in
either title or abstract and so cannot be a review of pesticide exposure and cancer or neurological disease; the remaining 337
were screened in one `claude-sonnet-5-5` pass instructed to answer yes when unsure. 95 came out relevant (32%, 26% and 27%
across the three packs; 43 of the 95 taken under the unsure rule). All three reviews the plan names before registration came
out relevant on their merits, which is the check that mattered. Two records the pack builder swept in carry `acute_poisoning`
rather than `review`; both were answered no, so no reference list was opened on their account. One pass, not two, is a real
weakening — but it governs only which reference lists are opened, and a review wrongly called irrelevant costs at most its own
list, which the registered searches and the other 94 lists largely cover.

**The funnel, in numbers.** 13,107 unique references; 2,361 after the country filter; 2,057 not already in the 3,160-record
pool (the other 304 of the 2,361 were); 1,584 with an abstract to test (1,113 from OpenAlex, 471 from PubMed) and 473 without; 373 dropped as not topical; 1,684
to screen, 1,652 after de-duplication by key. Both passes covered the same 1,652 ids with none missing on either side:
agreement 1,585 of 1,652 (95.94%), Cohen's kappa 0.746, 111 kept by both, 20 by pass 1 alone, 47 by pass 2 alone, and **178
records to full text** under the plan's own rule that a record goes forward if either pass keeps it.

**Two vocabulary additions, handled as DEV-4 handled the first.** Both passes independently found that the frozen nine reason
codes have no word for a record whose exposure is not a pesticide, and none for a record with no human participants — both
certain to appear in a pool drawn from reference lists. At collection, `no_pesticide_exposure` is carried by
`out_of_scope_outcome` and `not_human_study` by `animal_or_in_vitro`, with the reader's own word kept as the note. No reader's
decision file is edited; the readers' raw files remain the audit record. A human-milk or urine residue survey has human
participants and is `out_of_scope_outcome`, not `animal_or_in_vitro`.

**Incomplete supplied text.** Of 1,211 pooled abstracts, 48 (4.0%) lack sentence-final punctuation and may have been truncated
at source; 33 of those have PMIDs and none would gain text from PubMed, and several are false positives. Any record whose
abstract is detectably cut AND which both passes excluded is sent to full text anyway and logged as screened on incomplete
text, so no record is excluded on a text we know to be partial.

**What this cannot change.** The round is one deep, as the plan requires: the reference lists of records found this way are not
searched in turn. Every narrowing runs in the direction of finding fewer studies, which inflates `n_no_study` and so favours
the study's own hypothesis; none can manufacture an included study that does not exist. The two prefilters are the only steps
whose design saw the included set, and both were reported as measured against it rather than reasoned about [† withdrawn for the topical prefilter: its recall was never measured on a reproducible set (see the correction under "The two prefilters" and DEV-15); the one reproducible figure, that the shipped rule drops 0 of the 129 included papers, is insensitive to the loss of three of the four term groups and near-guaranteed by the rule's permissiveness, so it does not validate the filter].

**The arm is its own table.** The 178 records are written to `data/search/records_backward.csv` (the ten pool columns, `sources` =
`backward`), not appended to `data/search/records.csv`: that file holds the 3,160 records of the four registered searches and the hand
search, its count is pinned in tests and in Fig. 1, and appending would restate the registered-search accounting. The build refuses an
arm record that shares a key, a PMID or a DOI with the registered pool, and `outputs/backward_log.csv` carries every funnel stage
computed from the data and checked against the figures above (a difference stops the build). Journal, language, PMC id and
publication types were then fetched from PubMed by PMID and from Crossref by DOI; a field no service returned stays empty. The arm's
`pub_types` keeps the OpenAlex type that screening read, with the fetched types appended.

**One wholly empty record.** One kept record (dedupe key `title::`) has no title, no year, no PMID and no DOI: an OpenAlex
`no_metadata` reference that both readers included under the cannot-judge rule. It is not deleted, because the identification count
owns every reference the sources returned. It is marked in code (`pem.backward`), has its own computed row in the log
(`kept_without_any_metadata`, 1; the other 15 records with no identifier have a title and are `kept_no_identifier_with_title`), and a guard refuses it by name at retrieval: `pem.backward.refuse_if_unretrievable` raises for it, and `src/06_fulltext.py` calls the guard before any service is asked and records it as `refused_no_metadata` (status `not_obtained_text`, no abstract), without looking for a file under its sanitised key, because a search or join on an empty title would match an arbitrary record. The guard refused exactly this one record on the live retrieval of the arm on 19 December 2026 (`data/fulltext/status_backward.csv`: one `refused_no_metadata` row among 178), and nothing else. `06_fulltext.load_kept` reads the registered pool by default; the arm is read with `--arm` from `data/search/records_backward.csv` into its own status file, so the registered `data/fulltext/status.csv` (235 rows, a completed stage) is untouched (SHA-256 fb7ee7fb00b9bac574e6a7ad6f04eb5d2e0f3f6e88c8e184341d0c8a4bf65b11 before and after). On the registered pool the guard refuses nothing: none of the 235 kept records is wholly blank (two have no PMID and no DOI, but both have a title and are retrieved as before). The guard judges a record's title, year, PMID and DOI together (`load_kept` carries title and year), so it is the ONLY record refused; the 15 title-only arm records are searched by title (`pem.titlelookup`: Europe PMC search, then OpenAlex, an exact title and a year within one, one paper only). The empty record cannot be retrieved, and no claim in this study may rest on it.

**Full-text retrieval of the arm (19 December 2026).** The same three sources in the same order as the registered pool (Europe PMC, PubMed Central, an OpenAlex open-access PDF), the same rules, no fourth source, no author retrieval; output in `data/fulltext/status_backward.csv`. Of 178: 15 full text (8 from PubMed Central, 7 from OpenAlex open-access PDFs), 76 `abstract_only`, 86 abstract-less `not_obtained_text` plus the refused record (87 `not_obtained_text` in all), so 162 records (the 163 without text, less the wholly empty record on which no claim may rest) are extracted from their abstract or title alone and their molecule counts are lower bounds (plan lines 201-205). The 15 title-only records: the title search found no paper with an identifier to fetch by (`data/fulltext/title_resolution_backward.csv` is empty), so they stay abstract-only or without text. **Europe PMC's full-text endpoint was not available for this run, and the run is a deviation in availability, not in method.** Europe PMC's `fullTextXML` had been answering HTTP 500 with an HTML error page (about 19.6 kB, which contains the characters `<body`) since 18 December. The control request (a known open-access PMCID, accepted only if the reply parses as a JATS `article` with a `body` element, not by searching the text for `<body`) answered 200 on the three occasions it was made at the start of a run on 19 December and failed ("HTTP 500, control failed") part-way through the run each time, so the service was flapping; the last control (02:47 IST, PMC2927996, HTTP 200, 121,834 bytes) is on file in `data/fulltext/epmc_control_backward.csv` with the operator's declaration `forced = True`: the run was declared Europe-PMC-down and asked PubMed Central (efetch, by PMCID) and OpenAlex only. No record was marked absent on the word of a Europe PMC call made during the outage. The 19 arm records with a PMCID were all asked of PubMed Central: 8 returned full text; 11 returned the publisher restriction ("The publisher of this article does not allow downloading of the full text in XML form"). Of those 11, four (PMC1009649, PMC1757779, PMC2060557, PMC2070023) fall in no range file of the open-access subset's mirror listing (`https://ftp.ebi.ac.uk/pub/databases/pmc/oa/`), so Europe PMC would not have served them either: they are plain absences (`not_obtained`) and owe nothing. Seven (PMC2366574, PMC7682268, PMC7681602, PMC3013482, PMC3453870, PMC2481028, PMC2475895) are in the subset and are recorded `epmc_unavailable`: a **top-up run is owed** when the REST endpoint recovers (`06_fulltext.py --arm`, which retries every record without text). The bulk mirror was NOT used for any record: those seven need six range files (about 357 MB: PMC2360001_PMC2368765 80M, PMC7680004_PMC7690000 138M, PMC3010001_PMC3019986 77M, PMC3450177_PMC3460000 39M, PMC2480478_PMC2488960 14M, PMC2470208_PMC2479883 8.6M), more than the three files the controller allowed, so they remain abstract-only until the top-up. The protocol's source list and order are unchanged. A later run decides a Europe PMC or PubMed Central 5xx by a control made at that moment (a control that passed earlier is never reused) and ends with one. A record whose 5xx was believed to be its own is written `<service>_unavailable` (owed) at once and promoted to its settled absence `<service>_5xx_record_level` only if that end control passes, so a run that dies first (an interrupt, a crash, the service going down) leaves the record owed, not absent; a PubMed Central 5xx for a record Europe PMC was skipped for is owed too. Every control verdict (start, per-5xx, end) is appended to `data/fulltext/epmc_control_backward.csv` with its timestamp, HTTP status, byte count and stage; `--arm` without `--epmc-down` stops if the start control fails. A stage that reads `data/fulltext/status_backward.csv` does so through `pem.armgate.read_arm_status`, which refuses while any record is owed (or `retrieval_failed`) unless the caller asks to carry the `owed_top_up` flag forward. The deposited `pem.fulltext.fetch` keeps its substring check for an accepted text (`"<body" in xml`); the arm path does not rely on it for any decision about a service (the control and the outage handling use `has_jats_body`, which parses). The retrieval counts are computed from the status file into `outputs/backward_log.csv` (`src/14e_backward_fulltext_log.py`), including `fulltext_owed_top_up` (7).

**Retraction vocabulary.** The arm's retraction check (`src/14c_backward_retractions.py`) runs through `src/05_retractions.py` and
uses the deposited verdict words: a record with no PMID and no DOI (16 of 178) is `unreachable` with source `no_identifier`, exactly
as in the registered pool's `outputs/retractions.csv`. `09_reconcile` and `pem.prisma` count the unreachable line from the verdict
`unreachable` alone, so a different word would drop these records from the PRISMA flow. The log counts the 16 apart from any record
whose service failed (`retraction_unreachable_no_identifier` 16, `retraction_unreachable_service_failed` 0). Result on 2026-12-19:
162 not retracted, 0 retracted, 16 unreachable (no identifier).
