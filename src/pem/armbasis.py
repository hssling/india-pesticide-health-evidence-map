"""The basis of an EMPTY `india` on a backward-arm paper, the arm's counterpart of DEV-17 (Task 28, DEV-24). A NEW module: nothing deposited is changed.

THE VOCABULARY IS DEV-17's (`pem.indiabasis.BASES`) and so is the matching (`pem.indiabasis.matched_terms`: the registered `india_terms` as WHOLE WORDS, never substrings). The
order is `pem.indiabasis.derive`'s: the paper's own title or abstract (`paper_text`), then the `India` MeSH descriptor (`nlm_mesh`), then a stored full text (`fulltext`), then
`affiliation_only`. What differs is what the registered round could take for granted and the arm cannot.

THE REGISTERED ROUND ENTERED THROUGH AN INDIA-RESTRICTED SEARCH (`{india_terms:tiab} OR India[ad] OR "India"[Mesh]`), so a paper with nothing but an address was still a paper whose
address named India, and DEV-17 keeps it included, flagged. THE ARM DID NOT ENTER THAT WAY: a record is in the arm because an included paper or review cites it (DEV-14), so entry says
nothing about India by itself, and `indiabasis.derive`'s fallback would call EVERY paper with no India term `affiliation_only`, on no address at all. The arm's counterpart of the registered
entry condition is its country filter (DEV-14, DEV-15): a reference is carried forward if an OpenAlex institution names India (`india_signal` `india`; `no_affiliation` is carried too, but on
absent data). `derive_arm` therefore gives `affiliation_only` ONLY where there is a recorded Indian address, from either source: a PubMed `AffiliationInfo` that names an `india_terms` string as
a word (`affiliation_hits`), or an OpenAlex `india_signal` of `india` for the record (`openalex_signals`). Where neither says so (an address that names nothing, no address at all, or a record
the services returned nothing about) the result is None: NO BASIS. A paper with no basis is not included on a guess; `pem.armhold` holds it for the author.

Nothing from a title, an abstract or an address is stored: `AffiliationInfo` is read in memory to ask one yes-or-no question (does it name India as a word) and discarded. The table this
feeds is `pem.indiabasis`'s own (`TABLE_COLUMNS`, read by `indiabasis.read_table`), so the read-time seam of `09_reconcile` is the one DEV-17 built.
"""
import xml.etree.ElementTree as ET

from pem import indiabasis


def affiliation_hits(xml: bytes, terms) -> dict:
    """{pmid: sorted India terms that occur, as words, in any `AffiliationInfo/Affiliation` of that PubMed record}. The address text is read and dropped: only the matched
    TERMS (taken from `terms`, the registered list) come back."""
    out = {}
    for article in ET.fromstring(xml).findall("PubmedArticle"):
        pmid = (article.findtext("MedlineCitation/PMID") or "").strip()
        text = "\n".join("".join(a.itertext()) for a in article.findall(".//AffiliationInfo/Affiliation"))
        out[pmid] = indiabasis.matched_terms(text, terms)
    return out


def local_record(title, abstract) -> dict:
    """A `pem.indiabasis.pubmed_records` value built from the title and abstract the arm holds locally, for a paper with no PMID: no MeSH, so `mesh_india` is False."""
    return {"title": title or "", "abstract": abstract or "", "mesh": [], "mesh_india": False}


def openalex_signals(candidates, records) -> dict:
    """{arm record key: the OpenAlex `india_signal` of the candidate it came from, or None where no candidate matches}: `candidates` is data_raw/backward/candidates.csv (pmid, doi,
    india_signal), `records` the arm's kept records (key, pmid, doi). The match is the PMID, else the DOI (lower case, without the resolver prefix); a record with neither, or whose
    identifiers match more than one candidate that disagree, has no signal. The signal is a country-filter flag (`india`, `no_affiliation`, `no_metadata`, `foreign`): no text."""
    def doi(value):
        text = str(value or "").strip().lower()
        for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/"):
            text = text.removeprefix(prefix)
        return text
    by_pmid, by_doi = {}, {}
    for row in candidates.to_dict("records"):
        if str(row["pmid"]).strip():
            by_pmid.setdefault(str(row["pmid"]).strip(), set()).add(row["india_signal"])
        if doi(row["doi"]):
            by_doi.setdefault(doi(row["doi"]), set()).add(row["india_signal"])
    out = {}
    for row in records.to_dict("records"):
        found = by_pmid.get(str(row["pmid"]).strip()) if str(row["pmid"]).strip() else None
        if found is None and doi(row["doi"]):
            found = by_doi.get(doi(row["doi"]))
        out[row["key"]] = next(iter(found)) if found and len(found) == 1 else None
    return out


def derive_arm(record, terms, fulltext=None, indian_address=False):
    """(basis, india, evidence) for one arm paper, or None where NO basis can be established. `record` is a `pubmed_records` value or `local_record`; `fulltext` the stored full
    text or None; `indian_address` is True where a recorded address names India (a PubMed affiliation naming an `india_terms` string, or an OpenAlex `india_signal` of `india`).
    `pem.indiabasis.derive` decides the three evidence bases; its `affiliation_only` fallback is kept only when `indian_address` (see the module docstring)."""
    basis, india, evidence = indiabasis.derive(record, terms, fulltext)
    if basis == "affiliation_only" and not indian_address:
        return None
    return basis, india, evidence
