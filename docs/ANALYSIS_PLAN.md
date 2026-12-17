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

## Primary measure, hypothesis and sensitivity analyses

- **Primary measure.** The number of the 35 tier 3 pesticides, out of 35, with **zero** included main-layer,
  individual-level, molecule-level Indian studies (`pem.linkage.headline`, `n_no_study`). What is counted is
  **main-layer association records**: a study counts for a pesticide only through an included, non-ecological,
  main-layer association record that names the molecule itself, or its parent, metabolite or isomer (see "Naming"). A
  study with outcomes in both layers that names a molecule only in a biomarker record does **not** count for that
  molecule in the primary measure; that record counts only in sensitivity analysis (b). Class-only records, biomarker
  records and ecological records do not count toward the primary measure.
- **What the measure covers.** The 35 tier 3 pesticides that have at least one registered food pair without a residue
  limit. Study 25 graded only the 226 pesticides that have such a pair, so "all high-hazard registered pesticides" is
  not a population this study can speak to, and the paper does not claim to.
- **Hypothesis.** Most of the 35 have no such study. **Refutation condition:** 18 or more of the 35 having at least one
  such study refutes it (`pem.linkage.REFUTED_AT`).
- **Three sensitivity analyses, fixed now, each reported as its own number out of 35** (the number with no study when
  that kind of study is also counted): (a) class-level studies counted as evidence, that is, a pesticide counts as
  studied if an included individual-level main-layer study names it or names only its class; (b) biomarker-layer
  studies counted; (c) ecological studies counted. Each adds one kind of study to the primary count on its own; they
  are not cumulative. No other sensitivity analysis is pre-specified, and a later one is a logged deviation. **Analysis
  (a) can differ from the primary measure only for the 11 of the 35 whose class is a chemical class**; for the other 24
  (class `other`) it is identical to the primary measure by construction, and the paper reports it that way, with the
  two counts beside it (`n_class_not_applicable`, `sensitivity_class_applies_to` in `pem.linkage.headline`).
- The same primary measure is computed for the 91 tier 2 pesticides (supplementary table) and reported without a
  hypothesis. It is also the share shown in Fig. 3 (`pem.linkage.no_study_share`).

## Scope

- **Main analysis: disease plus measured function.**
  - Diagnosed disease: cancers of any site (including childhood cancers), Parkinson's disease and parkinsonism,
    dementia and Alzheimer's disease, motor neurone disease, chronic peripheral neuropathy, and neurodevelopmental
    disorders (autism, ADHD, intellectual disability).
  - Measured function: standardised cognitive, neurobehavioural or neurodevelopmental test scores, and nerve-conduction
    or other objective neurological measures.
- **Separate layer: biomarkers.** Genotoxicity (micronucleus, comet assay, chromosomal aberrations, sister-chromatid
  exchange) and cholinesterase activity (AChE, BChE).
- **Studies with both kinds of outcome are extracted for both.** Such a study sits in the main layer for Table 1 and
  Fig. 2; its biomarker outcomes are extracted as their own association records and counted in the biomarker layer and
  Table 4, and in sensitivity analysis (b) but not in the primary measure (the primary measure counts main-layer
  records). The number of studies in both layers is reported (`pem.linkage.layer_overlap`), so the two layers are not
  mistaken for disjoint sets of studies.
- **Linkage in both directions** (questions 3 and 4).
- **Outcome groups** (`pem.evidence.OUTCOME_GROUPS`). The rules test them in this order:
  - cancer: `childhood_cancer` first (any cancer described as in children, infants, adolescents or paediatric patients,
    or under 15, or a tumour that occurs only in children such as neuroblastoma; "number of children", "women with
    children" and "childbearing" do not make a child population), then `haem_cancer` (leukaemia, lymphoma, myeloma and
    other blood cancers, including cancers named as of the lymphatic or haematopoietic system), then `breast_cancer`,
    then `other_solid_cancer` (all other sites, grouped by organ system in the tables);
  - neurological: `parkinson` (Parkinson's disease and parkinsonism), `mnd` (motor neurone disease),
    `neurodevelopment` (neurodevelopmental disorders and test scores in children), `neuropathy` (chronic peripheral
    neuropathy), `dementia_cognitive` (dementia, Alzheimer's disease, cognitive impairment, and adult cognitive test
    scores), `adult_function` (measured function in adults other than cognitive test scores, and generic neurological
    outcomes; see "Deviations and adaptations");
  - biomarker layer: `genotoxicity` and `cholinesterase`. `pem.evidence.outcome_group` returns None for these two;
    the extraction records them as the marker family and `pem.evidence.record_layer` places the record in the
    biomarker layer.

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
  - a hand search of the *Indian Journal of Occupational and Environmental Medicine*, the *Indian Journal of Medical
    Research*, the *Indian Journal of Community Medicine*, the *Asian Pacific Journal of Cancer Prevention* and
    *Neurology India*. Indian evidence is often poorly indexed, so this is run as standard, not only when indexed
    coverage looks thin. The ISSNs, and the authority each was read from, are in the YAML. Method: the contents of every
    issue, from the journal's first issue to the search date, are listed from the journal's own site or, where it
    refuses automated access, from the PubMed or Europe PMC listing for the journal's ISSNs; each item (title, and
    abstract where there is one) enters the same two-pass screening as the searched records. A log of journal, volume,
    issue, source of the listing, date listed and number of items is kept and deposited (`outputs/handsearch_log.csv`);
    an issue that cannot be listed is logged with the reason and the number of such issues is reported;
  - the backward citations of every included study and of the relevant reviews, in **one round**: their reference
    lists are screened for Indian human studies, and the reference lists of the studies found that way are not
    searched in turn. "The relevant reviews" are the three reviews named under "What had been seen before registration"
    and any other review of pesticide exposure and cancer or neurological outcomes that the four searches return;
  - the reviews themselves, which are excluded (`review`).

  All records are merged on PMID, DOI, or title and year (`pem.search.dedupe`). There is **one search date** for the
  four database searches and the hand-search listing, fixed on the day they are run and recorded in the PRISMA flow
  with the number of records from each source. **No update search is planned.** If one is run before publication
  all the same, it uses the same strings and is logged as a deviation before it is run.
- **Register and status.**
  - The study 24 census, pinned at v1.0.2 (doi 10.5281/zenodo.25091533): `census_pairs.csv`, `pesticide_synonyms.csv`,
    and the CIB&RC registered list (31 March 2026) and list of banned, refused, withdrawn and restricted pesticides
    (31 October 2026), both from the study 24 archive (`data/registered_pesticides.csv`, `data/banned_pesticides.csv`;
    study 30 holds byte-identical copies in its `data/study24/` (the same SHA-256 as the study 24 tag blobs) and uses them as
    its own input).
  - Study 30 (highly hazardous pesticides against FAO/WHO criteria), v1.0.0, doi 10.5281/zenodo.25126447 (concept
    10.5281/zenodo.25123228): its `hazard_table.csv`, and its status definitions, which `pem.status` and
    `pem.names.status_today` follow.
  - `data/restriction_notes.csv`: the CIB&RC list of pesticides restricted for use, with the page, a use note and an
    explicit `agriculture_banned` column (see "Deviations and adaptations").
- **Hazard.** Study 25 `pesticide_hazard.csv`, pinned at v1.0.0 (doi 10.5281/zenodo.25086158): 226 pesticides, tier 3:
  35, tier 2: 91, tier 1: 75, data-poor: 25. It also carries the IARC group, US EPA descriptor, CLP carcinogenicity and
  STOT RE (nervous system) classes, WHO hazard class and the AChE-inhibitor flag. For molecules it does not cover, the
  same classifications are read from the archived IARC list, US EPA OPP cancer report (2024), ECHA CLP Annex VI and WHO
  hazard classification (2019), after each file's hash is checked against `data/source_register.csv`.
- **Pipeline.** The screening, reconciliation and sampling helpers were ported from study 31 (code v1.0.2, doi
  10.5281/zenodo.25299761).
- **Risk-of-bias source.** NTP OHAT Handbook (4 March 2019), archived with its hash.
- **Reporting standard.** PRISMA 2020. The plan is deposited on Zenodo and not in PROSPERO because PROSPERO registers
  systematic reviews that ask an effect question about a health outcome, and does not accept scoping reviews or evidence
  maps, which describe what exists. A time-stamped Zenodo deposit with a DOI is the registration used for the author's
  other register-linked studies.

## Rules

### Records, screening and extraction

The full protocol is in `docs/SCREENING_PROTOCOL.md` and `docs/EXTRACTION_FORM.md`; the prompts the readers receive are
`docs/prompts/ta_screen.md`, `docs/prompts/extract.md`, `docs/prompts/verify.md`, `docs/prompts/adjudicate.md` and
`docs/prompts/population_group.md` (the pass that groups population labels). The rules this plan relies on are in the
prompts as well: what it means to "name" a molecule is in `extract.md`, and the default for a pesticide name the tables
cannot place is in `adjudicate.md`. A test compares the written protocol with the code. The prompts are frozen with this plan; a change to a prompt after the
freeze is logged in `docs/DEVIATIONS.md` before it is used.

- **No language restriction.** The author chose this on 17 December 2026 to widen the evidence base. The language of
  every record is recorded. A record not in English is read as written (the model translates it for its own reading).
  The PRISMA flow reports how many records were not in English at each stage. **A record is non-English if its
  language field lists languages and has no `eng` token** (a record in "hin;eng" is English, one in "hin" is not); a
  record whose language field is empty or undetermined is **language unknown**, counted and reported on its own line at each
  stage, never as English or non-English (`pem.search.is_non_english`). Language is never a reason to exclude, and
  the code has no language reason code. What was not relaxed: a comparison group is required, every record gets two
  independent reader passes, every extracted estimate is verified, and the author checks a sample.
- **Models, pinned.** The primary reader is `claude-sonnet-5-5` and the second reader is `claude-haiku-5-5`.
  Adjudication and verification use `claude-sonnet-5-5`, and verification runs in a session that took no part in
  extraction. A model is not changed without a dated entry in `docs/DEVIATIONS.md`. **Both readers are Claude-family
  models, so their errors may be correlated**: agreement between them is weaker evidence of correctness than agreement
  between independent human readers would be. That is why every estimate is verified against the paper, and why the
  author checks a sample of included records and of exclusions at full text. **Title-and-abstract exclusions are not
  audited by the author check.** Their safeguards are the second pass (a record goes to full text if either pass keeps
  it), the rule "include when in doubt" (`docs/prompts/ta_screen.md`), the adjudication of poisoning-worded
  exclusions, the hand search of five journals, and the backward citations of every included study.
- **Agreement, pre-specified.** The paper reports, between the two reader passes, percent agreement and Cohen's kappa for
  the title-and-abstract decision and for full-text eligibility, and percent agreement for each extracted field.
- **Title and abstract.** Two independent passes that do not see each other's decisions. A record goes to full text if
  either pass keeps it (`pem.review.ta_keep`).
- **Full text.** Open full text is sought through Europe PMC, PubMed Central and OpenAlex (which lists an open-access PDF; a copy it does not mark open access is not used). There is no author
  retrieval of paywalled papers. A record without open full text is extracted from its abstract, kept in the counts,
  rated `not_assessable` for risk of bias, and shown as its own box in the PRISMA flow. **Abstract-only extraction can only
  lower the count of molecules named**: a paper whose molecule panel (a residue table, an exposure table) sits in a
  full text that is not open will name fewer molecules in its abstract than in its body, which is the headline's own bias
  direction (fewer targets with a study). Molecule-level counts from abstract-only records are therefore **lower bounds**,
  and the number of included studies that are abstract-only, and how many of those name a gap-list molecule, is reported
  beside the headline. A record whose text is not the
  paper (a title page) is listed as "full text not obtained" (`not_obtained_text`), never judged from its title.
  An abstract-only record whose abstract is silent about a comparison group is not excluded as `no_comparison`: it is
  routed to adjudication (`comparison_not_stated`).
- **Retractions.** Every record that passes title and abstract screening is checked at the search date for retraction:
  by PMID against the PubMed publication types "Retracted Publication" and "Retraction of Publication", and by DOI, for
  records with no PMID, against Crossref's record (which carries the Retraction Watch data). The check is repeated on the
  day the analysis tables are fixed, and both dates are recorded. A retracted paper is excluded (`retracted`) and shown as
  its own line in the PRISMA flow; a retraction or correction notice is not a study. A paper the check cannot reach is
  not treated as retracted.
- **Eligibility and extraction.** The same two passes read each text with the extraction form; disagreements are
  settled by a re-reading with both readings shown by `claude-sonnet-5-5` (the adjudicator is the same model as the
  primary reader, in a fresh session; it is not an independent reader), and the choice and its reason are logged
  (`pem.review.reconcile`). The readers supply structured fields; the rules below turn them into decisions in code
  (`pem.evidence.screen`, which wraps `pem.evidence.eligible`), so the same rule is applied to every paper.
- **Include** (reason code `include`):
  - people living in India, or Indian results reported separately in a multi-country study;
  - a chronic or repeated pesticide exposure: occupational (farm work, spraying, manufacture, retail), residential or
    proximity, dietary, or measured in body fluids or tissue. Exposure route and assessment method are always
    extracted. People with repeated occupational exposure stay in whenever they were tested, including during or just
    after the spraying season;
  - a cohort, a case-control study, a cross-sectional study with an unexposed comparison group or an exposure gradient,
    or an ecological study (its own design group, never counted as association evidence);
  - an outcome in one of the ten main groups (layer `main`) or a genotoxicity or cholinesterase biomarker (layer
    `biomarker`). A study with both kinds of outcome is extracted for both (see "Scope").
- **Exclude**, with one reason code each, tested in this order: `diaspora` (people of Indian origin living outside
  India); `not_india` and `india_not_separable`; `animal_or_in_vitro`; `review` (the primary studies of a review are
  screened on their own); `acute_poisoning`; `poisoning_sequelae` (survivors of poisoning and their later outcomes,
  such as delayed neuropathy or cognitive deficit after poisoning: excluded with acute poisoning, by the author's
  decision of 17 December 2026); `out_of_scope_outcome` (an outcome named as psychiatric, reproductive or endocrine);
  `no_comparison` (a case report, a case series without comparison, or a cohort or cross-sectional study with no
  comparison group or gradient). The readers may also write `duplicate_text` and `not_obtained_text` before the rules
  run. At title and abstract the readers use a shorter list (`docs/prompts/ta_screen.md`) and fold
  `india_not_separable` into `not_india`; the two are told apart at full text. `retracted` is not a reader's code: it is set by the retraction check (see "Retractions") and appears as its own
  line in the PRISMA flow.
- **Four codes are not exclusions**: `outcome_unclassified`, `india_separability_unclear`, `comparison_not_stated` and
  `poisoning_to_adjudicate` (see "Deviations and adaptations").
- **No poisoning exclusion is final without adjudication.** The poisoning rule runs on the readers' `exposure` and
  `outcome` text. Every record it would exclude is kept and goes to the adjudicator with the words it matched
  (`matched_phrase`) and its provisional code, never to a silent exclusion (`pem.evidence.screen`). The adjudicator reads
  the paper: chronic or repeated exposure that people were tested for stays in, however the paper words the condition
  ("chronic poisoning", "intoxication"); an acute episode, or survivors' later outcomes, go out with the matching code.
  **At title and abstract** (`pem.review.ta_route`), a record that either pass includes goes to full text. A record both
  passes exclude goes to the adjudicator, with both reasons and the abstract, whenever either pass gave a poisoning
  reason: both passes saying poisoning, or one saying poisoning and the other a different exclusion reason. It is never
  dropped silently. If the adjudicator keeps it, it proceeds to full text as an ordinary include, and the full-text
  poisoning rule above applies there independently. The author is not asked to settle poisoning records: the author check
  remains a single hold.
- **Units.**
  - A **study** is one study population. Several papers from the same population are linked and counted once, with the
    most complete report as primary (`pem.evidence.link_reports`: report type, then full text over abstract only, then
    the later year). Population labels are reconciled across independently read papers before linking: the distinct
    labels are listed with first author, State, period and sample size, a `claude-sonnet-5-5` pass (`docs/prompts/population_group.md`) groups labels that
    name the same population (same place, years and recruitment), the grouping is logged and deposited
    (`data/extraction/population_map.csv`), and `link_reports` runs on the reconciled labels.
  - An **association record** is one study x pesticide (molecule or class) x outcome group. Tables report studies and
    records side by side, so neither inflates the other.
  - **All reports of a linked study keep their association records.** The study is the unit for counting studies, but
    the molecules a study names are collected across every one of its reports. If the same study x pesticide x outcome
    group is reported in two papers it is one record, taken from the primary report. A molecule named only in a
    non-primary report still counts for the study.

### Naming and the three linkage levels

Names are normalised through `pem.names.resolve`: the alias table `data/literature_aliases.csv` first (metabolites,
isomers, class and unspecified phrases), then study 24's synonym table. A name that neither knows is returned as
`unresolved` and is never guessed; it is settled at adjudication. If adjudication cannot identify it (a trade name, for
example) the record goes to class level when the class is known and to `unspecified` otherwise; the number of records
that end there is reported. Any alias added is logged in `docs/DEVIATIONS.md` before the linkage tables are computed,
with "results seen: yes", because the study that carried the name has been read.

- **A study "names" a molecule when the molecule is an analysed exposure with a reported result** (an estimate or a
  stated finding for it). A study that measures twenty residues but reports a result only for their sum names the sum
  (for example total HCH, or the class), not each of the twenty.
- **Metabolites map to their parent** (p,p'-DDE to DDT) and **isomers to the parent active** (alpha-, beta- and
  gamma-HCH to HCH), with lindane kept as its own registered entry (a decision of the study design, listed here).
- Every record has one of three linkage levels (`pem.linkage`):
  - **The code writes `level`, not the reader.** The value from `pem.names.resolve` replaces whatever the reader wrote,
    as it does for `active` and `cls`, so a reader's slip cannot move a record between levels. The one exception is a name
    the tables return as `unresolved`, which the adjudicator settles (see below).
  - `molecule`: an active, metabolite or isomer, linked to the register;
  - `class`: a study that names only a class (for example "organochlorines"); it is reported as "class only, not
    linkable to a molecule". It counts in the evidence map but not in the molecule-level linkage;
  - `unspecified`: a study naming only "pesticides" or "agrochemicals". It counts in the evidence map and never for any
    molecule or class.
- **Chemical classes** (`data/class_taxonomy.csv`, mapped onto study 24's pesticide classes): organochlorine,
  organophosphate, carbamate, dithiocarbamate, pyrethroid, neonicotinoid, azole (triazole and other azoles), phenoxy
  herbicide, bipyridyl, triazine, other.
- **Molecules India never registered.** The Indian literature names molecules that are on neither CIB&RC list, and a
  study of them must be recorded at molecule level, not pushed to class level (which would move it out of the molecule
  counts). `data/class_taxonomy.csv` therefore carries six literature molecules flagged `not_in_register`:
  hexachlorobenzene, methoxychlor, mirex, chlordecone (organochlorines), rotenone (class `other`) and diquat
  (bipyridyl). Their status is `not_on_register` and their Fig. 3 group is `refused_or_never_registered`. The list is
  closed: a test names the six, and a seventh is added only by editing that test in the same commit as a dated entry in
  `docs/DEVIATIONS.md`. The six were chosen before any search, from knowledge of the Indian organochlorine body-burden and
  Parkinson's disease literature (the banned list was swept as well: every name on it already resolves), and were added
  on 17 December 2026 (see "Changed before registration").
  Every other active in the file is a key of study 24's register universe.

### Counting rules (`pem.linkage`)

- A study counts once per molecule it names, however many outcome groups or records it has.
- A study that names a class and some of its members counts once for each named member and as class-only for the other
  members of that class, never twice for the same molecule.
- **Ecological** means that exposure and outcome are both measured only for areas or groups (a village, district or
  State) and never for individuals. A comparison of exposed and unexposed villages with individual-level outcome data is
  not ecological. Ecological studies are left out of the main molecule and class counts and the headline; Table 3's
  supplement shows, in a separate column, how many ecological studies name each molecule, and that column is never counted
  as association evidence (`pem.linkage.ecological_coverage`). Biomarker studies are a separate count.
- Zero is reported as 0 and always sits beside the class-only count and the hazard classification, with one exception:
  a target whose chemical class is `other` (the residual bucket, not a class) has no class-only count, because no study
  can be recorded under `other` (an alias may not map to it, and a class-level record under it is refused). For those
  targets Table 3 prints **n/a**, never 0, in the class column. There are **24 of the 35 tier 3** targets (83 of all 126
  on the gap list, tier 2 included), so for two-thirds of the main list the class column carries no information, and the
  paper says so beside Table 3. The molecule count is a real zero for every target.

### Studies to register (Table 2, `pem.linkage.studies_to_register`)

One row per molecule studied (main layer, individual-level designs). For each: status in India today
(`pem.names.status_today`: one status per molecule using study 30's definitions, with a use note, for example DDT is
"banned for agriculture; public-health vector control only"); the number of registered food crops and of food pairs
without a residue limit (study 24); hazard (below); the number of studies and of association records, by outcome group;
and the direction of the reported associations.

**Direction.** `direction` is what the paper reports for that pesticide and outcome: `positive` (higher frequency or
worse function in the exposed or higher-exposure group, reported as an association by the authors or with a confidence
interval that excludes no difference), `null` (no difference or no association reported), `inverse` (lower frequency or
better function in the exposed, reported as such), `mixed` (different directions across the sites or tests pooled in one
row), `not_reported`. **Tie-break:** where the paper prints a confidence interval, the confidence interval decides when it conflicts with the
authors' wording (a paper that says "no significant association" but prints an interval that excludes no difference is
`positive` or `inverse`; one that says "significant" with an interval that contains it is `null`); where there is no
interval, the authors' stated significance decides. The rule that fired is recorded on every association row in
`direction_rule` (`interval`, `authors`, or `not_applicable` for `not_reported` and `mixed` rows;
`pem.evidence.direction_rule_problem` checks it), and the verification pass checks `direction` against the same rule. We
compute no p-value of our own and recompute no interval. Table 2 reports the
number of association records in each direction as extracted; the records are not summed into a vote, and no direction
is derived for a study from several records.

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
  study 25 versions pinned above, the census holds 1,689 registered food pairs, of which 915 are `registered_no_mrl`
  (54.2%; study 24's published figure). The count does **not** filter on the census column `registered_pesticide`: seven
  of the 915 rows (ethaboxam 2, ipconazole 4, tolpyralate 1) carry `registered_pesticide = False`, study 24 counts them,
  and filtering them out would give 908 (`pem.linkage._food_pairs`; both numbers are pinned in a test). The same quirk
  could have mislabelled targets in Fig. 3, so a molecule with a registered pair in the census is **never labelled
  `not_on_register`**: four gap-list targets (ipconazole, ethaboxam, tolpyralate and carbon tetrachloride) had no name
  match on the CIB&RC registered list, or carry `registered_pesticide = False`, and are `registered`
  (`pem.names.status_today`; a banned status is kept). The gap list is 35 tier 3
  pesticides (the main table) and 91 tier 2 pesticides (the supplementary table, with their flags shown). Every one of
  the 35 has at least one food pair without a residue limit. A flag filter on tier 2 (any IARC group, US EPA
  descriptor, CLP carcinogenicity or STOT RE nervous-system class, or an AChE inhibitor) would pass 85 of 91, so it adds
  nothing, and all 91 are listed.
- For each: the number of Indian human studies naming the molecule (or its parent, metabolite or isomer), the number
  naming only its chemical class, and the number of biomarker studies, with its hazard classification beside the counts.
  The headline is the molecule-level count of main-layer individual-level studies ("Primary measure"); the class column
  sits beside it, except where the class is `other` (24 of the 35, see "Counting rules"), where it reads n/a.
- **Biomarker records count at molecule level only.** A biomarker study that names only a class (urinary dialkyl
  phosphates for organophosphates, 3-PBA for pyrethroids) counts in the biomarker layer but for no individual target in
  Table 3. Table 3 says so in a footnote.
- The census, hazard table and registers are fixed inputs, so the gap list is fixed before the search is run.

### Regulatory status for Fig. 3 (`pem.names.fig3_group`, `pem.linkage.status_shares`, `pem.linkage.no_study_share`)

Study 30's status of each molecule studied is grouped as: registered (including restricted, and registered with a banned
formulation); banned or withdrawn (including banned for agriculture with a public-health use, marked); refused or never
registered; class only; unspecified. A study counts once in each group it falls in, so the groups can sum to more than the number of studies and are never
divided by a total. **Ecological studies are in neither half of the figure**: the status counts and the no-study share
use the same population, main-layer individual-level studies (`_main_individual`). The share it is shown against is the
share of the 35 tier 3 pesticides with no included main-layer, individual-level, molecule-level Indian study (the primary
measure), with the same share for the 91 tier 2 pesticides beside it.

### Risk of bias (`pem.evidence.ohat_tier`)

- **Main layer:** the OHAT/NTP risk-of-bias approach for human observational studies, rated on three key domains, each
  `definitely_low`, `probably_low`, `probably_high` or `definitely_high`:
  - confounding: does the design or analysis account for important confounding and modifying variables (age, sex,
    smoking, alcohol, other occupational exposures, socioeconomic position)?
  - exposure: can we be confident in the exposure characterisation (a job title alone, or recall, is weaker than
    records, environmental or biological measurement)?
  - outcome: can we be confident in the outcome assessment (standard diagnostic criteria, registry or clinical
    confirmation, a validated test, assessors unaware of exposure, against self-report)?

  The response options are the handbook's (printed p. 36): definitely low is direct evidence of low risk-of-bias
  practices; probably low is indirect evidence, or deviations that would not appreciably bias the results; probably high
  is indirect evidence of high risk-of-bias practices, or insufficient information; definitely high is direct evidence of
  high risk-of-bias practices. A domain a paper does not report is therefore at best probably high.
- Tier `1` is all three low; tier `3` is any one definitely high or at least two high (probably or definitely); tier `2` is
  everything else; `not_assessable` is any abstract-only record, whatever the ratings. No study is excluded for its tier;
  the tier is reported with every association record.
- **Biomarker layer:** a four-item checklist (comparison group, laboratory blind to exposure group, adequate sample size,
  smoking and age controlled or matched), reported item by item and never combined into a tier.

### Verification and the author check (`pem.check`)

- **Verification of every estimate.** Every extracted effect estimate and direction gets a full second-model
  verification pass (`docs/prompts/verify.md`, `claude-sonnet-5-5`, in a session that took no part in extraction). It
  compares `estimate`, `ci_low`, `ci_high`, `direction` and `effect_measure` (`pem.check.verify_compare`). Numbers are
  compared as printed numbers (1.8 equals 1.80; 1.83 does not equal 1.8; the comparison is exact, with no rounding) and
  text without regard to case. A verifier row of `wrong` and a row of `unverifiable` both go to adjudication: every
  disagreement is settled against the paper by a `claude-sonnet-5-5` adjudication read and logged. The verdict file the
  verifier writes is converted to a verifier value frame by the code that calls `pem.check.verify_compare`, so the
  comparison is made by code and not by the verifier's own judgement of "close enough".
- **The author check is one hold of up to 80 items**, drawn with **seed 27**, and the drawn ids are written into the
  workbook sent to the author at draw time (`pem.check.write_sample`):
  - **60 association records**, stratified by layer (`pem.check.draw_sample`): allocation proportional to stratum size,
    at least 10 records from each non-empty stratum (a stratum with fewer than 10 gives all it has). If fewer than 60
    association records exist, the author checks all of them. **The unit is the association record**, not the paper;
    paper-level fields repeat across a study's records and are checked on each;
  - **20 papers excluded at full text**, a simple random sample with the same seed (`pem.check.draw_excluded`; all of
    them if there are fewer than 20), so that a wrong exclusion can be caught. Every exclusion the rules make is
    otherwise final once both readers agree.
- **The key is the value after verification and adjudication**, not the primary extraction. The author's answers are
  compared with it on a **fixed list of twelve fields**, each read from a named extraction column
  (`pem.check.AUTHOR_CHECK_FIELDS`, `AUTHOR_FIELD_COLUMNS`): molecule (`active`), class (`cls`), outcome
  (`outcome_text`), outcome_group, design (`design_group`, the design group and not the free-text design, so that the
  ecological label is what the author checks), comparison, effect_measure, effect_estimate (`estimate`), ci_low, ci_high,
  direction, rob_tier. A blank in both key and answer is an agreement only for the three fields that can legitimately be
  empty (effect_estimate, ci_low, ci_high); in any other field a blank in both is a disagreement. For a field that
  cannot apply to a record the key writes the placeholder `n/a`: `molecule` for a class-only or unspecified record, and
  `class` for an unspecified record (`pem.check.author_key`); the author writes `n/a` there too, and `n/a` in both is an
  agreement. Without it every class-only record would count as a disagreement and force a redo of `molecule` for a reason
  unrelated to extraction error.
- **Error rate and redo.** `pem.check.error_rate` gives the share of checked cells (record x field) that differ, and
  `error_rate_by_field` gives each field's denominators (records checked, records blank in both, records where the field
  applies), so that the dilution by empty fields is visible. The redo is judged per field, on the records where the field
  applies: a field whose rate is **strictly above 5%** (`pem.check.needs_redo`, `fields_to_redo`; exactly 5% does not
  trigger it) is redone across all records, as in study 31 (DEV-11 there), and the redo is logged. **A field can trigger a
  redo on its own only if at least 20 records in the sample have that field applicable** (`MIN_APPLICABLE`); below 20 the
  field's rate is reported and cannot alone trigger one (one error in 19 applicable records is 5.3% and would force a full
  redo on noise). **The overall rate still applies regardless:** if it is strictly above 5% and no field qualifies, every
  field with at least one disagreement is redone. For the excluded papers, one
  wrong exclusion in the 20 is not a rate: each wrong exclusion is corrected, the reason for the error is looked for across all
  exclusions with the same reason code, and the finding is reported.

### Reproducibility

Tests are written before the code. Numbers flow from code into the manuscript by tokens. References are checked against
PubMed. Figures are inspected before the final version. The code is MIT licensed; the plan, protocol documents and curated
tables are CC BY 4.0.

## Deviations and adaptations

These are the places where the registered method adapts or interprets a published convention, or where a code returns
something that must not be misread. They are stated here so that they are not discovered later.

- **OHAT tiering adaptation.** The map rates three key domains, not the handbook's full item set, so the handbook's
  condition on "most other applicable items" cannot be applied. Both ends of the tiering depart from the handbook's Table
  6: **tier 1** ("all three key domains low") drops the handbook's further requirement of low risk on most other
  applicable items, and **tier 3** ("any key domain definitely high, or two or more high") replaces its "high for the key
  items and most other applicable items". The source is OHAT Handbook Table 6, "Example of Approach for Determining Tiers
  of Study Quality for Individual Observational Studies", printed p. 39 (PDF p. 44), with the discussion of key elements
  on printed p. 38. Under the handbook, a study with two or more high key ratings still falls in tier 2 when most other
  items are low (handbook example 3); under this adaptation the same study is tier 3, so the adaptation is stricter than
  the handbook. The tier is a descriptive label on the map; no study is excluded on it.
- **Hazard.** Study 25's tiers cover only the 226 pesticides with at least one food pair lacking a residue limit. Every
  other molecule is reported with its published IARC, US EPA, CLP and WHO classifications and
  `basis = "not tiered by study 25"`; this study assigns no tier. A flag reads `"not matched"` when a source could not be
  searched for that molecule, which is distinct from `""`, meaning searched and not classified. CAS numbers for hazard
  matching are in `data/molecule_ids.csv` (72 molecules of the register universe plus the six literature molecules not on the register, fixed before the search; none is one of study 25's 226). A
  molecule the search finds that is not in that file carries `"not matched"` until its CAS number is added, and each
  addition is a dated, logged data entry.
- **Four routing codes that are not inclusions.** `outcome_unclassified` (an outcome the rules cannot place, or none
  given), `india_separability_unclear` (a multi-country paper with no answer on separable Indian results),
  `comparison_not_stated` (an abstract-only paper silent about a comparison group) and `poisoning_to_adjudicate` return
  `keep = True` with a reason other than `include`: the study is kept and sent to adjudication, because the rule cannot
  tell. **Included studies are counted by `reason == "include"`, never by `keep`**, so that no routing code inflates the
  included set. Only an outcome named as psychiatric, reproductive or endocrine is `out_of_scope_outcome`; an
  unrecognised outcome is never excluded by the rule.
- **Generic neurological outcomes.** Tremor, neurodegeneration, neurotoxicity, motor deficits, neurological symptoms or
  disorders, and the symptoms and signs ataxia, gait disturbance, paraesthesia, numbness, epilepsy, muscle weakness, and
  neurological impairment or abnormalities in adults, are grouped as `adult_function`. This is a classification decision
  of ours, not a published convention. In children the same words group as `neurodevelopment`; "nerve damage" groups as
  `neuropathy`; "motor development", "learning disability" and "developmental disorders" group as `neurodevelopment`.
- **Adult cognitive test scores.** Cognitive and memory tests in adults (MMSE, MoCA, memory) group as
  `dementia_cognitive`, not `adult_function`, because the rule reads them as the cognitive group before it reads
  measured function. The design lists cognitive test scores as measured function; this grouping is our classification
  decision, and Table 1 shows the test names so that the choice can be seen.
- **Ecological studies** are included as their own design group and never counted as association evidence. They are
  excluded from the `register_to_studies` counts, so that Table 3 reconciles with `studies_to_register`; a separate
  supplementary column shows their molecule coverage, and sensitivity analysis (c) counts them.
- **Biomarker records count at molecule level only** (see "Register to studies"). A study with both kinds of outcome
  appears in both layers, and the number of such studies is reported.
- **Fenitrothion and DDT** are the two restricted actives shut out of agriculture entirely (fenitrothion keeps locust
  control in the scheduled desert area and public health; DDT keeps public-health vector control). They are the only two
  mapped to `banned_or_withdrawn` from `restricted_registered`. The decision comes from the explicit `agriculture_banned`
  column of `data/restriction_notes.csv`, not from the wording of a note; a restricted active with no row in that file
  stops the build and is not filed under "registered".
- **Salts and esters.** A parent key takes the most registered status among its salts and esters.
- **Poisoning wording.** The rule runs by regular expression on the readers' `exposure` and `outcome` text. Negations
  around the word "poisoning" ("no history of poisoning", "poisoning cases were excluded") keep a study in; a negation or
  conjunction between the words ("poisoning cases were not excluded", "poisoning patients and controls excluded") does
  not. The rule errs towards flagging, and a flag is not an exclusion: every flagged record goes to adjudication with the
  matched words (see "Rules"), so a chronic-exposure paper that says "poisoning" is read by the adjudicator and not
  dropped. The PRISMA flow reports the number of poisoning records, how many were settled as included, and how many as
  `acute_poisoning` and `poisoning_sequelae`.
- **Safety filter.** The model API may stop a batch about cancer. The fallback is smaller batches, then re-routing, and
  every stop is logged as a deviation.

## Display items

- **Fig. 1:** PRISMA 2020 flow (main analysis and biomarker layer), with the non-English count at each stage, the
  abstract-only box, the retracted line and the poisoning counts.
- **Table 1:** characteristics of the included studies by outcome group: design, State, period, exposure route,
  exposure-assessment method, sample size and risk-of-bias tier.
- **Fig. 2:** the evidence map, pesticide class or molecule x outcome group, showing the number of studies, the
  risk-of-bias tier and the direction of the reported association.
- **Table 2:** studies to register.
- **Table 3:** register to studies, the gap list: the 35 tier 3 pesticides, with molecule and class study counts and the
  hazard classification beside them, and the primary measure and its three sensitivity analyses. The 91 tier 2
  pesticides go in a supplementary table, with a column of ecological studies.
- **Fig. 3:** where the Indian evidence sits, by the status of the pesticides studied (registered, banned or withdrawn,
  refused or never registered, class only, unspecified), against the share of the 35 tier 3 pesticides with no
  main-layer, individual-level, molecule-level Indian study, with the tier 2 share beside it.
- **Table 4:** the biomarker layer (pesticides, markers, direction, checklist items), including the biomarker records of
  studies that are also in the main layer.
- **Supplement:** search strings, screening and extraction sheets, risk-of-bias ratings, the full linkage tables, the
  adjudication log, the hand-search log, the author-check workbook and the deviations log.

## What had been seen before registration

- **Literature feasibility check (PubMed, 17 December 2026).** The counts came from PubMed E-utilities `esearch` with
  `rettype=count`: one base query (a pesticide-term block AND an India block AND a cancer-or-neurological-outcome
  block), the same base with `Humans[Mesh]`, the same base with `review[pt] OR systematic[sb]`, and then the base AND
  `Humans[Mesh]` AND each chemical-class term block in turn. No titles were retrieved for any of those counts:
  - 229 records for the base query;
  - 158 of them tagged `Humans[Mesh]`, and 38 reviews;
  - among the human-tagged records, the classes named: organochlorines 42, organophosphates 32, pyrethroids 4, and
    glyphosate, paraquat, mancozeb, atrazine, 2,4-D or imidacloprid 3 (the six modern actives).

  The pesticide block used for the 229, 158 and 38 counts was, verbatim:
  `(pesticid*[tiab] OR insecticid*[tiab] OR herbicid*[tiab] OR organophosph*[tiab] OR organochlor*[tiab] OR pyrethroid*[tiab] OR "Pesticides"[Mesh])`.
  It was later widened with `fungicid*[tiab]` and then `carbamate*[tiab]` for the class-stratified counts, so those
  counts and the 229 did not come from an identical string. **The India block and the cancer-or-neurological outcome
  block were not retained**, so the feasibility counts are **not reproducible**, and nothing in the analysis depends on
  them. The feasibility query is **not** the registered `main_pubmed` string, which returns more records. The reproducible figures
  are counts of the registered string in three successive forms, each taken as a count only (`esearch` with
  `rettype=count`, PubMed, no records retrieved) on 17 December 2026, on the same day:
  1. **First form** (generic pesticide words, with the cancer and neurological terms as first written): **1,178** records.
  2. **Second form** (the final review added wildcard stems for plural forms, the terms sarcoma, glioma, glioblastoma,
     melanoma and neuroblastoma, and the spellings endosulphan and chlorpyriphos): **1,206** records.
  3. **Registered form**, the one printed in the appendix (a molecule-name arm of 272 names added to the pesticide block,
     further cancer terms, and the outcome MeSH headings added to the outcome block): **1,810** records. The same string
     without seven spellings added later on the same day (`copper sulphate`, `epoxyconazole`, `profenophos`,
     `thiomethoxam`, `decamethrin`, `BHC`, `benzene hexachloride`) returned 1,795.

  The registered form widens retrieval on purpose: a paper that names a molecule is found whether or not its abstract also
  says "pesticide", which the claim "no Indian study names molecule X" requires. The larger screening load is the accepted
  cost. A count is not a retrieval of records; the three are given so that the differences between the strings are stated
  and not left to be inferred.

  **The molecule arm is expected to bring in non-human and non-pesticide records.** Widening the pesticide block
  added about 589 records, roughly 490 of them from seven terms: `rotenone` (286), `carbon tetrachloride` (64), `epn` (16),
  `copper sulfate` (15), `2,4-D` (11), `nitrobenzene` (9) and `HCB` (4). Most are Indian animal-model and chemistry papers.
  Two terms match things that are not pesticides at all: `epn` matches ependymoma, and `HCB` matches the "hot cross bun
  sign" and a bacterial clone paper. Screening removes these records, and the PRISMA flow shows them as exclusions at title
  and abstract, so that no reader is surprised by the size of that step. Every term is kept: the widening can only add
  records, never push towards "no study", so its cost is screening load, and dropping a term would risk a lost study.

  **How far these counts were checked.** The PubMed count of 1,810 was obtained live on 17 December 2026 by sending the
  long string in the body of a POST request to `esearch`. The Europe PMC transport was also verified live that day, after
  the service had returned 503 and 500 errors earlier: a POST to `searchPOST` for one known record returned that record.
  The registered Europe PMC strings were then counted live, count only, by POST (`pageSize=1`, no records read): the
  main string **1,796** records and the biomarker string **1,142**. The registered `main_europepmc` string first
  returned **74** records, against PubMed's 1,810, and returns 1,796 after one change: every MeSH term of a Europe PMC
  string is now wrapped in its own parentheses (`OR (MESH:"X")`, not `OR MESH:"X"`), and a test enforces it. The
  mechanism, shown on 17 December 2026 (counts drift by a handful of records between runs): in the unparenthesised form
  the terms before the MeSH term are discarded. `TITLE_ABS:cancer* OR MESH:"Neoplasms"` returns 4,561,780 records, and
  adding `TITLE_ABS:glioma*` to that chain returns exactly the same 4,561,780, so the preceding terms contribute nothing
  and the result is whatever the MeSH clause resolves to alone. In the parenthesised form the same addition counts:
  `TITLE_ABS:cancer* OR (MESH:"Neoplasms")` returns 3,017,038 and, with `TITLE_ABS:glioma*` added, 3,089,629. **In
  isolation the unparenthesised form widens the count; it narrows only when the discarded chain sits inside a larger AND
  structure, as in the registered string, so a reader who reproduces it out of context will see an increase.** The
  biomarker string had the same fault and is corrected the same way. No record of either Europe PMC search has been
  retrieved. A short query proves the transport but not that a string of several thousand characters is accepted, so Phase
  2 runs `pem.fetch.europepmc_preflight` against the live service before any real search. It runs
  `pem.fetch.europepmc_post_smoke_test` (one trivial query with a known count of exactly one record) and also POSTs the
  real `main_europepmc` string count-only (`pageSize=1`) and requires an integer `hitCount`, and it records it as the
  Europe PMC count before any search runs. Phase 2 does not start until both pass. If either fails, the fault is fixed and
  recorded as a deviation before any search is run.
- **Reviews found, and what was read.** One `esummary` call listed the most recent review-type records with their uid,
  year, journal and title. **Titles were read for roughly 10 to 20 records.** Further `esearch` and `esummary` calls on
  review-type records, made before registration, read more titles and one abstract. That is how three reviews were
  found. All are known and none is part of the evidence; their reference lists are searched as the plan says, and the reviews themselves are
  excluded:
  - a 2019 narrative review of farm workers (PMID 30411285);
  - "A Systematic Review of Occupational Cancers in the Indian Sub-continent" (*Cureus*, January 2026; PMID 41658654;
    doi 10.7759/cureus.101061);
  - "A systematic review of pesticide exposure, associated risks, and long-term human health impacts" (Shekhar C, Khosya
    R, Thakur K, Mahajan D, Kumar R, Kumar S, Sharma AK; *Toxicol Rep* 2024;13:101840; PMID 39717852; doi
    10.1016/j.toxrep.2024.101840). It searched Scopus and Web of Science for 2000 to 2024, meta-analysed where the studies
    were homogeneous enough, and reports associations with cancer, neurological disorders and endocrine disruption.
- **The Cureus review and the novelty claim.** A review of occupational cancers in the Indian sub-continent (PMID
  41658654) overlaps with this study in geography and in cancer outcomes. The novelty claim does not depend on there being
  no such review: it rests on the molecule-level map across cancer and neurological outcomes, for every exposure route,
  and on the two-way linkage to India's pesticide register.
- **How this study differs from the nearest review.** The Toxicology Reports review is global and not restricted to
  studies of people living in India; it does not search PubMed or Europe PMC; it reports associations narratively and
  does not map which molecules have been studied; and it makes no link to a regulatory register. This study's
  contribution is the India restriction, the molecule-level map, and the two-way linkage to India's register and to the
  list of pesticides registered without a residue limit. The plan does not claim that no review exists: it claims that
  no systematic review or evidence map restricted to studies of people living in India is known to the author, and none
  that links the evidence to India's pesticide register.
- **The hypothesis was formed from those counts.** The expectation that the Indian evidence concentrates on
  organochlorines, and that the gap would be the headline, was formed from the class-stratified counts above, before the
  protocol was written.
- **Study 25 tiers.** The tier counts of the hazard table (226 pesticides: 35 tier 3, 91 tier 2, 75 tier 1 and 25 data-poor)
  and the names in it. The study 24 census count (915 `registered_no_mrl` food pairs) and the gap list built from
  it (35 tier 3 and 91 tier 2) were also computed during the build. They depend on the registers and the hazard grades
  and on no literature record.
- **Code and fixtures.** The code was tested on invented example records and on the pinned register tables. The alias
  table, the class taxonomy and the outcome vocabulary were written before any search, from knowledge of how Indian
  papers name pesticides and outcomes; no search result was read to build them.
- **The 72 molecules in `data/molecule_ids.csv`.** None is among study 25's 226 graded pesticides. They are the
  pesticides the Indian literature is expected to name that study 25 did not grade: first the twenty the literature is
  known to name most (DDT, endosulfan, HCH, lindane, malathion, atrazine and similar), then every other ungraded
  organochlorine and organophosphate, the N-methyl carbamates, some dithiocarbamates, phenoxy herbicides, triazines and
  pyrethroids, each with a CAS number found in an archived source. They were chosen from the register and the class
  taxonomy and from knowledge of the Indian literature, not from any molecule-level literature count (none was run); the class
  counts above had been seen. Hazard flags were read from the archived IARC, US EPA, ECHA and WHO documents for these 72
  molecules and, on 17 December 2026, for the six literature molecules that India never registered (hexachlorobenzene,
  methoxychlor, mirex, chlordecone, rotenone, diquat), which are also in the file.
- **The author's Parkinson's disease project.** The author has a separate project on Parkinson's disease evidence. In its
  ranked list of candidate interventions (`candidate_interventions_ranked.csv`, in `PD_AI_Evidence_to_Discovery_Project`),
  "Pesticide exposure reduction" is the top row, at 83 of 100, and the project's manuscript abstract says the
  highest-ranked strategies were pesticide-exposure reduction and structured exercise. It is not a data source. Its
  numbers are not used as evidence, and it is cited only if it is published. Reading it exposed no Indian pesticide and
  health study to this team: its search concepts are Parkinson's disease in general, and its Indian section is a policy
  framework, not a list of studies.
- **Not seen:** no systematic search had been run, no title, abstract or full text had been screened beyond the titles and the one
  abstract above, and no association table had been computed from literature records.

## Changed before registration, after independent review

Corrections made to the code and the data files after independent reviews of the build, each covered by a test:
- `outcome_group` read "cancers of the lymphatic and haematopoietic system" and "hematologic malignancies" as solid
  tumours; they are `haem_cancer`.
- "Women with children", "whose children" and "childbearing" are not a child population; a cancer in such women is not
  `childhood_cancer`.
- The poisoning-negation rule let "poisoning cases were not excluded" and "poisoning patients and controls excluded"
  pass as "no poisoning"; they no longer do.
- Commonly used phrasings of in-scope outcomes (ataxia, gait disturbance, paraesthesia, numbness, epilepsy, nerve
  damage, neurological impairment and abnormalities, muscle weakness, motor development, learning disability,
  developmental disorders) were added to the vocabulary, to reduce adjudication load.
- An outcome the rules do not recognise is routed to adjudication, not excluded.
- The provenance of three ISSNs in the hand-search definition now names the catalogue each was read from.

Changes made after the independent review of this plan (17 December 2026), each covered by a test where it is a number
or a rule:
- The primary measure, hypothesis, refutation condition and three sensitivity analyses are stated, with the population
  the measure covers (35 of the 226 that study 25 graded).
- Every poisoning exclusion by the rule is routed to adjudication with its matched words; no poisoning exclusion is
  final without it.
- The author check has a defined unit, key, field list, blank rule, fallback for fewer than 60 records, and a second
  stratum of 20 full-text exclusions; the drawn ids are written into the workbook at draw time.
- Studies with both kinds of outcome are extracted for both and counted in both layers, with the overlap reported.
- An abstract silent about a comparison group is routed to adjudication and not excluded.
- Study 30 is cited as an input; the hand search, search date, update, backward-citation, retraction, unresolved-name,
  "names a molecule", population-linkage, prompt-freeze, adjudicator and reader-correlation rules are stated.
- The direction, ecological and risk-of-bias response rules are stated; the tier 1 departure from OHAT is stated.
- The outcome-group order, the adult cognitive grouping, the reason codes and the Fig. 3 share are made to agree with
  the code, and `no_study_share` and `headline` were added to compute them.
- The feasibility counts are disclosed as what they were (class-stratified counts, with titles read for 10 to 20
  records), the registered string's count is given, the hypothesis's origin is disclosed, the Cureus review is cited and
  the Parkinson's project is cited to its source.
- The page given for the OHAT response options in `docs/EXTRACTION_FORM.md` was corrected (printed p. 36).
- Why Zenodo and not PROSPERO is stated.
- The nearest review (PMID 39717852) is cited and distinguished, and the novelty claim is limited to what can be defended.

Changes made after the second review (17 December 2026):
- The feasibility disclosure prints the pesticide block that was kept, says it was later widened, and says plainly that the
  India and outcome blocks were not retained, that the feasibility counts are not reproducible, and that nothing depends
  on them. Only counts of the registered string are reproducible: 1,810 for the registered form printed in the appendix, 1,206 for its second form and 1,178 for its first form (all 17 December 2026).
- The author-check frame maps all twelve fields to extraction columns (`design` is `design_group`), writes `n/a` in the
  key for fields that cannot apply (class-only and unspecified records), and gives the per-field redo a floor of 20
  applicable records, with the overall rate still applying.
- The prompts frozen with this plan now carry the rules the plan relies on: what "naming" a molecule means
  (`extract.md`), the default for an unresolved pesticide name (`adjudicate.md`), and a prompt for the population-label
  grouping pass (`population_group.md`).
- The title-and-abstract poisoning route is stated in three cases and coded (`pem.review.ta_route`): both passes say
  poisoning, one says poisoning and the other another reason, and the adjudicator keeping the record.
- `retracted` is no longer listed among the codes readers write; the Cureus review is distinguished from the novelty
  claim; "child bearing" is not a child population; the wording on the update search is flat ("none is planned") and
  "the relevant reviews" for backward citation is defined.

Changes made after the third review (17 December 2026):
- The author-check redo denominator excludes records where a field is `n/a` in both key and answer, so a majority of
  class-only records can no longer dilute the `molecule` error rate; the floor of 20 applies to the same applicable count.
- The literal word `none` is a value and not a blank: `effect_measure = none` is a legitimate extraction.
- Title-and-abstract readers' reasons are now required inputs to the route (`pem.review.ta_route`, `ta_keep`) and are
  read from the pass files (`pem.screen.routes`), so a poisoning-worded exclusion cannot be dropped by a call that omits
  them; `docs/prompts/adjudicate.md` has a title-and-abstract section.
- The primary measure is stated as counting main-layer association records; a biomarker record counts only in
  sensitivity analysis (b). All reports of a linked study keep their records.
- The reason-code lists in the prompts, the screening protocol and the plan agree (`duplicate_text`; `india_not_separable`
  folded into `not_india` at title and abstract) and are checked against each other by a test.
- The author-check redo rule in the screening protocol carries the floor and the overall-rate fallback; the verifier
  prompt no longer allows rounding; who writes `level` is stated.
- The plan says plainly that title-and-abstract exclusions are not audited by the author.

Changes made after the final whole-branch review (17 December 2026), all before the plan was deposited:
- **Search.** Single-word outcome terms now carry a wildcard (`leukaemia*`, `leukemia*`, `dementia*`, `neuropath*`,
  `polyneuropath*`, `autis*`, `cogniti*`, `tremor*` and others), because PubMed `[tiab]` does not stem and a plural form
  was missed; `sarcoma*`, `glioma*`, `glioblastoma*`, `melanoma*` and `neuroblastoma*` were added, which `cancer*` and
  `tumor*` do not reach; and the spellings `endosulphan` and `chlorpyriphos`, which the Indian literature uses. Each
  miss removes an includable study and raises the "no Indian study" count. The only single words without a wildcard are
  acronyms or assay names, each with a written reason in the YAML that a test enforces. A **molecule-name arm** was
  added to the pesticide block (272 names: all 126 gap-list targets, the six molecules India never registered, and every
  classed active of the taxonomy, with the spellings and trade names of `data/literature_aliases.csv`), because the claim
  "no Indian study names molecule X" cannot rest on a search that finds a study naming X only when it also says
  "pesticide"; `carcinogen*`, `retinoblastoma*`, `hepatoblastoma*`, `medulloblastoma*`, `astrocytoma*`, `meningioma*`,
  `myelodysplas*` and `lymphoproliferative*` and eight outcome MeSH headings were added to the main search. A test
  checks that every name resolves through `pem.names.resolve` and that every target is reached. Count-only searches on 17
  December 2026: **1,178** (first form), **1,206** (second form, wildcards and sarcoma, glioma and similar terms) and
  **1,810** (registered form); see "What had been seen before registration". Because the registered strings are several
  thousand characters long, `pem.fetch` sends them in the request body (`post=`), not in a URL.
- **Names.** Every key of the register universe now resolves from its own name, except four biological control agents (68 did not, among them paraquat, 2,4-D,
  maneb and MCPA), and the printed names and trade names the Indian literature uses resolve (Endosulphan, DDVP, 2,4-D,
  Toxaphene, Hexachlorocyclohexane, Roundup, Gramoxone and similar). **A trade name maps to its active ingredient at
  molecule level** (Roundup to glyphosate, Gramoxone to paraquat, Thiodan to endosulfan): this is a decision, because a
  paper that names a formulation has studied that active, and the note column of the alias table says "trade name". Each trade-name row records, in its `source` column, the
  authority that identifies the active (a manufacturer page, label, safety data sheet or standard reference). A name is
  matched whole: Ripcord is cypermethrin, Ripcord Plus is alpha-cypermethrin and has its own row, and any other variant of
  a trade name (Decis Combi, Fastac Duo, a Roundup lawn product) is unresolved and goes to a human. Roundup is read as
  glyphosate, a judgement call recorded in its row. Six literature molecules that India never registered
  can be recorded at molecule level (see "Naming").
- **Screening.** `pem.screen.collect` returns the reason with the decision and refuses an exclusion whose reason is not
  one of the nine title-and-abstract codes, so the poisoning route to the adjudicator is reached from the pass files and
  cannot be bypassed by a blank or misspelt reason.
- **Records.** `pem.search.Record` carries language, PMCID and publication types, which the stage-wise non-English
  count, full-text retrieval by PMCID and the retraction check depend on.
- **Full text.** The protocol and this plan name OpenAlex, the open-access source the code calls.
- **Fig. 3 and Table 3.** The status shares count the same population as the no-study share (ecological studies in
  neither); Table 3 prints n/a, never 0, in the class column of the 24 of 35 tier 3 targets (83 of 126) whose class is
  `other`, and analysis (a) is reported as identical to the primary measure for them.
- **Retrieval and ascertainment.** The registered search gained a molecule-name arm and outcome MeSH headings (above),
  with its count of 1,810; the plan states that abstract-only counts are lower bounds; a gap-list target is never labelled
  `not_on_register`; the plan states the non-English rule and that a trade name maps to its active; a molecule-level
  record must name a taxonomy key or is refused; the adjudicator's title-and-abstract output uses `include`, which
  `pem.screen.collect` reads; the CIB&RC lists are attributed to the study 24 archive.
- **Final independent check (17 December 2026).** The Phase 2 precondition for Europe PMC now also counts the real
  `main_europepmc` string by POST (the live count found that unparenthesised `MESH:` terms discarded the preceding terms of the Europe PMC
  strings; they are now parenthesised, and the main string returns 1,796 and the biomarker string 1,142); seven spellings were added to the molecule arm (272 names, count 1,810); the expected
  noise of the arm is disclosed; every trade-name row of the alias table records a source or has one of a closed set of
  plain notes; the Zenodo description reads "an evidence map".
- **The 915.** The count does not filter on `registered_pesticide`; the 1,689, 915 and the 908 that filtering would give
  are pinned in a test and explained above.
- **Direction.** A tie-break (the interval decides, else the authors' stated significance) and a `direction_rule` column.
- **Citation of study 30** is by its version DOI, which pins it; the concept DOI is named only as the concept. The
  study 31 audit-sample code, which contradicted the author-check rule, was deleted.

## Appendix: the registered searches

No language filter. No term for acute poisoning or self-harm: those records are excluded at screening. Generated by
`pem.queries.build_queries` from `data/search/evidence_map.yaml`, and compared with this text by a test.

### Main search, PubMed (`main_pubmed`)

```
((pesticide*[tiab] OR insecticide*[tiab] OR herbicide*[tiab] OR fungicide*[tiab] OR rodenticide*[tiab] OR agrochemical*[tiab] OR "agricultural chemical"[tiab] OR "agricultural chemicals"[tiab] OR organochlorine*[tiab] OR organophosph*[tiab] OR carbamate*[tiab] OR dithiocarbamate*[tiab] OR pyrethroid*[tiab] OR neonicotinoid*[tiab] OR DDT[tiab] OR DDE[tiab] OR endosulfan[tiab] OR endosulphan[tiab] OR HCH[tiab] OR hexachlorocyclohexane[tiab] OR lindane[tiab] OR aldrin[tiab] OR dieldrin[tiab] OR malathion[tiab] OR monocrotophos[tiab] OR chlorpyrifos[tiab] OR chlorpyriphos[tiab] OR glyphosate[tiab] OR paraquat[tiab] OR mancozeb[tiab] OR atrazine[tiab] OR "2,4,5-t"[tiab] OR "2,4-d"[tiab] OR "2,4 D"[tiab] OR "2,4-dichlorophenoxyacetic acid"[tiab] OR "2,4-D acid"[tiab] OR "2,4-dichlorophenoxy acetic acid"[tiab] OR "2,4-D amine"[tiab] OR abamectin[tiab] OR acephate[tiab] OR acetamiprid[tiab] OR aclonifen[tiab] OR afidopyropen[tiab] OR aldicarb[tiab] OR Temik[tiab] OR allethrin[tiab] OR "alpha-cypermethrin"[tiab] OR Fastac[tiab] OR ametryn[tiab] OR amisulbrom[tiab] OR anilofos[tiab] OR Aatrex[tiab] OR Gesaprim[tiab] OR "azinphos-ethyl"[tiab] OR "azinphos-methyl"[tiab] OR "benalaxyl-m"[tiab] OR bendiocarb[tiab] OR benfuracarb[tiab] OR "beta-cyfluthrin"[tiab] OR bifenthrin[tiab] OR bioallethrin[tiab] OR bitertanol[tiab] OR boscalid[tiab] OR broflanilide[tiab] OR bromadiolone[tiab] OR bupirimate[tiab] OR camphechlor[tiab] OR Toxaphene[tiab] OR captan[tiab] OR carbaryl[tiab] OR Sevin[tiab] OR carbendazim[tiab] OR Bavistin[tiab] OR carbofuran[tiab] OR Furadan[tiab] OR "carbon tetrachloride"[tiab] OR carbophenothion[tiab] OR carbosulfan[tiab] OR "cartap hydrochloride"[tiab] OR Cartap[tiab] OR chlorbenzilate[tiab] OR Chlorobenzilate[tiab] OR chlordane[tiab] OR chlordecone[tiab] OR Kepone[tiab] OR chlorfenapyr[tiab] OR chlorfenvinphos[tiab] OR chlorothalonil[tiab] OR Lorsban[tiab] OR Dursban[tiab] OR "chlorpyrifos-ethyl"[tiab] OR "Chlorpyrifos ethyl"[tiab] OR "chlorpyrifos-methyl"[tiab] OR "Chlorpyrifos methyl"[tiab] OR "Chlorpyriphos-methyl"[tiab] OR "Chlorpyriphos methyl"[tiab] OR "clodinafop-propargyl"[tiab] OR clomazone[tiab] OR clothianidin[tiab] OR "copper hydroxide"[tiab] OR "copper oxychloride"[tiab] OR Blitox[tiab] OR "copper sulfate"[tiab] OR "copper sulphate"[tiab] OR cyanamide[tiab] OR cyflufenamid[tiab] OR cyfluthrin[tiab] OR cypermethrin[tiab] OR Cymbush[tiab] OR Ripcord[tiab] OR cyphenothrin[tiab] OR cyproconazole[tiab] OR "d-allethrin"[tiab] OR dazomet[tiab] OR Dichlorodiphenyltrichloroethane[tiab] OR deltamethrin[tiab] OR decamethrin[tiab] OR Decis[tiab] OR diazinon[tiab] OR dicamba[tiab] OR dichlorvos[tiab] OR DDVP[tiab] OR Nuvan[tiab] OR dicofol[tiab] OR Kelthane[tiab] OR dicrotophos[tiab] OR difenoconazole[tiab] OR "dimethenamid-p"[tiab] OR dimethoate[tiab] OR Rogor[tiab] OR Tafgor[tiab] OR dinotefuran[tiab] OR diquat[tiab] OR disulfoton[tiab] OR edifenphos[tiab] OR "emamectin benzoate"[tiab] OR Thiodan[tiab] OR endrin[tiab] OR epn[tiab] OR epoxiconazole[tiab] OR epoxyconazole[tiab] OR ethaboxam[tiab] OR ethalfluralin[tiab] OR ethion[tiab] OR ethiprole[tiab] OR "ethylene dichloride"[tiab] OR etofenprox[tiab] OR fenazaquin[tiab] OR fenitrothion[tiab] OR Sumithion[tiab] OR fenobucarb[tiab] OR fenpropathrin[tiab] OR fenpyroximate[tiab] OR fenthion[tiab] OR Baytex[tiab] OR fenvalerate[tiab] OR ferbam[tiab] OR fipronil[tiab] OR flocoumafen[tiab] OR flonicamid[tiab] OR fluensulfone[tiab] OR flumioxazin[tiab] OR fluopicolide[tiab] OR flupyradifurone[tiab] OR flusilazole[tiab] OR "fluthiacet-methyl"[tiab] OR flutriafol[tiab] OR fluvalinate[tiab] OR fluxametamide[tiab] OR fomesafen[tiab] OR forchlorfenuron[tiab] OR formothion[tiab] OR "glufosinate-ammonium"[tiab] OR Roundup[tiab] OR "haloxyfop-p-methyl"[tiab] OR heptachlor[tiab] OR hexachlorobenzene[tiab] OR HCB[tiab] OR hexaconazole[tiab] OR hexythiazox[tiab] OR imazamox[tiab] OR imidacloprid[tiab] OR Confidor[tiab] OR imiprothrin[tiab] OR indoxacarb[tiab] OR ipconazole[tiab] OR iprobenfos[tiab] OR iprovalicarb[tiab] OR isopyrazam[tiab] OR "kresoxim-methyl"[tiab] OR "lambda-cyhalothrin"[tiab] OR leptophos[tiab] OR "Gamma BHC"[tiab] OR BHC[tiab] OR "benzene hexachloride"[tiab] OR Cythion[tiab] OR "Dithane M-45"[tiab] OR "Dithane M45"[tiab] OR "Indofil M-45"[tiab] OR "Indofil M45"[tiab] OR maneb[tiab] OR mcpa[tiab] OR mefentrifluconazole[tiab] OR menazon[tiab] OR mephosfolan[tiab] OR "mepiquat chloride"[tiab] OR mesotrione[tiab] OR metalaxyl[tiab] OR "metalaxyl-m"[tiab] OR metaldehyde[tiab] OR metamitron[tiab] OR methamidophos[tiab] OR methomyl[tiab] OR methoxychlor[tiab] OR metiram[tiab] OR metofluthrin[tiab] OR metrafenone[tiab] OR metribuzin[tiab] OR mevinphos[tiab] OR Phosdrin[tiab] OR mirex[tiab] OR Monocil[tiab] OR Nuvacron[tiab] OR myclobutanil[tiab] OR nabam[tiab] OR nitenpyram[tiab] OR nitrobenzene[tiab] OR oxadiargyl[tiab] OR "oxydemeton-methyl"[tiab] OR oxyfluorfen[tiab] OR paclobutrazol[tiab] OR Gramoxone[tiab] OR "Paraquat dimethyl sulfate"[tiab] OR "Paraquat dimethylsulfate"[tiab] OR parathion[tiab] OR "parathion-methyl"[tiab] OR Methylparathion[tiab] OR "Methyl parathion"[tiab] OR "Parathion methyl"[tiab] OR Metacid[tiab] OR penconazole[tiab] OR pendimethalin[tiab] OR penflufen[tiab] OR permethrin[tiab] OR phenthoate[tiab] OR phorate[tiab] OR phosalone[tiab] OR phosmet[tiab] OR phosphamidon[tiab] OR picarbutrazox[tiab] OR picoxystrobin[tiab] OR "pirimiphos-methyl"[tiab] OR prallethrin[tiab] OR prochloraz[tiab] OR profenofos[tiab] OR profenophos[tiab] OR propargite[tiab] OR propetamphos[tiab] OR propiconazole[tiab] OR propineb[tiab] OR Antracol[tiab] OR propoxur[tiab] OR pydiflumetofen[tiab] OR pymetrozine[tiab] OR pyraclostrobin[tiab] OR "pyraflufen-ethyl"[tiab] OR pyrethrins[tiab] OR pyridaben[tiab] OR pyriofenone[tiab] OR quinalphos[tiab] OR Quinalfos[tiab] OR Ekalux[tiab] OR renofluthrin[tiab] OR rotenone[tiab] OR "s-bioallethrin"[tiab] OR sedaxane[tiab] OR simazine[tiab] OR spirotetramat[tiab] OR tebuconazole[tiab] OR tebufenpyrad[tiab] OR tembotrione[tiab] OR temephos[tiab] OR tetraconazole[tiab] OR tetraniliprole[tiab] OR thiacloprid[tiab] OR thiamethoxam[tiab] OR thiomethoxam[tiab] OR thiodicarb[tiab] OR thiometon[tiab] OR "thiophanate-methyl"[tiab] OR thiram[tiab] OR tolpyralate[tiab] OR transfluthrin[tiab] OR triadimefon[tiab] OR triazophos[tiab] OR trichlorfon[tiab] OR tricyclazole[tiab] OR triflumizole[tiab] OR triticonazole[tiab] OR valifenalate[tiab] OR vamidothion[tiab] OR zineb[tiab] OR ziram[tiab]) OR "Pesticides"[Mesh]) AND (cancer*[tiab] OR neoplasm*[tiab] OR carcinoma*[tiab] OR tumor*[tiab] OR tumour*[tiab] OR leukaemia*[tiab] OR leukemia*[tiab] OR lymphoma*[tiab] OR myeloma*[tiab] OR sarcoma*[tiab] OR glioma*[tiab] OR glioblastoma*[tiab] OR melanoma*[tiab] OR neuroblastoma*[tiab] OR Hodgkin*[tiab] OR mesothelioma*[tiab] OR malignan*[tiab] OR oncogen*[tiab] OR carcinogen*[tiab] OR retinoblastoma*[tiab] OR hepatoblastoma*[tiab] OR medulloblastoma*[tiab] OR astrocytoma*[tiab] OR meningioma*[tiab] OR myelodysplas*[tiab] OR lymphoproliferative*[tiab] OR Parkinson*[tiab] OR dementia*[tiab] OR Alzheimer*[tiab] OR "motor neuron"[tiab] OR "motor neurone"[tiab] OR "amyotrophic lateral sclerosis"[tiab] OR neuropath*[tiab] OR polyneuropath*[tiab] OR "peripheral nerve"[tiab] OR neurodevelopment*[tiab] OR autis*[tiab] OR ADHD[tiab] OR "attention deficit"[tiab] OR "intellectual disability"[tiab] OR "mental retardation"[tiab] OR "cerebral palsy"[tiab] OR psychomotor*[tiab] OR neurodegenerat*[tiab] OR tremor*[tiab] OR "motor deficit"[tiab] OR "motor deficits"[tiab] OR cogniti*[tiab] OR neurobehavio*[tiab] OR neurotoxic*[tiab] OR neurologic*[tiab] OR "nerve conduction"[tiab] OR IQ[tiab] OR "Neoplasms"[Mesh] OR "Parkinson Disease"[Mesh] OR "Dementia"[Mesh] OR "Motor Neuron Disease"[Mesh] OR "Neurodegenerative Diseases"[Mesh] OR "Neurodevelopmental Disorders"[Mesh] OR "Peripheral Nervous System Diseases"[Mesh] OR "Cognitive Dysfunction"[Mesh]) AND (India[tiab] OR Indian[tiab] OR "Andhra Pradesh"[tiab] OR "Arunachal Pradesh"[tiab] OR Assam[tiab] OR Bihar[tiab] OR Chhattisgarh[tiab] OR Goa[tiab] OR Gujarat[tiab] OR Haryana[tiab] OR "Himachal Pradesh"[tiab] OR Jharkhand[tiab] OR Karnataka[tiab] OR Kerala[tiab] OR "Madhya Pradesh"[tiab] OR Maharashtra[tiab] OR Manipur[tiab] OR Meghalaya[tiab] OR Mizoram[tiab] OR Nagaland[tiab] OR Odisha[tiab] OR Orissa[tiab] OR Punjab[tiab] OR Rajasthan[tiab] OR Sikkim[tiab] OR "Tamil Nadu"[tiab] OR Telangana[tiab] OR Tripura[tiab] OR "Uttar Pradesh"[tiab] OR Uttarakhand[tiab] OR "West Bengal"[tiab] OR Delhi[tiab] OR Chandigarh[tiab] OR Puducherry[tiab] OR Pondicherry[tiab] OR Jammu[tiab] OR Kashmir[tiab] OR Ladakh[tiab] OR Lakshadweep[tiab] OR Andaman[tiab] OR Nicobar[tiab] OR Dadra[tiab] OR Daman[tiab] OR India[ad] OR "India"[Mesh])
```

### Main search, Europe PMC (`main_europepmc`)

```
((TITLE_ABS:pesticide* OR TITLE_ABS:insecticide* OR TITLE_ABS:herbicide* OR TITLE_ABS:fungicide* OR TITLE_ABS:rodenticide* OR TITLE_ABS:agrochemical* OR TITLE_ABS:"agricultural chemical" OR TITLE_ABS:"agricultural chemicals" OR TITLE_ABS:organochlorine* OR TITLE_ABS:organophosph* OR TITLE_ABS:carbamate* OR TITLE_ABS:dithiocarbamate* OR TITLE_ABS:pyrethroid* OR TITLE_ABS:neonicotinoid* OR TITLE_ABS:DDT OR TITLE_ABS:DDE OR TITLE_ABS:endosulfan OR TITLE_ABS:endosulphan OR TITLE_ABS:HCH OR TITLE_ABS:hexachlorocyclohexane OR TITLE_ABS:lindane OR TITLE_ABS:aldrin OR TITLE_ABS:dieldrin OR TITLE_ABS:malathion OR TITLE_ABS:monocrotophos OR TITLE_ABS:chlorpyrifos OR TITLE_ABS:chlorpyriphos OR TITLE_ABS:glyphosate OR TITLE_ABS:paraquat OR TITLE_ABS:mancozeb OR TITLE_ABS:atrazine OR TITLE_ABS:"2,4,5-t" OR TITLE_ABS:"2,4-d" OR TITLE_ABS:"2,4 D" OR TITLE_ABS:"2,4-dichlorophenoxyacetic acid" OR TITLE_ABS:"2,4-D acid" OR TITLE_ABS:"2,4-dichlorophenoxy acetic acid" OR TITLE_ABS:"2,4-D amine" OR TITLE_ABS:abamectin OR TITLE_ABS:acephate OR TITLE_ABS:acetamiprid OR TITLE_ABS:aclonifen OR TITLE_ABS:afidopyropen OR TITLE_ABS:aldicarb OR TITLE_ABS:Temik OR TITLE_ABS:allethrin OR TITLE_ABS:"alpha-cypermethrin" OR TITLE_ABS:Fastac OR TITLE_ABS:ametryn OR TITLE_ABS:amisulbrom OR TITLE_ABS:anilofos OR TITLE_ABS:Aatrex OR TITLE_ABS:Gesaprim OR TITLE_ABS:"azinphos-ethyl" OR TITLE_ABS:"azinphos-methyl" OR TITLE_ABS:"benalaxyl-m" OR TITLE_ABS:bendiocarb OR TITLE_ABS:benfuracarb OR TITLE_ABS:"beta-cyfluthrin" OR TITLE_ABS:bifenthrin OR TITLE_ABS:bioallethrin OR TITLE_ABS:bitertanol OR TITLE_ABS:boscalid OR TITLE_ABS:broflanilide OR TITLE_ABS:bromadiolone OR TITLE_ABS:bupirimate OR TITLE_ABS:camphechlor OR TITLE_ABS:Toxaphene OR TITLE_ABS:captan OR TITLE_ABS:carbaryl OR TITLE_ABS:Sevin OR TITLE_ABS:carbendazim OR TITLE_ABS:Bavistin OR TITLE_ABS:carbofuran OR TITLE_ABS:Furadan OR TITLE_ABS:"carbon tetrachloride" OR TITLE_ABS:carbophenothion OR TITLE_ABS:carbosulfan OR TITLE_ABS:"cartap hydrochloride" OR TITLE_ABS:Cartap OR TITLE_ABS:chlorbenzilate OR TITLE_ABS:Chlorobenzilate OR TITLE_ABS:chlordane OR TITLE_ABS:chlordecone OR TITLE_ABS:Kepone OR TITLE_ABS:chlorfenapyr OR TITLE_ABS:chlorfenvinphos OR TITLE_ABS:chlorothalonil OR TITLE_ABS:Lorsban OR TITLE_ABS:Dursban OR TITLE_ABS:"chlorpyrifos-ethyl" OR TITLE_ABS:"Chlorpyrifos ethyl" OR TITLE_ABS:"chlorpyrifos-methyl" OR TITLE_ABS:"Chlorpyrifos methyl" OR TITLE_ABS:"Chlorpyriphos-methyl" OR TITLE_ABS:"Chlorpyriphos methyl" OR TITLE_ABS:"clodinafop-propargyl" OR TITLE_ABS:clomazone OR TITLE_ABS:clothianidin OR TITLE_ABS:"copper hydroxide" OR TITLE_ABS:"copper oxychloride" OR TITLE_ABS:Blitox OR TITLE_ABS:"copper sulfate" OR TITLE_ABS:"copper sulphate" OR TITLE_ABS:cyanamide OR TITLE_ABS:cyflufenamid OR TITLE_ABS:cyfluthrin OR TITLE_ABS:cypermethrin OR TITLE_ABS:Cymbush OR TITLE_ABS:Ripcord OR TITLE_ABS:cyphenothrin OR TITLE_ABS:cyproconazole OR TITLE_ABS:"d-allethrin" OR TITLE_ABS:dazomet OR TITLE_ABS:Dichlorodiphenyltrichloroethane OR TITLE_ABS:deltamethrin OR TITLE_ABS:decamethrin OR TITLE_ABS:Decis OR TITLE_ABS:diazinon OR TITLE_ABS:dicamba OR TITLE_ABS:dichlorvos OR TITLE_ABS:DDVP OR TITLE_ABS:Nuvan OR TITLE_ABS:dicofol OR TITLE_ABS:Kelthane OR TITLE_ABS:dicrotophos OR TITLE_ABS:difenoconazole OR TITLE_ABS:"dimethenamid-p" OR TITLE_ABS:dimethoate OR TITLE_ABS:Rogor OR TITLE_ABS:Tafgor OR TITLE_ABS:dinotefuran OR TITLE_ABS:diquat OR TITLE_ABS:disulfoton OR TITLE_ABS:edifenphos OR TITLE_ABS:"emamectin benzoate" OR TITLE_ABS:Thiodan OR TITLE_ABS:endrin OR TITLE_ABS:epn OR TITLE_ABS:epoxiconazole OR TITLE_ABS:epoxyconazole OR TITLE_ABS:ethaboxam OR TITLE_ABS:ethalfluralin OR TITLE_ABS:ethion OR TITLE_ABS:ethiprole OR TITLE_ABS:"ethylene dichloride" OR TITLE_ABS:etofenprox OR TITLE_ABS:fenazaquin OR TITLE_ABS:fenitrothion OR TITLE_ABS:Sumithion OR TITLE_ABS:fenobucarb OR TITLE_ABS:fenpropathrin OR TITLE_ABS:fenpyroximate OR TITLE_ABS:fenthion OR TITLE_ABS:Baytex OR TITLE_ABS:fenvalerate OR TITLE_ABS:ferbam OR TITLE_ABS:fipronil OR TITLE_ABS:flocoumafen OR TITLE_ABS:flonicamid OR TITLE_ABS:fluensulfone OR TITLE_ABS:flumioxazin OR TITLE_ABS:fluopicolide OR TITLE_ABS:flupyradifurone OR TITLE_ABS:flusilazole OR TITLE_ABS:"fluthiacet-methyl" OR TITLE_ABS:flutriafol OR TITLE_ABS:fluvalinate OR TITLE_ABS:fluxametamide OR TITLE_ABS:fomesafen OR TITLE_ABS:forchlorfenuron OR TITLE_ABS:formothion OR TITLE_ABS:"glufosinate-ammonium" OR TITLE_ABS:Roundup OR TITLE_ABS:"haloxyfop-p-methyl" OR TITLE_ABS:heptachlor OR TITLE_ABS:hexachlorobenzene OR TITLE_ABS:HCB OR TITLE_ABS:hexaconazole OR TITLE_ABS:hexythiazox OR TITLE_ABS:imazamox OR TITLE_ABS:imidacloprid OR TITLE_ABS:Confidor OR TITLE_ABS:imiprothrin OR TITLE_ABS:indoxacarb OR TITLE_ABS:ipconazole OR TITLE_ABS:iprobenfos OR TITLE_ABS:iprovalicarb OR TITLE_ABS:isopyrazam OR TITLE_ABS:"kresoxim-methyl" OR TITLE_ABS:"lambda-cyhalothrin" OR TITLE_ABS:leptophos OR TITLE_ABS:"Gamma BHC" OR TITLE_ABS:BHC OR TITLE_ABS:"benzene hexachloride" OR TITLE_ABS:Cythion OR TITLE_ABS:"Dithane M-45" OR TITLE_ABS:"Dithane M45" OR TITLE_ABS:"Indofil M-45" OR TITLE_ABS:"Indofil M45" OR TITLE_ABS:maneb OR TITLE_ABS:mcpa OR TITLE_ABS:mefentrifluconazole OR TITLE_ABS:menazon OR TITLE_ABS:mephosfolan OR TITLE_ABS:"mepiquat chloride" OR TITLE_ABS:mesotrione OR TITLE_ABS:metalaxyl OR TITLE_ABS:"metalaxyl-m" OR TITLE_ABS:metaldehyde OR TITLE_ABS:metamitron OR TITLE_ABS:methamidophos OR TITLE_ABS:methomyl OR TITLE_ABS:methoxychlor OR TITLE_ABS:metiram OR TITLE_ABS:metofluthrin OR TITLE_ABS:metrafenone OR TITLE_ABS:metribuzin OR TITLE_ABS:mevinphos OR TITLE_ABS:Phosdrin OR TITLE_ABS:mirex OR TITLE_ABS:Monocil OR TITLE_ABS:Nuvacron OR TITLE_ABS:myclobutanil OR TITLE_ABS:nabam OR TITLE_ABS:nitenpyram OR TITLE_ABS:nitrobenzene OR TITLE_ABS:oxadiargyl OR TITLE_ABS:"oxydemeton-methyl" OR TITLE_ABS:oxyfluorfen OR TITLE_ABS:paclobutrazol OR TITLE_ABS:Gramoxone OR TITLE_ABS:"Paraquat dimethyl sulfate" OR TITLE_ABS:"Paraquat dimethylsulfate" OR TITLE_ABS:parathion OR TITLE_ABS:"parathion-methyl" OR TITLE_ABS:Methylparathion OR TITLE_ABS:"Methyl parathion" OR TITLE_ABS:"Parathion methyl" OR TITLE_ABS:Metacid OR TITLE_ABS:penconazole OR TITLE_ABS:pendimethalin OR TITLE_ABS:penflufen OR TITLE_ABS:permethrin OR TITLE_ABS:phenthoate OR TITLE_ABS:phorate OR TITLE_ABS:phosalone OR TITLE_ABS:phosmet OR TITLE_ABS:phosphamidon OR TITLE_ABS:picarbutrazox OR TITLE_ABS:picoxystrobin OR TITLE_ABS:"pirimiphos-methyl" OR TITLE_ABS:prallethrin OR TITLE_ABS:prochloraz OR TITLE_ABS:profenofos OR TITLE_ABS:profenophos OR TITLE_ABS:propargite OR TITLE_ABS:propetamphos OR TITLE_ABS:propiconazole OR TITLE_ABS:propineb OR TITLE_ABS:Antracol OR TITLE_ABS:propoxur OR TITLE_ABS:pydiflumetofen OR TITLE_ABS:pymetrozine OR TITLE_ABS:pyraclostrobin OR TITLE_ABS:"pyraflufen-ethyl" OR TITLE_ABS:pyrethrins OR TITLE_ABS:pyridaben OR TITLE_ABS:pyriofenone OR TITLE_ABS:quinalphos OR TITLE_ABS:Quinalfos OR TITLE_ABS:Ekalux OR TITLE_ABS:renofluthrin OR TITLE_ABS:rotenone OR TITLE_ABS:"s-bioallethrin" OR TITLE_ABS:sedaxane OR TITLE_ABS:simazine OR TITLE_ABS:spirotetramat OR TITLE_ABS:tebuconazole OR TITLE_ABS:tebufenpyrad OR TITLE_ABS:tembotrione OR TITLE_ABS:temephos OR TITLE_ABS:tetraconazole OR TITLE_ABS:tetraniliprole OR TITLE_ABS:thiacloprid OR TITLE_ABS:thiamethoxam OR TITLE_ABS:thiomethoxam OR TITLE_ABS:thiodicarb OR TITLE_ABS:thiometon OR TITLE_ABS:"thiophanate-methyl" OR TITLE_ABS:thiram OR TITLE_ABS:tolpyralate OR TITLE_ABS:transfluthrin OR TITLE_ABS:triadimefon OR TITLE_ABS:triazophos OR TITLE_ABS:trichlorfon OR TITLE_ABS:tricyclazole OR TITLE_ABS:triflumizole OR TITLE_ABS:triticonazole OR TITLE_ABS:valifenalate OR TITLE_ABS:vamidothion OR TITLE_ABS:zineb OR TITLE_ABS:ziram) OR (MESH:"Pesticides")) AND (TITLE_ABS:cancer* OR TITLE_ABS:neoplasm* OR TITLE_ABS:carcinoma* OR TITLE_ABS:tumor* OR TITLE_ABS:tumour* OR TITLE_ABS:leukaemia* OR TITLE_ABS:leukemia* OR TITLE_ABS:lymphoma* OR TITLE_ABS:myeloma* OR TITLE_ABS:sarcoma* OR TITLE_ABS:glioma* OR TITLE_ABS:glioblastoma* OR TITLE_ABS:melanoma* OR TITLE_ABS:neuroblastoma* OR TITLE_ABS:Hodgkin* OR TITLE_ABS:mesothelioma* OR TITLE_ABS:malignan* OR TITLE_ABS:oncogen* OR TITLE_ABS:carcinogen* OR TITLE_ABS:retinoblastoma* OR TITLE_ABS:hepatoblastoma* OR TITLE_ABS:medulloblastoma* OR TITLE_ABS:astrocytoma* OR TITLE_ABS:meningioma* OR TITLE_ABS:myelodysplas* OR TITLE_ABS:lymphoproliferative* OR TITLE_ABS:Parkinson* OR TITLE_ABS:dementia* OR TITLE_ABS:Alzheimer* OR TITLE_ABS:"motor neuron" OR TITLE_ABS:"motor neurone" OR TITLE_ABS:"amyotrophic lateral sclerosis" OR TITLE_ABS:neuropath* OR TITLE_ABS:polyneuropath* OR TITLE_ABS:"peripheral nerve" OR TITLE_ABS:neurodevelopment* OR TITLE_ABS:autis* OR TITLE_ABS:ADHD OR TITLE_ABS:"attention deficit" OR TITLE_ABS:"intellectual disability" OR TITLE_ABS:"mental retardation" OR TITLE_ABS:"cerebral palsy" OR TITLE_ABS:psychomotor* OR TITLE_ABS:neurodegenerat* OR TITLE_ABS:tremor* OR TITLE_ABS:"motor deficit" OR TITLE_ABS:"motor deficits" OR TITLE_ABS:cogniti* OR TITLE_ABS:neurobehavio* OR TITLE_ABS:neurotoxic* OR TITLE_ABS:neurologic* OR TITLE_ABS:"nerve conduction" OR TITLE_ABS:IQ OR (MESH:"Neoplasms") OR (MESH:"Parkinson Disease") OR (MESH:"Dementia") OR (MESH:"Motor Neuron Disease") OR (MESH:"Neurodegenerative Diseases") OR (MESH:"Neurodevelopmental Disorders") OR (MESH:"Peripheral Nervous System Diseases") OR (MESH:"Cognitive Dysfunction")) AND (TITLE_ABS:India OR TITLE_ABS:Indian OR TITLE_ABS:"Andhra Pradesh" OR TITLE_ABS:"Arunachal Pradesh" OR TITLE_ABS:Assam OR TITLE_ABS:Bihar OR TITLE_ABS:Chhattisgarh OR TITLE_ABS:Goa OR TITLE_ABS:Gujarat OR TITLE_ABS:Haryana OR TITLE_ABS:"Himachal Pradesh" OR TITLE_ABS:Jharkhand OR TITLE_ABS:Karnataka OR TITLE_ABS:Kerala OR TITLE_ABS:"Madhya Pradesh" OR TITLE_ABS:Maharashtra OR TITLE_ABS:Manipur OR TITLE_ABS:Meghalaya OR TITLE_ABS:Mizoram OR TITLE_ABS:Nagaland OR TITLE_ABS:Odisha OR TITLE_ABS:Orissa OR TITLE_ABS:Punjab OR TITLE_ABS:Rajasthan OR TITLE_ABS:Sikkim OR TITLE_ABS:"Tamil Nadu" OR TITLE_ABS:Telangana OR TITLE_ABS:Tripura OR TITLE_ABS:"Uttar Pradesh" OR TITLE_ABS:Uttarakhand OR TITLE_ABS:"West Bengal" OR TITLE_ABS:Delhi OR TITLE_ABS:Chandigarh OR TITLE_ABS:Puducherry OR TITLE_ABS:Pondicherry OR TITLE_ABS:Jammu OR TITLE_ABS:Kashmir OR TITLE_ABS:Ladakh OR TITLE_ABS:Lakshadweep OR TITLE_ABS:Andaman OR TITLE_ABS:Nicobar OR TITLE_ABS:Dadra OR TITLE_ABS:Daman OR AFF:India)
```

### Biomarker search, PubMed (`biomarker_pubmed`)

```
((pesticide*[tiab] OR insecticide*[tiab] OR herbicide*[tiab] OR fungicide*[tiab] OR rodenticide*[tiab] OR agrochemical*[tiab] OR "agricultural chemical"[tiab] OR "agricultural chemicals"[tiab] OR organochlorine*[tiab] OR organophosph*[tiab] OR carbamate*[tiab] OR dithiocarbamate*[tiab] OR pyrethroid*[tiab] OR neonicotinoid*[tiab] OR DDT[tiab] OR DDE[tiab] OR endosulfan[tiab] OR endosulphan[tiab] OR HCH[tiab] OR hexachlorocyclohexane[tiab] OR lindane[tiab] OR aldrin[tiab] OR dieldrin[tiab] OR malathion[tiab] OR monocrotophos[tiab] OR chlorpyrifos[tiab] OR chlorpyriphos[tiab] OR glyphosate[tiab] OR paraquat[tiab] OR mancozeb[tiab] OR atrazine[tiab] OR "2,4,5-t"[tiab] OR "2,4-d"[tiab] OR "2,4 D"[tiab] OR "2,4-dichlorophenoxyacetic acid"[tiab] OR "2,4-D acid"[tiab] OR "2,4-dichlorophenoxy acetic acid"[tiab] OR "2,4-D amine"[tiab] OR abamectin[tiab] OR acephate[tiab] OR acetamiprid[tiab] OR aclonifen[tiab] OR afidopyropen[tiab] OR aldicarb[tiab] OR Temik[tiab] OR allethrin[tiab] OR "alpha-cypermethrin"[tiab] OR Fastac[tiab] OR ametryn[tiab] OR amisulbrom[tiab] OR anilofos[tiab] OR Aatrex[tiab] OR Gesaprim[tiab] OR "azinphos-ethyl"[tiab] OR "azinphos-methyl"[tiab] OR "benalaxyl-m"[tiab] OR bendiocarb[tiab] OR benfuracarb[tiab] OR "beta-cyfluthrin"[tiab] OR bifenthrin[tiab] OR bioallethrin[tiab] OR bitertanol[tiab] OR boscalid[tiab] OR broflanilide[tiab] OR bromadiolone[tiab] OR bupirimate[tiab] OR camphechlor[tiab] OR Toxaphene[tiab] OR captan[tiab] OR carbaryl[tiab] OR Sevin[tiab] OR carbendazim[tiab] OR Bavistin[tiab] OR carbofuran[tiab] OR Furadan[tiab] OR "carbon tetrachloride"[tiab] OR carbophenothion[tiab] OR carbosulfan[tiab] OR "cartap hydrochloride"[tiab] OR Cartap[tiab] OR chlorbenzilate[tiab] OR Chlorobenzilate[tiab] OR chlordane[tiab] OR chlordecone[tiab] OR Kepone[tiab] OR chlorfenapyr[tiab] OR chlorfenvinphos[tiab] OR chlorothalonil[tiab] OR Lorsban[tiab] OR Dursban[tiab] OR "chlorpyrifos-ethyl"[tiab] OR "Chlorpyrifos ethyl"[tiab] OR "chlorpyrifos-methyl"[tiab] OR "Chlorpyrifos methyl"[tiab] OR "Chlorpyriphos-methyl"[tiab] OR "Chlorpyriphos methyl"[tiab] OR "clodinafop-propargyl"[tiab] OR clomazone[tiab] OR clothianidin[tiab] OR "copper hydroxide"[tiab] OR "copper oxychloride"[tiab] OR Blitox[tiab] OR "copper sulfate"[tiab] OR "copper sulphate"[tiab] OR cyanamide[tiab] OR cyflufenamid[tiab] OR cyfluthrin[tiab] OR cypermethrin[tiab] OR Cymbush[tiab] OR Ripcord[tiab] OR cyphenothrin[tiab] OR cyproconazole[tiab] OR "d-allethrin"[tiab] OR dazomet[tiab] OR Dichlorodiphenyltrichloroethane[tiab] OR deltamethrin[tiab] OR decamethrin[tiab] OR Decis[tiab] OR diazinon[tiab] OR dicamba[tiab] OR dichlorvos[tiab] OR DDVP[tiab] OR Nuvan[tiab] OR dicofol[tiab] OR Kelthane[tiab] OR dicrotophos[tiab] OR difenoconazole[tiab] OR "dimethenamid-p"[tiab] OR dimethoate[tiab] OR Rogor[tiab] OR Tafgor[tiab] OR dinotefuran[tiab] OR diquat[tiab] OR disulfoton[tiab] OR edifenphos[tiab] OR "emamectin benzoate"[tiab] OR Thiodan[tiab] OR endrin[tiab] OR epn[tiab] OR epoxiconazole[tiab] OR epoxyconazole[tiab] OR ethaboxam[tiab] OR ethalfluralin[tiab] OR ethion[tiab] OR ethiprole[tiab] OR "ethylene dichloride"[tiab] OR etofenprox[tiab] OR fenazaquin[tiab] OR fenitrothion[tiab] OR Sumithion[tiab] OR fenobucarb[tiab] OR fenpropathrin[tiab] OR fenpyroximate[tiab] OR fenthion[tiab] OR Baytex[tiab] OR fenvalerate[tiab] OR ferbam[tiab] OR fipronil[tiab] OR flocoumafen[tiab] OR flonicamid[tiab] OR fluensulfone[tiab] OR flumioxazin[tiab] OR fluopicolide[tiab] OR flupyradifurone[tiab] OR flusilazole[tiab] OR "fluthiacet-methyl"[tiab] OR flutriafol[tiab] OR fluvalinate[tiab] OR fluxametamide[tiab] OR fomesafen[tiab] OR forchlorfenuron[tiab] OR formothion[tiab] OR "glufosinate-ammonium"[tiab] OR Roundup[tiab] OR "haloxyfop-p-methyl"[tiab] OR heptachlor[tiab] OR hexachlorobenzene[tiab] OR HCB[tiab] OR hexaconazole[tiab] OR hexythiazox[tiab] OR imazamox[tiab] OR imidacloprid[tiab] OR Confidor[tiab] OR imiprothrin[tiab] OR indoxacarb[tiab] OR ipconazole[tiab] OR iprobenfos[tiab] OR iprovalicarb[tiab] OR isopyrazam[tiab] OR "kresoxim-methyl"[tiab] OR "lambda-cyhalothrin"[tiab] OR leptophos[tiab] OR "Gamma BHC"[tiab] OR BHC[tiab] OR "benzene hexachloride"[tiab] OR Cythion[tiab] OR "Dithane M-45"[tiab] OR "Dithane M45"[tiab] OR "Indofil M-45"[tiab] OR "Indofil M45"[tiab] OR maneb[tiab] OR mcpa[tiab] OR mefentrifluconazole[tiab] OR menazon[tiab] OR mephosfolan[tiab] OR "mepiquat chloride"[tiab] OR mesotrione[tiab] OR metalaxyl[tiab] OR "metalaxyl-m"[tiab] OR metaldehyde[tiab] OR metamitron[tiab] OR methamidophos[tiab] OR methomyl[tiab] OR methoxychlor[tiab] OR metiram[tiab] OR metofluthrin[tiab] OR metrafenone[tiab] OR metribuzin[tiab] OR mevinphos[tiab] OR Phosdrin[tiab] OR mirex[tiab] OR Monocil[tiab] OR Nuvacron[tiab] OR myclobutanil[tiab] OR nabam[tiab] OR nitenpyram[tiab] OR nitrobenzene[tiab] OR oxadiargyl[tiab] OR "oxydemeton-methyl"[tiab] OR oxyfluorfen[tiab] OR paclobutrazol[tiab] OR Gramoxone[tiab] OR "Paraquat dimethyl sulfate"[tiab] OR "Paraquat dimethylsulfate"[tiab] OR parathion[tiab] OR "parathion-methyl"[tiab] OR Methylparathion[tiab] OR "Methyl parathion"[tiab] OR "Parathion methyl"[tiab] OR Metacid[tiab] OR penconazole[tiab] OR pendimethalin[tiab] OR penflufen[tiab] OR permethrin[tiab] OR phenthoate[tiab] OR phorate[tiab] OR phosalone[tiab] OR phosmet[tiab] OR phosphamidon[tiab] OR picarbutrazox[tiab] OR picoxystrobin[tiab] OR "pirimiphos-methyl"[tiab] OR prallethrin[tiab] OR prochloraz[tiab] OR profenofos[tiab] OR profenophos[tiab] OR propargite[tiab] OR propetamphos[tiab] OR propiconazole[tiab] OR propineb[tiab] OR Antracol[tiab] OR propoxur[tiab] OR pydiflumetofen[tiab] OR pymetrozine[tiab] OR pyraclostrobin[tiab] OR "pyraflufen-ethyl"[tiab] OR pyrethrins[tiab] OR pyridaben[tiab] OR pyriofenone[tiab] OR quinalphos[tiab] OR Quinalfos[tiab] OR Ekalux[tiab] OR renofluthrin[tiab] OR rotenone[tiab] OR "s-bioallethrin"[tiab] OR sedaxane[tiab] OR simazine[tiab] OR spirotetramat[tiab] OR tebuconazole[tiab] OR tebufenpyrad[tiab] OR tembotrione[tiab] OR temephos[tiab] OR tetraconazole[tiab] OR tetraniliprole[tiab] OR thiacloprid[tiab] OR thiamethoxam[tiab] OR thiomethoxam[tiab] OR thiodicarb[tiab] OR thiometon[tiab] OR "thiophanate-methyl"[tiab] OR thiram[tiab] OR tolpyralate[tiab] OR transfluthrin[tiab] OR triadimefon[tiab] OR triazophos[tiab] OR trichlorfon[tiab] OR tricyclazole[tiab] OR triflumizole[tiab] OR triticonazole[tiab] OR valifenalate[tiab] OR vamidothion[tiab] OR zineb[tiab] OR ziram[tiab]) OR "Pesticides"[Mesh]) AND (micronucle*[tiab] OR comet[tiab] OR "comet assay"[tiab] OR "chromosomal aberration"[tiab] OR "chromosomal aberrations"[tiab] OR "sister chromatid exchange"[tiab] OR "sister-chromatid exchange"[tiab] OR cholinesterase*[tiab] OR acetylcholinesterase*[tiab] OR butyrylcholinesterase*[tiab] OR genotox*[tiab] OR cytogenetic*[tiab] OR "DNA damage"[tiab]) AND (India[tiab] OR Indian[tiab] OR "Andhra Pradesh"[tiab] OR "Arunachal Pradesh"[tiab] OR Assam[tiab] OR Bihar[tiab] OR Chhattisgarh[tiab] OR Goa[tiab] OR Gujarat[tiab] OR Haryana[tiab] OR "Himachal Pradesh"[tiab] OR Jharkhand[tiab] OR Karnataka[tiab] OR Kerala[tiab] OR "Madhya Pradesh"[tiab] OR Maharashtra[tiab] OR Manipur[tiab] OR Meghalaya[tiab] OR Mizoram[tiab] OR Nagaland[tiab] OR Odisha[tiab] OR Orissa[tiab] OR Punjab[tiab] OR Rajasthan[tiab] OR Sikkim[tiab] OR "Tamil Nadu"[tiab] OR Telangana[tiab] OR Tripura[tiab] OR "Uttar Pradesh"[tiab] OR Uttarakhand[tiab] OR "West Bengal"[tiab] OR Delhi[tiab] OR Chandigarh[tiab] OR Puducherry[tiab] OR Pondicherry[tiab] OR Jammu[tiab] OR Kashmir[tiab] OR Ladakh[tiab] OR Lakshadweep[tiab] OR Andaman[tiab] OR Nicobar[tiab] OR Dadra[tiab] OR Daman[tiab] OR India[ad] OR "India"[Mesh])
```

### Biomarker search, Europe PMC (`biomarker_europepmc`)

```
((TITLE_ABS:pesticide* OR TITLE_ABS:insecticide* OR TITLE_ABS:herbicide* OR TITLE_ABS:fungicide* OR TITLE_ABS:rodenticide* OR TITLE_ABS:agrochemical* OR TITLE_ABS:"agricultural chemical" OR TITLE_ABS:"agricultural chemicals" OR TITLE_ABS:organochlorine* OR TITLE_ABS:organophosph* OR TITLE_ABS:carbamate* OR TITLE_ABS:dithiocarbamate* OR TITLE_ABS:pyrethroid* OR TITLE_ABS:neonicotinoid* OR TITLE_ABS:DDT OR TITLE_ABS:DDE OR TITLE_ABS:endosulfan OR TITLE_ABS:endosulphan OR TITLE_ABS:HCH OR TITLE_ABS:hexachlorocyclohexane OR TITLE_ABS:lindane OR TITLE_ABS:aldrin OR TITLE_ABS:dieldrin OR TITLE_ABS:malathion OR TITLE_ABS:monocrotophos OR TITLE_ABS:chlorpyrifos OR TITLE_ABS:chlorpyriphos OR TITLE_ABS:glyphosate OR TITLE_ABS:paraquat OR TITLE_ABS:mancozeb OR TITLE_ABS:atrazine OR TITLE_ABS:"2,4,5-t" OR TITLE_ABS:"2,4-d" OR TITLE_ABS:"2,4 D" OR TITLE_ABS:"2,4-dichlorophenoxyacetic acid" OR TITLE_ABS:"2,4-D acid" OR TITLE_ABS:"2,4-dichlorophenoxy acetic acid" OR TITLE_ABS:"2,4-D amine" OR TITLE_ABS:abamectin OR TITLE_ABS:acephate OR TITLE_ABS:acetamiprid OR TITLE_ABS:aclonifen OR TITLE_ABS:afidopyropen OR TITLE_ABS:aldicarb OR TITLE_ABS:Temik OR TITLE_ABS:allethrin OR TITLE_ABS:"alpha-cypermethrin" OR TITLE_ABS:Fastac OR TITLE_ABS:ametryn OR TITLE_ABS:amisulbrom OR TITLE_ABS:anilofos OR TITLE_ABS:Aatrex OR TITLE_ABS:Gesaprim OR TITLE_ABS:"azinphos-ethyl" OR TITLE_ABS:"azinphos-methyl" OR TITLE_ABS:"benalaxyl-m" OR TITLE_ABS:bendiocarb OR TITLE_ABS:benfuracarb OR TITLE_ABS:"beta-cyfluthrin" OR TITLE_ABS:bifenthrin OR TITLE_ABS:bioallethrin OR TITLE_ABS:bitertanol OR TITLE_ABS:boscalid OR TITLE_ABS:broflanilide OR TITLE_ABS:bromadiolone OR TITLE_ABS:bupirimate OR TITLE_ABS:camphechlor OR TITLE_ABS:Toxaphene OR TITLE_ABS:captan OR TITLE_ABS:carbaryl OR TITLE_ABS:Sevin OR TITLE_ABS:carbendazim OR TITLE_ABS:Bavistin OR TITLE_ABS:carbofuran OR TITLE_ABS:Furadan OR TITLE_ABS:"carbon tetrachloride" OR TITLE_ABS:carbophenothion OR TITLE_ABS:carbosulfan OR TITLE_ABS:"cartap hydrochloride" OR TITLE_ABS:Cartap OR TITLE_ABS:chlorbenzilate OR TITLE_ABS:Chlorobenzilate OR TITLE_ABS:chlordane OR TITLE_ABS:chlordecone OR TITLE_ABS:Kepone OR TITLE_ABS:chlorfenapyr OR TITLE_ABS:chlorfenvinphos OR TITLE_ABS:chlorothalonil OR TITLE_ABS:Lorsban OR TITLE_ABS:Dursban OR TITLE_ABS:"chlorpyrifos-ethyl" OR TITLE_ABS:"Chlorpyrifos ethyl" OR TITLE_ABS:"chlorpyrifos-methyl" OR TITLE_ABS:"Chlorpyrifos methyl" OR TITLE_ABS:"Chlorpyriphos-methyl" OR TITLE_ABS:"Chlorpyriphos methyl" OR TITLE_ABS:"clodinafop-propargyl" OR TITLE_ABS:clomazone OR TITLE_ABS:clothianidin OR TITLE_ABS:"copper hydroxide" OR TITLE_ABS:"copper oxychloride" OR TITLE_ABS:Blitox OR TITLE_ABS:"copper sulfate" OR TITLE_ABS:"copper sulphate" OR TITLE_ABS:cyanamide OR TITLE_ABS:cyflufenamid OR TITLE_ABS:cyfluthrin OR TITLE_ABS:cypermethrin OR TITLE_ABS:Cymbush OR TITLE_ABS:Ripcord OR TITLE_ABS:cyphenothrin OR TITLE_ABS:cyproconazole OR TITLE_ABS:"d-allethrin" OR TITLE_ABS:dazomet OR TITLE_ABS:Dichlorodiphenyltrichloroethane OR TITLE_ABS:deltamethrin OR TITLE_ABS:decamethrin OR TITLE_ABS:Decis OR TITLE_ABS:diazinon OR TITLE_ABS:dicamba OR TITLE_ABS:dichlorvos OR TITLE_ABS:DDVP OR TITLE_ABS:Nuvan OR TITLE_ABS:dicofol OR TITLE_ABS:Kelthane OR TITLE_ABS:dicrotophos OR TITLE_ABS:difenoconazole OR TITLE_ABS:"dimethenamid-p" OR TITLE_ABS:dimethoate OR TITLE_ABS:Rogor OR TITLE_ABS:Tafgor OR TITLE_ABS:dinotefuran OR TITLE_ABS:diquat OR TITLE_ABS:disulfoton OR TITLE_ABS:edifenphos OR TITLE_ABS:"emamectin benzoate" OR TITLE_ABS:Thiodan OR TITLE_ABS:endrin OR TITLE_ABS:epn OR TITLE_ABS:epoxiconazole OR TITLE_ABS:epoxyconazole OR TITLE_ABS:ethaboxam OR TITLE_ABS:ethalfluralin OR TITLE_ABS:ethion OR TITLE_ABS:ethiprole OR TITLE_ABS:"ethylene dichloride" OR TITLE_ABS:etofenprox OR TITLE_ABS:fenazaquin OR TITLE_ABS:fenitrothion OR TITLE_ABS:Sumithion OR TITLE_ABS:fenobucarb OR TITLE_ABS:fenpropathrin OR TITLE_ABS:fenpyroximate OR TITLE_ABS:fenthion OR TITLE_ABS:Baytex OR TITLE_ABS:fenvalerate OR TITLE_ABS:ferbam OR TITLE_ABS:fipronil OR TITLE_ABS:flocoumafen OR TITLE_ABS:flonicamid OR TITLE_ABS:fluensulfone OR TITLE_ABS:flumioxazin OR TITLE_ABS:fluopicolide OR TITLE_ABS:flupyradifurone OR TITLE_ABS:flusilazole OR TITLE_ABS:"fluthiacet-methyl" OR TITLE_ABS:flutriafol OR TITLE_ABS:fluvalinate OR TITLE_ABS:fluxametamide OR TITLE_ABS:fomesafen OR TITLE_ABS:forchlorfenuron OR TITLE_ABS:formothion OR TITLE_ABS:"glufosinate-ammonium" OR TITLE_ABS:Roundup OR TITLE_ABS:"haloxyfop-p-methyl" OR TITLE_ABS:heptachlor OR TITLE_ABS:hexachlorobenzene OR TITLE_ABS:HCB OR TITLE_ABS:hexaconazole OR TITLE_ABS:hexythiazox OR TITLE_ABS:imazamox OR TITLE_ABS:imidacloprid OR TITLE_ABS:Confidor OR TITLE_ABS:imiprothrin OR TITLE_ABS:indoxacarb OR TITLE_ABS:ipconazole OR TITLE_ABS:iprobenfos OR TITLE_ABS:iprovalicarb OR TITLE_ABS:isopyrazam OR TITLE_ABS:"kresoxim-methyl" OR TITLE_ABS:"lambda-cyhalothrin" OR TITLE_ABS:leptophos OR TITLE_ABS:"Gamma BHC" OR TITLE_ABS:BHC OR TITLE_ABS:"benzene hexachloride" OR TITLE_ABS:Cythion OR TITLE_ABS:"Dithane M-45" OR TITLE_ABS:"Dithane M45" OR TITLE_ABS:"Indofil M-45" OR TITLE_ABS:"Indofil M45" OR TITLE_ABS:maneb OR TITLE_ABS:mcpa OR TITLE_ABS:mefentrifluconazole OR TITLE_ABS:menazon OR TITLE_ABS:mephosfolan OR TITLE_ABS:"mepiquat chloride" OR TITLE_ABS:mesotrione OR TITLE_ABS:metalaxyl OR TITLE_ABS:"metalaxyl-m" OR TITLE_ABS:metaldehyde OR TITLE_ABS:metamitron OR TITLE_ABS:methamidophos OR TITLE_ABS:methomyl OR TITLE_ABS:methoxychlor OR TITLE_ABS:metiram OR TITLE_ABS:metofluthrin OR TITLE_ABS:metrafenone OR TITLE_ABS:metribuzin OR TITLE_ABS:mevinphos OR TITLE_ABS:Phosdrin OR TITLE_ABS:mirex OR TITLE_ABS:Monocil OR TITLE_ABS:Nuvacron OR TITLE_ABS:myclobutanil OR TITLE_ABS:nabam OR TITLE_ABS:nitenpyram OR TITLE_ABS:nitrobenzene OR TITLE_ABS:oxadiargyl OR TITLE_ABS:"oxydemeton-methyl" OR TITLE_ABS:oxyfluorfen OR TITLE_ABS:paclobutrazol OR TITLE_ABS:Gramoxone OR TITLE_ABS:"Paraquat dimethyl sulfate" OR TITLE_ABS:"Paraquat dimethylsulfate" OR TITLE_ABS:parathion OR TITLE_ABS:"parathion-methyl" OR TITLE_ABS:Methylparathion OR TITLE_ABS:"Methyl parathion" OR TITLE_ABS:"Parathion methyl" OR TITLE_ABS:Metacid OR TITLE_ABS:penconazole OR TITLE_ABS:pendimethalin OR TITLE_ABS:penflufen OR TITLE_ABS:permethrin OR TITLE_ABS:phenthoate OR TITLE_ABS:phorate OR TITLE_ABS:phosalone OR TITLE_ABS:phosmet OR TITLE_ABS:phosphamidon OR TITLE_ABS:picarbutrazox OR TITLE_ABS:picoxystrobin OR TITLE_ABS:"pirimiphos-methyl" OR TITLE_ABS:prallethrin OR TITLE_ABS:prochloraz OR TITLE_ABS:profenofos OR TITLE_ABS:profenophos OR TITLE_ABS:propargite OR TITLE_ABS:propetamphos OR TITLE_ABS:propiconazole OR TITLE_ABS:propineb OR TITLE_ABS:Antracol OR TITLE_ABS:propoxur OR TITLE_ABS:pydiflumetofen OR TITLE_ABS:pymetrozine OR TITLE_ABS:pyraclostrobin OR TITLE_ABS:"pyraflufen-ethyl" OR TITLE_ABS:pyrethrins OR TITLE_ABS:pyridaben OR TITLE_ABS:pyriofenone OR TITLE_ABS:quinalphos OR TITLE_ABS:Quinalfos OR TITLE_ABS:Ekalux OR TITLE_ABS:renofluthrin OR TITLE_ABS:rotenone OR TITLE_ABS:"s-bioallethrin" OR TITLE_ABS:sedaxane OR TITLE_ABS:simazine OR TITLE_ABS:spirotetramat OR TITLE_ABS:tebuconazole OR TITLE_ABS:tebufenpyrad OR TITLE_ABS:tembotrione OR TITLE_ABS:temephos OR TITLE_ABS:tetraconazole OR TITLE_ABS:tetraniliprole OR TITLE_ABS:thiacloprid OR TITLE_ABS:thiamethoxam OR TITLE_ABS:thiomethoxam OR TITLE_ABS:thiodicarb OR TITLE_ABS:thiometon OR TITLE_ABS:"thiophanate-methyl" OR TITLE_ABS:thiram OR TITLE_ABS:tolpyralate OR TITLE_ABS:transfluthrin OR TITLE_ABS:triadimefon OR TITLE_ABS:triazophos OR TITLE_ABS:trichlorfon OR TITLE_ABS:tricyclazole OR TITLE_ABS:triflumizole OR TITLE_ABS:triticonazole OR TITLE_ABS:valifenalate OR TITLE_ABS:vamidothion OR TITLE_ABS:zineb OR TITLE_ABS:ziram) OR (MESH:"Pesticides")) AND (TITLE_ABS:micronucle* OR TITLE_ABS:comet OR TITLE_ABS:"comet assay" OR TITLE_ABS:"chromosomal aberration" OR TITLE_ABS:"chromosomal aberrations" OR TITLE_ABS:"sister chromatid exchange" OR TITLE_ABS:"sister-chromatid exchange" OR TITLE_ABS:cholinesterase* OR TITLE_ABS:acetylcholinesterase* OR TITLE_ABS:butyrylcholinesterase* OR TITLE_ABS:genotox* OR TITLE_ABS:cytogenetic* OR TITLE_ABS:"DNA damage") AND (TITLE_ABS:India OR TITLE_ABS:Indian OR TITLE_ABS:"Andhra Pradesh" OR TITLE_ABS:"Arunachal Pradesh" OR TITLE_ABS:Assam OR TITLE_ABS:Bihar OR TITLE_ABS:Chhattisgarh OR TITLE_ABS:Goa OR TITLE_ABS:Gujarat OR TITLE_ABS:Haryana OR TITLE_ABS:"Himachal Pradesh" OR TITLE_ABS:Jharkhand OR TITLE_ABS:Karnataka OR TITLE_ABS:Kerala OR TITLE_ABS:"Madhya Pradesh" OR TITLE_ABS:Maharashtra OR TITLE_ABS:Manipur OR TITLE_ABS:Meghalaya OR TITLE_ABS:Mizoram OR TITLE_ABS:Nagaland OR TITLE_ABS:Odisha OR TITLE_ABS:Orissa OR TITLE_ABS:Punjab OR TITLE_ABS:Rajasthan OR TITLE_ABS:Sikkim OR TITLE_ABS:"Tamil Nadu" OR TITLE_ABS:Telangana OR TITLE_ABS:Tripura OR TITLE_ABS:"Uttar Pradesh" OR TITLE_ABS:Uttarakhand OR TITLE_ABS:"West Bengal" OR TITLE_ABS:Delhi OR TITLE_ABS:Chandigarh OR TITLE_ABS:Puducherry OR TITLE_ABS:Pondicherry OR TITLE_ABS:Jammu OR TITLE_ABS:Kashmir OR TITLE_ABS:Ladakh OR TITLE_ABS:Lakshadweep OR TITLE_ABS:Andaman OR TITLE_ABS:Nicobar OR TITLE_ABS:Dadra OR TITLE_ABS:Daman OR AFF:India)
```
