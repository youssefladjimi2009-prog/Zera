import numpy as np

from core.audio import (
    EnergyVAD,
    VoiceCapture,
    VoiceInputSettings,
    load_voice_input_settings,
)


def _pcm(value: int, samples: int = 512) -> bytes:
    return np.full(samples, value, dtype="<i2").tobytes()


def test_voice_input_settings_are_bounded_and_safe():
    settings = VoiceInputSettings.from_mapping(
        {
            "silence_ms": 9000,
            "max_recording_seconds": 300,
            "model_size": "unknown",
            "language": "not a language",
        }
    )

    assert settings.silence_ms == 5000
    assert settings.max_recording_seconds == 120
    assert settings.model_size == "small"
    assert settings.language == "auto"


def test_microphone_capture_stays_off_until_explicit_start():
    capture = VoiceCapture()

    assert not capture.active


def test_energy_vad_starts_on_voice_and_finishes_after_configured_silence():
    vad = EnergyVAD(silence_ms=1500, max_seconds=10)

    updates = [vad.feed(_pcm(2500)) for _ in range(3)]
    assert vad.has_speech
    assert any(update.speech_started for update in updates)

    updates = [vad.feed(_pcm(0)) for _ in range(48)]

    assert updates[-1].complete
    assert vad.complete
    assert len(vad.audio_bytes) > 0


def test_energy_vad_bounds_utterance_duration_even_without_silence():
    vad = EnergyVAD(silence_ms=1500, max_seconds=1)
    updates = []
    for _ in range(32):
        updates.append(vad.feed(_pcm(2200)))
        if updates[-1].complete:
            break

    assert vad.complete
    assert vad.has_speech


def test_voice_settings_reuse_hotkey_silence_setting(tmp_path):
    config = tmp_path / "config.yaml"
    config.write_text(
        "hotkeys:\n  silence_ms: 1100\nvoice_input:\n  model_size: base\n",
        encoding="utf-8",
    )

    settings = load_voice_input_settings(config)

    assert settings.silence_ms == 1100
    assert settings.model_size == "base"
