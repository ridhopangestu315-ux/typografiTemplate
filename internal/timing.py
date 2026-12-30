"""Align the supplied words against decoded PCM. Cache by source and audio content."""
import hashlib
import json
import os
import re
import subprocess
from decimal import Decimal, ROUND_CEILING
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
from scipy.signal import stft
from common import FFMPEG, FPS, ROOT, audio_path, lyric_source, parse_yields, timing_path

def load_audio_pcm(path):
    pcm = subprocess.check_output([FFMPEG, '-v', 'error', '-i', str(path), '-ac', '1',
                                   '-ar', '16000', '-f', 'f32le', '-'])
    return np.frombuffer(pcm, np.float32), 16000

def frame_at(seconds):
    return int((Decimal(str(seconds)) * FPS).to_integral_value(rounding=ROUND_CEILING))

def tokens():
    result = []
    for phrase in parse_yields():
        raw = phrase['raw_line']
        left = phrase['char_start'] + 1
        for i, match in enumerate(re.finditer(r'\S+', raw[left:phrase['char_end']])):
            result.append(dict(phrase_idx=phrase['phrase_idx'], word_idx=i, word=match[0],
                               col_in_line=left+match.start(), source_line=phrase['source_line']))
    return result

def norm(word):
    return re.sub(r"[^\w']", '', word.casefold())

def word_matches(words, recognized):
    matcher = SequenceMatcher(None, [norm(w) for w in words],
                              [norm(w['word']) for w in recognized], autojunk=False)
    return {i+d: recognized[j+d] for i,j,n in matcher.get_matching_blocks() for d in range(n)}

def alignment(model, pcm, words, language='en', recognized=None):
    from faster_whisper.audio import pad_or_trim
    from faster_whisper.tokenizer import Tokenizer
    tok = Tokenizer(model.hf_tokenizer, model.model.is_multilingual, task='transcribe', language=language)
    duration = len(pcm)/16000
    if duration > 29:
        # Partition longer music using recognized words as time anchors.
        anchors = {i:w['start'] for i,w in word_matches(words,recognized).items()}
        limits = np.interp(np.arange(len(words)+1), [-1,*anchors,len(words)], [0,*anchors.values(),duration])
        parts = []
        first = 0
        while first < len(words):
            last = max(first+1, int(np.searchsorted(limits, limits[first]+23)))
            last = min(last,len(words))
            begin = max(0, limits[first]-.32)
            end = min(duration,limits[last]+.25,begin+29)
            ix = round(begin*16000)
            parts.extend(alignment(model,pcm[ix:round(end*16000)],words[first:last],language)+ix/16000)
            first = last
        return np.array(parts)
    enc = model.encode(pad_or_trim(model.feature_extractor(pcm)))
    def aligned(prefix):
        sentence = prefix+' '+' '.join(words)
        found = model.find_alignment(tok,[tok.encode(sentence)],enc, max(1,round(duration*100)))[0]
        if prefix:
            found = found[next(i for i,w in enumerate(found) if w['word'].strip()==']')+1:]
        # Some languages split a written word into multiple alignment pieces.
        pieces = iter(w for w in found if norm(w['word']))
        result = []
        for word in words:
            first = last = next(pieces)
            text = norm(first['word'])
            while text != norm(word):
                if not norm(word).startswith(text):
                    raise ValueError(f"Cannot map alignment to source word {word!r}")
                last = next(pieces)
                text += norm(last['word'])
            result.append((first['start'],last['end']))
        return np.array(result)
    times = aligned('')
    # DTW assigns leading silence to its first token. A separate intro token absorbs it.
    times[0] = aligned(' [Music]')[0]
    return times

def run(force=False):
    import faster_whisper
    audio = audio_path()
    hint_file = ROOT/'internal'/'anchor_hints.json'
    hints = []
    observations = []
    digest = hashlib.sha256(audio.read_bytes()).hexdigest()
    if hint_file.exists():
        spec = json.loads(hint_file.read_text(encoding='utf-8-sig'))
        if spec.get('audio_sha256') == digest:
            hints = spec['phrases']
            observations = spec.get('word_observations',[])
    words = tokens()
    labels = [w['word'] for w in words]
    identities = [(w['phrase_idx'],w['word_idx'],w['word']) for w in words]
    def signature_of(value):
        return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
    signature = [digest,signature_of(identities),signature_of(hints),signature_of(observations)]
    cache = timing_path()
    prior = None
    if cache.exists() and not force:
        data = json.loads(cache.read_text(encoding='utf-8-sig'))
        old = data.get('signature',[])
        same_words = identities == [(w['phrase_idx'],w['word_idx'],w['word']) for w in data['words']]
        if data.get('alignment_version') == 3 and old == signature and same_words:
            for saved,w in zip(data['words'],words):
                saved.update(w)
            if data.get('source_sha256') != hashlib.sha256(lyric_source().read_bytes()).hexdigest():
                data.update(source=lyric_source().name,source_sha256=hashlib.sha256(lyric_source().read_bytes()).hexdigest())
                cache.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
            return data['words']
        if (data.get('alignment_version') == 2 and len(old)==3 and old[0]==digest
                and old[2]==signature[2] and same_words and data['method'].startswith('Whisper')):
            prior = data['words']
    pcm,sr = load_audio_pcm(audio)
    duration = len(pcm)/sr
    hub = Path(os.getenv('HF_HUB_CACHE',Path.home()/'.cache/huggingface/hub'))
    models = [next(iter(sorted(hub.glob('models--Systran--faster-whisper-'+name+'/snapshots/*/model.bin'))),None)
              for name in ('small','small.en')]
    paths = [(name,str(p.parent)) for name,p in zip(('small','small.en'),models) if p] or [('small','small')]
    record_path = ROOT/'internal'/'transcription.json'
    records = []
    if record_path.is_file() and not force:
        transcript = json.loads(record_path.read_text(encoding='utf-8'))
        if transcript.get('audio_sha256') == digest:
            records = transcript['models']
    estimates, loaded, languages = [], [], []
    detected = None
    for name,path in paths:
        if name.endswith('.en') and detected and detected != 'en':
            continue
        try:
            record = next((r for r in records if r['name']==name),None)
            model = None
            if record is None or prior is None:
                model = faster_whisper.WhisperModel(path,device='cpu',compute_type='int8')
            if record is None:
                segments,info = model.transcribe(pcm,word_timestamps=True,vad_filter=False)
                decoded = [dict(word=w.word.strip(),start=w.start,end=w.end,probability=w.probability)
                           for segment in segments for w in segment.words]
                record = dict(name=name,language=info.language,language_probability=info.language_probability,words=decoded)
                records.append(record)
            if name=='small':
                detected = record['language']
            if prior is None:
                estimates.append(alignment(model,pcm,labels,record['language'],record['words']))
                loaded.append(model)
                languages.append(record['language'])
        except (ValueError, RuntimeError, OSError, StopIteration) as error:
            print(f"Alignment unavailable for {Path(path).name}: {error}")
    if records:
        record_path.write_text(json.dumps(dict(audio_sha256=digest,models=records),ensure_ascii=False),encoding='utf-8')
    freq,t,spectrum = stft(pcm,sr,nperseg=480,noverlap=400)
    level = np.log1p(100*np.abs(spectrum[(freq>=250)&(freq<=4200)]))
    flux = np.maximum(0,np.diff(level,prepend=level[:,:1],axis=1)).mean(axis=0)
    if prior:
        method='Whisper forced word alignment + local spectral flux'
        times=np.array([(w['onset_s'],w['end_s']) for w in prior])
        spreads=np.array([w['model_spread_s'] for w in prior])
        for w,old in zip(words,prior):
            if old.get('hinted'):
                w['hinted']=True
    elif estimates:
        method='Whisper forced word alignment + local spectral flux'
        times=np.median(estimates,axis=0)
        spreads=np.ptp([x[:,0] for x in estimates],axis=0)
        # Optional per-phrase windows verified against the recording (internal/anchor_hints.json).
        for hint in hints:
            idx=[i for i,w in enumerate(words) if hint['from']<=w['phrase_idx']<=hint['to']]
            begin,end=hint['window']
            ix=round(begin*16000)
            if not idx:
                continue
            part=[alignment(m,pcm[ix:round(end*16000)],[words[i]['word'] for i in idx],language)+begin
                  for m,language in zip(loaded,languages)]
            times[idx]=np.median(part,axis=0)
            spreads[idx]=np.ptp([x[:,0] for x in part],axis=0)
            for i in idx: words[i]['hinted']=True
    else:
        # Provisional timing follows the current recording's voiced-band energy.
        # A previous song's table is never a fallback for a different signature.
        power=level.mean(axis=0)
        mass=np.cumsum(np.maximum(power-np.percentile(power,20),.0001))
        weights=np.cumsum([0]+[max(2,len(norm(w['word'])))**.6 for w in words])
        bounds=np.interp(weights/weights[-1],mass/mass[-1],t)
        times=np.column_stack((bounds[:-1],bounds[1:]))
        method='Provisional word-length and audio-energy estimate'
    # Observations are recording-specific and require an exact phrase/word match.
    phrases = [p['text'] for p in parse_yields()]
    for hint in observations:
        i = next((i for i,w in enumerate(words) if w['phrase_idx']==hint['phrase_idx']
                  and phrases[w['phrase_idx']]==hint['phrase'] and w['word_idx']==hint['word_idx']
                  and w['word']==hint['word']),None)
        if i is not None:
            times[i,0] = hint['onset_s']
            words[i]['onset_evidence'] = hint['evidence']
    starts = []
    for i,(onset,end) in enumerate(times):
        near = np.flatnonzero(abs(t-onset)<=.04)
        if len(near) and not prior and 'onset_evidence' not in words[i]:
            weight = np.exp(-.5*((t[near]-onset)/.022)**2)
            onset = t[near[np.argmax(flux[near]*weight)]]
        starts.append(round(float(onset),3))
    # Leave a distinct onset frame even when alignment collapses fast syllables.
    for i in reversed(range(len(starts))):
        limit = (starts[i+1] if i+1<len(starts) else duration)-1/FPS
        starts[i] = round(max(0,min(starts[i],limit)),3)
    for i,w in enumerate(words):
        start = starts[i]
        end = round(max(start,min(times[i,1],starts[i+1] if i+1<len(starts) else duration)),3)
        fs = frame_at(start)
        stop = min(frame_at(duration)-1,frame_at(starts[i+1])-1 if i+1<len(words) else frame_at(duration)-1)
        fc = fs if len(w['word'])==1 else min(stop,fs+max(len(w['word'])-1,round((end-start)*FPS*.58)))
        spread = float(spreads[i]) if estimates or prior else 0
        low = prior[i]['uncertain'] if prior else len(estimates)<2 or spread>.1201 or end-start<.055
        w.update(onset_s=start,end_s=end,duration_s=round(end-start,3),frame_start=fs,frame_complete=fc,
                 confidence='reviewed estimate' if w.get('onset_evidence') else 'low' if low else 'model agreement',
                 uncertain=bool(low or w.get('onset_evidence')),model_spread_s=round(spread,3))
    data = dict(signature=signature,alignment_version=3,audio=audio.name,source=lyric_source().name,
                source_sha256=hashlib.sha256(lyric_source().read_bytes()).hexdigest(),duration=duration,
                language=detected or next((r['language'] for r in records),None),
                models=[r['name'] for r in records],method=method,words=words)
    cache.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
    return words

