"""Retro Modern: a Qt desktop interface for the existing download engine."""
import base64
from contextlib import contextmanager
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QFont, QPixmap, QDesktopServices, QIcon, QPainter, QColor, QPen, QShortcut, QKeySequence, QImage, QBrush
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QLineEdit, QPushButton,
    QComboBox, QCheckBox, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QPlainTextEdit,
    QProgressBar, QFileDialog, QMessageBox, QStyle, QSizePolicy, QScrollArea, QDialog, QTabWidget, QSpinBox, QFormLayout, QMenu
)
import youtube_downloader as engine
import updater
import turbo
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor
import update_service
import download_queue
import lossless
import connector_icon
import thumbnail_support
import media_edit
import media_preview
import conversion_tools
import file_convert
from conversion_ui import ConversionDialog
from editor_ui import EditorDialog
from studio_ui import StudioDialog
import studio_model
import subtitle_model
from subtitle_ui import SubtitleDialog
import tempfile

from retro_theme import stylesheet, platform_icon, DARK, LIGHT

def app_icon():
    pix=QPixmap()
    if not pix.loadFromData(connector_icon.PNG):raise RuntimeError('Connector icon load failed')
    return QIcon(pix)

def brand_mark(dark):
    # Convert the approved black-and-white icon into a transparent header mark.
    source=QImage.fromData(connector_icon.PNG).convertToFormat(QImage.Format.Format_ARGB32)
    if source.isNull():return app_icon().pixmap(44,44)
    bounds=[source.width(),source.height(),-1,-1]
    color=QColor('#F4F4F5' if dark else '#1B1C20')
    for y in range(source.height()):
        for x in range(source.width()):
            p=source.pixelColor(x,y)
            a=max(0,min(255,int((p.red()-30)*255/210)))
            if a>128:
                bounds=[min(bounds[0],x),min(bounds[1],y),max(bounds[2],x),max(bounds[3],y)]
            source.setPixelColor(x,y,QColor(color.red(),color.green(),color.blue(),a))
    if bounds[2]<bounds[0]:return app_icon().pixmap(44,44)
    mark=source.copy(bounds[0],bounds[1],bounds[2]-bounds[0]+1,bounds[3]-bounds[1]+1)
    return QPixmap.fromImage(mark).scaled(44,44,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)

def hamburger_icon(dark):
    pix=QPixmap(24,24);pix.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pix);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen=QPen(QColor('#F4F4F5' if dark else '#1B1C20'),2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap);painter.setPen(pen)
    for y in (6,12,18):painter.drawLine(4,y,20,y)
    painter.end();return QIcon(pix)

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.events=queue.Queue(); self.busy=False; self.cancel=threading.Event(); self.proc=None; self.jobs=[]; self.preview_key=None; self.allow_close=False; self.metadata=None; self.job_progress={}; self.completed_files={}; self.shortcuts=[]; self.tools_dialog=None; self.editor_open=False; self.checking_update=False; self.pending_update=None; self.update_prompt=False; self.engine_checked=False; self.active_procs=set(); self.proc_lock=threading.Lock(); self.speed_history={}; self.aria_attempted=False
        self.single_transfer_until = {}
        self.engine_lock = threading.Lock()
        self.lookup = media_preview.Lookup(self.emit, self.engine_lock, self.kill, self.try_engine_update)
        self.last_preview_text = ''
        self.preview_expires = 0
        self.batch = None
        self.completed_count = 0
        self.rate_limited = threading.Event()
        try: self.cfg=json.loads(engine.CONFIG.read_text(encoding='utf-8'))
        except (OSError,ValueError): self.cfg={}
        if not isinstance(self.cfg,dict): self.cfg={}
        saved=self.cfg.get('speed_history',{})
        if isinstance(saved,dict):
            for host,item in list(saved.items())[-100:]:
                if isinstance(host,str) and isinstance(item,dict) and isinstance(item.get('n'),int) and 1<=item['n']<=32 and isinstance(item.get('avg'),(int,float)) and 0<=item['avg']<=1e10:self.speed_history[host]=item
        self.setWindowTitle('Connector'); self.setWindowIcon(app_icon()); self.setMinimumSize(720,480); screen=QApplication.primaryScreen().availableGeometry(); self.resize(min(1120,screen.width()-24),min(900,screen.height()-72))
        self.actions=[];self.brand_marks={};self.preview_original=QPixmap()
        central=QWidget(); self.setCentralWidget(central)
        root=QVBoxLayout(central); root.setContentsMargins(0,0,0,0); root.setSpacing(0)
        self.scroll=QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        root.addWidget(self.scroll,1)
        content=QWidget(); self.scroll.setWidget(content)
        outer=QVBoxLayout(content); outer.setContentsMargins(20,4,20,20); outer.setSpacing(16)
        banner=QFrame(objectName='banner'); h=QHBoxLayout(banner); h.setContentsMargins(20,18,20,18); h.setSpacing(16)
        self.menu_btn=QPushButton(objectName='hamburger');self.menu_btn.setFixedSize(44,44);self.menu_btn.setIconSize(QSize(24,24));self.menu_btn.setToolTip('작업 공간 및 메뉴 (Alt+M)');self.menu_btn.setAccessibleName('작업 공간 메뉴');h.addWidget(self.menu_btn)
        self.brand_icon=QLabel(alignment=Qt.AlignmentFlag.AlignCenter);self.brand_icon.setFixedSize(56,56);h.addWidget(self.brand_icon)
        brand=QVBoxLayout(); brand.setSpacing(4)
        brand.addWidget(QLabel('Connector',objectName='brand')); brand.addWidget(QLabel('영상 추출  /  EXTRACT',objectName='subtitle')); h.addLayout(brand,1)
        h.addWidget(QLabel('v'+engine.VERSION+'\nMONO EDITION',objectName='version',alignment=Qt.AlignmentFlag.AlignRight))
        header=QWidget();header_layout=QVBoxLayout(header);header_layout.setContentsMargins(20,16,20,8);header_layout.addWidget(banner);root.insertWidget(0,header)
        self.top_layout=QHBoxLayout(); self.top_layout.setSpacing(16); outer.addLayout(self.top_layout)
        self.form=QGroupBox('다운로드 설정'); g=QGridLayout(self.form); g.setContentsMargins(16,22,16,16); g.setHorizontalSpacing(8); g.setVerticalSpacing(8)
        g.setColumnMinimumWidth(0,76); g.setColumnStretch(1,1); g.setColumnStretch(3,1)
        self.url=QLineEdit(); self.url.setPlaceholderText('영상 / 다시보기 / 클립 URL'); self.url.setClearButtonEnabled(True)
        self.url.setMinimumWidth(0)
        self.platform=QLabel('플랫폼: —',objectName='muted')
        self.platform.setMinimumHeight(20)
        g.addWidget(QLabel('영상 URL'),0,0); g.addWidget(self.url,0,1,1,3); g.addWidget(self.button('붙여넣기',self.paste),0,4)
        g.addWidget(self.platform,1,1,1,4)
        self.kind=QComboBox(); self.kind.addItems(['MP4','MP3','M4A','WAV',thumbnail_support.KIND]); self.kind.setCurrentText(self.cfg.get('kind','MP4'))
        self.quality=QComboBox(); self.quality.addItems(['최고 화질','2160p','1440p','1080p','720p','480p','360p']); self.quality.setCurrentText(self.cfg.get('quality','1080p'))
        g.addWidget(QLabel('파일 형식'),2,0); g.addWidget(self.kind,2,1); g.addWidget(QLabel('화질'),2,2); g.addWidget(self.quality,2,3,1,2)
        self.folder=QLineEdit(str(self.cfg.get('folder',Path.home()/'Downloads'))); self.folder.setMinimumWidth(0)
        g.addWidget(QLabel('저장 폴더'),3,0); g.addWidget(self.folder,3,1,1,3); g.addWidget(self.button('찾아보기…',self.browse),3,4)
        for widget in (self.url,self.kind,self.quality,self.folder):
            widget.setMinimumHeight(36); widget.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        preset=QHBoxLayout(); preset.setSpacing(8)
        for name,k,q in [('최고 화질','MP4','최고 화질'),('빠른 저장','MP4','720p'),('음원만','MP3','1080p')]:
            preset.addWidget(self.button(name,lambda checked=False,k=k,q=q:self.preset(k,q)),1)
        g.addWidget(QLabel('프리셋'),4,0); g.addLayout(preset,4,1,1,4)
        command=QHBoxLayout(); command.setSpacing(8)
        command.addWidget(self.button('영상 정보',lambda:self.preview()),1)
        self.add_btn=self.button('＋ 대기열 추가',self.add); self.add_btn.setObjectName('secondary'); command.addWidget(self.add_btn,1)
        command.addWidget(self.button('폴더 열기',self.open_folder),1); g.addLayout(command,5,0,1,5)
        self.with_thumbnail=QCheckBox('영상·음원과 썸네일 함께 저장');self.with_thumbnail.setChecked(bool(self.cfg.get('with_thumbnail',False)));g.addWidget(self.with_thumbnail,6,0,1,5)
        self.top_layout.addWidget(self.form,6)
        self.preview_panel=QGroupBox('미리보기'); p=QVBoxLayout(self.preview_panel); p.setContentsMargins(16,22,16,16); p.setSpacing(8)
        self.thumb=QLabel('미리보기',objectName='thumbnail',alignment=Qt.AlignmentFlag.AlignCenter); self.thumb.setMinimumHeight(120); self.thumb.setMaximumHeight(184); self.thumb.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Expanding); p.addWidget(self.thumb,1)
        self.title=QLabel('URL을 입력하세요.'); self.title.setTextFormat(Qt.TextFormat.PlainText); self.title.setWordWrap(True); self.title.setMinimumHeight(36); self.title.setMaximumHeight(66); self.title.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred); p.addWidget(self.title)
        self.info=QLabel('재생시간 —  |  용량 —',objectName='muted'); self.info.setWordWrap(True); self.info.setMinimumHeight(36); p.addWidget(self.info);p.addWidget(self.button('썸네일만 저장',self.thumbnail_only)); self.top_layout.addWidget(self.preview_panel,4)
        qbox=QGroupBox('다운로드 대기열'); ql=QVBoxLayout(qbox); ql.setContentsMargins(16,22,16,16); ql.setSpacing(8)
        self.table=QTableWidget(0,5); self.table.setHorizontalHeaderLabels(['영상 제목 / 플랫폼','형식','화질','진행률','상태']); self.table.verticalHeader().hide(); self.table.verticalHeader().setDefaultSectionSize(38); self.table.horizontalHeader().setMinimumHeight(36);self.table.setShowGrid(False);self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        for i,width in ((1,104),(2,84),(3,96),(4,100)):
            self.table.horizontalHeader().setSectionResizeMode(i,QHeaderView.ResizeMode.Fixed);self.table.setColumnWidth(i,width)
        self.table.setMinimumHeight(136); ql.addWidget(self.table,1)
        row=QHBoxLayout(); row.setSpacing(8)
        row.addWidget(self.button('↑ 위로',lambda:self.move(-1))); row.addWidget(self.button('↓ 아래로',lambda:self.move(1))); row.addWidget(self.button('선택 삭제',self.remove)); row.addWidget(self.button('완료 정리',self.clear_completed)); row.addStretch()
        self.count=QLabel('전체 0개 · 완료 0개',objectName='muted'); row.addWidget(self.count); ql.addLayout(row)
        row2=QHBoxLayout(); row2.setSpacing(8)
        row2.addWidget(self.button('실패 항목 재시도',self.retry_failed)); row2.addWidget(self.button('완료 파일 실행',self.open_completed,False)); row2.addStretch(); ql.addLayout(row2)
        self.table.cellDoubleClicked.connect(lambda *_:self.open_completed()); outer.addWidget(qbox,2)
        work=QGroupBox('전송 상태'); w=QVBoxLayout(work); w.setContentsMargins(16,22,16,16); w.setSpacing(8)
        progress=QHBoxLayout(); self.phase=QLabel('다운로드 준비 완료',objectName='phase'); progress.addWidget(self.phase,1); self.transfer=QLabel('속도 —  |  남은 시간 —',objectName='muted'); self.transfer.setWordWrap(True); progress.addWidget(self.transfer,1); w.addLayout(progress)
        self.bar=QProgressBar(); self.bar.setRange(0,100); self.bar.setValue(0); self.bar.setMinimumHeight(22); self.bar.setFormat('%p%'); w.addWidget(self.bar)
        self.log=QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumBlockCount(1200); self.log.setFont(QFont('Consolas',10)); self.log.setMinimumHeight(76); self.log.setMaximumHeight(160); self.log.setPlaceholderText('시스템 로그가 여기에 표시됩니다.'); w.addWidget(self.log);self.log.setVisible(bool(self.cfg.get('show_log',False)))
        outer.addWidget(work,1)
        self.command_bar=QFrame(objectName='commandBar');footer=QHBoxLayout(self.command_bar);footer.setContentsMargins(16,10,16,10);footer.setSpacing(8); self.start_btn=self.button('▶ 다운로드 시작',self.start); self.start_btn.setObjectName('primary'); self.start_btn.setMinimumHeight(40); footer.addWidget(self.start_btn,2)
        self.stop_btn=self.button('■ 취소',self.stop,False); self.stop_btn.setEnabled(False); self.stop_btn.setMinimumHeight(40); footer.addWidget(self.stop_btn)
        footer.addStretch(); self.log_btn=self.button('로그',self.toggle_log,False);footer.addWidget(self.log_btn); footer.addWidget(self.button('설정',self.settings,False)); footer.addWidget(self.button('업데이트',lambda:self.check_update(False),False)); root.addWidget(self.command_bar)
        status=QFrame(objectName='status'); sl=QHBoxLayout(status); sl.setContentsMargins(16,8,16,8); sl.setSpacing(16)
        self.status=QLabel('●  준비 완료'); sl.addWidget(self.status,1); self.tools=QLabel(); sl.addWidget(self.tools)
        self.auto=QCheckBox('자동 업데이트'); self.auto.setChecked(bool(self.cfg.get('auto',True))); self.auto_enabled=self.auto.isChecked(); sl.addWidget(self.auto)
        self.dark=QCheckBox('다크 모드'); self.dark.setChecked(bool(self.cfg.get('retro_dark',True))); sl.addWidget(self.dark); root.addWidget(status)
        self.auto.toggled.connect(self.set_auto_enabled); self.auto.toggled.connect(self.persist_preferences)
        self.workspace_menu=QMenu(self.menu_btn);self.workspace_menu.setObjectName('workspaceMenu');self.workspace_menu.setMinimumWidth(244)
        self.extract_action=self.workspace_menu.addAction('영상 추출  /  Extract',self.focus_url)
        self.extract_action.setCheckable(True);self.extract_action.setChecked(True)
        self.studio_action=self.workspace_menu.addAction('영상 편집  /  Studio',lambda:self.edit_media())
        self.subtitle_action=self.workspace_menu.addAction('자막 편집  /  Subtitle',self.edit_subtitles)
        self.workspace_menu.addSeparator()
        self.quick_action=self.workspace_menu.addAction('빠른 자르기 / 변환',lambda:self.edit_media(True))
        self.convert_action=self.workspace_menu.addAction('파일 형식 변환…', self.convert_local_files)
        self.compress_action=self.workspace_menu.addAction('영상 무손실 압축…',self.compress_media)
        self.workspace_menu.addAction('저장 폴더 열기',self.open_folder)
        self.workspace_menu.addAction('로그 보기',self.toggle_log)
        self.workspace_menu.addSeparator()
        tools=self.workspace_menu.addMenu('도구 및 설정')
        tools.addAction('도구 및 설정 관리',self.settings)
        tools.addAction('필수 도구 설치',self.install_tools)
        tools.addAction('엔진 업데이트',self.update_engine)
        tools.addAction('프로그램 업데이트',lambda:self.check_update(False))
        self.workspace_menu.addAction('테마 전환',lambda:self.dark.toggle())
        helpmenu=self.workspace_menu.addMenu('도움말')
        helpmenu.addAction('GitHub Releases',lambda:webbrowser.open('https://github.com/'+engine.REPO+'/releases'))
        helpmenu.addAction('정보 및 단축키',self.help)
        self.workspace_menu.addSeparator();self.workspace_menu.addAction('종료',self.close)
        self.workspace_menu.aboutToShow.connect(self.prepare_workspace_menu)
        self.menu_btn.setMenu(self.workspace_menu)
        for seq,fn in [('Alt+M',self.menu_btn.showMenu),('Ctrl+L',self.focus_url),('Ctrl+Return',self.add),('F5',self.start),('Ctrl+O',self.open_folder),('Ctrl+,',self.settings),('Ctrl+E',lambda:self.edit_media()),('Ctrl+J',self.edit_subtitles),('Ctrl+T',lambda:self.dark.toggle()),('F1',self.help)]:
            shortcut=QShortcut(QKeySequence(seq),self); shortcut.activated.connect(fn); self.shortcuts.append(shortcut)
        shortcut=QShortcut(QKeySequence('Delete'),self.table); shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut); shortcut.activated.connect(self.remove); self.shortcuts.append(shortcut)
        self.dark.toggled.connect(self.apply_theme); self.dark.toggled.connect(self.persist_preferences); self.kind.currentTextChanged.connect(self.format_changed); self.quality.currentTextChanged.connect(self.update_meta_label); self.url.textChanged.connect(self.invalidate_preview); self.url.returnPressed.connect(self.preview)
        self.apply_theme(); self.format_changed(); self.refresh_tools()
        self.poll_timer=QTimer(self); self.poll_timer.timeout.connect(self.poll); self.poll_timer.start(80)
        self.preview_timer=QTimer(self); self.preview_timer.setSingleShot(True); self.preview_timer.timeout.connect(self.auto_preview)
        if self.auto.isChecked() and '--smoke-test' not in sys.argv and os.environ.pop('YTD_UPDATE_SKIP',None)!='1': QTimer.singleShot(600,self.auto_check)

    def button(self,label,fn,lock=True):
        b=QPushButton(label); b.setMinimumHeight(36); b.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); b.clicked.connect(fn)
        if lock: self.actions.append(b)
        return b
    def prepare_workspace_menu(self):
        self.extract_action.setChecked(True)
        for action in (self.studio_action,self.subtitle_action,self.quick_action,self.compress_action,self.convert_action):action.setEnabled(not self.busy and not self.editor_open and not self.update_prompt)
    def apply_theme(self,*_):
        dark=self.dark.isChecked()
        QApplication.instance().setStyleSheet(stylesheet(dark))
        if dark not in self.brand_marks:self.brand_marks[dark]=brand_mark(dark)
        self.brand_icon.setPixmap(self.brand_marks[dark]);self.menu_btn.setIcon(hamburger_icon(dark))
        self.update_count()
        for i,(_,_,state) in enumerate(self.jobs):self.style_status(i,state)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'top_layout'):
            # Keep all controls reachable even on a small logical desktop at high DPI.
            from PySide6.QtWidgets import QBoxLayout
            self.top_layout.setDirection(QBoxLayout.Direction.TopToBottom if self.width()<1000 else QBoxLayout.Direction.LeftToRight)
            if hasattr(self,'thumb') and not self.preview_original.isNull():self.scale_preview()
    def set_auto_enabled(self,value):self.auto_enabled=value
    def persist_preferences(self,*_):
        try:self.save()
        except OSError:pass
    def focus_url(self):
        if not self.busy:self.url.setFocus();self.url.selectAll()
    def help(self):
        QMessageBox.information(
            self, 'Connector / MONO',
            'Alt+M 메뉴 · Ctrl+L URL · Enter 영상 정보 · Ctrl+Enter 대기열 추가\n'
            'F5 다운로드 · Ctrl+O 폴더 · Ctrl+E 편집 · Ctrl+J 자막 · Ctrl+, 설정 · Ctrl+T 테마\n'
            'Delete 선택 행 삭제 · F1 도움말\n'
            'X(트위터) 동영상은 게시물의 공유 링크를 붙여넣으세요.\n'
            '다운로드 권한이 있는 영상에만 사용하세요.',
        )
    def toggle_log(self):
        self.log.setVisible(self.log.isHidden());self.persist_preferences()
    def refresh_tools(self):
        states=engine.tool_status(); self.tools.setText('FFmpeg: '+('READY' if states['FFmpeg / FFprobe'] else '설치 필요')+'  |  Deno: '+('READY' if states['Deno'] else '선택 설치'))
    def invalidate_preview(self, text):
        url = text.strip()
        previous = self.last_preview_text
        self.last_preview_text = url
        self.lookup.cancel()
        self.preview_timer.stop()
        if engine.valid_url(url):
            # A pasted link arrives in one edit. Debounce single-character typing.
            prefix = len(os.path.commonprefix((previous, url)))
            suffix = len(os.path.commonprefix((previous[prefix:][::-1], url[prefix:][::-1])))
            self.preview_timer.start(0 if len(url) - prefix - suffix > 1 else 750)
        self.preview_key=None;self.metadata=None; self.platform.setText('플랫폼: '+engine.media_label(self.url.text().strip())); self.title.setText('영상 정보 확인 대기'); self.title.setToolTip(''); self.info.setText('재생시간 —  |  용량 —'); self.preview_original=QPixmap();self.thumb.setPixmap(QPixmap()); self.thumb.setText('미리보기')
        old=self.quality.currentText(); self.quality.blockSignals(True);self.quality.clear();self.quality.addItems(['최고 화질','2160p','1440p','1080p','720p','480p','360p']);self.quality.setCurrentText(old);self.quality.blockSignals(False)
    def scale_preview(self):
        if not self.preview_original.isNull():
            self.thumb.setPixmap(self.preview_original.scaled(self.thumb.size()-QSize(8,8),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    def format_changed(self,*_):
        self.quality.setEnabled(self.kind.currentText()=='MP4' and not self.busy); self.with_thumbnail.setEnabled(self.kind.currentText()!=thumbnail_support.KIND and not self.busy); self.update_meta_label()
    def preset(self,k,q):
        self.kind.setCurrentText(k)
        if self.quality.findText(q)>=0:self.quality.setCurrentText(q)
        elif q=='720p':
            choices=[int(self.quality.itemText(i)[:-1]) for i in range(1,self.quality.count()) if self.quality.itemText(i).endswith('p')]
            self.quality.setCurrentText(str(max((h for h in choices if h<=720),default=0))+'p' if any(h<=720 for h in choices) else '최고 화질')
    def update_meta_label(self,*_):
        if not self.metadata:return
        x=self.metadata
        size=x['size'] if self.kind.currentText()=='MP4' and self.quality.currentText()=='최고 화질' else '변환/선택 후 결정'
        if self.kind.currentText()==thumbnail_support.KIND:
            self.info.setText('공개 썸네일 · 원본 이미지 형식');return
        self.info.setText(f"재생시간 {x['duration']}  |  {self.kind.currentText()} · {self.quality.currentText() if self.kind.currentText()=='MP4' else '음원'}\n예상 용량 {size}")
    def set_formats(self,x):
        old=self.quality.currentText(); self.quality.blockSignals(True);self.quality.clear();self.quality.addItem('최고 화질');self.quality.addItems([str(h)+'p' for h in x['heights']]);self.quality.setCurrentText(old if self.quality.findText(old)>=0 else '최고 화질');self.quality.blockSignals(False)
        self.update_meta_label()
    def paste(self):
        text = QApplication.clipboard().text().strip()
        self.url.setText(text)
        self.preview(True)
    def browse(self):
        d=QFileDialog.getExistingDirectory(self,'저장 폴더 선택',self.folder.text())
        if d:self.folder.setText(d)
    def open_folder(self):
        try:
            p=Path(self.folder.text()).expanduser(); p.mkdir(parents=True,exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p.resolve())))
        except OSError as e: QMessageBox.warning(self,'폴더 오류',str(e))
    def job(self,quiet=False):
        u=self.url.text().strip(); d=self.folder.text().strip()
        if not engine.valid_url(u) or not d:
            if not quiet: QMessageBox.warning(self,'입력 확인','유효한 HTTP(S) 영상 주소와 저장 폴더를 입력하세요.')
            return None
        return (u,self.quality.currentText(),self.kind.currentText(),d,self.with_thumbnail.isChecked() and self.kind.currentText()!=thumbnail_support.KIND)
    def emit(self,k,v): self.events.put((k,v))
    def set_busy(self,value,cancelable=False):
        self.busy=value
        for w in self.actions+[self.url,self.folder,self.kind,self.with_thumbnail]: w.setEnabled(not value)
        self.quality.setEnabled(not value and self.kind.currentText()=='MP4');self.with_thumbnail.setEnabled(not value and self.kind.currentText()!=thumbnail_support.KIND); self.stop_btn.setEnabled(value and cancelable)
    def launch(self,label,fn,cancelable=False):
        if self.busy:return False
        self.preview_timer.stop()
        if self.lookup.token is not None:
            self.lookup.cancel()
            if self.metadata is None:
                if self.preview_key is None:self.title.setText('영상 정보 확인 대기')
                self.info.setText('재생시간 —  |  용량 —')
        self.cancel.clear(); self.set_busy(True,cancelable); self.status.setText('●  '+label);self.phase.setText(label)
        def work():
            try:
                status = fn()
                self.emit('done', '취소됨' if self.cancel.is_set() else (status or '완료'))
            except Exception as e:self.emit('log',str(e)); self.emit('done','실패 — 로그 확인')
        threading.Thread(target=work,daemon=True).start();return True
    def auto_preview(self):
        self.preview(True)

    def preview(self,quiet=False):
        url = self.url.text().strip()
        if self.busy:
            return
        if not engine.valid_url(url):
            if not quiet:
                QMessageBox.warning(self, '입력 확인', '유효한 HTTP(S) 영상 주소를 입력하세요.')
            return
        self.preview_timer.stop()
        if self.lookup.url == url and not self.lookup.failed:
            if self.metadata is None or time.monotonic() < self.preview_expires:
                return
        if self.preview_key != url:
            self.title.setText('영상 정보를 불러오는 중…')
        self.metadata = None
        self.info.setText('재생시간·화질 확인 중…')
        entry = self.lookup.start(url)
        if entry:
            self.show_preview(entry)

    def show_preview(self, entry):
        url = self.lookup.url
        details = entry.details
        self.single_transfer_until.pop(url, None)
        if details['single_transfer']:
            self.single_transfer_until[url] = entry.expires
            if len(self.single_transfer_until) > 64:
                self.single_transfer_until.pop(next(iter(self.single_transfer_until)))
        title = details['title'] or (self.title.text() if self.preview_key == url else url)
        self.preview_key = url
        self.preview_expires = 0 if details['live'] else entry.expires
        self.metadata = details
        self.title.setText(title)
        self.title.setToolTip(title)
        self.set_formats(details)
        if entry.image:
            self.show_preview_image(entry.image)
        else:
            self.lookup.fetch_image(details['thumbnail'])

    def show_preview_image(self, data):
        pix = QPixmap()
        if pix.loadFromData(data):
            self.preview_original = pix
            self.scale_preview()
            entry = self.lookup.recent.get(self.lookup.key)
            if entry and len(data) <= 512 * 1024:
                entry.image = data

    def preview_event(self, token, kind, data):
        if token is not self.lookup.token:
            return
        if kind == 'details':
            self.show_preview(self.lookup.remember(data))
        elif kind == 'title' and self.metadata is None:
            self.preview_key = self.lookup.url
            self.title.setText(data)
            self.title.setToolTip(data)
        elif kind == 'image':
            self.show_preview_image(data)
        elif kind == 'error':
            self.lookup.failed = True
            if self.preview_key is None:
                self.title.setText('영상 정보를 확인하지 못했습니다.')
            self.info.setText('상세 정보 조회 실패 · 영상 정보 버튼으로 다시 시도')
            self.log.appendPlainText(data)

    def thumbnail_only(self):
        if self.busy:return
        j=self.job()
        if not j:return
        j=(j[0],j[1],thumbnail_support.KIND,j[3],False)
        for i,(old,_,status) in enumerate(self.jobs):
            if old==j:
                if status=='완료':self.table.selectRow(i);self.open_completed();return
                self.download([(i,j)]);return
        title=self.title.text() if self.preview_key==j[0] else j[0]
        self.jobs.append((j,title,'대기'));self.redraw()
        self.download([(len(self.jobs)-1,j)])

    def download_thumbnail(self,i,u,d):
        root=Path(d).resolve();root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.connector-thumbnail-',dir=root) as temp:
            result=self.run_transfer(thumbnail_support.command(engine,u,temp),i,turbo.Meter(),stream='thumbnail')
            if self.cancel.is_set():return []
            if result['rc']:raise RuntimeError('썸네일 추출 실패 — 로그 확인')
            paths=thumbnail_support.publish(temp,root)
            for path in paths:self.emit('log','썸네일 저장: '+str(path))
            return paths

    def add(self):
        if self.busy:return
        j=self.job()
        if j:
            title=self.title.text() if self.preview_key==j[0] else j[0]
            if any(old==j for old,_,_ in self.jobs):QMessageBox.information(self,'대기열','동일한 항목이 이미 있습니다.');return
            self.jobs.append((j,title,'대기'));self.redraw(len(self.jobs)-1);self.url.clear()
    def redraw(self, start=0):
        self.table.setRowCount(len(self.jobs))
        if start == 0:
            self.completed_count = sum(state == '완료' for _, _, state in self.jobs)
        for i in range(start,len(self.jobs)):
            j,title,status=self.jobs[i]
            name=engine.platform_for(j[0]); label=engine.media_label(j[0])
            progress=self.job_progress.get(j,0)
            for col,v in enumerate((f'[{label}] {title}',j[2]+(' + IMG' if j[4] else ''),j[1] if j[2]=='MP4' else '—',f'{progress:.1f}%',status)):
                item=QTableWidgetItem(v);item.setToolTip(j[0] if col==0 else v)
                if col==0:item.setIcon(platform_icon(name))
                else:item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(i,col,item)
            self.style_status(i,status)
        self.update_count()
    def style_status(self,i,state):
        item=self.table.item(i,4)
        if not item:return
        palette=DARK if self.dark.isChecked() else LIGHT
        key='success' if state=='완료' else 'danger' if state=='실패' else 'muted' if state in ('대기','취소') else 'text'
        item.setForeground(QBrush(QColor(palette[key])))
    def update_count(self):
        self.count.setText(f'전체 {len(self.jobs)}개 · 완료 {self.completed_count}개')
    def clear_completed(self):
        if self.busy:return
        for job, _, state in self.jobs:
            if state == '완료':
                self.completed_files.pop(job, None)
                self.job_progress.pop(job, None)
        self.jobs=[x for x in self.jobs if x[2]!='완료'];self.redraw()
    def edit_subtitles(self):
        self.edit_media(subtitles=True)

    def edit_media(self,quick=False,subtitles=False):
        if self.busy or self.editor_open or self.update_prompt:return
        ffdir=engine.ffmpeg_dir()
        if not ffdir:
            QMessageBox.information(self,'미디어 편집','도구 관리에서 FFmpeg / FFprobe를 설치한 뒤 이용하세요.');return
        source=None
        i=self.table.currentRow()
        if 0<=i<len(self.jobs) and self.jobs[i][2]=='완료':
            j=self.jobs[i][0]
            try:
                p=engine.safe_completed_path(self.completed_files.get(j,''),j[3])
                if p and p.suffix.lower() in media_edit.VIDEO+media_edit.AUDIO:source=p
            except (OSError,ValueError):pass
        self.editor_open=True
        try:
            dlg=(SubtitleDialog if subtitles else EditorDialog if quick else StudioDialog)(self,ffdir,source,self.folder.text())
            accepted=dlg.exec()==QDialog.DialogCode.Accepted
            data=dlg.result_data
        finally:self.editor_open=False
        if not accepted or not data:return
        def work():
            dest=data['destination'];dest.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.connector-edit-',dir=dest.parent) as tmp:
                if 'subtitle' in data:
                    temp=Path(tmp)/('subtitled.'+data['fmt']);(Path(tmp)/'captions.ass').write_text(data['subtitle'],encoding='utf-8')
                    cmd=subtitle_model.export_command(ffdir,data['source'],temp,data['mode']);duration=data['info']['duration'];original=data['source']
                elif 'clips' in data:
                    temp=Path(tmp)/'sequence.mp4'
                    cmd=studio_model.render_command(ffdir,data['clips'],temp,data['resolution'],data['fps'],data['quality'])
                    duration=studio_model.duration(data['clips'])
                    original=data['clips'][0]['path']
                else:
                    temp=Path(tmp)/('export.'+data['fmt'])
                    cmd=media_edit.export_command(ffdir,data['source'],temp,data['start'],data['end'],data['info'],data['fmt'],data['fast'])
                    duration=data['end']-data['start'];original=data['source']
                self.emit('log','미디어 편집: '+str(original))
                with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',creationflags=engine.FLAGS,cwd=tmp) as p:
                    with self.proc_lock:self.active_procs.add(p)
                    try:
                        if self.cancel.is_set():self.kill(p)
                        for line in p.stdout:
                            if line.startswith('out_time_us='):
                                try:self.emit('progress',min(99,float(line.split('=',1)[1])/1e6/duration*100))
                                except ValueError:pass
                            elif '=' not in line:self.emit('log',line.rstrip())
                        rc=p.wait()
                    finally:
                        with self.proc_lock:self.active_procs.discard(p)
                if self.cancel.is_set():return
                if rc:raise RuntimeError('FFmpeg 편집 실패 — 로그 확인')
                output=media_edit.publish(temp,dest,original)
                self.emit('progress',100);self.emit('log','편집 파일 저장: '+str(output));self.emit('edit_saved',str(output))
        self.bar.setValue(0);self.launch('미디어 편집 중',work,True)

    def convert_local_files(self):
        if self.busy or self.editor_open or self.update_prompt:
            return
        source = None
        row = self.table.currentRow()
        if 0 <= row < len(self.jobs):
            job = self.jobs[row][0]
            source = engine.safe_completed_path(self.completed_files.get(job, ''), job[3])
        paths = conversion_tools.tool_paths()
        self.editor_open = True
        try:
            dialog = ConversionDialog(self, self.folder.text(), paths, source)
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
            selections = dialog.result_data
            dialog.deleteLater()
        finally:
            self.editor_open = False
        if accepted and selections:
            self.convert_files(*selections, paths)

    def convert_files(self, entries, destination, install, paths):
        def work():
            unavailable = {}
            for kind in install:
                try:
                    self.emit('transfer', conversion_tools.TOOL_NAMES[kind] + ' 설치 중…')
                    paths[kind] = conversion_tools.install(
                        kind, self.tracked_process, self.cancel.is_set, lambda text: self.emit('log', text))
                except conversion_tools.Cancelled:
                    return
                except (OSError, ValueError) as exc:
                    unavailable[kind] = str(exc)
                    self.emit('log', str(exc))
            successes = 0
            failures = 0
            messages = []
            for index, (source, target) in enumerate(entries):
                if self.cancel.is_set():
                    break
                name = Path(source).name
                self.emit('transfer', f'{index + 1}/{len(entries)} · {name} → {target.upper()}')
                def progress(ratio):
                    self.emit('progress', 100 * (index + ratio) / len(entries))
                try:
                    kind = file_convert.backend(source)
                    if kind is not None and not paths[kind]:
                        raise ValueError(unavailable.get(kind, conversion_tools.TOOL_NAMES[kind] + ' 설치 필요'))
                    outputs = file_convert.convert(source, target, destination, paths, self.tracked_process,
                                                   self.cancel.is_set, progress)
                    successes += 1
                    messages.extend(str(path) for path in outputs)
                    for path in outputs:
                        self.emit('log', '변환 파일 저장 · ' + str(path))
                except conversion_tools.Cancelled:
                    break
                except (OSError, ValueError) as exc:
                    failures += 1
                    message = f'{name} · 실패\n{exc}'
                    messages.append(message)
                    self.emit('log', message)
                progress(1)
            if messages:
                self.emit('conversion_result', (successes, failures, '\n'.join(messages)))
            if failures:
                return f'변환 완료 {successes}개 · 실패 {failures}개'
        self.bar.setValue(0)
        self.launch('파일 형식 변환 중', work, True)

    def show_conversion_result(self, successes, failures, details):
        icon = QMessageBox.Icon.Warning if failures else QMessageBox.Icon.Information
        message = QMessageBox(icon, '파일 형식 변환 결과', f'원본 {successes}개 변환 완료 · 실패 {failures}개', parent=self)
        message.setDetailedText(details)
        message.exec()

    def compress_media(self):
        if self.busy or self.editor_open or self.update_prompt:
            return
        ffdir = engine.ffmpeg_dir()
        if not ffdir:
            QMessageBox.information(self, '영상 무손실 압축', '도구 관리에서 FFmpeg와 FFprobe를 먼저 설치하세요.')
            return
        folder = self.folder.text()
        index = self.table.currentRow()
        if 0 <= index < len(self.jobs):
            job = self.jobs[index][0]
            selected = engine.safe_completed_path(self.completed_files.get(job, ''), job[3])
            if selected and selected.suffix.lower() in media_edit.VIDEO:
                folder = str(selected)
        files, _ = QFileDialog.getOpenFileNames(
            self, '무손실 압축할 영상 선택 · 원본 옆에 저장', folder,
            '동영상 (' + ' '.join('*' + ext for ext in media_edit.VIDEO) + ')')
        if files:
            self.compress_files(ffdir, files)

    def compress_files(self, ffdir, files):
        def work():
            summary = []
            failures = 0
            for index, filename in enumerate(files):
                if self.cancel.is_set():
                    break
                name = Path(filename).name
                self.emit('transfer', f'{index+1}/{len(files)} · {name}')
                def progress(percent):
                    self.emit('progress', (index * 100 + percent) / len(files))
                try:
                    output, saved = lossless.compress(ffdir, filename, self.tracked_process, self.cancel.is_set, progress)
                    if output:
                        percent = 100 * saved / (output.stat().st_size + saved)
                        message = f'{output.name} · {saved:,}바이트 절약 ({percent:.1f}%)'
                    else:
                        message = f'{name} · 용량 절감 없음'
                except lossless.Cancelled:
                    break
                except (OSError, ValueError, RuntimeError) as exc:
                    if self.cancel.is_set():
                        break
                    failures += 1
                    message = f'{name} · 실패 · {exc}'
                summary.append(message)
                self.emit('log', message)
                progress(100)
            if summary:
                self.emit('compression_result', '\n'.join(summary))
            if failures:
                raise RuntimeError(f'{failures}개 영상 무손실 압축 실패')
        self.bar.setValue(0)
        self.launch('영상 무손실 압축 중', work, True)

    def open_completed(self):
        i=self.table.currentRow()
        if not 0<=i<len(self.jobs) or self.jobs[i][2]!='완료':
            QMessageBox.information(self,'완료 파일','완료된 항목을 선택하세요.');return
        j=self.jobs[i][0]
        try:
            p=engine.safe_completed_path(self.completed_files.get(j,''),j[3])
            if p and QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))):return
        except (OSError,ValueError):pass
        QMessageBox.information(self,'완료 파일','완료 파일 경로를 확인할 수 없습니다. 저장 폴더를 엽니다.')
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(j[3]).resolve())))
    def retry_failed(self):
        if self.busy:return
        todo=[(i,j) for i,(j,_,status) in enumerate(self.jobs) if status in ('실패','취소')]
        if not todo:QMessageBox.information(self,'재시도','실패하거나 취소된 항목이 없습니다.');return
        self.download(todo)
    def move(self,delta):
        i=self.table.currentRow(); n=i+delta
        if not self.busy and i>=0 and 0<=n<len(self.jobs):
            self.jobs[i],self.jobs[n]=self.jobs[n],self.jobs[i];self.redraw();self.table.selectRow(n)
    def remove(self):
        i=self.table.currentRow()
        if not self.busy and i>=0:
            job, _, _ = self.jobs.pop(i)
            self.completed_files.pop(job, None)
            self.job_progress.pop(job, None)
            self.redraw()
    def start(self):
        if self.busy:return
        if self.url.text().strip():
            j=self.job()
            if not j:return
            if not any(old==j for old,_,_ in self.jobs):self.jobs.append((j,self.title.text() if self.preview_key==j[0] else j[0],'대기'));self.redraw()
        todo=[(i,j) for i,(j,_,s) in enumerate(self.jobs) if s!='완료']
        if not todo:QMessageBox.information(self,'대기열','새 영상을 추가하세요.');return
        self.download(todo)
    def ensure_aria(self):
        path=engine.tool_path('aria2c')
        if path or self.aria_attempted or not self.cfg.get('aria_auto',True):return path
        self.aria_attempted=True
        self.emit('log','Aria2c 자동 설치 확인 (WinGet)')
        try:
            r=subprocess.run(['winget','install','-e','--id','aria2.aria2','--accept-package-agreements','--accept-source-agreements','--disable-interactivity'],capture_output=True,text=True,errors='replace',creationflags=engine.FLAGS,timeout=120)
            self.emit('log',r.stdout+r.stderr)
        except (OSError,subprocess.TimeoutExpired) as e:self.emit('log',str(e))
        path=engine.tool_path('aria2c')
        if not path:self.emit('log','Aria2c 없음 — 네이티브 엔진 사용')
        return path

    @contextmanager
    def tracked_process(self, cmd, **options):
        with subprocess.Popen(cmd, creationflags=engine.FLAGS, start_new_session=os.name != 'nt', **options) as process:
            with self.proc_lock:
                self.active_procs.add(process)
            try:
                if self.cancel.is_set():
                    self.kill(process)
                yield process
            finally:
                with self.proc_lock:
                    self.active_procs.discard(process)

    def run_transfer(self,cmd,i,meter,stream='main',parallel=False,output=None):
        result = {'path': None, 'paths': [], 'transient': False, 'throttle': False}
        last_bucket = -1
        with self.tracked_process(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding='utf-8', errors='replace') as process:
            try:
                for raw in process.stdout:
                    line = raw.rstrip()
                    if line.startswith('__DOWNLOADER_FILE__'):
                        try:
                            path = json.loads(line[len('__DOWNLOADER_FILE__'):])
                            if isinstance(path, str):
                                result['path'] = path
                                result['paths'].append(path)
                        except ValueError:
                            pass
                    elif turbo.throttle(line):
                        result['throttle'] = True
                        self.rate_limited.set()
                    if turbo.transient(line):
                        result['transient'] = True
                    if line.startswith(('[Merger]','[ExtractAudio]','[VideoRemuxer]','[Concat]','[Fixup')):
                        self.emit('row', (i, '후처리 중'))
                    match = re.search(r'\[download\]\s+(\d+(?:\.\d+)?)%', line)
                    if not match and 'DL:' in line:
                        match = re.search(r'\((\d+(?:\.\d+)?)%\)', line)
                    speed = meter.sample(stream, line)
                    if speed is not None:
                        self.batch.speed(i, speed)
                    if match:
                        percent = min(99.9, float(match[1]))
                        self.batch.update(i, meter.split_progress(stream, percent) if parallel else percent)
                        bucket = int(percent // 10)
                        if bucket == last_bucket:
                            continue
                        last_bucket = bucket
                    elif speed is not None:
                        continue
                    self.emit('log', line)
                result['rc'] = process.wait()
            finally:
                meter.finish(stream)
        return result

    def media_command(self,u,q,k,d,retries,n,aria,fmt=None,output=None,parallel_jobs=1):
        args=engine.base_command(retries,url=u,fragments=n,aria=aria,cache_mib=64//parallel_jobs)
        if parallel_jobs > 1:
            args+=['--postprocessor-args','ffmpeg_o:-threads 2']
        if engine.is_clip(u):args+=['--force-keyframes-at-cuts']
        args+=['-f',fmt] if fmt else engine.format_args(q,k)
        return args+['--newline','--progress','--progress-delta','0.5','--no-simulate','--no-overwrites','--print','after_move:__DOWNLOADER_FILE__%(filepath)j','--windows-filenames','-P',str(d),'-o',output or '%(title).160B [%(extractor_key)s-%(id)s].%(ext)s','--',engine.normalize_url(u)]

    def inspect_selection(self,u,q,k):
        cmd=engine.base_command(url=u,metadata=True)+engine.format_args(q,k)+['--skip-download','--dump-single-json','--',engine.normalize_url(u)]
        with self.tracked_process(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding='utf-8', errors='replace') as process:
            try:
                stdout, stderr = process.communicate(timeout=60)
            except subprocess.TimeoutExpired:
                self.kill(process)
                raise
            if turbo.throttle(stderr):
                self.rate_limited.set()
            if process.returncode:
                return None
        try:return json.loads(stdout)
        except ValueError:return None

    def parallel_media(self,i,u,q,d,retries,n,aria,meter,info,ids):
        target=turbo.media_path(d,info)
        if target.exists():return None
        parts=turbo.part_dir(d,u,q);parts.mkdir(parents=True,exist_ok=True)
        each=max(1,n//2)
        self.emit('log',f'영상/음원 동시 다운로드: 각 {each}개 연결')
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(self.run_transfer,self.media_command(u,q,'MP4',parts,retries,each,aria,fmt,kind+'.%(ext)s'),i,meter,kind,True) for fmt,kind in zip(ids,('video','audio'))]
            results=[f.result() for f in futures]
        if self.cancel.is_set():return {'rc':1,'transient':False,'throttle':False}
        if any(r['rc'] or not r['path'] for r in results):
            return {'rc':1,'transient':any(r['transient'] for r in results),'throttle':any(r['throttle'] for r in results)}
        paths=[engine.safe_completed_path(r['path'],parts) for r in results]
        if not all(paths):return {'rc':1,'transient':False,'throttle':False}
        self.emit('row',(i,'영상/음원 병합 중'))
        out=parts/'merged.mp4'
        ff=Path(engine.ffmpeg_dir())/'ffmpeg.exe'
        cmd=[str(ff),'-nostdin','-y','-i',str(paths[0]),'-i',str(paths[1]),'-map','0:v:0','-map','1:a:0','-c','copy',str(out)]
        with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',creationflags=engine.FLAGS) as p:
            with self.proc_lock:self.active_procs.add(p)
            try:
                if self.cancel.is_set():self.kill(p)
                for line in p.stdout:
                    if 'Error' in line:self.emit('log',line.rstrip())
                rc=p.wait()
            finally:
                with self.proc_lock:self.active_procs.discard(p)
        if rc or self.cancel.is_set() or not out.is_file():return {'rc':1,'transient':False,'throttle':False}
        media_edit.publish(out, target, paths[0])
        for path in paths:path.unlink(missing_ok=True)
        try:parts.rmdir()
        except OSError:pass
        return {'rc':0,'path':str(target),'transient':False,'throttle':False}

    def download(self,todo):
        if self.busy or not todo:
            return
        retries = min(10, max(0, int(self.cfg.get('retries', 10))))
        mode = self.cfg.get('turbo_mode', 'maximum')
        cap = engine.fragment_count(self.cfg.get('fragments', 32))
        if str(mode).isdigit():
            cap = min(cap, engine.fragment_count(mode))
        workers = download_queue.worker_count(self.cfg.get('queue_workers', 2))
        line_mbps = max(10, min(1000, int(self.cfg.get('line_mbps', 500))))
        parallel_media = bool(self.cfg.get('parallel_media', True))
        preview_until = self.single_transfer_until.copy()
        history = self.speed_history.copy()
        self.rate_limited.clear()
        self.batch = download_queue.Progress(i for i, _ in todo)
        self.bar.setValue(0)
        aria_lock = threading.Lock()
        aria = []

        def stopped():
            return self.cancel.is_set() or self.rate_limited.is_set()

        def fetch(i, job, directory, budget, shared):
            url, quality, kind, _, _ = job
            profile = turbo.profile_for(engine.platform_for(url), engine.is_clip(url))
            policy = turbo.profile_policy(profile)
            host = profile if profile != 'generic' else (urlparse(url).hostname or 'unknown')
            n = 1 if profile == 'clip' else turbo.initial_connections(mode, history, host, budget, line_mbps)
            n = max(value for value in turbo.MODES if value <= n)
            accelerator = None
            if policy['aria']:
                with aria_lock:
                    if not aria and not stopped():
                        aria.append(self.ensure_aria())
                    accelerator = aria[0] if aria else None
            self.emit('log', f'{policy["label"]} · {n}개 연결 · HTTP {"Aria2c" if accelerator else "native"}')
            meter = turbo.Meter()
            result = None
            if (not shared and not stopped() and parallel_media and policy['parallel'] and kind == 'MP4'
                    and n >= 4 and time.monotonic() >= preview_until.get(url, 0)):
                try:
                    info = self.inspect_selection(url, quality, kind)
                except (OSError, subprocess.TimeoutExpired):
                    info = None
                ids = turbo.separate_formats(info or {})
                if ids and not stopped():
                    result = self.parallel_media(i, url, quality, directory, retries, n, accelerator, meter, info, ids)
            options = {'parallel_jobs': min(workers, cap, len(todo))} if shared else {}
            if result is None:
                if stopped():
                    return None
                cmd = self.media_command(url, quality, kind, directory, retries, n, accelerator, **options)
                result = self.run_transfer(cmd, i, meter)
            if result['throttle']:
                self.rate_limited.set()
            backed_off = False
            if result['rc'] and not stopped():
                n = turbo.lower(n)
                backed_off = True
                self.emit('log', f'연결 수 {n}개 및 네이티브 엔진으로 1회 재시도')
                if not self.cancel.wait(5 if result['transient'] else 1) and not stopped():
                    cmd = self.media_command(url, quality, kind, directory, retries, n, None, **options)
                    result = self.run_transfer(cmd, i, meter)
            if result['throttle']:
                self.rate_limited.set()
            avg, peak = meter.summary()
            self.emit('log', f'{host} 평균 {avg/1e6:.2f} MB/s · 최고 {peak/1e6:.2f} MB/s')
            # A worker's share of a busy link is not a single-download speed sample.
            if not shared and profile != 'clip' and not self.cancel.is_set():
                degraded = backed_off or result['rc'] or result['throttle'] or result['transient']
                next_n = turbo.next_connections(n, avg, history.get(host, {}), degraded, cap, line_mbps, mode)
                history[host] = {'n': next_n, 'avg': avg}
                self.emit('log', f'다음 작업 추천 연결: {next_n}개')
                if avg > 0 and not result['rc']:
                    target = turbo.throughput_target(line_mbps)
                    self.emit('log', f'{host} 속도 목표 {target/1e6:.1f} MB/s ' + ('달성' if avg >= target else '미달'))
            return result

        def transfer(i, job, staging, budget, shared):
            url, _, kind, directory, with_thumbnail = job
            if stopped():
                return
            self.batch.start(i)
            self.emit('row', (i, '다운로드 중'))
            self.emit('log', url)
            try:
                if kind == thumbnail_support.KIND:
                    paths = self.download_thumbnail(i, url, directory)
                else:
                    if staging.is_symlink():
                        raise ValueError('다운로드 임시 경로가 바로 가기입니다.')
                    isolated = shared or staging.is_dir()
                    target = staging if isolated else Path(directory).expanduser().resolve()
                    target.mkdir(parents=True, exist_ok=True)
                    result = fetch(i, job, target, budget, shared)
                    if self.cancel.is_set():
                        self.emit('row', (i, '취소'))
                        return
                    if result is None:
                        self.emit('row', (i, '대기'))
                        return
                    if result['rc']:
                        raise RuntimeError('다운로드 실패 · ' + url)
                    paths = result.get('paths') or ([result['path']] if result.get('path') else [])
                    if isolated:
                        paths = download_queue.publish(paths, staging)
                    if with_thumbnail and not stopped():
                        self.emit('row', (i, '썸네일 저장 중'))
                        try:
                            self.download_thumbnail(i, url, directory)
                        except Exception as exc:
                            self.emit('log', '영상 저장 완료 · 썸네일 저장 실패: ' + str(exc))
                if paths:
                    self.emit('file', (i, str(paths[-1])))
                if self.cancel.is_set() and not paths:
                    self.emit('row', (i, '취소'))
                    return
                self.batch.update(i, 100)
                self.emit('row', (i, '완료'))
            except Exception as exc:
                if self.cancel.is_set():
                    self.emit('row', (i, '취소'))
                    return
                self.emit('row', (i, '실패'))
                self.emit('log', str(exc))
                return '실패'
            finally:
                self.batch.finish(i)
                # Interrupted files remain available for yt-dlp to resume.
                try:
                    staging.rmdir()
                except OSError:
                    pass

        def work():
            self.ensure_engine()
            failures = download_queue.run(todo, workers, cap, stopped, transfer)
            if history != self.speed_history:
                self.emit('speed_history', history)
            if self.rate_limited.is_set():
                return '서버 요청 제한 · 대기열 중단'
            if failures:
                raise RuntimeError(f'{failures}개 다운로드 실패')
        self.launch('다운로드 중', work, True)

    def kill(self,p):
        if p.poll() is not None:
            return
        if os.name == 'nt':
            subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=engine.FLAGS)
        else:
            import signal
            try:
                if os.getpgid(p.pid) == p.pid:
                    os.killpg(p.pid, signal.SIGTERM)
                else:
                    p.terminate()
            except ProcessLookupError:
                pass

    def stop(self):
        self.cancel.set()
        with self.proc_lock:procs=list(self.active_procs)
        if self.proc:procs.append(self.proc)
        for p in procs:threading.Thread(target=self.kill,args=(p,),daemon=True).start()

    def benchmark(self):
        if self.busy:return
        if QMessageBox.question(self,'다운로드 벤치마크','Cloudflare 공개 테스트 서버에서 최대 32 MB를 받아 회선 전송 속도를 측정할까요? 실제 영상 다운로드 속도와는 다를 수 있습니다.')!=QMessageBox.StandardButton.Yes:return
        def work():
            import time
            start=time.monotonic();total=0;peak=0;last=start;last_bytes=0
            with engine.request('https://speed.cloudflare.com/__down?bytes=32000000') as r:
                while total<32000000 and not self.cancel.is_set():
                    data=r.read(min(256*1024,32000000-total))
                    if not data:break
                    total+=len(data);now=time.monotonic()
                    if now-last>=.25:
                        peak=max(peak,(total-last_bytes)/(now-last));last=now;last_bytes=total
                        self.emit('progress',total/32000000*100)
            avg=total/max(.001,time.monotonic()-start)
            peak=max(peak,avg)
            self.emit('log',f'벤치마크: {total/1e6:.1f} MB · 평균 {avg/1e6:.2f} MB/s ({avg*8/1e6:.1f} Mbps) · 최고 표본 {peak/1e6:.2f} MB/s')
        self.launch('회선 벤치마크',work,True)

    def settings(self):
        if self.tools_dialog and self.tools_dialog.isVisible():self.tools_dialog.raise_();self.tools_dialog.activateWindow();return
        dlg=QDialog(self);self.tools_dialog=dlg;dlg.setWindowTitle('Connector — 도구 및 설정 관리');dlg.resize(680,580);dlg.setMinimumSize(460,340)
        layout=QVBoxLayout(dlg);layout.setContentsMargins(16,16,16,16);layout.setSpacing(8)
        tabs=QTabWidget();layout.addWidget(tabs,1)
        page=QWidget(); g=QGridLayout(page);g.setContentsMargins(16,16,16,16);g.setSpacing(8);g.setColumnStretch(0,1)
        labels={}
        for i,(key,desc) in enumerate([('yt-dlp','영상 추출 엔진'),('FFmpeg','영상 병합 및 변환'),('Deno','JavaScript 실행 환경'),('Aria2c','HTTP 분할 가속 엔진'),('Connector','프로그램 본체')]):
            g.addWidget(QLabel(key+'  /  '+desc),i,0);labels[key]=QLabel();g.addWidget(labels[key],i,1)
        def refresh():
            labels['yt-dlp'].setText('설치됨' if engine.ENGINE.exists() else '설치 필요')
            labels['FFmpeg'].setText('READY' if engine.ffmpeg_dir() else '설치 필요');labels['FFmpeg'].setToolTip(engine.ffmpeg_dir() or 'FFmpeg / FFprobe 경로 미확인')
            labels['Deno'].setText('READY' if engine.tool_path('deno') else '선택 설치');labels['Deno'].setToolTip(engine.tool_path('deno') or 'YouTube 지원용')
            labels['Aria2c'].setText('READY' if engine.tool_path('aria2c') else '선택 설치');labels['Connector'].setText('v'+engine.VERSION)
        refresh(); timer=QTimer(dlg);timer.timeout.connect(refresh);timer.start(1000);dlg.finished.connect(timer.stop)
        def act(fn):
            if self.busy and fn!=self.check_update:QMessageBox.information(dlg,'작업 중','현재 작업 종료 후 다시 시도하세요.');return
            dlg.accept();fn()
        for i,(label,fn) in enumerate([('엔진 설치 / 업데이트',self.update_engine),('필수 도구 설치',self.install_tools),('업데이트 확인',lambda:self.check_update(False))]):
            b=QPushButton(label);b.setMinimumHeight(32);b.clicked.connect(lambda checked=False,fn=fn:act(fn));g.addWidget(b,5+i,0,1,2)
        g.setRowStretch(8,1);tabs.addTab(page,'구성 요소')
        page=QWidget();f=QFormLayout(page);f.setContentsMargins(16,16,16,16);f.setSpacing(12)
        folder=QLineEdit(self.folder.text());f.addRow('기본 저장 폴더',folder)
        quality=QComboBox();quality.addItems(['최고 화질','2160p','1440p','1080p','720p','480p','360p']);quality.setCurrentText(self.quality.currentText());f.addRow('기본 화질',quality)
        retry=QSpinBox();retry.setRange(0,30);retry.setValue(int(self.cfg.get('retries',10)));f.addRow('다운로드 재시도',retry)
        fragments=QComboBox()
        for label,count in [('안정 모드 · 1개',1),('균형 모드 · 4개',4),('고속 모드 · 8개',8),('고속 · 16개',16),('최대 · 32개',32)]:fragments.addItem(label,count)
        fragments.setCurrentIndex(fragments.findData(engine.fragment_count(self.cfg.get('fragments',32))))
        f.addRow('전체 최대 연결 수',fragments)
        workers=QSpinBox();workers.setRange(1,4);workers.setValue(download_queue.worker_count(self.cfg.get('queue_workers',2)));f.addRow('동시 다운로드 수',workers)
        mode=QComboBox()
        mode.addItem('Maximum Throughput (최대 성능)','maximum')
        mode.addItem('Adaptive Turbo (자동)','adaptive')
        for n in (1,4,8,16,32):mode.addItem(f'고정 {n}개',str(n))
        mode.setCurrentIndex(max(0,mode.findData(self.cfg.get('turbo_mode','maximum'))));f.addRow('가속 제어',mode)
        line=QSpinBox();line.setRange(10,1000);line.setSuffix(' Mbps');line.setValue(int(self.cfg.get('line_mbps',500)));f.addRow('회선 속도',line)
        aria=QCheckBox('Aria2c 자동 설치 (WinGet)');aria.setChecked(bool(self.cfg.get('aria_auto',True)));f.addRow(aria)
        parallel=QCheckBox('지원 영상·음원 동시 다운로드');parallel.setChecked(bool(self.cfg.get('parallel_media',True)));f.addRow(parallel)
        benchmark=QPushButton('회선 다운로드 벤치마크');benchmark.clicked.connect(lambda:act(self.benchmark));f.addRow(benchmark)
        tabs.addTab(page,'다운로드')
        page=QWidget();f=QFormLayout(page);f.setContentsMargins(16,16,16,16);theme=QComboBox();theme.addItems(['Dark','Light']);theme.setCurrentIndex(0 if self.dark.isChecked() else 1);f.addRow('MONO 테마',theme);tabs.addTab(page,'외관')
        page=QWidget();f=QVBoxLayout(page);f.setContentsMargins(16,16,16,16);auto=QCheckBox('시작할 때 자동 업데이트 확인');auto.setChecked(self.auto.isChecked());f.addWidget(auto)
        f.addWidget(QLabel('현재 버전: '+engine.VERSION))
        b=QPushButton('릴리스 / 변경 내역');b.clicked.connect(lambda:webbrowser.open('https://github.com/'+engine.REPO+'/releases'));f.addWidget(b)
        b=QPushButton('복구 로그 열기')
        def open_log():
            path=engine.HOME/'update.log'
            if path.exists():QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
            else:QMessageBox.information(dlg,'복구 로그','아직 기록된 업데이트 로그가 없습니다.')
        b.clicked.connect(open_log);f.addWidget(b);f.addStretch();tabs.addTab(page,'업데이트')
        buttons=QHBoxLayout();buttons.addStretch();save=QPushButton('적용 및 닫기');save.setObjectName('primary');save.setMinimumHeight(32);close=QPushButton('닫기');close.setMinimumHeight(32);buttons.addWidget(save);buttons.addWidget(close);layout.addLayout(buttons)
        def apply():
            if self.busy:QMessageBox.information(dlg,'작업 중','현재 작업 종료 후 설정을 적용하세요.');return
            self.cfg['queue_workers']=workers.value()
            self.folder.setText(folder.text());self.cfg['retries']=retry.value();self.cfg['fragments']=fragments.currentData();self.cfg['turbo_mode']=mode.currentData();self.cfg['line_mbps']=line.value();self.speed_history.clear();self.cfg['aria_auto']=aria.isChecked();self.cfg['parallel_media']=parallel.isChecked()
            if self.quality.findText(quality.currentText())>=0:self.quality.setCurrentText(quality.currentText())
            self.dark.setChecked(theme.currentText()=='Dark');self.auto.setChecked(auto.isChecked());self.persist_preferences();dlg.accept()
        save.clicked.connect(apply);close.clicked.connect(dlg.reject);dlg.show()
    def install_tools(self):
        if self.busy:return
        if QMessageBox.question(self,'설치','누락된 FFmpeg / FFprobe, Deno, Aria2c를 WinGet으로 설치할까요?')!=QMessageBox.StandardButton.Yes:return
        def work():
            failures=[]
            for package,label,detect in [('Gyan.FFmpeg','FFmpeg / FFprobe',engine.ffmpeg_dir),('DenoLand.Deno','Deno',lambda:engine.tool_path('deno')),('aria2.aria2','Aria2c',lambda:engine.tool_path('aria2c'))]:
                existing=detect()
                if existing:
                    self.emit('log',f'{label}: 이미 설치됨 — {existing}')
                    continue
                self.emit('log',f'{label}: 설치 및 경로 확인 중')
                try:
                    r=subprocess.run(['winget','install','-e','--id',package,'--accept-package-agreements','--accept-source-agreements','--disable-interactivity'],capture_output=True,text=True,errors='replace',creationflags=engine.FLAGS,timeout=600)
                    self.emit('log',r.stdout+r.stderr)
                    if engine.winget_no_upgrade(r.returncode):
                        self.emit('log',f'{label}: 이미 최신 버전으로 등록됨')
                    elif r.returncode:
                        self.emit('log',f'{label}: WinGet 종료 코드 0x{r.returncode & 0xffffffff:08X}')
                except (OSError,subprocess.TimeoutExpired) as e:self.emit('log',f'{label}: {e}')
                found=detect()
                if found:self.emit('log',f'{label}: 실행 파일 발견 — {found}')
                else:
                    self.emit('log',f'{label}: 실행 파일을 찾지 못했습니다. 새 CMD에서 where 명령으로 확인하세요.')
                    failures.append(label)
            if failures:raise RuntimeError('경로 확인 필요: '+', '.join(failures))
            self.emit('log','필수 도구 확인 완료. 재시작 없이 다운로드를 다시 시도할 수 있습니다.')
        self.launch('필수 도구 설치 중',work)
    def ensure_engine(self):
        with self.engine_lock:
            engine.engine_ready()
            self.try_engine_update()

    def try_engine_update(self):
        if self.engine_checked or not self.auto_enabled:
            return False
        self.engine_checked = True
        try:
            before = engine.ENGINE.stat()
            self.emit('log', engine.engine_ready(True))
            after = engine.ENGINE.stat()
            return (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            self.update_log('엔진 자동 업데이트 실패 (기존 엔진 사용): ' + str(exc))
            return False

    def update_engine(self):
        def work():
            with self.engine_lock:
                result=engine.engine_ready(True);self.engine_checked=True;self.update_log(result)
        self.launch('엔진 업데이트',work)
    def update_log(self,message):
        updater.log_line(engine.HOME,message);self.emit('log',message)
    def auto_check(self):self.check_update(True)
    def check_update(self,silent=False):
        if self.checking_update or self.update_prompt:
            if not silent:QMessageBox.information(self,'업데이트','이미 업데이트를 확인 중입니다.')
            return
        if self.pending_update:
            if not silent:self.emit('log','새 버전 확인 완료. 현재 작업이 끝나면 설치할 수 있습니다.')
            return
        self.checking_update=True
        self.update_log('앱 업데이트 확인: v'+engine.VERSION)
        def work():
            try:
                info=update_service.discover(self.update_log)
                if engine.version(info['tag'])>engine.version(engine.VERSION):self.emit('update_found',info)
                else:self.emit('update_current',silent)
            except Exception as e:
                self.update_log('업데이트 확인 실패: '+str(e));self.emit('update_error',(silent,str(e)))
        threading.Thread(target=work,daemon=True).start()
    def apply_update(self,info):
        if not getattr(sys,'frozen',False):webbrowser.open('https://github.com/'+engine.REPO+'/releases');return
        self.update_prompt=True
        try:
            answer=QMessageBox.question(self,'Connector 업데이트',f"{info['tag']} 정식 버전이 있습니다.\n다운로드 크기: {info['size']/1048576:.1f} MiB\n검증 완료 후 프로그램을 교체하고 재실행할까요?")
        finally:self.update_prompt=False
        if answer!=QMessageBox.StandardButton.Yes:
            self.update_log('업데이트 설치 보류');return
        def work():
            target=Path(sys.executable)
            try:
                new,digest=update_service.stage(info,target,
                    lambda n,t:self.emit('update_progress',(n,t)),self.update_log,self.cancel.is_set)
                if self.cancel.is_set():new.unlink(missing_ok=True);return
                self.update_log('업데이트 파일 검증 완료');self.emit('replace',(str(target),str(new),digest))
            except update_service.Cancelled:self.update_log('업데이트 다운로드 취소')
            except Exception as e:
                self.update_log('업데이트 다운로드 실패: '+str(e));self.emit('update_install_error',str(e));raise
        if not self.launch('업데이트 다운로드 중',work,True):self.pending_update=info
    def replace(self,paths):
        old,new,digest=paths
        if self.cancel.is_set():Path(new).unlink(missing_ok=True);return False
        self.save()
        updater.begin_update(old,new,engine.HOME,digest=digest)
        self.allow_close=True
        self.close()
        return True
    def paint_batch(self):
        if self.batch is None:
            return
        changes, percent, current, peak = self.batch.snapshot()
        for row, value in changes.items():
            self.job_progress[self.jobs[row][0]] = value
            self.table.item(row, 3).setText(f'{value:.1f}%')
        self.bar.setValue(int(percent))
        self.transfer.setText(f'전체 {current/1e6:.1f} MB/s · 최고 {peak/1e6:.1f} MB/s')

    def poll(self):
        self.paint_batch()
        count_changed = False
        logs = []
        for _ in range(150):
            try:k,v=self.events.get_nowait()
            except queue.Empty:break
            if k=='log':logs.append(v)
            elif k=='progress':self.bar.setValue(int(v))
            elif k=='transfer':self.transfer.setText(v)
            elif k=='speed_history':
                self.speed_history=v;self.persist_preferences()
            elif k=='preview':
                self.preview_event(*v)
            elif k=='row':
                i, state = v
                job, title, previous = self.jobs[i]
                self.jobs[i] = (job, title, state)
                self.completed_count += (state == '완료') - (previous == '완료')
                self.table.item(i, 4).setText(state)
                self.style_status(i, state)
                self.phase.setText(state)
                count_changed = True
            elif k=='job_progress':
                i,pct=v;j=self.jobs[i][0];self.job_progress[j]=pct;self.table.item(i,3).setText(f'{pct:.1f}%')
            elif k=='file':
                i,path=v
                if isinstance(path,str):self.completed_files[self.jobs[i][0]]=path
            elif k=='done':
                self.paint_batch();self.batch=None
                self.set_busy(False);self.status.setText('●  '+v);self.phase.setText(v);self.transfer.setText('속도 —  |  남은 시간 —');self.refresh_tools()
            elif k=='compression_result':
                QTimer.singleShot(0, lambda text=v: QMessageBox.information(self, '무손실 압축 결과', text))
            elif k=='conversion_result':
                QTimer.singleShot(0, lambda result=v: self.show_conversion_result(*result))
            elif k=='edit_saved':
                answer=QMessageBox.question(self,'편집 완료','편집 파일을 저장했습니다.\n'+v+'\n파일을 열까요?')
                if answer==QMessageBox.StandardButton.Yes:QDesktopServices.openUrl(QUrl.fromLocalFile(v))
            elif k=='update_found':
                self.checking_update=False;self.pending_update=v;self.log.appendPlainText('새 버전 발견: '+v['tag'])
            elif k=='update_current':
                self.checking_update=False;self.log.appendPlainText('앱 최신 버전: v'+engine.VERSION)
                if not v:QMessageBox.information(self,'업데이트','현재 최신 버전입니다.')
            elif k=='update_error':
                self.checking_update=False;silent,message=v
                if not silent:QMessageBox.warning(self,'업데이트 확인 실패',message+'\n다시 시도하거나 GitHub Releases를 이용하세요.')
            elif k=='update_progress':
                n,t=v;self.bar.setValue(int(n*100/t));self.transfer.setText(f'{n/1048576:.1f} / {t/1048576:.1f} MiB')
            elif k=='update_install_error':QMessageBox.warning(self,'업데이트 다운로드 실패',v)
            elif k=='replace':
                try:
                    if self.replace(v):return
                except Exception as e:
                    Path(v[1]).unlink(missing_ok=True);self.update_log('업데이트 교체 실패: '+str(e));QMessageBox.warning(self,'업데이트 실패',str(e))
        if logs:self.log.appendPlainText('\n'.join(logs))
        if count_changed:self.update_count()
        reading_preview = self.lookup.url is not None and self.metadata is None and not self.lookup.failed
        if self.pending_update and not self.busy and not self.update_prompt and not self.editor_open and not reading_preview:
            info=self.pending_update;self.pending_update=None;self.apply_update(info)
    def save(self):
        engine.HOME.mkdir(parents=True,exist_ok=True)
        engine.CONFIG.write_text(json.dumps(dict(folder=self.folder.text(),quality=self.quality.currentText(),kind=self.kind.currentText(),retro_dark=self.dark.isChecked(),auto=self.auto.isChecked(),retries=int(self.cfg.get('retries',10)),fragments=engine.fragment_count(self.cfg.get('fragments',32)),turbo_mode=self.cfg.get('turbo_mode','maximum'),line_mbps=int(self.cfg.get('line_mbps',500)),aria_auto=bool(self.cfg.get('aria_auto',True)),parallel_media=bool(self.cfg.get('parallel_media',True)),queue_workers=download_queue.worker_count(self.cfg.get('queue_workers',2)),speed_history=dict(list(self.speed_history.items())[-100:]),with_thumbnail=self.with_thumbnail.isChecked(),show_log=not self.log.isHidden()),ensure_ascii=False),encoding='utf-8')
    def closeEvent(self,event):
        if self.busy and not self.allow_close:
            QMessageBox.information(self,'작업 중','작업이 끝난 뒤 종료하세요. 다운로드는 취소할 수 있습니다.');event.ignore();return
        self.preview_timer.stop()
        self.lookup.close()
        try:self.save()
        except OSError as e:QMessageBox.warning(self,'설정 저장 실패',str(e))
        event.accept()

def run():
    app=QApplication(sys.argv);app.setApplicationName('Connector');app.setWindowIcon(app_icon());app.setStyle('Fusion');app.setFont(QFont('Segoe UI',10))
    win=Window();win.show()
    if '--smoke-test' in sys.argv:
        win.allow_close=True
        QTimer.singleShot(1000,app.quit)
    def ready():
        try:
            marker=updater.report_ready()
            if marker and getattr(sys,'frozen',False):
                # Older versions leave a .bak after consuming the ready signal.
                def cleanup(attempt=0):
                    if updater.cleanup_confirmed_update(sys.executable,marker,engine.HOME):return
                    if attempt<20:QTimer.singleShot(1500,lambda:cleanup(attempt+1))
                QTimer.singleShot(2000,cleanup)
        except OSError as e:win.log.appendPlainText('Update startup signal: '+str(e))
    QTimer.singleShot(150,ready)
    sys.exit(app.exec())
