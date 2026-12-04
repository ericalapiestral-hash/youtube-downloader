"""Connector Studio, an independent non-destructive sequence workspace."""
import json,subprocess
from pathlib import Path
from PySide6.QtCore import Qt,QUrl,QRectF
from PySide6.QtGui import QPainter,QColor,QPen,QShortcut,QKeySequence
from PySide6.QtWidgets import (QDialog,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QSplitter,QLabel,QPushButton,QListWidget,QSlider,QDoubleSpinBox,QComboBox,QFileDialog,QMessageBox,QProgressDialog,QScrollArea,QGroupBox,QApplication)
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
import media_edit as edit
import studio_model as model
from editor_ui import clock

class Timeline(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.setMinimumHeight(144);self.setMouseTracking(True)
    def update_width(self):
        self.setMinimumWidth(max(560,min(18000,int(model.duration(self.owner.project.clips)*self.owner.zoom.value()/10)+90)));self.update()
    def geometry_rows(self):
        clips=self.owner.project.clips
        scale=max(.01,(self.width()-84)/max(.01,model.duration(clips)))
        x=78;rows=[]
        for c in clips:
            w=(c['end']-c['start'])*scale;rows.append((x,w));x+=w
        return rows
    def paintEvent(self,event):
        p=QPainter(self);dark=self.owner.parent().dark.isChecked() if self.owner.parent() and hasattr(self.owner.parent(),'dark') else True
        bg='#16171A' if dark else '#F3F3F4';fg='#E5E5E7' if dark else '#232427';muted='#A5A7AD' if dark else '#65666C'
        p.fillRect(self.rect(),QColor(bg));p.setPen(QColor(muted))
        p.drawText(10,51,'V1');p.drawText(10,99,'A1')
        rows=self.geometry_rows();total=model.duration(self.owner.project.clips)
        if total:
            for j in range(6):
                x=78+(self.width()-84)*j/5;p.drawText(int(x),16,clock(total*j/5)[:8]);p.drawLine(int(x),22,int(x),126)
        for i,(x,w) in enumerate(rows):
            c=self.owner.project.clips[i];selected=i==self.owner.sequence.currentRow()
            for y in (30,78):
                r=QRectF(x+1,y,max(1,w-2),40)
                p.fillRect(r,QColor(('#A5B7D0' if y==30 else '#87B4A0') if selected else ('#4B586D' if y==30 else '#385D50')))
                p.setPen(QColor('#FFFFFF' if not selected else '#141619'))
                if y==30 and w>30:p.drawText(r.adjusted(5,0,-4,0),Qt.AlignmentFlag.AlignVCenter,p.fontMetrics().elidedText(Path(c['path']).name,Qt.TextElideMode.ElideRight,max(0,int(w-12))))
                if y==78 and w>48:p.drawText(r.adjusted(5,0,-4,0),Qt.AlignmentFlag.AlignVCenter,'연결 음원' if c['info'].get('audio') else '무음')
        i=self.owner.sequence.currentRow()
        if 0<=i<len(rows):
            c=self.owner.project.clips[i];x,w=rows[i];pos=self.owner.player.position()/1000
            px=x+w*min(1,max(0,(pos-c['start'])/(c['end']-c['start'])))
            p.setPen(QPen(QColor('#E8A75C'),2));p.drawLine(int(px),20,int(px),126)
        p.end()
    def mousePressEvent(self,event):
        for i,(x,w) in enumerate(self.geometry_rows()):
            if x<=event.position().x()<=x+w:
                self.owner.sequence.setCurrentRow(i)
                c=self.owner.project.clips[i]
                self.owner.seek_to(c['start']+(c['end']-c['start'])*min(1,max(0,(event.position().x()-x)/max(w,1))))
                return

class StudioDialog(QDialog):
    def __init__(self,parent,ffdir,source=None,folder=None):
        super().__init__(parent);self.ffdir=ffdir;self.folder=folder or str(Path.home());self.project=model.Project();self.assets=[];self.result_data=None;self.project_path=None;self.dirty=False;self.pending_seek=None
        self.setWindowTitle('Connector Studio');self.resize(1180,800);self.setMinimumSize(780,600)
        root=QVBoxLayout(self);root.setContentsMargins(14,14,14,14);root.setSpacing(8)
        toolbar=QHBoxLayout();toolbar.addWidget(QLabel('CONNECTOR STUDIO',objectName='phase'))
        def button(layout,label,fn):
            b=QPushButton(label);b.clicked.connect(fn);layout.addWidget(b);return b
        toolbar.addStretch();button(toolbar,'프로젝트 열기',self.open_project);button(toolbar,'프로젝트 저장',self.save_project);button(toolbar,'실행 취소',self.undo);button(toolbar,'다시 실행',self.redo);root.addLayout(toolbar)
        vertical=QSplitter(Qt.Orientation.Vertical);root.addWidget(vertical,1)
        upper=QSplitter(Qt.Orientation.Horizontal);vertical.addWidget(upper)
        left=QWidget();l=QVBoxLayout(left);l.addWidget(QLabel('미디어 보관함'));self.library=QListWidget();l.addWidget(self.library,1)
        button(l,'＋ 파일 가져오기',self.import_files);button(l,'선택 클립 추가',self.add_asset);self.library.itemDoubleClicked.connect(lambda *_:self.add_asset());upper.addWidget(left)
        center=QWidget();l=QVBoxLayout(center);l.addWidget(QLabel('선택 클립 모니터'));self.video=QVideoWidget();self.video.setMinimumHeight(170);l.addWidget(self.video,1)
        self.player=QMediaPlayer(self);self.audio=QAudioOutput(self);self.player.setAudioOutput(self.audio);self.player.setVideoOutput(self.video)
        self.player.positionChanged.connect(self.position_changed);self.player.mediaStatusChanged.connect(self.media_status);self.player.errorOccurred.connect(lambda *_:self.message.setText('미리보기 코덱 오류 — FFmpeg 내보내기는 별도 지원'))
        self.seek=QSlider(Qt.Orientation.Horizontal);self.seek.setRange(0,0);self.seek.sliderMoved.connect(lambda v:self.seek_to(v/1000));l.addWidget(self.seek)
        controls=QHBoxLayout();button(controls,'|◀',lambda:self.jump(-1));button(controls,'재생 / 일시정지',self.toggle_play);button(controls,'▶|',lambda:self.jump(1));self.time=QLabel('00:00:00.000');controls.addWidget(self.time);l.addLayout(controls)
        self.message=QLabel('영상 파일을 가져오세요.',objectName='muted');self.message.setWordWrap(True);l.addWidget(self.message);upper.addWidget(center)
        right=QWidget();l=QVBoxLayout(right);l.addWidget(QLabel('클립 속성'));form=QFormLayout()
        self.inpoint=QDoubleSpinBox();self.outpoint=QDoubleSpinBox();self.gain=QDoubleSpinBox()
        for label,spin in [('시작 (초)',self.inpoint),('종료 (초)',self.outpoint),('음량 (%)',self.gain)]:
            spin.setDecimals(3 if spin!=self.gain else 0);spin.setRange(0,604800 if spin!=self.gain else 200);form.addRow(label,spin)
        l.addLayout(form);button(l,'현재 위치를 시작점으로',lambda:self.inpoint.setValue(self.player.position()/1000));button(l,'현재 위치를 종료점으로',lambda:self.outpoint.setValue(self.player.position()/1000));button(l,'속성 적용',self.apply_properties);button(l,'재생 위치에서 분할',self.split)
        l.addStretch();l.addWidget(QLabel('시퀀스 내보내기'));form=QFormLayout()
        self.res=QComboBox();self.res.addItems(list(model.RESOLUTIONS));self.res.setCurrentText('1080p');form.addRow('해상도',self.res)
        self.fps=QComboBox();self.fps.addItems([str(x) for x in model.FPS]);self.fps.setCurrentText('30');form.addRow('FPS',self.fps)
        self.quality=QComboBox();self.quality.addItem('고화질','high');self.quality.addItem('균형','balanced');self.quality.addItem('작은 용량','small');form.addRow('품질',self.quality);l.addLayout(form)
        self.export=button(l,'MP4 내보내기',self.submit);self.export.setObjectName('primary');upper.addWidget(right);upper.setSizes([230,650,280])
        bottom=QWidget();l=QVBoxLayout(bottom);row=QHBoxLayout();row.addWidget(QLabel('시퀀스 · V1 / A1'));row.addStretch();button(row,'↑',lambda:self.move(-1));button(row,'↓',lambda:self.move(1));button(row,'삭제',self.remove);self.total=QLabel('00:00:00.000');row.addWidget(self.total);l.addLayout(row)
        self.sequence=QListWidget();self.sequence.setMaximumHeight(104);self.sequence.currentRowChanged.connect(self.select_clip);l.addWidget(self.sequence)
        self.zoom=QSlider(Qt.Orientation.Horizontal);self.zoom.setRange(1,100);self.zoom.setValue(10);row=QHBoxLayout();row.addWidget(QLabel('타임라인 확대'));row.addWidget(self.zoom);l.addLayout(row)
        scroll=QScrollArea();scroll.setWidgetResizable(True);self.timeline=Timeline(self);scroll.setWidget(self.timeline);l.addWidget(scroll,1);self.zoom.valueChanged.connect(self.timeline.update_width);vertical.addWidget(bottom);vertical.setSizes([460,270])
        self.shortcuts=[]
        for key,fn in [('Ctrl+Z',self.undo),('Ctrl+Shift+Z',self.redo),('Ctrl+S',self.save_project),('Ctrl+B',self.split)]:
            sh=QShortcut(QKeySequence(key),self);sh.activated.connect(fn);self.shortcuts.append(sh)
        self.res.currentTextChanged.connect(self.mark_dirty);self.fps.currentTextChanged.connect(self.mark_dirty)
        self.refresh()
        if source:
            try:self.add_path(source);self.library.setCurrentRow(0);self.add_asset()
            except (OSError,ValueError,subprocess.SubprocessError) as e:self.message.setText(str(e))
    def mark_dirty(self,*_):self.dirty=True
    def probe(self,path):
        cmd=edit.probe_command(self.ffdir,path)
        r=subprocess.run(cmd,capture_output=True,timeout=15,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if r.returncode:raise ValueError('파일 분석 실패: '+Path(path).name)
        return edit.probe_info(json.loads(r.stdout))
    def add_path(self,path):
        p=edit.source_path(path)
        if any(x['path']==str(p) for x in self.assets):return
        self.assets.append(model.clip(p,self.probe(p)));self.library.addItem(p.name)
    def import_files(self):
        paths,_=QFileDialog.getOpenFileNames(self,'영상 가져오기',self.folder,'영상 (*.mp4 *.mkv *.webm *.mov *.avi *.ts *.m4v *.flv *.wmv)')
        if not paths:return
        progress=QProgressDialog('영상 분석 중','취소',0,len(paths),self);progress.setWindowModality(Qt.WindowModality.WindowModal)
        errors=[]
        for i,path in enumerate(paths):
            progress.setValue(i);QApplication.processEvents()
            if progress.wasCanceled():break
            try:self.add_path(path)
            except Exception as e:errors.append(str(e))
        progress.setValue(len(paths))
        if errors:QMessageBox.warning(self,'가져오기 결과','\n'.join(errors[:5]))
    def add_asset(self):
        i=self.library.currentRow()
        if i>=0:self.change(self.project.clips+[self.assets[i]],len(self.project.clips))
    def change(self,clips,index=0):
        try:self.project.set(clips)
        except ValueError as e:QMessageBox.warning(self,'시퀀스',str(e));return
        self.dirty=True;self.refresh(index)
    def refresh(self,index=0):
        self.player.pause();self.sequence.blockSignals(True);self.sequence.clear()
        for c in self.project.clips:self.sequence.addItem(f"{Path(c['path']).name}  ·  {clock(c['end']-c['start'])}")
        self.sequence.blockSignals(False);self.total.setText(clock(model.duration(self.project.clips)));self.export.setEnabled(bool(self.project.clips));self.timeline.update_width()
        if self.project.clips:self.sequence.setCurrentRow(min(max(index,0),len(self.project.clips)-1))
        else:self.player.setSource(QUrl());self.message.setText('시퀀스에 클립을 추가하세요.')
    def current(self):
        i=self.sequence.currentRow();return (i,self.project.clips[i]) if 0<=i<len(self.project.clips) else (-1,None)
    def select_clip(self,i):
        if not 0<=i<len(self.project.clips):return
        c=self.project.clips[i];self.player.pause();self.inpoint.setValue(c['start']);self.outpoint.setValue(c['end']);self.gain.setValue(c['gain']);self.audio.setVolume(min(1,c['gain']/100));self.seek.setRange(round(c['start']*1000),round(c['end']*1000))
        self.pending_seek=round(c['start']*1000);url=QUrl.fromLocalFile(c['path'])
        if self.player.source()!=url:self.player.setSource(url)
        else:self.player.setPosition(self.pending_seek);self.pending_seek=None
        self.message.setText(Path(c['path']).name);self.timeline.update()
    def media_status(self,status):
        if self.pending_seek is not None and status in (QMediaPlayer.MediaStatus.LoadedMedia,QMediaPlayer.MediaStatus.BufferedMedia):
            self.player.setPosition(self.pending_seek);self.pending_seek=None
    def seek_to(self,s):
        i,c=self.current()
        if c:
            value=round(min(c['end'],max(c['start'],s))*1000)
            if self.pending_seek is not None:self.pending_seek=value
            self.player.setPosition(value)
    def jump(self,delta):self.seek_to(self.player.position()/1000+delta)
    def toggle_play(self):
        i,c=self.current()
        if not c:return
        if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:self.player.pause()
        else:
            if self.player.position()>=c['end']*1000:self.seek_to(c['start'])
            self.player.play()
    def position_changed(self,value):
        self.time.setText(clock(value/1000))
        if not self.seek.isSliderDown():self.seek.setValue(value)
        i,c=self.current()
        if c and value>=round(c['end']*1000) and self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:self.player.pause()
        self.timeline.update()
    def apply_properties(self):
        i,c=self.current()
        if c:
            try:new=model.clip(c['path'],c['info'],self.inpoint.value(),self.outpoint.value(),self.gain.value())
            except ValueError as e:QMessageBox.warning(self,'클립 속성',str(e));return
            rows=list(self.project.clips);rows[i]=new;self.change(rows,i)
    def split(self):
        i,c=self.current()
        if c:
            try:self.project.split(i,self.player.position()/1000);self.dirty=True;self.refresh(i+1)
            except ValueError as e:QMessageBox.warning(self,'분할',str(e))
    def move(self,delta):
        i,c=self.current();j=i+delta
        if c and 0<=j<len(self.project.clips):
            rows=list(self.project.clips);rows[i],rows[j]=rows[j],rows[i];self.change(rows,j)
    def remove(self):
        i,c=self.current()
        if c:self.change(self.project.clips[:i]+self.project.clips[i+1:],i)
    def undo(self):self.project.undo();self.dirty=True;self.refresh()
    def redo(self):self.project.redo();self.dirty=True;self.refresh()
    def save_project(self):
        path,_=QFileDialog.getSaveFileName(self,'프로젝트 저장',str(self.project_path or Path(self.folder)/'Project.connector'),'Connector (*.connector)')
        if not path:return False
        p=Path(path)
        if p.suffix.lower()!='.connector':p=p.with_name(p.name+'.connector')
        try:model.save_project(p,self.project.clips,self.res.currentText(),int(self.fps.currentText()));self.project_path=p;self.dirty=False;return True
        except Exception as e:QMessageBox.warning(self,'저장 실패',str(e));return False
    def may_discard(self):
        if not self.dirty:return True
        answer=QMessageBox.question(self,'프로젝트','변경된 프로젝트를 저장할까요?',QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
        return answer==QMessageBox.StandardButton.Discard or (answer==QMessageBox.StandardButton.Save and self.save_project())
    def open_project(self):
        if not self.may_discard():return
        path,_=QFileDialog.getOpenFileName(self,'프로젝트 열기',self.folder,'Connector (*.connector)')
        if not path:return
        try:
            data=model.read_project(path);cache={};rows=[]
            for c in data['clips']:
                if c['path'] not in cache:cache[c['path']]=self.probe(c['path'])
                rows.append(model.clip(c['path'],cache[c['path']],c['start'],c['end'],c['gain']))
            self.project=model.Project();self.project.clips=rows;self.assets=[model.clip(p,info) for p,info in cache.items()];self.library.clear()
            for a in self.assets:self.library.addItem(Path(a['path']).name)
            self.res.setCurrentText(data['resolution']);self.fps.setCurrentText(str(data['fps']));self.project_path=Path(path);self.dirty=False;self.refresh()
        except Exception as e:QMessageBox.warning(self,'프로젝트 열기 실패',str(e))
    def submit(self):
        if not self.project.clips:return
        path,_=QFileDialog.getSaveFileName(self,'시퀀스 MP4 저장',str(Path(self.folder)/'Sequence.mp4'),'MP4 (*.mp4)')
        if not path:return
        p=Path(path).resolve()
        if p.suffix.lower()!='.mp4':p=p.with_name(p.name+'.mp4')
        if p.exists():QMessageBox.warning(self,'저장','새 파일 이름을 선택하세요.');return
        if not self.may_discard():return
        self.result_data=dict(clips=self.project.clips,destination=p,resolution=self.res.currentText(),fps=int(self.fps.currentText()),quality=self.quality.currentData())
        self.player.stop();self.accept()
    def reject(self):
        if self.may_discard():self.player.stop();super().reject()
