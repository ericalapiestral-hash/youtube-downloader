"""Bounded adaptive media transfers. Never retries a throttled request at higher concurrency."""
import json
import re
import time
import hashlib
import threading
import subprocess
from pathlib import Path

MODES=(1,2,4,8,16,32)

def profile_for(platform,clip=False):
    """Choose independently tuned strategies, without overriding site access rules."""
    if clip:
        return 'clip'
    return {
        'YouTube': 'youtube',
        '치지직': 'chzzk',
        'SOOP': 'soop',
        'Twitch': 'twitch',
        'Kick': 'kick',
        'X': 'x',
    }.get(platform, 'generic')

def profile_policy(profile):
    # Replay platforms retain their known-good 3.5 transfer path.
    return {
        'youtube':dict(label='YouTube · 단일 엔진 / 영상·음원 자동 병합',parallel=False,aria=True),
        'chzzk':dict(label='치지직 · 다시보기 HLS/DASH 병렬',parallel=True,aria=True),
        'soop':dict(label='SOOP · 다시보기 / 분할 VOD',parallel=True,aria=True),
        'twitch':dict(label='Twitch · HLS 네이티브',parallel=False,aria=False),
        'kick':dict(label='Kick · HLS 네이티브',parallel=False,aria=False),
        'x':dict(label='X · 단일 엔진 / 게시물 동영상',parallel=False,aria=True),
        'clip':dict(label='클립 · 원본 범위 보존',parallel=False,aria=False),
        'generic':dict(label='일반 영상 · 프로토콜 자동 선택',parallel=True,aria=True),
    }.get(profile,dict(label='일반 영상',parallel=True,aria=True))

def throughput_target(line_mbps):
    return min(9e6,max(0,float(line_mbps))*1e6/8*.92)

def downloader_args(n,aria=None,profile='generic',cache_mib=64):
    n=max(1,min(32,int(n)))
    if not profile_policy(profile)['aria']:aria=None
    if profile=='clip':n=1
    args=['--concurrent-fragments',str(n),'--buffer-size','1M','--continue',
          '--retry-sleep','http:exp=1:20','--retry-sleep','fragment:exp=1:20']
    if aria:
        x=min(n,16)
        # Smaller split threshold helps shorter direct HTTP videos; use the
        # same tested replay configuration for the other platforms.
        split_size='2M' if profile=='youtube' else '4M'
        args+=['--downloader',str(aria),'--downloader','dash,m3u8:native',
               '--downloader-args',f'aria2c:--max-connection-per-server={x} --split={x} --min-split-size={split_size} --disk-cache={max(4,min(64,int(cache_mib)))}M --file-allocation=none --max-tries=2 --retry-wait=5 --summary-interval=1 --console-log-level=warn']
    else:args+=['--downloader','native']
    return args

def speed_bytes(line):
    m=re.search(r'(?:\bat\s+|\bDL:)\s*(\d+(?:\.\d+)?)\s*([KMGT]?i?B)(?:/s)?',line,re.I)
    if not m:return None
    unit=m.group(2).lower();power={'b':0,'kb':1,'kib':1,'mb':2,'mib':2,'gb':3,'gib':3,'tb':4,'tib':4}.get(unit)
    return float(m.group(1))*(1024 if 'i' in unit else 1000)**power if power is not None else None

def throttle(line):
    return bool(re.search(r'(?:HTTP(?:\s+Error|/\d(?:\.\d+)?)?|status(?:\s+code)?)[\s:=]+429\b|too many requests|rate.limit(?:ed|ing| exceeded)|retry-after:',line,re.I))
def transient(line):
    return throttle(line) or bool(re.search(r'\b(?:408|500|502|503|504)\b|timed? out|connection (?:reset|refused|aborted)|unable to download fragment',line,re.I))
def lower(n):
    return max((x for x in MODES if x<n),default=1)

class Meter:
    def __init__(self):
        self.lock=threading.Lock();self.latest={};self.peak=0;self.last_time=None;self.last_total=0;self.weighted_sum=0;self.weight=0
        self.percent = {}
    def split_progress(self,stream,value):
        with self.lock:
            self.percent[stream]=value
            return sum(self.percent.values())/2
    def sample(self,stream,line):
        value=speed_bytes(line)
        if value is None:return None
        now=time.monotonic()
        with self.lock:
            self.latest[stream]=(now,value)
            total=sum(v for t,v in self.latest.values() if now-t<=3)
            if self.last_time is not None:
                dt=min(3,max(0,now-self.last_time));self.weighted_sum+=self.last_total*dt;self.weight+=dt
            self.last_time=now;self.last_total=total;self.peak=max(self.peak,total)
            return total
    def finish(self,stream):
        with self.lock:self.latest.pop(stream,None)
    def summary(self):
        with self.lock:return (self.weighted_sum/self.weight if self.weight else self.last_total,self.peak)
    def label(self,current):
        avg,peak=self.summary()
        return f'현재 {current/1e6:.1f} · 평균 {avg/1e6:.1f} · 최고 {peak/1e6:.1f} MB/s'

def initial_connections(mode,history,host,cap=32,line_mbps=500):
    cap=max(1,min(32,int(cap)))
    previous=history.get(host,{})
    if mode=='maximum':
        # Start at 16 rather than a burst of 32 connections; grow only on successful work.
        return min(cap,max(1,int(previous.get('n',16))))
    if mode=='adaptive':
        # Link rate is a target, not a limit on connection count.
        return min(cap,max(1,int(previous.get('n',8))))
    try:return max(1,min(cap,int(mode)))
    except (ValueError,TypeError):return min(cap,8)

def next_connections(n,avg,previous,failed,cap,line_mbps,mode='adaptive'):
    cap=max(1,min(32,int(cap)))
    if failed:return min(cap,lower(n))
    if avg<=0:return min(cap,n)
    if mode not in ('adaptive','maximum'):return min(cap,n)
    target=line_mbps*1e6/8*(.94 if mode=='maximum' else .92)
    if avg>=target:return min(cap,n)
    old=previous.get('avg',0)
    if old and avg<old*.90:return min(cap,lower(n))
    if n>=cap:return cap
    if not old or avg>=old*.98:
        return min(cap,next((x for x in MODES if x>n),cap))
    return min(cap,n)

def skip_split_probe(info):
    """A preview can rule out split transfers even without selecting a quality."""
    if info.get('direct') is True or info.get('entries') or info.get('is_live') or info.get('live_status') == 'is_live':
        return True
    formats = info.get('formats')
    if not isinstance(formats, list) or not formats:
        return False
    if len(formats) == 1:
        return isinstance(formats[0], dict)
    return all(
        isinstance(fmt, dict)
        and fmt.get('vcodec') not in (None, 'none')
        and fmt.get('acodec') not in (None, 'none')
        for fmt in formats
    )


def separate_formats(info):
    """Only split known, non-DRM, single video with two distinct selected formats."""
    if info.get('entries') or info.get('is_live') or info.get('live_status')=='is_live':return None
    fs=info.get('requested_formats') or []
    if len(fs)!=2:return None
    v,a=fs
    if not (v.get('vcodec') not in (None,'none') and v.get('acodec')=='none' and a.get('vcodec')=='none' and a.get('acodec') not in (None,'none')):return None
    for f in fs:
        if f.get('has_drm') or not re.fullmatch(r'[A-Za-z0-9_.-]+',str(f.get('format_id',''))):return None
    return tuple(str(f['format_id']) for f in fs)

def media_path(folder,info):
    title=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',str(info.get('title') or 'video')).strip(' .')[:100] or 'video'
    key=re.sub(r'[^A-Za-z0-9_.-]','_',str(info.get('extractor_key') or 'video'))[:40]
    ident=re.sub(r'[^A-Za-z0-9_.-]','_',str(info.get('id') or 'unknown'))[:40]
    return Path(folder)/(f'{title} [{key}-{ident}].mp4')

def part_dir(folder,url,q):
    return Path(folder)/('.downloader-parts-'+hashlib.sha256((url+'\n'+q).encode()).hexdigest()[:16])
