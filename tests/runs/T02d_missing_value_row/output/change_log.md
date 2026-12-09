# Change log (original -> working copy -> outputs)

- **Original input:** `tests/synthetic_inputs/SYNTHETIC_missing_value_row.csv` (SHA-256 `e258f909de13d6edc2ca582365c88b7a8042f05bf1c9551f347e333c41719c74`) - never modified.
- **Working copy:** `tests/runs/T02d_missing_value_row/work/SYNTHETIC_missing_value_row_working_copy.csv` - byte-for-byte copy (SHA-256 `e258f909de13d6edc2ca582365c88b7a8042f05bf1c9551f347e333c41719c74`); all processing read this copy.
- **Value changes:** none. No missing value was filled, no text was edited, no record was deleted.
- **Rows rejected by documented constraints:** 1 (details in `rejected_records.csv`).
- **Split:** document fields -> `document_inventory.csv`; question/expected_answer -> `evaluation_cases.csv` (linked only by `document_id`).
- **Derived columns added to the inventory:** char_count, word_count, text_fingerprint, duplicate_group, duplicate_of, eval_case_id, eval_case_type, source_file, source_line, provenance, license_note.
- **Duplicates:** 0 of 2 records repeat an earlier text; they are flagged (`duplicate_of`), not removed.
