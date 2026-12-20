from core.qt.QtCore import Qt
from core.qt.QtWidgets import QApplication

from gui.components.voice_pill import VoicePill

_APP = None


def _app():
    global _APP
    if _APP is None:
        _APP = QApplication.instance() or QApplication([])
    return _APP


def test_pill_is_a_non_activating_top_tool_window():
    _app()
    pill = VoicePill()
    flags = pill.windowFlags()

    assert flags & Qt.WindowType.Tool
    assert flags & Qt.WindowType.WindowStaysOnTopHint
    assert flags & Qt.WindowType.WindowDoesNotAcceptFocus
    assert pill.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    pill.hide_now()


def test_preview_is_explicitly_labelled_and_uses_only_visual_fake_level():
    app = _app()
    pill = VoicePill()

    try:
        pill.show_demo()
        app.processEvents()

        assert pill.isVisible()
        assert pill.state == "preview"
        assert pill.status_label.text() == "PREVIEW · MIC OFF"
        assert pill.orb.state == "preview"
        assert pill._demo_timer.isActive()
        pill._demo_timer.stop()
        assert pill.orb._target_level == 0.0
        pill._advance_demo()
        assert 0.0 < pill.orb._target_level <= 0.82

        pill.set_runtime_state("LISTENING")
        assert pill.state == "listening"
        assert pill.status_label.text() == "MIC ON · LISTENING"
        assert pill.stop_button.isVisible()
        assert not pill._demo_timer.isActive()
    finally:
        pill.hide_now()


def test_speaking_text_expands_and_statuses_map_to_clear_states():
    _app()
    pill = VoicePill()

    try:
        pill.set_runtime_state("SPEAKING", "A short preview response.")
        assert pill.state == "speaking"
        assert pill.message_label.isVisible()
        assert pill.message_label.text() == "A short preview response."
        assert pill._target_geometry.width() <= pill._EXPANDED_SIZE[0]

        pill.set_runtime_state("THINKING")
        assert pill.state == "thinking"
        assert not pill.message_label.isVisible()

        pill.set_runtime_state("CONFIRMATION_PENDING")
        assert pill.state == "confirmation_pending"

        pill.set_runtime_state("ATTENTION")
        assert pill.state == "attention_needed"

        pill.set_runtime_state("ERROR")
        assert pill.state == "error"
    finally:
        pill.hide_now()


def test_audio_levels_are_clamped_and_only_used_in_real_audio_states():
    _app()
    pill = VoicePill()
    try:
        pill.set_runtime_state("LISTENING")
        pill.set_audio_level(1.5)
        assert pill.orb._target_level == 1.0

        pill.set_runtime_state("IDLE")
        pill.set_audio_level(0.7)
        assert pill.orb._target_level == 0.0
        assert not pill.stop_button.isVisible()
    finally:
        pill.hide_now()


def test_completed_transcript_is_distinct_from_speaking_state():
    _app()
    pill = VoicePill()
    try:
        pill.show_transcript("Turn on the lights")

        assert pill.state == "result"
        assert pill.status_label.text() == "TRANSCRIPT READY"
        assert pill.message_label.text() == "Turn on the lights"
        assert pill.orb.state == "result"
        assert not pill.stop_button.isVisible()

        pill.show_response("The lights are on.")
        assert pill.state == "response"
        assert pill.status_label.text() == "RESPONSE READY"
        assert pill.message_label.text() == "The lights are on."
        assert pill.orb.state == "response"
    finally:
        pill.hide_now()


def test_closing_pill_requests_capture_cancel():
    _app()
    pill = VoicePill()
    events = []
    pill.cancel_requested.connect(lambda: events.append("cancel"))
    try:
        pill._cancel_and_hide()
        assert events == ["cancel"]
    finally:
        pill.hide_now()
