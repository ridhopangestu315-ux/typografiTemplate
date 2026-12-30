# AGENTS.md — Panduan Template Video Lirik Bergaya Kode Python

> Template ini menghasilkan video lirik 60 fps dalam gaya editor kode VS Code gelap.
> Lirik tampil di dalam kode Python dan diketik mengikuti vokal. Referensi vertikal menghasilkan 1080×1920, referensi horizontal menghasilkan 1920×1080. Tanpa referensi, hasilnya vertikal.

---

## Cara Mengulang Alur Ini

### 1. Siapkan bahan di folder proyek

| File | Keterangan |
|---|---|
| File `.py` berisi lirik | Dicari otomatis (folder utama atau `video/`, tanpa nama tetap). Lirik boleh berupa `yield "..."` (kompatibel lama) atau string nilai di variabel/list/dict/tuple. Key dictionary, perbandingan, argumen fungsi, dan import tidak dianggap lirik. Satu lirik per baris. |
| Audio lagu | Salah satu: file audio (`.mp3 .wav .flac .m4a .aac .ogg .opus .wma .mpeg`) atau video bersuara di luar `referensi/`. Jika hanya ada video, audionya diekstrak otomatis ke `internal/audio_source.wav` (48 kHz PCM, channel asli, di-cache dengan SHA-256). |
| `referensi/` | Video referensi gaya visual saja. Tidak pernah dipakai sebagai sumber audio/lirik. |
| `internal/anchor_hints.json` | Opsional. Jendela waktu per frasa untuk re-align lokal jika forced alignment melenceng. Hanya berlaku jika `audio_sha256` cocok dengan audio aktif. |

### 2. Ketik perintah ini untuk merender

```
render video ini
```

Agen akan:
1. Menemukan file lirik `.py` dan audio sumber secara otomatis (ekstraksi dari video bila perlu)
2. Menentukan sumber audio tunggal untuk seluruh timeline
3. Menyelaraskan kata pilihan penulis dengan faster-whisper dan kenaikan energi spektral lokal → `internal/timing.json`
4. Membangun jadwal ketikan → kursor sinkron dengan vokal
5. Menghitung lintasan kamera (posisi, zoom, yaw, pitch, roll dan fokus)
6. Merender 1080×1920 @ 60fps → `out/<nama-folder>-final.mp4`
7. Memverifikasi jumlah frame, durasi audio, dan pergerakan gambar

---

## Struktur Folder

```
<nama-proyek>/
├── lirik_cerita.py          # ← ganti isi untuk lagu baru
├── WhatsApp Audio ....mpeg  # ← ganti untuk lagu baru
├── AGENTS.md                # panduan ini
├── internal/                # script pipeline (jangan diedit manual)
│   ├── common.py            # ROOT, NAME, path helper
│   ├── timing.py            # analisis whisper + onset refinement
│   ├── plane.py             # canvas editor: gutter, syntax, emboss
│   ├── schedule.py          # jadwal ketikan per karakter
│   ├── camera.py            # lintasan kamera halus dan proyeksi silinder
│   ├── render.py            # frame-by-frame renderer → ffmpeg
│   ├── run.py               # CLI: plan | still | preview | render | verify
│   ├── timing.json          # cache whisper (otomatis dipakai ulang)
│   ├── camera.npy           # cache lintasan kamera
│   └── plan.json            # ringkasan timing
├── out/                     # hasil render
│   ├── <nama>-final.mp4     # video final
│   └── <nama>-preview-*.mp4 # preview segmen
└── referensi/               # video referensi gaya (opsional)
```

---

## Perintah Manual (dari folder proyek)

```powershell
# Lihat rencana tanpa render
.\.venv\Scripts\python.exe internal\run.py plan

# Render frame still pada detik tertentu
.\.venv\Scripts\python.exe internal\run.py still 3.8 6.0 10.0

# Preview segmen bersuara (misal detik 3–10)
.\.venv\Scripts\python.exe internal\run.py preview 3 10

# Render penuh (otomatis verifikasi setelah selesai)
.\.venv\Scripts\python.exe internal\run.py render

# Paksa ulang analisis vokal (jika audio atau lirik berubah)
.\.venv\Scripts\python.exe internal\run.py timing --force
.\.venv\Scripts\python.exe internal\run.py render
```

---

## Format Output

| Parameter | Nilai |
|---|---|
| Resolusi | 1080 × 1920 (portrait/vertikal) |
| Frame rate | 60 fps |
| Codec video | H.264, CRF 16, profile high |
| Piksel format | yuv420p, BT.709 |
| Codec audio | AAC 192k, 48 kHz stereo |
| Faststart | Ya (streaming-ready) |

---

## Menyalin Template untuk Lagu Baru

1. Salin seluruh folder ini dengan nama baru (misal `liriklagu3`)
2. Ganti `lirik_cerita.py` dengan lirik baru
   - Gunakan satu literal per frasa sesuai urutan nyanyian. Pilih bentuk `yield` atau kumpulan nilai di variabel, list, tuple, atau dict. Jika sumber memuat lirik `yield`, parser memprioritaskan bentuk itu.
   - Untuk menyanyikan teks yang dipakai fungsi, simpan string di variabel lalu panggil fungsi dengan variabel itu. Source dibaca sebagai AST dan teks editor tanpa menjalankan ekspresi dekoratif.
3. Ganti file audio dengan lagu baru
4. Cache timing memakai SHA-256 isi musik dan sumber. Analisis diulang otomatis ketika salah satu berubah. Perubahan warna atau handle mempertahankan timing.
5. Ketik `render video ini` — agen mendeteksi nama folder dan bahan baru secara otomatis. Jika ada beberapa pilihan untuk peran yang sama, tentukan pilihan sebelum render. CLI menerima path relatif proyek lewat variabel lingkungan PowerShell `$env:ORBIT_AUDIO`, `$env:ORBIT_REFERENCE` dan `$env:ORBIT_SOURCE`. Folder `referensi/` khusus untuk tampilan.

> **Catatan:** Angka timing seperti `3.78s`, `5.97s`, `9 frasa` hanya berlaku untuk proyek ini.
> Untuk lagu lain, timing dihitung ulang dari audio baru.

---

## Dependensi

```
numpy pillow opencv-python-headless scipy faster-whisper
```

Tersedia di `.venv/`. Jika `.venv` rusak saat disalin:
```powershell
python -m venv .venv
.\.venv\Scripts\pip install numpy pillow opencv-python-headless scipy faster-whisper
```

FFmpeg dan ffprobe harus tersedia di PATH atau di folder `C:\ffmpeg\bin\`.

## Pemeriksaan sebelum render penuh

Saat menerima perintah **render video ini**, jalankan plan, buat still pembuka, makro, pengulangan dan penutup, lalu buat preview bersuara. Untuk musik saat ini gunakan detik 3–10. Bandingkan dengan video di referensi/. Periksa huruf awal pada frame ceil(onset × 60), pergeseran kamera ketika baris berganti, keterbacaan dua kondisi sewaktu frasa diulang, serta ketajaman huruf dan pantulannya pada monitor cekung. Setelah pemeriksaan preview, lanjutkan otomatis ke render dan verifikasi.

Simpan satu literal lirik per baris yield, dalam urutan nyanyian. Nama fungsi, tab, breadcrumb, kolom kata, pengulangan dan adegan penutup mengikuti sumber aktif. Lihat penanda uncertain dan selisih antarmodel dalam internal/timing.json. Jadwal karakter dan kamera dibangun dari bahan terbaru. Ubah kelengkungan, blur, glow, warna, refleksi, handle, branch, badge dan pesan terminal di internal/tampilan.json.

Durasi mengikuti PCM terdekode. Still, preview dan final memakai timeline absolut yang sama. MP4 ditulis sementara dan diperiksa dengan mendekode aliran sebelum mengganti hasil. Laporkan ukuran, durasi, jumlah frame, onset yang masih berupa estimasi dan hasil pemeriksaan visual.
