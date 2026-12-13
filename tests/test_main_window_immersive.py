from __future__ import annotations

import time

import pytest
from PyQt6.QtWidgets import QApplication, QWidget

from frontend.app_state import AppState
from frontend.config.settings import SettingsStore
from frontend.pyqt_ui.main_window import MainWindow
from frontend.pyqt_ui.pages.focus_page import FocusPage
from frontend.pyqt_ui.styles.fonts import load_app_fonts


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    load_app_fonts()
    return app


def pump(ms: int) -> None:
    end = time.time() + ms / 1000
    while time.time() < end:
        QApplication.processEvents()
        time.sleep(0.005)


@pytest.fixture
def window(qapp, repository, tmp_path):
    window = MainWindow(AppState(), SettingsStore(tmp_path / "settings.json"), controllers={})
    other = QWidget()
    focus = FocusPage(app_state=window.app_state, settings_store=window.settings_store)
    focus.view_model._audio.set_enabled(False)
    window.register_page("other", "Outra", other)
    window.register_page("focus", "Focus Time", focus)
    window.show_page("focus")
    window.show()
    pump(100)
    yield window, focus
    focus.stop_timer()
    window.close()


def test_imersivo_esconde_casco_sem_mexer_na_janela_e_devolve_os_limites(window):
    win, focus = window
    size_before = win.size()
    limits_before = (
        win.sidebar.minimumWidth(), win.sidebar.maximumWidth(),
        win.topbar.minimumHeight(), win.topbar.maximumHeight(),
    )
    stack_height_before = win.stack.height()

    focus.set_immersive(True)
    pump(700)
    assert win.is_immersive
    assert not win.sidebar.isVisible() and not win.topbar.isVisible()
    assert not focus._metrics_panel.isVisible() and not focus._forest_panel.isVisible()
    assert win.size() == size_before                       # janela intacta
    assert win.stack.height() > stack_height_before        # a área de páginas ganhou o espaço

    focus.set_immersive(False)
    pump(700)
    assert not win.is_immersive
    assert win.sidebar.isVisible() and win.topbar.isVisible()
    assert focus._metrics_panel.isVisible() and focus._forest_panel.isVisible()
    limits_after = (
        win.sidebar.minimumWidth(), win.sidebar.maximumWidth(),
        win.topbar.minimumHeight(), win.topbar.maximumHeight(),
    )
    assert limits_after == limits_before
    assert win.size() == size_before


def test_trocar_de_pagina_encerra_o_imersivo(window):
    win, focus = window
    focus.set_immersive(True)
    pump(600)
    win.show_page("other")
    pump(700)
    assert not win.is_immersive and not focus.is_immersive
    assert win.sidebar.isVisible() and win.topbar.isVisible()


def test_timer_continua_rodando_no_imersivo(window):
    win, focus = window
    focus.view_model.handle_primary_action()
    focus.set_immersive(True)
    pump(600)
    assert focus.view_model.get_current_state().is_running
    assert focus.view_model._timer.isActive()


def test_alternar_rapido_nao_deixa_casco_preso(window):
    win, focus = window
    limits_before = (win.sidebar.minimumWidth(), win.sidebar.maximumWidth())
    for _ in range(3):
        focus.set_immersive(True); pump(120)
        focus.set_immersive(False); pump(120)
    pump(800)
    assert win.sidebar.isVisible() and win.topbar.isVisible()
    assert (win.sidebar.minimumWidth(), win.sidebar.maximumWidth()) == limits_before


def test_esc_sai_do_modo_imersivo(window):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest

    win, focus = window
    win.activateWindow()
    focus.set_immersive(True)
    pump(600)
    QTest.keyClick(win, Qt.Key.Key_Escape)
    pump(700)
    assert not focus.is_immersive and not win.is_immersive
    assert win.sidebar.isVisible() and win.topbar.isVisible()