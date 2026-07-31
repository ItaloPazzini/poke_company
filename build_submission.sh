#!/usr/bin/env bash
# Build the submission archive for the PTCG AI Battle Challenge.
#
# Usage:
#   bash build_submission.sh
#
# The script expects the official cg/ engine directory to be present
# in the project root (downloaded from the competition page on Kaggle).
# The resulting submission.tar.gz contains:
#   main.py, deck.csv, mcts.py, cg/

set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
OUT="${ROOT}/submission.tar.gz"

echo "=== PTCG Agent — Build Submission ==="

# Validate required files
for f in "${ROOT}/main.py" "${ROOT}/deck.csv"; do
    [[ -f "$f" ]] || { echo "ERROR: missing required file: $f"; exit 1; }
done

if [[ ! -d "${ROOT}/cg" ]]; then
    echo "ERROR: cg/ engine directory not found."
    echo ""
    echo "Download it from the competition page:"
    echo "  https://www.kaggle.com/competitions/pokemon-tcg-ai-battle"
    echo ""
    echo "Accept the competition rules, then run:"
    echo "  kaggle competitions download -f 'sample_submission/sample_submission/cg/__init__.py' -p . pokemon-tcg-ai-battle"
    echo "  (repeat for each file inside cg/)"
    exit 1
fi

tar -czf "${OUT}" \
    -C "${ROOT}" main.py deck.csv mcts.py \
    -C "${ROOT}" cg

SIZE=$(du -sh "${OUT}" | cut -f1)
echo "Created: ${OUT} (${SIZE})"
echo ""
echo "Submit at: https://www.kaggle.com/competitions/pokemon-tcg-ai-battle"
echo "Limit: 5 submissions/day. Only your 2 most recent are scored."
