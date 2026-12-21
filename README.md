# Pesticide exposure and cancer or neurological disease in India: an evidence map linked to the pesticide register

Code and derived outputs for a study by Siddalingaiah H S.

**Status:** Phase 2 complete. v0.1.0 ([10.5281/zenodo.25323584](https://doi.org/10.5281/zenodo.25323584), 17 December 2026) froze the analysis plan before any search and serves as the pre-registration; v1.0.0 ([10.5281/zenodo.25463897](https://doi.org/10.5281/zenodo.25463897), 21 December 2026) adds the executed pipeline, derived outputs, figures and the deviations log (`docs/DEVIATIONS.md`); v1.0.1 ([10.5281/zenodo.25472059](https://doi.org/10.5281/zenodo.25472059), 21 December 2026) restores one held decision after the author's recheck and corrects figure labels, with no change to any registered count; v1.0.2 ([10.5281/zenodo.25474927](https://doi.org/10.5281/zenodo.25474927), 21 December 2026) adds an exploratory, post hoc sensitivity of the tier-3 result to its two indirect exposure linkages, a table of the tier-3 criteria behind Table 3, and Figures 1 to 3 redrawn at print size, again with no change to any registered count.; v1.0.3 ([10.5281/zenodo.25475638](https://doi.org/10.5281/zenodo.25475638), 21 December 2026) centres the text in the boxes of Figure 1, with no change to any number. v1.0.4 ([10.5281/zenodo.25477965](https://doi.org/10.5281/zenodo.25477965), 21 December 2026) rewords the footnote of Figure 2 so it names the biomarker table neutrally, again with no change to any number. The registered result is in `outputs/headline.json`.

## Data

CIB&RC lists of registered and banned pesticides (study 24 census, Zenodo 10.5281/zenodo.25091533), the study 25 hazard table and study 30 classification, IARC, US EPA, ECHA and WHO hazard classifications, IRAC mode-of-action groups, and bibliographic records and open full text of published Indian studies of pesticide exposure with cancer or neurological outcomes (published documents; abstracts and open full text only). Third-party source documents are not redistributed, because others hold their copyright; `data/source_register.csv` gives the address and SHA-256 hash of each, so anyone can fetch and check the same files. Pinned copies of the sibling studies' tables are in `data/pinned/`, with their hashes, the Zenodo version DOI of the archive each came from and its path inside that archive (`data/pinned/MANIFEST.csv`):

| Pinned file | Study and tag | Zenodo version DOI | Path inside the archive |
|---|---|---|---|
| `registered_pesticides.csv`, `banned_pesticides.csv`, `pesticide_synonyms.csv`, `census_pairs.csv` | study 24 (`india-pesticide-label-mrl-census`) v1.0.2 | 10.5281/zenodo.25091533 | `data/` (the three register tables) and `outputs/census_pairs.csv` |
| `pesticide_hazard.csv` | study 25 (`india-pesticide-mrl-priority`) v1.0.0 | 10.5281/zenodo.25086158 | `data/pesticide_hazard.csv` |
| `hazard_table.csv` | study 30 (`india-highly-hazardous-pesticides`) v1.0.0 | 10.5281/zenodo.25126447 | `outputs/hazard_table.csv` |

A reader without the sibling repositories can fetch the file from the archive at the DOI and compare its `sha256_tag_blob`. A reader with the repository can run `git show <tag>:<path>` (for example `git show v1.0.2:outputs/census_pairs.csv` in the study 24 repository).

Hash convention for `data/pinned/`: `sha256` in `MANIFEST.csv` is the hash of the file with CRLF read as LF, because git normalises line endings when a file is committed, so the committed copy can differ from the tag blob in CRLF only. `sha256_tag_blob` is the hash of the raw bytes of the tag blob, as `git show <tag>:<path> | sha256sum` gives (the two differ for `pesticide_hazard.csv`, whose tag blob has CRLF line endings).

## Layout

| Folder | Content |
|---|---|
| `data/` | Curated tables, `source_register.csv` (address and SHA-256 of every source document) |
| `data/pinned/` | Pinned copies of the sibling studies' tables, with `MANIFEST.csv` (see below) |
| `data_raw/` | Archived third-party documents (git-ignored, not redistributed; fetch them from the addresses in `data/source_register.csv`) |
| `docs/` | Analysis plan and data notes |
| `src/` | Analysis code |
| `outputs/` | Aggregate results tables (no unit-level data) |
| `tests/` | Checks of the data build and of the results |

## Licence

Code: MIT (`LICENSE`). Analysis plan and protocol documents (`docs/`), curated tables (`data/`) and aggregate outputs (`outputs/`): CC BY 4.0 (`LICENSE-DATA`). Both licences ask only for attribution; reuse, adaptation and commercial use are allowed.

## Citation

See `CITATION.cff`. This release is archived at Zenodo: version DOI [10.5281/zenodo.25323584](https://doi.org/10.5281/zenodo.25323584), concept DOI [10.5281/zenodo.25323583](https://doi.org/10.5281/zenodo.25323583) (all versions).
