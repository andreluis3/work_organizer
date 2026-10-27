"""
Editor de Notes — rich text (WYSIWYG) sobre QTextEdit.

O conteúdo continua sendo salvo como **Markdown em texto simples** (o mesmo
formato das notas já existentes): ao carregar, o Markdown é convertido em
documento formatado; ao salvar, o documento volta a ser Markdown. Nada muda
no banco nem nos contratos (`set_content`, `get_content`, `content_changed`).

Suporta: títulos (H1-H3), negrito, itálico, código inline, links, listas com
marcadores, listas numeradas, checklists clicáveis, blocos de código, menu "/"
e atalhos Markdown ("# ", "- ", "1. ", "[] ").
"""

from __future__ import annotations

import re

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QKeySequence,
    QPalette,
    QShortcut,
    QTextBlock,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
    QTextListFormat,
)
from PyQt6.QtWidgets import (
    QFrame,
    QInputDialog,
    QListWidget,
    QListWidgetItem,
    QTextEdit,
    QVBoxLayout,
)

# Identidade visual global do Work Organizer
ACCENT = "#5B8DEF"
SURFACE = "#191D25"

BASE_POINT_SIZE = 12
HEADING_POINT_SIZES = {1: 24, 2: 19, 3: 15}
MONO_FAMILIES = ["JetBrains Mono", "Cascadia Mono", "Consolas", "Courier New", "monospace"]
LINE_SEPARATOR = "\u2028"

_P = QTextFormat.Property
_MARKER = QTextBlockFormat.MarkerType

# (comando, descrição, ação)
SLASH_COMMANDS = [
    ("/h1", "Título grande", "h1"),
    ("/h2", "Título médio", "h2"),
    ("/h3", "Título pequeno", "h3"),
    ("/todo", "Checklist", "check"),
    ("/list", "Lista com marcadores", "bullet"),
    ("/num", "Lista numerada", "number"),
    ("/code", "Bloco de código", "code"),
]

_LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_CODE_SPAN_RE = re.compile(r"(`[^`]*`)")
_ENTITY_RE = re.compile(r"(?<!\\)&(?=[#\w]+;)")
_RAW_LT_RE = re.compile(r"(?<!\\)<")


def _escape_raw_html(line: str) -> str:
    """Escapa '<' e entidades '&x;' fora de código inline.

    O importador Markdown trata HTML cru como marcação e descarta o trecho;
    em notas de texto puro, `<tag>` precisa continuar sendo texto.
    """
    parts = _CODE_SPAN_RE.split(line)
    for i, part in enumerate(parts):
        if i % 2 == 0:
            parts[i] = _ENTITY_RE.sub(r"\\&", _RAW_LT_RE.sub(r"\\<", part))
        else:
            # O exportador do Qt escapa '\\' e '<' até dentro de `código`; desfaz
            # isso para o texto não ganhar barras a cada ciclo salvar/abrir.
            parts[i] = re.sub(r"\\([\\<])", r"\1", part)
    return "".join(parts)


_MARKDOWN_SHORTCUTS = {
    "# ": ("heading", 1),
    "## ": ("heading", 2),
    "### ": ("heading", 3),
    "- ": ("list", "bullet"),
    "* ": ("list", "bullet"),
    "1. ": ("list", "number"),
    "[] ": ("list", "check"),
    "[ ] ": ("list", "check"),
}


def prepare_markdown(text: str) -> str:
    """Prepara texto de notas antigas para importação Markdown sem perder linhas.

    Em Markdown, linhas consecutivas viram um único parágrafo. Como as notas
    antigas eram texto puro (uma linha = uma linha), cada linha de texto vira
    seu próprio parágrafo. Blocos de código, títulos e itens de lista são
    preservados como estão.
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    in_fence = False
    prev: str | None = None

    for line in lines:
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            out.append(line)
            prev = "fence"
            continue
        if in_fence:
            out.append(line)
            prev = "code"
            continue
        if not line.strip():
            out.append(line)
            prev = None
            continue

        if _LIST_RE.match(line):
            kind = "list"
        elif line.lstrip().startswith("#"):
            kind = "head"
        else:
            kind = "text"

        line = _escape_raw_html(line)
        indented = line.startswith((" ", "\t"))
        need_blank = (prev == "text" and kind in ("text", "list")) or (
            prev == "list" and kind == "text" and not indented
        )
        if need_blank:
            out.append("")
        out.append(line)
        prev = kind

    return "\n".join(out)


class _SlashMenu(QFrame):
    def __init__(self, parent: QTextEdit) -> None:
        super().__init__(parent, Qt.WindowType.ToolTip)
        self.setObjectName("slashMenu")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.list_widget = QListWidget()
        self.list_widget.setObjectName("slashMenuList")
        for label, description, _action in SLASH_COMMANDS:
            self.list_widget.addItem(QListWidgetItem(f"{label}    {description}"))
        self.list_widget.setCurrentRow(0)
        self.list_widget.setFrameShape(QFrame.Shape.NoFrame)
        layout.addWidget(self.list_widget)

        self.setFixedWidth(260)
        self.setFixedHeight(len(SLASH_COMMANDS) * 30 + 16)


class NotesEditor(QTextEdit):
    content_changed = pyqtSignal(str)       # texto simples (tags/insight)
    edited = pyqtSignal()                   # o usuário alterou o documento
    format_state_changed = pyqtSignal()     # cursor/formatação mudou (toolbar)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("notesEditor")
        self.setAcceptRichText(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setPlaceholderText("Comece a escrever… digite / para ver os comandos")

        self._loading = False
        self._slash_start: int | None = None

        font = QFont(self.font())
        font.setPointSize(BASE_POINT_SIZE)
        self.setFont(font)
        self.document().setDefaultFont(font)
        self.document().setDocumentMargin(2)

        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Link, QColor(ACCENT))
        self.setPalette(palette)

        self._slash_menu = _SlashMenu(self)
        self._slash_menu.list_widget.itemClicked.connect(lambda _item: self._confirm_slash_selection())

        self.textChanged.connect(self._on_text_changed)
        self.cursorPositionChanged.connect(self.format_state_changed)
        self.currentCharFormatChanged.connect(lambda _fmt: self.format_state_changed.emit())

        self._install_shortcuts()
        self.viewport().setMouseTracking(True)

    # ------------------------------------------------------------------
    # API pública (contrato preservado)
    # ------------------------------------------------------------------

    def set_content(self, text: str) -> None:
        """Carrega Markdown no editor sem emitir sinais de edição."""
        self._loading = True
        try:
            doc = self.document()
            doc.setUndoRedoEnabled(False)
            self.setMarkdown(prepare_markdown(text or ""))
            self._normalize_document()
            doc.setUndoRedoEnabled(True)
            doc.clearUndoRedoStacks()
            doc.setModified(False)
            cursor = self.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.Start)
            self.setTextCursor(cursor)
            self.setCurrentCharFormat(self._plain_char_format())
        finally:
            self._loading = False
        self.format_state_changed.emit()

    def get_content(self) -> str:
        """Devolve o documento como Markdown (formato salvo no banco)."""
        return self.toMarkdown().strip("\n")

    # ------------------------------------------------------------------
    # Estado para a barra de ferramentas
    # ------------------------------------------------------------------

    def format_state(self) -> dict:
        cursor = self.textCursor()
        block = cursor.block()
        block_fmt = block.blockFormat()
        char_fmt = self.currentCharFormat()
        level = block_fmt.headingLevel()
        code_block = self._is_code_block(block_fmt)
        return {
            "bold": char_fmt.fontWeight() >= 600 and not level and not code_block,
            "italic": char_fmt.fontItalic(),
            "code": char_fmt.fontFixedPitch() and not code_block,
            "link": char_fmt.isAnchor(),
            "heading": level,
            "code_block": code_block,
            "list": self._list_kind(block),
        }

    # ------------------------------------------------------------------
    # Ações de formatação (usadas por toolbar, atalhos e menu "/")
    # ------------------------------------------------------------------

    def toggle_bold(self) -> None:
        fmt = QTextCharFormat()
        on = not self.format_state()["bold"]
        fmt.setFontWeight(QFont.Weight.Bold.value if on else QFont.Weight.Normal.value)
        self.mergeCurrentCharFormat(fmt)
        self.setFocus()

    def toggle_italic(self) -> None:
        fmt = QTextCharFormat()
        fmt.setFontItalic(not self.format_state()["italic"])
        self.mergeCurrentCharFormat(fmt)
        self.setFocus()

    def toggle_inline_code(self) -> None:
        on = not self.format_state()["code"]
        fmt = QTextCharFormat()
        fmt.setFontFixedPitch(on)
        fmt.setFontFamilies(MONO_FAMILIES if on else [self.font().family()])
        fmt.setBackground(QBrush(QColor(SURFACE)) if on else QBrush())
        self.mergeCurrentCharFormat(fmt)
        self.setFocus()

    def toggle_code(self) -> None:
        """Com seleção: código inline. Sem seleção: bloco de código."""
        if self.textCursor().hasSelection() and not self.format_state()["code_block"]:
            cursor = self.textCursor()
            same_block = self.document().findBlock(cursor.selectionStart()) == self.document().findBlock(
                cursor.selectionEnd()
            )
            if same_block:
                self.toggle_inline_code()
                return
        self.toggle_code_block()

    def toggle_link(self) -> None:
        cursor = self.textCursor()
        current_href = self.currentCharFormat().anchorHref() if self.currentCharFormat().isAnchor() else ""
        url, ok = QInputDialog.getText(
            self,
            "Link",
            "Endereço do link (deixe vazio para remover):",
            text=current_href or "https://",
        )
        self.setFocus()
        if not ok:
            return
        url = url.strip()
        if url in ("", "https://", "http://"):
            fmt = QTextCharFormat()
            fmt.setAnchor(False)
            fmt.setAnchorHref("")
            fmt.setFontUnderline(False)
            fmt.setForeground(self.palette().color(QPalette.ColorRole.Text))
            self.mergeCurrentCharFormat(fmt)
            return

        fmt = QTextCharFormat()
        fmt.setAnchor(True)
        fmt.setAnchorHref(url)
        fmt.setFontUnderline(True)
        fmt.setForeground(QColor(ACCENT))
        if cursor.hasSelection():
            cursor.mergeCharFormat(fmt)
        else:
            cursor.insertText(url, fmt)
            self.setTextCursor(cursor)
            self.setCurrentCharFormat(self._plain_char_format())

    def set_heading(self, level: int, toggle: bool = True) -> None:
        blocks = self._selected_blocks()
        current = blocks[0].blockFormat().headingLevel()
        target = 0 if (toggle and current == level) else level
        edit = QTextCursor(self.document())
        edit.beginEditBlock()
        for block in blocks:
            self._convert_block(block, target)
        edit.endEditBlock()
        self.setFocus()
        self.format_state_changed.emit()

    def toggle_list(self, kind: str) -> None:
        """kind: 'bullet' | 'number' | 'check'."""
        blocks = self._selected_blocks()
        same = self._list_kind(blocks[0]) == kind
        edit = QTextCursor(self.document())
        edit.beginEditBlock()

        if same:
            for block in blocks:
                self._reset_block(block)
        else:
            for block in blocks:
                if block.blockFormat().headingLevel() or self._is_code_block(block.blockFormat()):
                    self._reset_block(block)
                existing = block.textList()
                if existing is not None:
                    existing.remove(block)
            list_fmt = QTextListFormat()
            list_fmt.setStyle(
                QTextListFormat.Style.ListDecimal if kind == "number" else QTextListFormat.Style.ListDisc
            )
            list_fmt.setIndent(1)
            new_list = QTextCursor(blocks[0]).createList(list_fmt)
            for block in blocks[1:]:
                new_list.add(block)
            for block in blocks:
                cursor = QTextCursor(block)
                fmt = cursor.blockFormat()
                fmt.setMarker(_MARKER.Unchecked if kind == "check" else _MARKER.NoMarker)
                cursor.setBlockFormat(fmt)
                self._style_block(block)

        edit.endEditBlock()
        self.setFocus()
        self.format_state_changed.emit()

    def toggle_code_block(self) -> None:
        blocks = self._selected_blocks()
        edit = QTextCursor(self.document())
        edit.beginEditBlock()

        if self._is_code_block(blocks[0].blockFormat()):
            for block in blocks:
                self._reset_block(block)
        else:
            if len(blocks) > 1:
                cursor = QTextCursor(blocks[0])
                cursor.setPosition(blocks[-1].position() + blocks[-1].length() - 1, QTextCursor.MoveMode.KeepAnchor)
                text = cursor.selectedText().replace("\u2029", LINE_SEPARATOR)
                cursor.insertText(text)
                blocks = [cursor.block()]
            for block in blocks:
                self._reset_block(block)
                self._make_code_block(block)

        edit.endEditBlock()
        self.setFocus()
        self.format_state_changed.emit()

    # ------------------------------------------------------------------
    # Blocos: helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _is_code_block(fmt: QTextBlockFormat) -> bool:
        return fmt.hasProperty(_P.BlockCodeFence) or fmt.hasProperty(_P.BlockCodeLanguage)

    @staticmethod
    def _list_kind(block: QTextBlock) -> str | None:
        lst = block.textList()
        if lst is None:
            return None
        if block.blockFormat().marker() != _MARKER.NoMarker:
            return "check"
        if lst.format().style() == QTextListFormat.Style.ListDecimal:
            return "number"
        return "bullet"

    def _selected_blocks(self) -> list[QTextBlock]:
        cursor = self.textCursor()
        doc = self.document()
        first = doc.findBlock(cursor.selectionStart())
        last = doc.findBlock(cursor.selectionEnd())
        if cursor.hasSelection() and last != first and cursor.selectionEnd() == last.position():
            last = last.previous()
        blocks = []
        block = first
        while block.isValid():
            blocks.append(block)
            if block == last:
                break
            block = block.next()
        return blocks or [cursor.block()]

    def _plain_char_format(self) -> QTextCharFormat:
        fmt = QTextCharFormat()
        fmt.setFontPointSize(BASE_POINT_SIZE)
        fmt.setFontWeight(QFont.Weight.Normal.value)
        fmt.setFontFixedPitch(False)
        fmt.setFontFamilies([self.font().family()])
        return fmt

    def _heading_char_format(self, level: int) -> QTextCharFormat:
        fmt = self._plain_char_format()
        fmt.setFontPointSize(HEADING_POINT_SIZES[level])
        fmt.setFontWeight(QFont.Weight.Bold.value)
        return fmt

    @staticmethod
    def _body_size_format() -> QTextCharFormat:
        # Tamanho explícito: o texto do documento não depende do font-size do QSS global.
        fmt = QTextCharFormat()
        fmt.setFontPointSize(BASE_POINT_SIZE)
        return fmt

    def _code_char_format(self) -> QTextCharFormat:
        fmt = QTextCharFormat()
        fmt.setFontPointSize(BASE_POINT_SIZE - 1)
        fmt.setFontWeight(QFont.Weight.Normal.value)
        fmt.setFontFixedPitch(True)
        fmt.setFontFamilies(MONO_FAMILIES)
        return fmt

    def _style_block(self, block: QTextBlock) -> None:
        """Aplica espaçamento/tipografia de documento a um bloco (não altera o texto)."""
        cursor = QTextCursor(block)
        fmt = block.blockFormat()
        level = fmt.headingLevel()
        merge = QTextBlockFormat()
        char_fmt: QTextCharFormat | None = None

        if self._is_code_block(fmt):
            merge.setTopMargin(6)
            merge.setBottomMargin(14)
            merge.setBackground(QBrush(QColor(SURFACE)))
            char_fmt = self._code_char_format()
        elif level:
            merge.setTopMargin(18 if level == 1 else 14)
            merge.setBottomMargin(6)
            merge.setLineHeight(125.0, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
            char_fmt = self._heading_char_format(level)
        elif block.textList() is not None:
            merge.setTopMargin(0)
            merge.setBottomMargin(4)
            merge.setLineHeight(140.0, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
            char_fmt = self._body_size_format()
        else:
            merge.setTopMargin(0)
            merge.setBottomMargin(12)
            merge.setLineHeight(150.0, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
            char_fmt = self._body_size_format()

        cursor.mergeBlockFormat(merge)
        if char_fmt is not None:
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
            cursor.mergeCharFormat(char_fmt)
            cursor.clearSelection()
            cursor.mergeBlockCharFormat(char_fmt)

    def _normalize_document(self) -> None:
        doc = self.document()
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        block = doc.begin()
        while block.isValid():
            self._style_block(block)
            block = block.next()
        edit.endEditBlock()

    def _reset_block(self, block: QTextBlock) -> None:
        """Transforma o bloco em parágrafo simples (sem lista, título ou código)."""
        existing = block.textList()
        if existing is not None:
            existing.remove(block)

        cursor = QTextCursor(block)
        fmt = cursor.blockFormat()
        was_code = self._is_code_block(fmt)
        for prop in (_P.BlockCodeFence, _P.BlockCodeLanguage, _P.BlockNonBreakableLines, _P.BlockMarker):
            fmt.clearProperty(prop)
        fmt.clearBackground()
        fmt.setHeadingLevel(0)
        fmt.setIndent(0)
        fmt.setMarker(_MARKER.NoMarker)
        cursor.setBlockFormat(fmt)

        cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        plain = self._plain_char_format()
        cursor.mergeCharFormat(plain)
        if was_code:
            clear_bg = QTextCharFormat()
            clear_bg.setBackground(QBrush())
            cursor.mergeCharFormat(clear_bg)
        cursor.clearSelection()
        cursor.mergeBlockCharFormat(plain)
        self._style_block(block)

    def _convert_block(self, block: QTextBlock, level: int) -> None:
        self._reset_block(block)
        if level:
            cursor = QTextCursor(block)
            fmt = cursor.blockFormat()
            fmt.setHeadingLevel(level)
            cursor.setBlockFormat(fmt)
            self._style_block(block)

    def _make_code_block(self, block: QTextBlock) -> None:
        cursor = QTextCursor(block)
        fmt = cursor.blockFormat()
        fmt.setProperty(_P.BlockNonBreakableLines, True)
        fmt.setProperty(_P.BlockCodeFence, "`")
        fmt.setProperty(_P.BlockCodeLanguage, "")
        cursor.setBlockFormat(fmt)
        self._style_block(block)

    # ------------------------------------------------------------------
    # Eventos
    # ------------------------------------------------------------------

    def _on_text_changed(self) -> None:
        if self._loading:
            return
        self.content_changed.emit(self.toPlainText())
        self.edited.emit()

    def _install_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+B"), self, activated=self.toggle_bold)
        QShortcut(QKeySequence("Ctrl+I"), self, activated=self.toggle_italic)
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.toggle_link)
        QShortcut(QKeySequence("Ctrl+Shift+C"), self, activated=self.toggle_inline_code)

    def insertFromMimeData(self, source) -> None:
        # Cola sempre como texto simples: evita trazer estilos de páginas web.
        if source.hasText():
            self.insertPlainText(source.text())

    def _checkbox_block_at(self, pos) -> QTextBlock | None:
        block = self.cursorForPosition(pos).block()
        if not block.isValid() or block.blockFormat().marker() == _MARKER.NoMarker:
            return None
        rect = self.cursorRect(QTextCursor(block))
        if rect.left() - 34 <= pos.x() <= rect.left() - 2 and rect.top() - 2 <= pos.y() <= rect.bottom() + 2:
            return block
        return None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            block = self._checkbox_block_at(event.position().toPoint())
            if block is not None:
                cursor = QTextCursor(block)
                fmt = cursor.blockFormat()
                checked = fmt.marker() == _MARKER.Checked
                fmt.setMarker(_MARKER.Unchecked if checked else _MARKER.Checked)
                cursor.setBlockFormat(fmt)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        over = self._checkbox_block_at(event.position().toPoint()) is not None
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.IBeamCursor)
        super().mouseMoveEvent(event)

    def keyPressEvent(self, event) -> None:
        key = event.key()

        if self._slash_menu.isVisible():
            if key == Qt.Key.Key_Down:
                self._move_slash_selection(1)
                return
            if key == Qt.Key.Key_Up:
                self._move_slash_selection(-1)
                return
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._confirm_slash_selection()
                return
            if key == Qt.Key.Key_Escape:
                self._close_slash_menu()
                return

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            if self._handle_enter():
                return

        super().keyPressEvent(event)

        if key == Qt.Key.Key_Space and not (
            event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
        ):
            self._try_markdown_shortcut()

        if event.text() == "/" and self._can_open_slash():
            self._open_slash_menu()
        elif self._slash_menu.isVisible():
            self._close_slash_menu()

    def _handle_enter(self) -> bool:
        """Comportamento do Enter em blocos especiais. True = já tratado."""
        cursor = self.textCursor()
        if cursor.hasSelection():
            return False
        block = cursor.block()
        fmt = block.blockFormat()
        edit = QTextCursor(self.document())

        # Bloco de código: Enter insere quebra de linha dentro do mesmo bloco;
        # Enter numa linha vazia ao final sai do bloco.
        if self._is_code_block(fmt):
            edit.beginEditBlock()
            if cursor.atBlockEnd() and block.text().endswith(LINE_SEPARATOR):
                cursor.deletePreviousChar()
                cursor.insertBlock()
                self._reset_block(cursor.block())
            else:
                cursor.insertText(LINE_SEPARATOR)
            edit.endEditBlock()
            self.setTextCursor(cursor)
            return True

        # Item de lista vazio: sai da lista.
        if block.textList() is not None and block.text() == "":
            edit.beginEditBlock()
            self._reset_block(block)
            edit.endEditBlock()
            self.format_state_changed.emit()
            return True

        heading = fmt.headingLevel()
        was_checked = fmt.marker() == _MARKER.Checked
        at_end = cursor.atBlockEnd()
        edit.beginEditBlock()
        cursor.insertBlock()
        new_block = cursor.block()
        if heading and at_end:
            self._reset_block(new_block)
        elif was_checked:
            new_fmt = cursor.blockFormat()
            new_fmt.setMarker(_MARKER.Unchecked)
            cursor.setBlockFormat(new_fmt)
        edit.endEditBlock()
        self.setTextCursor(cursor)
        return True

    def _try_markdown_shortcut(self) -> None:
        cursor = self.textCursor()
        if cursor.hasSelection():
            return
        block = cursor.block()
        if self._is_code_block(block.blockFormat()):
            return
        prefix = block.text()[: cursor.positionInBlock()]
        action = _MARKDOWN_SHORTCUTS.get(prefix)
        if action is None:
            return
        kind, value = action
        if kind == "heading" and block.textList() is not None:
            return
        if kind == "list" and self._list_kind(block) == value:
            return

        edit = QTextCursor(self.document())
        edit.beginEditBlock()
        cursor.setPosition(block.position())
        cursor.setPosition(block.position() + len(prefix), QTextCursor.MoveMode.KeepAnchor)
        cursor.removeSelectedText()
        self.setTextCursor(cursor)
        if kind == "heading":
            self.set_heading(value, toggle=False)
        else:
            self.toggle_list(value)
        edit.endEditBlock()

    # ------------------------------------------------------------------
    # Menu slash
    # ------------------------------------------------------------------

    def _can_open_slash(self) -> bool:
        cursor = self.textCursor()
        if self._is_code_block(cursor.block().blockFormat()):
            return False
        before = cursor.block().text()[: cursor.positionInBlock() - 1]
        return before == "" or before.endswith(" ")

    def _open_slash_menu(self) -> None:
        self._slash_start = self.textCursor().position()
        global_pos = self.viewport().mapToGlobal(self.cursorRect().bottomLeft())
        self._slash_menu.move(global_pos)
        self._slash_menu.list_widget.setCurrentRow(0)
        self._slash_menu.show()

    def _close_slash_menu(self) -> None:
        self._slash_menu.hide()
        self._slash_start = None

    def _move_slash_selection(self, step: int) -> None:
        list_widget = self._slash_menu.list_widget
        list_widget.setCurrentRow((list_widget.currentRow() + step) % list_widget.count())

    def _confirm_slash_selection(self) -> None:
        if self._slash_start is None:
            self._close_slash_menu()
            return

        row = max(0, self._slash_menu.list_widget.currentRow())
        action = SLASH_COMMANDS[row][2]

        edit = QTextCursor(self.document())
        edit.beginEditBlock()
        cursor = self.textCursor()
        cursor.setPosition(self._slash_start - 1)
        cursor.setPosition(self._slash_start, QTextCursor.MoveMode.KeepAnchor)
        cursor.removeSelectedText()
        self.setTextCursor(cursor)
        self._close_slash_menu()

        if action in ("h1", "h2", "h3"):
            self.set_heading(int(action[1]), toggle=False)
        elif action == "code":
            if not self.format_state()["code_block"]:
                self.toggle_code_block()
        else:
            if self.format_state()["list"] != action:
                self.toggle_list(action)
        edit.endEditBlock()
        self.setFocus()