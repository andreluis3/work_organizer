from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class AppSettings:
    theme: str = "dark"
    accent: str = "blue"
    # Novo campo sempre ao FINAL: construtores antigos (posicionais ou por
    # nome) continuam válidos e recebem True por padrão.
    sound_enabled: bool = True


class SettingsStore:
    def __init__(self, path: Path | None = None):
        self.path = path or (Path(__file__).resolve().parent / "settings.json")

    def load(self) -> AppSettings:
        if not self.path.exists():
            return AppSettings()

        try:
            with self.path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, ValueError):
            return AppSettings()

        if not isinstance(data, dict):
            return AppSettings()

        return AppSettings(
            theme=data.get("theme", "dark"),
            accent=data.get("accent", "blue"),
            # Arquivo antigo (sem o campo) ou valor inválido -> True.
            sound_enabled=self._as_bool(data.get("sound_enabled"), default=True),
        )

    def save(self, settings: AppSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "theme": settings.theme,
            "accent": settings.accent,
            "sound_enabled": bool(settings.sound_enabled),
        }
        with self.path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=True, indent=2)

    @staticmethod
    def _as_bool(value: object, default: bool) -> bool:
        return value if isinstance(value, bool) else default