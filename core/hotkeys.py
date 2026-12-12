"""Non-blocking global hotkeys for Zera.

The pynput listener observes key events only. It never suppresses them and does
no logging, UI work, or audio work in its keyboard callback. Key state is
reduced to modifier categories before it reaches the state machine; ordinary
key values are never logged or persisted.
"""

from __future__ import annotations

import platform
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True, slots=True)
class HotkeySettings:
    """Timing values used by the global hotkey state machine."""

    double_tap_ms: int = 400
    tap_max_hold_ms: int = 300
    silence_ms: int = 1500
    combo_delay_ms: int = 150
    double_tap_hold: bool = False

    @classmethod
    def from_mapping(cls, value: object) -> "HotkeySettings":
        """Build validated settings from a YAML ``hotkeys`` mapping."""
        values = value if isinstance(value, dict) else {}

        def milliseconds(name: str, default: int) -> int:
            raw = values.get(name, default)
            if isinstance(raw, bool):
                return default
            try:
                parsed = int(raw)
            except (TypeError, ValueError, OverflowError):
                return default
            return max(1, min(parsed, 10_000))

        return cls(
            double_tap_ms=milliseconds("double_tap_ms", 400),
            tap_max_hold_ms=milliseconds("tap_max_hold_ms", 300),
            silence_ms=milliseconds("silence_ms", 1500),
            combo_delay_ms=milliseconds("combo_delay_ms", 150),
            double_tap_hold=values.get("double_tap_hold", False) is True,
        )


def load_hotkey_settings(path: str | Path) -> HotkeySettings:
    """Load hotkey timings from YAML, falling back safely to defaults."""
    try:
        import yaml

        document = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ImportError, ValueError):
        return HotkeySettings()
    except Exception:
        # Parser errors should never prevent Zera from opening its tray menu.
        return HotkeySettings()
    if not isinstance(document, dict):
        return HotkeySettings()
    return HotkeySettings.from_mapping(document.get("hotkeys"))


class HotkeyStateMachine:
    """Recognize clean Ctrl taps and Ctrl+Shift without consuming key input.

    ``key`` must be one of ``ctrl``, ``shift``, ``esc`` or ``other``. The
    listener deduplicates physical keys before feeding this machine.
    ``feed`` and ``advance`` accept a monotonic timestamp for deterministic
    tests.
    """

    _CATEGORIES = {"ctrl", "shift", "esc", "other"}

    def __init__(self, settings: HotkeySettings | None = None) -> None:
        self.settings = settings or HotkeySettings()
        self._ctrl_down = False
        self._shift_down = False
        self._other_down = 0
        self._ctrl_pressed_at: float | None = None
        self._ctrl_tap_valid = False
        self._second_tap_candidate = False
        self._double_tap_emitted_on_press = False
        self._first_tap_released_at: float | None = None
        self._combo_started_at: float | None = None
        self._combo_fired = False

    def feed(
        self,
        key: str,
        pressed: bool,
        *,
        now: float | None = None,
        pill_visible: bool = False,
    ) -> tuple[str, ...]:
        """Feed one deduplicated key transition and return resulting events."""
        now = time.monotonic() if now is None else float(now)
        category = str(key).casefold()
        if category not in self._CATEGORIES:
            category = "other"

        events = list(self.advance(now=now, pill_visible=pill_visible))
        if category == "ctrl":
            events.extend(self._ctrl_transition(bool(pressed), now))
        elif category == "shift":
            events.extend(self._shift_transition(bool(pressed), now))
        elif category == "other":
            events.extend(self._other_transition(bool(pressed)))
        else:
            events.extend(self._escape_transition(bool(pressed), pill_visible))
        return tuple(events)

    def advance(
        self, *, now: float | None = None, pill_visible: bool = False
    ) -> tuple[str, ...]:
        """Emit delayed single-tap or Ctrl+Shift events when their timers elapse."""
        now = time.monotonic() if now is None else float(now)
        events: list[str] = []

        if (
            self._combo_started_at is not None
            and self._ctrl_down
            and self._shift_down
            and self._other_down == 0
            and (now - self._combo_started_at) * 1000 >= self.settings.combo_delay_ms
        ):
            events.append("CTRL_SHIFT")
            self._combo_started_at = None
            self._combo_fired = True
            self._clear_ctrl_taps()

        if (
            self._first_tap_released_at is not None
            and not self._ctrl_down
            and not self._shift_down
            and (now - self._first_tap_released_at) * 1000
            >= self.settings.double_tap_ms
        ):
            events.append("SINGLE_TAP_CTRL")
            self._clear_ctrl_taps()

        return tuple(events)

    def _ctrl_transition(self, pressed: bool, now: float) -> list[str]:
        events: list[str] = []
        if pressed:
            if self._ctrl_down:
                return events
            self._ctrl_down = True
            self._ctrl_pressed_at = now
            self._ctrl_tap_valid = self._other_down == 0 and not self._shift_down
            self._second_tap_candidate = (
                self._first_tap_released_at is not None
                and (now - self._first_tap_released_at) * 1000
                < self.settings.double_tap_ms
            )
            self._double_tap_emitted_on_press = False
            if self._shift_down:
                self._clear_ctrl_taps()
                self._begin_combo(now)
            elif self._second_tap_candidate and self.settings.double_tap_hold:
                events.append("DOUBLE_TAP_CTRL")
                self._clear_ctrl_taps()
                self._double_tap_emitted_on_press = True
            return events

        if not self._ctrl_down:
            return events
        started_at = self._ctrl_pressed_at
        duration_ms = 0 if started_at is None else max(0.0, (now - started_at) * 1000)
        was_combo = (
            self._combo_fired or self._combo_started_at is not None or self._shift_down
        )
        self._ctrl_down = False
        self._ctrl_pressed_at = None
        if self._combo_started_at is not None:
            self._combo_started_at = None
        if self._combo_fired and not self._shift_down:
            self._combo_fired = False

        is_tap = self._ctrl_tap_valid and duration_ms < self.settings.tap_max_hold_ms
        if was_combo or not is_tap:
            if self._second_tap_candidate and self._first_tap_released_at is not None:
                if duration_ms >= self.settings.tap_max_hold_ms:
                    events.append("SINGLE_TAP_CTRL")
                    self._clear_ctrl_taps()
            elif not is_tap:
                self._clear_ctrl_taps()
            return events

        if self._double_tap_emitted_on_press:
            self._clear_ctrl_taps()
        elif self._second_tap_candidate and self._first_tap_released_at is not None:
            events.append("DOUBLE_TAP_CTRL")
            self._clear_ctrl_taps()
        else:
            self._first_tap_released_at = now
            self._ctrl_tap_valid = False
            self._second_tap_candidate = False
        self._double_tap_emitted_on_press = False
        return events

    def _shift_transition(self, pressed: bool, now: float) -> list[str]:
        if pressed:
            if self._shift_down:
                return []
            self._shift_down = True
            self._clear_ctrl_taps()
            if self._ctrl_down:
                self._begin_combo(now)
            return []

        if not self._shift_down:
            return []
        self._shift_down = False
        self._combo_started_at = None
        if self._combo_fired and not self._ctrl_down:
            self._combo_fired = False
        return []

    def _other_transition(self, pressed: bool) -> list[str]:
        if pressed:
            self._other_down += 1
            if self._ctrl_down:
                self._clear_ctrl_taps()
            if self._combo_started_at is not None:
                self._combo_started_at = None
            return []
        self._other_down = max(0, self._other_down - 1)
        return []

    def _escape_transition(self, pressed: bool, pill_visible: bool) -> list[str]:
        if not pressed:
            return []
        if self._ctrl_down:
            self._clear_ctrl_taps()
        if self._combo_started_at is not None:
            self._combo_started_at = None
        if pill_visible:
            self._clear_ctrl_taps()
            self._combo_fired = False
            return ["ESC"]
        return []

    def _begin_combo(self, now: float) -> None:
        if self._ctrl_down and self._shift_down and self._other_down == 0:
            self._combo_started_at = now
            self._combo_fired = False

    def _clear_ctrl_taps(self) -> None:
        self._first_tap_released_at = None
        self._ctrl_tap_valid = False
        self._second_tap_candidate = False
        self._double_tap_emitted_on_press = False


class GlobalHotkeyListener:
    """Observe global key events and dispatch state-machine events off-hook."""

    def __init__(
        self,
        *,
        settings: HotkeySettings | None = None,
        on_event: Callable[[str], object] | None = None,
        on_error: Callable[[str], object] | None = None,
    ) -> None:
        self._machine = HotkeyStateMachine(settings)
        self._on_event = on_event or (lambda _event: None)
        self._on_error = on_error or (lambda _message: None)
        self._queue: queue.SimpleQueue[tuple[str, bool, float, bool] | None] = (
            queue.SimpleQueue()
        )
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None
        self._listener = None
        self._physical_down: set[tuple[str, int]] = set()
        self._physical_lock = threading.Lock()
        self._pill_visible = threading.Event()

    def start(self) -> bool:
        """Start the non-suppressing pynput listener and event worker."""
        if self._worker is not None and self._worker.is_alive():
            return True
        self._stop.clear()
        self._worker = threading.Thread(
            target=self._dispatch_loop, name="zera-hotkey-events", daemon=True
        )
        self._worker.start()
        try:
            from pynput import keyboard

            self._keyboard = keyboard
            self._listener = keyboard.Listener(
                on_press=self._on_press,
                on_release=self._on_release,
                suppress=False,
                daemon=True,
            )
            self._listener.start()
            return True
        except Exception as exc:
            self.stop()
            self._send_error(
                f"Global hotkeys are unavailable on {platform.system()}: "
                f"{type(exc).__name__}: {exc}"
            )
            return False

    def stop(self) -> None:
        """Stop the native listener and its dispatcher cleanly."""
        self._stop.set()
        listener, self._listener = self._listener, None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                pass
        self._queue.put(None)
        worker, self._worker = self._worker, None
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout=1.0)
        with self._physical_lock:
            self._physical_down.clear()

    def set_pill_visible(self, visible: bool) -> None:
        """Tell the listener whether Escape should cancel a visible pill."""
        if visible:
            self._pill_visible.set()
        else:
            self._pill_visible.clear()

    def _on_press(self, key) -> None:
        self._queue_transition(key, True)

    def _on_release(self, key) -> None:
        self._queue_transition(key, False)

    def _queue_transition(self, key, pressed: bool) -> None:
        if self._stop.is_set():
            return
        category = self._category(key)
        identity = self._identity(key, category)
        with self._physical_lock:
            if pressed:
                if identity in self._physical_down:
                    return
                modifier_was_down = category in {"ctrl", "shift"} and any(
                    item[0] == category for item in self._physical_down
                )
                self._physical_down.add(identity)
                if modifier_was_down:
                    return
            else:
                if identity not in self._physical_down:
                    return
                self._physical_down.remove(identity)
                modifier_still_down = category in {"ctrl", "shift"} and any(
                    item[0] == category for item in self._physical_down
                )
                if modifier_still_down:
                    return
        self._queue.put(
            (category, pressed, time.monotonic(), self._pill_visible.is_set())
        )

    def _category(self, key) -> str:
        keyboard = getattr(self, "_keyboard", None)
        if keyboard is None:
            return "other"
        try:
            ctrl_keys = tuple(
                candidate
                for name in ("ctrl", "ctrl_l", "ctrl_r")
                if (candidate := getattr(keyboard.Key, name, None)) is not None
            )
            shift_keys = tuple(
                candidate
                for name in ("shift", "shift_l", "shift_r")
                if (candidate := getattr(keyboard.Key, name, None)) is not None
            )
            if key in ctrl_keys:
                return "ctrl"
            if key in shift_keys:
                return "shift"
            if key == getattr(keyboard.Key, "esc", None):
                return "esc"
        except (AttributeError, TypeError):
            pass
        return "other"

    @staticmethod
    def _identity(key, category: str) -> tuple[str, int]:
        if category in {"ctrl", "shift", "esc"}:
            try:
                return category, hash(key)
            except TypeError:
                return category, id(key)
        virtual_key = getattr(key, "vk", None)
        if isinstance(virtual_key, int):
            return "other", virtual_key
        try:
            return "other", hash(key)
        except TypeError:
            return "other", id(key)

    def _dispatch_loop(self) -> None:
        while not self._stop.is_set():
            try:
                transition = self._queue.get(timeout=0.025)
            except queue.Empty:
                transition = ("", False, time.monotonic(), self._pill_visible.is_set())
            if transition is None:
                break
            category, pressed, occurred_at, pill_visible = transition
            try:
                if category:
                    events = self._machine.feed(
                        category,
                        pressed,
                        now=occurred_at,
                        pill_visible=pill_visible,
                    )
                else:
                    events = ()
                events += self._machine.advance(
                    now=time.monotonic(), pill_visible=self._pill_visible.is_set()
                )
                for event in events:
                    try:
                        self._on_event(event)
                    except Exception as exc:
                        self._send_error(
                            f"Hotkey event handler failed: {type(exc).__name__}: {exc}"
                        )
            except Exception as exc:
                self._send_error(
                    f"Hotkey state machine failed: {type(exc).__name__}: {exc}"
                )

    def _send_error(self, message: str) -> None:
        try:
            self._on_error(message)
        except Exception:
            pass
