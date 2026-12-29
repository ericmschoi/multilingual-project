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

## Known gap

The model rarely returns stressed words, so source emphasis is shown in the editor but is not reliably marked in the translation.
