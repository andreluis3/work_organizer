# frontend/pyqt_ui/styles/fonts.py
"""
Carregamento das fontes do app e helpers de QFont.

- Inter: texto da interface da tela Focus (nesta sprint só a Focus a usa).
- IBM Plex Mono: exclusivamente os dígitos do relógio Split-Flap.

As fontes ficam em assets/fonts/ (licença OFL). Se algum arquivo faltar ou
não carregar, os helpers caem para Segoe UI / Consolas sem erro.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtGui import QFont, QFontDatabase

# frontend/pyqt_ui/styles/fonts.py -> styles -> pyqt_ui -> frontend -> raiz
FONTS_DIR = Path(__file__).resolve().parents[3] / "assets" / "fonts"

UI_FAMILIES = ["Inter", "Segoe UI", "Arial"]
MONO_FAMILIES = ["IBM Plex Mono", "Consolas", "Courier New"]

_loaded = False


def load_app_fonts() -> list[str]:
    """Registra todas as fontes de assets/fonts/. Idempotente.

    Retorna as famílias registradas (vazio se a pasta não existir).
    """
    global _loaded
    families: list[str] = []
    if not FONTS_DIR.is_dir():
        return families

    for path in sorted(FONTS_DIR.iterdir()):
        if path.suffix.lower() not in {".ttf", ".otf"}:
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id >= 0:
            for family in QFontDatabase.applicationFontFamilies(font_id):
                if family not in families:
                    families.append(family)
    _loaded = True
    return families


def _font(families: list[str], pixel_size: int, weight: QFont.Weight) -> QFont:
    font = QFont()
    font.setFamilies(families)
    font.setPixelSize(max(1, int(pixel_size)))
    font.setWeight(weight)
    return font


def ui_font(pixel_size: int = 13, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    return _font(UI_FAMILIES, pixel_size, weight)


def mono_font(pixel_size: int = 48, weight: QFont.Weight = QFont.Weight.Bold) -> QFont:
    return _font(MONO_FAMILIES, pixel_size, weight)