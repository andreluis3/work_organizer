from __future__ import annotations

import json
import time

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from backend.database.pomodoro_repository import OBS_SESSAO_COMPLETA, OBS_SESSAO_PARCIAL
from frontend.app_state import AppState
from frontend.config.settings import SettingsStore
from frontend.pyqt_ui.pages.focus_page import FocusPage
from frontend.pyqt_ui.styles.fonts import load_app_fonts
from frontend.pyqt_ui.styles.loader import load_stylesheet
from tests.conftest import rows


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    load_app_fonts()
    app.setStyleSheet(load_stylesheet())
    return app


def pump(app, ms: int) -> None:
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def wait_for(app, condition, timeout_ms: int = 5000) -> None:
    """Espera a condição em vez de dormir um tempo fixo (animações variam com a carga)."""
    end = time.time() + timeout_ms / 1000
    while time.time() < end and not condition():
        app.processEvents()
        time.sleep(0.005)


@pytest.fixture
def page(qapp, repository, clock, wall):
    page = FocusPage()
    service = page.view_model._controller._service
    service._clock, service._now = clock, wall          # tempo controlado pelo teste
    service._xp = None                                  # aqui só a tela; o XP tem testes próprios
    page.view_model._audio.set_enabled(False)           # sem som nos testes de tela
    page.resize(1005, 704)
    page.show()
    page.on_show()
    pump(qapp, 50)
    yield page
    page.stop_timer()
    page.close()


def passar(page, clock, wall, seconds: float, step: float = 0.25) -> None:
    elapsed = 0.0
    while elapsed < seconds - 1e-9:
        clock.advance(step); wall.advance(step)
        elapsed += step
        page.view_model._on_tick()


# ---------------------------------------------------------------- estrutura

def test_titulo_do_basepage_fica_escondido(page):
    assert not page.title_label.parentWidget().isVisible()


def test_estado_inicial(page):
    assert page._clock.text() == "25:00"
    assert page._controls._primary_caption.text() == "Iniciar"
    assert not page._controls._reset_button.isEnabled()
    assert not page._controls._finish_button.isEnabled()
    assert page._mode_selector.current_key == "free"
    assert not page._settings_popover.is_open


def test_painel_de_ecossistema_usa_progresso_acumulado(page, repository, qapp):
    # banco de teste vazio -> estágio 0 (muda), faltam 300 min
    assert page._forest_panel._stage_name.text() == "Muda"
    assert "Faltam 5h 00m" in page._forest_panel._milestone.text()


# ---------------------------------------------------------------- fluxo de foco

def test_iniciar_pausar_retomar(page, clock, wall, qapp):
    page._controls._primary_button.click()
    assert page.view_model.get_current_state().is_running
    assert page._controls._primary_caption.text() == "Pausar"
    passar(page, clock, wall, 5)
    assert page._clock.text() == "24:55"
    page._controls._primary_button.click()
    assert page._controls._primary_caption.text() == "Retomar"
    assert page._status_chip._label.text() == "Pausado"


def test_split_flap_so_vira_o_digito_que_mudou(page, clock, wall, qapp):
    page._controls._primary_button.click()
    wait_for(qapp, lambda: not any(d.is_flipping for d in page._clock._digits))
    passar(page, clock, wall, 1)                            # 25:00 -> 24:59: vários dígitos mudam
    wait_for(qapp, lambda: not any(d.is_flipping for d in page._clock._digits))
    passar(page, clock, wall, 1)                            # 24:59 -> 24:58: só o último muda
    flipping = [d.is_flipping for d in page._clock._digits]
    assert flipping == [False, False, False, True]
    wait_for(qapp, lambda: not any(d.is_flipping for d in page._clock._digits))
    assert not any(d.is_flipping for d in page._clock._digits)


def test_relogio_aceita_tres_digitos_de_minutos(page):
    page._clock.update_data("120:00", 0.0, False, False)
    assert page._clock.text() == "120:00"
    page._clock.update_data("99:59", 0.1, True, False)
    assert page._clock.text() == "99:59"


def test_seletor_de_modo_trava_durante_a_sessao(page):
    page._controls._primary_button.click()
    assert not page._mode_selector.isEnabled()
    assert not page._settings_popover._free_stepper.isEnabled()


def test_trocar_para_pomodoro_atualiza_titulo_e_popover(page, qapp):
    page._mode_selector._select(1)
    pump(qapp, 400)
    assert page.view_model.get_pomodoro_state().enabled
    assert page._heading._title.text() == "Pronto para o Pomodoro"
    assert page._settings_popover._stack.currentIndex() == 1


# ---------------------------------------------------------------- Reset / Finalizar

def test_reset_antes_de_um_minuto_descarta_sem_perguntar(page, clock, wall, db_path):
    page._controls._primary_button.click()
    passar(page, clock, wall, 30)
    page._controls._reset_button.click()
    assert not page._controls.is_confirming
    assert page.view_model.get_current_state().is_stopped
    assert rows(db_path) == []


def test_reset_depois_de_um_minuto_pede_confirmacao_inline(page, clock, wall, db_path, qapp):
    page._controls._primary_button.click()
    passar(page, clock, wall, 90)
    page._controls._reset_button.click()
    assert page._controls.is_confirming
    assert page.view_model.get_current_state().is_running        # nada aconteceu ainda

    page._on_escape()                                            # Esc cancela a pergunta
    assert not page._controls.is_confirming
    assert page.view_model.get_current_state().is_running

    page._controls._reset_button.click()
    page._controls._on_discard_confirmed()                       # "Descartar"
    assert page.view_model.get_current_state().is_stopped
    assert rows(db_path) == []


def test_finalizar_grava_parcial_e_dispara_feedback(page, clock, wall, db_path, qapp):
    page._controls._primary_button.click()
    passar(page, clock, wall, 5 * 60)
    assert page._controls._finish_button.isEnabled()
    page._controls._finish_button.click()
    pump(qapp, 50)
    assert rows(db_path) == [(5, OBS_SESSAO_PARCIAL)]
    assert page._particles.isVisible()                           # partículas discretas
    assert page._metrics_panel._today_card._number.value >= 0


def test_finalizar_desabilitado_na_pausa_de_descanso(page, clock, wall):
    page._mode_selector._select(1)
    page.view_model.update_pomodoro_config(1, 5, 15, 4)
    page._controls._primary_button.click()
    passar(page, clock, wall, 61)                                # foco acaba, pausa começa
    state = page.view_model.get_current_state()
    assert state.is_running and not state.is_focus_session
    assert not page._controls._finish_button.isEnabled()
    assert page._status_chip._label.text().startswith("Pausa curta")
    assert page._status_chip.property("tone") == "break"


# ---------------------------------------------------------------- métricas

def test_metricas_contam_de_zero_ate_o_valor_real(page, repository, db_path, qapp):
    from datetime import datetime
    inicio = datetime.now().replace(microsecond=0)
    for _ in range(3):
        repository.registrar_sessao(1, inicio, inicio, 25, OBS_SESSAO_COMPLETA)
    page.on_show()
    assert page._metrics_panel._sessions_card._number.value == 0  # recomeçou do zero
    wait_for(qapp, lambda: page._metrics_panel._sessions_card._value_label.text() == "3")
    wait_for(qapp, lambda: page._metrics_panel._total_card._value_label.text() == "1h 15m")
    assert page._metrics_panel._sessions_card._value_label.text() == "3"
    assert page._metrics_panel._today_card._value_label.text() == "3 sessões"
    assert page._metrics_panel._total_card._value_label.text() == "1h 15m"


# ---------------------------------------------------------------- configurações

def test_popover_abre_fecha_e_a_altura_acompanha_o_modo(page, qapp):
    popover = page._settings_popover
    page._settings_button.click()
    wait_for(qapp, lambda: popover.is_open and popover.isVisible())
    pump(qapp, 400)
    assert popover.is_open and popover.isVisible()
    altura_livre = popover.height()

    page._mode_selector._select(1)
    wait_for(qapp, lambda: popover.height() > altura_livre)
    assert popover.height() > altura_livre

    page._on_escape()
    wait_for(qapp, lambda: not popover.is_open and not popover.isVisible())
    assert not popover.is_open and not popover.isVisible()


def test_preferencia_de_som_vai_para_o_settings_json(qapp, repository, tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"theme": "dark", "accent": "blue"}), encoding="utf-8")
    state = AppState()
    page = FocusPage(app_state=state, settings_store=SettingsStore(path))
    try:
        page._settings_popover._sound_switch.click()
        assert state.sound_enabled is False
        assert json.loads(path.read_text(encoding="utf-8"))["sound_enabled"] is False
        assert page.view_model.sound_enabled is False
    finally:
        page.stop_timer()


# ---------------------------------------------------------------- árvore

def test_arvore_troca_de_estagio_com_transicao(page, qapp):
    panel = page._forest_panel
    panel.update_data(2, "Árvore madura", 1.0, None, None)
    assert panel._tree._growth < 1.0                              # crescimento gradual em curso
    pump(qapp, 1300)
    assert panel._tree._growth == 1.0 and panel._tree.stage == 2
    assert [c.property("stageState") for c in panel._chips] == ["done", "done", "current"]
    assert "Marco máximo" in panel._milestone.text()