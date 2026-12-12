import sys
from types import SimpleNamespace

from core.hotkeys import (
    GlobalHotkeyListener,
    HotkeySettings,
    HotkeyStateMachine,
)


def feed(machine, key, pressed, at, *, pill_visible=False):
    return machine.feed(key, pressed, now=at, pill_visible=pill_visible)


def test_single_ctrl_tap_waits_for_double_tap_window():
    machine = HotkeyStateMachine()

    assert feed(machine, "ctrl", True, 0.00) == ()
    assert feed(machine, "ctrl", False, 0.05) == ()
    assert machine.advance(now=0.44) == ()
    assert machine.advance(now=0.45) == ("SINGLE_TAP_CTRL",)


def test_two_clean_ctrl_taps_emit_double_tap_once():
    machine = HotkeyStateMachine()

    feed(machine, "ctrl", True, 0.00)
    feed(machine, "ctrl", False, 0.05)
    feed(machine, "ctrl", True, 0.20)
    assert feed(machine, "ctrl", False, 0.25) == ("DOUBLE_TAP_CTRL",)
    assert machine.advance(now=1.00) == ()


def test_second_tap_at_window_boundary_is_single_not_both_events():
    machine = HotkeyStateMachine()

    feed(machine, "ctrl", True, 0.00)
    feed(machine, "ctrl", False, 0.05)
    assert feed(machine, "ctrl", True, 0.45) == ("SINGLE_TAP_CTRL",)
    assert feed(machine, "ctrl", False, 0.50) == ()


def test_ctrl_c_invalidates_tap_and_never_emits():
    machine = HotkeyStateMachine()

    feed(machine, "ctrl", True, 0.00)
    feed(machine, "other", True, 0.02)
    feed(machine, "other", False, 0.04)
    feed(machine, "ctrl", False, 0.05)
    assert machine.advance(now=1.00) == ()


def test_shift_invalidates_pending_ctrl_tap():
    machine = HotkeyStateMachine()

    feed(machine, "ctrl", True, 0.00)
    feed(machine, "ctrl", False, 0.05)
    feed(machine, "shift", True, 0.10)
    assert machine.advance(now=1.00) == ()


def test_clean_ctrl_shift_emits_after_combo_delay():
    machine = HotkeyStateMachine()

    feed(machine, "ctrl", True, 0.00)
    feed(machine, "shift", True, 0.05)
    assert machine.advance(now=0.199) == ()
    assert machine.advance(now=0.200) == ("CTRL_SHIFT",)
    feed(machine, "shift", False, 0.21)
    feed(machine, "ctrl", False, 0.22)
    assert machine.advance(now=1.00) == ()


def test_ctrl_shift_escape_cancels_combo_without_event():
    machine = HotkeyStateMachine()

    feed(machine, "ctrl", True, 0.00)
    feed(machine, "shift", True, 0.02)
    assert feed(machine, "esc", True, 0.03) == ()
    assert machine.advance(now=0.50) == ()


def test_ctrl_shift_t_cancels_combo():
    machine = HotkeyStateMachine()

    feed(machine, "ctrl", True, 0.00)
    feed(machine, "shift", True, 0.02)
    feed(machine, "other", True, 0.03)
    assert machine.advance(now=0.50) == ()


def test_alt_tab_does_not_trigger_zeras_hotkeys():
    machine = HotkeyStateMachine()

    feed(machine, "other", True, 0.00)
    feed(machine, "other", True, 0.02)
    feed(machine, "other", False, 0.03)
    feed(machine, "other", False, 0.04)
    assert machine.advance(now=1.00) == ()


def test_ctrl_held_too_long_is_not_a_tap():
    machine = HotkeyStateMachine()

    feed(machine, "ctrl", True, 0.00)
    feed(machine, "ctrl", False, 0.31)
    assert machine.advance(now=1.00) == ()


def test_escape_only_emits_when_pill_is_visible():
    machine = HotkeyStateMachine()

    assert feed(machine, "esc", True, 0.00) == ()
    feed(machine, "esc", False, 0.05)
    assert feed(machine, "esc", True, 0.10, pill_visible=True) == ("ESC",)


def test_double_tap_hold_emits_on_second_press():
    machine = HotkeyStateMachine(HotkeySettings(double_tap_hold=True))

    feed(machine, "ctrl", True, 0.00)
    feed(machine, "ctrl", False, 0.05)
    assert feed(machine, "ctrl", True, 0.20) == ("DOUBLE_TAP_CTRL",)
    assert feed(machine, "ctrl", False, 0.40) == ()


def test_settings_validate_yaml_values():
    settings = HotkeySettings.from_mapping(
        {
            "double_tap_ms": 900,
            "tap_max_hold_ms": -1,
            "silence_ms": "bad",
            "combo_delay_ms": True,
            "double_tap_hold": True,
        }
    )

    assert settings == HotkeySettings(
        double_tap_ms=900,
        tap_max_hold_ms=1,
        silence_ms=1500,
        combo_delay_ms=150,
        double_tap_hold=True,
    )


def test_listener_requests_non_suppressing_keyboard_observation(monkeypatch):
    captured = {}

    class FakeListener:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def start(self):
            captured["started"] = True

        def stop(self):
            captured["stopped"] = True

    fake_pynput = SimpleNamespace(
        keyboard=SimpleNamespace(Listener=FakeListener)
    )
    monkeypatch.setitem(sys.modules, "pynput", fake_pynput)
    listener = GlobalHotkeyListener()

    assert listener.start() is True
    listener.stop()
    assert captured["started"] is True
    assert captured["suppress"] is False
    assert captured["stopped"] is True
