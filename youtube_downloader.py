"""Windows multi-platform media downloader. Use only for authorized media."""
import ipaddress, hashlib, io, json, os, queue, re, shutil, subprocess, sys, threading, urllib.request, webbrowser
from pathlib import Path
from urllib.parse import urlparse, urlunparse

VERSION = '4.3.0'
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

_X_POST_HOSTS = {
    prefix + domain
    for domain in ('x.com', 'twitter.com')
    for prefix in ('', 'www.', 'm.', 'mobile.')
}
_X_POST_PATH = re.compile(
    r'/(?:i/web/status|[A-Za-z0-9_]+/status|statuses)/(?P<id>[0-9]+)'
    r'(?P<attachment>/(?:video|photo)/[0-9]+)?/?'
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

def media_kind(s):
    if not valid_url(s):return ''
    u=urlparse(s);p=u.path.lower().rstrip('/');platform=platform_for(s)
    if platform=='치지직':
        if re.fullmatch(r'/clips?/[\w-]+',p):return '클립'
        if re.fullmatch(r'/video/\d+',p):return '다시보기 / VOD'
    if platform=='SOOP':
        if p.endswith('/catchstory'):return 'Catch 클립'
        if re.match(r'/(player|player/station)/\d+',p):return '다시보기 / VOD'
    if platform=='YouTube':
        if p.startswith('/clip/'):return '클립'
        if p.startswith('/shorts/'):return 'Shorts'
        if p.startswith('/live/'):return '방송 / 다시보기'
    if platform=='Twitch':
        if u.hostname=='clips.twitch.tv' or '/clip/' in p:return '클립'
        if p.startswith('/videos/'):return '다시보기 / VOD'
    if platform=='Kick':
        if p.startswith('/clips/') or '/clip/' in p or 'clip=' in u.query:return '클립'
        if '/videos/' in p:return '다시보기 / VOD'
    if platform == 'X' and _X_POST_PATH.fullmatch(u.path):
        return '게시물 동영상'
    return '영상'

def media_label(s):
    name=platform_for(s);kind=media_kind(s)
    return name+(' · '+kind if kind else '')

def is_clip(s):
    return '클립' in media_kind(s)

def normalize_url(s):
    if not valid_url(s):
        raise ValueError('유효한 HTTP(S) 영상 주소가 아닙니다.')
    u = urlparse(s)
    default_port = 443 if u.scheme == 'https' else 80
    if (
        u.hostname.rstrip('.') in _X_POST_HOSTS
        and u.port in (None, default_port)
        and not u.params
        and (post := _X_POST_PATH.fullmatch(u.path))
    ):
        # Keep the media index when a public share link selects one attachment.
        attachment = post['attachment'] or ''
        return f"https://x.com/i/status/{post['id']}{attachment}"
    if u.hostname in ('chzzk.naver.com','clip.chzzk.naver.com') and re.fullmatch(r'/clips?/[\w-]+/?',u.path):
        return 'https://chzzk.naver.com/clips/'+u.path.strip('/').split('/')[-1]
    # The current official SOOP extractor uses the .com VOD hostname.
    if u.hostname in ('vod.sooplive.co.kr','vod.afreecatv.com') and re.fullmatch(r'/(?:player|PLAYER/STATION)/\d+/?(?:catchstory/?)?',u.path):
        return urlunparse(u._replace(scheme='https',netloc='vod.sooplive.com'))
    return s

def release_asset_name(rel):
    names={a.get('name') for a in rel.get('assets',[])}
    if 'Connector.exe' in names:
        return 'Connector.exe'
    if 'Downloader.exe' in names:
        return 'Downloader.exe'
    if 'YouTubeDownloader.exe' in names:
        return 'YouTubeDownloader.exe'
    raise ValueError('다운로드할 업데이트 파일이 없습니다.')

def version(s):
    m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', s)
    return tuple(map(int,m.groups())) if m else None

def request(url,timeout=30):
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Connector/'+VERSION,'Accept':'application/vnd.github+json' if 'api.github.com' in url else '*/*'}),timeout=timeout)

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

def registry_paths():
    if os.name!='nt':return []
    import winreg
    out=[]
    for hive,key in ((winreg.HKEY_CURRENT_USER,r'Environment'),(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment')):
        try:
            with winreg.OpenKey(hive,key) as k:
                value,_=winreg.QueryValueEx(k,'Path')
                out.extend(os.path.expandvars(x.strip().strip('"')) for x in value.split(os.pathsep) if x.strip())
        except OSError:pass
    return out

def package_dirs(name):
    """Search only known install roots and relevant WinGet packages."""
    package={'deno':'DenoLand.Deno','aria2c':'aria2.aria2'}.get(name,'Gyan.FFmpeg')
    roots=[]
    for key in ('LOCALAPPDATA','ProgramFiles','ProgramFiles(x86)'):
        value=os.environ.get(key)
        if value:roots.append(Path(value)/'Microsoft'/'WinGet' if key=='LOCALAPPDATA' else Path(value)/'WinGet')
    for root in roots:
        yield root/'Links'
        try:
            for p in (root/'Packages').glob(package+'_*'):
                yield p
                yield p/'bin'
                for sub in p.glob('*'):
                    if sub.is_dir():
                        yield sub
                        yield sub/'bin'
        except OSError:pass
    if name=='deno':
        yield Path.home()/'.deno'/'bin'
        if os.environ.get('DENO_INSTALL'):yield Path(os.environ['DENO_INSTALL'])/'bin'
    elif name!='aria2c':
        for key in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
            if os.environ.get(key):yield Path(os.environ[key])/'ffmpeg'/'bin'
        if os.environ.get('SystemDrive'):yield Path(os.environ['SystemDrive']+'\\')/'ffmpeg'/'bin'

def tool_locations(name):
    exe=name+'.exe' if os.name=='nt' else name
    yield shutil.which(name)
    yield shutil.which(name+'.exe')
    for folder in registry_paths():
        yield Path(folder)/exe
    for folder in package_dirs(name):
        yield folder/exe

def tool_candidates(name):
    seen=set()
    for value in tool_locations(name):
        if not value:continue
        try:
            p=Path(value).resolve(strict=True)
            if p.is_file() and p not in seen:
                seen.add(p);yield p
        except (OSError,RuntimeError):pass

def tool_path(name):
    return next((str(p) for p in tool_candidates(name)),None)

def ffmpeg_dir():
    for p in tool_candidates('ffmpeg'):
        companion=p.with_name('ffprobe.exe' if p.suffix.lower()=='.exe' else 'ffprobe')
        if companion.is_file():return str(p.parent)
    return None

def tool_status():
    return {'FFmpeg / FFprobe':ffmpeg_dir(),'Deno':tool_path('deno')}

def winget_no_upgrade(returncode):
    return (returncode & 0xffffffff)==0x8A15002B

def fragment_count(value):
    try:n=int(value)
    except (ValueError,TypeError):return 8
    return n if n in (1,2,4,8,16,32) else 8

def base_command(retries=10,url=None,metadata=False,fragments=8,aria=None,cache_mib=64):
    deno=tool_path('deno')
    ffdir=ffmpeg_dir()
    if not ffdir and not metadata:
        raise RuntimeError('FFmpeg 및 FFprobe 실행 파일을 찾을 수 없습니다. 도구 관리에서 설치 상태를 확인하세요.')
    args=[str(ENGINE),'--ignore-config','--no-playlist','--no-colors','--concat-playlist','multi_video','--retries',str(retries),'--fragment-retries',str(retries),'--abort-on-unavailable-fragments']
    if url and platform_for(url)=='치지직' and is_clip(url):
        from clip_support import ensure_plugin
        args+=['--no-plugin-dirs','--plugin-dirs',str(ensure_plugin(HOME))]
    if url and is_clip(url):
        # Respect extractor clip ranges (YouTube clips in particular); avoid split streams/aria.
        fragments=1
        aria=None
    if not metadata:
        from turbo import downloader_args, profile_for
        args+=downloader_args(fragment_count(fragments),aria,profile_for(platform_for(url or ''),is_clip(url or '')),cache_mib)
    if ffdir:args+=['--ffmpeg-location',ffdir]
    if deno:args+=['--js-runtimes','deno:'+deno]
    return args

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
    if p.is_relative_to(root) and p.is_file() and p.suffix.lower() in ('.mp4','.mp3','.m4a','.wav','.mkv','.webm','.jpg','.jpeg','.png','.webp','.gif','.avif','.bmp'):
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
