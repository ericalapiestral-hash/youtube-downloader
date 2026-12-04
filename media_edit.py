"""Local media editing command construction and no-overwrite publishing."""
import math
import os
import shutil
from pathlib import Path

VIDEO=('.mp4','.mkv','.webm','.mov','.avi','.ts','.m4v','.flv','.wmv')
AUDIO=('.mp3','.m4a','.wav','.aac','.flac','.ogg','.opus','.wma')
FORMATS=('mp4','mkv','webm','mp3','m4a','wav')

def source_path(raw):
    p=Path(raw).expanduser().resolve()
    if not p.is_file() or p.suffix.lower() not in VIDEO+AUDIO:
        raise ValueError('편집 가능한 로컬 영상 또는 음원 파일을 선택하세요.')
    return p

def probe_command(ffdir,source):
    return [str(Path(ffdir)/'ffprobe.exe'),'-v','error','-protocol_whitelist','file,pipe',
            '-show_entries','format=duration:stream=codec_type,codec_name,width,height:stream_disposition=attached_pic',
            '-of','json',str(source_path(source))]

def probe_info(data):
    try:duration=float(data['format']['duration'])
    except (KeyError,TypeError,ValueError):raise ValueError('재생 시간을 확인할 수 없습니다.')
    if not math.isfinite(duration) or not 0<duration<=7*86400:raise ValueError('지원하지 않는 재생 시간입니다.')
    streams=data.get('streams',[])
    video=next((s for s in streams if s.get('codec_type')=='video' and not (s.get('disposition') or {}).get('attached_pic')),None)
    audio=next((s for s in streams if s.get('codec_type')=='audio'),None)
    if not video and not audio:raise ValueError('영상·음원 트랙을 찾지 못했습니다.')
    return dict(duration=duration,video=video,audio=audio)

def range_check(start,end,duration):
    if not all(math.isfinite(float(x)) for x in (start,end,duration)) or not 0<=start<end<=duration+.002 or end-start<.05:
        raise ValueError('종료 지점은 시작 지점보다 0.05초 이상 뒤여야 합니다.')
    return float(start),min(float(end),float(duration))

def frame_command(ffdir,source,seconds):
    if not math.isfinite(seconds) or seconds<0:raise ValueError('잘못된 프레임 위치')
    return [str(Path(ffdir)/'ffmpeg.exe'),'-hide_banner','-loglevel','error','-nostdin',
            '-protocol_whitelist','file,pipe','-ss',f'{seconds:.3f}','-i',str(source_path(source)),
            '-map','0:V:0','-frames:v','1','-vf','scale=640:360:force_original_aspect_ratio=decrease',
            '-f','image2pipe','-vcodec','mjpeg','pipe:1']

def export_command(ffdir,source,temp,start,end,info,fmt,fast=False):
    source=source_path(source);temp=Path(temp).resolve()
    fmt=fmt.lower()
    if fmt not in FORMATS or temp.suffix.lower()!='.'+fmt or temp==source:raise ValueError('잘못된 출력 파일 형식')
    start,end=range_check(start,end,info['duration'])
    audio_only='.'+fmt in AUDIO
    if audio_only and not info.get('audio'):raise ValueError('원본에 음원 트랙이 없습니다.')
    if not audio_only and not info.get('video'):raise ValueError('원본에 영상 트랙이 없습니다.')
    args=[str(Path(ffdir)/'ffmpeg.exe'),'-hide_banner','-nostdin','-v','warning','-n',
          '-protocol_whitelist','file,pipe','-ss',f'{start:.3f}','-i',str(source),
          '-t',f'{end-start:.3f}','-sn','-dn','-progress','pipe:1','-nostats']
    if audio_only:
        args+=['-map','0:a:0','-vn']
        args+= {'mp3':['-c:a','libmp3lame','-q:a','2'],'m4a':['-c:a','aac','-b:a','192k'],'wav':['-c:a','pcm_s16le']}[fmt]
    else:
        args+=['-map','0:V:0','-map','0:a:0?']
        if fast:
            if source.suffix.lower()!='.'+fmt:raise ValueError('무인코딩 자르기는 원본과 동일한 컨테이너에서만 가능합니다.')
            args+=['-c','copy','-avoid_negative_ts','make_zero']
        elif fmt=='webm':args+=['-c:v','libvpx-vp9','-crf','30','-b:v','0','-deadline','good','-cpu-used','4','-c:a','libopus','-b:a','160k']
        else:args+=['-c:v','libx264','-preset','veryfast','-crf','20','-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k']
        if fmt=='mp4':args+=['-movflags','+faststart']
    return args+[str(temp)]

def publish(temp,destination,source):
    temp=Path(temp);destination=Path(destination).expanduser().resolve()
    if destination==Path(source).resolve() or destination.exists():raise FileExistsError('원본 또는 기존 파일을 덮어쓸 수 없습니다.')
    if not temp.is_file() or temp.stat().st_size==0:raise ValueError('편집 결과 파일이 비어 있습니다.')
    # Windows rename is atomic and refuses to overwrite an existing target.
    if os.name=='nt':os.rename(temp,destination);return destination
    try:os.link(temp,destination);temp.unlink()
    except FileExistsError:raise
    except OSError:
        with destination.open('xb') as dst:
            try:
                with temp.open('rb') as src:shutil.copyfileobj(src,dst)
            except BaseException:
                dst.close();destination.unlink(missing_ok=True);raise
        temp.unlink()
    return destination
