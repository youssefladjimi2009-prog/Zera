"""Lazy, local speech-to-text using faster-whisper."""

from __future__ import annotations

import threading

_MODELS = {}
_MODEL_LOCK = threading.Lock()


def transcribe_audio(
    audio: bytes,
    *,
    model_size: str = "small",
    language: str | None = None,
) -> str:
    """Transcribe mono 16 kHz int16 PCM without saving or uploading it.

    The model is loaded only after the user has ended a recording. Its weights
    are cached in memory for later turns; faster-whisper downloads the selected
    model on its first use when it is not already present on the computer.
    """
    import numpy as np

    pcm = np.frombuffer(audio, dtype="<i2")
    if pcm.size == 0:
        return ""
    model = _get_model(model_size)
    samples = pcm.astype(np.float32) / 32768.0
    segments, _info = model.transcribe(
        samples,
        language=language,
        beam_size=1,
        # EnergyVAD already ended the utterance locally; avoid a second VAD
        # model and its separate model-file lookup on first run.
        vad_filter=False,
        condition_on_previous_text=False,
    )
    return " ".join(
        segment.text.strip() for segment in segments if segment.text.strip()
    )


def _get_model(model_size: str):
    size = str(model_size or "small").strip().lower()
    if size not in {"tiny", "base", "small", "medium", "large-v3"}:
        size = "small"
    with _MODEL_LOCK:
        model = _MODELS.get(size)
        if model is None:
            from faster_whisper import WhisperModel

            model = WhisperModel(size, device="cpu", compute_type="int8")
            _MODELS[size] = model
    return model
