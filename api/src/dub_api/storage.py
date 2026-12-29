"""Files on disk. Folder names come from database ids, never from client input."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from fastapi import UploadFile

from .errors import ApiError, not_found

EXTENSIONS = [
    *(".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".aif", ".aiff"),
    *(".webm", ".mp4", ".mov", ".m4v", ".mkv"),
]
# Browser recordings may arrive without a file extension.
CONTENT_TYPES = {
    "audio/webm": ".webm",
    "video/webm": ".webm",
    "audio/mp4": ".m4a",
    "video/mp4": ".mp4",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/mpeg": ".mp3",
}
# ffmpeg picks the format from the content. Without this list, a playlist disguised as a video
# could make it open other local files.
FORMATS = "wav,w64,mp3,aac,flac,ogg,aiff,mov,mp4,m4a,matroska,webm"


class Storage:
    def __init__(self, root: Path):
        self.root = root

    def profile(self, profile_id: str) -> Path:
        return self.root / "profiles" / profile_id

    def voice(self, profile_id: str) -> Path:
        return self.profile(profile_id) / "voice"

    def project(self, project_id: str) -> Path:
        return self.root / "projects" / project_id

    def job(self, project_id: str) -> Path:
        """The pipeline's working directory."""
        return self.project(project_id) / "job"

    def source_audio(self, project_id: str) -> Path:
        return self.project(project_id) / "source.mp3"

    def output(self, project_id: str, lang: str) -> Path:
        return self.project(project_id) / "output" / lang

    def publish(self, project_id: str, lang: str, files: dict[str, str], version: str) -> dict:
        """Move rendered files out of the working directory.

        A new folder per render keeps the previous files playable until the new ones are complete.
        """
        folder = self.output(project_id, lang) / version
        folder.mkdir(parents=True)
        for kind, name in files.items():
            shutil.move(self.job(project_id) / name, folder / f"dub.{kind}")
        return {kind: f"dub.{kind}" for kind in files}

    def drop_old_outputs(self, project_id: str, lang: str, keep: set[str | None]) -> None:
        for folder in self.output(project_id, lang).iterdir():
            if folder.name not in keep:
                remove(folder)


def remove(folder: Path) -> None:
    shutil.rmtree(folder, ignore_errors=True)


def inside(folder: Path, name: str, what: str) -> Path:
    """Resolve a stored relative path and refuse anything outside the folder."""
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()) or not path.is_file():
        raise not_found(what)
    return path


def extension(upload: UploadFile) -> str:
    suffix = Path(upload.filename or "").suffix.lower()
    if not suffix:
        kind = (upload.content_type or "").split(";")[0].strip().lower()
        suffix = CONTENT_TYPES.get(kind, "")
    if suffix not in EXTENSIONS:
        raise ApiError(
            415, "unsupported_type", f"Use one of these file types: {', '.join(EXTENSIONS)}."
        )
    return suffix


def save(upload: UploadFile, folder: Path, stem: str, max_seconds: float) -> Path:
    """Store an upload under a name chosen here, and check that it holds audio."""
    path = folder / f"{stem}{extension(upload)}"
    folder.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as out:
        shutil.copyfileobj(upload.file, out, 1024 * 1024)
    if path.stat().st_size == 0:
        raise ApiError(422, "empty_file", "The file is empty.")
    _check_media(path, max_seconds)
    return path


def _check_media(path: Path, max_seconds: float) -> None:
    done = subprocess.run(
        ["ffprobe", "-v", "error", "-format_whitelist", FORMATS, "-select_streams", "a:0"]
        + ["-show_entries", "stream=codec_type:format=duration", "-of", "json", str(path)],
        capture_output=True,
        text=True,
    )
    info = json.loads(done.stdout or "{}") if done.returncode == 0 else {}
    if not info.get("streams"):
        raise ApiError(422, "bad_audio", "The file has no readable audio track.")
    try:
        seconds = float(info["format"]["duration"])
    except (KeyError, ValueError):
        return  # Browser recordings often have no duration; the pipeline checks it later.
    if seconds > max_seconds:
        raise ApiError(422, "too_long", f"The file is longer than {max_seconds / 60:.0f} minutes.")


def display_name(name: str | None, default: str) -> str:
    """Clean a name for lists and download file names. It is never used to build a path."""
    name = re.sub(r'[\x00-\x1f\x7f\\/:*?"<>|]+', " ", name or "")
    return " ".join(name.split()).strip(". ")[:200] or default


def title_from(filename: str | None) -> str:
    base = re.split(r"[\\/]", filename or "")[-1]
    return display_name(Path(base).stem, "Untitled")
