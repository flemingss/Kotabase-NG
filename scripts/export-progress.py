#!/usr/bin/env python3
"""Export learner progress to a local JSON file (kotobase-progress-v1)."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from core.backup import export_progress


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Output path (default: kotobase-progress-YYYYMMDD.json in cwd)",
    )
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    out = args.output or Path(f"kotobase-progress-{stamp}.json")
    payload = export_progress()
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"Wrote {out} ({len(payload['learner_state'])} learner_state rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
