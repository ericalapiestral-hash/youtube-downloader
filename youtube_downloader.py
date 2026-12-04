"""Windows multi-platform media downloader. Use only for authorized media."""
import ipaddress, hashlib, io, json, os, queue, re, shutil, subprocess, sys, threading, urllib.request, webbrowser
from pathlib import Path
from urllib.parse import urlparse, urlunparse

VERSION = '3.1.0'
REPO = 'ericalapiestral-hash/youtube-downloader'
HOME = Path(os.getenv('LOCALAPPDATA', str(Path.home()))) / 'YouTubeDownloader'
ENGINE = HOME / 'yt-dlp.exe'
CONFIG = HOME / 'settings.json'
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

PLATFORMS = (
    ('YouTube', ('youtube.com','youtu.be')),
    ('치지직', ('chzzk.naver.com',)),
    ('SOOP', ('sooplive.com','sooplive.co.kr','afreecatv.com')),
    ('Twitch', ('twitch.tv',)),
    ('Kick', ('kick.com',)),
    ('TikTok', ('tiktok.com',)),
    ('Instagram', ('instagram.com',)),
    ('X', ('x.com','twitter.com')),
    ('Vimeo', ('vimeo.com',)),
    ('네이버 TV', ('tv.naver.com',)),
    ('Bilibili', ('bilibili.com','bilibili.tv','b23.tv')),
    ('Dailymotion', ('dailymotion.com','dai.ly')),
    ('Facebook', ('facebook.com','fb.watch')),
)

def valid_url(s):
    try:
        if not s or any(ch.isspace() or ord(ch)<32 for ch in s):
            return False
        u=urlparse(s)
        host=u.hostname
        if u.scheme not in ('http','https') or not host or u.username is not None or u.password is not None:
            return False
        # Validate explicit ports as well as hostname.
        _=u.port
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            host=host.rstrip('.').encode('idna').decode('ascii').lower()
            return ('.' in host and not host.endswith(('.localhost','.local','.internal')) and
                    all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',part) for part in host.split('.')) and
                    not host.rsplit('.',1)[-1].isdigit())
    except (ValueError,UnicodeError):
        return False

def platform_for(s):
    if not valid_url(s):
        return '—'
    host=urlparse(s).hostname.lower().rstrip('.')
    for name,domains in PLATFORMS:
        if any(host==d or host.endswith('.'+d) for d in domains):
            return name
    return '기타 사이트'

def normalize_url(s):
    # The current official SOOP extractor uses the .com VOD hostname.
    if not valid_url(s):
        raise ValueError('유효한 HTTP(S) 영상 주소가 아닙니다.')
    u=urlparse(s)
    if u.hostname in ('vod.sooplive.co.kr','vod.afreecatv.com') and re.fullmatch(r'/(?:player|PLAYER/STATION)/\d+/?(?:catchstory/?)?',u.path):
        return urlunparse(u._replace(scheme='https',netloc='vod.sooplive.com'))
    return s

def release_asset_name(rel):
    names={a.get('name') for a in rel.get('assets',[])}
    if 'Downloader.exe' in names:
        return 'Downloader.exe'
    if 'YouTubeDownloader.exe' in names:
        return 'YouTubeDownloader.exe'
    raise ValueError('다운로드할 업데이트 파일이 없습니다.')

def version(s):
    m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', s)
    return tuple(map(int,m.groups())) if m else None

def request(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Downloader/'+VERSION,'Accept':'application/vnd.github+json' if 'api.github.com' in url else '*/*'}),timeout=30)

def release(repo):
    with request('https://api.github.com/repos/'+repo+'/releases/latest') as r:
        return json.load(r)

def asset(rel, name, repo):
    for a in rel['assets']:
        if a['name']==name:
            u=a['browser_download_url']
            if not u.startswith('https://github.com/'+repo+'/releases/download/'):
                raise ValueError('Unexpected release URL')
            return u
    raise ValueError('Missing release asset: '+name)

def verified_download(rel, repo, name, checksum_name, dest):
    with request(asset(rel,checksum_name,repo)) as r:
        checks=r.read(1024*1024).decode('utf-8-sig')
    expected=None
    for line in checks.splitlines():
        fields=line.split(maxsplit=1)
        if len(fields)==2 and fields[1].lstrip('* ').strip()==name and re.fullmatch('[a-fA-F0-9]{64}',fields[0]):
            expected=fields[0].lower(); break
    if not expected: raise ValueError('SHA-256 checksum missing')
    dest.parent.mkdir(parents=True,exist_ok=True)
    tmp=dest.with_name(dest.name+'.part')
    h=hashlib.sha256()
    try:
        with request(asset(rel,name,repo)) as r, tmp.open('wb') as f:
            while True:
                b=r.read(1024*1024)
                if not b: break
                h.update(b); f.write(b)
        if h.hexdigest()!=expected: raise ValueError('SHA-256 mismatch')
        os.replace(tmp,dest)
    finally:
        tmp.unlink(missing_ok=True)

def engine_ready(update=False):
    if not ENGINE.exists():
        verified_download(release('yt-dlp/yt-dlp'),'yt-dlp/yt-dlp','yt-dlp.exe','SHA2-256SUMS',ENGINE)
    elif update:
        r=subprocess.run([str(ENGINE),'--ignore-config','-U'],capture_output=True,text=True,encoding='utf-8',errors='replace',creationflags=FLAGS,timeout=180)
        if r.returncode: raise RuntimeError(r.stdout+r.stderr)
        return r.stdout
    return 'yt-dlp 준비 완료'

def format_args(q, kind):
    if kind != 'MP4':
        return ['-f','ba/b','-x','--audio-format',kind.lower(),'--audio-quality','0']
    cap='' if q=='최고 화질' else '[height<='+q.rstrip('p')+']'
    unknown='' if q=='최고 화질' else '[height<=?'+q.rstrip('p')+']'
    # Support both separate audio/video and already muxed HLS or direct VOD.
    return ['-f',f'bv*{cap}+ba/b{cap}/bv*{unknown}+ba/b{unknown}',
            '--merge-output-format','mp4','--remux-video','mp4']

def tool_path(name):
    return shutil.which(name) or shutil.which(name+'.exe')

def base_command(retries=10):
    deno=tool_path('deno')
    if not deno or not tool_path('ffmpeg') or not tool_path('ffprobe'):
        raise RuntimeError('FFmpeg, FFprobe, Deno를 설치하고 프로그램을 다시 시작하세요.')
    return [str(ENGINE),'--ignore-config','--no-playlist','--no-colors','--concat-playlist','multi_video','--retries',str(retries),'--fragment-retries',str(retries),'--abort-on-unavailable-fragments','--js-runtimes','deno:'+deno]

def available_heights(info):
    """Only advertised video heights; split VOD uses common heights."""
    entries=info.get('entries')
    if entries:
        sets=[set(available_heights(e)) for e in entries if isinstance(e,dict)]
        return sorted(set.intersection(*sets),reverse=True) if sets else []
    formats=info.get('formats') or [info]
    return sorted({f['height'] for f in formats if isinstance(f,dict) and
                   isinstance(f.get('height'),int) and f['height']>0 and
                   f.get('vcodec')!='none' and f.get('has_drm') is not True},reverse=True)

def safe_completed_path(raw, folder):
    """Open only an existing media file written inside the requested directory."""
    p=Path(raw).resolve()
    root=Path(folder).expanduser().resolve()
    if p.is_relative_to(root) and p.is_file() and p.suffix.lower() in ('.mp4','.mp3','.m4a','.wav','.mkv','.webm'):
        return p
    return None

def size_bytes(info):
    entries=info.get('entries')
    if entries:
        sizes=[size_bytes(x) if isinstance(x,dict) else None for x in entries]
    else:
        fs=info.get('requested_formats') or [info]
        sizes=[x.get('filesize') or x.get('filesize_approx') for x in fs]
    return sum(sizes) if sizes and all(isinstance(x,(int,float)) for x in sizes) else None

def estimated_size(info):
    size=size_bytes(info)
    return f'{size/1048576:.1f} MiB (예상)' if size is not None else '알 수 없음'

def duration_label(info):
    secs=info.get('duration')
    if secs is None and info.get('entries'):
        values=[x.get('duration') if isinstance(x,dict) else None for x in info['entries']]
        if all(isinstance(x,(int,float)) for x in values): secs=sum(values)
    if not isinstance(secs,(int,float)): return '—'
    secs=int(secs)
    return f'{secs//3600}:{secs//60%60:02d}:{secs%60:02d}' if secs>=3600 else f'{secs//60}:{secs%60:02d}'


def main():
    from retro_ui import run
    run()

if __name__ == '__main__':
    main()
