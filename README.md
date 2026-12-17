# Pesticide exposure and cancer or neurological disease in India: an evidence map linked to unregulated pesticide uses

Code and derived outputs for a study by Siddalingaiah H S.

**Status:** in preparation. The analysis plan is released here before any outcome is analysed; that
release carries a Zenodo DOI and serves as the pre-registration. Code and outputs follow in later releases.

## Data

CIB&RC lists of registered and banned pesticides (study 24 census, Zenodo 10.5281/zenodo.25091533), the study 25 hazard table and study 30 classification, IARC, US EPA, ECHA and WHO hazard classifications, IRAC mode-of-action groups, and bibliographic records and open full text of published Indian studies of pesticide exposure with cancer or neurological outcomes (published documents; abstracts and open full text only). Third-party source documents are not redistributed, because others hold their copyright; `data/source_register.csv` gives the address and SHA-256 hash of each, so anyone can fetch and check the same files. Pinned copies of the sibling studies' tables (study 24 v1.0.2, study 25 v1.0.0, study 30 v1.0.0) are in `data/pinned/` with their hashes.

## Layout

| Folder | Content |
|---|---|
| `docs/` | Analysis plan and data notes |
| `src/` | Analysis code |
| `outputs/` | Aggregate results tables (no unit-level data) |
| `tests/` | Checks of the data build and of the results |

## Licence

Code: MIT (`LICENSE`). Analysis plan and protocol documents (`docs/`), curated tables (`data/`) and aggregate outputs (`outputs/`): CC BY 4.0 (`LICENSE-DATA`). Both licences ask only for attribution; reuse, adaptation and commercial use are allowed.

## Citation

See `CITATION.cff`. The DOI is added at the first release.
