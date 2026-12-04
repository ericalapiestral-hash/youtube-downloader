"""Windows YouTube downloader. Use only for authorized media."""
import hashlib, io, json, os, queue, re, shutil, subprocess, sys, threading, urllib.request, webbrowser
from pathlib import Path
from urllib.parse import urlparse
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk

VERSION = '2.0.0'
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

class App:
    def __init__(self, root):
        self.root=root; self.events=queue.Queue(); self.busy=False; self.cancel=threading.Event(); self.proc=None; self.jobs=[]; self.photo=None
        try: self.cfg=json.loads(CONFIG.read_text(encoding='utf-8'))
        except (OSError,ValueError): self.cfg={}
        if not isinstance(self.cfg,dict): self.cfg={}
        self.style=ttk.Style(); self.style.theme_use('clam')
        root.title('YouTube Downloader '+VERSION); root.geometry('900x690'); root.minsize(690,600)
        self.url=tk.StringVar(); self.kind=tk.StringVar(value=self.cfg.get('kind','MP4')); self.quality=tk.StringVar(value=self.cfg.get('quality','1080p')); self.folder=tk.StringVar(value=self.cfg.get('folder',str(Path.home()/'Downloads'))); self.dark=tk.BooleanVar(value=self.cfg.get('dark',True)); self.auto=tk.BooleanVar(value=self.cfg.get('auto',True)); self.status=tk.StringVar(value='준비 완료'); self.info=tk.StringVar(value='영상 정보를 불러오세요.')
        f=ttk.Frame(root,padding=18); f.pack(fill='both',expand=True); f.columnconfigure(0,weight=1); f.rowconfigure(6,weight=1); f.rowconfigure(9,weight=1)
        top=ttk.Frame(f); top.grid(row=0,column=0,sticky='ew'); ttk.Label(top,text='YouTube Downloader',font=('Segoe UI',22,'bold')).pack(side='left'); ttk.Label(top,text='v'+VERSION).pack(side='left',padx=10); ttk.Checkbutton(top,text='다크 모드',variable=self.dark,command=self.theme).pack(side='right')
        u=ttk.Frame(f); u.grid(row=1,column=0,sticky='ew',pady=8); u.columnconfigure(0,weight=1); ttk.Entry(u,textvariable=self.url).grid(row=0,column=0,sticky='ew'); ttk.Button(u,text='붙여넣기',command=self.paste).grid(row=0,column=1,padx=4); ttk.Button(u,text='영상 정보',command=self.preview).grid(row=0,column=2); ttk.Button(u,text='대기열 추가',command=self.add).grid(row=0,column=3,padx=4)
        p=ttk.Frame(f); p.grid(row=2,column=0,sticky='ew'); self.thumb=ttk.Label(p,text='썸네일'); self.thumb.pack(side='left',padx=(0,12)); ttk.Label(p,textvariable=self.info,wraplength=500,justify='left').pack(side='left',fill='x',expand=True)
        opts=ttk.Frame(f); opts.grid(row=3,column=0,sticky='ew',pady=8); ttk.Label(opts,text='형식').pack(side='left'); ttk.Combobox(opts,textvariable=self.kind,values=['MP4','MP3','M4A','WAV'],state='readonly',width=8).pack(side='left',padx=6); ttk.Label(opts,text='화질').pack(side='left'); ttk.Combobox(opts,textvariable=self.quality,values=['최고 화질','2160p','1440p','1080p','720p','480p','360p'],state='readonly',width=12).pack(side='left',padx=6)
        d=ttk.Frame(f); d.grid(row=4,column=0,sticky='ew',pady=4); d.columnconfigure(0,weight=1); ttk.Entry(d,textvariable=self.folder).grid(row=0,column=0,sticky='ew'); ttk.Button(d,text='폴더 선택',command=self.browse).grid(row=0,column=1,padx=4); ttk.Button(d,text='폴더 열기',command=self.open_folder).grid(row=0,column=2)
        ttk.Label(f,text='다운로드 대기열').grid(row=5,column=0,sticky='w',pady=(8,0)); self.list=tk.Listbox(f,height=4); self.list.grid(row=6,column=0,sticky='nsew')
        b=ttk.Frame(f); b.grid(row=7,column=0,sticky='ew',pady=6); self.start_btn=ttk.Button(b,text='다운로드 시작',command=self.start); self.start_btn.pack(side='left'); ttk.Button(b,text='선택 삭제',command=self.remove).pack(side='left',padx=4); ttk.Button(b,text='취소',command=self.stop).pack(side='left'); ttk.Label(b,textvariable=self.status).pack(side='right')
        self.bar=ttk.Progressbar(f,maximum=100); self.bar.grid(row=8,column=0,sticky='ew'); self.log=tk.Text(f,height=7,wrap='word',state='disabled'); self.log.grid(row=9,column=0,sticky='nsew',pady=6)
        bottom=ttk.Frame(f); bottom.grid(row=10,column=0,sticky='ew'); ttk.Button(bottom,text='엔진 업데이트',command=lambda:self.launch('엔진 업데이트',lambda:self.emit('log',engine_ready(True)))).pack(side='left'); ttk.Button(bottom,text='프로그램 업데이트',command=lambda:self.check_update(False)).pack(side='left',padx=4); ttk.Button(bottom,text='필수 도구 설치',command=self.install_tools).pack(side='left'); ttk.Checkbutton(bottom,text='시작 시 업데이트 확인',variable=self.auto).pack(side='right')
        self.theme(); root.protocol('WM_DELETE_WINDOW',self.close); root.after(100,self.poll)
        if self.auto.get(): root.after(700,self.auto_check)
    def theme(self):
        bg,fg,field=('#20242b','#eef2f8','#303640') if self.dark.get() else ('#f2f4f7','#20242b','#ffffff'); self.root.configure(bg=bg); self.style.configure('.',background=bg,foreground=fg,fieldbackground=field); self.style.configure('TButton',background=field); self.style.map('TButton',background=[('active','#64748b')]); self.style.map('TCombobox',fieldbackground=[('readonly',field)],foreground=[('readonly',fg)]); self.list.configure(bg=field,fg=fg); self.log.configure(bg=field,fg=fg,insertbackground=fg)
    def emit(self,k,v): self.events.put((k,v))
    def launch(self,label,fn):
        if self.busy: return False
        self.busy=True; self.cancel.clear(); self.status.set(label); self.start_btn.configure(state='disabled')
        def work():
            try: fn(); self.emit('done','취소됨' if self.cancel.is_set() else '완료')
            except Exception as e: self.emit('log',str(e)); self.emit('done','실패 — 로그 확인')
        threading.Thread(target=work,daemon=True).start(); return True
    def paste(self):
        try: self.url.set(self.root.clipboard_get().strip())
        except tk.TclError: pass
    def browse(self):
        v=filedialog.askdirectory()
        if v: self.folder.set(v)
    def open_folder(self):
        try: os.startfile(self.folder.get())
        except OSError as e: messagebox.showerror('폴더',str(e))
    def job(self):
        u=self.url.get().strip(); d=self.folder.get().strip()
        if not valid_url(u) or not d: messagebox.showwarning('확인','유효한 유튜브 주소와 저장 폴더를 입력하세요.'); return None
        return (u,self.quality.get(),self.kind.get(),d)
    def add(self):
        if self.busy: return
        j=self.job()
        if j: self.jobs.append(j); self.list.insert('end',f'{j[2]} | {j[1]} | {j[0]}'); self.url.set('')
    def remove(self):
        if self.busy: return
        for i in reversed(self.list.curselection()): self.list.delete(i); self.jobs.pop(i)
    def preview(self):
        j=self.job()
        if not j: return
        def work():
            engine_ready(); cmd=base_command()+format_args(j[1],j[2])+['--skip-download','--dump-single-json','--',j[0]]
            r=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8',errors='replace',creationflags=FLAGS,timeout=90)
            if r.returncode: raise RuntimeError(r.stderr)
            x=json.loads(r.stdout); secs=int(x.get('duration') or 0); self.emit('info',f"{x.get('title','')}\n{secs//60}:{secs%60:02d} | {estimated_size(x)}"+(' (변환 전)' if j[2]!='MP4' else ''))
            if (x.get('thumbnail') or '').startswith('https://'):
                try:
                    with request(x['thumbnail']) as r: im=Image.open(io.BytesIO(r.read(4*1024*1024))); im.thumbnail((210,118)); self.emit('thumb',im.copy())
                except Exception: pass
        self.launch('영상 정보 확인 중',work)
    def start(self):
        jobs=list(self.jobs)
        if not jobs:
            j=self.job()
            if not j: return
            jobs=[j]
        def work():
            engine_ready(); failures=0
            for i,(u,q,k,d) in enumerate(jobs,1):
                if self.cancel.is_set(): break
                Path(d).mkdir(parents=True,exist_ok=True); self.emit('log',f'[{i}/{len(jobs)}] {u}'); self.emit('progress',0)
                cmd=base_command()+format_args(q,k)+['--newline','--progress','--windows-filenames','-P',d,'-o','%(title).180B [%(id)s].%(ext)s','--',u]
                with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',creationflags=FLAGS) as p:
                    self.proc=p
                    if self.cancel.is_set(): self.kill(p)
                    for line in p.stdout:
                        self.emit('log',line.rstrip()); m=re.search(r'\[download\]\s+(\d+(?:\.\d+)?)%',line)
                        if m: self.emit('progress',float(m.group(1)))
                    rc=p.wait(); self.proc=None
                    if rc and not self.cancel.is_set(): failures+=1
                if not rc: self.emit('progress',100)
            if failures: raise RuntimeError(f'{failures}개 다운로드 실패')
        self.launch('다운로드 중',work)
    def kill(self,p):
        if p.poll() is None:
            subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=FLAGS)
    def stop(self):
        self.cancel.set()
        if self.proc: threading.Thread(target=self.kill,args=(self.proc,),daemon=True).start()
    def install_tools(self):
        if not messagebox.askyesno('설치','winget으로 FFmpeg와 Deno를 설치할까요? 설치 후 앱을 다시 시작하세요.'): return
        def work():
            for package in ('Gyan.FFmpeg','DenoLand.Deno'):
                r=subprocess.run(['winget','install','-e','--id',package,'--accept-package-agreements','--accept-source-agreements'],capture_output=True,text=True,errors='replace',creationflags=FLAGS); self.emit('log',r.stdout+r.stderr)
                if r.returncode: raise RuntimeError(f'{package} 설치 결과를 확인하세요.')
        self.launch('필수 도구 설치 중',work)
    def auto_check(self):
        def work():
            try: self.emit('log',engine_ready(True))
            except Exception as e: self.emit('log','엔진: '+str(e))
            self.lookup_update(True)
        self.launch('자동 업데이트 확인 중',work)
    def lookup_update(self,silent):
        try:
            r=release(REPO); v=version(r['tag_name'])
            if v and v>version(VERSION): self.emit('update',r)
            elif not silent: self.emit('log','최신 버전입니다.')
        except Exception as e: self.emit('log','프로그램 업데이트 확인 실패: '+str(e))
    def check_update(self,silent): self.launch('프로그램 업데이트 확인',lambda:self.lookup_update(silent))
    def apply_update(self,r):
        if not getattr(sys,'frozen',False): webbrowser.open('https://github.com/'+REPO+'/releases'); return
        if not messagebox.askyesno('업데이트',f"{r['tag_name']} 버전으로 업데이트하고 재실행할까요?"): return
        def work():
            target=Path(sys.executable); new=target.with_name(target.name+'.new'); verified_download(r,REPO,'YouTubeDownloader.exe','SHA256SUMS.txt',new); self.emit('replace',(str(target),str(new)))
        self.launch('업데이트 다운로드 중',work)
    def replace(self,paths):
        import base64
        old,new=paths
        def quote(s): return "'"+s.replace("'","''")+"'"
        script=f"$ErrorActionPreference='Stop'; $old={quote(old)}; $new={quote(new)}; $bak=$old+'.bak'; Wait-Process -Id {os.getpid()} -ErrorAction SilentlyContinue; Start-Sleep -Seconds 1; try {{ Move-Item -LiteralPath $old -Destination $bak -Force; Move-Item -LiteralPath $new -Destination $old -Force; Start-Process -FilePath $old }} catch {{ if (!(Test-Path -LiteralPath $old) -and (Test-Path -LiteralPath $bak)) {{ Move-Item -LiteralPath $bak -Destination $old -Force }}; throw }}"
        enc=base64.b64encode(script.encode('utf-16le')).decode(); subprocess.Popen(['powershell.exe','-NoProfile','-EncodedCommand',enc],creationflags=FLAGS|getattr(subprocess,'DETACHED_PROCESS',0)); self.save(); self.root.destroy()
    def poll(self):
        updates=[]
        while not self.events.empty():
            k,v=self.events.get()
            if k=='log': self.log.configure(state='normal'); self.log.insert('end',v+'\n'); self.log.see('end'); self.log.configure(state='disabled')
            elif k=='progress': self.bar['value']=v
            elif k=='info': self.info.set(v)
            elif k=='thumb': self.photo=ImageTk.PhotoImage(v); self.thumb.configure(image=self.photo,text='')
            elif k=='done': self.busy=False; self.start_btn.configure(state='normal'); self.status.set(v)
            elif k=='update': updates.append(v)
            elif k=='replace': self.replace(v); return
        for r in updates:
            if not self.busy: self.apply_update(r)
            else: self.events.put(('update',r))
        self.root.after(100,self.poll)
    def save(self):
        HOME.mkdir(parents=True,exist_ok=True); CONFIG.write_text(json.dumps({'folder':self.folder.get(),'quality':self.quality.get(),'kind':self.kind.get(),'dark':self.dark.get(),'auto':self.auto.get()},ensure_ascii=False),encoding='utf-8')
    def close(self):
        if self.busy: messagebox.showinfo('작업 중','작업이 끝난 뒤 종료하세요. 다운로드는 취소할 수 있습니다.'); return
        self.save(); self.root.destroy()

if __name__=='__main__':
    root=tk.Tk()
    App(root)
    root.mainloop()
