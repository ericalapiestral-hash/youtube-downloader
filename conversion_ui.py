"""Connector dialog for selecting local files and their output formats."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

import conversion_tools
import file_convert


def output_label(source, target):
    group = file_convert.GROUPS[file_convert.extension(source)]
    if target in ('csv', 'tsv'):
        return f'{target.upper()} · 시트별'
    if target in file_convert.PDF_IMAGES:
        if group not in ('video', 'image'):
            return f'{target.upper()} · 페이지별'
    if target in file_convert.IMAGE_CODECS and (group == 'video' or file_convert.extension(source) == 'gif'):
        return f'{target.upper()} · 첫 프레임'
    return target.upper()


class ConversionDialog(QDialog):
    def __init__(self, parent, folder, tools, source=None):
        super().__init__(parent)
        self.setWindowTitle('Connector · 파일 형식 변환')
        self.resize(660, 420)
        self.setMinimumSize(500, 350)
        self.start_folder = folder
        self.tools = tools
        self.result_data = None

        layout = QVBoxLayout(self)
        actions = QHBoxLayout()
        add = QPushButton('파일 추가…')
        add.clicked.connect(self.browse)
        remove = QPushButton('선택 제거')
        remove.clicked.connect(self.remove)
        actions.addWidget(add)
        actions.addWidget(remove)
        actions.addStretch()
        layout.addLayout(actions)

        self.files = QTableWidget(0, 2)
        self.files.setHorizontalHeaderLabels(['원본 파일', '변환 형식'])
        self.files.verticalHeader().hide()
        self.files.verticalHeader().setDefaultSectionSize(38)
        self.files.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.files.setColumnWidth(1, 165)
        self.files.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.files.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.files.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        remove.setEnabled(False)
        self.files.itemSelectionChanged.connect(lambda: remove.setEnabled(bool(self.files.selectedItems())))
        layout.addWidget(self.files, 1)

        storage = QHBoxLayout()
        storage.addWidget(QLabel('저장 위치'))
        self.destination = QLineEdit()
        self.destination.setReadOnly(True)
        self.destination.setPlaceholderText('각 원본 파일의 폴더')
        storage.addWidget(self.destination, 1)
        folder_button = QPushButton('찾아보기…')
        folder_button.clicked.connect(self.choose_destination)
        storage.addWidget(folder_button)
        reset = QPushButton('원본 폴더')
        reset.clicked.connect(self.destination.clear)
        storage.addWidget(reset)
        layout.addLayout(storage)

        self.notice = QLabel()
        self.notice.setWordWrap(True)
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.notice)
        bottom = QHBoxLayout()
        bottom.addStretch()
        cancel = QPushButton('닫기')
        cancel.clicked.connect(self.reject)
        bottom.addWidget(cancel)
        self.convert_button = QPushButton('변환 시작', objectName='primary')
        self.convert_button.clicked.connect(self.submit)
        bottom.addWidget(self.convert_button)
        layout.addLayout(bottom)
        if source:
            self.add_paths([source])
        self.refresh()

    def entries(self):
        return [(self.files.item(row, 0).data(Qt.ItemDataRole.UserRole),
                 self.files.cellWidget(row, 1).currentData()) for row in range(self.files.rowCount())]

    def browse(self):
        extensions = ' '.join('*.' + ext for ext in file_convert.GROUPS)
        paths, _ = QFileDialog.getOpenFileNames(
            self, '변환할 파일 선택', self.start_folder, f'지원 파일 ({extensions});;모든 파일 (*)')
        self.add_paths(paths)

    def add_paths(self, paths):
        existing = {Path(path) for path, _ in self.entries()}
        unsupported = []
        for raw in paths:
            path = Path(raw).resolve()
            if path in existing:
                continue
            formats = file_convert.targets(path)
            if not formats:
                unsupported.append(path.name)
                continue
            self.start_folder = str(path.parent)
            row = self.files.rowCount()
            self.files.insertRow(row)
            item = QTableWidgetItem(path.name)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            self.files.setItem(row, 0, item)
            combo = QComboBox()
            combo.setAccessibleName(f'{path.name} 변환 형식')
            for target in formats:
                combo.addItem(output_label(path, target), target)
            self.files.setCellWidget(row, 1, combo)
            combo.currentIndexChanged.connect(self.refresh)
            existing.add(path)
        self.refresh()
        if unsupported:
            message = QMessageBox(QMessageBox.Icon.Warning, '지원 파일 확인',
                                  '지원하지 않는 파일 형식입니다.\n' + '\n'.join(unsupported), parent=self)
            message.setTextFormat(Qt.TextFormat.PlainText)
            message.exec()

    def remove(self):
        for row in sorted({index.row() for index in self.files.selectedIndexes()}, reverse=True):
            self.files.removeRow(row)
        self.refresh()

    def choose_destination(self):
        selected = QFileDialog.getExistingDirectory(self, '변환 파일 저장 폴더', self.destination.text() or self.start_folder)
        if selected:
            self.destination.setText(selected)

    def missing_tools(self):
        needed = {file_convert.backend(path) for path, _ in self.entries()}
        return [key for key in conversion_tools.TOOL_NAMES if key in needed and not self.tools[key]]

    def refresh(self):
        missing = self.missing_tools()
        if missing:
            names = ', '.join(conversion_tools.TOOL_NAMES[key] for key in missing)
            available = all(conversion_tools.can_install(key) for key in missing)
            if available:
                self.notice.setText(f'변환에 필요한 도구 · {names}')
            else:
                self.notice.setText(f'{names} 설치 후 변환 창을 다시 열어 주세요.')
        else:
            available = True
            self.notice.setText('파일 선택 후 각 행에서 저장할 형식을 고르세요.' if not self.files.rowCount() else '')
        self.convert_button.setText('도구 설치 후 변환' if missing and available else '변환 시작')
        self.convert_button.setEnabled(self.files.rowCount() > 0 and available)

    def submit(self):
        self.result_data = (self.entries(), self.destination.text(), self.missing_tools())
        self.accept()
