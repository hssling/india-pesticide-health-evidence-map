"""Whether a stored full text carries the numbers of its tables.

`pem.fulltext.fetch` stops at the first source whose document parses. A document that parses is not necessarily a complete
one: a Europe PMC copy can carry the running text and none of the table bodies, and the estimates that live in the tables
are then lost to every reader. The test here is the share of the numbers in a JATS document's table bodies that appear in
the stored text.

A numeric token is a run of digits with exactly one decimal point and digits on both sides, at least four characters long
(`2.566`, `0.001`; not `5`, `1.5`, `1.2.3`). Brackets, percent signs, signs and other punctuation are not part of a token,
so `(1.683-3.912)` holds two. Only the body of a `<table>` counts: a `<table-wrap>` caption, label or footnote repeats the
running text and says nothing about whether the table itself was kept.
"""
import re
import xml.etree.ElementTree as ET

from pem.fulltext import _strip_ns, _text, sections

RUN = re.compile(r"[0-9.]+")
TOKEN = re.compile(r"\d+\.\d+")


def numeric_tokens(text):
    """The set of numeric tokens in a string (see the module note for what a token is)."""
    found = set()
    for run in RUN.findall(text):
        run = run.strip(".")
        if len(run) >= 4 and run.count(".") == 1 and TOKEN.fullmatch(run):
            found.add(run)
    return found


def table_bodies(xml_bytes):
    """How many `<table>` elements the document has."""
    root = ET.fromstring(xml_bytes.encode("utf-8") if isinstance(xml_bytes, str) else xml_bytes)
    return sum(1 for el in root.iter() if isinstance(el.tag, str) and el.tag.split("}", 1)[-1] == "table")


def table_numbers(xml_bytes):
    """The numeric tokens inside the `<table>` bodies of a JATS document (bytes or str). Captions and labels do not count."""
    root = ET.fromstring(xml_bytes.encode("utf-8") if isinstance(xml_bytes, str) else xml_bytes)
    found = set()
    for el in root.iter():
        if isinstance(el.tag, str) and el.tag.split("}", 1)[-1] == "table":
            found |= numeric_tokens(" ".join(el.itertext()))
    return found


def coverage(stored_text, xml_bytes):
    """(tokens of the table bodies that appear in the stored text, tokens in the table bodies). A pair, never a ratio: the
    denominator tells a reader whether 0 of 89 is a loss or 0 of 1 is nothing."""
    wanted = table_numbers(xml_bytes)
    return len(wanted & numeric_tokens(stored_text)), len(wanted)


def is_incomplete(stored_text, xml_bytes, threshold=0.10):
    """True when the tables hold numbers and the share of them in the stored text is strictly below `threshold`."""
    present, total = coverage(stored_text, xml_bytes)
    return total > 0 and present / total < threshold


def image_tables(xml_bytes):
    """How many `<table-wrap>` elements hold no `<table>`: a table kept as an image (`<graphic>`). Its numbers are not in the
    XML at all, so no text extracted from it can carry them and the numeric-token test cannot see the loss."""
    root = ET.fromstring(xml_bytes.encode("utf-8") if isinstance(xml_bytes, str) else xml_bytes)
    return sum(1 for el in root.iter() if isinstance(el.tag, str) and el.tag.split("}", 1)[-1] == "table-wrap"
               and not any(isinstance(d.tag, str) and d.tag.split("}", 1)[-1] == "table" for d in el.iter()))


def floats_text(xml_bytes):
    """The text of the tables and figures that a JATS document keeps in `<floats-group>`, outside `<body>`, one item per
    paragraph, in the form `pem.fulltext.sections` gives a table or figure from a section it drops (`_text` of the element).

    This is the cause of the defect, not a second extractor: `sections` reads `<body>` only, and PMC files whose tables sit in
    `<floats-group>` lose every table body (found on four records, DEV-11). `pem.fulltext` is deposited and is not edited, so
    the repair is `sections` plus this. Only top-level items are taken (a figure inside a table-wrap is already in the
    table-wrap's text), and an item whose `id` also occurs inside `<body>` is skipped, so nothing is emitted twice."""
    root = _strip_ns(ET.fromstring(xml_bytes.encode("utf-8") if isinstance(xml_bytes, str) else xml_bytes))
    body = root.find(".//body")
    in_body = {el.get("id") for el in body.iter() if el.get("id")} if body is not None else set()
    out = []

    def walk(el):
        for child in el:
            if not isinstance(child.tag, str):
                continue
            if child.tag in ("table-wrap", "fig"):
                if child.get("id") not in in_body or child.get("id") is None:
                    out.append(_text(child))
            else:
                walk(child)

    for group in root.iter("floats-group"):
        walk(group)
    return "\n\n".join(out)


def repair_text(xml_bytes):
    """The replacement text for a record whose stored text lost its tables: what `pem.fulltext.sections` extracts, then the
    tables and figures held in `<floats-group>`."""
    return "\n\n".join(part for part in (sections(xml_bytes), floats_text(xml_bytes)) if part)
