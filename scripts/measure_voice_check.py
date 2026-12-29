"""Measure how often the voice check accepts strangers or refuses the owner.

Uses the speakers in data/public (scripts/fetch_samples.py). See docs/decisions/0006.
"""

from pathlib import Path

import numpy as np
from dub import audio as au
from dub.config import load_config


def main() -> None:
    config = load_config("pipeline/config/default.yaml")
    judge, vad = config.judge.build(), config.vad.build()
    profiles, clips = {}, {}
    for folder in sorted(Path("data/public").glob("spk*")):
        test = au.load_media(folder / "source.wav").mean(axis=0)
        own = au.load_media(folder / "profile.wav").mean(axis=0)
        profiles[folder.name] = judge.embed(own[: 60 * au.RATE], au.RATE)
        spans = [(a, b) for a, b in vad.spans(test, au.RATE) if b - a >= 2][:12]
        clips[folder.name] = [judge.embed(au.cut(test, a, b), au.RATE) for a, b in spans]
    scores = {
        same: np.array(
            [
                float(clip @ profile)
                for speaker, found in clips.items()
                for name, profile in profiles.items()
                if (speaker == name) == same
                for clip in found
            ]
        )
        for same in (True, False)
    }
    print(f"{len(profiles)} speakers, {len(scores[True])} own and {len(scores[False])} other pairs")
    print("| Threshold | Owner refused | Other voice accepted |\n| --- | --- | --- |")
    for limit in (0.25, 0.35, 0.45, 0.5, 0.55, 0.6):
        refused, accepted = (scores[True] < limit).mean(), (scores[False] >= limit).mean()
        print(f"| {limit} | {refused:.1%} | {accepted:.1%} |")


if __name__ == "__main__":
    main()
