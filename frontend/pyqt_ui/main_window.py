# frontend/pyqt_ui/main_window.py
"""
Janela principal da aplicação PyQt6.

Monta o casco visual (Sidebar + TopBar + área de páginas) e o sistema de
navegação. Não contém regra de negócio: apenas orquestra qual página fica
visível no QStackedWidget.

Também hospeda os avisos flutuantes de XP ("+50 XP", "Subiu de nível!"),
que aparecem em qualquer página.

Modo imersivo: páginas que expõem o sinal `immersive_changed(bool)` (hoje, a
Focus) pedem para esconder o "casco" (sidebar + topbar). A janela só anima o
casco; o que a página mostra ou esconde por dentro é problema dela.
"""

from __future__ import annotations

from PyQt6.QtCore import QEasingCurve, QVariantAnimation, Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from frontend.app_state import AppState
from frontend.config.settings import SettingsStore
from frontend.pyqt_ui.viewmodels.xp_notifier import get_xp_notifier
from frontend.pyqt_ui.widgets.sidebar import Sidebar
from frontend.pyqt_ui.widgets.topbar import TopBar
from frontend.pyqt_ui.widgets.xp_toast import XpToastHost
from frontend.pyqt_ui.styles.loader import load_stylesheet

IMMERSIVE_DURATION_MS = 420


class MainWindow(QMainWindow):
    def __init__(
        self,
        app_state: AppState,
        settings_store: SettingsStore,
        controllers: dict,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.app_state = app_state
        self.settings_store = settings_store
        self.controllers = controllers

        self._page_indexes: dict[str, int] = {}
        self._page_labels: dict[str, str] = {}

        # Modo imersivo (sidebar + topbar escondidas).
        self._immersive = False
        self._chrome_progress = 0.0  # 0 = casco visível, 1 = escondido
        self._chrome_full_size: tuple[int, int] = (0, 0)  # (largura da sidebar, altura da topbar)
        self._chrome_limits: tuple[int, int, int, int] | None = None  # min/max originais
        self._chrome_animation: QVariantAnimation | None = None

        self.setWindowTitle("Organizador de Trabalho")
        self.resize(1240, 760)
        self.setMinimumSize(1100, 680)

        self._build_ui()
        self._apply_theme()

    # ------------------------------------------------------------------
    # Construção da UI
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)

        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.sidebar = Sidebar(start_collapsed=self.app_state.sidebar_collapsed)
        self.sidebar.navigation_requested.connect(self.show_page)
        self.sidebar.collapsed_changed.connect(self._on_sidebar_collapsed_changed)
        root_layout.addWidget(self.sidebar)

        right_column = QWidget()
        right_layout = QVBoxLayout(right_column)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self.topbar = TopBar()
        right_layout.addWidget(self.topbar)

        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        right_layout.addWidget(self.stack)

        root_layout.addWidget(right_column, stretch=1)

        empty_placeholder = QLabel("Selecione uma página no menu lateral.")
        empty_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_placeholder.setObjectName("emptyPlaceholder")
        self.stack.addWidget(empty_placeholder)

        # Avisos de XP por cima de qualquer página.
        self.toast_host = XpToastHost(central)
        notifier = get_xp_notifier()
        notifier.xp_gained.connect(self._on_xp_gained)
        notifier.level_up.connect(self._on_level_up)

    # ------------------------------------------------------------------
    # Sistema de navegação
    # ------------------------------------------------------------------

    def register_page(self, key: str, label: str, page: QWidget) -> None:
        index = self.stack.addWidget(page)
        self._page_indexes[key] = index
        self._page_labels[key] = label

        immersive_signal = getattr(page, "immersive_changed", None)
        if immersive_signal is not None:
            immersive_signal.connect(self.set_immersive)

    def show_page(self, key: str) -> None:
        index = self._page_indexes.get(key)
        if index is None:
            return

        # Trocar de página sempre devolve o casco (sidebar + topbar).
        if self._immersive:
            self.set_immersive(False)

        self.stack.setCurrentIndex(index)
        self.sidebar.set_active(key)
        self.topbar.set_title(self._page_labels.get(key, key.title()))
        self.app_state.current_screen = key

        page = self.stack.widget(index)
        on_show = getattr(page, "on_show", None)
        if callable(on_show):
            on_show()

    def _on_sidebar_collapsed_changed(self, collapsed: bool) -> None:
        self.app_state.sidebar_collapsed = collapsed

    # ------------------------------------------------------------------
    # Modo imersivo
    # ------------------------------------------------------------------

    @property
    def is_immersive(self) -> bool:
        return self._immersive

    def set_immersive(self, enabled: bool) -> None:
        """Esconde (ou devolve) sidebar e topbar, com animação.

        Não maximiza nem muda o tamanho da janela: a área de páginas é que
        cresce para ocupar o espaço liberado.
        """
        if enabled == self._immersive:
            return
        self._immersive = enabled

        sidebar, topbar = self.sidebar, self.topbar

        if self._chrome_animation is not None:
            self._chrome_animation.stop()
            self._chrome_animation.deleteLater()
            self._chrome_animation = None

        if enabled:
            if self._chrome_limits is None:  # primeira entrada (ou entrada após terminar a saída)
                self._chrome_limits = (
                    sidebar.minimumWidth(),
                    sidebar.maximumWidth(),
                    topbar.minimumHeight(),
                    topbar.maximumHeight(),
                )
                self._chrome_full_size = (sidebar.width(), topbar.height())
                self._chrome_progress = 0.0
            sidebar.setMinimumWidth(0)
            topbar.setMinimumHeight(0)
        else:
            sidebar.setVisible(True)
            topbar.setVisible(True)
            sidebar.setMinimumWidth(0)
            topbar.setMinimumHeight(0)

        self._apply_chrome_progress(self._chrome_progress)

        animation = QVariantAnimation(self)
        animation.setDuration(IMMERSIVE_DURATION_MS)
        animation.setStartValue(float(self._chrome_progress))
        animation.setEndValue(1.0 if enabled else 0.0)
        animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        animation.valueChanged.connect(lambda value: self._apply_chrome_progress(float(value)))
        animation.finished.connect(self._on_chrome_animation_finished)
        self._chrome_animation = animation
        animation.start()

    def _apply_chrome_progress(self, progress: float) -> None:
        self._chrome_progress = progress
        full_width, full_height = self._chrome_full_size
        self.sidebar.setMaximumWidth(max(0, round(full_width * (1.0 - progress))))
        self.topbar.setMaximumHeight(max(0, round(full_height * (1.0 - progress))))

    def _on_chrome_animation_finished(self) -> None:
        if self._immersive:
            self.sidebar.setVisible(False)
            self.topbar.setVisible(False)
            return

        # Saída concluída: devolve exatamente os limites originais dos widgets.
        if self._chrome_limits is not None:
            min_w, max_w, min_h, max_h = self._chrome_limits
            self.sidebar.setMinimumWidth(min_w)
            self.sidebar.setMaximumWidth(max_w)
            self.topbar.setMinimumHeight(min_h)
            self.topbar.setMaximumHeight(max_h)
        self._chrome_limits = None
        self._chrome_progress = 0.0

    # ------------------------------------------------------------------
    # Avisos de XP
    # ------------------------------------------------------------------

    def _on_xp_gained(self, result) -> None:
        if self.app_state.notifications_enabled:
            self.toast_host.show_xp(result)

    def _on_level_up(self, result) -> None:
        if self.app_state.notifications_enabled:
            self.toast_host.show_level_up(result)

    def _apply_theme(self) -> None:
        self.setStyleSheet(load_stylesheet())