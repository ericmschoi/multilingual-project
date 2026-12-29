"""Speaker embedding and naturalness prediction."""

from __future__ import annotations

import gc

import numpy as np
from dub_eval.signal import resample


class Judge:
    """ECAPA-TDNN speaker embeddings (Apache-2.0) and UTMOS22 strong (MIT) scores."""

    def __init__(
        self,
        speaker_model: str = "speechbrain/spkrec-ecapa-voxceleb",
        mos_repo: str = "tarepan/SpeechMOS:v1.2.0",
        mos_model: str = "utmos22_strong",
    ):
        self.speaker_model, self.mos_repo, self.mos_model = speaker_model, mos_repo, mos_model
        self._speaker = self._mos = None

    def embed(self, audio: np.ndarray, sr: int) -> np.ndarray:
        import torch

        if self._speaker is None:
            from speechbrain.inference.speaker import EncoderClassifier

            self._speaker = EncoderClassifier.from_hparams(source=self.speaker_model)
        x = resample(audio, sr, 16000)
        if len(x) < 8000:
            x = np.pad(x, (0, 8000 - len(x)))
        with torch.no_grad():
            e = self._speaker.encode_batch(torch.from_numpy(x)[None]).squeeze().cpu().numpy()
        return e / (np.linalg.norm(e) + 1e-9)

    def mos(self, audio: np.ndarray, sr: int) -> float:
        import torch

        if self._mos is None:
            self._mos = torch.hub.load(self.mos_repo, self.mos_model, trust_repo=True).eval()
        x = resample(audio, sr, 16000)
        with torch.no_grad():
            return float(self._mos(torch.from_numpy(x)[None], 16000).item())

    def unload(self) -> None:
        self._speaker = self._mos = None
        gc.collect()
