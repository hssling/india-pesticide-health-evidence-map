# Analysis plan: pesticide exposure and cancer or neurological disease in India, an evidence map linked to the pesticide register (v1.0)

Study 27. Single author: Siddalingaiah H S (ORCID 0000-0002-4771-8285). This plan is deposited on Zenodo before:
- any literature search is run;
- any record is screened or read;
- the study-to-register and register-to-study tables are computed from literature records.

The design was approved on 17 December 2026. Rules that are already in code are named by function. Changes after
deposit are logged in `docs/DEVIATIONS.md`, with the date and a "results seen (yes/no)" entry. The section "What had
been seen before registration" says what the author knew when this plan was frozen.

The study describes evidence. It pools nothing, makes no causal claim for India, and runs no ecological analysis. Public
data only: ethics approval is not applicable. Screening, extraction and verification are done by named language models
(below), checked by the author; the paper says so in its AI-use statement.

**Wording.** Findings are written as "studied", "reported association", "registered" and "banned". The word "causes" is
never used for a reported association. Register counts are never described as the exposure of the Indian population. A
reported association is what a paper states, tabulated as printed.

Page numbers in this plan and in the data files are PDF page numbers unless "printed" is stated.

## Questions

1. What Indian epidemiological studies have examined chronic pesticide exposure and cancer, Parkinson's disease or
   other neurological or neurodevelopmental disease, or measured neurological function? Describe them by design,
   outcome, exposure route, exposure-assessment method, State, period and risk of bias.
2. Which pesticides (molecule or class) do they name, and what associations do they report (direction and estimate,
   as reported)?
3. **Studies to register.** For each pesticide named in an included study: what is its status in India today
   (registered, restricted, banned, withdrawn, refused, never registered)? How many registered food crops does it
   have, how many food pairs lack a residue limit (study 24), and what is its hazard (study 25 tier, or the published
   classifications where study 25 did not grade it)?
4. **Register to studies.** For each pesticide registered on food crops with at least one food pair without a residue
   limit and in study 25 tier 3 (and, in a supplement, tier 2): how many Indian human studies exist, in the main
   analysis and in the biomarker layer, including zero?
5. **Biomarker layer.** What Indian studies have compared genotoxicity or cholinesterase markers between
   pesticide-exposed and unexposed people, and which pesticides do they name? This layer is reported apart and is
   never added to the main counts.

## Scope

- **Main analysis: disease plus measured function.**
  - Diagnosed disease: cancers of any site (including childhood cancers), Parkinson's disease and parkinsonism,
    dementia and Alzheimer's disease, motor neurone disease, chronic peripheral neuropathy, and neurodevelopmental
    disorders (autism, ADHD, intellectual disability).
  - Measured function: standardised cognitive, neurobehavioural or neurodevelopmental test scores, and nerve-conduction
    or other objective neurological measures.
- **Separate layer: biomarkers.** Genotoxicity (micronucleus, comet assay, chromosomal aberrations, sister-chromatid
  exchange) and cholinesterase activity (AChE, BChE).
- **Linkage in both directions** (questions 3 and 4).
- **Outcome groups** (`pem.evidence.OUTCOME_GROUPS`; the rules test them in the order given here for each family):
  - cancer: `haem_cancer` (leukaemia, lymphoma, myeloma and other blood cancers), `breast_cancer`,
    `other_solid_cancer` (all other sites, grouped by organ system in the tables), `childhood_cancer` (any cancer
    described as in children, infants, adolescents or paediatric patients, or under 15, or a tumour that occurs only in
    children such as neuroblastoma; it takes precedence over the site groups);
  - neurological: `parkinson` (Parkinson's disease and parkinsonism), `mnd` (motor neurone disease),
    `neurodevelopment` (neurodevelopmental disorders and test scores in children), `neuropathy` (chronic peripheral
    neuropathy), `dementia_cognitive` (dementia, Alzheimer's disease, cognitive impairment), `adult_function`
    (measured function in adults, and generic neurological outcomes; see "Deviations and adaptations");
  - biomarker layer: `genotoxicity` and `cholinesterase`. `pem.evidence.outcome_group` returns None for these two;
    the extraction records them as the marker family.

  A study reporting several sites gives one association record per outcome group, with the sites listed.

## Non-goals and anti-goals

- No meta-analysis and no pooled estimate. Designs, exposures and outcomes are too heterogeneous, and the map
  describes the evidence rather than estimating an effect. Effect estimates are tabulated as reported.
- No causal claim for India, and no ecological analysis of exposure against disease burden.
- No acute poisoning outcomes, and no long-term outcomes of survivors of poisoning.
- No psychiatric outcomes (depression, anxiety, suicide), and no reproductive or endocrine outcomes.
- No global review and no new hazard classification. Hazard comes from study 25's tiers or, for a molecule study 25
  did not grade, from published classifications read as they stand (see "Hazard").
- **Anti-goal 1.** An absence of Indian evidence for a pesticide is a gap in knowledge, never evidence of safety. The
  register-to-studies table (Table 3) always shows the hazard classification beside the study count, and the text says
  so wherever a zero is reported.
- **Anti-goal 2.** Evidence on a banned or withdrawn pesticide is not presented as evidence of current risk. Every
  pesticide is shown with its status in India today, and Fig. 3 reports where the Indian evidence sits by that status.

## Inputs

Each input is archived with its address, access date and SHA-256 hash (`data/source_register.csv`,
`data/pinned/MANIFEST.csv`). Third-party documents are not redistributed.

- **Literature.** PubMed and Europe PMC (with preprints), from inception to the search date, in any language. The four
  searches are in `data/search/evidence_map.yaml` and are printed in full in the appendix to this plan
  (`pem.queries.build_queries`). Three more sources are standard, not conditional:
  - a hand search of every issue of the *Indian Journal of Occupational and Environmental Medicine*, the *Indian
    Journal of Medical Research*, the *Indian Journal of Community Medicine*, the *Asian Pacific Journal of Cancer
    Prevention* and *Neurology India*. Indian evidence is often poorly indexed, so this is run as standard, not only
    when indexed coverage looks thin. The ISSNs, and the authority each was read from, are in the YAML;
  - the backward citations of every included study (reference lists screened for Indian human studies);
  - the reference lists of the relevant reviews. The reviews themselves are excluded (`review`).

  All records are merged on PMID, DOI, or title and year (`pem.search.dedupe`). The search date and the number of
  records from each source are reported in the PRISMA flow.
- **Register and status.**
  - The study 24 census, pinned at v1.0.2 (doi 10.5281/zenodo.25091533): `census_pairs.csv`, `pesticide_synonyms.csv`,
    and the CIB&RC registered list (31 March 2026) and list of banned, refused, withdrawn and restricted pesticides
    (31 October 2026) as archived for study 30 (`registered_pesticides.csv`, `banned_pesticides.csv`). Status
    definitions follow study 30's analysis plan (`pem.status`, `pem.names.status_today`).
  - `data/restriction_notes.csv`: the CIB&RC list of pesticides restricted for use, with the page, a use note and an
    explicit `agriculture_banned` column (see "Deviations and adaptations").
- **Hazard.** Study 25 `pesticide_hazard.csv`, pinned at v1.0.0 (doi 10.5281/zenodo.25086158): 226 pesticides, tier 3:
  35, tier 2: 91, tier 1: 75, data-poor: 25. It also carries the IARC group, US EPA descriptor, CLP carcinogenicity and
  STOT RE (nervous system) classes, WHO hazard class and the AChE-inhibitor flag. For molecules it does not cover, the
  same classifications are read from the archived IARC list, US EPA OPP cancer report (2024), ECHA CLP Annex VI and WHO
  hazard classification (2019), after each file's hash is checked against `data/source_register.csv`.
- **Risk-of-bias source.** NTP OHAT Handbook (4 March 2019), archived with its hash.
- **Reporting standard.** PRISMA 2020.

## Rules

### Records, screening and extraction

The full protocol is in `docs/SCREENING_PROTOCOL.md` and `docs/EXTRACTION_FORM.md`; the prompts the readers receive are
`docs/prompts/ta_screen.md`, `docs/prompts/extract.md`, `docs/prompts/verify.md` and `docs/prompts/adjudicate.md`. A
test compares the written protocol with the code.

- **No language restriction.** The author chose this on 17 December 2026 to widen the evidence base. The language of
  every record is recorded. A record not in English is read as written (the model translates it for its own reading).
  The PRISMA flow reports how many records were not in English at each stage. Language is never a reason to exclude, and
  the code has no language reason code. What was not relaxed: a comparison group is required, every record gets two
  independent reader passes, every extracted estimate is verified, and the author checks a sample.
- **Models, pinned.** The primary reader is `claude-sonnet-5-5` and the independent second reader is
  `claude-haiku-5-5`. Adjudication and verification use `claude-sonnet-5-5`, and verification runs in a session that took
  no part in extraction. A model is not changed without a dated entry in `docs/DEVIATIONS.md`.
- **Title and abstract.** Two independent passes that do not see each other's decisions. A record goes to full text if
  either pass keeps it (`pem.review.ta_keep`).
- **Full text.** Open full text is sought through Europe PMC, PubMed Central and Unpaywall. There is no author
  retrieval of paywalled papers. A record without open full text is extracted from its abstract, kept in the counts,
  rated `not_assessable` for risk of bias, and shown as its own box in the PRISMA flow. A record whose text is not the
  paper (a title page) is listed as "full text not obtained", never judged from its title.
- **Retractions.** A retracted paper is not evidence and is excluded at screening, as its own line in the PRISMA flow.
  A retraction or correction notice is not a study.
- **Eligibility and extraction.** The same two passes read each text with the extraction form; disagreements are
  settled by a re-reading with both readings shown (`claude-sonnet-5-5`), and the choice and its reason are logged
  (`pem.review.reconcile`). The readers supply structured fields; the rules below turn them into decisions in code
  (`pem.evidence.eligible`), so the same rule is applied to every paper.
- **Include** (reason code `include`):
  - people living in India, or Indian results reported separately in a multi-country study;
  - a chronic or repeated pesticide exposure: occupational (farm work, spraying, manufacture, retail), residential or
    proximity, dietary, or measured in body fluids or tissue. Exposure route and assessment method are always
    extracted. People with repeated occupational exposure stay in whenever they were tested, including during or just
    after the spraying season;
  - a cohort, a case-control study, a cross-sectional study with an unexposed comparison group or an exposure gradient,
    or an ecological study (its own design group, never counted as association evidence);
  - an outcome in one of the ten main groups (layer `main`) or a genotoxicity or cholinesterase biomarker (layer
    `biomarker`). A study with both kinds of outcome is in the main layer, and its biomarker outcomes are not extracted.
- **Exclude**, with one reason code each, tested in this order: `diaspora` (people of Indian origin living outside
  India); `not_india` and `india_not_separable`; `animal_or_in_vitro`; `review` (the primary studies of a review are
  screened on their own); `acute_poisoning`; `poisoning_sequelae` (survivors of poisoning and their later outcomes,
  such as delayed neuropathy or cognitive deficit after poisoning: excluded with acute poisoning, by the author's
  decision of 17 December 2026); `out_of_scope_outcome` (an outcome named as psychiatric, reproductive or endocrine);
  `no_comparison` (a case report, a case series without comparison, or a cohort or cross-sectional study with no
  comparison group or gradient).
- **Two codes are not exclusions**: `outcome_unclassified` and `india_separability_unclear` (see "Deviations and
  adaptations").
- **Units.**
  - A **study** is one study population. Several papers from the same population are linked and counted once, with the
    most complete report as primary (`pem.evidence.link_reports`: report type, then full text over abstract only, then
    the later year).
  - An **association record** is one study x pesticide (molecule or class) x outcome group. Tables report studies and
    records side by side, so neither inflates the other.

### Naming and the three linkage levels

Names are normalised through `pem.names.resolve`: the alias table `data/literature_aliases.csv` first (metabolites,
isomers, class and unspecified phrases), then study 24's synonym table. A name that neither knows is returned as
`unresolved` and is never guessed; it is settled at adjudication and, if it needs a new alias, the alias is added with a
dated entry in `docs/DEVIATIONS.md` before the linkage tables are computed.

- **Metabolites map to their parent** (p,p'-DDE to DDT) and **isomers to the parent active** (alpha-, beta- and
  gamma-HCH to HCH), with lindane kept as its own registered entry (a decision of the study design, listed here).
- Every record has one of three linkage levels (`pem.linkage`):
  - `molecule`: an active, metabolite or isomer, linked to the register;
  - `class`: a study that names only a class (for example "organochlorines"); it is reported as "class only, not
    linkable to a molecule". It counts in the evidence map but not in the molecule-level linkage;
  - `unspecified`: a study naming only "pesticides" or "agrochemicals". It counts in the evidence map and never for any
    molecule or class.
- **Chemical classes** (`data/class_taxonomy.csv`, mapped onto study 24's pesticide classes): organochlorine,
  organophosphate, carbamate, dithiocarbamate, pyrethroid, neonicotinoid, azole (triazole and other azoles), phenoxy
  herbicide, bipyridyl, triazine, other.

### Counting rules (`pem.linkage`)

- A study counts once per molecule it names, however many outcome groups or records it has.
- A study that names a class and some of its members counts once for each named member and as class-only for the other
  members of that class, never twice for the same molecule.
- Ecological studies are left out of the main molecule and class counts; biomarker studies are a separate count.
- Zero is reported as 0 and always sits beside the class-only count and the hazard classification.

### Studies to register (Table 2, `pem.linkage.studies_to_register`)

One row per molecule studied (main layer, individual-level designs). For each: status in India today
(`pem.names.status_today`: one status per molecule using study 30's definitions, with a use note, for example DDT is
"banned for agriculture; public-health vector control only"); the number of registered food crops and of food pairs
without a residue limit (study 24); hazard (below); the number of studies and of association records, by outcome group; and the direction
of the reported associations (`positive`, `null`, `inverse`, `mixed`, `not_reported`), as reported.

### Hazard (`pem.hazard.hazard_of`)

- Study 25's tiers cover only the 226 pesticides with at least one food pair lacking a residue limit. Every other
  molecule is reported with its published IARC group, US EPA descriptor, CLP carcinogenicity and STOT RE (nervous
  system) classes, WHO class and an AChE-inhibitor flag (organophosphates and carbamates), with
  `basis = "not tiered by study 25"`. **No tier is ever assigned by this study.** It reads published classifications and
  creates none, so it stays within the non-goal above.
- A flag is `""` when the source was searched for the molecule and has no classification for it, and `"not matched"`
  when the source could not be searched for the molecule (no CAS number in `data/molecule_ids.csv` for a CAS-keyed
  source, or no unambiguous name hit). The two are never merged.
- Where a source lists a molecule more than once and the records disagree, all values are kept, joined with " | ".

### Register to studies (Table 3, `pem.linkage.gap_targets`, `pem.linkage.register_to_studies`)

- **Main list:** every pesticide registered on at least one food crop with at least one food pair without a residue
  limit (study 24 category `registered_no_mrl`, non-food strata excluded), and in study 25 tier 3. At the study 24 and
  study 25 versions pinned above, the census holds 915 `registered_no_mrl` pairs, and the gap list is 35 tier 3
  pesticides (the main table) and 91 tier 2 pesticides (the supplementary table, with their flags shown). Every one of
  the 35 has at least one food pair without a residue limit. A flag filter on tier 2 would pass about 85 of 91, so it
  adds nothing, and all 91 are listed.
- For each: the number of Indian human studies naming the molecule (or its parent, metabolite or isomer), the number
  naming only its chemical class, and the number of biomarker studies, with its hazard classification beside the counts.
  The headline counts molecule-level evidence; the class column always sits beside it.
- **Biomarker records count at molecule level only.** A biomarker study that names only a class (urinary dialkyl
  phosphates for organophosphates, 3-PBA for pyrethroids) counts in the biomarker layer but for no individual target in
  Table 3. Table 3 says so in a footnote.
- The census, hazard table and registers are fixed inputs, so the gap list is fixed before the search is run.

### Regulatory status for Fig. 3 (`pem.names.fig3_group`, `pem.linkage.status_shares`)

Study 30's status of each molecule studied is grouped as: registered (including restricted, and registered with a banned
formulation); banned or withdrawn (including banned for agriculture with a public-health use, marked); refused or never
registered; class only; unspecified. A study counts once in each group it falls in. The share it is shown against is the
share of the 35 tier 3 pesticides with no molecule-level Indian study, with the tier 2 share beside it.

### Risk of bias (`pem.evidence.ohat_tier`)

- **Main layer:** the OHAT/NTP risk-of-bias approach for human observational studies, rated on three key domains
  (confounding, exposure characterisation, outcome assessment), each `definitely_low`, `probably_low`, `probably_high`
  or `definitely_high`. Tier `1` is all three low; tier `3` is any one definitely high or at least two high (probably or
  definitely); tier `2` is everything else; `not_assessable` is any abstract-only record, whatever the ratings. No study is
  excluded for its tier; the tier is reported with every association record.
- **Biomarker layer:** a four-item checklist (comparison group, laboratory blind to exposure group, adequate sample size,
  smoking and age controlled or matched), reported item by item and never combined into a tier.

### Verification and the author check (`pem.check`)

- **Verification of every estimate.** Every extracted effect estimate and direction gets a full second-model
  verification pass (`docs/prompts/verify.md`, `claude-sonnet-5-5`, in a session that took no part in extraction). It
  compares `estimate`, `ci_low`, `ci_high`, `direction` and `effect_measure` (`pem.check.verify_compare`). Numbers are
  compared as printed numbers (1.8 equals 1.80; 1.83 does not equal 1.8) and text without regard to case. Every
  disagreement is settled against the paper and logged.
- **Author check.** The author checks a random sample of **60 records**, stratified by layer and drawn with **seed 27**
  (`pem.check.draw_sample`): allocation proportional to stratum size, at least 10 records from each non-empty stratum
  (a stratum with fewer than 10 gives all it has).
- **Error rate and redo.** The error rate is the share of checked fields (record x field) on which the author's reading
  differs from the extraction (`pem.check.error_rate`); it is also reported for each field (`error_rate_by_field`). A
  rate **strictly above 5%** (`pem.check.needs_redo`; exactly 5% does not trigger it), overall or for any one field,
  triggers a targeted redo of the affected field across all records, as in study 31 (DEV-11 there), and the redo is
  logged.

### Reproducibility

Tests are written before the code. Numbers flow from code into the manuscript by tokens. References are checked against
PubMed. Figures are inspected before the final version. The code is MIT licensed; the plan, protocol documents and curated
tables are CC BY 4.0.

## Deviations and adaptations

These are the places where the registered method adapts or interprets a published convention, or where a code returns
something that must not be misread. They are stated here so that they are not discovered later.

- **OHAT tiering adaptation.** The map rates three key domains, not the handbook's full item set, so the handbook's
  condition on "most other applicable items" cannot be applied. Tier 3 is therefore "any key domain definitely high, or
  two or more high", and tier 1 is "all three low". The source is OHAT Handbook Table 6, "Example of Approach for
  Determining Tiers of Study Quality for Individual Observational Studies", printed p. 39 (PDF p. 44), with the
  discussion of key elements on printed p. 38. Handbook example 3 would place a study with high ratings on key items in
  tier 2 when most other items are low, so this adaptation is stricter than the handbook. The tier is a descriptive
  label on the map; no study is excluded on it.
- **Hazard.** Study 25's tiers cover only the 226 pesticides with at least one food pair lacking a residue limit. Every
  other molecule is reported with its published IARC, US EPA, CLP and WHO classifications and
  `basis = "not tiered by study 25"`; this study assigns no tier. A flag reads `"not matched"` when a source could not be
  searched for that molecule, which is distinct from `""`, meaning searched and not classified. CAS numbers for hazard
  matching are in `data/molecule_ids.csv` (72 molecules, fixed before the search). A molecule the search finds that is
  not in that file carries `"not matched"` until its CAS number is added, and each addition is a dated, logged data
  entry.
- **Two routing codes that are not inclusions.** `outcome_unclassified` (an outcome the rules cannot place, or none
  given) and `india_separability_unclear` (a multi-country paper with no answer on separable Indian results) return
  `keep = True` with a reason other than `include`: the study is kept and sent to adjudication, because the rule cannot
  tell. **Included studies are counted by `reason == "include"`, never by `keep`**, so that neither code inflates the
  included set. Only an outcome named as psychiatric, reproductive or endocrine is `out_of_scope_outcome`; an
  unrecognised outcome is never excluded by the rule.
- **Generic neurological outcomes.** Tremor, neurodegeneration, neurotoxicity, motor deficits, neurological symptoms or
  disorders, and the symptoms and signs ataxia, gait disturbance, paraesthesia, numbness, epilepsy, muscle weakness, and
  neurological impairment or abnormalities in adults, are grouped as `adult_function`. This is a classification decision
  of ours, not a published convention. In children the same words group as `neurodevelopment`; "nerve damage" groups as
  `neuropathy`; "motor development", "learning disability" and "developmental disorders" group as `neurodevelopment`.
- **Ecological studies** are included as their own design group and never counted as association evidence. They are
  excluded from the `register_to_studies` counts, so that Table 3 reconciles with `studies_to_register`.
- **Biomarker records count at molecule level only** (see "Register to studies").
- **Fenitrothion and DDT** are the two restricted actives shut out of agriculture entirely (fenitrothion keeps locust
  control in the scheduled desert area and public health; DDT keeps public-health vector control). They are the only two
  mapped to `banned_or_withdrawn` from `restricted_registered`. The decision comes from the explicit `agriculture_banned`
  column of `data/restriction_notes.csv`, not from the wording of a note; a restricted active with no row in that file
  stops the build and is not filed under "registered".
- **Salts and esters.** A parent key takes the most registered status among its salts and esters.
- **Poisoning wording.** Negations around the word "poisoning" ("no history of poisoning", "poisoning cases were
  excluded") keep a study in; a negation or conjunction between the words ("poisoning cases were not excluded",
  "poisoning patients and controls excluded") does not. The rule errs towards exclusion: a study it wrongly excludes as
  `acute_poisoning` is a loss of one study that is reported in the PRISMA flow, and a study it wrongly kept would be a
  poisoning study in the map.
- **Safety filter.** The model API may stop a batch about cancer. The fallback is smaller batches, then re-routing, and
  every stop is logged as a deviation.

## Display items

- **Fig. 1:** PRISMA 2020 flow (main analysis and biomarker layer), with the non-English count at each stage and the
  abstract-only box.
- **Table 1:** characteristics of the included studies by outcome group: design, State, period, exposure route,
  exposure-assessment method, sample size and risk-of-bias tier.
- **Fig. 2:** the evidence map, pesticide class or molecule x outcome group, showing the number of studies, the
  risk-of-bias tier and the direction of the reported association.
- **Table 2:** studies to register.
- **Table 3:** register to studies, the gap list: the 35 tier 3 pesticides, with molecule and class study counts and the
  hazard classification beside them. The 91 tier 2 pesticides go in a supplementary table.
- **Fig. 3:** where the Indian evidence sits, by the status of the pesticides studied (registered, banned or withdrawn,
  refused or never registered, class only, unspecified), against the share of tier 3 food pesticides with no
  molecule-level Indian study.
- **Table 4:** the biomarker layer (pesticides, markers, direction, checklist items).
- **Supplement:** search strings, screening and extraction sheets, risk-of-bias ratings, the full linkage tables, the
  adjudication log, the author-check workbook and the deviations log.

## What had been seen before registration

- **Literature (feasibility check, PubMed, 17 December 2026).** The counts, and the classes named, were seen. No record
  was read beyond its classification:
  - 229 records for pesticide terms x India x cancer or neurological terms;
  - 158 of them tagged as human studies, and 38 reviews;
  - among the 158 human-tagged records, the classes named: organochlorines 42, organophosphates 32, pyrethroids 4, and
    glyphosate, paraquat, mancozeb, atrazine, 2,4-D or imidacloprid 3 (the six modern actives).
- **Reviews.** Two reviews are known and are not part of the evidence: a 2019 narrative review of farm workers (PMID
  30411285) and a 2026 review of occupational cancers in South Asia, published in *Cureus*. Their reference lists are
  searched as the plan says; the reviews themselves are excluded.
- **Study 25 tiers.** The tier counts of the hazard table (226 pesticides: 35 tier 3, 91 tier 2, 75 tier 1 and 25 data-poor)
  and the names in it. The study 24 census count (915 `registered_no_mrl` food pairs) and the gap list built from
  it (35 tier 3 and 91 tier 2) were also computed during the build. They depend on the registers and the hazard grades
  and on no literature record.
- **Code and fixtures.** The code was tested on invented example records and on the pinned register tables. The alias
  table, the class taxonomy and the outcome vocabulary were written before any search, from knowledge of how Indian
  papers name pesticides and outcomes; no search result was read to build them. Hazard flags were read from the archived
  IARC, US EPA, ECHA and WHO documents for the 72 molecules in `data/molecule_ids.csv`.
- **The author's Parkinson's disease project.** The author has a separate project on Parkinson's disease, whose roadmap
  ranks pesticide-exposure reduction as the top prevention priority. It is not a data source. Its numbers are not used as
  evidence, and it is cited only if it is published.
- **Not seen:** no systematic search had been run, no title, abstract or full text had been screened, and no
  association table had been computed from literature records.

## Changed before registration, after independent review

Corrections made to the code and the data files after independent reviews of the build, each covered by a test:
- `outcome_group` read "cancers of the lymphatic and haematopoietic system" and "hematologic malignancies" as solid
  tumours; they are `haem_cancer`.
- "Women with children" and "whose children" are not a child population; a cancer in such women is not `childhood_cancer`.
- The poisoning-negation rule let "poisoning cases were not excluded" and "poisoning patients and controls excluded"
  pass as "no poisoning"; they no longer do.
- Commonly used phrasings of in-scope outcomes (ataxia, gait disturbance, paraesthesia, numbness, epilepsy, nerve
  damage, neurological impairment and abnormalities, muscle weakness, motor development, learning disability,
  developmental disorders) were added to the vocabulary, to reduce adjudication load.
- An outcome the rules do not recognise is routed to adjudication, not excluded.
- The provenance of three ISSNs in the hand-search definition now names the catalogue each was read from.

Entries added after the independent review of this plan itself are listed here:
- (none yet)

## Appendix: the registered searches

No language filter. No term for acute poisoning or self-harm: those records are excluded at screening. Generated by
`pem.queries.build_queries` from `data/search/evidence_map.yaml`, and compared with this text by a test.

### Main search, PubMed (`main_pubmed`)

```
((pesticide*[tiab] OR insecticide*[tiab] OR herbicide*[tiab] OR fungicide*[tiab] OR rodenticide*[tiab] OR agrochemical*[tiab] OR "agricultural chemical"[tiab] OR "agricultural chemicals"[tiab] OR organochlorine*[tiab] OR organophosphate*[tiab] OR organophosphorus[tiab] OR carbamate*[tiab] OR dithiocarbamate*[tiab] OR pyrethroid*[tiab] OR neonicotinoid*[tiab] OR DDT[tiab] OR DDE[tiab] OR endosulfan[tiab] OR HCH[tiab] OR hexachlorocyclohexane[tiab] OR lindane[tiab] OR aldrin[tiab] OR dieldrin[tiab] OR malathion[tiab] OR monocrotophos[tiab] OR chlorpyrifos[tiab] OR glyphosate[tiab] OR paraquat[tiab] OR mancozeb[tiab] OR atrazine[tiab]) OR "Pesticides"[Mesh]) AND (cancer*[tiab] OR neoplasm*[tiab] OR carcinoma*[tiab] OR tumor*[tiab] OR tumour*[tiab] OR leukaemia[tiab] OR leukemia[tiab] OR lymphoma*[tiab] OR myeloma*[tiab] OR Hodgkin[tiab] OR mesothelioma[tiab] OR malignancy[tiab] OR malignancies[tiab] OR oncogenic[tiab] OR Parkinson*[tiab] OR dementia[tiab] OR Alzheimer*[tiab] OR "motor neuron"[tiab] OR "motor neurone"[tiab] OR "amyotrophic lateral sclerosis"[tiab] OR neuropathy[tiab] OR polyneuropathy[tiab] OR "peripheral nerve"[tiab] OR neurodevelopment*[tiab] OR autism[tiab] OR autistic[tiab] OR ADHD[tiab] OR "attention deficit"[tiab] OR "intellectual disability"[tiab] OR "mental retardation"[tiab] OR "cerebral palsy"[tiab] OR psychomotor[tiab] OR neurodegenerat*[tiab] OR tremor[tiab] OR tremors[tiab] OR "motor deficit"[tiab] OR "motor deficits"[tiab] OR cognitive[tiab] OR cognition[tiab] OR neurobehavioral[tiab] OR neurobehavioural[tiab] OR neurotoxicity[tiab] OR neurotoxic*[tiab] OR neurological[tiab] OR "nerve conduction"[tiab] OR IQ[tiab]) AND (India[tiab] OR Indian[tiab] OR "Andhra Pradesh"[tiab] OR "Arunachal Pradesh"[tiab] OR Assam[tiab] OR Bihar[tiab] OR Chhattisgarh[tiab] OR Goa[tiab] OR Gujarat[tiab] OR Haryana[tiab] OR "Himachal Pradesh"[tiab] OR Jharkhand[tiab] OR Karnataka[tiab] OR Kerala[tiab] OR "Madhya Pradesh"[tiab] OR Maharashtra[tiab] OR Manipur[tiab] OR Meghalaya[tiab] OR Mizoram[tiab] OR Nagaland[tiab] OR Odisha[tiab] OR Orissa[tiab] OR Punjab[tiab] OR Rajasthan[tiab] OR Sikkim[tiab] OR "Tamil Nadu"[tiab] OR Telangana[tiab] OR Tripura[tiab] OR "Uttar Pradesh"[tiab] OR Uttarakhand[tiab] OR "West Bengal"[tiab] OR Delhi[tiab] OR Chandigarh[tiab] OR Puducherry[tiab] OR Pondicherry[tiab] OR Jammu[tiab] OR Kashmir[tiab] OR Ladakh[tiab] OR Lakshadweep[tiab] OR Andaman[tiab] OR Nicobar[tiab] OR Dadra[tiab] OR Daman[tiab] OR India[ad] OR "India"[Mesh])
```

### Main search, Europe PMC (`main_europepmc`)

```
((TITLE_ABS:pesticide* OR TITLE_ABS:insecticide* OR TITLE_ABS:herbicide* OR TITLE_ABS:fungicide* OR TITLE_ABS:rodenticide* OR TITLE_ABS:agrochemical* OR TITLE_ABS:"agricultural chemical" OR TITLE_ABS:"agricultural chemicals" OR TITLE_ABS:organochlorine* OR TITLE_ABS:organophosphate* OR TITLE_ABS:organophosphorus OR TITLE_ABS:carbamate* OR TITLE_ABS:dithiocarbamate* OR TITLE_ABS:pyrethroid* OR TITLE_ABS:neonicotinoid* OR TITLE_ABS:DDT OR TITLE_ABS:DDE OR TITLE_ABS:endosulfan OR TITLE_ABS:HCH OR TITLE_ABS:hexachlorocyclohexane OR TITLE_ABS:lindane OR TITLE_ABS:aldrin OR TITLE_ABS:dieldrin OR TITLE_ABS:malathion OR TITLE_ABS:monocrotophos OR TITLE_ABS:chlorpyrifos OR TITLE_ABS:glyphosate OR TITLE_ABS:paraquat OR TITLE_ABS:mancozeb OR TITLE_ABS:atrazine) OR MESH:"Pesticides") AND (TITLE_ABS:cancer* OR TITLE_ABS:neoplasm* OR TITLE_ABS:carcinoma* OR TITLE_ABS:tumor* OR TITLE_ABS:tumour* OR TITLE_ABS:leukaemia OR TITLE_ABS:leukemia OR TITLE_ABS:lymphoma* OR TITLE_ABS:myeloma* OR TITLE_ABS:Hodgkin OR TITLE_ABS:mesothelioma OR TITLE_ABS:malignancy OR TITLE_ABS:malignancies OR TITLE_ABS:oncogenic OR TITLE_ABS:Parkinson* OR TITLE_ABS:dementia OR TITLE_ABS:Alzheimer* OR TITLE_ABS:"motor neuron" OR TITLE_ABS:"motor neurone" OR TITLE_ABS:"amyotrophic lateral sclerosis" OR TITLE_ABS:neuropathy OR TITLE_ABS:polyneuropathy OR TITLE_ABS:"peripheral nerve" OR TITLE_ABS:neurodevelopment* OR TITLE_ABS:autism OR TITLE_ABS:autistic OR TITLE_ABS:ADHD OR TITLE_ABS:"attention deficit" OR TITLE_ABS:"intellectual disability" OR TITLE_ABS:"mental retardation" OR TITLE_ABS:"cerebral palsy" OR TITLE_ABS:psychomotor OR TITLE_ABS:neurodegenerat* OR TITLE_ABS:tremor OR TITLE_ABS:tremors OR TITLE_ABS:"motor deficit" OR TITLE_ABS:"motor deficits" OR TITLE_ABS:cognitive OR TITLE_ABS:cognition OR TITLE_ABS:neurobehavioral OR TITLE_ABS:neurobehavioural OR TITLE_ABS:neurotoxicity OR TITLE_ABS:neurotoxic* OR TITLE_ABS:neurological OR TITLE_ABS:"nerve conduction" OR TITLE_ABS:IQ) AND (TITLE_ABS:India OR TITLE_ABS:Indian OR TITLE_ABS:"Andhra Pradesh" OR TITLE_ABS:"Arunachal Pradesh" OR TITLE_ABS:Assam OR TITLE_ABS:Bihar OR TITLE_ABS:Chhattisgarh OR TITLE_ABS:Goa OR TITLE_ABS:Gujarat OR TITLE_ABS:Haryana OR TITLE_ABS:"Himachal Pradesh" OR TITLE_ABS:Jharkhand OR TITLE_ABS:Karnataka OR TITLE_ABS:Kerala OR TITLE_ABS:"Madhya Pradesh" OR TITLE_ABS:Maharashtra OR TITLE_ABS:Manipur OR TITLE_ABS:Meghalaya OR TITLE_ABS:Mizoram OR TITLE_ABS:Nagaland OR TITLE_ABS:Odisha OR TITLE_ABS:Orissa OR TITLE_ABS:Punjab OR TITLE_ABS:Rajasthan OR TITLE_ABS:Sikkim OR TITLE_ABS:"Tamil Nadu" OR TITLE_ABS:Telangana OR TITLE_ABS:Tripura OR TITLE_ABS:"Uttar Pradesh" OR TITLE_ABS:Uttarakhand OR TITLE_ABS:"West Bengal" OR TITLE_ABS:Delhi OR TITLE_ABS:Chandigarh OR TITLE_ABS:Puducherry OR TITLE_ABS:Pondicherry OR TITLE_ABS:Jammu OR TITLE_ABS:Kashmir OR TITLE_ABS:Ladakh OR TITLE_ABS:Lakshadweep OR TITLE_ABS:Andaman OR TITLE_ABS:Nicobar OR TITLE_ABS:Dadra OR TITLE_ABS:Daman OR AFF:India)
```

### Biomarker search, PubMed (`biomarker_pubmed`)

```
((pesticide*[tiab] OR insecticide*[tiab] OR herbicide*[tiab] OR fungicide*[tiab] OR rodenticide*[tiab] OR agrochemical*[tiab] OR "agricultural chemical"[tiab] OR "agricultural chemicals"[tiab] OR organochlorine*[tiab] OR organophosphate*[tiab] OR organophosphorus[tiab] OR carbamate*[tiab] OR dithiocarbamate*[tiab] OR pyrethroid*[tiab] OR neonicotinoid*[tiab] OR DDT[tiab] OR DDE[tiab] OR endosulfan[tiab] OR HCH[tiab] OR hexachlorocyclohexane[tiab] OR lindane[tiab] OR aldrin[tiab] OR dieldrin[tiab] OR malathion[tiab] OR monocrotophos[tiab] OR chlorpyrifos[tiab] OR glyphosate[tiab] OR paraquat[tiab] OR mancozeb[tiab] OR atrazine[tiab]) OR "Pesticides"[Mesh]) AND (micronucleus[tiab] OR micronuclei[tiab] OR comet[tiab] OR "comet assay"[tiab] OR "chromosomal aberration"[tiab] OR "chromosomal aberrations"[tiab] OR "sister chromatid exchange"[tiab] OR "sister-chromatid exchange"[tiab] OR cholinesterase[tiab] OR acetylcholinesterase[tiab] OR butyrylcholinesterase[tiab] OR genotoxic[tiab] OR genotoxicity[tiab] OR cytogenetic[tiab] OR "DNA damage"[tiab]) AND (India[tiab] OR Indian[tiab] OR "Andhra Pradesh"[tiab] OR "Arunachal Pradesh"[tiab] OR Assam[tiab] OR Bihar[tiab] OR Chhattisgarh[tiab] OR Goa[tiab] OR Gujarat[tiab] OR Haryana[tiab] OR "Himachal Pradesh"[tiab] OR Jharkhand[tiab] OR Karnataka[tiab] OR Kerala[tiab] OR "Madhya Pradesh"[tiab] OR Maharashtra[tiab] OR Manipur[tiab] OR Meghalaya[tiab] OR Mizoram[tiab] OR Nagaland[tiab] OR Odisha[tiab] OR Orissa[tiab] OR Punjab[tiab] OR Rajasthan[tiab] OR Sikkim[tiab] OR "Tamil Nadu"[tiab] OR Telangana[tiab] OR Tripura[tiab] OR "Uttar Pradesh"[tiab] OR Uttarakhand[tiab] OR "West Bengal"[tiab] OR Delhi[tiab] OR Chandigarh[tiab] OR Puducherry[tiab] OR Pondicherry[tiab] OR Jammu[tiab] OR Kashmir[tiab] OR Ladakh[tiab] OR Lakshadweep[tiab] OR Andaman[tiab] OR Nicobar[tiab] OR Dadra[tiab] OR Daman[tiab] OR India[ad] OR "India"[Mesh])
```

### Biomarker search, Europe PMC (`biomarker_europepmc`)

```
((TITLE_ABS:pesticide* OR TITLE_ABS:insecticide* OR TITLE_ABS:herbicide* OR TITLE_ABS:fungicide* OR TITLE_ABS:rodenticide* OR TITLE_ABS:agrochemical* OR TITLE_ABS:"agricultural chemical" OR TITLE_ABS:"agricultural chemicals" OR TITLE_ABS:organochlorine* OR TITLE_ABS:organophosphate* OR TITLE_ABS:organophosphorus OR TITLE_ABS:carbamate* OR TITLE_ABS:dithiocarbamate* OR TITLE_ABS:pyrethroid* OR TITLE_ABS:neonicotinoid* OR TITLE_ABS:DDT OR TITLE_ABS:DDE OR TITLE_ABS:endosulfan OR TITLE_ABS:HCH OR TITLE_ABS:hexachlorocyclohexane OR TITLE_ABS:lindane OR TITLE_ABS:aldrin OR TITLE_ABS:dieldrin OR TITLE_ABS:malathion OR TITLE_ABS:monocrotophos OR TITLE_ABS:chlorpyrifos OR TITLE_ABS:glyphosate OR TITLE_ABS:paraquat OR TITLE_ABS:mancozeb OR TITLE_ABS:atrazine) OR MESH:"Pesticides") AND (TITLE_ABS:micronucleus OR TITLE_ABS:micronuclei OR TITLE_ABS:comet OR TITLE_ABS:"comet assay" OR TITLE_ABS:"chromosomal aberration" OR TITLE_ABS:"chromosomal aberrations" OR TITLE_ABS:"sister chromatid exchange" OR TITLE_ABS:"sister-chromatid exchange" OR TITLE_ABS:cholinesterase OR TITLE_ABS:acetylcholinesterase OR TITLE_ABS:butyrylcholinesterase OR TITLE_ABS:genotoxic OR TITLE_ABS:genotoxicity OR TITLE_ABS:cytogenetic OR TITLE_ABS:"DNA damage") AND (TITLE_ABS:India OR TITLE_ABS:Indian OR TITLE_ABS:"Andhra Pradesh" OR TITLE_ABS:"Arunachal Pradesh" OR TITLE_ABS:Assam OR TITLE_ABS:Bihar OR TITLE_ABS:Chhattisgarh OR TITLE_ABS:Goa OR TITLE_ABS:Gujarat OR TITLE_ABS:Haryana OR TITLE_ABS:"Himachal Pradesh" OR TITLE_ABS:Jharkhand OR TITLE_ABS:Karnataka OR TITLE_ABS:Kerala OR TITLE_ABS:"Madhya Pradesh" OR TITLE_ABS:Maharashtra OR TITLE_ABS:Manipur OR TITLE_ABS:Meghalaya OR TITLE_ABS:Mizoram OR TITLE_ABS:Nagaland OR TITLE_ABS:Odisha OR TITLE_ABS:Orissa OR TITLE_ABS:Punjab OR TITLE_ABS:Rajasthan OR TITLE_ABS:Sikkim OR TITLE_ABS:"Tamil Nadu" OR TITLE_ABS:Telangana OR TITLE_ABS:Tripura OR TITLE_ABS:"Uttar Pradesh" OR TITLE_ABS:Uttarakhand OR TITLE_ABS:"West Bengal" OR TITLE_ABS:Delhi OR TITLE_ABS:Chandigarh OR TITLE_ABS:Puducherry OR TITLE_ABS:Pondicherry OR TITLE_ABS:Jammu OR TITLE_ABS:Kashmir OR TITLE_ABS:Ladakh OR TITLE_ABS:Lakshadweep OR TITLE_ABS:Andaman OR TITLE_ABS:Nicobar OR TITLE_ABS:Dadra OR TITLE_ABS:Daman OR AFF:India)
```
