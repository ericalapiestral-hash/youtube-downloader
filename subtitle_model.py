"""UTF-8 subtitle cues and safe local FFmpeg export."""
import re,math
from pathlib import Path
import media_edit as edit

MAX_CUES=10000
def parse_time(s):
    s=s.strip().replace(',','.')
    parts=s.split(':')
    if len(parts) not in (2,3) or not re.fullmatch(r'\d+(?:\.\d{1,3})?',parts[-1]):raise ValueError('시간 형식: HH:MM:SS.mmm')
    if not all(p.isdigit() for p in parts[:-1]):raise ValueError('잘못된 시간')
    h,m=(int(parts[0]),int(parts[1])) if len(parts)==3 else (0,int(parts[0]))
    sec=float(parts[-1])
    if m>=60 or sec>=60 or h>168:raise ValueError('잘못된 시간')
    return round((h*3600+m*60+sec)*1000)

def stamp(ms,sep='.'):
    h,r=divmod(int(ms),3600000);m,r=divmod(r,60000);s,r=divmod(r,1000)
    return f'{h:02}:{m:02}:{s:02}{sep}{r:03}'

def cue(start,end,text):
    start,end=int(start),int(end);text=str(text).replace('\r\n','\n').replace('\r','\n').strip()
    if not 0<=start<end<=604800000 or not text or len(text)>12000 or '\x00' in text:raise ValueError('자막 시간 또는 내용 확인')
    return dict(start=start,end=end,text=text)

def read(path):
    p=Path(path)
    with p.open('rb') as f:raw=f.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:raise ValueError('자막 파일 크기 초과')
    text=raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig').replace('\r\n','\n').replace('\r','\n')
    rows=[]
    if p.suffix.lower()=='.ass':
        events=False;fields=[]
        for line in text.splitlines():
            if line.startswith('['):events=line.strip().lower()=='[events]'
            if not events:continue
            if line.lower().startswith('format:'):fields=[x.strip().lower() for x in line.split(':',1)[1].split(',')]
            if line.lower().startswith('dialogue:'):
                if not fields or fields[-1]!='text':raise ValueError('ASS Events 형식을 확인하세요.')
                row=dict(zip(fields,line.split(':',1)[1].split(',',len(fields)-1)))
                content=re.sub(r'\{[^}]*\}','',row['text']).replace(r'\N','\n').replace(r'\n','\n').replace(r'\h',' ')
                rows.append(cue(parse_time(row['start']),parse_time(row['end']),content))
    elif p.suffix.lower() in ('.srt','.vtt'):
        for block in re.split(r'\n[ \t]*\n',text.strip()):
            lines=block.splitlines()
            if lines and lines[0].startswith(('NOTE','STYLE','REGION','WEBVTT')):continue
            for i,line in enumerate(lines[:2]):
                if '-->' in line:
                    a,b=line.split('-->',1)
                    rows.append(cue(parse_time(a),parse_time(b.strip().split()[0]),'\n'.join(lines[i+1:])))
                    break
    else:raise ValueError('SRT, ASS, VTT 파일만 지원합니다.')
    if len(rows)>MAX_CUES or not rows:raise ValueError('유효한 자막이 없거나 너무 많습니다.')
    return rows

def ass_time(ms):
    cs=round(ms/10);h,cs=divmod(cs,360000);m,cs=divmod(cs,6000);s,cs=divmod(cs,100)
    return f'{h}:{m:02}:{s:02}.{cs:02}'

def serialize(rows,fmt,style=None):
    if not rows or len(rows)>MAX_CUES:raise ValueError('자막을 추가하세요.')
    rows=sorted((cue(c['start'],c['end'],c['text']) for c in rows),key=lambda x:x['start'])
    if fmt in ('srt','vtt'):
        sep=',' if fmt=='srt' else '.'
        body='\n\n'.join((str(i+1)+'\n' if fmt=='srt' else '')+stamp(c['start'],sep)+' --> '+stamp(c['end'],sep)+'\n'+c['text'] for i,c in enumerate(rows))
        return ('WEBVTT\n\n' if fmt=='vtt' else '')+body+'\n'
    if fmt!='ass':raise ValueError('지원하지 않는 자막 형식')
    style=style or {}
    font=str(style.get('font','Malgun Gothic')).replace(',',' ').replace('\n',' ').replace('\r',' ')[:100]
    size=max(12,min(120,int(style.get('size',48))))
    outline=max(0,min(8,int(style.get('outline',2))))
    align=8 if style.get('position')=='top' else 2
    color={'white':'&H00FFFFFF','yellow':'&H0000FFFF','black':'&H00000000'}.get(style.get('color'),'&H00FFFFFF')
    lines=['[Script Info]','ScriptType: v4.00+','PlayResX: 1920','PlayResY: 1080','WrapStyle: 0','ScaledBorderAndShadow: yes','',
    '[V4+ Styles]','Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
    f'Style: Default,{font},{size},{color},&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,{outline},0,{align},60,60,60,1','',
    '[Events]','Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']
    for c in rows:
        # Prevent literal subtitle text from becoming ASS override commands.
        content=c['text'].replace('\\','＼').replace('{','｛').replace('}','｝').replace('\n',r'\N')
        lines.append(f"Dialogue: 0,{ass_time(c['start'])},{ass_time(max(c['end'],c['start']+10))},Default,,0,0,0,,{content}")
    return '\n'.join(lines)+'\n'

def export_command(ffdir,source,output,mode):
    source=edit.source_path(source);output=Path(output).resolve()
    if source==output or output.suffix.lower() not in ('.mp4','.mkv'):raise ValueError('출력 파일 확인')
    args=[str(Path(ffdir)/'ffmpeg.exe'),'-hide_banner','-nostdin','-v','warning','-n','-protocol_whitelist','file,pipe','-i',str(source)]
    if mode=='burn':
        args+=['-map','0:V:0','-map','0:a:0?','-vf','ass=captions.ass','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k']
    elif mode=='soft':
        if output.suffix.lower()!='.mkv':raise ValueError('선택형 자막은 MKV로 저장합니다.')
        args+=['-f','ass','-i','captions.ass','-map','0:V:0','-map','0:a?','-map','1:0','-c','copy','-c:s','ass','-disposition:s:0','default']
    else:raise ValueError('내보내기 방식 확인')
    if output.suffix.lower()=='.mp4':args+=['-movflags','+faststart']
    return args+['-progress','pipe:1','-nostats',str(output)]
