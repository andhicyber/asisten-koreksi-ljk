# Asisten Koreksi LJK

Aplikasi gratis untuk guru SD: membuat lembar jawab, membaca hasil scan, menilai pilihan ganda (PG),
isian, dan uraian, lalu membuat rekap nilai Excel. Semua dikerjakan di komputer sendiri, tanpa internet.

Dibuat oleh **Andhi, Nurul, dan Fitri**. Lisensi GNU GPL versi 3 dengan syarat tambahan pasal 7(b):
nama pembuat asli wajib dipertahankan (lihat `LICENSE` dan `AUTHORS`).

## Memasang

| Komputer | Berkas | Cara |
|---|---|---|
| Windows 10/11 64-bit | `AsistenKoreksiLJK-1.0.0-Windows-Setup.exe` | Klik dua kali, ikuti petunjuk. Bila muncul "Windows protected your PC", klik *More info* lalu *Run anyway*. |
| Ubuntu 22.04+, Linux Mint 21+, Debian 12+, Zorin | `asisten-koreksi-ljk_1.0.0_amd64.deb` | Klik dua kali, pilih *Install*. Atau: `sudo apt install ./asisten-koreksi-ljk_1.0.0_amd64.deb` |
| Linux lain | `AsistenKoreksiLJK-1.0.0-x86_64.AppImage` | Klik kanan, Properties, centang *Allow executing*, lalu klik dua kali. |

Kebutuhan minimum: RAM 4 GB, layar 1280×720, scanner. Tidak butuh kartu grafis khusus.

## Langkah pemakaian

1. **Identitas**: isi nama sekolah, asesmen, tahun pelajaran, semester, guru, NIP, dan kelas.
   Aplikasi membuat folder `Dokumen/Asisten Koreksi LJK` otomatis.
2. **Siswa**: ketik daftar siswa atau impor dari Excel (kolom No. Absen dan Nama).
3. **Buat lembar jawab**: buat mata pelajaran, atur jumlah soal PG (maks 50), isian (maks 20),
   uraian (maks 10), dan pilihan A–C atau A–D. Cetak PDF-nya.
   Bila susunan diubah, aplikasi membuat versi baru dengan QR berbeda; lembar versi lama tetap terbaca.
4. **Kunci jawaban**: isi kunci PG, isian, dan uraian. Bobot dihitung otomatis (total 100) dan bisa diubah.
5. Siswa mengerjakan: **beri tanda silang (X)** pada kotak pilihan. Untuk isian dan uraian,
   guru mencoret nomor bila salah (nilai 0) dan mengisi kotak 1 atau 2 di bawah nomor uraian.
6. Scan semua lembar (hitam putih atau abu-abu, 200–300 dpi, PDF atau JPG). Urutan bebas.
7. **Nilai lembar baru**: pilih berkas atau folder hasil scan, lalu klik *Mulai menilai*.
8. **Butuh Validasi**: periksa jawaban yang ragu, lembar kembar, lembar tanpa koreksi guru,
   dan No. Absen yang tidak terbaca. Aplikasi tidak pernah menebak bila tidak yakin.
9. **Rekap & Excel**: lihat nilai dan buka berkas Excel di folder `5_rekap`.

## Mode penilaian

- **PG saja**: hanya PG yang dinilai.
- **PG + koreksi guru**: PG dibaca aplikasi, isian dan uraian dibaca dari tanda koreksi guru.
- **Semua (PG + AI)**: tulisan isian dan uraian dibaca AI pilihan guru (Gemini, OpenAI, Groq, Ollama,
  atau LM Studio) di menu Pengaturan AI. Hasil AI selalu usulan yang ditinjau guru.
  Penyedia online mengirim potongan gambar jawaban (tanpa nama) ke internet; penyedia lokal tidak.

## Untuk pengembang

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e . pytest pyinstaller
QT_QPA_PLATFORM=offscreen pytest -q          # uji otomatis dengan lembar sintetis
python -m asisten_ljk                          # jalankan aplikasi

pyinstaller --noconfirm packaging/asisten-koreksi-ljk.spec   # bundel di dist/AsistenKoreksiLJK
packaging/linux/buat_paket.sh                                # .deb, .tar.gz, AppImage (Linux)
iscc packaging/windows/asisten-koreksi-ljk.iss               # installer Windows (Inno Setup 6)
```

GitHub Actions (`.github/workflows/build.yml`) menjalankan uji pada setiap push, dan membuat installer
Windows + Linux lalu menerbitkannya di halaman Releases setiap kali tag `v*` (misalnya `v1.0.0`) dibuat.

Struktur kode ada di `src/asisten_ljk/`: `lembar.py` (membuat PDF lembar jawab), `baca.py` (membaca scan),
`proses.py` (impor dan scan dobel), `nilai.py` (penilaian), `excel.py` (rekap), `ai.py` (AI opsional),
`ui/` (tampilan). Data tiap mata pelajaran disimpan di `data_ujian.db` (SQLite) di folder kelasnya.

Font yang dibawa aplikasi (folder `src/asisten_ljk/aset/`): Inter dan Space Grotesk untuk tampilan, DejaVu Sans
untuk PDF lembar jawab. Ketiganya berlisensi bebas (SIL Open Font License / lisensi DejaVu); teks lisensinya ada
di berkas `LISENSI-FONT-*.txt` di folder yang sama.
