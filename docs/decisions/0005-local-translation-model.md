# 0005: Gemma 4 12B translates locally

Status: accepted, 2026-12-28

## Decision

Translate with `mlx-community/gemma-4-12B-it-4bit` (6.8 GB, 7.7 GB peak memory). A paid language model stays an option that needs the PM's approval.

The base model `google/gemma-4-12B-it` lists Apache-2.0 on its model card. The converted copy does not state a license itself; it is a quantized form of those weights.

## Why

Compared with Qwen3.5 9B (4-bit) on Korean sentences written for the test:

| | Gemma 4 12B | Qwen3.5 9B |
| --- | --- | --- |
| French | Correct in one call | First reply was in English; retries had errors such as "j'ai allé" |
| Speech level | Follows casual and formal Korean | Mostly casual |
| Idiom "말이 안 되죠" (about a price) | "incredible" | Correct only after a prompt change |

This was a small reading test by the tech lead, not a scored translation benchmark.

## Safeguards

- Replies in the wrong language or containing Korean are rejected and retried, one sentence at a time.
- Each sentence has a target length and a maximum. Lines that are still too long after synthesis are shortened once and spoken again.

## Speaking rates

The length estimate uses one speaking rate per language. The first guesses were compared with 24 VoxCPM2 clips per language and corrected:

| Language | First guess | Measured / estimated length | Rate now |
| --- | --- | --- | --- |
| English | 2.7 words/s | 0.86 | 3.1 |
| Japanese | 6.8 characters/s | 1.05 | 6.5 |
| Chinese | 4.6 characters/s | 0.82 | 5.6 |
| French | 3.0 words/s | 0.74 | 4.0 |

## Known gaps

- The language check knows only common words. English without any of them passes as French, and a few correct English lines ("Visit Rio de Janeiro.") are retried.
- The currency check misses some forms, such as 一万块 for yuan.
- The model rarely returns stressed words, so source emphasis is shown in the editor but is not reliably marked in the translation.
