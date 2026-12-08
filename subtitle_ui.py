"""Dedicated subtitle workspace with Unicode cue table and playback."""
import json,subprocess
from pathlib import Path
from PySide6.QtCore import QSignalBlocker,Qt,QUrl
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QPushButton,QTableWidget,QTableWidgetItem,QHeaderView,QSplitter,QWidget,QSlider,QFontComboBox,QSpinBox,QComboBox,QFileDialog,QMessageBox,QAbstractItemView)
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
import media_edit as edit
import subtitle_model as sub

class SubtitleDialog(QDialog):
    def __init__(self,parent,ffdir,source=None,folder=None):
        super().__init__(parent);self.ffdir=ffdir;self.folder=folder or str(Path.home());self.source=None;self.info=None;self.result_data=None;self.dirty=False
        self.preview_cues = []
        self.setWindowTitle('Connector Subtitle');self.resize(1050,760);self.setMinimumSize(660,550)
        root=QVBoxLayout(self);root.setContentsMargins(16,16,16,16);root.setSpacing(10)
        def btn(layout,text,fn):
            b=QPushButton(text);b.clicked.connect(fn);layout.addWidget(b);return b
        bar=QHBoxLayout();bar.addWidget(QLabel('SUBTITLE / 자막 편집',objectName='phase'));bar.addStretch();btn(bar,'영상 열기',self.open_video);btn(bar,'자막 불러오기',self.import_sub);btn(bar,'자막 파일 저장',self.save_sub);root.addLayout(bar)
        split=QSplitter(Qt.Orientation.Horizontal);root.addWidget(split,1)
        left=QWidget();l=QVBoxLayout(left);self.title=QLabel('영상 선택 · 자막만 제작할 수도 있습니다.');self.title.setWordWrap(True);l.addWidget(self.title)
        self.video=QVideoWidget();self.video.setMinimumHeight(160);l.addWidget(self.video,1)
        self.player=QMediaPlayer(self);self.audio=QAudioOutput(self);self.player.setAudioOutput(self.audio);self.player.setVideoOutput(self.video)
        self.preview=QLabel('자막 텍스트 미리보기 (영상 아래)',alignment=Qt.AlignmentFlag.AlignCenter,objectName='thumbnail');self.preview.setWordWrap(True);self.preview.setMinimumHeight(68);l.addWidget(self.preview)
        self.seek=QSlider(Qt.Orientation.Horizontal);self.seek.setRange(0,0);self.seek.sliderMoved.connect(self.player.setPosition);l.addWidget(self.seek)
        row=QHBoxLayout();btn(row,'재생 / 일시정지',self.play);self.time=QLabel('00:00:00.000');row.addWidget(self.time);l.addLayout(row)
        form=QFormLayout();self.font=QFontComboBox();self.font.setCurrentFont(QFont('Malgun Gothic'));form.addRow('글꼴 (설치된 폰트)',self.font)
        self.size=QSpinBox();self.size.setRange(12,120);self.size.setValue(48);form.addRow('크기 (1080p 기준)',self.size)
        self.outline=QSpinBox();self.outline.setRange(0,8);self.outline.setValue(2);form.addRow('외곽선',self.outline)
        self.color=QComboBox()
        for label,value in [('흰색','white'),('노란색','yellow'),('검은색','black')]:self.color.addItem(label,value)
        form.addRow('글자 색상',self.color);self.position=QComboBox();self.position.addItem('하단 중앙','bottom');self.position.addItem('상단 중앙','top');form.addRow('위치',self.position);l.addLayout(form);split.addWidget(left)
        right=QWidget();r=QVBoxLayout(right);r.addWidget(QLabel('자막 목록 · 시간 및 텍스트 직접 편집'))
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(['시작','종료','자막 내용']);self.table.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch);self.table.setColumnWidth(0,125);self.table.setColumnWidth(1,125);self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.table.setWordWrap(True);self.table.verticalHeader().setDefaultSectionSize(48);r.addWidget(self.table,1)
        row=QHBoxLayout();btn(row,'＋ 추가',self.add);btn(row,'삭제',self.remove);btn(row,'시작 싱크',lambda:self.set_time(0));btn(row,'종료 싱크',lambda:self.set_time(1));r.addLayout(row)
        row=QHBoxLayout();btn(row,'선택 자막 위치로 이동',self.go);btn(row,'시간순 정렬',self.sort);r.addLayout(row)
        self.note=QLabel('한국어 · 日本語 · English 등 Unicode 입력 지원\n시간: HH:MM:SS.mmm · 셀을 더블 클릭해 편집',objectName='muted');self.note.setWordWrap(True);r.addWidget(self.note);split.addWidget(right);split.setSizes([480,570])
        row=QHBoxLayout();self.mode=QComboBox();self.mode.addItem('영상에 자막 입히기 · MP4','burn');self.mode.addItem('선택형 자막 포함 · MKV','soft');row.addWidget(self.mode,1);self.export=btn(row,'영상 내보내기',self.submit);self.export.setObjectName('primary');self.export.setEnabled(False);btn(row,'닫기',self.reject);root.addLayout(row)
        self.table.itemChanged.connect(self.table_changed);self.player.positionChanged.connect(self.position_changed);self.player.durationChanged.connect(lambda d:self.seek.setRange(0,int(d)));self.player.errorOccurred.connect(lambda *_:self.note.setText('미리보기 코덱 오류 · FFmpeg 내보내기는 별도 가능'))
        for signal in (self.font.currentFontChanged,self.size.valueChanged,self.outline.valueChanged,self.color.currentIndexChanged,self.position.currentIndexChanged):signal.connect(self.changed)
        if source and Path(source).suffix.lower() in edit.VIDEO:self.load_video(source)
    def style(self):
        return dict(font=self.font.currentFont().family(),size=self.size.value(),outline=self.outline.value(),color=self.color.currentData(),position=self.position.currentData())
    def rows(self):
        return [sub.cue(sub.parse_time(self.table.item(i,0).text()),sub.parse_time(self.table.item(i,1).text()),self.table.item(i,2).text()) for i in range(self.table.rowCount())]
    def insert(self,c):
        i=self.table.rowCount();self.table.insertRow(i)
        for j,v in enumerate((sub.stamp(c['start']),sub.stamp(c['end']),c['text'])):self.table.setItem(i,j,QTableWidgetItem(v))
    def table_changed(self, *_):
        cues = []
        for row in range(self.table.rowCount()):
            start, end, text = (self.table.item(row, column) for column in range(3))
            if start is None or end is None or text is None:
                continue
            try:
                start_ms = sub.parse_time(start.text())
                end_ms = sub.parse_time(end.text())
            except ValueError:
                continue
            if start_ms < end_ms:
                cues.append((start_ms, end_ms, text.text()))
        self.preview_cues = cues
        self.changed()

    def changed(self,*_):
        self.dirty=True;self.position_changed(self.player.position())
    def load_video(self,p):
        try:
            p=edit.source_path(p)
            cmd=edit.probe_command(self.ffdir,p);result=subprocess.run(cmd,capture_output=True,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if result.returncode:raise ValueError('영상 분석 실패')
            info=edit.probe_info(json.loads(result.stdout))
            if not info['video']:raise ValueError('영상 파일을 선택하세요.')
            self.source=p;self.info=info;self.title.setText(p.name);self.player.setSource(QUrl.fromLocalFile(str(p)));self.export.setEnabled(True)
        except Exception as e:QMessageBox.warning(self,'영상 오류',str(e))
    def open_video(self):
        p,_=QFileDialog.getOpenFileName(self,'영상 선택',self.folder,'영상 (*.mp4 *.mkv *.webm *.mov *.avi *.ts *.m4v *.flv *.wmv)')
        if p:self.load_video(p)
    def play(self):
        if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:self.player.pause()
        else:self.player.play()
    def position_changed(self,p):
        self.time.setText(sub.stamp(p))
        if not self.seek.isSliderDown():self.seek.setValue(p)
        texts = [text for start, end, text in self.preview_cues if start <= p < end]
        self.preview.setText('\n'.join(texts) or '—')
        self.preview.setFont(QFont(self.font.currentFont().family(),max(10,self.size.value()//3)))
    def add(self):
        if self.table.rowCount()>=sub.MAX_CUES:return
        a = self.player.position()
        with QSignalBlocker(self.table):
            self.insert(sub.cue(a, a + 3000, '새 자막'))
        self.table.selectRow(self.table.rowCount() - 1)
        self.table_changed()
    def remove(self):
        i=self.table.currentRow()
        if i >= 0:
            self.table.removeRow(i)
            self.table_changed()
    def set_time(self,col):
        i=self.table.currentRow()
        if i>=0:self.table.item(i,col).setText(sub.stamp(self.player.position()))
    def go(self):
        i=self.table.currentRow()
        if i>=0:
            try:self.player.setPosition(sub.parse_time(self.table.item(i,0).text()))
            except ValueError as e:QMessageBox.warning(self,'싱크',str(e))
    def replace_rows(self,rows):
        with QSignalBlocker(self.table):
            self.table.setRowCount(0)
            for cue in rows:
                self.insert(cue)
        self.table_changed()
    def sort(self):
        try:self.replace_rows(sorted(self.rows(),key=lambda c:c['start']))
        except ValueError as e:QMessageBox.warning(self,'자막',str(e))
    def import_sub(self):
        if self.dirty and QMessageBox.question(self,'불러오기','현재 자막 목록을 교체할까요?')!=QMessageBox.StandardButton.Yes:return
        p,_=QFileDialog.getOpenFileName(self,'자막 불러오기',self.folder,'자막 (*.srt *.ass *.vtt)')
        if p:
            try:self.replace_rows(sub.read(p));self.note.setText('자막 시간과 텍스트를 가져왔습니다. ASS 개별 스타일은 현재 스타일로 통일합니다.')
            except Exception as e:QMessageBox.warning(self,'불러오기 실패',str(e))
    def save_sub(self):
        p,chosen=QFileDialog.getSaveFileName(self,'자막 저장',str(Path(self.folder)/'Subtitles.srt'),'SRT (*.srt);;ASS (*.ass);;WebVTT (*.vtt)')
        if not p:return False
        try:
            dest=Path(p);fmt=dest.suffix.lower().lstrip('.')
            if fmt not in ('srt','ass','vtt'):
                fmt='ass' if chosen.startswith('ASS') else 'vtt' if chosen.startswith('WebVTT') else 'srt';dest=dest.with_name(dest.name+'.'+fmt)
            data=sub.serialize(self.rows(),fmt,self.style())
            with dest.open('x',encoding='utf-8',newline='\n') as f:f.write(data)
            self.dirty=False;return True
        except Exception as e:QMessageBox.warning(self,'저장 실패',str(e));return False
    def may_close(self):
        if not self.dirty:return True
        answer=QMessageBox.question(self,'자막 편집','편집한 자막을 별도 파일로 저장할까요?',QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
        return answer==QMessageBox.StandardButton.Discard or (answer==QMessageBox.StandardButton.Save and self.save_sub())
    def submit(self):
        if not self.source:return
        try:
            rows=self.rows()
            if any(c['end']>round(self.info['duration']*1000)+100 for c in rows):raise ValueError('영상 길이를 넘는 자막이 있습니다.')
            data=sub.serialize(rows,'ass',self.style())
        except Exception as e:QMessageBox.warning(self,'자막 확인',str(e));return
        mode=self.mode.currentData();ext='.mp4' if mode=='burn' else '.mkv'
        p,_=QFileDialog.getSaveFileName(self,'영상 저장',str(self.source.with_name(self.source.stem+' - subtitled'+ext)),ext[1:].upper()+' (*'+ext+')')
        if not p:return
        dest=Path(p).resolve()
        if dest.suffix.lower()!=ext:dest=dest.with_name(dest.name+ext)
        if dest.exists():QMessageBox.warning(self,'저장','새 파일 이름을 선택하세요.');return
        if not self.may_close():return
        self.result_data=dict(subtitle=data,mode=mode,source=self.source,destination=dest,info=self.info,fmt=ext[1:])
        self.player.stop();self.player.setSource(QUrl());self.accept()
    def reject(self):
        if self.may_close():self.player.stop();self.player.setSource(QUrl());super().reject()
