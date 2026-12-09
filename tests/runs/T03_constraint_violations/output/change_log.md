# Change log (original -> working copy -> outputs)

- **Original input:** `tests/synthetic_inputs/SYNTHETIC_constraint_violations.csv` (SHA-256 `10f72d8a0d46a80cc9f5629274a5fe766147bf15d36dbbd51d31f689c1f75995`) - never modified.
- **Working copy:** `tests/runs/T03_constraint_violations/work/SYNTHETIC_constraint_violations_working_copy.csv` - byte-for-byte copy (SHA-256 `10f72d8a0d46a80cc9f5629274a5fe766147bf15d36dbbd51d31f689c1f75995`); all processing read this copy.
- **Value changes:** none. No missing value was filled, no text was edited, no record was deleted.
- **Rows rejected by documented constraints:** 5 (details in `rejected_records.csv`).
- **Split:** document fields -> `document_inventory.csv`; question/expected_answer -> `evaluation_cases.csv` (linked only by `document_id`).
- **Derived columns added to the inventory:** char_count, word_count, text_fingerprint, duplicate_group, duplicate_of, eval_case_id, eval_case_type, source_file, source_line, provenance, license_note.
- **Duplicates:** 0 of 1 records repeat an earlier text; they are flagged (`duplicate_of`), not removed.
