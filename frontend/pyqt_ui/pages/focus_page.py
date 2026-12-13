from __future__ import annotations

from PyQt6.QtCore import (
    QEasingCurve,
    QObject,
    QPointF,
    QPropertyAnimation,
    Qt,
    QTimer,
    QVariantAnimation,
    pyqtSignal,
)
from PyQt6.QtGui import QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from backend.services.pomodoro_service import FocusViewState
from frontend.pyqt_ui.pages.base_page import BasePage
from frontend.pyqt_ui.styles.fonts import ui_font
from frontend.pyqt_ui.viewmodels.focus_viewmodel import FocusViewModel
from frontend.pyqt_ui.viewmodels.pomodoro_manager import PomodoroPhase, PomodoroSnapshot
from frontend.pyqt_ui.widgets.focus.forest_panel_widget import ForestPanelWidget
from frontend.pyqt_ui.widgets.focus.icon_tool_button import IconToolButton
from frontend.pyqt_ui.widgets.focus.metrics_panel_widget import MetricsPanelWidget
from frontend.pyqt_ui.widgets.focus.particle_burst_widget import ParticleBurstOverlay
from frontend.pyqt_ui.widgets.focus.segmented_control_widget import SegmentedControl
from frontend.pyqt_ui.widgets.focus.session_controls_widget import SessionControlsWidget
from frontend.pyqt_ui.widgets.focus.settings_popover_widget import FocusSettingsPopover
from frontend.pyqt_ui.widgets.focus.split_flap_clock_widget import SplitFlapClockWidget

QWIDGETSIZE_MAX = 16777215
SIDE_PANEL_MIN_WIDTH = 170
IMMERSION_MS = 420
MODE_FREE = "free"
MODE_POMODORO = "pomodoro"


class _PanelFader(QObject):
    """Opacidade de um painel lateral = entrada (fade-in) × modo imersivo (sumir).

    Um único efeito por widget; fica desligado quando nada está animando.
    """

    def __init__(self, widget: QWidget) -> None:
        super().__init__(widget)
        self._effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(self._effect)
        self._intro = 1.0
        self._immersion = 0.0
        self._apply()

    def set_intro(self, value: float) -> None:
        self._intro = value
        self._apply()

    def set_immersion(self, value: float) -> None:
        self._immersion = value
        self._apply()

    def _apply(self) -> None:
        opacity = self._intro * max(0.0, 1.0 - self._immersion * 1.3)
        self._effect.setOpacity(opacity)
        self._effect.setEnabled(opacity < 0.999)


class _AnimatedHeading(QWidget):
    """Título + subtítulo do centro; ao mudar de estado, entram com fade e leve subida."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(2)

        self._title = QLabel("")
        self._title.setObjectName("focusHeading")
        self._title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._layout.addWidget(self._title)

        self._subtitle = QLabel("")
        self._subtitle.setObjectName("focusSubheading")
        self._subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._subtitle.setWordWrap(True)
        self._layout.addWidget(self._subtitle)

        self._texts: tuple[str, str] | None = None
        self._effect: QGraphicsOpacityEffect | None = None
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(260)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_value)
        self._anim.finished.connect(self._on_finished)

    def set_texts(self, title: str, subtitle: str) -> None:
        if self._texts == (title, subtitle):
            return
        first = self._texts is None
        self._texts = (title, subtitle)
        self._title.setText(title)
        self._subtitle.setText(subtitle)
        if first:
            return
        self._anim.stop()
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._anim.start()

    def _on_value(self, value) -> None:
        v = float(value)
        if self._effect is not None:
            self._effect.setOpacity(v)
        shift = round((1.0 - v) * 8)
        self._layout.setContentsMargins(0, shift, 0, 8 - shift)

    def _on_finished(self) -> None:
        self._layout.setContentsMargins(0, 0, 0, 0)
        self.setGraphicsEffect(None)
        self._effect = None


class _StatusChip(QFrame):
    """Pílula de estado sob o relógio (ex.: ● Modo Foco Ativo)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statusChip")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 7, 16, 7)
        row.setSpacing(9)
        self._dot = QFrame()
        self._dot.setObjectName("statusDot")
        self._dot.setFixedSize(8, 8)
        row.addWidget(self._dot)
        self._label = QLabel("")
        self._label.setObjectName("statusText")
        row.addWidget(self._label)
        self.setProperty("tone", "idle")

    def set_state(self, text: str, tone: str) -> None:
        self._label.setText(text)
        if self.property("tone") != tone:
            self.setProperty("tone", tone)
            for widget in (self, self._dot, self._label):
                widget.style().unpolish(widget)
                widget.style().polish(widget)


class _CenterPanel(QFrame):
    """Área central; avisa quando muda de tamanho (para reposicionar camadas flutuantes)."""

    resized = pyqtSignal()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.resized.emit()


class FocusPage(BasePage):
    """Página do Focus Time / Pomodoro.

    Só monta layout e conecta sinais. Nenhuma regra de negócio, nenhum SQL —
    tudo isso vive em FocusViewModel -> PomodoroController -> PomodoroService
    (e, para o modo Pomodoro, em PomodoroManager, que a ViewModel orquestra).

    Segue o contrato do BasePage: NÃO sobrescreve `_build_layout()` (que já
    monta header + `self.content`/`self.content_layout`). Os widgets da
    feature entram via `add_content_widget()`, como o BasePage documenta.

    Modo imersivo: a página esconde os próprios painéis e emite
    `immersive_changed(bool)`; quem esconde sidebar/topbar é a MainWindow.
    """

    title = "Focus"
    immersive_changed = pyqtSignal(bool)

    def __init__(self, parent: QWidget | None = None, *, app_state=None, settings_store=None) -> None:
        self.view_model = FocusViewModel(settings_store=settings_store, app_state=app_state)

        super().__init__(parent)  # monta self.content / self.content_layout e a intro animation
        self.setObjectName("focusPage")
        self.setFont(ui_font(13))
        self.view_model.setParent(self)

        # O título "Focus Time" já aparece na TopBar; esconde o do BasePage para ganhar altura.
        self.title_label.parentWidget().setVisible(False)
        # O efeito de opacidade permanente do BasePage pesa nas animações; usamos um por entrada.
        self.content.setGraphicsEffect(None)
        self._intro_effect: QGraphicsOpacityEffect | None = None

        self._immersive = False
        self._last_state: FocusViewState | None = None
        self._last_pomodoro: PomodoroSnapshot | None = None
        self._last_metrics_payload: tuple | None = None
        self._last_forest_payload: tuple | None = None
        self._panel_full_widths: dict[QWidget, int] = {}
        self._panel_animations: list[QVariantAnimation] = []

        self._build_focus_layout()

        vm = self.view_model
        vm.view_state_changed.connect(self._on_view_state_changed)
        vm.pomodoro_state_changed.connect(self._on_pomodoro_state_changed)
        vm.focus_session_recorded.connect(self._on_focus_session_recorded)
        vm.sound_enabled_changed.connect(self._settings_popover.set_sound_enabled)

        self._escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._escape.setContext(Qt.ShortcutContext.WindowShortcut)
        self._escape.activated.connect(self._on_escape)

        # Sincroniza a UI com o estado inicial da ViewModel antes do primeiro on_show().
        self._sync_all()

    # ---- ciclo de vida ----

    def on_show(self) -> None:
        if self._immersive:
            self.set_immersive(False, animate=False)
        super().on_show()  # mantém a animação de entrada do BasePage
        self._metrics_panel.reset_display()  # os números contam de 0 até o valor real
        self._last_metrics_payload = None    # garante que o próximo update_data() refaça a contagem
        self.view_model.load()
        QTimer.singleShot(0, self._play_panels_intro)

    def hideEvent(self, event) -> None:  # noqa: N802
        # Trocar de página encerra o modo imersivo (minimizar a janela não).
        if self._immersive and not event.spontaneous():
            self.set_immersive(False, animate=False)
        super().hideEvent(event)

    def stop_timer(self) -> None:
        """Chamar ao trocar de página / fechar o app, se a MainWindow expuser esse hook."""
        self.view_model.destroy()

    # ---- animação de entrada (substitui a do BasePage só nesta página) ----

    def _play_intro_animation(self) -> None:
        effect = QGraphicsOpacityEffect(self.content)
        effect.setOpacity(0.0)
        self.content.setGraphicsEffect(effect)
        self._intro_effect = effect

        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(250)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(lambda e=effect: self._release_intro_effect(e))
        animation.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def _release_intro_effect(self, effect: QGraphicsOpacityEffect) -> None:
        if effect is self._intro_effect:
            self.content.setGraphicsEffect(None)
            self._intro_effect = None

    def _play_panels_intro(self) -> None:
        """Painéis laterais entram com fade + slide suave (escalonados)."""
        self._panel_animations.clear()
        for delay, panel, fader in (
            (0, self._metrics_panel, self._metrics_fader),
            (110, self._forest_panel, self._forest_fader),
        ):
            if not panel.isVisible():
                fader.set_intro(1.0)
                continue
            fader.set_intro(0.0)
            final_pos = panel.pos()
            animation = QVariantAnimation(self)
            animation.setDuration(480)
            animation.setStartValue(0.0)
            animation.setEndValue(1.0)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)

            def step(value, p=panel, f=fader, pos=final_pos) -> None:
                v = float(value)
                f.set_intro(v)
                p.move(pos.x(), pos.y() + round((1.0 - v) * 16))

            def done(f=fader) -> None:
                f.set_intro(1.0)
                self._row_layout.invalidate()  # devolve a posição exata ao layout
                self._row_layout.activate()

            animation.valueChanged.connect(step)
            animation.finished.connect(done)
            self._panel_animations.append(animation)
            QTimer.singleShot(delay, animation.start)

    # ---- layout ----

    def _build_focus_layout(self) -> None:
        row = QWidget()
        self._row_layout = QHBoxLayout(row)
        self._row_layout.setContentsMargins(0, 0, 0, 0)
        self._row_layout.setSpacing(16)

        self._metrics_panel = MetricsPanelWidget()
        self._metrics_fader = _PanelFader(self._metrics_panel)
        self._row_layout.addWidget(self._metrics_panel, 2)

        self._row_layout.addWidget(self._build_center_panel(), 6)

        self._forest_panel = ForestPanelWidget()
        self._forest_fader = _PanelFader(self._forest_panel)
        self._row_layout.addWidget(self._forest_panel, 2)

        self.add_content_widget(row)

    def _build_center_panel(self) -> QFrame:
        panel = _CenterPanel()
        panel.setObjectName("focusCenterPanel")
        self._center_panel = panel

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(12)

        # --- linha superior: espaçador | título | ações ---
        top = QHBoxLayout()
        top.setSpacing(8)
        actions_width = 36 * 2 + 6

        left_spacer = QWidget()
        left_spacer.setFixedWidth(actions_width)
        top.addWidget(left_spacer)

        self._heading = _AnimatedHeading()
        top.addWidget(self._heading, 1)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self._settings_button = IconToolButton("gear")
        self._settings_button.setToolTip("Configurações")
        self._settings_button.clicked.connect(self._on_settings_clicked)
        actions.addWidget(self._settings_button)
        self._immersive_button = IconToolButton("expand")
        self._immersive_button.setToolTip("Modo imersivo (Esc para sair)")
        self._immersive_button.clicked.connect(lambda: self.set_immersive(not self._immersive))
        actions.addWidget(self._immersive_button)
        actions_holder = QWidget()
        actions_holder.setFixedWidth(actions_width)
        actions_holder.setLayout(actions)
        actions.setContentsMargins(0, 0, 0, 0)
        top.addWidget(actions_holder, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)

        # --- seletor de modo (some no modo imersivo) ---
        self._mode_wrap = QWidget()
        mode_row = QHBoxLayout(self._mode_wrap)
        mode_row.setContentsMargins(0, 0, 0, 0)
        self._mode_selector = SegmentedControl([(MODE_FREE, "Foco Livre"), (MODE_POMODORO, "Pomodoro")])
        self._mode_selector.selection_changed.connect(self._on_mode_selected)
        mode_row.addStretch(1)
        mode_row.addWidget(self._mode_selector)
        mode_row.addStretch(1)
        self._mode_fx = QGraphicsOpacityEffect(self._mode_wrap)
        self._mode_wrap.setGraphicsEffect(self._mode_fx)
        self._mode_fx.setEnabled(False)
        layout.addWidget(self._mode_wrap)

        # --- relógio: o protagonista ---
        self._clock = SplitFlapClockWidget()
        layout.addWidget(self._clock, 1)

        self._status_chip = _StatusChip()
        layout.addWidget(self._status_chip, alignment=Qt.AlignmentFlag.AlignHCenter)

        self._controls = SessionControlsWidget()
        self._controls.primary_clicked.connect(self._on_primary_clicked)
        self._controls.reset_confirmed.connect(self._on_reset_confirmed)
        self._controls.finish_clicked.connect(self._on_finish_clicked)
        layout.addWidget(self._controls, alignment=Qt.AlignmentFlag.AlignHCenter)

        # --- camadas flutuantes (fora do layout) ---
        self._settings_popover = FocusSettingsPopover(panel)
        self._settings_popover.set_anchor(self._settings_button)
        self._settings_popover.visibility_changed.connect(self._settings_button.setChecked)
        self._settings_popover.free_minutes_changed.connect(self.view_model.set_free_minutes)
        self._settings_popover.pomodoro_config_changed.connect(self.view_model.update_pomodoro_config)
        self._settings_popover.sound_toggled.connect(self.view_model.set_sound_enabled)

        self._particles = ParticleBurstOverlay(panel)
        panel.resized.connect(self._settings_popover.reposition)
        return panel

    # ---- eventos de UI ----

    def _on_primary_clicked(self) -> None:
        self.view_model.handle_primary_action()

    def _on_reset_confirmed(self) -> None:
        self.view_model.reset_session()

    def _on_finish_clicked(self) -> None:
        self.view_model.finish_session()

    def _on_mode_selected(self, key: str) -> None:
        pomodoro = key == MODE_POMODORO
        self._settings_popover.set_mode(pomodoro)
        self.view_model.set_pomodoro_enabled(pomodoro)

    def _on_settings_clicked(self) -> None:
        self._settings_popover.toggle()

    def _on_escape(self) -> None:
        if self._settings_popover.is_open:
            self._settings_popover.set_open(False)
        elif self._controls.is_confirming:
            self._controls.cancel_confirmation()
        elif self._immersive:
            self.set_immersive(False)

    def _on_focus_session_recorded(self, minutes: int) -> None:
        """Feedback discreto: partículas sobre o relógio e pulso de brilho na árvore."""
        center = self._clock.mapTo(self._center_panel, self._clock.rect().center())
        self._particles.burst(QPointF(center))
        self._forest_panel.celebrate()

    # ---- modo imersivo ----

    @property
    def is_immersive(self) -> bool:
        return self._immersive

    def set_immersive(self, enabled: bool, animate: bool = True) -> None:
        if enabled == self._immersive:
            return
        self._immersive = enabled
        self._immersive_button.set_kind("collapse" if enabled else "expand")
        self._immersive_button.setToolTip("Sair do modo imersivo (Esc)" if enabled else "Modo imersivo (Esc para sair)")
        if enabled:
            self._settings_popover.set_open(False, animate=animate)
        self.immersive_changed.emit(enabled)
        self._run_immersion(enabled, animate)
        self.setFocus()

    def _run_immersion(self, entering: bool, animate: bool) -> None:
        panels = (self._metrics_panel, self._forest_panel)
        faders = (self._metrics_fader, self._forest_fader)
        if entering:
            for panel in panels:
                self._panel_full_widths[panel] = max(panel.width(), SIDE_PANEL_MIN_WIDTH)
        else:
            for panel in panels:
                panel.setVisible(True)

        start = getattr(self, "_immersion", 1.0 if not entering else 0.0)
        end = 1.0 if entering else 0.0

        def apply(value: float) -> None:
            self._immersion = value
            for panel, fader in zip(panels, faders):
                full = self._panel_full_widths.get(panel, SIDE_PANEL_MIN_WIDTH)
                width = max(0, round(full * (1.0 - value)))
                panel.setMinimumWidth(min(SIDE_PANEL_MIN_WIDTH, width))
                panel.setMaximumWidth(width)
                fader.set_immersion(value)
            self._mode_wrap.setMaximumHeight(max(0, round(40 * (1.0 - value))))
            self._mode_fx.setOpacity(max(0.0, 1.0 - value * 1.4))
            self._mode_fx.setEnabled(value > 0.0)

        def finish() -> None:
            if entering:
                for panel in panels:
                    panel.setVisible(False)
                self._mode_wrap.setVisible(False)
            else:
                for panel in panels:
                    panel.setMinimumWidth(SIDE_PANEL_MIN_WIDTH)
                    panel.setMaximumWidth(QWIDGETSIZE_MAX)
                self._mode_wrap.setMaximumHeight(QWIDGETSIZE_MAX)
                self._mode_wrap.setVisible(True)
                self._mode_fx.setEnabled(False)

        animation = getattr(self, "_immersion_anim", None)
        if animation is not None:
            animation.stop()
            animation.deleteLater()

        if not entering:
            self._mode_wrap.setVisible(True)

        if not animate:
            apply(end)
            finish()
            return

        animation = QVariantAnimation(self)
        animation.setDuration(IMMERSION_MS)
        animation.setStartValue(float(start))
        animation.setEndValue(end)
        animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        animation.valueChanged.connect(lambda v: apply(float(v)))
        animation.finished.connect(finish)
        self._immersion_anim = animation
        animation.start()

    # ---- reação ao estado da ViewModel ----

    def _sync_all(self) -> None:
        snapshot = self.view_model.get_pomodoro_state()
        config = snapshot.config
        self._settings_popover.set_free_minutes(self.view_model.free_minutes)
        self._settings_popover.set_pomodoro_config(
            config.focus_minutes,
            config.short_break_minutes,
            config.long_break_minutes,
            config.cycles_until_long_break,
        )
        self._settings_popover.set_sound_enabled(self.view_model.sound_enabled)
        self._last_pomodoro = snapshot
        self._on_view_state_changed(self.view_model.get_current_state())

    def _on_pomodoro_state_changed(self, snapshot: PomodoroSnapshot) -> None:
        self._last_pomodoro = snapshot
        key = MODE_POMODORO if snapshot.enabled else MODE_FREE
        self._mode_selector.set_current(key)
        self._settings_popover.set_mode(snapshot.enabled)
        config = snapshot.config
        self._settings_popover.set_pomodoro_config(
            config.focus_minutes,
            config.short_break_minutes,
            config.long_break_minutes,
            config.cycles_until_long_break,
        )
        if self._last_state is not None:
            self._apply_texts(self._last_state, snapshot)

    def _on_view_state_changed(self, state: FocusViewState) -> None:
        self._last_state = state
        snapshot = self._last_pomodoro or self.view_model.get_pomodoro_state()
        is_break = not state.is_focus_session and not state.is_stopped

        self._clock.update_data(
            timer_text=state.timer_text,
            progress=state.progress,
            is_running=state.is_running,
            is_paused=state.is_paused,
            is_break=is_break,
        )
        self._controls.update_data(
            is_running=state.is_running,
            is_paused=state.is_paused,
            can_finish=state.can_finish,
            elapsed_seconds=state.elapsed_seconds,
        )
        self._apply_texts(state, snapshot)

        # Só a sessão parada pode trocar de modo ou mexer nos tempos.
        self._mode_selector.setEnabled(state.is_stopped)
        self._settings_popover.set_locked(not state.is_stopped)
        if state.is_stopped:
            self._settings_popover.set_free_minutes(self.view_model.free_minutes)

        metrics = state.metrics
        metrics_payload = (
            metrics.total_minutes,
            metrics.completed_sessions,
            metrics.today_sessions,
            metrics.today_minutes,
            metrics.week_minutes,
        )
        if metrics_payload != self._last_metrics_payload:
            self._last_metrics_payload = metrics_payload
            self._metrics_panel.update_data(*metrics_payload)

        forest_payload = (
            state.tree_stage,
            state.tree_stage_name,
            round(state.tree_stage_progress, 4),
            state.minutes_to_next_tree_stage,
            state.next_tree_stage_name,
        )
        if forest_payload != self._last_forest_payload:
            self._last_forest_payload = forest_payload
            self._forest_panel.update_data(*forest_payload)

    def _apply_texts(self, state: FocusViewState, snapshot: PomodoroSnapshot) -> None:
        heading, subtitle, chip_text, tone = self._describe(state, snapshot)
        self._heading.set_texts(heading, subtitle)
        self._status_chip.set_state(chip_text, tone)

    @staticmethod
    def _describe(state: FocusViewState, snapshot: PomodoroSnapshot) -> tuple[str, str, str, str]:
        """(título, subtítulo, texto da pílula, tom) para o estado atual."""
        cycle = snapshot.phase_label if snapshot.enabled else ""

        if state.suspended:
            return (
                "Pausado automaticamente",
                "O sistema ficou suspenso. Seu tempo foi preservado — retome quando quiser.",
                "Pausado",
                "paused",
            )
        if state.is_stopped:
            if snapshot.enabled:
                c = snapshot.config
                return (
                    "Pronto para o Pomodoro",
                    f"{c.cycles_until_long_break} ciclos · foco {c.focus_minutes} min · pausa {c.short_break_minutes} min",
                    "Pronto para começar",
                    "idle",
                )
            return "Hora de focar!", "Concentre-se no que importa e evolua.", "Pronto para começar", "idle"
        if state.is_paused:
            return "Pausado", "Retome quando estiver pronto.", f"Pausado · {cycle}" if cycle else "Pausado", "paused"

        # rodando
        if state.is_focus_session:
            return (
                "Foco ativo",
                "Cada minuto de foco fortalece sua árvore.",
                cycle or "Modo Foco Ativo",
                "focus",
            )
        if snapshot.phase is PomodoroPhase.LONG_BREAK:
            return "Pausa longa", "Você completou o conjunto. Descanse bem.", "Pausa longa", "break"
        return "Hora da pausa", "Respire, alongue e volte com energia.", cycle or "Pausa curta", "break"