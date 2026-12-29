# 0004: API and job queue

Status: accepted, 2026-12-28

## Decision

- One worker thread inside the API process runs one job at a time. Job state is in the database, and the browser polls it.
- SQLite by default, through SQLAlchemy with portable column types. `DUB_DATABASE_URL` selects another database.
- A fifth table, `project_languages`, holds the state and results of each language.
- After a restart, an interrupted job runs again once. After a second crash it is marked failed.
- The API has no login. It listens on 127.0.0.1, accepts only local Host headers and refuses changes sent by other web sites.
- A voice profile that fails the consent or voice check is deleted together with its recordings.
- Each render writes a new output folder. The previous files are kept until the next render, so a request that is already reading them does not fail.

## Why

- 16 GB of memory fits one large model at a time, so parallel jobs would not be faster.
- Languages finish at different times while the user edits others. Separate rows avoid lost updates.
- Every pipeline step can be repeated, but a job that runs out of memory must not restart forever.

## Alternatives

- Redis with Celery or RQ: another service to run, with no benefit for one user on one machine.
- Server-sent events for progress: more code than polling a local server once per second.
- Alembic migrations: worth adding when a schema change must keep existing data. Until then, delete `data/app` after a schema change.
