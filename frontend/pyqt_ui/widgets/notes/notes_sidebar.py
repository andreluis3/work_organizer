"""Sidebar de Notes: busca, "Nova nota" (com modelos), lista compacta com pin."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from frontend.pyqt_ui.viewmodels.notes_viewmodel import NoteListItem

try:  # modelos de nota já existem no projeto (notes/templates.py)
    from notes.templates import get_template_names
except ImportError:  # pragma: no cover
    def get_template_names() -> list[str]:
        return []

_TEMPLATE_LABELS = {"estudo": "Estudo", "codigo": "Código", "resumo": "Resumo"}


class _ElidedLabel(QLabel):
    """QLabel de uma linha que corta o texto com “…” em vez de alargar a linha."""

    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(parent)
        self._full_text = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(0)
        self.setToolTip(text)
        self._apply()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply()

    def _apply(self) -> None:
        width = max(self.width(), 10)
        super().setText(self.fontMetrics().elidedText(self._full_text, Qt.TextElideMode.ElideRight, width))


class _NoteRow(QFrame):
    selected = pyqtSignal(int)
    pin_toggled = pyqtSignal(int, bool)

    def __init__(self, item: NoteListItem, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("noteRow")
        self.item = item
        self._hovered = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 6, 8)
        layout.setSpacing(6)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title_label = _ElidedLabel(item.title or "Sem título")
        title_label.setObjectName("noteRowTitle")
        text_col.addWidget(title_label)

        date_label = QLabel(item.updated_label)
        date_label.setObjectName("noteRowDate")
        text_col.addWidget(date_label)
        layout.addLayout(text_col, stretch=1)

        self.pin_button = QPushButton()
        self.pin_button.setObjectName("pinButton")
        self.pin_button.setFixedSize(26, 26)
        self.pin_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pin_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pin_button.clicked.connect(lambda: self.pin_toggled.emit(item.id, not item.pinned))
        layout.addWidget(self.pin_button)
        self._refresh_pin()

    def _refresh_pin(self) -> None:
        pinned = bool(self.item.pinned)
        self.pin_button.setText("\u2605" if pinned else ("\u2606" if self._hovered else ""))
        self.pin_button.setEnabled(pinned or self._hovered)
        self.pin_button.setToolTip("Desafixar nota" if pinned else "Fixar no topo")
        self.pin_button.setProperty("pinned", "true" if pinned else "false")
        self.pin_button.style().unpolish(self.pin_button)
        self.pin_button.style().polish(self.pin_button)

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._refresh_pin()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._refresh_pin()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.item.id)

    def set_active(self, active: bool) -> None:
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)


class NotesSidebar(QFrame):
    search_changed = pyqtSignal(str)
    new_note_requested = pyqtSignal()
    new_note_with_template = pyqtSignal(str)
    note_selected = pyqtSignal(int)
    pin_toggled = pyqtSignal(int, bool)

    def __init__(self, parent=None, *, templates_enabled: bool = False) -> None:
        super().__init__(parent)
        self.setObjectName("notesSidebar")
        self.setFixedWidth(284)

        self._rows: dict[int, _NoteRow] = {}
        self._active_id: int | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 18, 16, 14)
        root.setSpacing(12)

        title = QLabel("Notas")
        title.setObjectName("notesSidebarTitle")
        root.addWidget(title)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("searchInput")
        self.search_input.setPlaceholderText("Buscar notas…")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.search_changed.emit)
        root.addWidget(self.search_input)

        actions = QHBoxLayout()
        actions.setSpacing(1)
        self.new_button = QPushButton("+  Nova nota")
        self.new_button.setObjectName("primaryButton")
        self.new_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_button.clicked.connect(self.new_note_requested.emit)
        actions.addWidget(self.new_button, stretch=1)

        self.templates_button: QPushButton | None = None
        names = get_template_names() if templates_enabled else []
        if names:
            self.templates_button = QPushButton("\u25BE")
            self.templates_button.setObjectName("newNoteMenuButton")
            self.templates_button.setToolTip("Nova nota a partir de um modelo")
            self.templates_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.templates_button.setFixedWidth(34)
            menu = QMenu(self.templates_button)
            blank = menu.addAction("Nota em branco")
            blank.triggered.connect(lambda: self.new_note_requested.emit())
            menu.addSeparator()
            for name in names:
                action = menu.addAction(f"Modelo: {_TEMPLATE_LABELS.get(name, name.capitalize())}")
                action.triggered.connect(lambda _checked=False, n=name: self.new_note_with_template.emit(n))
            self.templates_button.setMenu(menu)
            actions.addWidget(self.templates_button)
            self.new_button.setProperty("joined", "true")
        root.addLayout(actions)

        section = QHBoxLayout()
        section.setContentsMargins(2, 4, 2, 0)
        section_label = QLabel("Todas as notas")
        section_label.setObjectName("notesSectionLabel")
        section.addWidget(section_label)
        section.addStretch(1)
        self.count_label = QLabel("0")
        self.count_label.setObjectName("notesCountBadge")
        section.addWidget(self.count_label)
        root.addLayout(section)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("sectionScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._list_container = QWidget()
        self._list_container.setObjectName("notesListContainer")
        self._list_layout = QVBoxLayout(self._list_container)
        self._list_layout.setContentsMargins(0, 0, 4, 0)
        self._list_layout.setSpacing(2)
        self._list_layout.addStretch(1)

        self._scroll.setWidget(self._list_container)
        root.addWidget(self._scroll, stretch=1)

    def set_items(self, items: list[NoteListItem]) -> None:
        scroll_value = self._scroll.verticalScrollBar().value()

        while self._list_layout.count() > 1:
            entry = self._list_layout.takeAt(0)
            widget = entry.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._rows.clear()
        self.count_label.setText(str(len(items)))

        if not items:
            searching = bool(self.search_input.text().strip())
            empty = QLabel("Nenhuma nota encontrada." if searching else "Nenhuma nota ainda.\nClique em “Nova nota”.")
            empty.setObjectName("sectionEmptyHint")
            empty.setWordWrap(True)
            self._list_layout.insertWidget(0, empty)
            return

        for index, item in enumerate(items):
            row = _NoteRow(item)
            row.selected.connect(self.note_selected.emit)
            row.pin_toggled.connect(self.pin_toggled.emit)
            row.set_active(item.id == self._active_id)
            self._list_layout.insertWidget(index, row)
            self._rows[item.id] = row

        self._scroll.verticalScrollBar().setValue(scroll_value)

    def set_active_note(self, note_id: int | None) -> None:
        self._active_id = note_id
        for item_id, row in self._rows.items():
            row.set_active(item_id == note_id)