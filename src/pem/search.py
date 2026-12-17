"""Record parsing and de-duplication (ported from study 31 v1.0.2, which took it from study 29)."""
import html
import re
from dataclasses import dataclass, field


@dataclass
class Record:
    key: str
    pmid: str
    doi: str
    title: str
    year: str
    journal: str
    abstract: str
    sources: set = field(default_factory=set)
    # Carried because the protocol depends on them: language (a non-English count at each PRISMA stage), pmcid (full-text
    # retrieval keys on it, `pem.fulltext.fetch`) and publication types (the retraction check). Empty when the source
    # has none; languages are joined with ";", publication types are a tuple in the order the source gives them.
    language: str = ""
    pmcid: str = ""
    pub_types: tuple = ()


def is_non_english(language) -> bool | None:
    """Whether a record counts as non-English in the stage-wise PRISMA count: False if its language field lists `eng` (a
    record in "hin;eng" is English), True if it lists languages and none is `eng`, None if the field is empty or
    undetermined (`und`): such a record is language unknown, counted and reported apart, never as English or non-English."""
    tokens = [t for t in str(language or "").lower().replace(",", ";").split(";") if t.strip()]
    tokens = [t.strip() for t in tokens]
    if not tokens or tokens == ["und"]:
        return None
    return "eng" not in tokens


def _text(fragment):
    # only real tags are removed, so "<0.5 mg/L" survives
    return " ".join(html.unescape(re.sub(r"</?[A-Za-z][^<>]*>", " ", fragment or "")).split())


def _first(pattern, text):
    found = re.search(pattern, text, re.S)
    return _text(found[1]).strip(" ") if found else ""


def _raw(pattern, text):
    found = re.search(pattern, text, re.S)
    return found[1] if found else ""


def parse_pubmed(xml):
    out = []
    # textbook chapters (StatPearls and the like) come as PubmedBookArticle
    for art in re.findall(r"<Pubmed(?:Book)?Article>.*?</Pubmed(?:Book)?Article>", xml, re.S):
        # the article's own identifiers only: cited papers carry theirs inside ReferenceList
        own = re.sub(r"<ReferenceList>.*</ReferenceList>", "", art, flags=re.S)
        doi = (_first(r'<ArticleId IdType="doi">(.*?)</ArticleId>', own)
               or _first(r'<ELocationID EIdType="doi"[^>]*>(.*?)</ELocationID>', own))
        abstract = " ".join(_text(a) for a in re.findall(r"<AbstractText[^>]*>(.*?)</AbstractText>", own, re.S))
        language = ";".join(x.lower() for x in (_text(m) for m in re.findall(r"<Language>(.*?)</Language>", own, re.S)) if x)
        pub_types = tuple(x for x in (_text(m) for m in re.findall(r"<PublicationType[^>]*>(.*?)</PublicationType>", own, re.S)) if x)
        out.append(Record("", _first(r"<PMID[^>]*>(\d+)", own), doi.lower(),
                          _text(re.sub(r"</?[ib]>|</?su[bp]>", "", _raw(r"<ArticleTitle[^>]*>(.*?)</ArticleTitle>",
                                                                         own))),
                          _first(r"<PubDate>.*?(\d{4})", own), _first(r"<ISOAbbreviation>(.*?)<", own)
                          or _first(r"<BookTitle[^>]*>(.*?)</BookTitle>", own), abstract,
                          {"pubmed"}, language, _first(r'<ArticleId IdType="pmc">(PMC\d+)</ArticleId>', own), pub_types))
    return out


def parse_europepmc(obj):
    out = []
    for r in obj["resultList"]["result"]:
        pub_types = r.get("pubTypeList", {}).get("pubType", [])
        if isinstance(pub_types, str):
            pub_types = [pub_types]
        out.append(Record("", r.get("pmid", ""), r.get("doi", "").lower(), _text(r.get("title", "")),
                          str(r.get("pubYear", "")),
                          r.get("journalTitle") or r.get("journalInfo", {}).get("journal", {}).get("title", ""),
                          _text(r.get("abstractText", "")), {"europepmc"}, str(r.get("language", "")).strip().lower(),
                          str(r.get("pmcid", "")).strip(), tuple(str(t) for t in pub_types)))
    return out


def dedupe(records):
    """Merge records sharing a PMID or a DOI, or a title and year where neither identifier differs."""
    out, index = [], {}

    def clash(a, b):
        return (a.pmid and b.pmid and a.pmid != b.pmid) or (a.doi and b.doi and a.doi.lower() != b.doi.lower())

    for record in records:
        title = re.sub(r"[^a-z0-9]", "", record.title.lower())
        keys = [k for k in (record.pmid and "pmid:" + record.pmid, record.doi and "doi:" + record.doi.lower(),
                            title and f"title:{title}:{record.year}") if k]
        kept = next((index[k] for k in keys
                     if k in index and not (k.startswith("title:") and clash(index[k], record))), None)
        if kept is None:
            kept = Record(keys[0], record.pmid, record.doi.lower(), record.title, record.year, record.journal,
                          record.abstract, set(record.sources), record.language, record.pmcid, tuple(record.pub_types))
            out.append(kept)
        else:
            kept.sources |= record.sources
            for name in ("pmid", "doi", "abstract", "journal", "language", "pmcid"):
                setattr(kept, name, getattr(kept, name) or getattr(record, name))
            kept.pub_types = tuple(dict.fromkeys(kept.pub_types + tuple(record.pub_types)))
        index.update({k: kept for k in keys})
    return out

