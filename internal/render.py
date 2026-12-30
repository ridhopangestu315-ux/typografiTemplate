"""Render still, preview and final with the same absolute-frame scene."""
import bisect
import json
import subprocess
import tempfile
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from common import FFMPEG, FFPROBE, FPS, W, H, OUT, audio_path, audio_duration, total_frames, out_preview, out_final, load_tampilan
from camera import build as build_camera, Lens
from plane import Monitor, CODE, TOP, LINE, ADV
import schedule
import timing
cv2.setNumThreads(4)

class Scene:
    def __init__(self):
        self.words=timing.run()
        self.events=schedule.build(self.words)['events']
        self.frames=[e['frame'] for e in self.events]
        self.monitor=Monitor(load_tampilan())
        self.cam=build_camera(self.words,monitor=self.monitor,events=self.events)
        self.lens=Lens(self.monitor)
        self.alert_frames={ln:max(e['frame'] for e in self.events if e['source_line']==ln) for ln in self.monitor.code_alert}
        self.last_phrase=next(w['frame_start'] for w in self.words if w['phrase_idx']==self.words[-1]['phrase_idx'])
        y,x=np.mgrid[:48,:48]
        self.led_tile=np.float32((x%3==0)*.027+(y%3==0)*.034+np.random.default_rng(42).uniform(0,.015,x.shape))
        self.dot_level=None
        self.vignette=cv2.cvtColor(self.lens.vignette[:,:,0],cv2.COLOR_GRAY2RGB)
    def state(self,f):
        i=bisect.bisect_right(self.frames,f)-1
        return (self.events[i]['source_line'],self.events[i]['col']+1) if i>=0 else (0,0)
    def frame(self,f):
        cam=self.cam[f]
        state=self.state(f)
        tex=self.monitor.frame(state,f,cam[6],cam[2],f>=self.last_phrase,cam[7],self.alert_frames)
        cfg=self.monitor.cfg
        # Surface dots are screen anchored. Fade their contrast before minification.
        contrast=float(np.clip((cam[2]-.9)/.6,0,1))
        level=round(contrast*32)
        if level:
            if level!=self.dot_level:
                tile=np.uint8(255*(1-level/32*self.led_tile))
                mask=cv2.repeat(tile,(tex.shape[0]+47)//48,(tex.shape[1]+47)//48)
                self.dot_mask=cv2.cvtColor(mask[:tex.shape[0],:tex.shape[1]],cv2.COLOR_GRAY2RGB)
                self.dot_level=level
            tex=cv2.multiply(tex,self.dot_mask,scale=1/255)
        current=self.lens.project(tex,cam)
        speed=np.linalg.norm(self.cam[f,:2]-self.cam[max(0,f-1),:2])*cam[2]
        if speed>8 and cfg['motion_blur']>0:
            # Short shutter on the same visible ink, in the previous camera direction.
            history=self.lens.project(tex,cam*.80+self.cam[f-1]*.20)
            w=min(cfg['motion_blur'],(speed-8)*.01)
            current=cv2.addWeighted(current,1-w,history,w,0)
        small=cv2.resize(current,(W//3,H//3),interpolation=cv2.INTER_AREA)
        bright=cv2.subtract(small,(75,75,75,0))
        glow=cv2.resize(cv2.GaussianBlur(bright,(0,0),1.4),(W,H))
        current=cv2.addWeighted(current,1,glow,cfg['glow'],0)
        fade=min(1.,(f+1)/32,max(.22,(len(self.cam)-f)/9))
        return cv2.multiply(current,self.vignette,scale=fade/255)

def verify(path,frames,seconds,scene=None,start_frame=0):
    result=subprocess.check_output([FFPROBE,'-v','error','-count_frames','-show_streams','-of','json',str(path)])
    streams=json.loads(result)['streams']
    v,a=streams
    assert (v['codec_name'],v['profile'],v['width'],v['height'],v['pix_fmt'],v['avg_frame_rate'])==('h264','High',W,H,'yuv420p','60/1')
    assert all(v[k]=='bt709' for k in ('color_space','color_transfer','color_primaries'))
    assert int(v['nb_read_frames'])==frames and int(a['nb_read_frames'])>0
    assert a['codec_name']=='aac' and a['channels']==2 and a['sample_rate']=='48000'
    assert abs(float(a['duration'])-seconds)<.1 and abs(float(v['duration'])-seconds)<.1
    scene=scene or Scene()
    probes={}
    for w in scene.words:
        ln,col=w['source_line'],w['col_in_line']
        fs,fc=w['frame_start'],w['frame_complete']
        assert fs==timing.frame_at(w['onset_s'])
        assert scene.state(fs-1)<=(ln,col) and scene.state(fs)>=(ln,col+1)
        assert scene.state(fc)>=(ln,col+len(w['word']))
        for f,nchar in [(fs-1,1),(fs,1),(fc,len(w['word']))]:
            if start_frame<=f<start_frame+frames:
                probes.setdefault(f,[]).append((ln,col,nchar))
    for local in [min(30,frames-1),frames//2,frames-2]:
        probes.setdefault(start_frame+local,[])
    cap=cv2.VideoCapture(str(path))
    try:
        for f in range(start_frame,start_frame+frames):
            if not cap.grab(): raise ValueError(f'Missing frame {f}')
            if f not in probes: continue
            ok,bgr=cap.retrieve()
            if not ok: raise ValueError(f'Cannot decode frame {f}')
            actual=cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY)
            expected=cv2.cvtColor(scene.frame(f),cv2.COLOR_RGB2GRAY)
            error=cv2.absdiff(actual,expected)
            assert float(np.mean(error))<3, f'Scene mismatch at {f}'
            for ln,col,nchar in probes[f]:
                corners=[scene.lens.pixel(CODE+c*ADV,TOP+(ln+h)*LINE,scene.cam[f])
                         for c in (col,col+nchar) for h in (.10,.90)]
                xy=np.array(corners)
                x0,y0=np.maximum(np.floor(xy.min(axis=0)).astype(int)-3,0)
                x1,y1=np.minimum(np.ceil(xy.max(axis=0)).astype(int)+3,[W,H])
                if x1<=x0 or y1<=y0: continue
                box=np.s_[y0:y1,x0:x1]
                ink=np.maximum(actual[box],expected[box])>48
                if ink.any():
                    assert error[box][ink].mean()<16, f'Glyph mismatch at {f}, line {ln+1}'
    finally:
        cap.release()
    # Compare temporally corresponding audio, including the beginning/end of a preview.
    def pcm(p):
        raw=subprocess.check_output([FFMPEG,'-v','error','-i',str(p),'-map','0:a:0','-ac','1','-ar','8000','-f','f32le','-'])
        return np.frombuffer(raw,np.float32)
    offset=round(start_frame/FPS*8000)
    reference=pcm(audio_path())[offset:offset+round(seconds*8000)]
    sound=pcm(path)[:len(reference)]
    for i in (0,len(reference)//2,max(0,len(reference)-4000)):
        n=min(4000,len(sound)-i,len(reference)-i)
        if n>0 and np.std(reference[i:i+n])>.001:
            assert np.corrcoef(reference[i:i+n],sound[i:i+n])[0,1]>.96, 'Audio offset or mismatch'
    print(f"{path.name} | decoded {frames} frames | {v['duration']} s | {path.stat().st_size:,} bytes",flush=True)

def render(start_frame=0,end_frame=None,output=None,preview=False,crf=16,scene=None):
    scene=scene or Scene()
    end_frame=total_frames() if end_frame is None else end_frame
    assert 0<=start_frame<end_frame<=total_frames()
    start=start_frame/FPS
    stop=min(audio_duration(),end_frame/FPS)
    output=output or (out_preview(f'{start:g}-{end_frame/FPS:g}') if preview else out_final())
    OUT.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=OUT,suffix='.mp4',delete=False) as tmp:
        temp=Path(tmp.name)
    cmd=[FFMPEG,'-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0',
         '-i',str(audio_path()),'-map','0:v','-map','1:a:0','-af',f'atrim=start={start}:end={stop},asetpts=PTS-STARTPTS',
         '-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709','-c:v','libx264','-crf',str(crf),'-preset','veryfast','-profile:v','high','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709',
         '-pix_fmt','yuv420p','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709',
         '-c:a','aac','-b:a','192k','-ar','48000','-ac','2','-movflags','+faststart',str(temp)]
    try:
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            try:
                for f in range(start_frame,end_frame):
                    proc.stdin.write(memoryview(scene.frame(f)))
                    if (f+1-start_frame)%180==0: print(f'{f+1-start_frame}/{end_frame-start_frame}',flush=True)
            finally:
                proc.stdin.close()
            if proc.wait(): raise RuntimeError('FFmpeg encode failed')
        verify(temp,end_frame-start_frame,stop-start,scene,start_frame)
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)
    return output

