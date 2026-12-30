"""Continuous camera on a concave cylindrical display. Units are texture pixels."""
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d, minimum_filter1d
from scipy.interpolate import PchipInterpolator
from common import FPS, W, H, FFMPEG, _sha256, audio_path, camera_path, total_frames
from plane import ADV,CODE,TOP,LINE,PANEL_H

def build(words,force=False,monitor=None,events=None):
    from common import load_tampilan
    from plane import Monitor
    import schedule
    monitor=monitor or Monitor(load_tampilan())
    events=events or schedule.build(words)['events']
    monitor.bind_events(events)
    n=total_frames()
    target=camera_path()
    metadata=target.with_suffix('.json')
    signature=hashlib.sha256(json.dumps([_sha256(Path(__file__)),_sha256(audio_path()),
        monitor.lines,monitor.width,monitor.last_scroll,W,H,FPS,n,ADV,LINE,TOP,CODE,
        [(w['source_line'],w['col_in_line'],w['word'],w['phrase_idx'],w['frame_start'],w['frame_complete'])
         for w in words]],ensure_ascii=False).encode()).hexdigest()
    if not force and metadata.exists() and target.exists() and metadata.read_text().strip()==signature:
        cached=np.load(target,allow_pickle=False)
        if cached.shape==(n,8): return cached
    raw=subprocess.check_output([FFMPEG,'-v','error','-i',str(audio_path()),'-map','0:a:0',
                                 '-ac','1','-ar',str(FPS*100),'-f','f32le','-'])
    samples=np.frombuffer(raw,np.float32)
    samples=np.pad(samples[:n*100],(0,max(0,n*100-len(samples))))
    rms=np.sqrt(np.mean(samples.reshape(n,100)**2,axis=1))
    db=gaussian_filter1d(20*np.log10(np.maximum(rms,.001)),FPS*.28)
    lo,hi=np.percentile(db,[10,90])
    energy=np.clip((db-lo)/max(1,hi-lo),0,1)
    groups={}
    for word in words: groups.setdefault(word['phrase_idx'],[]).append(word)
    groups=list(groups.values())
    repeat=set()
    for i,(a,b) in enumerate(zip(groups,groups[1:]),1):
        tokens=lambda g:[re.sub(r'[^\w]','',w['word'].lower()) for w in g]
        first,second=tokens(a),tokens(b)
        if len(second)>=2 and any(first[j:j+2]==second[:2] for j in range(len(first)-1)):
            repeat.add(i)
    knots={}
    def key(f,x,y,z,roll,yaw,pitch):
        knots[min(n-1,max(0,round(f)))]=(x,y,z,roll,yaw,pitch)
    first=words[0]['frame_start']
    key(0,monitor.width*.45,PANEL_H*.42,min(.65,W/monitor.width*.94),12,-18,9)
    key(first*.19,CODE+220,TOP+135,.60,8,-13,7)
    key(first*.37,CODE+345,TOP+110,1.06,-4,-6,5)
    key(first*.72,CODE+780,TOP+135,1.20,-9,3,4)
    final=words[-1]['frame_complete']
    for i,group in enumerate(groups):
        firstw,lastw=group[0],group[-1]
        y=TOP+(firstw['source_line']+.5)*LINE
        start=firstw['frame_start']
        last=i==len(groups)-1
        wide=i in repeat
        if wide:
            # Frame both condition lines and their strings with a common center.
            area=monitor.lines[groups[i-1][0]['source_line']:firstw['source_line']+1]
            lo=min(len(s)-len(s.lstrip()) for s in area if s.strip())
            hi=max(map(len,area))
            x=CODE+(lo+hi)*ADV/2
            z=min(.83,W*.83/((hi-lo)*ADV))
            key(start-5,x+90,y-LINE*1.85,z*1.35,1,-1,4)
            key(group[min(1,len(group)-1)]['frame_complete'],x+30,y-LINE*1.65,z*1.05,-4,-4,4)
            key(lastw['frame_complete']+4,x+18,y-LINE*1.55,z*.98,-7,-5,4)
            continue
        for j,w in enumerate(group):
            x=CODE+(w['col_in_line']+len(w['word'])*.58)*ADV
            f=w['frame_start']+(w['frame_complete']-w['frame_start'])*.55
            t=(f-start)/max(1,lastw['frame_complete']-start)
            if last:
                z=1.27-.59*t
                key(f,x,y+130*t,z,4-8*t,3-9*t,3)
            else:
                z=(1.23 if i%3==0 else 1.01)+.12*t
                if i-1 in repeat:
                    # Carry the wider frame into the following line before pushing in.
                    z=.88+(z-.88)*min(1,t*1.35)
                roll=(-9+3*t) if i%2==0 else (4+4*t)
                key(f,x,y+8,z,roll,(-7 if i%2==0 else 6)+t*3,4)
        if not wide and not last:
            # When a sustained vowel leaves a breath, let the complete line settle in frame.
            end=lastw['frame_complete']
            gap=groups[i+1][0]['frame_start']-end
            if gap>32:
                left=firstw['col_in_line']
                right=lastw['col_in_line']+len(lastw['word'])
                z=min(1.02,W*.84/((right-left)*ADV))
                key(end+gap*.48,CODE+(left+right)*ADV*.5,y+LINE*.42,z,-4,1,3)
        if i+1 in repeat:
            w=group[-1]
            x=CODE+(w['col_in_line']+len(w['word'])*.68)*ADV
            key(w['frame_complete']+3,x,y,1.55,8,7,4)
    end_y=TOP+(words[-1]['source_line']+.5)*LINE
    last=words[-1]
    final_center=CODE+(groups[-1][0]['col_in_line']+last['col_in_line']+len(last['word']))*ADV/2
    key(min(n-1,final+12),final_center,end_y+32,.91,-4,-6,3)
    key(n-1,final_center,end_y+180,min(.68,W/monitor.width*1.7),-3,-6,3)
    frames=np.arange(n)
    keys=sorted(knots)
    values=np.array([knots[k] for k in keys])
    cam=PchipInterpolator(keys,values,axis=0)(frames)
    cam=gaussian_filter1d(cam,4,axis=0,mode='nearest')
    cam[:,2]*=1+.09*(energy-.5)
    cam[:,3]+=.9*(energy-.5)
    # Give a fast return across a long line room on both sides. Build a smooth
    # zoom envelope from the actual word bounds, including transitions on adjacent frames.
    bounds=cam[:,2].copy()
    for w in words:
        start,end=w['frame_start'],w['frame_complete']
        window=slice(start,end+1)
        line_y=TOP+(w['source_line']+.5)*LINE
        dy=np.abs(line_y-cam[window,1])+LINE*.58
        left=CODE+w['col_in_line']*ADV
        right=left+len(w['word'])*ADV
        dx=np.maximum(np.abs(left-cam[window,0]),np.abs(right-cam[window,0]))+8
        angle=np.abs(np.sin(np.deg2rad(cam[window,3])))
        bounds[window]=np.minimum(bounds[window],
            np.minimum(W*.40/(dx+angle*dy), H*.40/(dy+angle*dx)))
    cap=gaussian_filter1d(minimum_filter1d(bounds,19,mode='nearest'),4,mode='nearest')
    cam[:,2]=np.minimum(bounds,cap)
    # Smooth scrolling under the fixed tab and terminal chrome.
    scroll=np.clip(cam[:,1]-PANEL_H*.40,0,monitor.last_scroll)
    frac=np.clip((frames-final-12)/max(1,n-final-13),0,1)
    scroll += (monitor.last_scroll-scroll)*frac**2*(3-2*frac)
    cam[:,1]-=scroll
    focus=(cam[:,1]+scroll-TOP)/LINE-.5
    cam=np.column_stack([cam,scroll,focus])
    with tempfile.NamedTemporaryFile(dir=target.parent,suffix='.npy',delete=False) as f:
        np.save(f,cam)
        tmp=Path(f.name)
    tmp.replace(target)
    metadata.write_text(signature)
    return cam

class Lens:
    def __init__(self,monitor):
        self.mid=monitor.width/2
        self.r=float(monitor.cfg['curvature_radius'])
        self.focal=1920.
        # Solve rays on a subpixel-centered grid, interpolating smooth UVs per pixel.
        step=8
        y,x=np.mgrid[:H//step,:W//step].astype(np.float32)
        self.u=((x+.5)*step-W/2)/self.focal
        self.v=((y+.5)*step-H/2)/self.focal
        self.vignette=np.uint8(255*np.clip(1-.085*((self.u/.48)**2+(self.v/.62)**2),.76,1))
        self.vignette=cv2.resize(self.vignette,(W,H))[:,:,None]
        self.cfg=monitor.cfg

    def pose(self,cam):
        x,y,scale,roll,yaw,pitch=cam[:6]
        theta=(x-self.mid)/self.r
        roll,yaw,pitch=np.radians([roll,yaw,pitch])
        normal=np.array([np.sin(theta+yaw),0,np.cos(theta+yaw)])
        right=np.array([normal[2],0,-normal[0]])
        down=np.array([0.,1.,0.])
        forward=normal*np.cos(pitch)+down*np.sin(pitch)
        vertical=down*np.cos(pitch)-normal*np.sin(pitch)
        side=right*np.cos(roll)-vertical*np.sin(roll)
        vertical=right*np.sin(roll)+vertical*np.cos(roll)
        target=np.array([self.r*np.sin(theta),y,self.r*np.cos(theta)])
        eye=target-forward*self.focal/scale
        return eye,forward,side,vertical

    def pixel(self,x,y,cam):
        eye,forward,side,vertical=self.pose(cam)
        theta=(x-self.mid)/self.r
        ray=np.array([self.r*np.sin(theta),y-cam[6],self.r*np.cos(theta)])-eye
        z=ray@forward
        return np.array([W/2+self.focal*(ray@side)/z,H/2+self.focal*(ray@vertical)/z])

    def project(self,texture,cam):
        eye,forward,side,vertical=self.pose(cam)
        dx,dy,dz=[np.float32(forward[i])+self.u*np.float32(side[i])+self.v*np.float32(vertical[i]) for i in range(3)]
        a=dx*dx+dz*dz
        b=eye[0]*dx+eye[2]*dz
        c=eye[0]**2+eye[2]**2-self.r**2
        dist=(-b+np.sqrt(np.maximum(0,b*b-a*c)))/a
        tx=self.mid+self.r*np.arctan2(eye[0]+dist*dx,eye[2]+dist*dz)
        ty=eye[1]+dist*dy
        uv=cv2.resize(np.dstack((tx,ty)).astype(np.float32),(W,H),interpolation=cv2.INTER_CUBIC)
        return cv2.remap(texture,uv,None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=(2,3,6))
