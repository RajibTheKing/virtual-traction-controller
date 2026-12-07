"""Virtual SJ100-style single-axis spring-return traction controller.

This is a desktop interaction prototype, not an electrical or safety-certified
replica of a particular SJ100 hardware variant.
"""

from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QPointF, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)


@dataclass
class ControllerConfig:
    # Illustrative HV2-like sensor mapping. Confirm the exact electrical
    # range against the purchased SJ100 variant before using real hardware.
    supply_v: float = 5.0
    neutral_v: float = 2.5
    forward_full_v: float = 4.5
    reverse_full_v: float = 0.5
    return_duration_ms: int = 650
    deadband_percent: float = 1.0


class ValueCard(QFrame):
    def __init__(self, caption: str, initial: str = "—"):
        super().__init__()
        self.setObjectName("valueCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        self.caption = QLabel(caption)
        self.caption.setObjectName("cardCaption")
        self.value = QLabel(initial)
        self.value.setObjectName("cardValue")
        layout.addWidget(self.caption)
        layout.addWidget(self.value)

    def set_value(self, value: str):
        self.value.setText(value)


class LeverWidget(QWidget):
    """Custom-painted single-axis lever with continuous mouse dragging."""

    position_changed = Signal(float)
    drag_released = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(250, 390)
        self.setMouseTracking(True)
        self.position = 0.0  # -1.0 reverse, 0 neutral, +1.0 forward
        self._dragging = False
        self._knob_radius = 22
        self._travel = 135.0

    def _geometry(self):
        cx = self.width() / 2
        top = 72.0
        bottom = self.height() - 72.0
        cy = (top + bottom) / 2
        travel = min(self._travel, (bottom - top) / 2 - self._knob_radius - 5)
        return cx, cy, travel

    def _knob_center(self):
        cx, cy, travel = self._geometry()
        return QPointF(cx, cy - self.position * travel)

    def _set_from_y(self, y: float):
        _, cy, travel = self._geometry()
        if travel <= 0:
            return
        value = max(-1.0, min(1.0, (cy - y) / travel))
        if abs(value) < 0.0005:
            value = 0.0
        self.position = value
        self.position_changed.emit(value)
        self.update()

    def set_position(self, value: float):
        self.position = max(-1.0, min(1.0, float(value)))
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._set_from_y(event.position().y())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and (event.buttons() & Qt.MouseButton.LeftButton):
            self._set_from_y(event.position().y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self.drag_released.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy, travel = self._geometry()

        # Track housing
        housing = QColor("#202938")
        p.setPen(QPen(QColor("#465365"), 1.2))
        p.setBrush(QBrush(housing))
        p.drawRoundedRect(int(cx - 43), 35, 86, h - 70, 30, 30)

        # Travel rail and neutral marker
        p.setPen(QPen(QColor("#64748b"), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(cx, cy - travel), QPointF(cx, cy + travel))
        p.setPen(QPen(QColor("#f4b942"), 2, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(cx - 34, cy), QPointF(cx + 34, cy))

        # End markers
        p.setPen(QPen(QColor("#94a3b8"), 1))
        p.setBrush(QColor("#334155"))
        p.drawEllipse(QPointF(cx, cy - travel), 7, 7)
        p.drawEllipse(QPointF(cx, cy + travel), 7, 7)

        # Lever shaft
        knob = self._knob_center()
        p.setPen(QPen(QColor("#cbd5e1"), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(cx, cy), knob)

        # Knob body
        p.setPen(QPen(QColor("#111827"), 2))
        p.setBrush(QBrush(QColor("#9ca3af")))
        p.drawRoundedRect(int(knob.x() - 29), int(knob.y() - 18), 58, 36, 12, 12)
        p.setPen(QPen(QColor("#e5e7eb"), 2))
        p.drawLine(QPointF(knob.x() - 14, knob.y()), QPointF(knob.x() + 14, knob.y()))

        # Labels
        p.setPen(QColor("#22c55e"))
        p.setFont(QFont("Sans Serif", 10, QFont.Weight.Bold))
        p.drawText(0, 20, w, 24, Qt.AlignmentFlag.AlignHCenter, "FORWARD")
        p.setPen(QColor("#f4b942"))
        p.setFont(QFont("Sans Serif", 9, QFont.Weight.DemiBold))
        p.drawText(0, int(cy + 6), int(cx - 48), 20, Qt.AlignmentFlag.AlignRight, "NEUTRAL")
        p.setPen(QColor("#60a5fa"))
        p.setFont(QFont("Sans Serif", 10, QFont.Weight.Bold))
        p.drawText(0, h - 17, w, 20, Qt.AlignmentFlag.AlignHCenter, "REVERSE")
        p.end()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.config = ControllerConfig()
        self._return_started = 0.0
        self._return_from = 0.0
        self._returning = False
        self._last_emit = 0.0
        self.setWindowTitle("Virtual SJ100 – Traction Controller")
        self.resize(760, 690)
        self.setMinimumSize(620, 600)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(14)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Virtual SJ100")
        title.setObjectName("mainTitle")
        subtitle = QLabel("Single-axis · continuous proportional · spring-return simulation")
        subtitle.setObjectName("subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch()
        self.status = QLabel("NEUTRAL")
        self.status.setObjectName("statusNeutral")
        header.addWidget(self.status, alignment=Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(header)

        content = QHBoxLayout()
        content.setSpacing(18)
        self.lever = LeverWidget()
        self.lever.position_changed.connect(self.on_position_changed)
        self.lever.drag_released.connect(self.start_return)
        content.addWidget(self.lever, 1)

        side = QVBoxLayout()
        side.setSpacing(10)
        self.position_card = ValueCard("LEVER POSITION", "0.0%")
        self.direction_card = ValueCard("DIRECTION", "NEUTRAL")
        self.voltage_card = ValueCard("SIMULATED SENSOR OUTPUT", "2.500 V")
        self.accel_card = ValueCard("NORMALIZED TRACTION REQUEST", "0.000")
        for card in (self.position_card, self.direction_card, self.voltage_card, self.accel_card):
            side.addWidget(card)
        side.addStretch()

        self.release_button = QPushButton("Release lever · return to neutral")
        self.release_button.clicked.connect(self.start_return)
        side.addWidget(self.release_button)
        self.center_button = QPushButton("Set neutral immediately (test only)")
        self.center_button.setObjectName("secondaryButton")
        self.center_button.clicked.connect(self.set_neutral)
        side.addWidget(self.center_button)
        content.addLayout(side, 1)
        root.addLayout(content, 1)

        footer = QLabel("Simulation only — no vehicle or hardware is connected. Sensor voltage is illustrative; verify the exact SJ100 variant before interfacing real hardware.")
        footer.setObjectName("footer")
        footer.setWordWrap(True)
        root.addWidget(footer)

        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.animate_return)
        self.refresh_display(0.0)
        self.apply_styles()

    def apply_styles(self):
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #111827; color: #e5e7eb; font-family: 'DejaVu Sans', sans-serif; }
            QLabel#mainTitle { font-size: 25px; font-weight: 700; color: #f8fafc; }
            QLabel#subtitle, QLabel#footer { color: #94a3b8; font-size: 10px; }
            QFrame#valueCard { background: #1f2937; border: 1px solid #374151; border-radius: 12px; }
            QLabel#cardCaption { color: #9ca3af; font-size: 9px; font-weight: 700; letter-spacing: 1px; }
            QLabel#cardValue { color: #f8fafc; font-size: 20px; font-weight: 700; }
            QLabel#statusNeutral, QLabel#statusForward, QLabel#statusReverse { padding: 8px 13px; border-radius: 9px; font-size: 10px; font-weight: 700; }
            QLabel#statusNeutral { background: #374151; color: #fbbf24; }
            QLabel#statusForward { background: #14532d; color: #86efac; }
            QLabel#statusReverse { background: #1e3a8a; color: #93c5fd; }
            QPushButton { background: #2563eb; color: white; border: 0; border-radius: 9px; padding: 11px; font-weight: 600; }
            QPushButton:hover { background: #1d4ed8; }
            QPushButton#secondaryButton { background: #374151; color: #d1d5db; }
            QPushButton#secondaryButton:hover { background: #4b5563; }
        """)

    def sensor_voltage(self, position: float) -> float:
        if position >= 0:
            return self.config.neutral_v + position * (self.config.forward_full_v - self.config.neutral_v)
        return self.config.neutral_v + (-position) * (self.config.reverse_full_v - self.config.neutral_v)

    def on_position_changed(self, value: float):
        self._returning = False
        if self.timer.isActive():
            self.timer.stop()
        self.refresh_display(value)
        self.emit_command(value, released=False)

    def refresh_display(self, value: float):
        pct = value * 100.0
        self.position_card.set_value(f"{pct:+.1f}%")
        if value > 0.005:
            direction = "FORWARD"
            self.direction_card.set_value(direction)
            self.status.setText(direction)
            self.status.setObjectName("statusForward")
            self.status.setStyle(self.status.style())
        elif value < -0.005:
            direction = "REVERSE"
            self.direction_card.set_value(direction)
            self.status.setText(direction)
            self.status.setObjectName("statusReverse")
            self.status.setStyle(self.status.style())
        else:
            self.direction_card.set_value("NEUTRAL")
            self.status.setText("NEUTRAL")
            self.status.setObjectName("statusNeutral")
            self.status.setStyle(self.status.style())
        self.voltage_card.set_value(f"{self.sensor_voltage(value):.3f} V")
        self.accel_card.set_value(f"{value:+.3f}")

    def start_return(self):
        if abs(self.lever.position) < 0.0005:
            self.set_neutral()
            return
        self._return_from = self.lever.position
        self._return_started = time.monotonic()
        self._returning = True
        self.timer.start()

    def animate_return(self):
        elapsed_ms = (time.monotonic() - self._return_started) * 1000.0
        duration = max(1, self.config.return_duration_ms)
        t = min(1.0, elapsed_ms / duration)
        # Smooth mechanical-looking return profile; duration is a UI simulation parameter,
        # not a measured SJ100 manufacturer specification.
        eased = 1.0 - (1.0 - t) ** 3
        value = self._return_from * (1.0 - eased)
        if t >= 1.0 or abs(value) < 0.0005:
            value = 0.0
            self.timer.stop()
            self._returning = False
        self.lever.set_position(value)
        self.refresh_display(value)
        self.emit_command(value, released=(value == 0.0))

    def set_neutral(self):
        self.timer.stop()
        self._returning = False
        self.lever.set_position(0.0)
        self.refresh_display(0.0)
        self.emit_command(0.0, released=True)

    def emit_command(self, value: float, released: bool):
        now = time.monotonic()
        # During animation, publish at most ~30 Hz; always publish final neutral.
        if now - self._last_emit < 1 / 30 and not (released and value == 0.0):
            return
        self._last_emit = now
        payload = {
            "timestamp_monotonic_s": round(now, 6),
            "controller": "virtual_sj100",
            "position": round(value, 4),
            "direction": "forward" if value > 0.005 else "reverse" if value < -0.005 else "neutral",
            "sensor_voltage_v": round(self.sensor_voltage(value), 4),
            "released": released,
        }
        print(json.dumps(payload), flush=True)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Virtual SJ100")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
