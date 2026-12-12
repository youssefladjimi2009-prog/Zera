"""Non-activating top pill and animated voice orb for Zera."""

from __future__ import annotations

import math
import time

from core import qt as _qt_binding  # noqa: F401

from PyQt6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt6.QtWidgets import (
    QApplication,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class VoiceOrb(QWidget):
    """Small animated orb whose level is supplied by real audio or preview mode."""

    _COLORS = {
        "idle": QColor("#8bdcff"),
        "preview": QColor("#55baff"),
        "listening": QColor("#83dcff"),
        "thinking": QColor("#93aaff"),
        "speaking": QColor("#b1f3ff"),
        "attention_needed": QColor("#ffc66b"),
        "confirmation_pending": QColor("#ffbf55"),
        "error": QColor("#ff6177"),
        "result": QColor("#9be8ff"),
        "response": QColor("#b1f3ff"),
    }

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(34, 34)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._state = "idle"
        self._level = 0.0
        self._target_level = 0.0
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    @property
    def state(self) -> str:
        return self._state

    @property
    def level(self) -> float:
        return self._level

    def set_state(self, state: str) -> None:
        self._state = state if state in self._COLORS else "idle"
        if self.isVisible() and not self._timer.isActive():
            self._timer.start()
        self.update()

    def set_level(self, level: float) -> None:
        try:
            value = float(level)
        except (TypeError, ValueError):
            return
        self._target_level = max(0.0, min(1.0, value))
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.105) % math.tau
        self._level += (self._target_level - self._level) * 0.34
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        center = bounds.center()
        base = self._COLORS[self._state]
        active_level = (
            self._level if self._state in {"preview", "listening", "speaking"} else 0.0
        )
        breath = 0.025 * (0.5 + 0.5 * math.sin(self._phase))
        radius = 10.5 + 3.5 * active_level + breath * 10.0

        glow = QRadialGradient(center, 16.5 + active_level * 4.0)
        glow.setColorAt(0.0, QColor(base.red(), base.green(), base.blue(), 120))
        glow.setColorAt(0.52, QColor(base.red(), base.green(), base.blue(), 38))
        glow.setColorAt(1.0, QColor(base.red(), base.green(), base.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(
            center, 17.0 + active_level * 4.0, 17.0 + active_level * 4.0
        )

        points = 44
        path = QPainterPath()
        for index in range(points):
            angle = math.tau * index / points
            ripple = (
                0.75 * math.sin(angle * 3.0 + self._phase)
                + 0.42 * math.sin(angle * 5.0 - self._phase * 1.2)
                + active_level * 1.4 * math.sin(angle * 2.0 + self._phase * 1.7)
            )
            r = radius + ripple
            point = QPointF(
                center.x() + math.cos(angle) * r, center.y() + math.sin(angle) * r
            )
            if index == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        path.closeSubpath()

        core = QRadialGradient(center, radius * 1.2)
        core.setColorAt(0.0, QColor("#f4fdff"))
        core.setColorAt(0.35, QColor(base.red(), base.green(), base.blue(), 245))
        core.setColorAt(1.0, QColor(base.red(), base.green(), base.blue(), 190))
        painter.setBrush(core)
        painter.setPen(QPen(QColor(220, 248, 255, 185), 0.8))
        painter.drawPath(path)

        if self._state == "thinking":
            ring = bounds.adjusted(3.0, 3.0, -3.0, -3.0)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(
                QPen(QColor(base.red(), base.green(), base.blue(), 220), 1.6)
            )
            start = int((-self._phase * 180.0 / math.pi) * 16)
            painter.drawArc(ring, start, 235 * 16)
        elif self._state in {"attention_needed", "confirmation_pending", "error"}:
            inset = 1.5 + 0.8 * (0.5 + 0.5 * math.sin(self._phase * 1.4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(
                QPen(QColor(base.red(), base.green(), base.blue(), 185), 1.35)
            )
            painter.drawEllipse(bounds.adjusted(inset, inset, -inset, -inset))

        painter.end()


class VoicePill(QWidget):
    """Top-centred HUD pill that never takes focus from the user's app."""

    visibility_changed = pyqtSignal(bool)
    stop_requested = pyqtSignal()
    cancel_requested = pyqtSignal()

    _COLLAPSED_SIZE = (250, 58)
    _LISTENING_SIZE = (292, 58)
    _EXPANDED_SIZE = (520, 124)
    _STATE_LABELS = {
        "idle": "ZERA READY",
        "preview": "PREVIEW · MIC OFF",
        "listening": "MIC ON · LISTENING",
        "thinking": "THINKING…",
        "speaking": "SPEAKING…",
        "attention_needed": "ATTENTION NEEDED",
        "confirmation_pending": "CONFIRM ACTION",
        "error": "ERROR",
        "result": "TRANSCRIPT READY",
        "response": "RESPONSE READY",
    }

    def __init__(self, parent=None) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setObjectName("zeraVoicePill")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWindowTitle("Zera voice status")
        self.setAccessibleName("Zera voice status")
        self._state = "idle"
        self._target_geometry = QRect()
        self._closing = False
        self._announced_visible = False
        self._animation = QPropertyAnimation(self, b"geometry", self)
        self._animation.setDuration(245)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.finished.connect(self._animation_finished)

        self.orb = VoiceOrb(self)
        self.status_label = QLabel(self._STATE_LABELS["idle"], self)
        self.status_label.setObjectName("zeraPillStatus")
        self.status_label.setAlignment(
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        )
        self.status_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.status_label.setStyleSheet(
            "color:#d7efff;font:700 9pt 'Consolas','Cascadia Mono',monospace;"
        )

        self.close_button = QPushButton("×", self)
        self.close_button.setObjectName("zeraPillClose")
        self.close_button.setAccessibleName("Close Zera pill")
        self.close_button.setToolTip("Close voice pill")
        self.close_button.setFixedSize(22, 24)
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.setStyleSheet(
            "QPushButton{color:#7190ad;background:transparent;border:0;font:16pt sans-serif;}"
            "QPushButton:hover{color:#e6f7ff;background:#19304a;border-radius:8px;}"
        )
        self.close_button.clicked.connect(self._cancel_and_hide)

        self.stop_button = QPushButton("■", self)
        self.stop_button.setObjectName("zeraPillStop")
        self.stop_button.setAccessibleName("Stop microphone and transcribe")
        self.stop_button.setToolTip("Stop microphone and transcribe")
        self.stop_button.setFixedSize(22, 24)
        self.stop_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.stop_button.setStyleSheet(
            "QPushButton{color:#ff8997;background:#24131a;border:1px solid #512330;"
            "border-radius:7px;font:9pt sans-serif;}"
            "QPushButton:hover{color:#fff;background:#8c283e;border-color:#e45b73;}"
        )
        self.stop_button.clicked.connect(self.stop_requested.emit)
        self.stop_button.hide()

        self.message_label = QLabel("", self)
        self.message_label.setObjectName("zeraPillMessage")
        self.message_label.setWordWrap(True)
        self.message_label.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        self.message_label.setMaximumHeight(50)
        self.message_label.setStyleSheet(
            "color:#a9c9ef;font:10pt 'Segoe UI',sans-serif;"
        )
        self.message_label.hide()

        self._row = QHBoxLayout()
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(8)
        self._row.addWidget(self.orb, 0, Qt.AlignmentFlag.AlignVCenter)
        self._row.addWidget(self.status_label, 1)
        self._row.addWidget(self.stop_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self._row.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignVCenter)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(4)
        layout.addLayout(self._row, 0)
        layout.addWidget(self.message_label, 1)

        self.setStyleSheet("QWidget#zeraVoicePill{background:transparent;}")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(0, 0, 0, 145))
        self.setGraphicsEffect(shadow)

        self._demo_timer = QTimer(self)
        self._demo_timer.setInterval(42)
        self._demo_timer.timeout.connect(self._advance_demo)
        self._demo_started_at = 0.0
        self.resize(*self._COLLAPSED_SIZE)

    @property
    def state(self) -> str:
        return self._state

    def set_state(self, state: str, text: str = "") -> None:
        """Show a runtime state; real audio level is supplied separately."""
        normalized = str(state or "idle").strip().casefold().replace(" ", "_")
        aliases = {
            "attention": "attention_needed",
            "needs_attention": "attention_needed",
            "confirmation": "confirmation_pending",
            "confirm_pending": "confirmation_pending",
            "pending": "confirmation_pending",
            "failed": "error",
        }
        normalized = aliases.get(normalized, normalized)
        if normalized not in self._STATE_LABELS:
            normalized = "idle"
        self._demo_timer.stop()
        self.orb.set_level(0.0)
        self._state = normalized
        self.orb.set_state(normalized)
        self.status_label.setText(self._STATE_LABELS[normalized])
        message = str(text or "").strip()
        if (
            normalized
            in {
                "speaking",
                "thinking",
                "result",
                "response",
                "error",
            }
            and message
        ):
            self.message_label.setText(message[:520])
            self.message_label.show()
        else:
            self.message_label.clear()
            self.message_label.hide()
        self.stop_button.setVisible(normalized == "listening")
        self._animate_to_state_size()
        if not self.isVisible():
            self.show_animated()
        self.update()

    def show_transcript(self, text: str) -> None:
        """Show a completed local transcript without implying the agent replied."""
        self._demo_timer.stop()
        self.orb.set_level(0.0)
        self._state = "result"
        self.orb.set_state("result")
        self.status_label.setText(self._STATE_LABELS["result"])
        self.message_label.setText(str(text or "").strip()[:360])
        self.message_label.show()
        self.stop_button.hide()
        self._animate_to_state_size()
        if not self.isVisible():
            self.show_animated()
        self.update()

    def show_response(self, text: str) -> None:
        """Display model output without claiming audio is currently playing."""
        self.set_state("response", text)

    def _cancel_and_hide(self) -> None:
        """Closing the pill must never leave its microphone running unseen."""
        self.cancel_requested.emit()
        self.hide_animated()

    def set_runtime_state(self, state: str, text: str = "") -> None:
        """Map existing assistant state strings to pill states."""
        key = str(state or "").strip().casefold().replace(" ", "_")
        if key in {"muted", "ready", "connected", "sleeping", "idle", "stopped"}:
            self._demo_timer.stop()
            self._state = "idle"
            self.orb.set_state("idle")
            self.orb.set_level(0.0)
            self.stop_button.hide()
            self.status_label.setText(self._STATE_LABELS["idle"])
            self.message_label.clear()
            self.message_label.hide()
            self.hide_animated()
            return
        mapping = {
            "listening": "listening",
            "recording": "listening",
            "thinking": "thinking",
            "processing": "thinking",
            "speaking": "speaking",
            "attention": "attention_needed",
            "attention_needed": "attention_needed",
            "confirmation_pending": "confirmation_pending",
            "awaiting_confirmation": "confirmation_pending",
            "error": "error",
            "failed": "error",
            "result": "result",
            "response": "response",
        }
        pill_state = mapping.get(key)
        if pill_state:
            self.set_state(pill_state, text)

    def set_audio_level(self, level: float) -> None:
        """Accept a real runtime level; preview levels use a separate timer."""
        if self._state in {"listening", "speaking"}:
            self.orb.set_level(level)

    def show_demo(self) -> None:
        """Show an explicitly labelled animation preview without opening audio."""
        self.set_state("preview")
        self._demo_started_at = time.monotonic()
        self._demo_timer.start()

    def show_animated(self) -> None:
        self._closing = False
        self._set_announced_visibility(True)
        self._place_for_current_screen()
        hidden = QRect(
            self._target_geometry.x(),
            self._target_geometry.y() - 10,
            self._target_geometry.width(),
            0,
        )
        already_visible = self.isVisible()
        if self._animation.state() == QPropertyAnimation.State.Running:
            self._animation.stop()
        if not already_visible:
            self.setGeometry(hidden)
            self.show()
            self.raise_()
        self._animate_geometry(self._target_geometry)

    def hide_animated(self) -> None:
        self._demo_timer.stop()
        self.orb.set_level(0.0)
        if not self.isVisible():
            self._set_announced_visibility(False)
            return
        self._place_for_current_screen()
        if self._animation.state() == QPropertyAnimation.State.Running:
            self._animation.stop()
        self._closing = True
        hidden = QRect(
            self._target_geometry.x(),
            self._target_geometry.y() - 10,
            self._target_geometry.width(),
            0,
        )
        self._animate_geometry(hidden)

    def hide_now(self) -> None:
        """Stop animation immediately during application shutdown."""
        self._demo_timer.stop()
        self._animation.stop()
        self.hide()
        self._closing = False
        self._set_announced_visibility(False)

    def _animate_to_state_size(self) -> None:
        expanded = (
            self._state in {"speaking", "thinking", "result", "response", "error"}
            and not self.message_label.isHidden()
        )
        if self._state == "listening":
            width, height = self._LISTENING_SIZE
        else:
            width, height = self._EXPANDED_SIZE if expanded else self._COLLAPSED_SIZE
        screen = self._screen_geometry()
        width = min(width, max(200, screen.width() - 16))
        self._target_geometry = QRect(
            screen.x() + (screen.width() - width) // 2,
            screen.y() + 8,
            width,
            height,
        )
        if self.isVisible():
            self._animate_geometry(self._target_geometry)

    def _place_for_current_screen(self) -> None:
        screen = self._screen_geometry()
        if self._state == "listening":
            width, height = self._LISTENING_SIZE
        elif (
            self._state in {"speaking", "thinking", "result", "response", "error"}
            and not self.message_label.isHidden()
        ):
            width, height = self._EXPANDED_SIZE
        else:
            width, height = self._COLLAPSED_SIZE
        width = min(width, max(200, screen.width() - 16))
        self._target_geometry = QRect(
            screen.x() + (screen.width() - width) // 2,
            screen.y() + 8,
            width,
            height,
        )

    @staticmethod
    def _screen_geometry() -> QRect:
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is None:
            return QRect(0, 0, 1280, 800)
        return screen.geometry()

    def _animate_geometry(self, target: QRect) -> None:
        self._animation.stop()
        self._animation.setStartValue(self.geometry())
        self._animation.setEndValue(target)
        self._animation.start()

    def _animation_finished(self) -> None:
        if not self._closing:
            return
        self.hide()
        self._closing = False
        self._set_announced_visibility(False)

    def _set_announced_visibility(self, visible: bool) -> None:
        visible = bool(visible)
        if visible == self._announced_visible:
            return
        self._announced_visible = visible
        self.visibility_changed.emit(visible)

    def _advance_demo(self) -> None:
        if not self.isVisible() or self._state != "preview":
            self._demo_timer.stop()
            return
        elapsed = time.monotonic() - self._demo_started_at
        level = (
            0.12
            + 0.5 * abs(math.sin(elapsed * 2.1))
            + 0.12 * abs(math.sin(elapsed * 4.7))
        )
        self.orb.set_level(min(0.82, level))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        panel = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        path = QPainterPath()
        path.addRoundedRect(panel, 29.0, 29.0)
        painter.setPen(QPen(QColor(102, 151, 202, 105), 1.0))
        painter.setBrush(QColor(2, 7, 16, 247))
        painter.drawPath(path)
        painter.end()

    def closeEvent(self, event) -> None:
        self._demo_timer.stop()
        self._animation.stop()
        self._closing = False
        self._set_announced_visibility(False)
        super().closeEvent(event)
