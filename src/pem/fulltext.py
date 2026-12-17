"""Open full text for eligibility and extraction: a PDF the author supplied, then Europe PMC full-text XML, then PMC, then
an open-access PDF listed by OpenAlex (study 31 DEV-5; only copies OpenAlex marks open access; a site that refuses is not
retried by other means).

Only the parts that carry test results are kept: title, abstract, methods, results, tables and figure captions. The
introduction, discussion, conclusions and references are dropped to keep reading costs down. Texts stay in data_raw/.
"""
import json
import re
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote, urlparse

OPENALEX = "https://api.openalex.org/works/{}?select=locations"
EPMC_XML = "https://www.ebi.ac.uk/europepmc/webservices/rest/{}/fullTextXML"
PMC_XML = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={}"
DROP = re.compile(r"^\s*(\d+\.?\s*)?(introduction|background|discussion|conclusions?|acknowledg|funding|"
                  r"competing|conflicts?|author|references|abbreviations|declarations?|data availability|"
                  r"ethics|supplementary)", re.I)


def _strip_ns(root):
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _text(el):
    return " ".join(" ".join(el.itertext()).split())


def sections(xml):
    root = _strip_ns(ET.fromstring(xml))
    out = []
    title = root.find(".//article-title")
    if title is not None:
        out.append("TITLE: " + _text(title))
    for abstract in root.findall(".//front//abstract"):
        out.append("ABSTRACT: " + _text(abstract))
    body = root.find(".//body")
    if body is None:
        return "\n\n".join(out)
    secs = body.findall("sec")
    if not secs:
        out.append(_text(body))
    for sec in secs:
        head = sec.find("title")
        name = _text(head) if head is not None else ""
        if DROP.match(name):
            for item in sec.iter():
                if item.tag in ("table-wrap", "fig"):
                    out.append(_text(item))
            continue
        out.append(f"== {name}\n" + _text(sec))
    return "\n\n".join(out)


def _file_name(key):
    return re.sub(r"[^A-Za-z0-9.-]+", "_", key)


def _pdf_text(data):
    import fitz
    with fitz.open(stream=data, filetype="pdf") as doc:
        return "\n".join(page.get_text() for page in doc)


def _openalex_pdf(record, get, get_bytes, oa_dir):
    pmid, doi = str(record.get("pmid") or "").strip(), str(record.get("doi") or "").strip()
    ident = f"pmid:{pmid}" if pmid else f"doi:{doi}" if doi else ""
    if not ident:
        return None
    try:
        locations = json.loads(get(OPENALEX.format(quote(ident, safe=":/")))).get("locations") or []
    except (urllib.error.HTTPError, urllib.error.URLError, ValueError, TimeoutError, ConnectionError):
        return None
    urls = [loc["pdf_url"] for loc in locations if loc.get("is_oa") and loc.get("pdf_url")
            and urlparse(loc["pdf_url"]).scheme in ("http", "https")]  # never file:, ftp: or other schemes
    for url in dict.fromkeys(urls):
        try:
            data = get_bytes(url)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            continue
        if not data or not data.startswith(b"%PDF"):
            continue
        try:
            text = _pdf_text(data)
        except Exception:  # noqa: BLE001 - a damaged PDF is simply not obtained
            continue
        if len(text.strip()) > 1000:  # a scanned PDF without a text layer is not read
            if oa_dir is not None:
                Path(oa_dir).mkdir(parents=True, exist_ok=True)
                (Path(oa_dir) / f"{_file_name(record['key'])}.pdf").write_bytes(data)
            return text
    return None


def fetch(record, get, author_dir, get_bytes=None, oa_dir=None):
    """(text, source): source author_pdf, epmc_oa, pmc, openalex_oa or not_obtained (text None)."""
    pdf = Path(author_dir) / f"{_file_name(record['key'])}.pdf"
    if pdf.exists():
        return _pdf_text(pdf.read_bytes()), "author_pdf"
    pmcid = (record.get("pmcid") or "").strip()
    if pmcid:
        for url, source in ((EPMC_XML.format(pmcid), "epmc_oa"), (PMC_XML.format(pmcid.removeprefix("PMC")), "pmc")):
            try:
                xml = get(url)
                text = sections(xml)
                if len(text) > 200 and "<body" in xml:
                    return text, source
            except (urllib.error.HTTPError, urllib.error.URLError, ET.ParseError, TimeoutError, ConnectionError):
                continue
    if get_bytes is not None:
        text = _openalex_pdf(record, get, get_bytes, oa_dir)
        if text:
            return text, "openalex_oa"
    return None, "not_obtained"
