"""Assign each source character exactly once on an absolute frame timeline."""
import json
from common import FPS, audio_duration, plan_path, source_lines, total_frames

def build(words):
    lines = source_lines()
    cells = [(ln,c,ch) for ln,line in enumerate(lines) for c,ch in enumerate(line)]
    index = {(ln,c):i for i,(ln,c,_) in enumerate(cells)}
    events = []
    def emit(i,frame,kind='code',w=None):
        ln,c,ch = cells[i]
        events.append(dict(frame=frame,source_line=ln,col=c,char=ch,kind=kind,
                           phrase_idx=w['phrase_idx'] if w else -1,word_idx=w['word_idx'] if w else -1))
    prev, after = 0, min(4,words[0]['frame_start'])
    for w in words:
        i = index[w['source_line'],w['col_in_line']]
        fs,fc = w['frame_start'],w['frame_complete']
        # Spread connecting code across the available vocal rest with organic typing bursts.
        intro = prev == 0 and i > 6 and fs >= 90
        partial = min(10, i)
        accept = min(max(partial, lines[0].find(';') if ';' in lines[0] else lines[0].find('(')), i)
        new_line = prev > 0 and cells[prev-1][0] != w['source_line']
        if new_line:
            # Close the previous string immediately, then hold it through its vowel.
            while prev < i and cells[prev][0] == cells[prev-1][0]:
                emit(prev,min(fs,after))
                prev += 1
            after = min(fs,max(after,fs-min(38,max(6,(i-prev)//2))))
        for j in range(prev,i):
            if intro and 0 < partial <= accept:
                if j < partial:
                    emit(j,round(fs*(.06+.16*j/partial)))
                elif j < accept:
                    emit(j,round(fs*(.32+.12*(j-partial)/max(1,accept-partial))))
                else:
                    emit(j,round(fs*(.48+.48*(j-accept)/max(1,i-accept))))
                continue
            # Ease-out burst pacing for connecting code (kinetic-typography 20-40ms feel).
            span = max(1, i - prev)
            u = (j - prev) / span
            eased = 1 - (1 - u) ** 1.35
            emit(j, min(fs, after + round(eased * max(0, fs - after - 1))))
        n = len(w['word'])
        for k in range(n):
            emit(i+k,fs+round((fc-fs)*k/max(1,n-1)),'lyric',w)
        prev,after = i+n, min(fc+1,total_frames()-1)
    for j in range(prev,len(cells)):
        emit(j,min(total_frames()-1, after + min(3,(j-prev)//40)))
    # Validate boundaries, reconstruction, and monotonically advancing cursor.
    assert len(events)==len(cells) and all(a['frame']<=b['frame'] for a,b in zip(events,events[1:]))
    for w in words:
        i=index[w['source_line'],w['col_in_line']]
        seq=events[i:i+len(w['word'])]
        assert ''.join(e['char'] for e in seq)==w['word']
        assert seq[0]['frame']==w['frame_start'] and seq[-1]['frame']==w['frame_complete']
    plan=dict(total_frames=total_frames(),fps=FPS,audio_duration=audio_duration(),words=words,events_count=len(events))
    plan_path().write_text(json.dumps(plan,indent=2,ensure_ascii=False),encoding='utf-8')
    return dict(events=events,plan=plan)


