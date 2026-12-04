"""Retro Modern: a Qt desktop interface for the existing download engine."""
import base64
import json
import os
import queue
import re
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QFont, QPixmap, QDesktopServices, QIcon, QPainter, QColor, QPen
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QLineEdit, QPushButton,
    QComboBox, QCheckBox, QVBoxLayout, QHBoxLayout, QGridLayout, QGroupBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QPlainTextEdit,
    QProgressBar, QFileDialog, QMessageBox, QStyle, QSizePolicy
)
import youtube_downloader as engine
import updater

def stylesheet(dark):
    c = dict(bg='#292f36', panel='#343c45', field='#242a31', text='#e7eaf0', muted='#aeb9c7', light='#576574', shadow='#151c24', mid='#46515e', accent='#409b9c', sel='#234d63') if dark else dict(bg='#dedfdc', panel='#e8e9e6', field='#fafbf9', text='#172636', muted='#52616d', light='#ffffff', shadow='#8d9699', mid='#c9cece', accent='#087f83', sel='#d4e6e9')
    return f"""
    QWidget {{ background:{c['bg']}; color:{c['text']}; font-family:'Segoe UI','Malgun Gothic'; font-size:13px; }}
    QMainWindow {{ background:{c['bg']}; }}
    QFrame#banner {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #142c52,stop:1 #276b83); border-top:1px solid #7e9db1; border-left:1px solid #7e9db1; border-right:1px solid #14283f; border-bottom:1px solid #14283f; }}
    QFrame#banner QLabel {{ background:transparent; color:#ffffff; }}
    QLabel#brand {{ font-size:23px; font-weight:700; }}
    QLabel#subtitle {{ font-size:12px; color:#c3dce4; }}
    QLabel#version {{ font-family:Consolas; color:#dbe9ed; font-size:12px; }}
    QLabel#muted {{ color:{c['muted']}; }}
    QGroupBox {{ background:{c['panel']}; border:1px solid {c['shadow']}; border-top-color:{c['light']}; margin-top:14px; padding:13px 11px 11px; font-weight:600; }}
    QGroupBox::title {{ subcontrol-origin:margin; left:10px; padding:0 5px; color:{c['text']}; background:{c['bg']}; }}
    QGroupBox QLabel, QGroupBox QCheckBox {{ background:transparent; font-weight:400; }}
    QLineEdit,QComboBox,QPlainTextEdit,QTableWidget {{ background:{c['field']}; border:1px solid {c['shadow']}; border-bottom-color:{c['light']}; border-right-color:{c['light']}; selection-background-color:{c['sel']}; selection-color:{c['text']}; }}
    QLineEdit,QComboBox {{ min-height:29px; padding:3px 7px; }}
    QLineEdit:focus,QComboBox:focus {{ border:1px solid {c['accent']}; }}
    QComboBox::drop-down {{ width:24px; border-left:1px solid {c['shadow']}; }}
    QComboBox QAbstractItemView {{ background:{c['field']}; selection-background-color:{c['sel']}; }}
    QPushButton {{ background:{c['panel']}; border:1px solid {c['shadow']}; border-top-color:{c['light']}; border-left-color:{c['light']}; padding:6px 12px; min-height:20px; }}
    QPushButton:hover {{ background:{c['mid']}; }}
    QPushButton:pressed {{ border-top-color:{c['shadow']}; border-left-color:{c['shadow']}; border-bottom-color:{c['light']}; border-right-color:{c['light']}; padding-top:7px; padding-bottom:5px; }}
    QPushButton:focus {{ border:1px solid {c['accent']}; }}
    QPushButton:disabled {{ color:{c['muted']}; background:{c['bg']}; }}
    QPushButton#primary {{ color:white; background:#087f83; border-top-color:#63b8b6; border-left-color:#63b8b6; border-bottom-color:#034e53; border-right-color:#034e53; font-weight:700; min-height:26px; }}
    QPushButton#primary:hover {{ background:#0d9296; }}
    QPushButton#primary:disabled {{ background:{c['mid']}; color:{c['muted']}; }}
    QLabel#thumbnail {{ background:{c['field']}; border:1px solid {c['shadow']}; color:{c['muted']}; }}
    QHeaderView::section {{ background:{c['mid']}; border:1px solid {c['shadow']}; border-top-color:{c['light']}; border-left-color:{c['light']}; padding:6px; }}
    QTableWidget {{ gridline-color:{c['mid']}; }}
    QTableWidget::item {{ padding:4px; }}
    QProgressBar {{ border:1px solid {c['shadow']}; border-bottom-color:{c['light']}; background:{c['field']}; text-align:center; min-height:18px; color:{c['text']}; }}
    QProgressBar::chunk {{ background:{c['accent']}; width:10px; margin:1px; }}
    QFrame#status {{ border-top:1px solid {c['shadow']}; background:{c['panel']}; }}
    QFrame#status QLabel {{ background:transparent; }}
    QMenuBar {{ background:{c['bg']}; }}
    QMenu {{ background:{c['panel']}; border:1px solid {c['shadow']}; }}
    QMenu::item:selected {{ background:{c['sel']}; }}
    QToolTip {{ background:{c['field']}; color:{c['text']}; border:1px solid {c['shadow']}; }}
    """

def app_icon():
    p=QPixmap(48,48); p.fill(Qt.GlobalColor.transparent)
    painter=QPainter(p)
    painter.fillRect(3,3,42,39,QColor('#cfd5d5'))
    painter.setPen(QPen(QColor('#ffffff'),2)); painter.drawLine(3,3,44,3); painter.drawLine(3,3,3,41)
    painter.setPen(QPen(QColor('#506270'),2)); painter.drawLine(4,41,44,41); painter.drawLine(44,4,44,41)
    painter.fillRect(7,7,34,8,QColor('#183c62')); painter.fillRect(10,18,28,19,QColor('#087f83'))
    painter.setPen(QPen(QColor('#ffffff'),3)); painter.drawLine(24,20,24,31); painter.drawLine(18,26,24,32); painter.drawLine(24,32,30,26)
    painter.end(); return QIcon(p)

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.events=queue.Queue(); self.busy=False; self.cancel=threading.Event(); self.proc=None; self.jobs=[]; self.preview_key=None; self.allow_close=False
        try: self.cfg=json.loads(engine.CONFIG.read_text(encoding='utf-8'))
        except (OSError,ValueError): self.cfg={}
        if not isinstance(self.cfg,dict): self.cfg={}
        self.setWindowTitle('Downloader | Retro Modern'); self.setWindowIcon(app_icon()); self.resize(1040,780); self.setMinimumSize(820,660)
        self.actions=[]
        central=QWidget(); self.setCentralWidget(central); outer=QVBoxLayout(central); outer.setContentsMargins(14,9,14,0); outer.setSpacing(8)
        banner=QFrame(objectName='banner'); h=QHBoxLayout(banner); h.setContentsMargins(15,10,15,10)
        icon=QLabel(); icon.setPixmap(self.windowIcon().pixmap(44,44)); h.addWidget(icon)
        brand=QVBoxLayout(); brand.setSpacing(2)
        brand.addWidget(QLabel('Downloader',objectName='brand')); brand.addWidget(QLabel('R E T R O   M O D E R N   /   MULTI-PLATFORM',objectName='subtitle')); h.addLayout(brand,1)
        h.addWidget(QLabel('v'+engine.VERSION+'\nWINDOWS EDITION',objectName='version',alignment=Qt.AlignmentFlag.AlignRight)); outer.addWidget(banner)
        top=QHBoxLayout(); top.setSpacing(12); outer.addLayout(top)
        form=QGroupBox('01  /  다운로드 설정'); g=QGridLayout(form); g.setHorizontalSpacing(8); g.setVerticalSpacing(8); g.setColumnStretch(1,1)
        self.url=QLineEdit(); self.url.setPlaceholderText('YouTube / 치지직 / SOOP / 기타 영상 URL'); self.url.setClearButtonEnabled(True)
        self.platform=QLabel('플랫폼: —',objectName='muted'); g.addWidget(self.platform,6,0,1,4)
        g.addWidget(QLabel('영상 URL'),0,0); g.addWidget(self.url,0,1,1,2); g.addWidget(self.button('붙여넣기',self.paste),0,3)
        self.kind=QComboBox(); self.kind.addItems(['MP4','MP3','M4A','WAV']); self.kind.setCurrentText(self.cfg.get('kind','MP4'))
        self.quality=QComboBox(); self.quality.addItems(['최고 화질','2160p','1440p','1080p','720p','480p','360p']); self.quality.setCurrentText(self.cfg.get('quality','1080p'))
        g.addWidget(QLabel('파일 형식'),1,0); g.addWidget(self.kind,1,1,1,3)
        g.addWidget(QLabel('영상 화질'),2,0); g.addWidget(self.quality,2,1,1,3)
        self.folder=QLineEdit(str(self.cfg.get('folder',Path.home()/'Downloads'))); g.addWidget(QLabel('저장 폴더'),3,0); g.addWidget(self.folder,3,1,1,2); g.addWidget(self.button('찾아보기…',self.browse),3,3)
        preset=QHBoxLayout()
        for name,k,q in [('최고 화질','MP4','최고 화질'),('빠른 저장','MP4','720p'),('음원만','MP3','1080p')]:
            preset.addWidget(self.button(name,lambda checked=False,k=k,q=q:self.preset(k,q)))
        g.addLayout(preset,4,1,1,3)
        command=QHBoxLayout(); command.addWidget(self.button('영상 정보',lambda:self.preview())); command.addWidget(self.button('＋ 대기열 추가',self.add)); command.addWidget(self.button('폴더 열기',self.open_folder)); g.addLayout(command,5,0,1,4)
        top.addWidget(form,6)
        preview=QGroupBox('02  /  영상 정보'); p=QVBoxLayout(preview); p.setSpacing(5)
        self.thumb=QLabel('NO SIGNAL',objectName='thumbnail',alignment=Qt.AlignmentFlag.AlignCenter); self.thumb.setFixedHeight(108); p.addWidget(self.thumb)
        self.title=QLabel('URL을 입력하세요.'); self.title.setWordWrap(True); p.addWidget(self.title)
        self.info=QLabel('재생시간 —  |  용량 —',objectName='muted'); self.info.setWordWrap(True); p.addWidget(self.info); top.addWidget(preview,4)
        qbox=QGroupBox('03  /  다운로드 대기열'); ql=QVBoxLayout(qbox); ql.setSpacing(7)
        self.table=QTableWidget(0,4); self.table.setHorizontalHeaderLabels(['영상 / URL','형식','화질','상태']); self.table.verticalHeader().hide(); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        for i in (1,2,3): self.table.horizontalHeader().setSectionResizeMode(i,QHeaderView.ResizeMode.ResizeToContents)
        self.table.setMinimumHeight(105); ql.addWidget(self.table)
        row=QHBoxLayout(); row.addWidget(self.button('↑ 위로',lambda:self.move(-1))); row.addWidget(self.button('↓ 아래로',lambda:self.move(1))); row.addWidget(self.button('선택 삭제',self.remove)); row.addStretch()
        self.count=QLabel('0개 항목',objectName='muted'); row.addWidget(self.count); ql.addLayout(row); outer.addWidget(qbox,2)
        work=QGroupBox('04  /  작업 상태'); w=QVBoxLayout(work); w.setSpacing(6)
        progress=QHBoxLayout(); self.bar=QProgressBar(); self.bar.setRange(0,100); self.bar.setValue(0); progress.addWidget(self.bar,1); self.transfer=QLabel('속도 —  |  남은 시간 —',objectName='muted'); progress.addWidget(self.transfer); w.addLayout(progress)
        self.log=QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumBlockCount(1200); self.log.setFont(QFont('Consolas',10)); self.log.setMinimumHeight(58); self.log.setMaximumHeight(100); self.log.setPlaceholderText('시스템 로그가 여기에 표시됩니다.'); w.addWidget(self.log)
        outer.addWidget(work,1)
        footer=QHBoxLayout(); self.start_btn=self.button('▶ 다운로드 시작',self.start); self.start_btn.setObjectName('primary'); footer.addWidget(self.start_btn,2); self.stop_btn=self.button('■ 취소',self.stop,False); self.stop_btn.setEnabled(False); footer.addWidget(self.stop_btn)
        footer.addStretch(); footer.addWidget(self.button('필수 도구 설치',self.install_tools)); footer.addWidget(self.button('엔진 업데이트',self.update_engine)); footer.addWidget(self.button('앱 업데이트',lambda:self.check_update(False))); outer.addLayout(footer)
        status=QFrame(objectName='status'); sl=QHBoxLayout(status); sl.setContentsMargins(8,6,8,6); self.status=QLabel('●  준비 완료'); sl.addWidget(self.status,1); self.tools=QLabel(); sl.addWidget(self.tools); self.auto=QCheckBox('자동 업데이트 확인'); self.auto.setChecked(bool(self.cfg.get('auto',True))); sl.addWidget(self.auto); self.dark=QCheckBox('다크 모드'); self.dark.setChecked(bool(self.cfg.get('retro_dark',False))); sl.addWidget(self.dark); outer.addWidget(status)
        filemenu=self.menuBar().addMenu('파일(&F)'); filemenu.addAction('저장 폴더 열기',self.open_folder); filemenu.addAction('종료',self.close)
        toolmenu=self.menuBar().addMenu('도구(&T)'); toolmenu.addAction('필수 도구 설치',self.install_tools); toolmenu.addAction('엔진 업데이트',self.update_engine); toolmenu.addAction('프로그램 업데이트',lambda:self.check_update(False))
        helpmenu=self.menuBar().addMenu('도움말(&H)'); helpmenu.addAction('GitHub Releases',lambda:webbrowser.open('https://github.com/'+engine.REPO+'/releases')); helpmenu.addAction('정보',lambda:QMessageBox.information(self,'Retro Modern','Downloader '+engine.VERSION+'\nRetro Modern / Qt\n다운로드 권한이 있는 콘텐츠에만 사용하세요.'))
        self.dark.toggled.connect(self.apply_theme); self.kind.currentTextChanged.connect(self.format_changed); self.quality.currentTextChanged.connect(self.invalidate_preview); self.url.textChanged.connect(self.invalidate_preview); self.url.returnPressed.connect(self.preview)
        self.apply_theme(); self.format_changed(); self.refresh_tools()
        self.poll_timer=QTimer(self); self.poll_timer.timeout.connect(self.poll); self.poll_timer.start(80)
        self.preview_timer=QTimer(self); self.preview_timer.setSingleShot(True); self.preview_timer.timeout.connect(self.auto_preview); self.url.textChanged.connect(lambda:self.preview_timer.start(750))
        if self.auto.isChecked() and '--smoke-test' not in sys.argv: QTimer.singleShot(600,self.auto_check)

    def button(self,label,fn,lock=True):
        b=QPushButton(label); b.clicked.connect(fn)
        if lock: self.actions.append(b)
        return b
    def apply_theme(self,*_): QApplication.instance().setStyleSheet(stylesheet(self.dark.isChecked()))
    def refresh_tools(self):
        ok=all(engine.tool_path(x) for x in ('ffmpeg','ffprobe','deno')); self.tools.setText('FFmpeg / Deno: '+('READY' if ok else '설치 필요'))
    def invalidate_preview(self,*_):
        self.preview_key=None; self.platform.setText('플랫폼: '+engine.platform_for(self.url.text().strip())); self.title.setText('영상 정보 확인 대기'); self.info.setText('재생시간 —  |  용량 —'); self.thumb.setPixmap(QPixmap()); self.thumb.setText('NO SIGNAL')
    def format_changed(self,*_):
        self.quality.setEnabled(self.kind.currentText()=='MP4' and not self.busy); self.invalidate_preview()
    def preset(self,k,q): self.kind.setCurrentText(k); self.quality.setCurrentText(q)
    def paste(self): self.url.setText(QApplication.clipboard().text().strip())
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
        return (u,self.quality.currentText(),self.kind.currentText(),d)
    def emit(self,k,v): self.events.put((k,v))
    def set_busy(self,value,cancelable=False):
        self.busy=value
        for w in self.actions+[self.url,self.folder,self.kind]: w.setEnabled(not value)
        self.quality.setEnabled(not value and self.kind.currentText()=='MP4'); self.stop_btn.setEnabled(value and cancelable)
    def launch(self,label,fn,cancelable=False):
        if self.busy:return False
        self.cancel.clear(); self.set_busy(True,cancelable); self.status.setText('●  '+label)
        def work():
            try:fn(); self.emit('done','취소됨' if self.cancel.is_set() else '완료')
            except Exception as e:self.emit('log',str(e)); self.emit('done','실패 — 로그 확인')
        threading.Thread(target=work,daemon=True).start();return True
    def auto_preview(self):
        if not self.busy and self.job(True) and all(engine.tool_path(x) for x in ('ffmpeg','ffprobe','deno')):self.preview(True)
    def preview(self,quiet=False):
        j=self.job(quiet)
        if not j:return
        if self.preview_key==j[:3]:return
        self.title.setText('영상 정보를 불러오는 중…')
        def work():
            engine.engine_ready(); cmd=engine.base_command()+engine.format_args(j[1],j[2])+['--skip-download','--dump-single-json','--',engine.normalize_url(j[0])]
            r=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace',creationflags=engine.FLAGS,timeout=90)
            if r.returncode: raise RuntimeError(r.stderr)
            x=json.loads(r.stdout); duration=engine.duration_label(x); data=b''
            if (x.get('thumbnail') or '').startswith('https://'):
                try:
                    with engine.request(x['thumbnail']) as f:data=f.read(4*1024*1024)
                except Exception:pass
            self.emit('preview',(j[:3],x.get('title',''),f'{engine.platform_for(j[0])}  |  {duration}  |  {engine.estimated_size(x)}'+(' (변환 전)' if j[2]!='MP4' else ''),data))
        self.launch('영상 정보 확인 중',work)
    def add(self):
        if self.busy:return
        j=self.job()
        if j:
            title=self.title.text() if self.preview_key==j[:3] else j[0]
            self.jobs.append((j,title,'대기'));self.redraw();self.url.clear()
    def redraw(self):
        self.table.setRowCount(len(self.jobs))
        for i,(j,title,status) in enumerate(self.jobs):
            for col,v in enumerate(('['+engine.platform_for(j[0])+'] '+title,j[2],j[1] if j[2]=='MP4' else '—',status)):
                item=QTableWidgetItem(v);item.setToolTip(j[0] if col==0 else v);self.table.setItem(i,col,item)
        self.count.setText(f'{len(self.jobs)}개 항목')
    def move(self,delta):
        i=self.table.currentRow(); n=i+delta
        if not self.busy and i>=0 and 0<=n<len(self.jobs):
            self.jobs[i],self.jobs[n]=self.jobs[n],self.jobs[i];self.redraw();self.table.selectRow(n)
    def remove(self):
        i=self.table.currentRow()
        if not self.busy and i>=0:self.jobs.pop(i);self.redraw()
    def start(self):
        if self.busy:return
        if not self.jobs:
            j=self.job()
            if not j:return
            self.jobs.append((j,self.title.text() if self.preview_key==j[:3] else j[0],'대기'));self.redraw()
        todo=[(i,j) for i,(j,_,s) in enumerate(self.jobs) if s!='완료']
        if not todo:QMessageBox.information(self,'대기열','새 영상을 추가하세요.');return
        def work():
            engine.engine_ready(); failures=0
            for i,(u,q,k,d) in todo:
                if self.cancel.is_set():break
                self.emit('row',(i,'다운로드 중'));self.emit('progress',0);self.emit('log',u)
                try:
                    Path(d).mkdir(parents=True,exist_ok=True)
                    cmd=engine.base_command()+engine.format_args(q,k)+['--newline','--progress','--windows-filenames','-P',d,'-o','%(title).160B [%(extractor_key)s-%(id)s].%(ext)s','--',engine.normalize_url(u)]
                    with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',creationflags=engine.FLAGS) as p:
                        self.proc=p
                        if self.cancel.is_set():self.kill(p)
                        for line in p.stdout:
                            self.emit('log',line.rstrip())
                            m=re.search(r'\[download\]\s+(\d+(?:\.\d+)?)%',line)
                            if m:self.emit('progress',float(m.group(1)))
                            speed=re.search(r'\bat\s+(\S+/s)',line); eta=re.search(r'\bETA\s+(\S+)',line)
                            if speed or eta:self.emit('transfer',f"속도 {speed.group(1) if speed else '—'}  |  남은 시간 {eta.group(1) if eta else '—'}")
                        rc=p.wait()
                    self.proc=None
                    if self.cancel.is_set():self.emit('row',(i,'취소'))
                    elif rc:failures+=1;self.emit('row',(i,'실패'))
                    else:self.emit('progress',100);self.emit('row',(i,'완료'))
                except Exception as e:
                    self.proc=None;failures+=1;self.emit('row',(i,'실패'));self.emit('log',str(e))
            if failures:raise RuntimeError(f'{failures}개 다운로드 실패')
        self.launch('다운로드 중',work,True)
    def kill(self,p):
        if p.poll() is None:
            subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=engine.FLAGS)
    def stop(self):
        self.cancel.set()
        if self.proc:threading.Thread(target=self.kill,args=(self.proc,),daemon=True).start()
    def install_tools(self):
        if self.busy:return
        if QMessageBox.question(self,'설치','winget으로 FFmpeg와 Deno를 설치할까요? 설치 후 앱을 다시 시작하세요.')!=QMessageBox.StandardButton.Yes:return
        def work():
            for package in ('Gyan.FFmpeg','DenoLand.Deno'):
                r=subprocess.run(['winget','install','-e','--id',package,'--accept-package-agreements','--accept-source-agreements'],capture_output=True,text=True,errors='replace',creationflags=engine.FLAGS)
                self.emit('log',r.stdout+r.stderr)
                if r.returncode:raise RuntimeError(f'{package} 설치 결과를 확인하세요.')
        self.launch('필수 도구 설치 중',work)
    def update_engine(self):self.launch('엔진 업데이트',lambda:self.emit('log',engine.engine_ready(True)))
    def lookup_update(self,silent):
        try:
            r=engine.release(engine.REPO);v=engine.version(r['tag_name'])
            if v and v>engine.version(engine.VERSION):self.emit('update',r)
            elif not silent:self.emit('log','최신 버전입니다.')
        except Exception as e:self.emit('log','프로그램 업데이트 확인 실패: '+str(e))
    def auto_check(self):
        def work():
            try:self.emit('log',engine.engine_ready(True))
            except Exception as e:self.emit('log','엔진: '+str(e))
            self.lookup_update(True)
        self.launch('자동 업데이트 확인 중',work)
    def check_update(self,silent):self.launch('프로그램 업데이트 확인',lambda:self.lookup_update(silent))
    def apply_update(self,r):
        if not getattr(sys,'frozen',False):webbrowser.open('https://github.com/'+engine.REPO+'/releases');return
        if QMessageBox.question(self,'업데이트',f"{r['tag_name']} 버전으로 업데이트하고 재실행할까요?")!=QMessageBox.StandardButton.Yes:return
        def work():
            target=Path(sys.executable);new=target.with_name(target.name+'.new');engine.verified_download(r,engine.REPO,engine.release_asset_name(r),'SHA256SUMS.txt',new);self.emit('replace',(str(target),str(new)))
        self.launch('업데이트 다운로드 중',work)
    def replace(self,paths):
        old,new=paths
        self.save()
        updater.begin_update(old,new,engine.HOME)
        self.allow_close=True
        self.close()
    def poll(self):
        updates=[]
        for _ in range(150):
            try:k,v=self.events.get_nowait()
            except queue.Empty:break
            if k=='log':self.log.appendPlainText(v)
            elif k=='progress':self.bar.setValue(int(v))
            elif k=='transfer':self.transfer.setText(v)
            elif k=='preview':
                key,title,info,data=v
                if key==(self.url.text().strip(),self.quality.currentText(),self.kind.currentText()):
                    self.preview_key=key;self.title.setText(title);self.info.setText(info)
                    pix=QPixmap()
                    if data and pix.loadFromData(data):
                        self.thumb.setPixmap(pix.scaled(self.thumb.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            elif k=='row':
                i,s=v;j,t,_=self.jobs[i];self.jobs[i]=(j,t,s);self.table.item(i,3).setText(s)
            elif k=='done':
                self.set_busy(False);self.status.setText('●  '+v);self.transfer.setText('속도 —  |  남은 시간 —');self.refresh_tools()
                if v.startswith('실패') and self.preview_key is None and self.title.text()=='영상 정보를 불러오는 중…':self.title.setText('정보 확인 실패 — 로그 확인')
            elif k=='update':updates.append(v)
            elif k=='replace':
                try:self.replace(v);return
                except Exception as e:
                    self.log.appendPlainText(str(e));self.set_busy(False);self.status.setText('●  업데이트 실패');QMessageBox.warning(self,'업데이트 실패',str(e))
        for r in updates:
            if self.busy:self.events.put(('update',r))
            else:self.apply_update(r)
    def save(self):
        engine.HOME.mkdir(parents=True,exist_ok=True)
        engine.CONFIG.write_text(json.dumps(dict(folder=self.folder.text(),quality=self.quality.currentText(),kind=self.kind.currentText(),retro_dark=self.dark.isChecked(),auto=self.auto.isChecked()),ensure_ascii=False),encoding='utf-8')
    def closeEvent(self,event):
        if self.busy and not self.allow_close:
            QMessageBox.information(self,'작업 중','작업이 끝난 뒤 종료하세요. 다운로드는 취소할 수 있습니다.');event.ignore();return
        try:self.save()
        except OSError as e:QMessageBox.warning(self,'설정 저장 실패',str(e))
        event.accept()

def run():
    app=QApplication(sys.argv);app.setApplicationName('Downloader');app.setStyle('Fusion');app.setFont(QFont('Segoe UI',10))
    win=Window();win.show()
    if '--smoke-test' in sys.argv:
        win.allow_close=True
        QTimer.singleShot(1000,app.quit)
    def ready():
        try:updater.report_ready()
        except OSError as e:win.log.appendPlainText('Update startup signal: '+str(e))
    QTimer.singleShot(150,ready)
    sys.exit(app.exec())
