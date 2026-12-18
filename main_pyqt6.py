from __future__ import annotations

import logging
import sys

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

from backend.controllers.task_controller import TaskController
from frontend.app_state import AppState
from frontend.config.settings import SettingsStore
from frontend.pyqt_ui.main_window import MainWindow
from frontend.pyqt_ui.pages.agenda_page import AgendaPage
from frontend.pyqt_ui.pages.base_page import BasePage
from frontend.pyqt_ui.pages.dashboard_page import DashboardPage
from frontend.pyqt_ui.pages.tasks_page import TasksPage
from frontend.pyqt_ui.pages.notes_page import NotesPage
from frontend.pyqt_ui.pages.focus_page import FocusPage
from frontend.pyqt_ui.pages.evolution_page import EvolutionPage
from frontend.pyqt_ui.styles.fonts import load_app_fonts
from backend.database.bootstrap import preparar_banco


# Páginas ainda sem implementação (a Focus agora é real e é registrada abaixo).
PLACEHOLDER_PAGES = [
    ("settings", "Configurações"),
]

def _configure_app_style(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    # Inter / IBM Plex Mono (assets/fonts). Se faltarem, a tela Focus cai para
    # Segoe UI / Consolas sem erro. Só a Focus usa essas fontes por enquanto.
    if not load_app_fonts():
        logging.getLogger(__name__).warning("Fontes de assets/fonts não encontradas; usando as do sistema.")



def _build_controllers() -> dict:
    return {
        "task_controller": TaskController(),
    }


def _register_pages(window: MainWindow) -> None:
    for key, label in PLACEHOLDER_PAGES:
        page = BasePage()
        page.set_title(label)
        window.register_page(key, label, page)

    window.register_page("agenda", "Agenda", AgendaPage())
    dashboard = DashboardPage()
    window.register_page("dashboard", "Dashboard", dashboard)
    window.register_page("tasks", "Tasks", TasksPage())
    window.register_page("notes", "Notes", NotesPage())
    window.register_page("evolution", "XP & Evolução", EvolutionPage())
    dashboard.evolution_requested.connect(lambda: window.show_page("evolution"))
    window.register_page(
        "focus",
        "Focus Time",
        FocusPage(app_state=window.app_state, settings_store=window.settings_store),
    )

def main() -> int:
    preparar_banco()
    app = QApplication(sys.argv)
    _configure_app_style(app)

    settings_store = SettingsStore()
    settings = settings_store.load()

    app_state = AppState(theme=settings.theme, sound_enabled=settings.sound_enabled)

    controllers = _build_controllers()

    window = MainWindow(
        app_state=app_state,
        settings_store=settings_store,
        controllers=controllers,
    )

    _register_pages(window)
    window.show_page("dashboard")
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())