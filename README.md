# multilingual-project

Your voice, in every language.

This project dubs a Korean recording into English, Japanese, Mandarin Chinese and French while keeping the speaker's own voice: timbre, delivery, loudness, pauses and breaths. The goal is what you would have sounded like if you had always spoken that language.

It is a local prototype. Each sentence is synthesized with its own source audio as the reference, so its delivery carries over.

## Layout

| Path | Contents |
| --- | --- |
| `pipeline/` | Python package and the `dub` command |
| `eval/` | Quality metrics, benchmark runner, regression baselines |
| `api/` | FastAPI service, SQLite database, background job queue |
| `web/` | Next.js interface |
| `workers/` | Notes for a future GPU worker; not implemented |
| `docs/` | Progress log, decisions, recording guide, reports |
| `samples/` | Manifest for public test speech; audio is downloaded, not committed |

## Run it

Requirements: a Mac with Apple silicon, 16 GB of memory and about 25 GB of free disk space, plus `brew install uv node ffmpeg`.

```bash
make dev
```

Open http://127.0.0.1:3000. The first run installs the packages, downloads about 13 GB of models and prepares two demo voices with sample videos in `data/demo/`. Everything runs on your computer. The models come from Hugging Face and GitHub.

From the command line:

```bash
uv run dub run input.mp4 --langs en,ja,zh,fr
```

This uses the recordings in `data/eric/` as the voice if there are any, and otherwise the voice in the file. Results are written to `data/jobs/`.

To try the interface without models, run `make api-fake` and `make web` in two terminals. See [web/README.md](web/README.md) for the web commands and tests. `make golden` measures quality again after a pipeline change.

## API

`make api` starts the service on http://127.0.0.1:8000 (interactive reference at `/docs`). `make api-fake` starts it with tone generators instead of models and writes matching recordings to `data/fake`. After changing a route or schema, run `uv run python scripts/export_openapi.py`.

## Scope

- Only your own voice. A voice profile requires a recorded consent statement, and uploads that do not match the profile are refused.
- Not a voice actor library, and not real-time interpretation.

## Documentation

- [Progress log](docs/PROGRESS.md)
- [Decisions](docs/decisions/)
- [Recording guide](docs/recording-guide.md)
