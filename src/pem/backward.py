"""The backward-citation arm's one wholly empty record, and the refusal that keeps it from matching anything.

DEV-14: the arm holds a reference the sources returned with no title, no year, no PMID and no DOI (an OpenAlex `no_metadata`
reference that both screening readers included under the cannot-judge rule). It is kept: the identification count owns it. But a
title search, or a join on an empty title or on its dedupe key `title::`, would match an arbitrary record or produce a blank row,
which is a worse failure than not finding it. So retrieval refuses it by name (`refuse_if_unretrievable`), and any title search
goes through `title_query`, which refuses an empty title.
"""


class UnretrievableRecord(ValueError):
    """A record with nothing to search or join on was handed to retrieval."""


def _blank(value):
    return not str(value or "").strip()


def has_no_metadata(record):
    """True for a record with no title, no year, no PMID and no DOI."""
    return all(_blank(record.get(field)) for field in ("title", "year", "pmid", "doi"))


def is_untitled_key(key):
    """True for the dedupe key of a record with no title (`title:<title>:<year>` with an empty title), judged from the key alone."""
    return str(key).startswith("title::")


def refuse_if_unretrievable(record):
    """Raise UnretrievableRecord, naming the record, if it has no title, year, PMID or DOI (or its key says it had no title and
    it has no identifier); return None for any other record."""
    key = str(record.get("key", ""))
    no_ids = _blank(record.get("pmid")) and _blank(record.get("doi")) and _blank(record.get("pmcid"))
    if has_no_metadata(record) or (is_untitled_key(key) and no_ids):
        raise UnretrievableRecord(f"{key}: no title, year, PMID or DOI; refused at retrieval (a search on it would match "
                                  "anything)")


def title_query(record):
    """The title to search on, stripped; an empty title raises UnretrievableRecord."""
    title = str(record.get("title") or "").strip()
    if not title:
        raise UnretrievableRecord(f"{record.get('key', '')}: empty title; a title search on it would match anything")
    return title
