# 0002: VoxCPM2 is the default synthesis model

Status: provisional, 2026-12-29. The PM should compare both finalists by ear.

## Decision

Use `mlx-community/VoxCPM2-8bit` (Apache-2.0, 3.2 GB). Keep Qwen3-TTS 1.7B Base (Apache-2.0) as a tested alternative: `DUB_CONFIG=pipeline/config/qwen3.yaml`.

## Measurements

**Single clip, no selection.** 6 Korean sentences, 2 speakers, 4 languages, 24 clips per row. Averages over languages. Source: `eval/baselines/tts-benchmark.json`.

| Model | Mode | Speaker similarity | MOS | Error rate | Pitch correlation | Time / audio |
| --- | --- | --- | --- | --- | --- | --- |
| VoxCPM2 | native | 0.592 | 3.13 | 4.6% | 0.35 | 0.95 |
| VoxCPM2 | keep Korean accent | 0.668 | 3.07 | 12.1% | 0.31 | 1.24 |
| Qwen3-TTS | native | 0.569 | 3.83 | 3.3% | 0.19 | 0.54 |
| Qwen3-TTS | keep Korean accent | 0.641 | 3.69 | 28.2% | 0.26 | 1.27 |
| Confucius4-TTS (int8) | native | 0.632 | 2.88 | 15.8% | 0.23 | 7.62 |

**Whole pipeline, best of 3 candidates.** 6 sentences per language. Averages over languages.

| Model | Speaker similarity | MOS | Error rate | Pitch correlation | Pitch range match |
| --- | --- | --- | --- | --- | --- |
| VoxCPM2 | 0.621 | 3.04 | 4.8% | 0.32 | 0.88 |
| Qwen3-TTS | 0.586 | 3.71 | 4.9% | 0.31 | 0.89 |

**Cleaner recordings.** 4 FLEURS speakers whose clips score MOS 3.2 to 4.1 (the Zeroth clips above score 1.7 to 2.6), 20 clips per model.

| Model | Speaker similarity | MOS |
| --- | --- | --- |
| VoxCPM2 | 0.617 | 3.48 |
| Qwen3-TTS | 0.581 | 3.88 |

## Why

- Voice identity (R1) is the point of the product, and VoxCPM2 is closer to the speaker in all three tests.
- VoxCPM2 uses each source sentence as its reference (R2). In native mode Qwen3-TTS uses only a speaker embedding.
- The accent option works in all four languages with VoxCPM2. With Qwen3-TTS, Chinese in that mode had a 78% error rate.
- VoxCPM2 outputs 48 kHz; Qwen3-TTS outputs 24 kHz.

## What speaks against it

Qwen3-TTS scores higher for naturalness in every test. The gap narrows from 0.70 to 0.40 on cleaner recordings, so part of it is VoxCPM2 reproducing the recording's noise, but not all of it. After candidate selection the two are equal on pitch correlation. The samples are small, and the MOS model was not trained on Korean speakers' dubs.

## Rejected

- **Confucius4-TTS**: 51% error rate in Japanese and 7.6 times slower than real time on this Mac. This is the 8-bit MLX port, not the original PyTorch model. At inference it does not load the non-commercial MaskGCT weights.
- **OmniVoice**: its README licenses the weights CC-BY-NC. Not downloaded.
- **X-Voice**: weights are CC-BY-NC. **IndexTTS 2.5**: no Korean or French.

## Provisional limits

Per language, on the golden samples: speaker similarity at least 0.45, MOS at least 2.5, error rate at most 15%, pitch range match at least 0.70, pitch correlation at least 0.10, LTAS distance at most 5 dB, loudness difference at most 1 LU. CI also fails when a metric drops from the baseline by more than the tolerance in `eval/src/dub_eval/gate.py`.
