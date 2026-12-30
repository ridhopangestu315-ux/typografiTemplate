"""One monitor texture. All editor decorations use the same glyph advances."""
import ast
import bisect
import io
import re
import tokenize
from functools import lru_cache
import cv2
import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont
from common import NAME, ROOT, audio_path, lyric_source, source_lines

LINE, TOP, SIDE, CODE = 90, 175, 326, 448
PANEL_H, STATUS = 1670, 60
FONT_SIZE = 60

@lru_cache(None)
def font(size,bold=False):
    for name in (('JetBrainsMono-Bold.ttf','consolab.ttf') if bold else ('JetBrainsMono-Regular.ttf','consola.ttf','lucon.ttf')):
        try:
            return ImageFont.truetype(name,size)
        except OSError:
            pass
    return ImageFont.truetype('DejaVuSansMono.ttf',size)

ADV = font(FONT_SIZE).getlength('0')
KW = set(__import__('keyword').kwlist)

class Monitor:
    def __init__(self,cfg):
        self.cfg=cfg
        self.lines=source_lines()
        self.width=max(2850,int(CODE+max(map(len,self.lines))*ADV+240))
        self.height=PANEL_H
        self.bg=ImageColor.getrgb(cfg['background'])
        self.base=Image.new('RGB',(self.width,PANEL_H),self.bg)
        src_text='\n'.join(self.lines)
        try:
            tree=ast.parse(src_text)
        except SyntaxError:
            tree=None
        if tree is not None:
            yield_fn=next((n.name for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and any(isinstance(y,ast.Yield) for y in ast.walk(n))),None)
            cls=next((n.name for n in ast.walk(tree) if isinstance(n,ast.ClassDef)),None)
            self.fn=yield_fn or cls or next((n.name for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)),lyric_source().stem)
            self.crumb_icon='ƒ' if yield_fn else '•'
            module=next((n.module for n in ast.walk(tree) if isinstance(n,ast.ImportFrom) and n.module),None)
        else:
            fn_m=next((re.match(r'^\s*(?:async\s+)?def\s+(\w+)',s) for s in self.lines if re.match(r'^\s*(?:async\s+)?def\s+(\w+)',s)),None)
            cls_m=next((re.match(r'^\s*class\s+(\w+)',s) for s in self.lines if re.match(r'^\s*class\s+(\w+)',s)),None)
            imp_m=next((re.match(r'^\s*from\s+([\w.]+)\s+import',s) for s in self.lines if re.match(r'^\s*from\s+([\w.]+)\s+import',s)),None)
            self.fn=(cls_m.group(1) if cls_m else fn_m.group(1) if fn_m else lyric_source().stem)
            self.crumb_icon='•' if cls_m else 'ƒ'
            module=imp_m.group(1) if imp_m else None
        self.tab2=(module+'.py') if module else 'AGENTS.md'
        self.tokens=[[] for _ in self.lines]
        self.names={}
        try:
            for t in tokenize.generate_tokens(io.StringIO(src_text).readline):
                if t.type in (tokenize.NAME,tokenize.NUMBER,tokenize.STRING,tokenize.OP,tokenize.COMMENT):
                    ln,col=t.start
                    if t.end[0]!=ln: continue
                    self.tokens[ln-1].append((col,t.end[1],t.type,t.string))
                    if t.type==tokenize.NAME and t.string not in KW: self.names.setdefault(t.string,ln-1)
        except tokenize.TokenError:
            pass
        for ln,s in enumerate(self.lines):
            if self.tokens[ln] or not s.strip(): continue
            try:
                for t in tokenize.generate_tokens(io.StringIO(s).readline):
                    if t.type in (tokenize.NAME,tokenize.NUMBER,tokenize.STRING,tokenize.OP,tokenize.COMMENT):
                        if t.end[0]!=1: continue
                        self.tokens[ln].append((t.start[1],t.end[1],t.type,t.string))
                        if t.type==tokenize.NAME and t.string not in KW: self.names.setdefault(t.string,ln)
            except (tokenize.TokenError, IndentationError):
                for m in re.finditer(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|\b\d+(?:\.\d+)?\b|\b[A-Za-z_]\w*\b|\S', s):
                    tok=m.group(0)
                    kind=(tokenize.STRING if tok[0] in '"\'' else
                          tokenize.NUMBER if tok[0].isdigit() else
                          tokenize.NAME if tok[0].isalpha() or tok[0]=='_' else tokenize.OP)
                    self.tokens[ln].append((m.start(),m.end(),kind,tok))
                    if kind==tokenize.NAME and tok not in KW: self.names.setdefault(tok,ln)
        self.functions=set()
        if tree is not None:
            self.functions={n.name for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
            self.functions.update(n.targets[0].id for n in ast.walk(tree) if isinstance(n,ast.Assign)
                                  and isinstance(n.value,ast.Lambda) and isinstance(n.targets[0],ast.Name))
        else:
            for s in self.lines:
                m=re.match(r'^\s*(?:async\s+)?def\s+(\w+)',s)
                if m: self.functions.add(m.group(1))
                m=re.match(r'^\s*(\w+)\s*=\s*\(?lambda\b',s)
                if m: self.functions.add(m.group(1))
        self.diagnostics={}
        for ln,s in enumerate(self.lines):
            m=re.match(r'^(\s*\w+\s*=\s*)(lambda)\b',s)
            if m:
                self.diagnostics[ln]=(m.start(2),m.end(2),'#e3b45f','E731 · use def')
            if '->' in s and not re.match(r'^\s*(?:async\s+)?def\b',s):
                col=s.find('->')
                self.diagnostics[ln]=(col,col+2,'#ed708a','SyntaxError · invalid syntax')
        if tree is not None:
            bound={n.id for n in ast.walk(tree) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)}
            bound.update(self.functions)
            for n in tree.body:
                if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                    for dec in n.decorator_list:
                        head=dec.value if isinstance(dec,ast.Subscript) else dec.func if isinstance(dec,ast.Call) else dec
                        if isinstance(head,ast.Name) and head.id not in bound and not any(
                            a.asname==head.id or a.name.split('.')[0]==head.id for a in ast.walk(tree) if isinstance(a,ast.alias)
                        ):
                            ln=head.lineno-1
                            col=self.lines[ln].find(head.id)
                            self.diagnostics[ln]=(col,col+len(head.id),'#ed708a','Undefined name')
        else:
            builtins_dec={'property','staticmethod','classmethod','dataclass'}
            for ln,s in enumerate(self.lines):
                m=re.match(r'^\s*@(\w+)',s)
                if m and m.group(1) not in builtins_dec and m.group(1) not in self.functions:
                    self.diagnostics[ln]=(m.start(1),m.end(1),'#ed708a','Undefined name')
        self.code_alert=list(self.diagnostics)
        self.edits=[]
        self.source=lyric_source().name
        self.chrome()
        self.terminal_y=TOP+len(self.lines)*LINE+12
        self.last_scroll=max(0,self.terminal_y+337-(PANEL_H-STATUS))
    def chrome(self):
        d=ImageDraw.Draw(self.base)
        w=self.width
        d.rectangle((0,0,w,TOP-1),fill='#11151c')
        d.rectangle((0,0,SIDE-1,PANEL_H),fill='#0d1117')
        d.line((SIDE,0,SIDE,PANEL_H),fill='#29313c',width=2)
        d.text((28,27),'EXPLORER',font=font(25,True),fill='#99a4b1')
        d.text((26,106),NAME.upper(),font=font(27,True),fill='#c3cbd4')
        for j,s in enumerate(dict.fromkeys((self.source,self.tab2,'internal/',audio_path().suffix[1:]+'  audio','AGENTS.md'))):
            d.text((34,174+j*57),s,font=font(26),fill='#a5b5c4' if not j else '#697582')
        d.text((w//2,8),self.source+'  /  '+NAME,font=font(26),fill='#828d9b',anchor='mt')
        d.rectangle((SIDE,54,SIDE+456,115),fill='#1a2028')
        d.line((SIDE,54,SIDE+456,54),fill='#679bc9',width=3)
        d.text((SIDE+22,64),'py  '+self.source,font=font(31),fill='#c1cbd5')
        d.ellipse((SIDE+413,78,SIDE+426,91),fill='#c4cdd7')
        d.text((SIDE+487,65),self.tab2,font=font(30),fill='#74808e')
        d.text((SIDE+29,129),f'{NAME}  ›  {self.source}  ›  {self.crumb_icon} {self.fn}',font=font(28),fill='#8395a5')
        d.line((0,PANEL_H-STATUS,w,PANEL_H-STATUS),fill='#314254',width=2)
        d.rectangle((0,PANEL_H-STATUS+2,w,PANEL_H),fill='#101c2a')
        d.text((27,PANEL_H-47),f"git:{self.cfg['branch']}    ●  {self.cfg['handle']}",font=font(30),fill='#a1bbd3')
        d.text((w-34,PANEL_H-47),'UTF-8    Python',font=font(30),fill='#a1bbd3',anchor='rt')

    def bind_events(self,events):
        self.edits=[e['frame'] for e in events]

    @lru_cache(maxsize=256)
    def row(self,ln,text,active,alert):
        cfg=self.cfg
        row=Image.new('RGB',(self.width-SIDE,LINE),'#121922' if active else self.bg)
        d=ImageDraw.Draw(row)
        if active:
            d.line((0,0,row.width,0),fill='#26303c')
            d.line((0,LINE-1,row.width,LINE-1),fill='#26303c')
        fg='#c0d8ea' if active else '#657480'
        d.text((75,LINE//2),str(ln+1),font=font(37),fill=fg,anchor='rm')
        d.line((91,2,91,LINE-3),fill='#4e805f',width=3)
        base=CODE-SIDE
        indent=len(text)-len(text.lstrip())
        for col in range(0,indent,4):
            xx=round(base+col*ADV)
            d.line((xx,0,xx,LINE),fill='#222c35',width=1)
        for start,end,kind,token in self.tokens[ln]:
            if start>=len(text): break
            s=text[start:end]
            if kind==tokenize.STRING: color=cfg['string']
            elif token in KW or self.lines[ln][:start].strip()=='@': color=cfg['keyword']
            elif token in self.functions or self.lines[ln][end:].startswith('('): color='#86bafa'
            elif kind==tokenize.NAME: color=cfg['identifier']
            elif kind==tokenize.NUMBER: color='#ecac79'
            elif kind==tokenize.COMMENT: color='#738393'
            else: color='#c7d2d9'
            x=base+start*ADV
            for dx,dy,ink in ((3,5,'#010306'),(2,3,'#081018'),(1,2,'#465359'),(0,0,color)):
                d.text((x+dx,LINE/2+dy),s,font=font(FONT_SIZE,True),fill=ink,anchor='lm')
        if alert:
            start,end,hue,label=self.diagnostics[ln]
            x=base+start*ADV
            edge=base+end*ADV
            color=tuple(round(a+(b-a)*alert/5) for a,b in zip(self.bg,ImageColor.getrgb(hue)))
            pts=[(p,76+int(2*np.sin((p-x)*.48))) for p in range(round(x),round(edge)+1,2)]
            d.line(pts,fill=color,width=2)
            d.ellipse((13,40,23,50),fill=color)
            bx=round(base+len(text)*ADV+20)
            d.rounded_rectangle((bx,23,bx+font(24).getlength(label)+24,65),6,outline=color,width=2)
            d.text((bx+12,44),label,font=font(24),fill=color,anchor='lm')
        return row

    @lru_cache(maxsize=192)
    def softened_row(self,ln,alert,blur):
        strip=self.row(ln,self.lines[ln],False,alert)
        return Image.fromarray(cv2.GaussianBlur(np.asarray(strip),(0,0),blur/4)) if blur>=2 else strip

    @lru_cache(maxsize=12)
    def reflection(self,ln,col,alert):
        row=self.row(ln,self.lines[ln][:col],True,alert)
        width=min(row.width-CODE+SIDE,round(col*ADV)+8)
        pixels=np.asarray(row)[::-1,CODE-SIDE:CODE-SIDE+width].astype(np.float32)
        ink=np.maximum(pixels-np.float32([18,25,34]),0)
        fade=self.cfg['reflection']*np.exp(-np.arange(LINE,dtype=np.float32)/36)
        return Image.fromarray(np.uint8(self.bg+ink*fade[:,None,None]))

    def frame(self,state,frame,scroll,zoom,terminal,focus,alert_age):
        im=self.base.copy()
        y0=TOP-scroll
        row_num,col=state
        for ln in range(max(0,int((TOP-y0)//LINE)),row_num+1):
            y=round(y0+ln*LINE)
            if y>=PANEL_H-STATUS: break
            text=self.lines[ln] if ln<row_num else self.lines[ln][:col]
            active=ln==row_num
            alert=0
            if ln in self.code_alert and text==self.lines[ln]:
                age=frame-alert_age[ln]
                alert=round(5*np.clip(min(age/6,(98-age)/24),0,1))
            blur=round(4*min(2,abs(ln-focus)/4)*self.cfg['depth_blur'])
            strip=self.row(ln,text,True,alert) if active else self.softened_row(ln,alert,blur)
            upper=max(0,TOP-y)
            lower=min(LINE,PANEL_H-STATUS-y)
            if lower>upper: im.paste(strip.crop((0,upper,strip.width,lower)),(SIDE,y+upper))
            if active and y>=TOP and y+LINE*2<PANEL_H-STATUS:
                # Vertical reflection only of visible ink; decay in linear intensity.
                im.paste(self.reflection(ln,col,alert),(CODE,y+LINE))
        d=ImageDraw.Draw(im)
        x=CODE+col*ADV
        y=round(y0+row_num*LINE)
        if TOP<=y<PANEL_H-STATUS-LINE:
            ink=self.cfg['cursor_alt'] if '"' in self.lines[row_num][:col] and row_num%2==0 else self.cfg['cursor']
            i=bisect.bisect_right(self.edits,frame)-1
            age=frame-self.edits[i] if i>=0 else frame
            if age<26 or age%60<30:
                d.rectangle((round(x-3),y+14,round(x+9),y+LINE-14),fill='#263848')
                d.rectangle((round(x-1),y+16,round(x+7),y+LINE-16),fill='#5d798f')
                d.rectangle((round(x+1),y+17,round(x+5),y+LINE-17),fill=ink)
            left=self.lines[row_num][:col]
            if left.endswith(('(',')')) and '"' not in left:
                d.rectangle((round(x-ADV),y+12,round(x-1),y+LINE-10),outline='#ad9973',width=2)
            token=next(((start,end,s) for start,end,kind,s in self.tokens[row_num]
                        if kind==tokenize.NAME and start+2<=col<end and
                        (s in ('lambda','class') or left[:start].rstrip().endswith('def') or self.names.get(s,row_num)<row_num)),None)
            if token:
                start,end,full=token
                prefix=left[start:]
                options=[full]+sorted(s for s,first in self.names.items() if s!=full and first<row_num and s.startswith(prefix))[:2]
                xx=min(round(x),self.width-572)
                yy=min(y+LINE+8,PANEL_H-STATUS-len(options)*48-16)
                d.rounded_rectangle((xx,yy,xx+548,yy+len(options)*48+10),8,fill='#121a24',outline='#415467',width=2)
                for j,s in enumerate(options):
                    top=yy+5+j*48
                    if not j: d.rectangle((xx+5,top,xx+543,top+47),fill='#223952')
                    d.text((xx+14,top+24),s,font=font(29),fill='#b9ccdd',anchor='lm')
                    d.text((xx+527,top+24),'keyword' if s in KW else 'symbol',font=font(21),fill='#8297aa',anchor='rm')
        # Only already-entered lines contribute to the minimap, including the current prefix.
        map_x=self.width-116
        for ln in range(row_num+1):
            visible=self.lines[ln] if ln<row_num else self.lines[ln][:col]
            if visible.strip():
                indent=len(visible)-len(visible.lstrip())
                yy=TOP+13+ln*min(5,(PANEL_H-TOP-STATUS-24)/len(self.lines))
                d.line((map_x+indent*.8,yy,map_x+min(95,len(visible)*.9),yy),
                       fill='#738f85' if ln==row_num else '#2c3e49',width=2)
        span=PANEL_H-STATUS-TOP
        thumb=min(span,span*span/max(span,self.terminal_y-TOP+337))
        track_y=TOP+(span-thumb)*scroll/max(1,self.last_scroll)
        d.rectangle((self.width-8,track_y,self.width-2,track_y+thumb),fill='#46545f')
        d.text((self.width-478,PANEL_H-45),f'Ln {row_num+1}, Col {col+1}',font=font(23),fill='#99b0c5',anchor='rt')
        if terminal: d.ellipse((SIDE+413,78,SIDE+426,91),fill='#1a2028')
        ty=max(TOP,round(self.terminal_y-scroll))
        if terminal and ty<PANEL_H-STATUS:
            d.rectangle((SIDE,ty,self.width,PANEL_H-STATUS-1),fill='#0c1016')
            d.line((SIDE,ty,self.width,ty),fill='#3b4857',width=3)
            d.text((CODE,ty+14),'TERMINAL',font=font(30,True),fill='#b8c5d5')
            entries=[self.cfg['terminal_cmd'].format(source=self.source),*self.cfg['terminal_lines']]
            for j,s in enumerate(entries):
                sy=ty+70+j*53
                if sy+40<PANEL_H-STATUS:
                    d.text((CODE,sy),('› ' if j==0 else '')+s,font=font(34),fill=('#94c5cd','#91a0b1','#a8a398','#90bd92')[min(j,3)])
        return np.asarray(im)

