# 0001: Working setup

Status: accepted, 2026-12-28

## Decision

- Use the existing public repository.
- Record agent approvals as PR comments that name the role.
- Measure model quality locally and commit the results. CI compares them with the baseline.
- Run `make dev` natively, without Docker.

## Why

- GitHub does not let an account approve its own pull request, and all agents share one account.
- Free CI runners have no GPU and cannot run the synthesis models in reasonable time.
- Docker on macOS cannot reach the Apple GPU (MPS).

## Alternatives

- Small models in CI: they would test different behavior from the product.
- Docker Compose for development: synthesis would be CPU only.
