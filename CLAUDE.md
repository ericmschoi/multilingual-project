# Working agreement

Claude is the tech lead; Eric is the PM. The target is a prototype Eric can use in a browser.

## Rules

- Decide and proceed. Record each decision as a short ADR in `docs/decisions/` (what, why, alternatives).
- Stop and ask Eric only before an action that can cost money: cloud GPUs, paid APIs, hosting, domains, paid plans, or usage beyond a free tier. Give the purpose, estimated cost, free alternative with its quality difference, and a spending limit to approve.
- Everything in the repository is in English. The one exception is `docs/reports/*.ko.md`.
- The repository is public. Never commit secrets, personal data, audio or video.
- Use only models whose license allows commercial use. Read the license of the code, the weights and every dependency loaded at inference. Others are for comparison only.
- Commit prefixes: `[ml]` `[backend]` `[frontend]` `[infra]` `[qa]`. No force push, no history rewriting.
- Log progress in `docs/PROGRESS.md`, one or two lines per day.

## Feature flow

1. Open an issue with inputs, outputs and completion criteria. Define module boundaries in code (Pydantic, OpenAPI).
2. Implement with unit tests on a branch and open a PR.
3. An agent with another role reviews the PR diff. `qa` runs the tests on every PR and adds missing edge cases (empty audio, silence, long files, wrong formats). `frontend` checks API PRs; `backend` checks pipeline PRs.
4. GitHub blocks self-approval, so an approval is a PR comment starting with `APPROVED by <role>`.
5. Squash merge once CI passes, another role approves and the quality gate passes.
6. After each merge, `qa` runs the full flow: upload, dub, download. A break is fixed before new work.
7. After two failed attempts, pick an alternative and write an ADR.

## Product requirements

| ID | Requirement |
| --- | --- |
| R1 | Same timbre and depth as the speaker's Korean voice |
| R2 | Each sentence keeps its loudness, pitch movement, pace, emphasis and pauses |
| R3 | Breaths, laughs and fillers stay where they were |
| R4 | Native-level pronunciation by default, with an option to keep the Korean accent |
| R5 | Sounds like the same microphone in the same room |
| R6 | No monotone delivery, robotic artifacts or audible seams |

## Quality metrics

Speaker similarity (R1), LTAS distance (R1, R5), pitch and loudness contour correlation plus pause match (R2), pitch range ratio (R6), loudness difference in LU (R2), predicted MOS (R6), WER/CER of re-transcribed output (R4).

Models are too large for free CI. Metrics are measured locally and committed as JSON; CI fails when they fall below the committed baseline.
