"""The dubbing pipeline: profile, analysis, translation, synthesis, finishing and mix."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from dub_eval import metrics
from dub_eval import signal as sig
from dub_eval.types import SegmentMetrics

from . import audio as au
from .analysis import analyze_voice, find_nonverbal, reference_is_usable, split_sentences
from .audio import RATE
from .config import Config, load_config
from .engines import base
from .service import OnProgress, ignore_progress
from .types import (
    Accent,
    Analysis,
    Candidate,
    DubbedSegment,
    DubError,
    Lang,
    LanguageResult,
    Progress,
    Segment,
    Translation,
    VoiceProfile,
)


@dataclass
class _Attempt:
    """One synthesized clip before scoring."""

    segment: Segment
    seed: int
    audio: np.ndarray
    overflow: float
    converted: bool


class Pipeline:
    """Implements dub.service.PipelineService."""

    def __init__(self, config: Config | None = None):
        self.config = config or load_config()
        self.settings = self.config.settings
        self._engines: dict[str, base.Engine] = {}
        self._active: str | None = None

    # --- engines -----------------------------------------------------------------

    def _engine(self, name: str):
        """Return an engine, keeping only one large model in memory at a time."""
        heavy = {"asr", "separation", "translation", "tts"}
        if name not in self._engines:
            self._engines[name] = getattr(self.config, name).build()
        if name in heavy and self._active != name:
            if self._active:
                self._engines[self._active].unload()
            self._active = name
        return self._engines[name]

    def close(self) -> None:
        for engine in self._engines.values():
            engine.unload()
        self._active = None

    # --- profile -----------------------------------------------------------------

    def build_profile(
        self, recordings: list[Path], profile_dir: Path, on_progress: OnProgress = ignore_progress
    ) -> VoiceProfile:
        on_progress(Progress(stage="profile", fraction=0.05, message="Reading recordings"))
        if not recordings:
            raise DubError("bad_audio", "Add at least one recording.")
        parts, seconds = [], 0.0
        for path in recordings:
            media = self._load(path)
            seconds += media.shape[1] / RATE
            if seconds > self.settings.max_input_seconds:
                minutes = self.settings.max_input_seconds / 60
                raise DubError(
                    "too_long", f"The recordings are longer than {minutes:.0f} minutes in total."
                )
            parts += [media.mean(axis=0), np.zeros(RATE // 2, np.float32)]
        mixed = np.concatenate(parts)
        voice, background = self._engine("separation").separate(mixed[None], RATE)
        spans = self._engine("vad").spans(voice, RATE)
        spoken = sum(b - a for a, b in spans)
        if spoken < 0.5:
            raise DubError("no_speech", "No speech was found in the recording.")
        if spoken < self.settings.min_profile_seconds:
            raise DubError(
                "too_short",
                f"Only {spoken:.0f} seconds of speech were found. "
                f"Record at least {self.settings.min_profile_seconds:.0f} seconds.",
            )
        on_progress(Progress(stage="profile", fraction=0.4, message="Transcribing"))
        words = self._engine("asr").transcribe(voice, RATE, "ko")
        analysis = analyze_voice(voice, background[0], words, spans, None)
        if not analysis.segments:
            raise DubError("no_speech", "No Korean speech was recognized in the recording.")
        on_progress(Progress(stage="profile", fraction=0.7, message="Measuring the voice"))
        judge = self._engine("judge")
        f0 = sig.f0_track(voice, RATE)
        voiced = f0[f0 > 0]
        if len(voiced) < 50:
            raise DubError("no_speech", "No voiced speech was found in the recording.")
        speech = np.concatenate([au.cut(voice, a, b) for a, b in spans])
        best = self._best_reference(voice, background[0], analysis.segments, judge)
        profile_dir.mkdir(parents=True, exist_ok=True)
        au.write_wav(profile_dir / "reference.wav", au.fade(au.cut(voice, best.start, best.end)))
        breaths = [n for n in find_nonverbal(voice, analysis.segments, spans) if n.kind == "breath"]
        names = []
        for i, b in enumerate(breaths[:8]):
            names.append(f"breath_{i}.wav")
            au.write_wav(profile_dir / names[-1], au.fade(au.cut(voice, b.start, b.end)))
        rates = [s.prosody.syllables_per_second for s in analysis.segments]
        spectrum = sig.ltas(speech, RATE)
        lo, hi = np.percentile(voiced, [5, 95])
        profile = VoiceProfile(
            embedding=[float(v) for v in judge.embed(speech[: 60 * RATE], RATE)],
            f0_median_hz=float(np.median(voiced)),
            f0_p5_hz=float(lo),
            f0_p95_hz=float(hi),
            lufs=sig.lufs(speech, RATE) or -30.0,
            syllables_per_second=float(np.median(rates)),
            ltas_db=[] if spectrum is None else [float(v) for v in spectrum],
            reference_file="reference.wav",
            reference_text=best.text,
            breath_files=names,
            speech_seconds=round(spoken, 1),
        )
        write_text(profile_dir / "profile.json", profile.model_dump_json(indent=1))
        on_progress(Progress(stage="profile", fraction=1.0, message="Voice profile ready"))
        return profile

    def _best_reference(
        self, voice: np.ndarray, background: np.ndarray, segments: list[Segment], judge
    ) -> Segment:
        usable = [s for s in segments if reference_is_usable(voice, background, s)] or segments
        ranked = sorted(usable, key=lambda s: abs(s.duration - 8))[:6]
        return max(ranked, key=lambda s: judge.mos(au.cut(voice, s.start, s.end), RATE))

    @staticmethod
    def load_profile(profile_dir: Path) -> VoiceProfile:
        path = profile_dir / "profile.json"
        if not path.exists():
            raise DubError("no_profile", "Create a voice profile first.")
        return VoiceProfile.model_validate_json(path.read_text("utf-8"))

    def _load(self, path: Path) -> np.ndarray:
        """Decode a file, but never more than the limit: some containers hide their duration."""
        limit = self.settings.max_input_seconds
        media = au.load_media(path, limit + 1)
        if media.shape[1] / RATE > limit:
            raise DubError("too_long", f"The file is longer than {limit / 60:.0f} minutes.")
        return media

    def verify_consent(self, recording: Path, statement: str, profile_dir: Path) -> float:
        """Check that the recording says the statement in the profile's voice.

        Returns the text match from 0 to 1. Raises DubError consent_mismatch or voice_mismatch.
        """
        clip = self._load(recording).mean(axis=0)
        words = self._engine("asr").transcribe(clip, RATE, "ko")
        errors = metrics.error_rate(statement, "".join(w.text for w in words), "ko")
        match = max(0.0, 1.0 - (1.0 if errors is None else errors))
        if match < 0.6:
            raise DubError(
                "consent_mismatch", "The recording does not match the consent statement."
            )
        profile = self.load_profile(profile_dir)
        score = float(self._engine("judge").embed(clip, RATE) @ np.array(profile.embedding))
        if score < self.settings.voice_match_threshold:
            raise DubError("voice_mismatch", "The consent recording is from a different voice.")
        return match

    # --- analysis ----------------------------------------------------------------

    def analyze(
        self,
        media: Path,
        job_dir: Path,
        profile_dir: Path,
        on_progress: OnProgress = ignore_progress,
    ) -> Analysis:
        profile = self.load_profile(profile_dir)
        on_progress(Progress(stage="separate", fraction=0.05, message="Separating voice"))
        source = self._load(media)
        voice, background = self._engine("separation").separate(source, RATE)
        spans = self._engine("vad").spans(voice, RATE)
        if sum(b - a for a, b in spans) < 0.3:
            raise DubError("no_speech", "No speech was found in the file.")
        on_progress(Progress(stage="verify", fraction=0.35, message="Checking the voice"))
        self._verify_voice(voice, spans, profile)
        on_progress(Progress(stage="transcribe", fraction=0.45, message="Transcribing"))
        words = self._engine("asr").transcribe(voice, RATE, "ko")
        on_progress(Progress(stage="prosody", fraction=0.8, message="Mapping prosody"))
        analysis = analyze_voice(voice, background[0], words, spans, profile)
        if not analysis.segments:
            raise DubError("no_speech", "No Korean speech was recognized in the file.")
        self._protect_other_voices(voice, analysis, profile)
        job_dir.mkdir(parents=True, exist_ok=True)
        au.write_wav(job_dir / "voice.wav", voice)
        au.write_wav(job_dir / "background.wav", background)
        for s in analysis.segments:
            au.write_wav(self._reference(job_dir, s.id), au.fade(au.cut(voice, s.start, s.end)))
        write_text(job_dir / "source.json", json.dumps({"media": str(media.resolve())}))
        # Last, because its presence means that the other files are complete.
        write_text(job_dir / "analysis.json", analysis.model_dump_json(indent=1))
        on_progress(Progress(stage="prosody", fraction=1.0, message="Analysis ready"))
        return analysis

    def _verify_voice(
        self, voice: np.ndarray, spans: list[tuple[float, float]], profile: VoiceProfile
    ) -> None:
        """Block the job when the speaker, or a large part of the speech, is someone else.

        Long files are sampled from start to end, so a second speaker cannot hide after the start.
        """
        judge, target = self._engine("judge"), np.array(profile.embedding)
        limit = self.settings.voice_match_threshold
        speech = np.concatenate([au.cut(voice, a, b) for a, b in spans])
        if len(speech) > 60 * RATE:
            starts = np.linspace(0, len(speech) - 5 * RATE, 12).astype(int)
            speech = np.concatenate([speech[i : i + 5 * RATE] for i in starts])
        overall = float(judge.embed(speech, RATE) @ target)
        long = [s for s in spans if s[1] - s[0] >= 2.0]
        if len(long) > 60:
            long = [long[i] for i in np.linspace(0, len(long) - 1, 60).astype(int)]
        other = total = 0.0
        for a, b in long:
            total += b - a
            if float(judge.embed(au.cut(voice, a, b), RATE) @ target) < limit:
                other += b - a
        if overall < limit or (total and other / total > 0.3):
            raise DubError(
                "voice_mismatch",
                "The voice in this file does not match your voice profile. "
                "You can only dub your own voice.",
            )

    def _protect_other_voices(
        self, voice: np.ndarray, analysis: Analysis, profile: VoiceProfile
    ) -> None:
        """Never use a sentence spoken by someone else as a voice reference."""
        judge, target = self._engine("judge"), np.array(profile.embedding)
        for s in analysis.segments:
            if s.reference_ok:
                likeness = float(judge.embed(au.cut(voice, s.start, s.end), RATE) @ target)
                s.reference_ok = likeness >= self.settings.voice_match_threshold

    @staticmethod
    def _reference(job_dir: Path, segment_id: int) -> Path:
        return job_dir / "refs" / f"{segment_id}.wav"

    @staticmethod
    def _load_analysis(job_dir: Path) -> Analysis:
        return Analysis.model_validate_json((job_dir / "analysis.json").read_text("utf-8"))

    @staticmethod
    def load_result(job_dir: Path, lang: Lang) -> LanguageResult:
        return LanguageResult.model_validate_json(
            (job_dir / lang / "result.json").read_text("utf-8")
        )

    @staticmethod
    def _save(job_dir: Path, result: LanguageResult) -> None:
        folder = job_dir / result.lang
        folder.mkdir(parents=True, exist_ok=True)
        write_text(folder / "result.json", result.model_dump_json(indent=1, by_alias=True))

    # --- dubbing -----------------------------------------------------------------

    def slot(self, s: Segment) -> float:
        """Seconds a dub may take: the sentence plus part of the pause after it."""
        return s.duration + max(0.0, s.prosody.pause_after - 0.1) * self.settings.gap_use

    def dub(
        self,
        job_dir: Path,
        profile_dir: Path,
        lang: Lang,
        accent: Accent = Accent.NATIVE,
        on_progress: OnProgress = ignore_progress,
    ) -> LanguageResult:
        analysis, profile = self._load_analysis(job_dir), self.load_profile(profile_dir)
        segments = analysis.segments
        on_progress(Progress(stage="translate", fraction=0.02, message="Translating"))
        budgets = {s.id: self.slot(s) for s in segments}
        texts = self._engine("translation").translate(segments, lang, budgets)
        missing = [s.id for s in segments if s.id not in texts]
        if missing:
            raise DubError("translation_failed", f"Could not translate segment {missing[0] + 1}.")

        n = self.settings.candidates
        jobs = [(s, seed) for s in segments for seed in range(1, n + 1)]
        tries = self._synthesize(
            jobs, texts, job_dir, profile_dir, profile, lang, accent, on_progress, (0.15, 0.6)
        )
        long = [s for s in segments if min(t.overflow for t in tries if t.segment.id == s.id) > 1.0]
        if long:
            on_progress(Progress(stage="translate", fraction=0.6, message="Shortening"))
            for s in long:
                texts[s.id] = self._engine("translation").shorten(s, texts[s.id], lang)
            ids = {s.id for s in long}
            redo = [(s, seed) for s in long for seed in range(n + 1, 2 * n + 1)]
            tries = [t for t in tries if t.segment.id not in ids] + self._synthesize(
                redo, texts, job_dir, profile_dir, profile, lang, accent, on_progress, (0.62, 0.75)
            )
        on_progress(Progress(stage="score", fraction=0.76, message="Scoring candidates"))
        dubbed = [
            self._score(
                s, texts[s.id], [t for t in tries if t.segment.id == s.id], job_dir, profile, lang
            )
            for s in segments
        ]
        on_progress(Progress(stage="mix", fraction=0.94, message="Mixing"))
        self._save(job_dir, LanguageResult(lang=lang, segments=dubbed))
        result = self.render(job_dir, profile_dir, lang, {})
        on_progress(Progress(stage="mix", fraction=1.0, message="Done"))
        return result

    def resynthesize(
        self,
        job_dir: Path,
        profile_dir: Path,
        lang: Lang,
        segment_id: int,
        translation: Translation,
        accent: Accent = Accent.NATIVE,
        on_progress: OnProgress = ignore_progress,
    ) -> DubbedSegment:
        analysis, profile = self._load_analysis(job_dir), self.load_profile(profile_dir)
        result = self.load_result(job_dir, lang)
        segment = next((s for s in analysis.segments if s.id == segment_id), None)
        old = next((d for d in result.segments if d.segment_id == segment_id), None)
        if segment is None or old is None:
            raise DubError("not_found", "This segment does not exist.")
        if not translation.text.strip():
            raise DubError("empty_text", "Enter a translation first.")
        first = max((c.seed for c in old.candidates), default=0) + 1
        jobs = [(segment, seed) for seed in range(first, first + self.settings.candidates)]
        texts = {segment_id: translation}
        tries = self._synthesize(
            jobs, texts, job_dir, profile_dir, profile, lang, accent, on_progress, (0.05, 0.7)
        )
        on_progress(Progress(stage="score", fraction=0.75, message="Scoring candidates"))
        new = self._score(segment, translation, tries, job_dir, profile, lang)
        if translation.text == old.translation.text:
            new.candidates = (new.candidates + old.candidates)[:6]
        result.segments = [new if d.segment_id == segment_id else d for d in result.segments]
        self._save(job_dir, result)
        on_progress(Progress(stage="score", fraction=1.0, message="Done"))
        return new

    def _synthesize(
        self,
        jobs: list[tuple[Segment, int]],
        texts: dict[int, Translation],
        job_dir: Path,
        profile_dir: Path,
        profile: VoiceProfile,
        lang: Lang,
        accent: Accent,
        on_progress: OnProgress,
        span: tuple[float, float],
    ) -> list[_Attempt]:
        out = []
        for i, (s, seed) in enumerate(jobs):
            done = span[0] + (span[1] - span[0]) * i / len(jobs)
            message = f"Speaking {i + 1} of {len(jobs)}"
            on_progress(Progress(stage="synthesize", fraction=done, message=message))
            if s.reference_ok:
                reference, reference_text = self._reference(job_dir, s.id), s.text
            else:
                reference = profile_dir / profile.reference_file
                reference_text = profile.reference_text
            engine = self._engine("tts")
            raw = engine.synthesize(
                texts[s.id].text, lang, reference, reference_text, seed=seed, accent=accent
            )
            clip = au.trim(sig.resample(raw, engine.sample_rate, RATE))
            converted = bool(self.settings.voice_conversion and self.config.vc and len(clip))
            if converted:
                moved, rate = self._engine("vc").convert(
                    clip, RATE, profile_dir / profile.reference_file
                )
                clip = au.trim(sig.resample(moved, rate, RATE))
            source = au.read_wav(self._reference(job_dir, s.id))
            finished, overflow = self._finish(clip, source, s, profile)
            out.append(_Attempt(s, seed, finished, overflow, converted))
        return out

    def _finish(
        self, clip: np.ndarray, source: np.ndarray, s: Segment, profile: VoiceProfile
    ) -> tuple[np.ndarray, float]:
        """Fit pitch, length, spectrum and loudness. The second value is above 1 if too long."""
        if len(clip) < RATE // 10:
            return clip, 1.0
        f0 = sig.f0_track(clip, RATE)
        voiced = f0[f0 > 0]
        if len(voiced) > 10:
            target = np.clip(
                s.prosody.f0_median_hz or profile.f0_median_hz, profile.f0_p5_hz, profile.f0_p95_hz
            )
            gap = 12 * np.log2(target / np.median(voiced))
            # Differences under a semitone are normal between sentences.
            limit = self.settings.max_pitch_shift
            if abs(gap) > 1.0:
                clip = au.shift_pitch(clip, float(np.clip(gap, -limit, limit)))
        ratio = len(clip) / RATE / self.slot(s)
        if ratio > 1.0:
            clip = au.stretch(clip, min(ratio, self.settings.max_stretch))
        clip = au.match_eq(clip, source, self.settings.eq_amount)
        level = profile.lufs if s.prosody.lufs is None else s.prosody.lufs
        clip = au.match_loudness(clip, level)
        return au.fade(clip), ratio / self.settings.max_stretch

    def _score(
        self,
        s: Segment,
        translation: Translation,
        tries: list[_Attempt],
        job_dir: Path,
        profile: VoiceProfile,
        lang: Lang,
    ) -> DubbedSegment:
        source = au.read_wav(self._reference(job_dir, s.id))
        judge, asr = self._engine("judge"), self._engine("asr")
        candidates = []
        for t in tries:
            m = metrics.signal_metrics(source, RATE, t.audio, RATE)
            if len(t.audio) >= RATE // 10:
                heard = "".join(w.text for w in asr.transcribe(t.audio, RATE, lang.value))
                m.error_rate = metrics.error_rate(translation.text, heard, lang.value)
                m.mos = judge.mos(t.audio, RATE)
                m.speaker_similarity = float(
                    judge.embed(t.audio, RATE) @ np.array(profile.embedding)
                )
            name = uuid.uuid4().hex[:8]
            file = f"{lang.value}/segments/{s.id}_{name}.wav"
            au.write_wav(job_dir / file, t.audio)
            candidates.append(
                Candidate(
                    id=name,
                    file=file,
                    seed=t.seed,
                    duration=round(len(t.audio) / RATE, 3),
                    # A take that is too long runs into the next sentence, so it loses points.
                    score=round(metrics.candidate_score(m) / max(1.0, t.overflow) ** 2, 4),
                    metrics=m,
                    voice_converted=t.converted,
                )
            )
        candidates.sort(key=lambda c: c.score, reverse=True)
        return DubbedSegment(
            segment_id=s.id,
            translation=translation,
            candidates=candidates,
            selected=candidates[0].id if candidates else None,
        )

    # --- mix and export ----------------------------------------------------------

    def render(
        self, job_dir: Path, profile_dir: Path, lang: Lang, selections: dict[int, str]
    ) -> LanguageResult:
        analysis, result = self._load_analysis(job_dir), self.load_result(job_dir, lang)
        for d in result.segments:
            wanted = selections.get(d.segment_id)
            if wanted is None:
                continue
            if wanted not in {c.id for c in d.candidates}:
                raise DubError("not_found", "This candidate no longer exists.")
            d.selected = wanted
        voice = au.read_wav(job_dir / "voice.wav")
        background = au.load_media(job_dir / "background.wav")
        by_id = {d.segment_id: d for d in result.segments}
        track, placed = np.zeros(len(voice), np.float32), []
        cursor = 0.0
        for s in analysis.segments:
            chosen = by_id[s.id].chosen if s.id in by_id else None
            if chosen is None:
                continue
            clip = au.read_wav(job_dir / chosen.file)
            start = max(s.start, cursor + 0.06 if placed else 0.0)
            at = int(start * RATE)
            room = max(0, len(track) - at)
            if len(clip) > room:
                clip = clip[:room].copy()
                tail = min(len(clip), int(0.05 * RATE))
                clip[len(clip) - tail :] *= np.linspace(1, 0, tail, dtype=np.float32)
            track[at : at + len(clip)] += clip
            cursor = start + len(clip) / RATE
            placed.append((start, cursor, by_id[s.id].translation.text))
        for n in analysis.nonverbal:
            overlaps = any(a < n.end and b > n.start for a, b, _ in placed)
            if n.kind == "filler" or (n.kind == "breath" and overlaps):
                continue
            sound = au.fade(au.cut(voice, n.start - 0.02, n.end + 0.02), 0.02)
            at = max(0, int((n.start - 0.02) * RATE))
            sound = sound[: len(track) - at]
            track[at : at + len(sound)] += sound
        track += au.noise_bed(voice, len(track))
        n = min(len(track), background.shape[1])
        mix = background[:, :n] + track[None, :n]
        mix = self._master(mix)

        folder = job_dir / lang
        au.write_wav(folder / "dub.wav", mix)
        au.write_wav(folder / "voice.wav", track)
        au.run_ffmpeg("-i", folder / "dub.wav", "-b:a", "192k", folder / "dub.mp3")
        (folder / "dub.srt").write_text(srt(placed), encoding="utf-8")
        files = {k: f"{lang.value}/dub.{k}" for k in ("wav", "mp3", "srt")}
        media = Path(json.loads((job_dir / "source.json").read_text("utf-8"))["media"])
        if media.exists() and au.has_video(media):
            au.replace_audio(media, folder / "dub.wav", folder / "dub.mp4")
            files["mp4"] = f"{lang.value}/dub.mp4"
        result.files = files
        result.metrics = metrics.mean_metrics(
            [d.chosen.metrics if d.chosen else SegmentMetrics() for d in result.segments]
        )
        result.fit = metrics.fit_score(lang.value, result.metrics)
        self._save(job_dir, result)
        return result

    def _master(self, mix: np.ndarray) -> np.ndarray:
        mono = mix.mean(axis=0)
        now = sig.lufs(mono, RATE)
        if now is None:
            return mix
        gain = 10 ** (np.clip(self.settings.output_lufs - now, -24, 24) / 20)
        ceiling = 10 ** (self.settings.output_peak_db / 20)
        return np.stack([au.limit(c * gain, ceiling) for c in mix])


def write_text(path: Path, text: str) -> None:
    """Replace a file in one step, so that a crash cannot leave half of it."""
    part = path.with_name(path.name + ".part")
    part.write_text(text, encoding="utf-8")
    part.replace(path)


def srt(lines: list[tuple[float, float, str]]) -> str:
    def stamp(t: float) -> str:
        ms = round(t * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"

    return "".join(
        # A blank line would end the subtitle early.
        f"{i}\n{stamp(a)} --> {stamp(b)}\n{' '.join(text.split())}\n\n"
        for i, (a, b, text) in enumerate(lines, 1)
    )


__all__ = ["Pipeline", "split_sentences", "srt"]
