"""On-demand microphone capture with local, energy-based speech detection.

Audio is kept in memory for one utterance and handed to local transcription.
This module never writes recordings or opens a microphone during construction.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True, slots=True)
class VoiceInputSettings:
    """Small, validated set of options for one voice turn."""

    silence_ms: int = 1500
    max_recording_seconds: int = 30
    model_size: str = "small"
    language: str = "auto"

    @classmethod
    def from_mapping(cls, value: object) -> "VoiceInputSettings":
        values = value if isinstance(value, dict) else {}

        def bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
            raw = values.get(name, default)
            if isinstance(raw, bool):
                return default
            try:
                return max(minimum, min(maximum, int(raw)))
            except (TypeError, ValueError, OverflowError):
                return default

        model_size = str(values.get("model_size", "small")).strip().lower()
        if model_size not in {"tiny", "base", "small", "medium", "large-v3"}:
            model_size = "small"
        language = str(values.get("language", "auto")).strip().lower() or "auto"
        if language != "auto" and not (len(language) in (2, 3) and language.isalpha()):
            language = "auto"
        return cls(
            silence_ms=bounded_int("silence_ms", 1500, 300, 5000),
            max_recording_seconds=bounded_int("max_recording_seconds", 30, 5, 120),
            model_size=model_size,
            language=language,
        )


def load_voice_input_settings(path: str | Path) -> VoiceInputSettings:
    """Read the ``voice_input`` mapping, returning safe defaults on errors."""
    try:
        import yaml

        document = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return VoiceInputSettings()
    if not isinstance(document, dict):
        return VoiceInputSettings()
    voice = document.get("voice_input")
    if not isinstance(voice, dict):
        voice = {}
    else:
        voice = dict(voice)
    hotkeys = document.get("hotkeys")
    if "silence_ms" not in voice and isinstance(hotkeys, dict):
        voice["silence_ms"] = hotkeys.get("silence_ms", 1500)
    return VoiceInputSettings.from_mapping(voice)


@dataclass(frozen=True, slots=True)
class VADUpdate:
    """Result of feeding one PCM block into :class:`EnergyVAD`."""

    level: float
    speech_started: bool = False
    complete: bool = False


class EnergyVAD:
    """Bounded in-memory voice activity detector for mono signed 16-bit PCM.

    A short pre-roll preserves the beginning of a word. Once speech starts,
    audio is buffered until the configured silence gap or maximum duration.
    """

    SAMPLE_RATE = 16_000

    def __init__(
        self,
        *,
        sample_rate: int = SAMPLE_RATE,
        silence_ms: int = 1500,
        max_seconds: int = 30,
        preroll_ms: int = 240,
        minimum_speech_ms: int = 64,
    ) -> None:
        self.sample_rate = max(8_000, int(sample_rate))
        self.silence_ms = max(300, int(silence_ms))
        self.max_seconds = max(1, int(max_seconds))
        self.minimum_speech_ms = max(1, int(minimum_speech_ms))
        self._preroll = deque(maxlen=max(1, math.ceil(preroll_ms / 32)))
        self._frames: list[bytes] = []
        self._buffered_bytes = 0
        self._noise_rms = 90.0
        self._elapsed_ms = 0.0
        self._speech_run_ms = 0.0
        self._last_voice_ms: float | None = None
        self.speech_started = False
        self.complete = False

    @property
    def audio_bytes(self) -> bytes:
        """Buffered utterance; it exists only in process memory."""
        return b"".join(self._frames)

    @property
    def has_speech(self) -> bool:
        return self.speech_started and self._buffered_bytes > 0

    def feed(self, block: bytes) -> VADUpdate:
        """Consume a PCM block and report level, voice onset, or end of speech."""
        if self.complete or not block:
            return VADUpdate(0.0, complete=self.complete)

        import numpy as np

        samples = np.frombuffer(block, dtype="<i2")
        if not samples.size:
            return VADUpdate(0.0)
        rms = float(np.sqrt(np.mean(samples.astype(np.float32) ** 2)))
        duration_ms = samples.size * 1000.0 / self.sample_rate
        self._elapsed_ms += duration_ms
        threshold = max(155.0, self._noise_rms * 2.15)
        voice = rms >= threshold
        level = max(0.0, min(1.0, (rms - 70.0) / 3600.0))
        newly_started = False

        if not self.speech_started:
            self._preroll.append(block)
            if voice:
                self._speech_run_ms += duration_ms
            else:
                self._speech_run_ms = 0.0
                self._noise_rms = self._noise_rms * 0.94 + rms * 0.06
            if self._speech_run_ms >= self.minimum_speech_ms:
                self.speech_started = True
                newly_started = True
                self._last_voice_ms = self._elapsed_ms
                self._append(self._preroll)
                self._preroll.clear()
        else:
            self._append((block,))
            if voice:
                self._last_voice_ms = self._elapsed_ms
            if (
                self._last_voice_ms is not None
                and self._elapsed_ms - self._last_voice_ms >= self.silence_ms
            ):
                self.complete = True

        if self._elapsed_ms >= self.max_seconds * 1000:
            self.complete = True
        return VADUpdate(level, speech_started=newly_started, complete=self.complete)

    def _append(self, blocks) -> None:
        for block in blocks:
            if (
                self._buffered_bytes + len(block)
                > self.max_seconds * self.sample_rate * 2
            ):
                self.complete = True
                return
            self._frames.append(block)
            self._buffered_bytes += len(block)


class VoiceCapture:
    """Capture one explicitly activated utterance and transcribe it locally."""

    def __init__(
        self,
        settings: VoiceInputSettings | None = None,
        *,
        on_state: Callable[[str, str], object] | None = None,
        on_level: Callable[[float], object] | None = None,
        on_transcript: Callable[[str], object] | None = None,
        on_error: Callable[[str], object] | None = None,
    ) -> None:
        self.settings = settings or VoiceInputSettings()
        self._on_state = on_state or (lambda *_: None)
        self._on_level = on_level or (lambda *_: None)
        self._on_transcript = on_transcript or (lambda *_: None)
        self._on_error = on_error or (lambda *_: None)
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._cancel_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._active = False

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active

    def start(self) -> bool:
        """Open the microphone on a worker thread, only after explicit start."""
        with self._lock:
            if self._active:
                return False
            self._active = True
            self._stop_event = threading.Event()
            self._cancel_event = threading.Event()
            self._thread = threading.Thread(
                target=self._capture,
                name="zera-local-voice-input",
                daemon=True,
            )
        self._thread.start()
        return True

    def finish(self) -> None:
        """Stop capture and transcribe the buffered utterance."""
        self._stop_event.set()

    def cancel(self) -> None:
        """Stop capture and discard buffered audio without transcription."""
        self._cancel_event.set()
        self._stop_event.set()

    def shutdown(self) -> None:
        """Close an active input stream without waiting on model loading."""
        self.cancel()

    def _capture(self) -> None:
        try:
            self._capture_utterance()
        finally:
            with self._lock:
                self._active = False
            self._safe_call(self._on_level, 0.0)

    def _capture_utterance(self) -> None:
        import numpy as np

        vad = EnergyVAD(
            silence_ms=self.settings.silence_ms,
            max_seconds=self.settings.max_recording_seconds,
        )
        capture_error: list[str] = []

        def callback(indata, _frames, _time_info, status) -> None:
            try:
                if self._stop_event.is_set() or self._cancel_event.is_set():
                    return
                samples = np.asarray(indata[:, 0], dtype=np.int16)
                pcm = samples.astype("<i2", copy=False).tobytes()
                update = vad.feed(pcm)
                self._safe_call(self._on_level, update.level)
                if update.complete:
                    self._stop_event.set()
            except Exception as exc:  # PortAudio callbacks must never throw.
                capture_error.append(f"Microphone processing failed: {exc}")
                self._stop_event.set()

        stream = None
        try:
            import sounddevice as sd

            stream, _stream_callback = self._open_input(sd, callback)
            with stream:
                if not self._stop_event.is_set():
                    self._safe_call(self._on_state, "listening", "")
                while not self._stop_event.wait(0.04):
                    pass
        except Exception as exc:
            if not self._cancel_event.is_set():
                if capture_error:
                    message = capture_error[0]
                else:
                    message = (
                        "Could not open the microphone. Check your operating "
                        "system's microphone privacy settings and selected input device. "
                        f"({type(exc).__name__}: {exc})"
                    )
                self._safe_call(self._on_error, message[:500])
            return
        finally:
            self._safe_call(self._on_level, 0.0)
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass

        if self._cancel_event.is_set():
            return
        if capture_error:
            self._safe_call(self._on_error, capture_error[0][:500])
            return
        if not vad.has_speech:
            self._safe_call(
                self._on_error,
                "No speech detected. Double-tap Ctrl and speak, or press Stop after speaking.",
            )
            return

        self._safe_call(
            self._on_state,
            "thinking",
            "TRANSCRIBING LOCALLY · AUDIO STAYS ON THIS PC",
        )
        try:
            from core.stt import transcribe_audio

            text = transcribe_audio(
                vad.audio_bytes,
                model_size=self.settings.model_size,
                language=(
                    None if self.settings.language == "auto" else self.settings.language
                ),
            ).strip()
        except Exception as exc:
            detail = str(exc).strip()
            if "download" in detail.casefold() or "huggingface" in detail.casefold():
                message = (
                    "The local speech model could not be downloaded. Check your "
                    "internet connection, then try again."
                )
            elif (
                "faster_whisper" in detail.casefold()
                or "ctranslate2" in detail.casefold()
            ):
                message = "Local speech recognition is unavailable. Install the voice dependencies."
            else:
                message = f"Local transcription failed: {type(exc).__name__}: {detail}"
            if not self._cancel_event.is_set():
                self._safe_call(self._on_error, message[:500])
            return

        if self._cancel_event.is_set():
            return
        if not text:
            self._safe_call(
                self._on_error, "I could not understand that. Please try again."
            )
            return
        self._safe_call(self._on_transcript, text[:1200])

    @staticmethod
    def _open_input(sd, callback):
        """Try the selected device at 16 kHz, then its native rate/default."""
        selected = None
        try:
            from memory.config_manager import get_input_device
            from core.audio_devices import resolve

            selected = resolve(get_input_device(), "input")
        except Exception:
            selected = None

        candidates = []
        if selected is not None:
            candidates.append(selected)
        candidates.append(None)
        errors = []
        seen = set()
        for device in candidates:
            marker = repr(device)
            if marker in seen:
                continue
            seen.add(marker)
            rates = [16_000]
            try:
                info = sd.query_devices(device, "input")
                native_rate = int(round(float(info.get("default_samplerate", 0))))
                if native_rate > 0 and native_rate not in rates:
                    rates.append(native_rate)
            except Exception:
                pass
            for rate in rates:
                try:
                    wrapped_callback = _resampling_callback(callback, rate)
                    stream = sd.InputStream(
                        samplerate=rate,
                        channels=1,
                        dtype="int16",
                        blocksize=max(1, rate // 32),
                        device=device,
                        callback=wrapped_callback,
                    )
                    return stream, wrapped_callback
                except Exception as exc:
                    errors.append(exc)
        if errors:
            raise errors[-1]
        raise RuntimeError("No microphone input device is available")

    @staticmethod
    def _safe_call(callback, *args) -> None:
        try:
            callback(*args)
        except Exception:
            pass


def _resampling_callback(callback: Callable, source_rate: int) -> Callable:
    """Convert a device block to the 16 kHz mono format expected by the VAD."""
    if source_rate == EnergyVAD.SAMPLE_RATE:
        return callback

    def resampled(indata, frames, time_info, status) -> None:
        import numpy as np

        mono = np.asarray(indata[:, 0], dtype=np.float32)
        target_count = max(1, round(mono.size * EnergyVAD.SAMPLE_RATE / source_rate))
        positions = np.linspace(0, max(0, mono.size - 1), target_count)
        converted = np.interp(positions, np.arange(mono.size), mono)
        callback(
            converted.astype(np.int16).reshape(-1, 1), target_count, time_info, status
        )

    return resampled
