"""Fail when measured quality drops below the baseline or the provisional limits.

uv run python -m dub_eval.gate eval/results/latest.json eval/baselines/pipeline.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# metric: (higher is better, allowed drop from the baseline)
RULES = {
    "speaker_similarity": (True, 0.04),
    "ltas_distance_db": (False, 0.6),
    "f0_correlation": (True, 0.12),
    "loudness_correlation": (True, 0.10),
    "pause_match": (True, 0.15),
    "pitch_range_ratio": (True, 0.10),
    "loudness_diff_lu": (False, 0.5),
    "mos": (True, 0.20),
    "error_rate": (False, 0.04),
}


def compare(latest: dict, baseline: dict) -> list[str]:
    """Return one line per failed check."""
    problems = []
    limits = baseline.get("limits", {})
    for lang, expected in baseline["languages"].items():
        measured = latest.get("languages", {}).get(lang)
        if measured is None:
            problems.append(f"{lang}: not measured")
            continue
        for metric, (higher, allowed) in RULES.items():
            old, new = expected.get(metric), measured.get(metric)
            if old is None:
                continue
            if new is None:
                problems.append(f"{lang} {metric}: missing (baseline {old:.3f})")
            elif (old - new if higher else new - old) > allowed:
                problems.append(f"{lang} {metric}: {new:.3f}, baseline {old:.3f}")
            limit = limits.get(metric)
            if limit is not None and new is not None and (new < limit if higher else new > limit):
                problems.append(f"{lang} {metric}: {new:.3f} is outside the limit {limit}")
    return problems


def main() -> int:
    latest, baseline = (json.loads(Path(p).read_text()) for p in sys.argv[1:3])
    problems = compare(latest, baseline)
    print("\n".join(problems) or "Quality gate passed")
    return bool(problems)


if __name__ == "__main__":
    raise SystemExit(main())
