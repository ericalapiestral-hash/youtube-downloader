"""Bounded adaptive media transfers. Never retries a throttled request at higher concurrency."""
import json
import re
import time
import hashlib
import threading
import subprocess
from pathlib import Path

MODES=(1,2,4,8,16,32)

def downloader_args(n,aria=None):
    n=max(1,min(32,int(n)))
    args=['--concurrent-fragments',str(n),'--buffer-size','256K','--continue',
          '--retry-sleep','http:exp=1:20','--retry-sleep','fragment:exp=1:20']
    if aria:
        x=min(n,16)
        args+=['--downloader',str(aria),'--downloader','dash,m3u8:native',
               '--downloader-args',f'aria2c:--max-connection-per-server={x} --split={x} --min-split-size=4M --disk-cache=32M --file-allocation=none --max-tries=2 --retry-wait=5 --summary-interval=1 --console-log-level=warn']
    else:args+=['--downloader','native']
    return args

def speed_bytes(line):
    m=re.search(r'(?:\bat\s+|\bDL:)\s*(\d+(?:\.\d+)?)\s*([KMGT]?i?B)(?:/s)?',line,re.I)
    if not m:return None
    unit=m.group(2).lower();power={'b':0,'kb':1,'kib':1,'mb':2,'mib':2,'gb':3,'gib':3,'tb':4,'tib':4}.get(unit)
    return float(m.group(1))*(1024 if 'i' in unit else 1000)**power if power is not None else None

def throttle(line):
    return bool(re.search(r'\b429\b|too many requests|rate.limit|retry.after',line,re.I))
def transient(line):
    return throttle(line) or bool(re.search(r'\b(?:408|500|502|503|504)\b|timed? out|connection (?:reset|refused|aborted)|unable to download fragment',line,re.I))
def lower(n):
    return max((x for x in MODES if x<n),default=1)

class Meter:
    def __init__(self):
        self.lock=threading.Lock();self.latest={};self.samples=[];self.peak=0
    def sample(self,stream,line):
        value=speed_bytes(line)
        if value is None:return None
        now=time.monotonic()
        with self.lock:
            self.latest[stream]=(now,value)
            total=sum(v for t,v in self.latest.values() if now-t<=3)
            self.samples.append(total);self.peak=max(self.peak,total)
            return total
    def finish(self,stream):
        with self.lock:self.latest.pop(stream,None)
    def summary(self):
        with self.lock:return (sum(self.samples)/len(self.samples) if self.samples else 0,self.peak)
    def label(self,current):
        avg,peak=self.summary()
        return f'현재 {current/1e6:.1f} · 평균 {avg/1e6:.1f} · 최고 {peak/1e6:.1f} MB/s'

def initial_connections(mode,history,host,cap=32,line_mbps=500):
    if mode!='adaptive':return max(1,min(cap,int(mode)))
    limit=min(cap,4 if line_mbps<=100 else 8 if line_mbps<=300 else 16 if line_mbps<=500 else 32)
    return min(limit,max(1,int(history.get(host,{}).get('n',min(8,limit)))))

def next_connections(n,avg,previous,failed,cap,line_mbps):
    if failed:return lower(n)
    if avg<=0:return n
    # Compare completed transfers; don't restart a successful download just to test speed.
    limit=min(cap,4 if line_mbps<=100 else 8 if line_mbps<=300 else 16 if line_mbps<=500 else 32)
    if avg>=line_mbps*1e6/8*.85:return n
    old=previous.get('avg',0)
    if old and avg<old*.8:return lower(n)
    return min(limit,n*2) if not old or avg>old*1.10 else n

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
