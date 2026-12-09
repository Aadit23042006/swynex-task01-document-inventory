#!/usr/bin/env python3
"""
Document inventory builder
Swynex Generative AI Internship - Curriculum V2 / Task 01
"Prepare licensed documents and evaluation cases"

Workflow (original -> working copy -> outputs)
    input/practice-data.csv            original, never modified (SHA-256 recorded)
      -> work/practice-data_working_copy.csv   byte-for-byte working copy
      -> output/document_inventory.csv         one row per document (NO questions/answers)
      -> output/evaluation_cases.csv           one row per evaluation case (NO document text)
      -> output/rejected_records.csv           rows that broke a documented constraint
      -> output/run_summary.json, change_log.md, run_log.txt

Only the Python standard library is used (Python 3.8+).

Usage:
    python src/doc_inventory.py
    python src/doc_inventory.py --input input/practice-data.csv --out output --work work
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import sys
from collections import Counter, OrderedDict
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# --------------------------------------------------------------------------
# Documented assumptions / constraints (also listed in README.md)
# --------------------------------------------------------------------------
EXPECTED_FIELDS = ["document_id", "section", "text", "question", "expected_answer"]
ID_PATTERN = re.compile(r"^DOCUMENT-\d{4}$")   # C2: document_id is TEXT, format DOCUMENT-NNNN
MAX_TEXT_CHARS = 1000                          # C5: maximum length of the document text
PROVENANCE = "synthetic - fictional practice data supplied by Swynex (Task 01)"
LICENSE_NOTE = "supplied for training use; synthetic/licensed input only; no real customer or student data"

# C6: credentials / personal data must not appear in any field (checked on text, question, answer)
SCAN_PATTERNS = OrderedDict([
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("phone", re.compile(r"(?<!\w)\+?\d[\d\s().-]{8,}\d(?!\w)")),
    ("api_key", re.compile(r"(?i)\b(?:sk|api|key|token|secret|AIza)[-_A-Za-z0-9]{16,}\b")),
    ("password", re.compile(r"(?i)password\s*[:=]")),
])

INVENTORY_FIELDS = [
    "document_id", "section", "text", "char_count", "word_count", "text_fingerprint",
    "duplicate_group", "duplicate_of", "eval_case_id", "eval_case_type",
    "source_file", "source_line", "provenance", "license_note",
]
EVAL_FIELDS = ["case_id", "document_id", "question", "expected_answer", "case_type", "source_line"]
ISSUE_FIELDS = ["source_line", "document_id", "issue_code", "detail"]


class InputError(Exception):
    """Raised when the input cannot be processed at all (clear message, no traceback)."""


class RunLog:
    """Tiny logger: prints (optional) and keeps lines so they can be saved as evidence."""

    def __init__(self, echo=True):
        self.lines = []
        self.echo = echo

    def __call__(self, message):
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        line = "[%sZ] %s" % (stamp, message)
        self.lines.append(line)
        if self.echo:
            try:
                print(line)
            except UnicodeEncodeError:
                print(line.encode("ascii", "replace").decode("ascii"))

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def rel(path):
    """Project-relative POSIX path (keeps logs free of machine-specific absolute paths)."""
    path = Path(path)
    try:
        return path.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return path.name


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint(text):
    normalised = " ".join(text.lower().split())
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()[:12]


def make_issue(line, doc_id, code, detail):
    return {"source_line": line, "document_id": doc_id, "issue_code": code, "detail": detail}


# --------------------------------------------------------------------------
# Reading + validation
# --------------------------------------------------------------------------
def read_input(path, display_name=None):
    """Read the CSV. Missing values are NOT replaced; bad shapes are reported, not repaired.

    Returns (rows, shape_issues, blank_lines_skipped).
    Raises InputError for: missing file, empty file, no header, wrong header, no data rows.
    """
    path = Path(path)
    name = display_name or path.name
    if not path.exists():
        raise InputError("input file not found: %s" % name)
    if not path.is_file():
        raise InputError("input path is not a file: %s" % name)
    if path.stat().st_size == 0:
        raise InputError("input file is empty (0 bytes): %s" % name)

    rows, shape_issues, blank = [], [], 0
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            try:
                header = next(reader)
            except StopIteration:
                raise InputError("input file has no header row: %s" % name)
            header = [h.strip() for h in header]
            if not any(header):
                raise InputError("input file has no header row: %s" % name)
            if header != EXPECTED_FIELDS:
                raise InputError(
                    "unexpected header in %s: expected %s but found %s"
                    % (name, ",".join(EXPECTED_FIELDS), ",".join(header))
                )
            for record in reader:
                line_no = reader.line_num
                if not record or all(cell.strip() == "" for cell in record):
                    blank += 1
                    continue
                if len(record) != len(EXPECTED_FIELDS):
                    shape_issues.append(make_issue(
                        line_no, record[0].strip(), "wrong_field_count",
                        "expected %d fields, found %d" % (len(EXPECTED_FIELDS), len(record))))
                    continue
                row = dict(zip(EXPECTED_FIELDS, record))
                row["_line"] = line_no
                rows.append(row)
    except UnicodeDecodeError as exc:
        raise InputError("input file is not valid UTF-8 text (%s): %s" % (exc.reason, name))
    except csv.Error as exc:
        raise InputError("input file is not valid CSV (%s): %s" % (exc, name))
    except OSError as exc:
        raise InputError("input file cannot be read (%s): %s" % (exc.strerror, name))

    if not rows and not shape_issues:
        raise InputError("input file has a header but no data rows: %s" % name)
    return rows, shape_issues, blank


def validate_rows(rows):
    """Apply constraints C1-C6. Returns (valid_rows, issues). Rows are rejected, never 'fixed'."""
    valid, issues, seen_ids = [], [], {}
    for row in rows:
        line, doc_id = row["_line"], row["document_id"]
        problems = []

        missing = [f for f in EXPECTED_FIELDS if not row[f].strip()]
        if missing:  # C1: every field must be present - missing values are reported, not filled
            problems.append(("missing_value", "empty field(s): " + ", ".join(missing)))
        if doc_id.strip() and not ID_PATTERN.match(doc_id):  # C2
            problems.append(("invalid_document_id", "'%s' does not match DOCUMENT-NNNN" % doc_id))
        if doc_id.strip() and doc_id in seen_ids:  # C3
            problems.append(("duplicate_document_id", "already used on line %d" % seen_ids[doc_id]))
        if len(row["text"]) > MAX_TEXT_CHARS:  # C5
            problems.append(("text_too_long", "text has %d chars (max %d)" % (len(row["text"]), MAX_TEXT_CHARS)))
        for field in ("text", "question", "expected_answer"):  # C6 (value itself is never echoed)
            for name, pattern in SCAN_PATTERNS.items():
                if pattern.search(row[field]):
                    problems.append(("sensitive_content_" + name,
                                     "field '%s' looks like it contains a %s" % (field, name)))

        if problems:
            for code, detail in problems:
                issues.append(make_issue(line, doc_id, code, detail))
        else:
            valid.append(row)
            seen_ids[doc_id] = line
    return valid, issues


# --------------------------------------------------------------------------
# Building the two separate tables
# --------------------------------------------------------------------------
def build_tables(valid_rows, source_name):
    """Documents and evaluation cases are kept in SEPARATE tables (task requirement)."""
    first_seen = OrderedDict()  # fingerprint -> first document_id
    inventory, evals = [], []
    for index, row in enumerate(valid_rows, start=1):
        fp = fingerprint(row["text"])
        if fp not in first_seen:
            first_seen[fp] = row["document_id"]
        group = "G%02d" % (list(first_seen).index(fp) + 1)
        duplicate_of = "" if first_seen[fp] == row["document_id"] else first_seen[fp]
        case_id = "EVAL-%04d" % index
        case_type = "abstain" if row["expected_answer"].strip().lower().startswith("abstain") else "answerable"

        inventory.append(OrderedDict([
            ("document_id", row["document_id"]),
            ("section", row["section"]),
            ("text", row["text"]),
            ("char_count", len(row["text"])),
            ("word_count", len(row["text"].split())),
            ("text_fingerprint", fp),
            ("duplicate_group", group),
            ("duplicate_of", duplicate_of),
            ("eval_case_id", case_id),
            ("eval_case_type", case_type),
            ("source_file", source_name),
            ("source_line", row["_line"]),
            ("provenance", PROVENANCE),
            ("license_note", LICENSE_NOTE),
        ]))
        evals.append(OrderedDict([
            ("case_id", case_id),
            ("document_id", row["document_id"]),
            ("question", row["question"]),
            ("expected_answer", row["expected_answer"]),
            ("case_type", case_type),
            ("source_line", row["_line"]),
        ]))
    return inventory, evals


def write_csv(path, fieldnames, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def crosscheck_json(valid_rows, json_path):
    """Compare the CSV records with the supplied mock-input.json (informational check)."""
    json_path = Path(json_path)
    if not json_path.is_file():
        return {"status": "skipped", "detail": "json file not found", "mismatches": []}
    try:
        data = json.loads(json_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return {"status": "unreadable", "detail": str(exc), "mismatches": []}
    if not isinstance(data, list):
        return {"status": "unreadable", "detail": "JSON root is not a list", "mismatches": []}

    by_id = {}
    for rec in data:
        if isinstance(rec, dict) and "document_id" in rec:
            by_id[str(rec["document_id"])] = rec
    mismatches, csv_ids = [], set()
    for row in valid_rows:
        csv_ids.add(row["document_id"])
        rec = by_id.get(row["document_id"])
        if rec is None:
            mismatches.append({"document_id": row["document_id"], "detail": "missing in JSON"})
            continue
        for field in EXPECTED_FIELDS[1:]:
            if str(rec.get(field)) != row[field]:
                mismatches.append({"document_id": row["document_id"],
                                   "detail": "field '%s' differs" % field})
    for json_id in by_id:
        if json_id not in csv_ids:
            mismatches.append({"document_id": json_id, "detail": "only in JSON"})
    return {"status": "match" if not mismatches else "mismatch",
            "json_records": len(data), "mismatches": mismatches}


def check_dictionary(dictionary_path):
    """Confirm the data dictionary lists exactly the fields this tool expects."""
    dictionary_path = Path(dictionary_path)
    if not dictionary_path.is_file():
        return "skipped (file not found)"
    try:
        with dictionary_path.open("r", encoding="utf-8-sig", newline="") as fh:
            fields = [r["field"].strip() for r in csv.DictReader(fh)]
    except (OSError, KeyError, csv.Error, UnicodeDecodeError) as exc:
        return "unreadable (%s)" % exc
    return "match" if fields == EXPECTED_FIELDS else "mismatch: " + ",".join(fields)


# --------------------------------------------------------------------------
# Pipeline
# --------------------------------------------------------------------------
def run_pipeline(input_csv, out_dir, work_dir, json_path=None, dictionary_path=None, log=None):
    input_csv, out_dir, work_dir = Path(input_csv), Path(out_dir), Path(work_dir)
    log = log if log is not None else RunLog()
    log("START document inventory run for %s" % input_csv.name)

    if not input_csv.exists():
        raise InputError("input file not found: %s" % input_csv.name)
    if not input_csv.is_file():
        raise InputError("input path is not a file: %s" % input_csv.name)

    original_hash = sha256_file(input_csv)
    log("original input: %s  SHA-256=%s" % (rel(input_csv), original_hash))

    work_dir.mkdir(parents=True, exist_ok=True)
    working_copy = work_dir / ("%s_working_copy%s" % (input_csv.stem, input_csv.suffix))
    shutil.copyfile(input_csv, working_copy)
    working_hash = sha256_file(working_copy)
    log("working copy: %s  SHA-256=%s" % (rel(working_copy), working_hash))

    rows, shape_issues, blank = read_input(working_copy, display_name=input_csv.name)
    log("fields expected (5): %s" % ", ".join(EXPECTED_FIELDS))
    valid, row_issues = validate_rows(rows)
    issues = sorted(shape_issues + row_issues, key=lambda i: (i["source_line"], i["issue_code"]))
    records_read = len(rows) + len(shape_issues)
    rejected_rows = len({i["source_line"] for i in issues})
    log("records read=%d valid=%d rejected=%d blank_lines_skipped=%d"
        % (records_read, len(valid), rejected_rows, blank))
    for issue in issues:
        log("REJECTED line %s id=%s code=%s (%s)" % (
            issue["source_line"], issue["document_id"] or "<none>", issue["issue_code"], issue["detail"]))

    out_dir.mkdir(parents=True, exist_ok=True)
    rejected_path = out_dir / "rejected_records.csv"
    write_csv(rejected_path, ISSUE_FIELDS, issues)
    if not valid:
        raise InputError("no valid records remain after validation (see %s)" % rel(rejected_path))

    inventory, evals = build_tables(valid, input_csv.name)
    inventory_path = out_dir / "document_inventory.csv"
    json_inventory_path = out_dir / "document_inventory.json"
    eval_path = out_dir / "evaluation_cases.csv"
    write_csv(inventory_path, INVENTORY_FIELDS, inventory)
    write_csv(eval_path, EVAL_FIELDS, evals)
    json_inventory_path.write_text(json.dumps(inventory, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    log("wrote %s (%d rows)" % (rel(inventory_path), len(inventory)))
    log("wrote %s (%d rows)" % (rel(eval_path), len(evals)))

    json_check = crosscheck_json(valid, json_path) if json_path else {"status": "not requested", "mismatches": []}
    log("JSON cross-check: %s (%d mismatches)" % (json_check["status"], len(json_check["mismatches"])))
    dictionary_check = check_dictionary(dictionary_path) if dictionary_path else "not requested"
    log("data dictionary check: %s" % dictionary_check)

    after_hash = sha256_file(input_csv)
    original_unchanged = (after_hash == original_hash)
    log("original input unchanged after run: %s" % original_unchanged)
    if not original_unchanged:
        raise InputError("the original input file changed during the run")

    unique_texts = len({row["text_fingerprint"] for row in inventory})
    summary = OrderedDict([
        ("run_utc", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("input_file", rel(input_csv)),
        ("input_sha256", original_hash),
        ("working_copy", rel(working_copy)),
        ("working_copy_sha256", working_hash),
        ("original_unchanged", original_unchanged),
        ("fields", EXPECTED_FIELDS),
        ("records_read", records_read),
        ("records_valid", len(valid)),
        ("records_rejected", rejected_rows),
        ("blank_lines_skipped", blank),
        ("unique_document_texts", unique_texts),
        ("duplicate_text_records", len(valid) - unique_texts),
        ("records_per_section", dict(sorted(Counter(r["section"] for r in valid).items()))),
        ("eval_case_types", dict(sorted(Counter(e["case_type"] for e in evals).items()))),
        ("json_crosscheck", json_check),
        ("data_dictionary_check", dictionary_check),
    ])
    summary_path = out_dir / "run_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    change_log = (
        "# Change log (original -> working copy -> outputs)\n\n"
        "- **Original input:** `%s` (SHA-256 `%s`) - never modified.\n"
        "- **Working copy:** `%s` - byte-for-byte copy (SHA-256 `%s`); all processing read this copy.\n"
        "- **Value changes:** none. No missing value was filled, no text was edited, no record was deleted.\n"
        "- **Rows rejected by documented constraints:** %d (details in `rejected_records.csv`).\n"
        "- **Split:** document fields -> `document_inventory.csv`; question/expected_answer -> "
        "`evaluation_cases.csv` (linked only by `document_id`).\n"
        "- **Derived columns added to the inventory:** char_count, word_count, text_fingerprint, "
        "duplicate_group, duplicate_of, eval_case_id, eval_case_type, source_file, source_line, "
        "provenance, license_note.\n"
        "- **Duplicates:** %d of %d records repeat an earlier text; they are flagged (`duplicate_of`), not removed.\n"
        % (rel(input_csv), original_hash, rel(working_copy), working_hash,
           rejected_rows, len(valid) - unique_texts, len(valid))
    )
    (out_dir / "change_log.md").write_text(change_log, encoding="utf-8")
    log("wrote %s, %s, %s" % (rel(summary_path), rel(out_dir / "change_log.md"), rel(rejected_path)))
    log("DONE")
    log.save(out_dir / "run_log.txt")

    return {"summary": summary, "issues": issues, "inventory": inventory, "evals": evals,
            "paths": {"inventory": inventory_path, "evals": eval_path, "rejected": rejected_path,
                      "summary": summary_path, "working_copy": working_copy, "out_dir": out_dir}}


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except Exception:  # pragma: no cover - best effort only
                pass
    parser = argparse.ArgumentParser(description="Build the Task 01 document inventory.")
    parser.add_argument("--input", default=str(PROJECT_ROOT / "input" / "practice-data.csv"))
    parser.add_argument("--json", default=str(PROJECT_ROOT / "input" / "mock-input.json"))
    parser.add_argument("--dictionary", default=str(PROJECT_ROOT / "input" / "data-dictionary.csv"))
    parser.add_argument("--out", default=str(PROJECT_ROOT / "output"))
    parser.add_argument("--work", default=str(PROJECT_ROOT / "work"))
    args = parser.parse_args(argv)
    try:
        result = run_pipeline(args.input, args.out, args.work, json_path=args.json,
                              dictionary_path=args.dictionary)
    except InputError as exc:
        print("ERROR: %s" % exc)
        return 1
    s = result["summary"]
    print("\nSUCCESS: %d records read, %d valid, %d rejected. Outputs in %s"
          % (s["records_read"], s["records_valid"], s["records_rejected"], rel(result["paths"]["out_dir"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
