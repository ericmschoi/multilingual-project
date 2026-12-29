# Public test speech

Audio is never committed. `scripts/fetch_samples.py` downloads it to `data/public/`.

| Source | License | Use |
| --- | --- | --- |
| [Zeroth-Korean](https://www.openslr.org/40/), test split | CC BY 4.0, Lucas Jo (Atlas Guide) and Wonkyum Lee (Gridspace) | Development and regression samples |
| [FLEURS](https://huggingface.co/datasets/google/fleurs), Korean dev split | CC BY 4.0, Google | One model comparison (`docs/decisions/0002`) |

Clips from one speaker are joined with natural gaps to form a longer recording. The speech is read news text, so it does not exercise laughter or strong emotion.
