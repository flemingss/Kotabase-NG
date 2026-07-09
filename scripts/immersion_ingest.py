#!/usr/bin/env python3
"""
Immersion ingest — tokenize Japanese text and log encounters for resolved nodes.

Usage:
  python3 scripts/immersion_ingest.py "今日は寿司を食べました。"
  python3 scripts/immersion_ingest.py -f subtitles.srt --context "episode-1"
  cat session.txt | python3 scripts/immersion_ingest.py --context "novel-ch3"
"""
import argparse
import sys

from core import process_immersion_text


def main() -> int:
    parser = argparse.ArgumentParser(description="Resolve immersion text against the knowledge graph")
    parser.add_argument("text", nargs="?", help="Japanese text to process")
    parser.add_argument("-f", "--file", help="read text from file")
    parser.add_argument("-c", "--context", help="source note stored on encounters")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="resolve only — do not log encounters",
    )
    args = parser.parse_args()

    if args.file:
        text = open(args.file, encoding="utf-8").read()
    elif args.text:
        text = args.text
    else:
        text = sys.stdin.read()

    if not text.strip():
        print("No text provided.", file=sys.stderr)
        return 1

    result = process_immersion_text(
        text,
        context=args.context,
        module="immersion",
        log_matches=not args.dry_run,
    )

    print(f"Matched {len(result['matched'])} nodes ({result['encounter_count']} encounters logged)")
    for m in result["matched"]:
        print(f"  ✓ {m['surface']} → {m['label']} ({m['type']})")

    if result["unmatched"]:
        print(f"\nUnmatched tokens ({len(result['unmatched'])}) — advisor input, not stored:")
        for u in result["unmatched"][:30]:
            print(f"  ? {u}")
        if len(result["unmatched"]) > 30:
            print(f"  … and {len(result['unmatched']) - 30} more")

    return 0


if __name__ == "__main__":
    sys.exit(main())
