# 0006: Voice check at 0.5, for the file and for each sentence

Status: accepted, 2026-12-29

## Decision

- A file is refused when its speech as a whole, or more than 30% of its longer passages, scores below 0.5 against the voice profile (ECAPA cosine similarity).
- A sentence below 0.5 never becomes a voice reference. It is spoken with the profile recording instead.

## Why

Only the owner's voice may be cloned. The first version refused passages below 0.25 and used every sentence as its own reference, so a second person who spoke for less than 30% of a file would have been cloned.

Measured with `scripts/measure_voice_check.py` on 10 Zeroth-Korean speakers (56 own and 504 other pairs, passages of at least 2 s):

| Threshold | Owner refused | Other voice accepted |
| --- | --- | --- |
| 0.25 | 1.8% | 51.0% |
| 0.45 | 1.8% | 11.5% |
| **0.5** | **1.8%** | **5.8%** |
| 0.55 | 1.8% | 2.0% |
| 0.6 | 3.6% | 0.6% |

These are single passages. A whole file must also pass as one, so accepting a stranger's file is less likely than the table suggests.

## What speaks against it

Each speaker's recordings come from one microphone. A profile recorded on a different microphone scores lower, by an amount we have not measured. 0.5 instead of 0.55 leaves room for that. If the owner is refused, record the profile with the microphone used for the videos.

## Alternatives

- Refuse any file with a second voice: a short clip of someone else in a video would block the whole job.
