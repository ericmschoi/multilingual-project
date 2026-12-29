# Progress

Spending to date: $0.

## 2026-12-28

- Set up the repository, agent roles and CI. Confirmed the target machine: Apple M1 Pro, 16 GB memory, 46 GB free disk.
- Built the pipeline, API and web interface. Benchmarked three synthesis models and chose VoxCPM2 provisionally (ADR 0002).

## 2026-12-29

- Dubbed a video into four languages through the web app with real models, then edited and regenerated a sentence. Fixed Korean won turning into yen and yuan.
- Reviews found that a second speaker in a file could be cloned. Every sentence is now checked (ADR 0006).
- `make dev` works from a fresh clone. Wrote the prototype report.
