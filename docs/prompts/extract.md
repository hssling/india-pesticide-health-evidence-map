# Full-text eligibility and extraction: pesticide exposure and cancer or neurological disease in India (study 27)

Models: primary reader `claude-sonnet-5-5`; independent second reader `claude-haiku-5-5` (neither sees the other's
rows). Disagreements go to `docs/prompts/adjudicate.md`.

You read the full texts in one batch file. Each paper starts with a line `### <paper key>` and a line `fulltext:
full` or `fulltext: abstract_only` (open full text could not be found: you have only the abstract). Texts from PDFs may
have broken lines, headers and footers; tables may be flattened: read them carefully. A paper may be in any language:
read it as written, record the language, and never exclude on language. Use only what the paper reports. Do not guess a
value; leave it empty. Describe findings as the paper's reported associations; do not infer anything the authors do not
report.

## 1. One `paper` row per paper (`row_type` = `paper`)

Fill the paper-level columns (the association columns stay empty):

| column | value |
|---|---|
| language | the paper's language (e.g. English, Hindi, Marathi) |
| report_type | `full_paper`, `preprint`, `short_report` (letter, brief communication), `conference_abstract` |
| fulltext_status | `full` or `abstract_only`, as the batch file states |
| population | a short label for the study population, the same label for every paper you see from that population: first author's surname, place and recruitment years of the earliest report (e.g. `Panda Kerala sprayers 2008-2010`) |
| india | yes / no: the people studied live in India |
| diaspora | yes if people of Indian origin living outside India, else no |
| human | yes / no (no for animal, cell or laboratory studies) |
| review | yes for a review, editorial, guideline or commentary |
| multi_country | yes if people from more than one country; then india_separable yes if Indian results are given separately |
| design | the design as the paper words it |
| design_group | `cohort`, `case_control`, `cross_sectional`, `ecological`, `case_report` or `case_series` |
| comparison | yes if there is an unexposed group, an exposure gradient, or controls; no if the paper says there is none or the full text shows none; `unclear` only when `fulltext_status` is `abstract_only` and the abstract is silent about a comparison |
| state, period | State(s) in full (several separated by `;`); years of data collection (start year if a range) |
| n_total | people studied (cases plus controls, or exposed plus unexposed) |
| exposure | the exposure as described (who, how long, what) |
| exposure_route | `occupational`, `residential`, `dietary` or `mixed` (empty if not stated) |
| exposure_method | `job_title`, `questionnaire`, `records`, `environmental_measure`, `biomonitoring` or `mixed` |
| outcome | the outcome(s) as described |
| layer | `main` if any outcome is a disease or a measured function (even if markers are reported as well); `biomarker` if only genotoxicity or cholinesterase markers |
| eligibility, reason | `include` or `exclude`, and for an exclusion one of: not_india, diaspora, india_not_separable, animal_or_in_vitro, review, acute_poisoning, poisoning_sequelae, out_of_scope_outcome, no_comparison, duplicate_text, not_obtained_text (the text is not the paper) |
| rob_confounding, rob_exposure, rob_outcome | for an included `main` paper with `fulltext_status` full: `definitely_low`, `probably_low`, `probably_high` or `definitely_high` (rules in `docs/EXTRACTION_FORM.md`); empty otherwise |
| bm_comparison, bm_lab_blinded, bm_n_adequate, bm_smoking_age | for a `biomarker` paper: yes / no / unclear |
| linked_reports | leave empty: the code fills it |

**Include** a paper on people living in India with a repeated or chronic pesticide exposure, a comparison, and an
outcome in scope. **Exclude** acute poisoning (the exposure or the outcome) and survivors of poisoning with their later
outcomes (delayed neuropathy, cognitive deficit after poisoning). People with repeated occupational exposure stay in
whenever they were tested, including during or just after the spraying season. Psychiatric, reproductive and endocrine
outcomes are out of scope; a paper that also reports an in-scope outcome stays in, and you extract only the in-scope
outcomes. A paper that reports both a disease or function outcome and a genotoxicity or cholinesterase marker is
extracted for both: write association rows for the markers too (`outcome_group` `genotoxicity` or `cholinesterase`).
Ecological studies are included, as their own design group: exposure and outcome are both measured only for areas or
groups; exposed and unexposed villages with individual-level outcome data are not ecological. If a text describes
"chronic poisoning" or "intoxication" in repeatedly exposed people who were tested, write the paper as included and
say so in `notes`; code will route any poisoning wording to adjudication in any case.

## 2. One `association` row per pesticide x outcome group (only for an included paper)

An association row is one pesticide (a molecule, or a class, or "pesticides" unspecified) x one outcome group, for the
paper's main reported estimate. **A paper "names" a molecule only when the molecule is an analysed exposure with a
reported result** (an estimate or a stated finding for it). If a paper measures many residues but reports a result only
for their sum (total HCH, total DDT, "organochlorine residues"), write one row for the sum under the name the paper
uses for it (`level` `molecule` for a total of one parent's metabolites or isomers, otherwise `class`), and do not write a
row for each constituent. If the paper reports several sites or tests in one group, write one row with the sites
or tests listed in `outcome_text`, and the estimate the paper itself gives for the group (if it gives none, the
highest-level estimate it reports, and say which in `notes`).

| column | value |
|---|---|
| paper, row_type | the paper key from the `###` line; `association` |
| pesticide_as_named | the name exactly as printed (`endosulfan`, `organochlorines`, `pesticides`); metabolites and isomers as printed (`p,p'-DDE`, `beta-HCH`): the code maps them to the parent |
| active, cls | leave empty: the code fills them from `pesticide_as_named` |
| level | `molecule` if a single named active, metabolite or isomer; `class` if a chemical class only; `unspecified` if "pesticides", "agrochemicals" or similar. Give your best reading: the code overwrites it with the value from `pem.names.resolve` |
| outcome_text | the outcome as printed |
| outcome_group | `haem_cancer`, `breast_cancer`, `other_solid_cancer`, `childhood_cancer`, `parkinson`, `dementia_cognitive`, `mnd`, `neuropathy`, `neurodevelopment` or `adult_function`; for the biomarker layer `genotoxicity` or `cholinesterase`. Childhood cancer takes precedence over a site group |
| effect_measure | OR, RR, HR, IRR, PR, SMR, mean_difference, correlation, beta, prevalence_difference, none (as printed) |
| estimate, ci_low, ci_high | numbers as printed (do not recompute); empty if not given |
| direction | the paper's reported finding, decided by the rule below: `positive` (higher frequency or worse function in the exposed or higher-exposure group), `null` (no difference or no association), `inverse` (lower frequency or better function in the exposed), `mixed` (different directions across the sites or tests you pooled in this row), `not_reported` (no estimate or finding for this exposure and outcome) |
| direction_rule | which rule decided `direction`: `interval`, `authors` or `not_applicable` (see below) |
| notes | anything needed to read the row (one short sentence) |

**How `direction` is decided, and `direction_rule`.** Where the paper prints a confidence interval for the estimate (both
`ci_low` and `ci_high`), the confidence interval decides, and `direction_rule` is `interval`: `positive` or `inverse` if
the interval excludes the no-difference value (1 for a ratio, 0 for a difference, correlation or coefficient), on the
side of higher frequency or worse function (`positive`) or lower frequency or better function (`inverse`), and `null` if
the interval contains it. The interval decides even when it conflicts with the authors' wording: a paper that says "no
significant association" but prints an interval that excludes no difference is `positive` (or `inverse`), and a paper
that says "significant" but prints an interval that contains it is `null`. Where the paper prints no interval, the
authors' stated significance decides, and `direction_rule` is `authors`: `positive` or `inverse` if they report the
difference as significant or as an association (by the direction of the estimate or finding), `null` if they report no
significant difference or no association. `not_applicable` is for `not_reported` and `mixed` rows only. A p-value we
compute ourselves is never used, and the interval is never recomputed: only one the paper prints counts.

Leave the paper-only columns empty on association rows, and the association columns empty on the paper row. When an
exposure is measured as a metabolite (p,p'-DDE, 3-PBA, dialkyl phosphates), name the metabolite in
`pesticide_as_named` and set `level` to `molecule` if it identifies a single parent, `class` if it identifies only a
class.

## Output

A CSV file with exactly this header, then the paper row and association rows of every paper in batch order:

```
paper,row_type,language,report_type,fulltext_status,population,india,diaspora,human,review,multi_country,india_separable,design,design_group,comparison,state,period,n_total,exposure,exposure_route,exposure_method,outcome,layer,eligibility,reason,rob_confounding,rob_exposure,rob_outcome,bm_comparison,bm_lab_blinded,bm_n_adequate,bm_smoking_age,linked_reports,pesticide_as_named,active,cls,level,outcome_text,outcome_group,effect_measure,estimate,ci_low,ci_high,direction,direction_rule,notes
```

Quote any cell that contains a comma. Every paper in the batch has exactly one paper row.
