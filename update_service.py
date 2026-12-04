"""Stable release discovery and verified staging, independent of media jobs."""
import hashlib
import json
import os
import re
import time
import uuid
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import youtube_downloader as engine

REPO=engine.REPO
ROOT='https://github.com/'+REPO
API='https://api.github.com/repos/'+REPO+'/releases/latest'
MANIFEST=ROOT+'/releases/latest/download/update-manifest.json'
MAX_EXE=250*1024*1024

class Cancelled(Exception):pass

def open_url(url):
    return urlopen(Request(url,headers={'User-Agent':'Connector/'+engine.VERSION,'Accept':'application/json' if url==API else '*/*','Cache-Control':'no-cache'}),timeout=25)

def read_small(url,limit=1024*1024):
    with open_url(url) as r:
        data=r.read(limit+1)
    if len(data)>limit:raise ValueError('업데이트 메타데이터 크기 초과')
    return data

def validate(info):
    tag=info.get('tag')
    if not isinstance(tag,str) or not re.fullmatch(r'v\d+\.\d+\.\d+',tag):raise ValueError('잘못된 버전 태그')
    name=info.get('name')
    if name not in ('Connector.exe','Downloader.exe','YouTubeDownloader.exe'):raise ValueError('잘못된 실행 파일 이름')
    prefix=ROOT+'/releases/download/'+tag+'/'
    if info.get('url')!=prefix+name:raise ValueError('잘못된 업데이트 다운로드 주소')
    if info.get('checksum_url')!=prefix+'SHA256SUMS.txt':raise ValueError('잘못된 체크섬 주소')
    size=info.get('size')
    if not isinstance(size,int) or not 0<size<=MAX_EXE:raise ValueError('잘못된 업데이트 파일 크기')
    digest=info.get('sha256')
    if digest is not None and (not isinstance(digest,str) or not re.fullmatch(r'[a-fA-F0-9]{64}',digest)):raise ValueError('잘못된 SHA-256')
    return info

def from_api(r):
    if r.get('draft') or r.get('prerelease'):raise ValueError('정식 릴리스가 아닙니다.')
    name=engine.release_asset_name(r)
    assets={a['name']:a for a in r['assets']}
    a=assets[name]; digest=a.get('digest') or ''
    return validate(dict(tag=r['tag_name'],name=name,url=a['browser_download_url'],
        checksum_url=assets['SHA256SUMS.txt']['browser_download_url'],size=a['size'],
        sha256=digest[7:] if digest.startswith('sha256:') else None))

def from_manifest(r):
    if r.get('schema')!=1:raise ValueError('지원하지 않는 업데이트 매니페스트')
    tag=r['version'];name=r['name'];prefix=ROOT+'/releases/download/'+tag+'/'
    return validate(dict(tag=tag,name=name,url=prefix+name,checksum_url=prefix+'SHA256SUMS.txt',size=r['size'],sha256=r['sha256']))

def discover(log=lambda x:None):
    errors=[]
    for attempt in range(2):
        for source,parse in ((API,from_api),(MANIFEST,from_manifest)):
            try:return parse(json.loads(read_small(source)))
            except (OSError,ValueError,KeyError,TypeError) as e:
                errors.append(str(e));log(('GitHub API' if source==API else '매니페스트')+': '+str(e))
        if attempt==0:time.sleep(1)
    raise RuntimeError('업데이트 서버에 연결하지 못했습니다. '+errors[-1])

def checksum_for(data,name):
    for line in data.decode('utf-8-sig').splitlines():
        fields=line.split(maxsplit=1)
        if len(fields)==2 and fields[1].lstrip('* ').strip()==name and re.fullmatch(r'[a-fA-F0-9]{64}',fields[0]):
            return fields[0].lower()
    raise ValueError('SHA-256 검증 정보 없음')

def stage(info,target,progress=lambda n,t:None,log=lambda x:None,cancel=lambda:False):
    info=validate(info);target=Path(target).resolve()
    if not target.is_file():raise ValueError('현재 실행 파일이 없습니다.')
    staged=target.with_name('.'+target.name+'.update-'+uuid.uuid4().hex)
    expected=None
    try:
        for attempt in range(3):
            if cancel():raise Cancelled()
            try:
                expected=checksum_for(read_small(info['checksum_url']),info['name'])
                if info.get('sha256') and info['sha256'].lower()!=expected:raise ValueError('릴리스 SHA-256 정보 불일치')
                total=0;h=hashlib.sha256()
                with open_url(info['url']) as r, staged.open('xb') as f:
                    while True:
                        if cancel():raise Cancelled()
                        b=r.read(256*1024)
                        if not b:break
                        total+=len(b)
                        if total>info['size']:raise ValueError('업데이트 파일 크기 초과')
                        f.write(b);h.update(b);progress(total,info['size'])
                    f.flush();os.fsync(f.fileno())
                if total!=info['size'] or h.hexdigest()!=expected:raise ValueError('파일 크기 또는 SHA-256 불일치')
                if cancel():raise Cancelled()
                return staged,expected
            except Cancelled:raise
            except (OSError,ValueError) as e:
                staged.unlink(missing_ok=True);log(f'업데이트 다운로드 {attempt+1}/3 실패: {e}')
                if attempt==2:raise
                time.sleep(attempt+1)
    except BaseException:
        staged.unlink(missing_ok=True)
        raise
