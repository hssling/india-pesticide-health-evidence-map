"""Hashes of source files."""
import hashlib
from pathlib import Path


def sha256_file(path):
    """SHA-256 of the file as it is, except that CSV files (committed to git) read CRLF as LF."""
    data = Path(path).read_bytes()
    if Path(path).suffix.lower() == ".csv":
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def sha256_raw(path):
    """SHA-256 of the bytes exactly as downloaded: for the archived third-party documents in data_raw/, which are
    never committed, so their hashes must equal those of the original download (and of the sibling study's register)."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
