"""Timbre correction with the OpenVoice V2 tone color converter (code and weights: MIT)."""

from __future__ import annotations

import gc
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from dub_eval.signal import resample


class OpenVoiceVC:
    def __init__(self, model: str = "myshell-ai/OpenVoiceV2", tau: float = 0.3):
        self.model_id, self.tau = model, tau
        self._net = None
        self._targets: dict[str, object] = {}

    def _load(self):
        if self._net is None:
            import torch
            from huggingface_hub import hf_hub_download

            from ..vendor.openvoice import ToneColorConverter

            files = [
                hf_hub_download(self.model_id, f"converter/{name}")
                for name in ("config.json", "checkpoint.pth")
            ]
            self._data = (config := json.loads(Path(files[0]).read_text()))["data"]
            net = ToneColorConverter(
                self._data["filter_length"] // 2 + 1,
                config["model"].get("zero_g", False),
                **{k: v for k, v in config["model"].items() if k != "zero_g"},
            )
            state = torch.load(files[1], map_location="cpu", weights_only=True)["model"]
            net.load_state_dict(state)
            self._net = net.eval()
        return self._net

    def _spectrogram(self, audio: np.ndarray, sr: int):
        import torch

        n, hop = self._data["filter_length"], self._data["hop_length"]
        x = torch.from_numpy(resample(audio, sr, self._data["sampling_rate"]))[None]
        x = torch.nn.functional.pad(x[None], ((n - hop) // 2,) * 2, mode="reflect")[0]
        s = torch.stft(
            x, n, hop, self._data["win_length"], torch.hann_window(n), False, return_complex=True
        )
        return torch.sqrt(s.abs() ** 2 + 1e-6)

    def _tone(self, audio: np.ndarray, sr: int):
        return self._net.ref_enc(self._spectrogram(audio, sr).transpose(1, 2)).unsqueeze(-1)

    def convert(self, audio: np.ndarray, sr: int, target: Path) -> tuple[np.ndarray, int]:
        import torch

        self._load()
        with torch.no_grad():
            key = str(target)
            if key not in self._targets:
                clip, rate = sf.read(target, dtype="float32")
                self._targets[key] = self._tone(clip, rate)
            spec = self._spectrogram(audio, sr)
            lengths = torch.LongTensor([spec.size(-1)])
            out = self._net(spec, lengths, self._tone(audio, sr), self._targets[key], self.tau)
        return out[0, 0].numpy().astype(np.float32), self._data["sampling_rate"]

    def unload(self) -> None:
        self._net = None
        self._targets.clear()
        gc.collect()
