from __future__ import annotations

from PyQt6.QtCore import QEasingCurve, QPoint, QRectF, QSize, Qt, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from frontend.pyqt_ui.widgets.focus import focus_theme as theme

POPOVER_WIDTH = 300
FREE_PRESETS = (15, 25, 45, 60)


class ToggleSwitch(QAbstractButton):
    """Interruptor com o botão deslizando (usado para ligar/desligar os sons)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(42, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._position = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_position)
        self.toggled.connect(self._on_toggled)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(42, 24)

    def set_checked_silently(self, checked: bool) -> None:
        self.blockSignals(True)
        self.setChecked(checked)
        self.blockSignals(False)
        self._anim.stop()
        self._position = 1.0 if checked else 0.0
        self.update()

    def _on_toggled(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._position)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def _on_position(self, value) -> None:
        self._position = float(value)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        color = theme.lerp_color(QColor(255, 255, 255, 36), theme.with_alpha(theme.BLUE, 0.95), self._position)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        knob = track.height() - 6
        x = track.left() + 3 + (track.width() - knob - 6) * self._position
        painter.setBrush(QColor("#F4F8FF"))
        painter.drawEllipse(QRectF(x, track.top() + 3, knob, knob))


class StepperField(QWidget):
    """[−]  25 min  [+] — valor numérico com botões, sem as setas padrão do QSpinBox."""

    valueChanged = pyqtSignal(int)

    def __init__(self, minimum: int, maximum: int, value: int, suffix: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)

        self._minus = QToolButton()
        self._minus.setObjectName("stepperButton")
        self._minus.setText("−")
        self._minus.setAutoRepeat(True)
        self._minus.setAutoRepeatInterval(90)
        self._minus.setCursor(Qt.CursorShape.PointingHandCursor)
        self._minus.clicked.connect(lambda: self._spin.stepBy(-1))
        row.addWidget(self._minus)

        self._spin = QSpinBox()
        self._spin.setObjectName("stepperValue")
        self._spin.setRange(minimum, maximum)
        self._spin.setValue(value)
        self._spin.setSuffix(suffix)
        self._spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self._spin.setFixedWidth(74)
        self._spin.valueChanged.connect(self.valueChanged)
        row.addWidget(self._spin)

        self._plus = QToolButton()
        self._plus.setObjectName("stepperButton")
        self._plus.setText("+")
        self._plus.setAutoRepeat(True)
        self._plus.setAutoRepeatInterval(90)
        self._plus.setCursor(Qt.CursorShape.PointingHandCursor)
        self._plus.clicked.connect(lambda: self._spin.stepBy(1))
        row.addWidget(self._plus)

    def value(self) -> int:
        return self._spin.value()

    def set_value_silently(self, value: int) -> None:
        self._spin.blockSignals(True)
        self._spin.setValue(value)
        self._spin.blockSignals(False)


class FocusSettingsPopover(QFrame):
    """Cartão flutuante de configurações (escondido por padrão).

    Abre/fecha com expansão animada (altura + fade + leve deslocamento
    vertical). O conteúdo muda com o modo: duração (Foco Livre) ou os quatro
    parâmetros do Pomodoro; o interruptor de sons aparece nos dois.
    "Burro": só emite sinais com o que o usuário mexeu.
    """

    free_minutes_changed = pyqtSignal(int)
    pomodoro_config_changed = pyqtSignal(int, int, int, int)  # foco, pausa curta, pausa longa, ciclos
    sound_toggled = pyqtSignal(bool)
    visibility_changed = pyqtSignal(bool)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("settingsPopover")
        self.hide()
        self._open = False
        self._reveal = 0.0
        self._body_height = 0
        self._shown_height = 0.0
        self._anchor: QWidget | None = None
        self._pomodoro_mode = False

        self._body = QWidget(self)
        self._body.setObjectName("settingsBody")
        body = QVBoxLayout(self._body)
        body.setContentsMargins(16, 14, 16, 14)
        body.setSpacing(10)

        title = QLabel("Configurações")
        title.setObjectName("settingsTitle")
        body.addWidget(title)

        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_free_page())
        self._stack.addWidget(self._build_pomodoro_page())
        body.addWidget(self._stack)

        self._lock_hint = QLabel("Disponível quando o timer estiver parado.")
        self._lock_hint.setObjectName("settingsHint")
        self._lock_hint.setWordWrap(True)
        self._lock_hint.setVisible(False)
        body.addWidget(self._lock_hint)

        divider = QFrame()
        divider.setObjectName("settingsDivider")
        divider.setFixedHeight(1)
        body.addWidget(divider)

        sound_row = QHBoxLayout()
        sound_label = QLabel("Sons")
        sound_label.setObjectName("settingsLabel")
        sound_row.addWidget(sound_label)
        sound_row.addStretch(1)
        self._sound_switch = ToggleSwitch()
        self._sound_switch.set_checked_silently(True)
        self._sound_switch.toggled.connect(self.sound_toggled)
        self._sound_switch.setToolTip("Efeitos sonoros de início, pausa e conclusão")
        sound_row.addWidget(self._sound_switch)
        body.addLayout(sound_row)

        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity)

        self._reveal_anim = QVariantAnimation(self)
        self._reveal_anim.setDuration(240)
        self._reveal_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._reveal_anim.valueChanged.connect(self._on_reveal)
        self._reveal_anim.finished.connect(self._on_reveal_finished)

        self._height_anim = QVariantAnimation(self)
        self._height_anim.setDuration(200)
        self._height_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._height_anim.valueChanged.connect(self._on_height)

        self._sync_stack_policies()
        self._body_height = self._measure_body()
        self._shown_height = float(self._body_height)

    # ---- construção ----

    def _row(self, caption: str, field: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        label = QLabel(caption)
        label.setObjectName("settingsLabel")
        row.addWidget(label)
        row.addStretch(1)
        row.addWidget(field)
        return row

    def _build_free_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self._free_stepper = StepperField(1, 180, 25, " min")
        self._free_stepper.valueChanged.connect(self._on_free_changed)
        layout.addLayout(self._row("Duração da sessão", self._free_stepper))

        presets = QHBoxLayout()
        presets.setSpacing(6)
        self._preset_buttons: list[QPushButton] = []
        for minutes in FREE_PRESETS:
            button = QPushButton(f"{minutes}")
            button.setObjectName("presetChip")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(f"{minutes} minutos")
            button.clicked.connect(lambda _checked=False, m=minutes: self._apply_preset(m))
            presets.addWidget(button)
            self._preset_buttons.append(button)
        layout.addLayout(presets)
        return page

    def _build_pomodoro_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self._focus_stepper = StepperField(1, 180, 25, " min")
        self._short_stepper = StepperField(1, 60, 5, " min")
        self._long_stepper = StepperField(1, 90, 15, " min")
        self._cycles_stepper = StepperField(1, 20, 4)
        self._pomodoro_steppers = (
            self._focus_stepper,
            self._short_stepper,
            self._long_stepper,
            self._cycles_stepper,
        )
        for caption, stepper in (
            ("Foco", self._focus_stepper),
            ("Pausa curta", self._short_stepper),
            ("Pausa longa", self._long_stepper),
            ("Ciclos até a pausa longa", self._cycles_stepper),
        ):
            stepper.valueChanged.connect(self._on_pomodoro_changed)
            layout.addLayout(self._row(caption, stepper))
        return page

    # ---- API: valores ----

    def set_mode(self, pomodoro: bool, animate: bool = True) -> None:
        if pomodoro == self._pomodoro_mode and self._stack.currentIndex() == (1 if pomodoro else 0):
            return
        self._pomodoro_mode = pomodoro
        self._stack.setCurrentIndex(1 if pomodoro else 0)
        self._sync_stack_policies()
        if self._open and animate:
            self._animate_page_in(self._stack.currentWidget())
            self._retarget_height(animate=True)
        else:
            self._retarget_height(animate=False)

    def set_locked(self, locked: bool) -> None:
        for stepper in (self._free_stepper, *self._pomodoro_steppers):
            stepper.setEnabled(not locked)
        for button in self._preset_buttons:
            button.setEnabled(not locked)
        if self._lock_hint.isVisible() != locked:
            self._lock_hint.setVisible(locked)
            self._retarget_height(animate=self._open)

    def set_free_minutes(self, minutes: int) -> None:
        self._free_stepper.set_value_silently(minutes)
        self._refresh_presets(minutes)

    def set_pomodoro_config(self, focus: int, short_break: int, long_break: int, cycles: int) -> None:
        for stepper, value in zip(self._pomodoro_steppers, (focus, short_break, long_break, cycles)):
            stepper.set_value_silently(value)

    def set_sound_enabled(self, enabled: bool) -> None:
        self._sound_switch.set_checked_silently(enabled)

    @property
    def is_open(self) -> bool:
        return self._open

    # ---- abrir / fechar ----

    def set_anchor(self, anchor: QWidget) -> None:
        """Botão ao qual o cartão fica preso (alinhado à direita, logo abaixo)."""
        self._anchor = anchor

    def toggle(self) -> None:
        self.set_open(not self._open)

    def set_open(self, open_: bool, animate: bool = True) -> None:
        if open_ == self._open:
            return
        self._open = open_
        self._retarget_height(animate=False)
        self._reveal_anim.stop()
        if open_:
            self.show()
            self.raise_()
        self._reveal_anim.setStartValue(self._reveal)
        self._reveal_anim.setEndValue(1.0 if open_ else 0.0)
        if animate:
            self._reveal_anim.start()
        else:
            self._on_reveal(1.0 if open_ else 0.0)
            self._on_reveal_finished()
        self.visibility_changed.emit(open_)

    def reposition(self) -> None:
        self._apply_geometry()

    # ---- animações ----

    def _on_reveal(self, value) -> None:
        self._reveal = float(value)
        self._opacity.setOpacity(self._reveal)
        self._apply_geometry()

    def _on_reveal_finished(self) -> None:
        if not self._open:
            self.hide()

    def _on_height(self, value) -> None:
        self._shown_height = float(value)
        self._apply_geometry()

    def _apply_geometry(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        width = min(POPOVER_WIDTH, max(200, parent.width() - 16))
        if self._anchor is not None:
            corner = self._anchor.mapTo(parent, QPoint(self._anchor.width(), self._anchor.height()))
            x, y = corner.x() - width, corner.y() + 8
        else:
            x, y = parent.width() - width - 8, 8
        x = max(8, x)
        height = round(self._shown_height * self._reveal)
        slide = round((1.0 - self._reveal) * -8)
        self._body.setGeometry(0, 0, width, round(self._shown_height))
        self.setGeometry(x, y + slide, width, max(0, height))

    def _retarget_height(self, animate: bool) -> None:
        target = float(self._measure_body())
        self._body_height = int(target)
        self._height_anim.stop()
        if animate and self.isVisible():
            self._height_anim.setStartValue(self._shown_height)
            self._height_anim.setEndValue(target)
            self._height_anim.start()
        else:
            self._shown_height = target
            self._apply_geometry()

    def _animate_page_in(self, page: QWidget) -> None:
        """Troca de modo: o conteúdo novo entra com fade + leve deslocamento vertical."""
        effect = QGraphicsOpacityEffect(page)
        effect.setOpacity(0.0)
        page.setGraphicsEffect(effect)
        anim = QVariantAnimation(page)
        anim.setDuration(240)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        def step(value) -> None:
            v = float(value)
            effect.setOpacity(v)
            page.move(0, round((1.0 - v) * 8))

        anim.valueChanged.connect(step)
        anim.finished.connect(lambda: page.setGraphicsEffect(None))
        anim.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)

    # ---- medição ----

    def _sync_stack_policies(self) -> None:
        """Só a página visível conta para a altura (as outras viram 'Ignored')."""
        for index in range(self._stack.count()):
            page = self._stack.widget(index)
            current = index == self._stack.currentIndex()
            policy = QSizePolicy.Policy.Preferred if current else QSizePolicy.Policy.Ignored
            page.setSizePolicy(policy, policy)

    def _measure_body(self) -> int:
        # O QStackedLayout guarda os tamanhos das páginas em cache e só os
        # atualiza no próximo ciclo de eventos. Para medir na hora, fixamos a
        # altura da pilha na altura da página ATUAL (lida do layout dela, que
        # não tem cache) e só então pedimos o tamanho do corpo.
        page = self._stack.currentWidget()
        page.layout().invalidate()
        self._stack.setFixedHeight(page.layout().sizeHint().height())
        layout = self._body.layout()
        layout.invalidate()
        layout.activate()
        return max(120, layout.sizeHint().height())

    # ---- eventos de UI ----

    def _on_free_changed(self, minutes: int) -> None:
        self._refresh_presets(minutes)
        self.free_minutes_changed.emit(minutes)

    def _apply_preset(self, minutes: int) -> None:
        self._free_stepper.set_value_silently(minutes)
        self._on_free_changed(minutes)

    def _refresh_presets(self, minutes: int) -> None:
        for button, preset in zip(self._preset_buttons, FREE_PRESETS):
            button.setProperty("selected", preset == minutes)
            button.style().unpolish(button)
            button.style().polish(button)

    def _on_pomodoro_changed(self, *_args) -> None:
        self.pomodoro_config_changed.emit(*(s.value() for s in self._pomodoro_steppers))