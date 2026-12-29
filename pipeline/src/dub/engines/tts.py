"""Speech synthesis engines on MLX."""

from __future__ import annotations

import gc
from pathlib import Path

import numpy as np

from ..types import Accent, Lang

LANGUAGE_NAMES = {Lang.EN: "English", Lang.JA: "Japanese", Lang.ZH: "Chinese", Lang.FR: "French"}


class _MLXEngine:
    sample_rate = 24000

    def __init__(self, model: str):
        self.model_id = model
        self._model = None

    @property
    def model(self):
        if self._model is None:
            from mlx_audio.tts.utils import load_model

            self._model = load_model(self.model_id)
        return self._model

    def unload(self) -> None:
        self._model = None
        gc.collect()
        import mlx.core as mx

        mx.clear_cache()

    def _collect(self, results) -> np.ndarray:
        parts = []
        for r in results:
            self.sample_rate = int(r.sample_rate)
            parts.append(np.asarray(r.audio, dtype=np.float32).reshape(-1))
        return np.concatenate(parts) if parts else np.zeros(0, np.float32)

    def _seed(self, seed: int) -> None:
        import mlx.core as mx

        mx.random.seed(seed)


class VoxCPM2(_MLXEngine):
    """Reference cloning; the Korean accent option continues from the source sentence."""

    sample_rate = 48000

    def __init__(
        self, model: str = "mlx-community/VoxCPM2-8bit", steps: int = 10, cfg: float = 2.0
    ):
        super().__init__(model)
        self.steps, self.cfg = steps, cfg

    def synthesize(
        self,
        text: str,
        lang: Lang,
        reference: Path,
        reference_text: str,
        *,
        seed: int,
        accent: Accent = Accent.NATIVE,
    ) -> np.ndarray:
        self._seed(seed)
        extra = {}
        if accent == Accent.KEEP_KOREAN and reference_text:
            extra = {"prompt_audio": str(reference), "prompt_text": reference_text}
        # A runaway generation is cut off: 6.25 tokens per second, at most about 3x a slow reading.
        limit = 60 + 4 * len(text)
        return self._collect(
            self.model.generate(
                text=text,
                ref_audio=str(reference),
                inference_timesteps=self.steps,
                cfg_value=self.cfg,
                max_tokens=limit,
                **extra,
            )
        )


class Qwen3TTS(_MLXEngine):
    """Speaker-embedding cloning; the Korean accent option uses in-context cloning."""

    def __init__(self, model: str = "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit"):
        super().__init__(model)

    def synthesize(
        self,
        text: str,
        lang: Lang,
        reference: Path,
        reference_text: str,
        *,
        seed: int,
        accent: Accent = Accent.NATIVE,
    ) -> np.ndarray:
        self._seed(seed)
        in_context = accent == Accent.KEEP_KOREAN and bool(reference_text)
        return self._collect(
            self.model.generate(
                text=text,
                ref_audio=str(reference),
                ref_text=reference_text if in_context else None,
                lang_code=LANGUAGE_NAMES[lang].lower(),
                max_tokens=150 + 10 * len(text),
            )
        )


class Confucius4(_MLXEngine):
    """Cloning without a transcript. It has no accent control."""

    sample_rate = 22050

    def __init__(self, model: str = "mlx-community/Confucius4-TTS-mlx-int8"):
        super().__init__(model)

    @property
    def model(self):
        from mlx_audio.tts.models.confucius4 import confucius4

        # The MLX port omits French; the prompt is the one in the original LANGUAGE_TOKEN_MAP.
        confucius4.LANGUAGE_TOKEN.setdefault("fr", "请用法语朗读接下来的文字")
        return super().model

    def synthesize(
        self,
        text: str,
        lang: Lang,
        reference: Path,
        reference_text: str,
        *,
        seed: int,
        accent: Accent = Accent.NATIVE,
    ) -> np.ndarray:
        return self._collect(
            self.model.generate(text=text, ref_audio=str(reference), lang=lang.value, seed=seed)
        )
