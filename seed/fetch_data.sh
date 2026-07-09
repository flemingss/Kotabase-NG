#!/bin/sh
# Re-fetches the source data used to seed the brain. Run this if you want to
# refresh from upstream later, or extend to additional levels/sources.
set -e
cd "$(dirname "$0")/../data"

curl -sL -o kanji.json https://raw.githubusercontent.com/davidluzgouveia/kanji-data/master/kanji.json
for n in n1 n2 n3 n4 n5; do
  curl -sL -o "$n.csv" "https://raw.githubusercontent.com/elzup/jlpt-word-list/master/src/$n.csv"
done
curl -sL -o accents.txt https://raw.githubusercontent.com/mifunetoshiro/kanjium/master/data/source_files/raw/accents.txt

echo "Fetched kanji.json ($(du -h kanji.json | cut -f1)), 5 JLPT vocab lists, and accents.txt ($(du -h accents.txt | cut -f1))."
