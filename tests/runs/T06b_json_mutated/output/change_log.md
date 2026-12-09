# Change log (original -> working copy -> outputs)

- **Original input:** `input/practice-data.csv` (SHA-256 `794d90b0c32189207b6171b60d74246d4363f3f30d7ab6b1cc476f6b25d954d3`) - never modified.
- **Working copy:** `tests/runs/T06b_json_mutated/work/practice-data_working_copy.csv` - byte-for-byte copy (SHA-256 `794d90b0c32189207b6171b60d74246d4363f3f30d7ab6b1cc476f6b25d954d3`); all processing read this copy.
- **Value changes:** none. No missing value was filled, no text was edited, no record was deleted.
- **Rows rejected by documented constraints:** 0 (details in `rejected_records.csv`).
- **Split:** document fields -> `document_inventory.csv`; question/expected_answer -> `evaluation_cases.csv` (linked only by `document_id`).
- **Derived columns added to the inventory:** char_count, word_count, text_fingerprint, duplicate_group, duplicate_of, eval_case_id, eval_case_type, source_file, source_line, provenance, license_note.
- **Duplicates:** 21 of 24 records repeat an earlier text; they are flagged (`duplicate_of`), not removed.
