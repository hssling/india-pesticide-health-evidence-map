"""Phase 2, Task 16, step 0: the abstracts of the backward arm, for the retrieval status.

Run: PYTHONPATH=src python src/14d_backward_abstracts.py <scratch root>   (not with -I). The arm table holds no abstracts (third-party
text is never committed); the screening batches of the scratch root (see 14_backward_arm.py) do. This copies the arm's abstracts
into data_raw/backward/abstracts.jsonl (git-ignored), which `06_fulltext.py` reads to tell abstract_only from not_obtained_text.
Pass 1 and pass 2 hold the same text for an id; pass 1's is used. A record the batches do not hold raises, naming the keys.
`--topup` (Task 27, DEV-23) does the same for the top-up's kept records (data/search/records_backward_topup_kept.csv) into
data_raw/backward/abstracts_backward_topup.jsonl: the T01 batch sits in the same folders and index as the first screen's (pem.arms names the files).
"""
import json
import sys
from pathlib import Path

import pandas as pd

from import_guard import assert_pem_is_local
from pem.arms import names

ROOT = Path(__file__).resolve().parents[1]


def _read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def parse_batch(text):
    """{id: abstract} from a batch file of `### id`, `T: title`, `A: abstract` blocks; `(no abstract)` is an empty abstract."""
    out, current, lines = {}, None, []
    for line in text.splitlines() + ["### "]:
        if line.startswith("### "):
            if current is not None:
                abstract = " ".join(lines).strip()
                out[current] = "" if abstract == "(no abstract)" else abstract
            current, lines = line[4:].strip(), []
        elif current is not None and line.startswith("A:"):
            lines = [line[2:].strip()]
        elif current is not None and lines and not line.startswith("T:"):
            lines.append(line.strip())
    return out


def build(scratch, root=ROOT, arm=True):
    scratch, root, files = Path(scratch), Path(root), names(arm)
    index = _read(scratch / "data" / "screening" / "batch_index.csv")
    index = index[index["pass"] == "1"]
    by_key = {}
    for file in sorted(index["batch_file"].unique()):
        batch = parse_batch((scratch / "data_raw" / "screening" / "batches" / "pass1" / file).read_text(encoding="utf-8"))
        for _, row in index[index["batch_file"] == file].iterrows():
            if row["batch_id"] in batch:
                by_key[row["key"]] = batch[row["batch_id"]]
    keys = list(_read(root / files.records)["key"])
    missing = [k for k in keys if k not in by_key]
    if missing:
        raise RuntimeError(f"{len(missing)} arm records have no abstract entry in the screening batches, e.g. {missing[:3]}. "
                           "Nothing was written")
    path = root / files.abstracts
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        for key in keys:
            handle.write(json.dumps({"key": key, "abstract": by_key[key]}) + "\n")
    return len(keys), sum(1 for k in keys if by_key[k])


def main(argv):
    assert_pem_is_local()
    if len(argv) not in (1, 2) or argv[1:] not in ([], ["--topup"]):
        sys.exit("usage: python src/14d_backward_abstracts.py <scratch root holding the screened arm's batches> [--topup]")
    total, held = build(argv[0], arm="topup" if argv[1:] else True)
    print(f"{total} arm records; {held} hold an abstract, {total - held} have none")


if __name__ == "__main__":
    main(sys.argv[1:])
