# ORBIT — AUTOMATIC VIDEO-TO-PYTHON LYRIC GENERATOR

## TUJUAN UTAMA

Buat program Python yang berisi lirik lagu berdasarkan video sumber yang tersedia di folder `video/`.

**Lokasi video sumber:**
`./video/`

Agent wajib mencari video secara otomatis dari folder tersebut. Jangan meminta pengguna mengunggah ulang video jika file sudah tersedia.

## 1. DETEKSI VIDEO OTOMATIS

1. Periksa folder `video/` dari direktori kerja proyek.
2. Identifikasi seluruh file video yang tersedia.
3. Kenali format umum seperti `.mp4`, `.mkv`, `.mov`, `.avi`, dan `.webm`.
4. Jika hanya ada satu video, gunakan video tersebut secara otomatis.
5. Jika terdapat beberapa video, tampilkan daftar nama file dan minta pengguna memilih video sumber.
6. Jika folder `video/` tidak ditemukan atau tidak memiliki video, jelaskan masalahnya. Jangan mencari video secara acak di folder lain.
7. Jangan mengubah, memindahkan, atau menghapus video sumber.

## 2. EKSTRAKSI DAN ANALISIS VIDEO

Setelah video ditemukan:

- Gunakan FFprobe untuk memeriksa durasi, resolusi, frame rate, codec, dan informasi audio.
- Ekstrak audio dari video menggunakan FFmpeg.
- Analisis audio untuk memperoleh lirik melalui sistem speech-to-text atau model transkripsi yang tersedia.
- Analisis frame video menggunakan OCR untuk mendeteksi teks lirik yang tampil di layar.
- Periksa subtitle atau closed captions jika tersedia.
- Gunakan timestamp untuk menjaga urutan lirik.

Jika kemampuan transkripsi audio tidak tersedia, jangan mengaku sudah mendengarkan atau memverifikasi audio. Gunakan sumber teks yang benar-benar dapat diakses dan jelaskan keterbatasannya.

## 3. VERIFIKASI LIRIK

Gabungkan hasil transkripsi audio, OCR, dan subtitle jika tersedia.

Pastikan:

- Semua baris lirik tercatat.
- Urutan lirik sesuai lagu.
- Pengulangan lirik tetap dipertahankan.
- Tidak ada baris yang hilang.
- Tidak ada lirik tambahan yang dibuat sendiri.
- Tidak terjadi pengulangan palsu akibat frame video yang menampilkan teks sama berkali-kali.
- Ejaan, tanda baca, dan bahasa asli dipertahankan sejauh dapat diverifikasi.

Jangan menerjemahkan, memparafrasekan, atau mengubah lirik.

Jika ada bagian yang tidak dapat dipastikan, tandai sebagai belum terverifikasi. Jangan menebak.

## 4. PEMBUATAN SOURCE CODE PYTHON

Buat file Python berdasarkan lirik yang berhasil diverifikasi.

**Lokasi output wajib:**

`./video/lirik_lagu.py`

Source code harus mengikuti makna lagu, bukan menggunakan komposisi acak.

Sebelum menulis kode, pahami:

- Tema utama lagu.
- Makna dan pesan lirik.
- Emosi yang dibangun.
- Metafora dan gambaran yang digunakan.
- Alur cerita dari awal sampai akhir.
- Hubungan antarbagian lirik.

Gunakan hasil analisis tersebut untuk menentukan struktur program.

Contoh:
- Lagu tentang perjalanan dapat menggunakan struktur perjalanan, rute, dan tahapan.
- Lagu tentang cinta dapat menggunakan relasi, koneksi, dan emosi.
- Lagu tentang kehilangan dapat menggunakan memori, perubahan, dan keadaan.
- Lagu tentang kebebasan dapat menggunakan gerakan, ruang, dan eksplorasi.

Contoh tersebut hanya ilustrasi. Jangan menerapkan template yang sama pada semua lagu.

## 5. ATURAN KOMPOSISI KODE

Gunakan elemen Python secara alami sesuai kebutuhan makna lagu:

- List `[]`
- Tuple `()`
- Dictionary `{}`
- Set
- Function
- Class
- Lambda
- Decorator
- Operator
- Nested structure
- Variabel dan konstanta

Ketentuan:

1. Nama variabel, fungsi, dan class yang dibuat sendiri menggunakan bahasa Indonesia.
2. Keyword bawaan Python tetap menggunakan bahasa Inggris.
3. Struktur kode harus memiliki hubungan semantik dengan lagu.
4. Hindari kode acak, simbol yang tidak bermakna, dan identifier yang tidak relevan.
5. Jangan menggunakan satu pola komposisi untuk semua lagu.
6. Jangan membuat satu fungsi untuk setiap baris lirik tanpa alasan struktural.
7. Jangan menampilkan lirik menggunakan `print()`.
8. Jangan mengubah teks lirik demi menyesuaikan struktur kode.
9. Pastikan seluruh lirik tetap tersimpan lengkap dan berurutan di dalam source code.

**Prinsip utama:**

The song determines the code.  
The lyrics determine the structure.  
The emotion determines the visual language.

## 6. VALIDASI HASIL

Sebelum menyelesaikan pekerjaan:

- Pastikan file `./video/lirik_lagu.py` berhasil dibuat.
- Pastikan source code dapat dibaca sebagai file Python.
- Periksa sintaks Python.
- Pastikan semua baris lirik tersedia dan berurutan.
- Bandingkan jumlah baris lirik hasil akhir dengan hasil ekstraksi yang telah diverifikasi.
- Pastikan tidak ada lirik yang terpotong atau tertimpa.
- Pastikan tidak ada data lirik yang dibuat-buat.

Jika ada kesalahan, perbaiki sebelum menyerahkan hasil.

## 7. LAPORAN AKHIR

Setelah selesai, berikan laporan singkat berisi:

1. Nama video yang diproses.
2. Lokasi video sumber.
3. Metode ekstraksi lirik yang berhasil digunakan.
4. Status verifikasi lirik.
5. Jumlah baris lirik yang berhasil diperoleh.
6. Lokasi file Python yang dihasilkan.
7. Status validasi sintaks dan kelengkapan.

## 8. KETENTUAN WAJIB

- Jangan meminta pengguna mengunggah ulang video yang sudah tersedia di `./video/`.
- Jangan membuat lirik sendiri.
- Jangan menggunakan lirik acak.
- Jangan mengubah urutan lirik.
- Jangan menghilangkan pengulangan asli.
- Jangan mengklaim verifikasi audio jika audio belum benar-benar dianalisis.
- Jangan mengubah video sumber.
- Jangan menyimpan output di luar folder `video/`.
- Jangan berhenti setelah menemukan video. Lanjutkan seluruh proses sampai file Python selesai dibuat atau jelaskan hambatan teknis yang ditemukan.

**OUTPUT FINAL:**

`./video/lirik_lagu.py`

Prioritas tertinggi adalah ketepatan lirik, kelengkapan data, dan kesesuaian struktur kode dengan makna lagu.