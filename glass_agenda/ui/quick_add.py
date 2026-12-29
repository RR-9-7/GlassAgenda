"""Minimalist bilingual Quick-Add task dialog (RU / EN)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tr
from ..models import AppConfig, Priority
from ..parser import get_file_sections
from ..queue_engine import resolve_source_files
from ..writer import add_task
from .icons import vector_icon

DIALOG_QSS = """
QDialog {
    background: #0D1017;
    color: #F2F4F8;
    font-family: "Inter", "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 12px;
}
QLabel {
    color: #9CA6B8;
    font-size: 11px;
}
QLabel#DialogTitle {
    color: #F4F6FA;
    font-size: 15px;
    font-weight: 600;
}
QLineEdit, QComboBox, QPlainTextEdit {
    background: #151A25;
    border: 1px solid rgba(255, 255, 255, 24);
    border-radius: 7px;
    padding: 6px 10px;
    color: #F2F4F8;
    font-size: 12px;
}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {
    border-color: rgba(215, 224, 242, 115);
}
QComboBox QAbstractItemView {
    background: #151A25;
    color: #F2F4F8;
    selection-background-color: rgba(255, 255, 255, 24);
    border: 1px solid rgba(255, 255, 255, 26);
}
QPushButton#PillBtn {
    background: rgba(255, 255, 255, 10);
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 7px;
    color: #C5CEDE;
    padding: 5px 10px;
    font-size: 11px;
    font-weight: 500;
}
QPushButton#PillBtn:hover {
    background: rgba(255, 255, 255, 20);
    color: #FFFFFF;
}
QPushButton#PillBtn[active="true"] {
    background: rgba(255, 255, 255, 28);
    border-color: rgba(255, 255, 255, 85);
    color: #FFFFFF;
}
QPushButton#PrimaryBtn {
    background: #E2E8F0;
    border: none;
    border-radius: 7px;
    color: #0D1017;
    font-weight: 600;
    padding: 7px 16px;
}
QPushButton#PrimaryBtn:hover {
    background: #FFFFFF;
}
QPushButton#SecondaryBtn {
    background: rgba(255, 255, 255, 10);
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 7px;
    color: #CBD5E1;
    padding: 7px 13px;
}
QPushButton#SecondaryBtn:hover {
    background: rgba(255, 255, 255, 20);
}
"""


class QuickAddDialog(QDialog):
    task_created = Signal()

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cfg = config
        self.lang = config.window.language
        self._selected_priority = Priority.HIGH
        self._target_files: list[tuple[str, str]] = []

        self.setWindowTitle(tr("qa_window", self.lang))
        self.setWindowFlags(Qt.Dialog | Qt.WindowStaysOnTopHint)
        self.setMinimumWidth(490)
        self.setStyleSheet(DIALOG_QSS)
        self._build_ui()
        self._populate_targets()

        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self._submit)
        QShortcut(QKeySequence("Ctrl+Enter"), self, activated=self._submit)

    def _build_ui(self) -> None:
        l = self.lang
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(9)

        hdr = QLabel(tr("qa_title", l), self)
        hdr.setObjectName("DialogTitle")
        root.addWidget(hdr)

        row_src = QHBoxLayout()
        row_src.setSpacing(8)

        col_f = QVBoxLayout()
        col_f.setSpacing(3)
        col_f.addWidget(QLabel(tr("qa_project", l), self))
        self._cmb_file = QComboBox(self)
        self._cmb_file.currentIndexChanged.connect(self._refresh_sections)
        col_f.addWidget(self._cmb_file)
        row_src.addLayout(col_f, 1)

        col_s = QVBoxLayout()
        col_s.setSpacing(3)
        col_s.addWidget(QLabel(tr("qa_section", l), self))
        self._cmb_section = QComboBox(self)
        self._cmb_section.setEditable(True)
        col_s.addWidget(self._cmb_section)
        row_src.addLayout(col_s, 1)

        root.addLayout(row_src)

        root.addWidget(QLabel(tr("qa_task", l), self))
        self._inp_title = QLineEdit(self)
        self._inp_title.setPlaceholderText(tr("qa_task_ph", l))
        self._inp_title.returnPressed.connect(self._submit)
        root.addWidget(self._inp_title)

        root.addWidget(QLabel(tr("qa_priority", l), self))
        prio_row = QHBoxLayout()
        prio_row.setSpacing(6)
        self._prio_btns: dict[Priority, QPushButton] = {}
        for prio, key in [
            (Priority.CRITICAL, "prio_critical"),
            (Priority.HIGH, "prio_high"),
            (Priority.MEDIUM, "prio_medium"),
            (Priority.LOW, "prio_low"),
        ]:
            b = QPushButton(tr(key, l), self)
            b.setObjectName("PillBtn")
            b.setIcon(vector_icon("dot", prio.color, 9, 1.0, 230))
            b.setIconSize(QSize(9, 9))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, p=prio: self._set_priority(p))
            self._prio_btns[prio] = b
            prio_row.addWidget(b)
        root.addLayout(prio_row)
        self._set_priority(Priority.HIGH)

        root.addWidget(QLabel(tr("qa_due", l), self))
        date_row = QHBoxLayout()
        date_row.setSpacing(5)
        for label, val in [
            (tr("qa_due_today", l), tr("qa_due_today_tok", l)),
            (tr("qa_due_tomorrow", l), tr("qa_due_tomorrow_tok", l)),
            (tr("qa_due_after", l), tr("qa_due_after_tok", l)),
            (tr("qa_due_none", l), ""),
        ]:
            b = QPushButton(label, self)
            b.setObjectName("PillBtn")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, v=val: self._inp_due.setText(v))
            date_row.addWidget(b)
        self._inp_due = QLineEdit(self)
        self._inp_due.setPlaceholderText(tr("qa_due_ph", l))
        date_row.addWidget(self._inp_due, 1)
        root.addLayout(date_row)

        root.addWidget(QLabel(tr("qa_steps", l), self))
        self._txt_steps = QPlainTextEdit(self)
        self._txt_steps.setPlaceholderText(tr("qa_steps_ph", l))
        self._txt_steps.setFixedHeight(78)
        root.addWidget(self._txt_steps)

        self._inp_note = QLineEdit(self)
        self._inp_note.setPlaceholderText(tr("qa_note_ph", l))
        root.addWidget(self._inp_note)

        sep = QFrame(self)
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: rgba(255,255,255,18);")
        root.addWidget(sep)

        btn_row = QHBoxLayout()
        hint = QLabel(tr("qa_hint", l), self)
        hint.setStyleSheet("color: #6B7280; font-size: 11px;")
        btn_row.addWidget(hint)
        btn_row.addStretch(1)

        btn_cancel = QPushButton(tr("qa_cancel", l), self)
        btn_cancel.setObjectName("SecondaryBtn")
        btn_cancel.setCursor(Qt.PointingHandCursor)
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        self._btn_save = QPushButton(tr("qa_add", l), self)
        self._btn_save.setObjectName("PrimaryBtn")
        self._btn_save.setCursor(Qt.PointingHandCursor)
        self._btn_save.clicked.connect(self._submit)
        btn_row.addWidget(self._btn_save)
        root.addLayout(btn_row)

        self._inp_title.setFocus()

    def _populate_targets(self) -> None:
        self._target_files.clear()
        self._cmb_file.clear()
        for src in self.cfg.sources:
            if not src.enabled:
                continue
            files = resolve_source_files(src)
            if not files and not src.is_folder and src.path:
                files = [Path(src.path)]
            for fp in files:
                label = f"{src.name} — {fp.name}" if src.is_folder else src.name
                self._target_files.append((label.strip(), str(fp)))
                self._cmb_file.addItem(vector_icon("dot", src.color, 9, 1.0, 230), label.strip())

        if not self._target_files:
            self._cmb_file.addItem(tr("qa_no_files", self.lang))
            self._btn_save.setEnabled(False)
        else:
            self._refresh_sections()

    def _refresh_sections(self) -> None:
        self._cmb_section.clear()
        idx = self._cmb_file.currentIndex()
        if idx < 0 or idx >= len(self._target_files):
            return
        fp = self._target_files[idx][1]
        for sec in get_file_sections(fp):
            self._cmb_section.addItem(sec)
        self._cmb_section.addItem(tr("qa_eof", self.lang))

    def _set_priority(self, prio: Priority) -> None:
        self._selected_priority = prio
        for p, btn in self._prio_btns.items():
            btn.setProperty("active", p == prio)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _submit(self) -> None:
        title = self._inp_title.text().strip()
        if not title or not self._target_files:
            self._inp_title.setFocus()
            return
        idx = self._cmb_file.currentIndex()
        if idx < 0 or idx >= len(self._target_files):
            return
        fp = self._target_files[idx][1]
        sec = self._cmb_section.currentText().strip()
        if sec == tr("qa_eof", self.lang):
            sec = ""
        steps = [
            ln.strip().lstrip("-*• ").strip()
            for ln in self._txt_steps.toPlainText().splitlines()
            if ln.strip()
        ]
        ok = add_task(
            file_path=fp,
            title=title,
            priority=self._selected_priority,
            due_token=self._inp_due.text().strip(),
            section_heading=sec,
            subtasks=steps,
            note=self._inp_note.text().strip(),
        )
        if ok:
            self.task_created.emit()
            self.accept()
