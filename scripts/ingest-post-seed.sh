#!/usr/bin/env bash
# Idempotent post-seed ingest for M7/M8 graph layers (business, grammar, etc.).
set -euo pipefail

cd "$(dirname "$0")/.."

python3 -m seed.ingest_business
python3 -m seed.ingest_grammar
python3 -m seed.ingest_grammar_expansion
python3 -m seed.ingest_collocations
python3 -m seed.ingest_supplementary

if [ -f data/accents.txt ]; then
  python3 -m seed.enrich_pitch_accent
else
  echo "Skipping pitch accent enrichment — data/accents.txt not found (run seed/fetch_data.sh)."
fi
