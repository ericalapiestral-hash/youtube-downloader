"""Non-destructive ordered video sequence; validated JSON projects and FFmpeg rendering."""
import copy,json,math,os,tempfile,subprocess
from pathlib import Path
import media_edit as edit

MAX_CLIPS=24
RESOLUTIONS={'720p':(1280,720),'1080p':(1920,1080),'4K':(3840,2160)}
FPS=(24,30,60)

def clip(source,info,start=0,end=None,gain=100):
    p=edit.source_path(source)
    if not info.get('video'):raise ValueError('Studio 시퀀스에는 영상 파일을 추가하세요.')
    d=float(info['duration'])
    a,b=edit.range_check(float(start),d if end is None else float(end),d)
    g=float(gain)
    if not math.isfinite(g) or not 0<=g<=200:raise ValueError('음량은 0~200%입니다.')
    return dict(path=str(p),info=info,start=a,end=b,gain=g)

def duration(clips):return sum(c['end']-c['start'] for c in clips)

class Project:
    def __init__(self):
        self.clips=[];self.undo_stack=[];self.redo_stack=[]
    def set(self,clips):
        if len(clips)>MAX_CLIPS:raise ValueError('시퀀스당 최대 24개 클립을 지원합니다.')
        self.undo_stack.append(copy.deepcopy(self.clips));self.undo_stack=self.undo_stack[-50:]
        self.redo_stack.clear();self.clips=copy.deepcopy(clips)
    def undo(self):
        if self.undo_stack:self.redo_stack.append(copy.deepcopy(self.clips));self.clips=self.undo_stack.pop()
    def redo(self):
        if self.redo_stack:self.undo_stack.append(copy.deepcopy(self.clips));self.clips=self.redo_stack.pop()
    def split(self,index,pos):
        c=self.clips[index]
        if not c['start']+.05<=pos<=c['end']-.05:raise ValueError('선택 구간 내부에서 분할하세요.')
        a=dict(c,end=pos);b=dict(c,start=pos)
        self.set(self.clips[:index]+[a,b]+self.clips[index+1:])

def save_project(path,clips,resolution,fps):
    path=Path(path).resolve()
    if path.suffix.lower()!='.connector':raise ValueError('프로젝트 확장자는 .connector입니다.')
    data=dict(schema=1,resolution=resolution,fps=fps,clips=[{k:c[k] for k in ('path','start','end','gain')} for c in clips])
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,prefix='.connector-project-',delete=False) as f:
            tmp=Path(f.name);json.dump(data,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if tmp:tmp.unlink(missing_ok=True)

def read_project(path):
    with Path(path).open('rb') as f:raw=f.read(1024*1024+1)
    if len(raw)>1024*1024:raise ValueError('프로젝트가 너무 큽니다.')
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get('schema')!=1 or data.get('resolution') not in RESOLUTIONS or data.get('fps') not in FPS:raise ValueError('지원하지 않는 프로젝트')
    rows=data.get('clips')
    if not isinstance(rows,list) or len(rows)>MAX_CLIPS:raise ValueError('잘못된 클립 목록')
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('path'),str):raise ValueError('잘못된 클립 정보')
        edit.source_path(row['path'])
        for key in ('start','end','gain'):
            if not isinstance(row.get(key),(int,float)) or not math.isfinite(row[key]):raise ValueError('잘못된 구간 정보')
    return data

def render_command(ffdir,clips,output,resolution='1080p',fps=30,quality='high'):
    if not 0<len(clips)<=MAX_CLIPS or resolution not in RESOLUTIONS or fps not in FPS:raise ValueError('내보내기 설정 확인')
    w,h=RESOLUTIONS[resolution];output=Path(output).resolve()
    if output.suffix.lower()!='.mp4':raise ValueError('MP4 출력만 지원합니다.')
    args=[str(Path(ffdir)/'ffmpeg.exe'),'-hide_banner','-nostdin','-v','warning','-n','-filter_complex_threads','2','-progress','pipe:1','-nostats']
    filters=[];labels=[]
    for i,c in enumerate(clips):
        c=clip(c['path'],c['info'],c['start'],c['end'],c['gain'])
        p=Path(c['path'])
        if p==output:raise ValueError('원본을 덮어쓸 수 없습니다.')
        length=c['end']-c['start']
        args+=['-protocol_whitelist','file,pipe','-ss',f"{c['start']:.6f}",'-t',f'{length:.6f}','-i',str(p)]
        filters.append(f'[{i}:V:0]setpts=PTS-STARTPTS,scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p,tpad=stop_mode=clone:stop_duration={length:.6f},trim=duration={length:.6f},setpts=PTS-STARTPTS[v{i}]')
        if c['info'].get('audio'):
            filters.append(f"[{i}:a:0]asetpts=PTS-STARTPTS,aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={c['gain']/100:.3f},apad,atrim=duration={length:.6f},asetpts=PTS-STARTPTS[a{i}]")
        else:filters.append(f'anullsrc=r=48000:cl=stereo,atrim=duration={length:.6f},asetpts=PTS-STARTPTS[a{i}]')
        labels.append(f'[v{i}][a{i}]')
    filters.append(''.join(labels)+f'concat=n={len(clips)}:v=1:a=1[vout][aout]')
    crf={'high':'18','balanced':'23','small':'28'}.get(quality,'18')
    args+=['-filter_complex',';'.join(filters),'-map','[vout]','-map','[aout]','-c:v','libx264','-preset','veryfast','-crf',crf,'-c:a','aac','-b:a','192k','-movflags','+faststart',str(output)]
    if len(subprocess.list2cmdline(args))>28000:raise ValueError('파일 경로 또는 클립 수가 너무 길어 내보낼 수 없습니다.')
    return args
