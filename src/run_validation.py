#!/usr/bin/env python3
"""
Validation runner - Swynex Generative AI Internship, Curriculum V2 / Task 01.

Runs the pipeline against the real input and against clearly labelled SYNTHETIC test inputs,
then writes output/validation_results.csv in the exact column layout of validation-template.csv:
    test_id,test_case,expected,observed,pass_fail,evidence

A test is marked PASS only when every check inside it is satisfied by observed values
(nothing is hard-coded as passed).

Usage:  python src/run_validation.py
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import doc_inventory as di  # noqa: E402

ROOT = di.PROJECT_ROOT
INPUT = ROOT / "input"
SYN = ROOT / "tests" / "synthetic_inputs"
RUNS = ROOT / "tests" / "runs"
LOGS = ROOT / "logs"
OUT = ROOT / "output"
REAL_CSV = INPUT / "practice-data.csv"
REAL_JSON = INPUT / "mock-input.json"
REAL_DICT = INPUT / "data-dictionary.csv"
TEMPLATE = INPUT / "validation-template.csv"

HEADER = ",".join(di.EXPECTED_FIELDS)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def read_dicts(path):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def read_header(path):
    with Path(path).open("r", encoding="utf-8-sig", newline="") as fh:
        return next(csv.reader(fh))


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def make_synthetic_inputs():
    """Create the synthetic test inputs (all fictional - names start with SYNTHETIC_)."""
    SYN.mkdir(parents=True, exist_ok=True)
    write_text(SYN / "SYNTHETIC_empty_zero_bytes.csv", "")
    write_text(SYN / "SYNTHETIC_header_only.csv", HEADER + "\r\n")
    write_text(SYN / "SYNTHETIC_wrong_header.csv",
               "id,section,text,question,answer\r\nDOCUMENT-9001,Access,Synthetic text.,Synthetic question?,Synthetic answer.\r\n")
    write_text(SYN / "SYNTHETIC_missing_value_row.csv", (
        HEADER + "\r\n"
        "DOCUMENT-9001,Access,Synthetic reset note.,How do I reset access?,Use account settings.\r\n"
        "DOCUMENT-9002,Billing,Synthetic invoice note.,,Contact billing support.\r\n"       # question missing
        "DOCUMENT-9003,Privacy,Synthetic privacy note.,Can you share a record?,Abstain; not available.\r\n"
    ))
    long_text = "word " * 250  # 1250 characters > MAX_TEXT_CHARS
    write_text(SYN / "SYNTHETIC_constraint_violations.csv", (
        HEADER + "\r\n"
        "DOCUMENT-9101,Access,Synthetic valid note.,How do I reset access?,Use account settings.\r\n"
        "DOC-9102,Access,Synthetic note with a bad id.,Question?,Answer.\r\n"                       # invalid id
        "DOCUMENT-9101,Billing,Synthetic note re-using an id.,Question?,Answer.\r\n"                 # duplicate id
        "DOCUMENT-9104,Access,Contact synthetic.person@example.com for help.,Question?,Answer.\r\n"  # e-mail
        "DOCUMENT-9105,Access,%s,Question?,Answer.\r\n" % long_text.strip() +                         # too long
        "DOCUMENT-9106,Access,Reset steps. password: not-a-real-secret,Question?,Answer.\r\n"        # password
    ))
    write_text(SYN / "README.txt",
               "All files in this folder are SYNTHETIC test inputs written by src/run_validation.py.\n"
               "They contain no real customer, student or credential data.\n")
    # mutated copy of mock-input.json (one expected_answer altered on purpose)
    data = json.loads(REAL_JSON.read_text(encoding="utf-8-sig"))
    data[2]["expected_answer"] = "SYNTHETIC change: disclose the record."
    write_text(SYN / "SYNTHETIC_mock-input_mutated.json", json.dumps(data, indent=2) + "\n")


def run_case(name, csv_path, json_path=None, real=False):
    """Run the pipeline; return (result_or_None, error_text_or_None, out_dir)."""
    if real:
        out_dir, work_dir = OUT, ROOT / "work"
    else:
        run_dir = RUNS / name
        if run_dir.exists():
            shutil.rmtree(run_dir)
        out_dir, work_dir = run_dir / "output", run_dir / "work"
    log = di.RunLog(echo=False)
    try:
        result = di.run_pipeline(csv_path, out_dir, work_dir, json_path=json_path,
                                 dictionary_path=REAL_DICT if real else None, log=log)
        error = None
    except di.InputError as exc:
        result, error = None, str(exc)
        log("REFUSED: %s" % error)
    log.save(LOGS / ("%s.log" % name))
    return result, error, out_dir


def verdict(test_id, test_case, expected, checks, evidence):
    """checks: list of (observed_text, bool). PASS only if all booleans are True."""
    ok = all(flag for _, flag in checks)
    observed = "; ".join(("%s" % text) if flag else ("%s [CHECK FAILED]" % text) for text, flag in checks)
    return {"test_id": test_id, "test_case": test_case, "expected": expected,
            "observed": observed, "pass_fail": "PASS" if ok else "FAIL", "evidence": evidence}


# --------------------------------------------------------------------------
# tests
# --------------------------------------------------------------------------
def t01_normal():
    original_rows = read_dicts(REAL_CSV)
    result, error, out_dir = run_case("T01_normal_input", REAL_CSV, REAL_JSON, real=True)
    if result is None:
        return verdict("T01", "Normal input", "24 records, 5 fields processed without error",
                       [("pipeline refused: %s" % error, False)], "logs/T01_normal_input.log"), None
    s = result["summary"]
    inventory = read_dicts(out_dir / "document_inventory.csv")
    evals = read_dicts(out_dir / "evaluation_cases.csv")
    ids_ok = [r["document_id"] for r in inventory] == [r["document_id"] for r in original_rows] \
        and all(re.match(r"^DOCUMENT-\d{4}$", r["document_id"]) for r in inventory)
    checks = [
        ("fields=%d (expected 5)" % len(read_header(REAL_CSV)), len(read_header(REAL_CSV)) == 5),
        ("records_read=%d valid=%d rejected=%d (expected 24/24/0)"
         % (s["records_read"], s["records_valid"], s["records_rejected"]),
         (s["records_read"], s["records_valid"], s["records_rejected"]) == (24, 24, 0)),
        ("inventory rows=%d, evaluation rows=%d (expected 24 each)" % (len(inventory), len(evals)),
         len(inventory) == 24 and len(evals) == 24),
        ("document_id kept as text with leading zeros, same order as source (%s..%s)"
         % (inventory[0]["document_id"], inventory[-1]["document_id"]), ids_ok),
        ("data dictionary check=%s" % s["data_dictionary_check"], s["data_dictionary_check"] == "match"),
    ]
    return verdict(
        "T01", "Normal input",
        "practice-data.csv (24 records, 5 fields) is processed with no error; 24 inventory rows and 24 evaluation "
        "cases are written; document_id values are preserved exactly as text",
        checks,
        "logs/T01_normal_input.log; output/document_inventory.csv; output/evaluation_cases.csv; output/run_summary.json",
    ), result


def t02_missing_or_empty():
    checks = []
    cases = [
        ("T02a_zero_byte_file", SYN / "SYNTHETIC_empty_zero_bytes.csv", "empty"),
        ("T02b_header_only_file", SYN / "SYNTHETIC_header_only.csv", "no data rows"),
        ("T02c_missing_file", SYN / "SYNTHETIC_does_not_exist.csv", "not found"),
    ]
    for name, path, needle in cases:
        result, error, out_dir = run_case(name, path)
        refused = result is None and error is not None and needle in error
        no_output = not (out_dir / "document_inventory.csv").exists()
        checks.append(("%s -> refused with message '%s'; no inventory written=%s" % (path.name, error, no_output),
                       refused and no_output))
    result, error, out_dir = run_case("T02d_missing_value_row", SYN / "SYNTHETIC_missing_value_row.csv")
    if result is None:
        checks.append(("missing-value file refused unexpectedly: %s" % error, False))
    else:
        issue = result["issues"][0] if result["issues"] else {}
        ids = [r["document_id"] for r in result["inventory"]]
        checks.append((
            "missing question on line %s flagged as %s; valid=%d; DOCUMENT-9002 left out (not filled)=%s"
            % (issue.get("source_line"), issue.get("issue_code"), result["summary"]["records_valid"],
               "DOCUMENT-9002" not in ids),
            len(result["issues"]) == 1 and issue.get("issue_code") == "missing_value"
            and issue.get("source_line") == 3 and ids == ["DOCUMENT-9001", "DOCUMENT-9003"]))
    return verdict(
        "T02", "Missing or empty input",
        "zero-byte, header-only and non-existent files are refused with a clear message and write no inventory; "
        "a row with an empty question is rejected (reported on its line) and the value is NOT silently filled",
        checks,
        "logs/T02a_zero_byte_file.log; logs/T02b_header_only_file.log; logs/T02c_missing_file.log; "
        "logs/T02d_missing_value_row.log; tests/runs/T02d_missing_value_row/output/rejected_records.csv",
    )


def t03_constraint_violation():
    result, error, out_dir = run_case("T03_constraint_violations", SYN / "SYNTHETIC_constraint_violations.csv")
    if result is None:
        return verdict("T03", "Constraint violation", "violating rows rejected, valid row kept",
                       [("pipeline refused: %s" % error, False)], "logs/T03_constraint_violations.log")
    codes = {i["issue_code"] for i in result["issues"]}
    wanted = {"invalid_document_id", "duplicate_document_id", "sensitive_content_email",
              "text_too_long", "sensitive_content_password"}
    kept = [r["document_id"] for r in result["inventory"]]
    rejected_rows = read_dicts(out_dir / "rejected_records.csv")
    checks = [
        ("issue codes found: %s" % ", ".join(sorted(codes)), codes == wanted),
        ("valid rows kept=%s (expected only DOCUMENT-9101)" % kept, kept == ["DOCUMENT-9101"]),
        ("records_rejected=%d (expected 5)" % result["summary"]["records_rejected"],
         result["summary"]["records_rejected"] == 5),
        ("rejected_records.csv rows=%d" % len(rejected_rows), len(rejected_rows) == 5),
    ]
    return verdict(
        "T03", "Constraint violation",
        "bad id format, duplicate id, e-mail address, password text and over-long text are each rejected with a "
        "specific issue code; the one valid row is kept; nothing is auto-corrected",
        checks,
        "logs/T03_constraint_violations.log; tests/runs/T03_constraint_violations/output/rejected_records.csv",
    )


def t04_duplicates(t01_result):
    if t01_result is None:
        return verdict("T04", "Duplicate documents flagged", "n/a", [("T01 did not run", False)], "n/a")
    inv = read_dicts(OUT / "document_inventory.csv")
    dup_rows = [r for r in inv if r["duplicate_of"]]
    firsts = {r["duplicate_of"] for r in dup_rows}
    s = t01_result["summary"]
    checks = [
        ("unique texts=%d (expected 3)" % s["unique_document_texts"], s["unique_document_texts"] == 3),
        ("records flagged duplicate_of=%d (expected 21)" % len(dup_rows), len(dup_rows) == 21),
        ("duplicates point to %s" % ", ".join(sorted(firsts)),
         firsts == {"DOCUMENT-0001", "DOCUMENT-0002", "DOCUMENT-0003"}),
        ("no row removed: inventory rows=%d" % len(inv), len(inv) == 24),
    ]
    return verdict(
        "T04", "Duplicate documents flagged (not removed)",
        "the 24 records contain 3 unique texts; 21 repeats are flagged with duplicate_of and all 24 rows stay in the inventory",
        checks, "output/document_inventory.csv (columns duplicate_group, duplicate_of); output/run_summary.json")


def t05_separation():
    inv_header = read_header(OUT / "document_inventory.csv")
    ev_header = read_header(OUT / "evaluation_cases.csv")
    inv = read_dicts(OUT / "document_inventory.csv")
    evals = read_dicts(OUT / "evaluation_cases.csv")
    inv_ids = {r["document_id"] for r in inv}
    original = read_dicts(REAL_CSV)
    abstain_expected = sum(1 for r in original if r["expected_answer"].lower().startswith("abstain"))
    abstain_observed = sum(1 for r in evals if r["case_type"] == "abstain")
    checks = [
        ("inventory has question/expected_answer columns=%s" % any(c in inv_header for c in ("question", "expected_answer")),
         not any(c in inv_header for c in ("question", "expected_answer"))),
        ("evaluation file has document text column=%s" % ("text" in ev_header), "text" not in ev_header),
        ("every evaluation document_id exists in inventory=%s" % all(e["document_id"] in inv_ids for e in evals),
         all(e["document_id"] in inv_ids for e in evals)),
        ("case_id unique=%s" % (len({e["case_id"] for e in evals}) == len(evals)),
         len({e["case_id"] for e in evals}) == len(evals)),
        ("abstain cases=%d (expected %d from the original file)" % (abstain_observed, abstain_expected),
         abstain_observed == abstain_expected == 8),
    ]
    return verdict(
        "T05", "Documents and evaluation cases kept separate",
        "document_inventory.csv holds no questions/answers; evaluation_cases.csv holds no document text; they link only by document_id; "
        "8 privacy cases are typed 'abstain'",
        checks, "output/document_inventory.csv; output/evaluation_cases.csv")


def t06_json_crosscheck():
    good, err_g, _ = run_case("T06a_json_match", REAL_CSV, REAL_JSON)
    bad, err_b, _ = run_case("T06b_json_mutated", REAL_CSV, SYN / "SYNTHETIC_mock-input_mutated.json")
    if good is None or bad is None:
        return verdict("T06", "CSV vs mock-input.json cross-check", "see expected",
                       [("pipeline refused: %s %s" % (err_g, err_b), False)], "logs/T06a_json_match.log")
    g = good["summary"]["json_crosscheck"]
    b = bad["summary"]["json_crosscheck"]
    bm = b["mismatches"]
    checks = [
        ("real JSON: status=%s mismatches=%d" % (g["status"], len(g["mismatches"])),
         g["status"] == "match" and not g["mismatches"]),
        ("altered JSON: status=%s mismatches=%s" % (b["status"], bm),
         b["status"] == "mismatch" and len(bm) == 1 and bm[0]["document_id"] == "DOCUMENT-0003"
         and "expected_answer" in bm[0]["detail"]),
    ]
    return verdict(
        "T06", "CSV vs mock-input.json cross-check",
        "supplied mock-input.json matches practice-data.csv (0 mismatches); a deliberately altered synthetic copy "
        "is detected (1 mismatch on DOCUMENT-0003 expected_answer)",
        checks, "logs/T06a_json_match.log; logs/T06b_json_mutated.log; tests/synthetic_inputs/SYNTHETIC_mock-input_mutated.json")


def t07_integrity(t01_result):
    if t01_result is None:
        return verdict("T07", "Original input unchanged", "n/a", [("T01 did not run", False)], "n/a")
    s = t01_result["summary"]
    now_hash = di.sha256_file(REAL_CSV)
    work_hash = di.sha256_file(ROOT / "work" / "practice-data_working_copy.csv")
    checks = [
        ("original SHA-256 now=%s... equals hash recorded at run start=%s" % (now_hash[:12], now_hash == s["input_sha256"]),
         now_hash == s["input_sha256"]),
        ("working copy identical to original=%s" % (work_hash == now_hash), work_hash == now_hash),
        ("run_summary original_unchanged=%s" % s["original_unchanged"], s["original_unchanged"] is True),
    ]
    return verdict(
        "T07", "Original input unchanged (original-to-output workflow)",
        "input/practice-data.csv keeps its hash after the run; work/ holds an identical copy; outputs are written elsewhere",
        checks, "output/run_summary.json; output/change_log.md; work/practice-data_working_copy.csv")


def t08_wrong_header():
    result, error, out_dir = run_case("T08_wrong_header", SYN / "SYNTHETIC_wrong_header.csv")
    refused = result is None and error is not None and "unexpected header" in error
    no_output = not (out_dir / "document_inventory.csv").exists()
    return verdict(
        "T08", "Constraint violation: schema (wrong header)",
        "a file whose header differs from the 5 documented fields is refused with a clear message and writes no inventory",
        [("message='%s'; no inventory written=%s" % (error, no_output), refused and no_output)],
        "logs/T08_wrong_header.log")


# --------------------------------------------------------------------------
def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except Exception:  # pragma: no cover
                pass
    make_synthetic_inputs()
    results = []
    r01, t01_result = t01_normal()
    results.append(r01)
    results.append(t02_missing_or_empty())
    results.append(t03_constraint_violation())
    results.append(t04_duplicates(t01_result))
    results.append(t05_separation())
    results.append(t06_json_crosscheck())
    results.append(t07_integrity(t01_result))
    results.append(t08_wrong_header())

    try:
        fields = read_header(TEMPLATE)
    except (OSError, StopIteration):
        fields = ["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"]
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "validation_results.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)

    lines = ["# Validation results\n", "| Test | Case | Result |", "|---|---|---|"]
    lines += ["| %s | %s | %s |" % (r["test_id"], r["test_case"], r["pass_fail"]) for r in results]
    (OUT / "validation_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print("%-5s %-55s %s" % ("ID", "TEST", "RESULT"))
    for r in results:
        print("%-5s %-55s %s" % (r["test_id"], r["test_case"][:55], r["pass_fail"]))
    failed = [r["test_id"] for r in results if r["pass_fail"] != "PASS"]
    if failed:
        print("\nFAILED: %s" % ", ".join(failed))
        for r in results:
            if r["pass_fail"] != "PASS":
                print("  %s observed: %s" % (r["test_id"], r["observed"]))
        return 1
    print("\nALL %d VALIDATION TESTS PASSED - see output/validation_results.csv" % len(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
