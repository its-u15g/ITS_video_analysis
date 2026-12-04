import json, subprocess, tempfile, pathlib, shutil, math

def export(plan, sources, out):
    p=json.loads(pathlib.Path(plan).read_text(encoding='utf-8-sig'))
    if p['version']!=2 or p['quality'] not in (0,480,720,1080): raise ValueError('出力形式が不正です')
    meta={s['id']:s for s in p['sources']}; out=pathlib.Path(out)
    for k,s in meta.items():
        f=pathlib.Path(sources[k]);
        if f.name!=s['name'] or f.stat().st_size!=s['size'] or f.resolve()==out.resolve(): raise ValueError('元動画または保存先を確認してください')
    def probe(f):
        return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(f)]))['streams']
    streams={k:probe(f) for k,f in sources.items()}; first=next(x for x in streams[p['ranges'][0]['part']] if x['codec_type']=='video')
    h=p['quality'] or first['height']; h=h//2*2; w=(round(h*first['width']/first['height'])//2)*2
    with tempfile.TemporaryDirectory() as tmp:
        d=pathlib.Path(tmp)
        for i,r in enumerate(p['ranges']):
            k=r['part']; a,b=r['start'],r['end']; duration=b-a
            if not all(map(math.isfinite,(a,b))) or not 0<=a<b<=meta[k]['duration']+.01: raise ValueError('区間が不正です')
            print(f'{i+1}/{len(p["ranges"])}',flush=True)
            cmd=['ffmpeg','-nostdin','-v','error','-y','-ss',str(a),'-i',str(sources[k])]; has_audio=any(x['codec_type']=='audio' for x in streams[k]); audio=p['audio']
            if audio and not has_audio: cmd+=['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
            cmd+=['-t',str(duration),'-map','0:v:0','-vf',f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30','-c:v','libx264','-pix_fmt','yuv420p','-preset','fast','-crf','22']
            cmd+=['-map','0:a:0' if has_audio else '1:a:0','-af','apad','-c:a','aac','-ar','48000','-ac','2'] if audio else ['-an']
            subprocess.run(cmd+[str(d/f'{i}.mp4')],check=True)
        (d/'list.txt').write_text(''.join(f"file '{i}.mp4'\n" for i in range(len(p['ranges']))))
        subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','concat','-safe','0','-i',str(d/'list.txt'),'-c','copy','-movflags','+faststart',str(d/'result.mp4')],check=True)
        shutil.copyfile(d/'result.mp4',out)

def main():
    import tkinter as tk
    from tkinter import filedialog,messagebox
    root=tk.Tk();root.withdraw()
    try:
        if not all(shutil.which(x) for x in ('ffmpeg','ffprobe')): raise ValueError('FFmpegとFFprobeをPATHに設定してください')
        plan=filedialog.askopenfilename(title='動画出力用JSON');
        if not plan:return
        p=json.loads(pathlib.Path(plan).read_text(encoding='utf-8-sig')); sources={}
        for s in p['sources']:
            f=filedialog.askopenfilename(title=s['label']+'：'+s['name']);
            if not f:return
            sources[s['id']]=f
        out=filedialog.asksaveasfilename(title='MP4保存先',defaultextension='.mp4',filetypes=[('MP4','*.mp4')]);
        if not out:return
        export(plan,sources,out);messagebox.showinfo('完了','MP4を保存しました')
    except Exception as e:messagebox.showerror('エラー',str(e))
    finally:root.destroy()
if __name__=='__main__':main()
