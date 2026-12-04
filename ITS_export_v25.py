import json, pathlib, shutil, subprocess, tempfile, math, time, threading, queue, os, sys
from datetime import datetime
P=pathlib.Path
class Cancelled(Exception): pass

def load_plan(path):
    p=json.loads(P(path).read_text(encoding='utf-8-sig'))
    if p.get('version')!=2 or p.get('quality') not in (0,480,720,1080) or not isinstance(p.get('audio'),bool): raise ValueError('動画出力用JSONの形式が違います。')
    meta={s['id']:s for s in p['sources']}
    if any(not isinstance(s['id'],str) or not s['id'] or not isinstance(s['name'],str) or not isinstance(s['size'],int) or s['size']<=0 for s in p['sources']): raise ValueError('元動画情報が不正です。')
    if len(meta)!=len(p['sources']) or not p['ranges']: raise ValueError('動画または場面がありません。')
    for r in p['ranges']:
        if r['part'] not in meta: raise ValueError('切り出し区間の元動画がありません。')
        s=meta[r['part']]; a,b=r['start'],r['end']
        if not all(math.isfinite(x) for x in (a,b,s['duration'])) or not 0<=a<b<=s['duration']+.05: raise ValueError('切り出し区間が不正です。')
    return p

def binaries():
    result=[]
    for n in ('ffmpeg','ffprobe'):
        exe=n+('.exe' if os.name=='nt' else '')
        candidates=[P(__file__).resolve().parent/exe,P(__file__).resolve().parent/'ffmpeg'/'bin'/exe]
        found=next((str(x) for x in candidates if x.is_file()),None) or shutil.which(n)
        if not found: raise ValueError('FFmpeg / FFprobe が見つかりません。READMEの導入手順を確認してください。')
        result.append(found)
    return result

FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)
def export(p,sources,out,notify=lambda *a:None,cancel=None):
    cancel=cancel or threading.Event(); ff,fp=binaries(); out=P(out).resolve()
    def check():
        if cancel.is_set(): raise Cancelled()
    meta={s['id']:s for s in p['sources']}; streams={}
    for k,s in meta.items():
        check(); f=P(sources[k]).resolve()
        if f.name!=s['name'] or f.stat().st_size!=s['size'] or f==out or (out.exists() and os.path.samefile(f,out)): raise ValueError('元動画の名前・容量または保存先が不正です。')
        info=json.loads(subprocess.check_output([fp,'-v','error','-show_streams','-show_format','-of','json',str(f)],creationflags=FLAGS,timeout=30)); streams[k]=info['streams']
        if not any(x['codec_type']=='video' for x in streams[k]): raise ValueError('映像がありません: '+f.name)
        dur=float(info['format'].get('duration',s['duration']))
        if any(r['end']>dur+.1 for r in p['ranges'] if r['part']==k): raise ValueError('動画の実際の長さを超える区間があります。')
    first=next(x for x in streams[p['ranges'][0]['part']] if x['codec_type']=='video'); fw,fh=first['width'],first['height']
    rotation=next((x.get('rotation',0) for x in first.get('side_data_list',[]) if 'rotation' in x),0)
    if abs(rotation)%180==90: fw,fh=fh,fw
    h=max(2,(p['quality'] or fh)//2*2); w=max(2,round(h*fw/fh/2)*2)
    total=sum(r['end']-r['start'] for r in p['ranges']); done=0; began=time.monotonic()
    def run(cmd,base,duration,label,scale=95):
        check()
        with tempfile.TemporaryFile() as err:
            proc=subprocess.Popen([ff,'-nostdin','-filter_threads','2','-v','error','-progress','pipe:1','-nostats','-y']+cmd,stdout=subprocess.PIPE,stderr=err,text=True,creationflags=FLAGS)
            q=queue.Queue()
            def reader():
                for line in proc.stdout: q.put(line)
            t=threading.Thread(target=reader,daemon=True); t.start()
            try:
                while proc.poll() is None or t.is_alive() or not q.empty():
                    check()
                    try: line=q.get(timeout=.1)
                    except queue.Empty: continue
                    if line.startswith('out_time_us='):
                        try: seconds=max(0,int(line.split('=')[1])/1e6)
                        except ValueError: continue
                        fraction=min(1,(base+min(seconds,duration))/total); pct=fraction*scale if scale==95 else 95+5*min(1,seconds/total)
                        elapsed=time.monotonic()-began; eta=elapsed*(100-pct)/pct if pct>1 else None
                        notify(pct,label,eta)
                if proc.wait()!=0:
                    err.seek(0); raise RuntimeError('FFmpeg処理に失敗しました。\n'+err.read().decode('utf-8','replace')[-2500:])
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try: proc.wait(timeout=3)
                    except subprocess.TimeoutExpired: proc.kill(); proc.wait()
                t.join(timeout=2); proc.stdout.close()
    with tempfile.TemporaryDirectory(prefix='.its_export_',dir=out.parent) as tmp:
        d=P(tmp)
        for i,r in enumerate(p['ranges']):
            k=r['part']; dur=r['end']-r['start']; label=f'場面 {i+1} / {len(p["ranges"])}'; notify(done/total*95,label,None)
            cmd=['-ss',str(r['start']),'-i',str(sources[k])]; has=any(x['codec_type']=='audio' for x in streams[k])
            if p['audio'] and not has: cmd+=['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
            cmd+=['-t',str(dur),'-map','0:v:0','-vf',f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30','-c:v','libx264','-pix_fmt','yuv420p','-preset','fast','-crf','22','-threads','2']
            cmd+=['-map','0:a:0' if has else '1:a:0','-af','apad','-c:a','aac','-ar','48000','-ac','2'] if p['audio'] else ['-an']
            run(cmd+[str(d/f'{i}.mp4')],done,dur,label); done+=dur
        (d/'list.txt').write_text(''.join(f"file '{i}.mp4'\n" for i in range(len(p['ranges']))),encoding='ascii')
        notify(95,'動画を結合中',None); run(['-f','concat','-safe','0','-i',str(d/'list.txt'),'-c','copy','-movflags','+faststart',str(d/'result.mp4')],0,total,'動画を結合中',5)
        check(); os.replace(d/'result.mp4',out)
    notify(100,'完了',0)

def main():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    root=tk.Tk(); root.title('ITS 映像分析 | 動画出力 v2.5'); root.geometry('780x570'); root.minsize(650,500)
    p=None; sources={}; events=queue.Queue(); cancel=threading.Event(); busy=False; last=None
    frame=ttk.Frame(root,padding=20); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='ITS 動画出力 v2.5',font=('Yu Gothic UI',20,'bold')).pack(anchor='w')
    ttk.Label(frame,text='JSON → 元動画 → MP4　｜　すべてPC内で処理').pack(anchor='w',pady=(0,12))
    info=tk.StringVar(value='出力用JSONを選択してください'); status=tk.StringVar(value='待機中'); dest=tk.StringVar(); progress=tk.DoubleVar()
    controls=[]
    def btn(parent,label,fn):
        b=ttk.Button(parent,text=label,command=fn); b.pack(side='left',padx=(0,6)); controls.append(b); return b
    def refresh():
        tree.delete(*tree.get_children())
        if p:
            for s in p['sources']: tree.insert('', 'end',iid=s['id'],values=(s.get('label','動画'),s['name'],'選択済' if s['id'] in sources else '未選択'))
        start.configure(state='normal' if p and len(sources)==len(p['sources']) and dest.get() and not busy else 'disabled')
    def choose_plan():
        nonlocal p
        f=filedialog.askopenfilename(filetypes=[('JSON','*.json')]);
        if not f:return
        try: new=load_plan(f)
        except Exception as e: messagebox.showerror('JSONエラー',str(e));return
        p=new;sources.clear(); dur=sum(r['end']-r['start'] for r in p['ranges']); info.set(f"{len(p['sources'])}本 / {len(p['ranges'])}場面 / 約{dur:.0f}秒 / {p['quality'] or '元解像度'} / 音声{'あり' if p['audio'] else 'なし'}"); dest.set(str(P(f).parent/('ITS_review_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.mp4')));refresh()
    def match_files(paths):
        if not p:return
        for s in p['sources']:
            matches=[P(f) for f in paths if P(f).is_file() and P(f).name==s['name'] and P(f).stat().st_size==s['size']]
            if len(matches)==1:sources[s['id']]=str(matches[0])
        refresh()
    def choose_files():
        if p:match_files(filedialog.askopenfilenames(title='元動画をまとめて選択'))
    def choose_folder():
        if not p:return
        f=filedialog.askdirectory();
        if f:match_files(list(P(f).iterdir()))
    def choose_one():
        if not p or not tree.selection():return
        k=tree.selection()[0]; s=next(x for x in p['sources'] if x['id']==k); f=filedialog.askopenfilename(title=s['name'])
        if f:
            if P(f).name==s['name'] and P(f).stat().st_size==s['size']:sources[k]=f;refresh()
            else:messagebox.showerror('元動画が違います','登録時と同じファイル名・容量の動画を選択してください。')
    def choose_out():
        f=filedialog.asksaveasfilename(defaultextension='.mp4',filetypes=[('MP4','*.mp4')],initialfile=P(dest.get()).name)
        if f:dest.set(f);refresh()
    def start_work():
        nonlocal busy
        try:binaries()
        except Exception as e:messagebox.showerror('準備不足',str(e));return
        out=P(dest.get());
        if out.suffix.lower()!='.mp4':messagebox.showerror('保存先','MP4を指定してください');return
        if out.exists() and not messagebox.askyesno('上書き確認','既存の出力ファイルを上書きしますか？'):return
        busy=True;cancel.clear();progress.set(0);status.set('準備中');
        for b in controls:b.configure(state='disabled')
        start.configure(state='disabled');stop.configure(state='normal');openbtn.configure(state='disabled')
        def worker():
            try:export(p,dict(sources),out,lambda *a:events.put(('progress',a)),cancel);events.put(('done',str(out)))
            except Cancelled:events.put(('cancel',None))
            except Exception as e:events.put(('error',str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def poll():
        nonlocal busy,last
        while not events.empty():
            kind,data=events.get()
            if kind=='progress':
                pct,label,eta=data;progress.set(pct);status.set(f'{label}　{pct:.1f}%　残り '+(f'約{int(eta//60)}分{int(eta%60)}秒' if eta is not None else '計算中'))
            else:
                busy=False;stop.configure(state='disabled')
                for b in controls:b.configure(state='normal')
                refresh()
                if kind=='done':last=data;status.set('出力完了');openbtn.configure(state='normal');messagebox.showinfo('完了',data)
                elif kind=='cancel':status.set('中止しました（元動画・既存出力は変更なし）')
                else:status.set('出力失敗');messagebox.showerror('出力エラー',data)
        root.after(100,poll)
    def close():
        if busy:
            if messagebox.askyesno('処理中','出力を中止しますか？'):cancel.set();status.set('中止処理中。完了後に閉じてください。')
        else:root.destroy()
    r=ttk.Frame(frame);r.pack(fill='x');btn(r,'1. JSON選択',choose_plan);ttk.Label(frame,textvariable=info).pack(anchor='w',pady=8)
    r=ttk.Frame(frame);r.pack(fill='x');btn(r,'2. 元動画を一括選択',choose_files);btn(r,'フォルダから検索',choose_folder);btn(r,'選択行を個別指定',choose_one)
    tree=ttk.Treeview(frame,columns=('label','name','state'),show='headings',height=6);tree.pack(fill='both',expand=True,pady=8)
    for k,t,w in [('label','区分',100),('name','ファイル名',400),('state','状態',90)]:tree.heading(k,text=t);tree.column(k,width=w)
    r=ttk.Frame(frame);r.pack(fill='x');btn(r,'3. 保存先変更',choose_out);ttk.Label(r,textvariable=dest,wraplength=470).pack(side='left',fill='x')
    ttk.Progressbar(frame,variable=progress,maximum=100).pack(fill='x',pady=(16,4));ttk.Label(frame,textvariable=status).pack(anchor='w')
    r=ttk.Frame(frame);r.pack(fill='x',pady=12);start=ttk.Button(r,text='MP4出力開始',command=start_work,state='disabled');start.pack(side='left');stop=ttk.Button(r,text='中止',command=cancel.set,state='disabled');stop.pack(side='left',padx=8)
    def open_folder():
        if last:
            folder=str(P(last).parent)
            if os.name=='nt':os.startfile(folder)
            else:subprocess.Popen(['open' if sys.platform=='darwin' else 'xdg-open',folder])
    openbtn=ttk.Button(r,text='保存先を開く',command=open_folder,state='disabled');openbtn.pack(side='left');root.protocol('WM_DELETE_WINDOW',close);root.after(100,poll);root.mainloop()
if __name__=='__main__':main()
