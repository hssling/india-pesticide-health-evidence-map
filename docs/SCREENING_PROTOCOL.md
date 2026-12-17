# Screening protocol (evidence map of Indian studies of pesticide exposure and cancer or neurological disease)

Fixed before any search. Rules in code: `src/pem/evidence.py`; queries `data/search/evidence_map.yaml` and
`src/pem/queries.py`; record handling `src/pem/search.py`, `src/pem/screen.py`, `src/pem/review.py`. Prompts:
`docs/prompts/`. Reporting follows PRISMA 2020.

1. **Records.** The four searches (main and biomarker, PubMed and Europe PMC; `data/search/evidence_map.yaml`) have no
   language filter. Three more sources are standard, not conditional:
   - the hand search: every issue of the *Indian Journal of Occupational and Environmental Medicine*, *Indian Journal of
     Medical Research*, *Indian Journal of Community Medicine*, *Asian Pacific Journal of Cancer Prevention* and
     *Neurology India* (ISSNs in the YAML, with where each was read) is checked for records the searches missed;
   - the backward citations of every included study (its reference list, screened for Indian human studies);
   - the reference lists of relevant reviews, which are themselves excluded as `review`.
   All records are merged on PMID, DOI, or title and year (`pem.search.dedupe`).
2. **Language.** There is no language restriction. The language of every record is recorded. A record not in English is
   read as written (the model translates it for its own reading), and the PRISMA flow reports how many records were not
   in English at each stage. Language is never a reason to exclude (there is no language reason code).
3. **Title and abstract.** Two independent passes, neither seeing the other's decisions: `claude-sonnet-5-5` (primary
   reader) and `claude-haiku-5-5` (second reader), with `docs/prompts/ta_screen.md`. A record is kept for full text if
   either pass keeps it (`pem.review.ta_keep`).
4. **Full text.** Open full text is sought through Europe PMC, PubMed Central and Unpaywall. There is no author
   retrieval of paywalled papers. A record with no open full text is read from its abstract only: it is extracted from
   the abstract, kept in the counts, rated "risk of bias not assessable" (`not_assessable`), and shown as its own box in
   the PRISMA flow. A record whose text is not the paper at all (a title page) is listed as "full text not obtained",
   never judged from its title.
5. **Eligibility and extraction.** The same two passes read each text with `docs/prompts/extract.md`; disagreements are
   settled by reading the text again with both readings shown (`docs/prompts/adjudicate.md`, `claude-sonnet-5-5`), and the
   choice and its reason are logged. The rules the readers' answers go through are in `pem.evidence.eligible`.
6. **Include** (reason code `include`; `eligible` returns the layer):
   - people living in India, or Indian results reported separately in a multi-country study;
   - a chronic or repeated pesticide exposure: occupational (farm work, spraying, manufacture, retail), residential or
     proximity, dietary, or measured in body fluids or tissue;
   - a cohort, a case-control study, a cross-sectional study with an unexposed group or an exposure gradient, or an
     ecological study (its own design group, never counted as association evidence);
   - an outcome in one of the ten groups (disease or measured function; main layer), or a genotoxicity or
     cholinesterase biomarker (biomarker layer, counted apart, never added to the main counts). A study with both kinds
     of outcome is in the main layer, and its biomarker outcomes are not extracted.
   People with repeated occupational exposure stay in whenever they were tested, including during or just after the
   spraying season.
7. **Exclude**, with one reason code each (checked in this order):
   - `diaspora` people of Indian origin living outside India;
   - `not_india` and `india_not_separable` no people living in India, or Indian results not given separately;
   - `animal_or_in_vitro`; `review` (the primary studies of a review are screened on their own);
   - `acute_poisoning` acute pesticide poisoning, as exposure or outcome;
   - `poisoning_sequelae` survivors of poisoning, and their long-term outcomes (delayed neuropathy, cognitive deficit
     after poisoning), excluded with acute poisoning (author's decision, 17 Dec 2026);
   - `out_of_scope_outcome` an outcome named as psychiatric (depression, anxiety, suicide), reproductive or endocrine;
   - `no_comparison` a case report, a case series without comparison, or a cohort or cross-sectional study with no
     comparison group or gradient.
   Two codes are not exclusions: `outcome_unclassified` (an outcome the rules cannot place, or none given) and
   `india_separability_unclear` (a multi-country paper with no answer on separable Indian results). The study is kept
   and goes to adjudication; only an outcome named as psychiatric, reproductive or endocrine is `out_of_scope_outcome`.
   Poisoning and suicide are never search terms; those records are met at screening and excluded here.
8. **Study and association record.** A study is one population; its papers are linked, with the most complete report as
   primary (`pem.evidence.link_reports`). An association record is one study x pesticide x outcome group. Tables report
   studies and records side by side.
9. **Risk of bias** (`pem.evidence.ohat_tier`, rule and source in `docs/EXTRACTION_FORM.md`): main layer by the OHAT/NTP
   tiers on three key domains; biomarker layer by a four-item checklist, reported as items and not combined into a
   tier; abstract-only records `not_assessable`.
10. **Checking.** Every extracted estimate and direction gets a full second-model verification pass
    (`docs/prompts/verify.md`, `claude-sonnet-5-5` in a session that took no part in extraction). The author then
    checks a random 60 records, stratified by layer; an error rate above 5% means a targeted redo of the affected field.
