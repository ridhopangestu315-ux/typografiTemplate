"""common.py — shared paths, asset discovery, constants and helpers for the lyric-video pipeline."""
from __future__ import annotations
import ast
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from uuid import uuid4
from functools import lru_cache
from pathlib import Path

# ── Project root (parent of internal/) ──────────────────────────────────────
ROOT   = Path(__file__).resolve().parent.parent
NAME   = ROOT.name
INTERN = ROOT / "internal"
OUT    = ROOT / "out"

# Folders never scanned for song/lyric assets (visual reference is not a song source).
SKIP_DIRS = {".venv", "venv", ".agents", ".agent", ".git", "internal", "out", "referensi",
             "__pycache__", "node_modules"}
AUDIO_EXT = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".mpeg", ".mpga"}
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}

FPS    = 60

def _scan(exts) -> list[Path]:
    found = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS]
        for f in files:
            if Path(f).suffix.lower() in exts:
                found.append(Path(base) / f)
    return found

# ── Locate ffmpeg / ffprobe ──────────────────────────────────────────────────
def _find_bin(name: str) -> str:
    import shutil
    p = shutil.which(name)
    if p:
        return p
    fallback = Path(r"C:\ffmpeg\bin") / (name + ".exe")
    if fallback.exists():
        return str(fallback)
    raise FileNotFoundError(f"{name} not found in PATH or C:\\ffmpeg\\bin")

FFMPEG  = _find_bin("ffmpeg")
FFPROBE = _find_bin("ffprobe")

def select_asset(paths, setting):
    """Require an explicit choice when multiple project inputs fit the same role."""
    paths = sorted(paths)
    choice = os.environ.get(setting)
    if choice:
        selected = (ROOT / choice).resolve()
        if selected in paths:
            return selected
        raise ValueError(f"{setting} does not match an eligible project file: {choice}")
    if len(paths) > 1:
        options = ", ".join(str(p.relative_to(ROOT)) for p in paths)
        raise ValueError(f"Choose a file with {setting}. Candidates: {options}")
    return paths[0] if paths else None

def reference_path():
    paths = (p for p in (ROOT / "referensi").rglob("*") if p.is_file() and p.suffix.lower() in VIDEO_EXT)
    return select_asset(paths, "ORBIT_REFERENCE")

def output_size():
    path = reference_path()
    if path:
        data = subprocess.check_output([FFPROBE, "-v", "error", "-select_streams", "v:0",
                                        "-show_entries", "stream=width,height:stream_side_data=rotation",
                                        "-of", "json", str(path)])
        stream = json.loads(data)["streams"][0]
        width, height = stream["width"], stream["height"]
        if any(int(side.get("rotation", 0)) % 180 for side in stream.get("side_data_list", [])):
            width, height = height, width
        if width > height:
            return 1920, 1080
    return 1080, 1920

W, H = output_size()
RENDER_SCALE = 2
SW, SH = W * RENDER_SCALE, H * RENDER_SCALE

# ── Audio source discovery (standalone audio first, otherwise a video's audio stream) ──
def _audio_streams(path: Path) -> list[dict]:
    r = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "a", "-show_entries",
                        "stream=index,codec_name,sample_rate,channels,duration", "-of", "json", str(path)],
                       capture_output=True)
    try:
        return json.loads(r.stdout or b"{}").get("streams", [])
    except ValueError:
        return []

def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()

def _extract_audio(src: Path) -> Path:
    """Extract the first audio stream to internal/audio_source.wav (48 kHz PCM, original channels)."""
    out, meta = INTERN / "audio_source.wav", INTERN / "audio_source.json"
    digest = _sha256(src)
    if out.exists() and meta.exists():
        try:
            info = json.loads(meta.read_text(encoding="utf-8"))
        except ValueError:
            info = {}
        if (info.get("source_sha256") == digest and info.get("stream") == 0
                and info.get("pcm_sha256") == _sha256(out)):
            return out
    streams = _audio_streams(src)
    if len(streams) > 1:
        print(f"[audio] {src.name} has {len(streams)} audio streams; using the first.", file=sys.stderr)
    tag = uuid4().hex
    tmp = INTERN / f".{tag}.wav"
    stamp = INTERN / f".{tag}.json"
    try:
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", str(src), "-map", "0:a:0", "-vn",
                        "-ar", "48000", "-c:a", "pcm_s16le", str(tmp)], check=True)
        stamp.write_text(json.dumps(dict(source=str(src.relative_to(ROOT)), source_sha256=digest,
                                         pcm_sha256=_sha256(tmp), stream=0, source_audio=streams[0]),
                                    indent=2), encoding="utf-8")
        tmp.replace(out)
        stamp.replace(meta)
    finally:
        tmp.unlink(missing_ok=True)
        stamp.unlink(missing_ok=True)
    print(f"[audio] extracted {src.name} -> {out.name}", file=sys.stderr)
    return out

@lru_cache(maxsize=1)
def audio_path() -> Path:
    candidates = [p for p in _scan(AUDIO_EXT | VIDEO_EXT) if _audio_streams(p)]
    path = select_asset(candidates, "ORBIT_AUDIO")
    if path is None:
        raise FileNotFoundError("No audio file and no video with an audio stream found outside referensi/.")
    return _extract_audio(path) if path.suffix.lower() in VIDEO_EXT else path

@lru_cache(maxsize=1)
def audio_duration() -> float:
    r = subprocess.run(
        [FFMPEG, "-v", "error", "-i", str(audio_path()), "-map", "0:a:0", "-ac", "1",
         "-ar", "48000", "-f", "s16le", "-"], capture_output=True, check=True,
    )
    return len(r.stdout) / 96000

def total_frames() -> int:
    return math.ceil(audio_duration() * FPS)

# ── tampilan.json ────────────────────────────────────────────────────────────
def load_tampilan() -> dict:
    with open(INTERN / "tampilan.json", encoding="utf-8-sig") as f:
        return json.load(f)

# ── Path helpers ─────────────────────────────────────────────────────────────
def timing_path()    -> Path: return INTERN / "timing.json"
def plan_path()      -> Path: return INTERN / "plan.json"
def camera_path()    -> Path: return INTERN / "camera.npy"
def out_final()      -> Path: return OUT / f"{NAME}-final.mp4"
def out_preview(tag) -> Path: return OUT / f"{NAME}-preview-{tag}.mp4"

# ── Lyric source discovery & parsing ─────────────────────────────────────────
_BAD_PARENTS = (ast.Call, ast.Compare, ast.Subscript, ast.JoinedStr, ast.FormattedValue,
                ast.Import, ast.ImportFrom, ast.Attribute, ast.Expr)
_STR_RE = re.compile(r"""(?P<prefix>[rubRUB]*)(?P<quote>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')""")
_BUILTIN_CALLS = {"float", "int", "str", "bytes", "open", "getattr", "setattr", "hasattr", "type"}

def _scan_string_lyrics(lines: list[str]) -> list[dict]:
    """Fallback single-line lyric extractor for experimental/syntax-error Python sources."""
    result = []
    for row, raw in enumerate(lines):
        code = raw.split("#", 1)[0]
        for m in _STR_RE.finditer(code):
            q = m.group("quote")
            val = q[1:-1]
            if not any(c.isalnum() for c in val):
                continue
            before = code[:m.start()].rstrip()
            after = code[m.end():].lstrip()
            if after.startswith(":"):
                continue
            if before.endswith("[") and after.startswith("]"):
                continue
            if before.endswith(("==", "!=")) or after.startswith(("==", "!=")):
                continue
            call_m = re.search(r"([A-Za-z_]\w*)\s*\($", before)
            if call_m and call_m.group(1) in _BUILTIN_CALLS:
                continue
            result.append(dict(
                phrase_idx=len(result),
                text=val,
                source_line=row,
                char_start=m.start("quote"),
                char_end=m.end("quote") - 1,
                raw_line=raw,
            ))
    return result

def _lyric_literals(tree) -> list:
    """Yield-strings (legacy) when present, else string values stored in data structures."""
    yields = [n.value for n in ast.walk(tree) if isinstance(n, ast.Yield)
              and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)]
    if yields:
        return sorted(yields, key=lambda n: (n.lineno, n.col_offset))
    parents = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    found = []
    for n in ast.walk(tree):
        if not (isinstance(n, ast.Constant) and isinstance(n.value, str)) or not any(c.isalnum() for c in n.value):
            continue
        child, ok = n, True
        while child in parents:
            p = parents[child]
            if isinstance(p, _BAD_PARENTS) or (isinstance(p, ast.Dict) and any(child is k for k in p.keys)):
                ok = False
                break
            if isinstance(p, ast.stmt):
                break
            child = p
        if ok:
            found.append(n)
    return sorted(found, key=lambda n: (n.lineno, n.col_offset))

@lru_cache(maxsize=1)
def lyric_source() -> Path:
    candidates = []
    for p in _scan({".py"}):
        try:
            text = p.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            continue
        try:
            tree = ast.parse(text)
            if _lyric_literals(tree):
                candidates.append(p)
                continue
        except SyntaxError:
            pass
        if _scan_string_lyrics(text.splitlines()):
            candidates.append(p)
    if not candidates:
        raise FileNotFoundError("No Python file with lyric string literals found.")
    return select_asset(candidates, "ORBIT_SOURCE")

def source_lines() -> list[str]:
    return lyric_source().read_text(encoding="utf-8-sig").splitlines()

def parse_yields() -> list[dict]:
    """Map each lyric literal separately, in editor/source order (name kept for compatibility)."""
    lines = source_lines()
    try:
        tree = ast.parse("\n".join(lines))
    except SyntaxError:
        result = _scan_string_lyrics(lines)
        if not result:
            raise ValueError("No lyric literals found in the lyric source")
        return result
    result = []
    for literal in _lyric_literals(tree):
        row = literal.lineno - 1
        raw = lines[row]
        left = len(raw.encode()[:literal.col_offset].decode())
        right = len(raw.encode()[:literal.end_col_offset].decode())
        match = re.match(r"""[rubRUB]*(['"])""", raw[left:right])
        if not match or literal.lineno != literal.end_lineno:
            raise ValueError(f"Expected a single-line lyric on line {row + 1}")
        result.append(dict(phrase_idx=len(result), text=literal.value, source_line=row,
                           char_start=left+match.end()-1, char_end=right-1, raw_line=raw))
    if not result:
        result = _scan_string_lyrics(lines)
    if not result:
        raise ValueError("No lyric literals found in the lyric source")
    return result
