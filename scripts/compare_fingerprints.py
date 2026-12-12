"""Compare the artifact identities of pipeline runs (used by CI and experiment E5).

usage: python scripts/compare_fingerprints.py RUN_DIR [RUN_DIR ...] [--reference FILE]
               [--require-identical]

Prints a Markdown table. With --require-identical the exit code is 1 when the given runs
differ from each other (within-platform reproducibility). Differences from --reference
(e.g. fingerprints produced on another OS) are reported, never fatal.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def identities(run_dir: Path) -> dict[str, tuple[str, str]]:
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    return {
        ref["name"]: (ref["sha256"], ref["fingerprint"])
        for stage in manifest["stages"]
        for ref in stage["outputs"]
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("runs", nargs="+", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--require-identical", action="store_true")
    args = parser.parse_args()

    ids = [identities(r) for r in args.runs]
    ref = None
    if args.reference and args.reference.is_file():
        raw = json.loads(args.reference.read_text(encoding="utf-8"))
        ref = {k: (v["sha256"], v["fingerprint"]) for k, v in raw.items()}

    print(
        "| artifact | runs: same bytes | runs: same content | vs reference: bytes | vs reference: content |"
    )
    print("|---|---|---|---|---|")
    all_same = True
    for name in sorted(ids[0]):
        same_bytes = len({i[name][0] for i in ids}) == 1
        same_content = len({i[name][1] for i in ids}) == 1
        all_same &= same_bytes and same_content
        if ref and name in ref:
            rb = "yes" if ids[0][name][0] == ref[name][0] else "NO"
            rc = "yes" if ids[0][name][1] == ref[name][1] else "NO"
        else:
            rb = rc = "n/a"
        print(
            f"| {name} | {'yes' if same_bytes else 'NO'} | {'yes' if same_content else 'NO'} | {rb} | {rc} |"
        )
    if args.require_identical and not all_same:
        print("\nRuns on this platform are NOT identical.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
