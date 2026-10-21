# frontend/pyqt_ui/widgets/xp_toast.py
"""
Avisos flutuantes de XP ("+50 XP" e "Subiu de nível!").

O XpToastHost é uma camada transparente por cima da janela inteira (não
captura cliques). Cada aviso aparece no canto inferior direito com fade,
fica alguns segundos e some sozinho. Fica no MainWindow, então aparece em
qualquer página.
"""

from __future__ import annotations

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    QSequentialAnimationGroup,
    Qt,
    pyqtSignal,
)
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from frontend.pyqt_ui.viewmodels.xp_notifier import describe_activity

MAX_VISIBLE_TOASTS = 4
XP_TOAST_HOLD_MS = 2200
LEVEL_TOAST_HOLD_MS = 3600
FADE_IN_MS = 180
FADE_OUT_MS = 380


class XpToast(QFrame):
    finished = pyqtSignal(object)

    def __init__(
        self,
        badge: str,
        title: str,
        subtitle: str,
        kind: str,
        hold_ms: int,
        parent: QWidget,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("dbToast")
        self.setProperty("kind", kind)
        self._hold_ms = hold_ms

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 18, 12)
        layout.setSpacing(12)

        badge_label = QLabel(badge)
        badge_label.setObjectName("dbToastBadge")
        badge_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(badge_label)

        text_col = QVBoxLayout()
        text_col.setSpacing(1)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("dbToastTitle")
        text_col.addWidget(self.title_label)
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("dbToastSubtitle")
        self.subtitle_label.setVisible(bool(subtitle))
        text_col.addWidget(self.subtitle_label)
        layout.addLayout(text_col)

        self.setMinimumWidth(250)
        self.setMaximumWidth(380)

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)

        fade_in = QPropertyAnimation(self._effect, b"opacity", self)
        fade_in.setDuration(FADE_IN_MS)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)
        fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)

        fade_out = QPropertyAnimation(self._effect, b"opacity", self)
        fade_out.setDuration(FADE_OUT_MS)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.0)
        fade_out.setEasingCurve(QEasingCurve.Type.InCubic)

        self._animation = QSequentialAnimationGroup(self)
        self._animation.addAnimation(fade_in)
        self._animation.addPause(self._hold_ms)
        self._animation.addAnimation(fade_out)
        self._animation.finished.connect(self._on_finished)

    def play(self) -> None:
        self._animation.start()

    def dismiss(self) -> None:
        self._animation.stop()
        self._on_finished()

    def _on_finished(self) -> None:
        self.hide()
        self.finished.emit(self)
        self.deleteLater()


class XpToastHost(QWidget):
    MARGIN = 24
    SPACING = 10

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("dbToastHost")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._toasts: list[XpToast] = []
        parent.installEventFilter(self)
        self._sync_geometry()
        self.raise_()
        self.show()

    # ---- API ----

    def show_xp(self, result) -> None:
        subtitle = describe_activity(result.activity_type, result.awarded_events)
        if result.title and result.activity_type == "task_completed":
            subtitle = f"{subtitle} · {result.title}"
        self._push(
            XpToast(
                badge="XP",
                title=f"+{result.xp_gained} XP",
                subtitle=subtitle,
                kind="xp",
                hold_ms=XP_TOAST_HOLD_MS,
                parent=self,
            )
        )

    def show_level_up(self, result) -> None:
        self._push(
            XpToast(
                badge=str(result.level_after),
                title="Subiu de nível!",
                subtitle=f"Você chegou ao nível {result.level_after}",
                kind="levelup",
                hold_ms=LEVEL_TOAST_HOLD_MS,
                parent=self,
            )
        )

    # ---- internos ----

    def _push(self, toast: XpToast) -> None:
        while len(self._toasts) >= MAX_VISIBLE_TOASTS:
            self._toasts[0].dismiss()

        toast.finished.connect(self._on_toast_finished)
        self._toasts.append(toast)
        toast.show()
        toast.adjustSize()
        self.raise_()
        self._layout_toasts()
        toast.play()

    def _on_toast_finished(self, toast: XpToast) -> None:
        if toast in self._toasts:
            self._toasts.remove(toast)
        self._layout_toasts()

    def _layout_toasts(self) -> None:
        y = self.height() - self.MARGIN
        for toast in reversed(self._toasts):
            y -= toast.height()
            toast.move(self.width() - self.MARGIN - toast.width(), y)
            y -= self.SPACING

    def _sync_geometry(self) -> None:
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())
        self._layout_toasts()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.parentWidget() and event.type() == QEvent.Type.Resize:
            self._sync_geometry()
            self.raise_()
        return False