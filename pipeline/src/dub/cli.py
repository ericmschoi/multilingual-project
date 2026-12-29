"""Command line: dub profile, dub run."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from .config import load_config
from .pipeline import Pipeline
from .types import Accent, DubError, Lang, Progress

app = typer.Typer(no_args_is_help=True, add_completion=False)
AUDIO = {".wav", ".mp3", ".m4a", ".mp4", ".mov", ".flac", ".webm"}


def _show(p: Progress) -> None:
    typer.echo(f"  {p.fraction:4.0%} {p.stage}: {p.message}", err=True)


def _recordings(source: Path) -> list[Path]:
    if source.is_dir():
        return sorted(p for p in source.iterdir() if p.suffix.lower() in AUDIO)
    return [source]


@app.command()
def profile(
    source: Annotated[Path, typer.Argument(help="Recording, or a folder of recordings")],
    out: Annotated[Path, typer.Option(help="Profile folder")] = Path("data/profile"),
    config: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Create a voice profile."""
    try:
        made = Pipeline(load_config(config)).build_profile(_recordings(source), out, _show)
    except DubError as error:
        typer.echo(f"Error ({error.code}): {error.message}", err=True)
        raise typer.Exit(1) from None
    typer.echo(f"Profile saved to {out} from {made.speech_seconds:.0f} s of speech")


@app.command()
def run(
    media: Annotated[Path, typer.Argument(help="Korean audio or video")],
    langs: Annotated[str, typer.Option(help="Comma-separated: en,ja,zh,fr")] = "en,ja,zh,fr",
    voice: Annotated[
        Path | None, typer.Option(help="Profile folder; default: data/eric, then the input itself")
    ] = None,
    out: Annotated[Path | None, typer.Option(help="Output folder")] = None,
    accent: Annotated[Accent, typer.Option()] = Accent.NATIVE,
    config: Annotated[Path | None, typer.Option()] = None,
) -> None:
    """Dub one file into one or more languages."""
    pipeline = Pipeline(load_config(config))
    folder = out or Path("data/jobs") / media.stem
    try:
        targets = [Lang(code.strip()) for code in langs.split(",") if code.strip()]
    except ValueError as error:
        typer.echo(f"Error: {error}. Use en, ja, zh or fr.", err=True)
        raise typer.Exit(2) from None
    try:
        if voice is None:
            voice = folder / "profile"
            if not (voice / "profile.json").exists():
                own = Path("data/eric")
                recordings = _recordings(own) if own.is_dir() else []
                pipeline.build_profile(recordings or [media], voice, _show)
        pipeline.analyze(media, folder, voice, _show)
        report = {}
        for lang in targets:
            typer.echo(f"{lang.value}:", err=True)
            result = pipeline.dub(folder, voice, lang, accent, _show)
            report[lang.value] = {
                "files": {k: str(folder / v) for k, v in result.files.items()},
                "fit": result.fit.score if result.fit else None,
                "metrics": result.metrics.model_dump(),
            }
        (folder / "report.json").write_text(json.dumps(report, indent=1))
        typer.echo(json.dumps(report, indent=1))
    except DubError as error:
        typer.echo(f"Error ({error.code}): {error.message}", err=True)
        raise typer.Exit(1) from None


if __name__ == "__main__":
    app()
