"""Windows YouTube downloader. Use only for authorized media."""
import hashlib, io, json, os, queue, re, shutil, subprocess, sys, threading, urllib.request, webbrowser
from pathlib import Path
from urllib.parse import urlparse

VERSION = '2.1.1'
REPO = 'ericalapiestral-hash/youtube-downloader'
HOME = Path(os.getenv('LOCALAPPDATA', str(Path.home()))) / 'YouTubeDownloader'
ENGINE = HOME / 'yt-dlp.exe'
CONFIG = HOME / 'settings.json'
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

def valid_url(s):
    try:
        u = urlparse(s)
        return u.scheme in ('http', 'https') and u.hostname in {'youtube.com','www.youtube.com','m.youtube.com','music.youtube.com','youtu.be'} and not u.username and not u.password
    except ValueError:
        return False

def version(s):
    m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', s)
    return tuple(map(int,m.groups())) if m else None

def request(url):
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'YouTubeDownloader/'+VERSION,'Accept':'application/vnd.github+json' if 'api.github.com' in url else '*/*'}),timeout=30)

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
    return ['-f',f'bv[ext=mp4]{cap}+ba[ext=m4a]/b[ext=mp4]{cap}/bv{cap}+ba/b{cap}','--merge-output-format','mp4','--remux-video','mp4']

def tool_path(name):
    return shutil.which(name) or shutil.which(name+'.exe')

def base_command():
    deno=tool_path('deno')
    if not deno or not tool_path('ffmpeg') or not tool_path('ffprobe'):
        raise RuntimeError('FFmpeg, FFprobe, Deno를 설치하고 프로그램을 다시 시작하세요.')
    return [str(ENGINE),'--ignore-config','--no-playlist','--no-colors','--js-runtimes','deno:'+deno]

def estimated_size(info):
    fs=info.get('requested_formats') or [info]
    sizes=[x.get('filesize') or x.get('filesize_approx') for x in fs]
    if all(isinstance(x,(int,float)) for x in sizes): return f'{sum(sizes)/1048576:.1f} MiB (예상)'
    return '알 수 없음'


def main():
    from retro_ui import run
    run()

if __name__ == '__main__':
    main()
