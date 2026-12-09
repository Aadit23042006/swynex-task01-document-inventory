#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
PY=python3; command -v python3 >/dev/null 2>&1 || PY=python
echo "=== Step 1: build document inventory ==="
$PY src/doc_inventory.py
echo
echo "=== Step 2: run validation tests ==="
$PY src/run_validation.py
echo
echo 'All steps finished. Open the "output" folder for the deliverables.'
