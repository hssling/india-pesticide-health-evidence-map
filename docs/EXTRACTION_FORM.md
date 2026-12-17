# Extraction form

One CSV, two kinds of row: a `paper` row (study-level fields) and one `association` row per pesticide x outcome group,
with the columns in `pem.evidence.EXTRACT_COLUMNS` (the header of `docs/prompts/extract.md` is the same list; a test
compares them). Two independent passes read every text; `pem.review.reconcile` finds disagreements.

## Paper row

| Field | Content |
|---|---|
| `paper` | record key (PMID, DOI or title-year) |
| `row_type` | `paper` |
| `language` | language of the paper; recorded, never a reason to exclude |
| `report_type` | `full_paper`, `preprint`, `short_report`, `conference_abstract` (`pem.evidence.link_reports` ranks them in this order) |
| `fulltext_status` | `full` or `abstract_only` (no open full text; extracted from the abstract and rated `not_assessable`) |
| `population` | label of the study population, the same for every paper from it (first author, place, years of the earliest report) |
| `india`, `diaspora`, `human`, `review` | yes / no |
| `multi_country`, `india_separable` | yes / no; Indian results must be separable |
| `design` | design as the paper words it |
| `design_group` | `cohort`, `case_control`, `cross_sectional`, `ecological`, `case_report`, `case_series` (the last two are always excluded). `ecological` means exposure and outcome are both measured only for areas or groups (a village, district or State), never for individuals; a comparison of exposed and unexposed villages with individual-level outcome data is `cross_sectional` or `case_control` |
| `comparison` | yes if an unexposed group, an exposure gradient or controls; no if the paper says there is none; `unclear` only for an `abstract_only` paper whose abstract is silent (the record then goes to adjudication as `comparison_not_stated`, never to `no_comparison`) |
| `state`, `period` | State(s) in full, several separated by `;`; years of data collection |
| `n_total` | people studied |
| `exposure` | exposure as described |
| `exposure_route` | `occupational`, `residential`, `dietary`, `mixed` |
| `exposure_method` | `job_title`, `questionnaire`, `records`, `environmental_measure`, `biomonitoring`, `mixed` |
| `outcome` | outcomes as described |
| `layer` | `main` (any disease or measured-function outcome, whatever else is reported) or `biomarker` (genotoxicity or cholinesterase only). A `main` paper that also reports a genotoxicity or cholinesterase outcome gets association rows for those outcomes too (`outcome_group` `genotoxicity` or `cholinesterase`); the record layer follows the outcome group (`pem.evidence.record_layer`) |
| `eligibility`, `reason` | include or exclude, with the reason code of `docs/SCREENING_PROTOCOL.md` |
| `rob_confounding`, `rob_exposure`, `rob_outcome` | OHAT ratings of the three key domains (below) |
| `bm_comparison`, `bm_lab_blinded`, `bm_n_adequate`, `bm_smoking_age` | biomarker checklist, yes / no / unclear |
| `linked_reports` | filled by `link_reports` (the other papers of the same population), never by a reader |

## Association row

| Field | Content |
|---|---|
| `pesticide_as_named` | name as printed; `active`, `cls` and `level` follow from it through `pem.names.resolve` |
| `active`, `cls` | filled by the code, not the readers |
| `level` | written by the code (`pem.names.resolve`), which replaces the reader's value: `molecule` (an active, a metabolite or an isomer, mapped to its parent; lindane stays its own molecule), `class`, or `unspecified` ("pesticides", "agrochemicals": counts in the map, never for a molecule or class) |
| `outcome_text` | the outcome(s) as printed; several sites of one group in one row, listed |
| `outcome_group` | main layer: `haem_cancer`, `breast_cancer`, `other_solid_cancer`, `childhood_cancer` (takes precedence over a site group), `parkinson`, `dementia_cognitive`, `mnd`, `neuropathy`, `neurodevelopment`, `adult_function`. Biomarker layer: `genotoxicity` or `cholinesterase` (`pem.evidence.outcome_group` returns None for these) |
| `effect_measure`, `estimate`, `ci_low`, `ci_high` | as printed, never recomputed; the verification pass compares them to the paper |
| `direction` | the paper's reported finding: `positive`, `null`, `inverse`, `mixed`, `not_reported`, decided by the rule in `direction_rule`: where the paper prints a confidence interval, the confidence interval decides (even against the authors' wording, so "no significant association" with an interval that excludes no difference is `positive` or `inverse`); where it prints none, the authors' stated significance decides |
| `direction_rule` | which rule decided `direction`: `interval` (both `ci_low` and `ci_high` given), `authors` (no interval printed) or `not_applicable` (`not_reported` and `mixed` rows only); `pem.evidence.direction_rule_problem` checks a row for consistency |
| `notes` | one short sentence |

## Risk of bias (main layer)

The tool is the OHAT/NTP risk-of-bias approach for human observational studies. Source: NTP OHAT, *Handbook for
Conducting a Literature-Based Health Assessment Using OHAT Approach for Systematic Review and Evidence Integration*
(4 March 2019; archived in `data_raw/sources/ohat_rob_handbook.pdf`, hash in `data/source_register.csv`), Table 6
"Example of Approach for Determining Tiers of Study Quality for Individual Observational Studies", printed p. 39 (PDF
p. 44), with the discussion of key elements on printed p. 38 (PDF p. 43) and the response options on printed p. 36 (PDF p. 41), which are: definitely low (direct evidence of low risk-of-bias practices), probably low (indirect evidence, or deviations that would not appreciably bias results), probably high (indirect evidence of high risk-of-bias practices, or insufficient information), definitely high (direct evidence of high risk-of-bias practices).

Three key items, each rated `definitely_low`, `probably_low`, `probably_high` or `definitely_high` (the handbook's ++,
+, -, --):

- `rob_confounding`: does the study design or analysis account for important confounding and modifying variables
  (age, sex, smoking, alcohol, other occupational exposures, socioeconomic position)?
- `rob_exposure`: can we be confident in the exposure characterisation (a job title alone, or recall, is weaker than
  records, environmental or biological measurement)?
- `rob_outcome`: can we be confident in the outcome assessment (standard diagnostic criteria, registry or clinical
  confirmation, a validated test, assessors unaware of exposure, against self-report)?

The handbook's tiers (Table 6): tier 1, "definitely low" or "probably low" for the key items and for most other
applicable items; tier 3, "definitely high" or "probably high" for the key items and for most other applicable items;
tier 2, neither. Page 38 adds that the approach "favors inclusion of studies unless they are problematic in multiple key
aspects".

**What `pem.evidence.ohat_tier` implements, and where it departs from the handbook.** The map rates only the three key
items, so "most other applicable items" cannot be applied. The function therefore reads the key items alone:
- tier `1`: all three low (definitely or probably);
- tier `3`: any one key item definitely high, or at least two key items high (probably or definitely);
- tier `2`: everything else, including a single probably-high item;
- `not_assessable`: `fulltext_status` is `abstract_only`, whatever the ratings.
No study is excluded for its tier; the tier is reported with each association record (`rob_tier`) and the counts are
shown by tier. Tier 1 also departs from Table 6, which asks for low risk on "most other applicable items" as well; with only three
domains rated that condition is unavailable, so tier 1 is all three key items low. Tier 3 departs too: a single
definitely-high key item makes tier 3, because no other items are rated. Both are recorded for the analysis plan as
deviations from Table 6.

**Biomarker layer.** A four-item checklist (`bm_comparison`: a comparison group; `bm_lab_blinded`: laboratory blind to
exposure group; `bm_n_adequate`: sample size stated and adequate; `bm_smoking_age`: smoking and age controlled or
matched), reported item by item and not combined into a tier; `rob_tier` is `checklist` for these records.
