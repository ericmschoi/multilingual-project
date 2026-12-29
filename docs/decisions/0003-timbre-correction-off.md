# 0003: Timbre correction is off by default

Status: accepted, 2026-12-28

## Decision

Keep the OpenVoice V2 tone color converter as an optional engine (`settings.voice_conversion`), off by default.

## Why

The specification turns it on only if speaker similarity rises and naturalness does not fall. On the 24 VoxCPM2 benchmark clips (2 speakers, 4 languages) both fell:

| Metric | Off | On |
| --- | --- | --- |
| Speaker similarity | 0.592 | 0.529 |
| Predicted MOS | 3.13 | 2.65 |

It also limits output to 22.05 kHz and takes 1.6 s per clip on the CPU.

## Alternatives

- Seed-VC: GPL-3.0 code, not used in the product.
- Chatterbox voice conversion (weights listed as Apache-2.0): 2.6 GB. Worth testing if similarity needs to rise further.
