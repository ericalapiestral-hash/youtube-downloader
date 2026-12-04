"""MONO local clip editor: asynchronous probe and still-frame preview."""
import json
import math
from pathlib import Path
from PySide6.QtCore import Qt,QProcess,QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QPushButton,
    QLineEdit,QDoubleSpinBox,QSlider,QComboBox,QCheckBox,QFileDialog,QMessageBox,QGroupBox)
import media_edit as edit

def clock(s):
    ms=max(0,round(s*1000));h,ms=divmod(ms,3600000);m,ms=divmod(ms,60000);sec,ms=divmod(ms,1000)
    return f'{h:02}:{m:02}:{sec:02}.{ms:03}'

class EditorDialog(QDialog):
    def __init__(self,parent,ffdir,source=None,folder=None):
        super().__init__(parent)
        self.setWindowTitle('Connector · 미디어 편집');self.resize(760,700);self.setMinimumSize(520,560)
        self.ffdir=ffdir;self.folder=folder or str(Path.home());self.info=None;self.source=None;self.result_data=None
        self.probe=QProcess(self);self.frame=QProcess(self)
        self.probe.finished.connect(self.probed);self.probe.errorOccurred.connect(self.probe_error)
        self.frame.finished.connect(self.frame_done);self.frame.errorOccurred.connect(self.frame_error)
        self.frame_generation=0;self.frame_pending=False;self.closing=False
        root=QVBoxLayout(self);root.setContentsMargins(20,20,20,20);root.setSpacing(10)
        root.addWidget(QLabel('미디어 편집 · 원본 보존',objectName='phase'))
        row=QHBoxLayout();self.path=QLineEdit();self.path.setReadOnly(True);self.path.setPlaceholderText('편집할 영상 또는 음원을 선택하세요');row.addWidget(self.path,1)
        self.browse_btn=QPushButton('파일 선택');self.browse_btn.clicked.connect(self.browse);row.addWidget(self.browse_btn);root.addLayout(row)
        self.details=QLabel('파일 정보 대기',objectName='muted');self.details.setWordWrap(True);root.addWidget(self.details)
        self.preview=QLabel('프레임 미리보기',objectName='thumbnail',alignment=Qt.AlignmentFlag.AlignCenter);self.preview.setMinimumHeight(160);self.preview.setMaximumHeight(240);root.addWidget(self.preview,1)
        row=QHBoxLayout();self.position=QLabel('00:00:00.000');row.addWidget(self.position);row.addStretch();self.duration=QLabel('—',objectName='muted');row.addWidget(self.duration);root.addLayout(row)
        self.seek=QSlider(Qt.Orientation.Horizontal);self.seek.setRange(0,0);self.seek.valueChanged.connect(self.seek_changed);root.addWidget(self.seek)
        box=QGroupBox('편집 구간');form=QFormLayout(box);form.setContentsMargins(16,24,16,12)
        self.start=QDoubleSpinBox();self.end=QDoubleSpinBox()
        for name,spin in [('시작 (초)',self.start),('종료 (초)',self.end)]:
            spin.setDecimals(3);spin.setRange(0,0);spin.setSingleStep(.1)
            row=QHBoxLayout();row.addWidget(spin,1);btn=QPushButton('현재 위치 지정');btn.clicked.connect(lambda checked=False,s=spin:s.setValue(self.seek.value()/1000));row.addWidget(btn);form.addRow(name,row)
            spin.valueChanged.connect(self.update_range)
        self.range_label=QLabel('선택 구간 —',objectName='muted');form.addRow(self.range_label);root.addWidget(box)
        box=QGroupBox('내보내기');form=QFormLayout(box);form.setContentsMargins(16,24,16,12)
        self.format=QComboBox();self.format.addItems([x.upper() for x in edit.FORMATS]);form.addRow('저장 형식',self.format)
        self.fast=QCheckBox('빠른 자르기 (무인코딩 · 키프레임 단위)');self.fast.setChecked(False);form.addRow(self.fast)
        self.note=QLabel('정확한 구간 자르기는 재인코딩하며, 원본 파일은 변경하지 않습니다.');self.note.setWordWrap(True);form.addRow(self.note);root.addWidget(box)
        row=QHBoxLayout();self.export_btn=QPushButton('편집 파일 저장');self.export_btn.setObjectName('primary');self.export_btn.clicked.connect(self.submit);row.addWidget(self.export_btn,1)
        self.close_btn=QPushButton('닫기');self.close_btn.clicked.connect(self.reject);row.addWidget(self.close_btn);root.addLayout(row)
        self.format.currentTextChanged.connect(self.update_range)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(250);self.timer.timeout.connect(self.request_frame)
        self.update_range()
        if source:QTimer.singleShot(0,lambda:self.load(source))

    def browse(self):
        path,_=QFileDialog.getOpenFileName(self,'편집 파일 선택',self.folder,'미디어 파일 (*.mp4 *.mkv *.webm *.mov *.avi *.ts *.m4v *.flv *.wmv *.mp3 *.m4a *.wav *.aac *.flac *.ogg *.opus *.wma)')
        if path:self.load(path)
    def load(self,path):
        if self.closing or self.probe.state()!=QProcess.ProcessState.NotRunning:return
        try:self.source=edit.source_path(path)
        except (OSError,ValueError) as e:QMessageBox.warning(self,'파일 오류',str(e));return
        self.info=None;self.timer.stop();self.frame_generation+=1;self.frame_pending=False
        if self.frame.state()!=QProcess.ProcessState.NotRunning:self.frame.kill()
        self.path.setText(str(self.source));self.folder=str(self.source.parent);self.preview.setText('파일 확인 중…')
        self.details.setText('FFprobe 분석 중…');self.duration.setText('—');self.browse_btn.setEnabled(False);self.update_range()
        cmd=edit.probe_command(self.ffdir,self.source);self.probe.start(cmd[0],cmd[1:])
    def probe_error(self,*_):
        if self.closing:return
        self.info=None;self.details.setText('FFprobe를 실행하지 못했습니다.');self.browse_btn.setEnabled(True);self.update_range()
    def probed(self,code,status):
        if self.closing:return
        self.browse_btn.setEnabled(True)
        try:
            if code or status!=QProcess.ExitStatus.NormalExit:raise ValueError('파일 분석 실패: '+bytes(self.probe.readAllStandardError()).decode('utf-8','replace')[-300:])
            self.info=edit.probe_info(json.loads(bytes(self.probe.readAllStandardOutput())))
            v=self.info['video'];a=self.info['audio'];d=self.info['duration']
            self.details.setText((f"{v.get('width','—')} × {v.get('height','—')} · {v.get('codec_name','영상')}" if v else '음원 파일')+(' · '+str(a.get('codec_name','음원')) if a else ' · 음원 없음'))
            self.duration.setText(clock(d));self.seek.setRange(0,round(d*1000));self.seek.setValue(0)
            for spin in (self.start,self.end):spin.setRange(0,round(d,3))
            self.start.setValue(0);self.end.setValue(d)
            self.format.setCurrentText('MP4' if v else 'MP3')
            if v:self.request_frame()
            else:self.preview.setText('음원 파일 · 프레임 없음')
        except (ValueError,TypeError,KeyError) as e:self.info=None;self.details.setText(str(e));self.preview.setText('미리보기 없음')
        self.update_range()
    def seek_changed(self,value):
        self.position.setText(clock(value/1000))
        if self.info and self.info['video']:self.timer.start()
    def request_frame(self):
        if self.closing or not self.info or not self.info['video']:return
        if self.frame.state()!=QProcess.ProcessState.NotRunning:self.frame_pending=True;return
        self.frame_pending=False;self.frame_token=self.frame_generation
        pos=min(self.seek.value()/1000,max(0,self.info['duration']-.05))
        cmd=edit.frame_command(self.ffdir,self.source,pos);self.frame.start(cmd[0],cmd[1:])
    def frame_error(self,*_):
        if not self.closing:self.preview.setText('프레임 미리보기 실패')
    def frame_done(self,code,status):
        if self.closing:return
        data=bytes(self.frame.readAllStandardOutput());self.frame.readAllStandardError()
        if self.info and self.frame_token==self.frame_generation and not self.frame_pending:
            pix=QPixmap()
            if not code and pix.loadFromData(data):self.preview.setPixmap(pix.scaled(self.preview.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            else:self.preview.setText('프레임 미리보기 없음')
        if self.frame_pending:self.request_frame()
    def update_range(self,*_):
        valid=False;fmt=self.format.currentText().lower()
        if self.info:
            try:
                a,b=edit.range_check(self.start.value(),self.end.value(),self.info['duration'])
                valid=bool(self.info['audio'] if '.'+fmt in edit.AUDIO else self.info['video'])
                self.range_label.setText(f'{clock(a)} → {clock(b)} · {clock(b-a)}')
            except ValueError:self.range_label.setText('시작·종료 지점을 확인하세요.')
        self.seek.setEnabled(bool(self.info and self.info['video']))
        self.start.setEnabled(bool(self.info));self.end.setEnabled(bool(self.info))
        allowed=bool(self.info and self.info['video'] and fmt in ('mp4','mkv','webm') and self.source.suffix.lower()=='.'+fmt)
        self.fast.setEnabled(allowed)
        if not allowed:self.fast.setChecked(False)
        self.export_btn.setEnabled(valid)
    def submit(self):
        if not self.info:return
        try:a,b=edit.range_check(self.start.value(),self.end.value(),self.info['duration'])
        except ValueError as e:QMessageBox.warning(self,'편집 구간',str(e));return
        fmt=self.format.currentText().lower()
        default=self.source.with_name(self.source.stem+' - edited.'+fmt)
        path,_=QFileDialog.getSaveFileName(self,'편집 파일 저장',str(default),fmt.upper()+' 파일 (*.'+fmt+')')
        if not path:return
        dest=Path(path)
        if dest.suffix.lower()!='.'+fmt:dest=dest.with_name(dest.name+'.'+fmt)
        dest=dest.resolve()
        if dest==self.source or dest.exists():QMessageBox.warning(self,'저장 경로','원본 또는 기존 파일을 덮어쓰지 않습니다. 새 이름을 선택하세요.');return
        self.result_data=dict(source=self.source,destination=dest,start=a,end=b,info=self.info,fmt=fmt,fast=self.fast.isChecked())
        self.accept()
    def done(self,result):
        self.closing=True;self.timer.stop()
        for p in (self.probe,self.frame):
            if p.state()!=QProcess.ProcessState.NotRunning:p.kill();p.waitForFinished(2000)
        super().done(result)
