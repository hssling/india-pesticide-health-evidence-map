# Title and abstract screening: pesticide exposure and cancer or neurological disease in India (study 27)

Models: primary reader `claude-sonnet-5-5`; independent second reader `claude-haiku-5-5`. Each reads the same batch
without seeing the other's decisions.

Decide for each record whether its full text should be read. Judge only from the title and abstract. A record may be in
any language: read it as written (translate it for yourself if needed), and never exclude on language.

**Include** if it may report, for people living in India (or Indian results that could be separated in a multi-country
study):
- a studied exposure to pesticides (insecticides, herbicides, fungicides, rodenticides, fumigants, or a named
  pesticide), repeated or chronic: occupational (farm work, spraying, manufacture, retail), residential or proximity,
  dietary, or measured in blood, urine, breast milk, adipose tissue or other tissue; and
- a comparison: cohort, case-control, a cross-sectional study with an unexposed group or an exposure gradient, or an
  ecological study; and
- an outcome in one of these groups:
  - cancer of any site, including childhood cancers;
  - Parkinson's disease or parkinsonism, dementia or cognitive impairment, motor neurone disease, chronic peripheral
    neuropathy, neurodevelopmental disorders or test scores in children (autism, ADHD, intellectual disability, IQ);
  - measured function in adults (standardised cognitive or neurobehavioural tests, nerve conduction or other objective
    neurological measures); or
  - a biomarker: micronucleus, comet assay, chromosomal aberrations, sister-chromatid exchange, or cholinesterase
    (AChE, BChE) activity.

People with repeated occupational exposure stay in whenever they were tested, including during or just after the
spraying season. Preprints count. When the abstract is silent on a point (no comparison group mentioned, no outcome
named), include.

**Exclude** if it is clearly any of these (give the reason word):
- `not_india` no people living in India, or Indian results that cannot be separated
- `diaspora` people of Indian origin living outside India
- `acute_poisoning` acute pesticide poisoning, including intentional self-poisoning, as the exposure or the outcome
- `poisoning_sequelae` survivors of pesticide poisoning and their later outcomes (delayed neuropathy, cognitive deficit
  after poisoning)
- `out_of_scope_outcome` only psychiatric (depression, anxiety, suicide), reproductive or endocrine outcomes, or
  another outcome outside the groups above
- `review` review, editorial, guideline or commentary (a review's primary studies are screened on their own)
- `animal_or_in_vitro` animal, cell or other laboratory study
- `no_comparison` case report, or case series without a comparison group
- `duplicate_text` the same report as another record in your batch (give that record's id in the reason)

When in doubt, include. A record with no abstract: include unless the title alone makes an exclusion certain. Describe
what a study reports as a studied or reported association; do not judge what the exposure leads to.

**Output:** a CSV file with the header `id,decision,reason` and one row per record in the batch, in batch order;
`decision` is `include` or `exclude`; `reason` is the reason word for an exclusion (empty for an inclusion).
