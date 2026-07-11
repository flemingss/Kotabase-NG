#!/usr/bin/env python3
"""Import learner progress from a kotobase-progress-v1 JSON file (replace)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from core.backup import import_progress


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="Progress JSON from export-progress.py or /backup")
    parser.add_argument(
        "--confirm-replace",
        action="store_true",
        help="Required — overwrites current reviews/encounters/proposals/learner_state",
    )
    args = parser.parse_args()
    if not args.confirm_replace:
        print("Refusing to import without --confirm-replace", file=sys.stderr)
        return 2
    data = json.loads(args.file.read_text(encoding="utf-8"))
    counts = import_progress(data, replace=True)
    print(
        "Restored: "
        f"{counts['learner_state']} learner_state, "
        f"{counts['reviews']} reviews, "
        f"{counts['encounters']} encounters, "
        f"{counts['advisor_proposals']} proposals"
    )
    if counts.get("skipped_count"):
        print(
            f"Skipped {counts['skipped_count']} missing node_id(s): "
            f"{', '.join(counts['skipped_node_ids'][:20])}"
            + ("…" if counts["skipped_count"] > 20 else ""),
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
