from __future__ import annotations

import json

from frontend.app_state import AppState
from frontend.config.settings import AppSettings, SettingsStore


def test_arquivo_antigo_sem_sound_enabled_recebe_true(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"theme": "dark", "accent": "blue"}), encoding="utf-8")
    s = SettingsStore(path).load()
    assert (s.theme, s.accent, s.sound_enabled) == ("dark", "blue", True)


def test_ida_e_volta_preserva_tema_e_som(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    store.save(AppSettings(theme="light", accent="green", sound_enabled=False))
    s = store.load()
    assert (s.theme, s.accent, s.sound_enabled) == ("light", "green", False)


def test_valor_invalido_ou_arquivo_quebrado_vira_padrao(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"sound_enabled": "nao"}), encoding="utf-8")
    assert SettingsStore(path).load().sound_enabled is True
    path.write_text("{quebrado", encoding="utf-8")
    assert SettingsStore(path).load() == AppSettings()
    path.write_text("[1, 2]", encoding="utf-8")
    assert SettingsStore(path).load() == AppSettings()


def test_construtores_antigos_continuam_validos():
    assert AppSettings("dark", "blue").sound_enabled is True          # posicional, como no legado
    assert AppSettings(theme="dark", accent="blue").sound_enabled is True
    assert AppState(theme="dark").sound_enabled is True
    assert AppState("settings", True, "dark", False).notifications_enabled is False