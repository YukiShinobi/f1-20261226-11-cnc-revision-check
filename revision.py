"""Compare explicit CNC program headers with a local drawing release register."""
import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re


TOKEN = re.compile(r"[A-Za-z0-9_.-]{1,64}")
TAG = re.compile(r"\(\s*(PART|DRAWING|REV)\s*=\s*([A-Za-z0-9_.-]{1,64})\s*\)", re.IGNORECASE)
TAG_PREFIX = re.compile(r"\(\s*(PART|DRAWING|REV)\b", re.IGNORECASE)
COMMENT_OR_DELIMITER = re.compile(r"%(?:\s*\([^()]*\))?|O[0-9]+(?:\s*\([^()]*\))?|\([^()]*\)", re.IGNORECASE)
FIELDS = ("part", "drawing", "revision", "status")
MAX_BYTES = 4 * 1024 * 1024


def read_local(path):
    with path.open("rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"{path.name}: file exceeds 4 MiB")
    return data


def register(raw):
    reader = csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != list(FIELDS):
        raise ValueError("expected register header part,drawing,revision,status")
    current, known = {}, {}
    for row in reader:
        if len(row) != len(FIELDS) or not all(TOKEN.fullmatch(field) for field in row):
            raise ValueError(f"register line {reader.line_num}: invalid fields")
        part, drawing, revision, status = row
        if status not in ("released", "superseded", "withdrawn"):
            raise ValueError(f"register line {reader.line_num}: unknown status")
        key = (part, drawing, revision)
        if key in known:
            raise ValueError(f"register line {reader.line_num}: duplicate release record")
        if status == "released":
            if part in current:
                raise ValueError(f"register line {reader.line_num}: more than one release for {part}")
            current[part] = dict(drawing=drawing, revision=revision)
        known[key] = status
    if not known:
        raise ValueError("empty drawing register")
    return current, known


def header(raw):
    # The contract is a prologue of standalone tag comments, optional
    # blank lines, a program number, and '%' delimiters. The body is opaque.
    values = {}
    for number, chunk in enumerate(raw.removeprefix(b"\xef\xbb\xbf").split(b"\n", 40)[:40], 1):
        line = chunk.strip().decode("ascii", "replace")
        if not line:
            continue
        match = TAG.fullmatch(line)
        if match:
            name = match[1].lower()
            if name in values:
                raise ValueError(f"line {number}: repeated {name} tag")
            values[name] = match[2]
        elif TAG_PREFIX.match(line):
            raise ValueError(f"line {number}: malformed drawing tag")
        elif not COMMENT_OR_DELIMITER.fullmatch(line):
            break
    missing = sorted({"part", "drawing", "rev"} - values.keys())
    if missing:
        raise ValueError("missing tag(s) " + ", ".join(missing))
    return dict(part=values["part"], drawing=values["drawing"], revision=values["rev"])


def status_of(actual, expected, known):
    part, drawing, revision = (actual[field] for field in FIELDS[:3])
    status = known.get((part, drawing, revision))
    if status == "released":
        return "match"
    if status is not None:
        return status
    if expected is None:
        return "no_current_release"
    if drawing != expected["drawing"]:
        return "drawing_mismatch"
    return "unregistered_revision"


def audit(register_path, programs):
    raw = read_local(register_path)
    current, known = register(raw)
    rows = []
    for path in programs:
        row = dict(program=str(path))
        try:
            data = read_local(path)
        except (OSError, ValueError) as exc:
            rows.append(dict(row, status="unreadable", detail=str(exc)))
            continue
        row["program_sha256"] = sha256(data).hexdigest()
        try:
            actual = header(data)
        except ValueError as exc:
            rows.append(dict(row, status="invalid_header", detail=str(exc)))
            continue
        expected = current.get(actual["part"])
        rows.append(dict(row, actual=actual, expected=expected, status=status_of(actual, expected, known)))
    counts = {}
    for row in rows:
        status = row["status"]
        counts[status] = counts.get(status, 0) + 1
    return dict(register_sha256=sha256(raw).hexdigest(), counts=counts, programs=rows,
                hold=[row["program"] for row in rows if row["status"] != "match"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("register", type=Path)
    parser.add_argument("programs", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        report = audit(args.register, args.programs)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    return int(bool(report["hold"]))


if __name__ == "__main__":
    raise SystemExit(main())
