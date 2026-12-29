"""Transcription, source separation and voice activity detection."""

from __future__ import annotations

import gc

import numpy as np
from dub_eval.signal import resample

from ..types import Word


class WhisperMLX:
    def __init__(self, model: str = "mlx-community/whisper-large-v3-turbo"):
        self.model_id = model

    def transcribe(self, audio: np.ndarray, sr: int, lang: str) -> list[Word]:
        import mlx_whisper

        x = resample(audio, sr, 16000)
        if len(x) < 1600 or np.max(np.abs(x)) < 1e-4:
            return []
        result = mlx_whisper.transcribe(
            x,
            path_or_hf_repo=self.model_id,
            language=lang,
            word_timestamps=True,
            condition_on_previous_text=False,
            # Whisper drops fillers unless the prompt shows them.
            initial_prompt="음, 어, 그러니까, 아 네." if lang == "ko" else None,
        )
        return [
            Word(text=w["word"], start=float(w["start"]), end=float(w["end"]))
            for s in result["segments"]
            if s.get("no_speech_prob", 0) < 0.8
            for w in s.get("words", [])
        ]

    def unload(self) -> None:
        import mlx.core as mx
        from mlx_whisper.transcribe import ModelHolder

        ModelHolder.model = None
        ModelHolder.model_path = None
        gc.collect()
        mx.clear_cache()


class Demucs:
    def __init__(self, model: str = "htdemucs", device: str = "mps"):
        self.model_id, self.device = model, device
        self._model = None

    def separate(self, audio: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
        import torch
        from demucs.apply import apply_model
        from demucs.pretrained import get_model

        if self._model is None:
            self._model = get_model(self.model_id).eval()
        model = self._model
        x = np.atleast_2d(audio).astype(np.float32)
        stereo = np.repeat(x, 2, axis=0) if x.shape[0] == 1 else x[:2]
        at_model = np.stack([resample(c, sr, model.samplerate) for c in stereo])
        mean, std = float(at_model.mean()), float(at_model.std()) + 1e-8
        with torch.no_grad():
            out = apply_model(
                model,
                torch.from_numpy((at_model - mean) / std)[None],
                device=self.device,
                split=True,
            )[0]
        vocals = out[model.sources.index("vocals")].cpu().numpy() * std + mean
        n = x.shape[1]

        def back(channel: np.ndarray) -> np.ndarray:
            y = resample(channel, model.samplerate, sr)
            return np.pad(y, (0, max(0, n - len(y))))[:n]

        voice = np.stack([back(c) for c in vocals])
        background = stereo - voice
        return voice.mean(axis=0), background[: x.shape[0]] if x.shape[0] <= 2 else background

    def unload(self) -> None:
        self._model = None
        gc.collect()
        _empty_mps()


class SileroVAD:
    """The weights ship with the package (MIT)."""

    def __init__(self) -> None:
        self._model = None

    def spans(self, audio: np.ndarray, sr: int) -> list[tuple[float, float]]:
        import torch
        from silero_vad import get_speech_timestamps, load_silero_vad

        self._model = self._model or load_silero_vad()
        x = torch.from_numpy(resample(audio, sr, 16000))
        found = get_speech_timestamps(
            x, self._model, sampling_rate=16000, min_silence_duration_ms=200
        )
        return [(s["start"] / 16000, s["end"] / 16000) for s in found]

    def unload(self) -> None:
        self._model = None


def _empty_mps() -> None:
    import torch

    if torch.backends.mps.is_available():
        torch.mps.empty_cache()
