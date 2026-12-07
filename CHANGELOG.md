# Catatan perubahan

## 1.0.0 (2026-12-05)
- Rilis pertama Asisten Koreksi LJK oleh Andhi, Nurul, dan Fitri.
- Buat lembar jawab PDF (PG maks 50, isian maks 20, uraian maks 10; A–C atau A–D), versi lembar dengan QR berbeda.
- Baca hasil scan: 6 penanda sudut, 2 QR, tahan miring, geser, terpotong, terbalik, 200–600 dpi.
- Penilaian 3 mode: PG saja, PG + koreksi guru, Semua (PG + AI opsional).
- Butuh Validasi: periksa jawaban, pilih lembar kembar, validasi tanpa koreksi, perbaiki No. Absen.
- Rekap Excel dengan rumus, analisis soal, dan potongan gambar jawaban yang perlu dicek.
- Installer Windows (Inno Setup) dan Linux (.deb, AppImage).
- Tampilan mengikuti mockup 100%: font Inter dan Space Grotesk ikut dibawa aplikasi, logo, menu samping dengan lencana,
  alur 3 tahap Nilai lembar baru, form inline Absen salah & konfirmasi hapus, tab Rekap (Detail jawaban, Analisis soal,
  Perlu dicek), dan Pratinjau installer interaktif 2 langkah di menu Tentang.
- Undo persisten lintas sesi (tabel `riwayat_aksi` di SQLite) pada seluruh 4 layar Butuh Validasi.
- Cek versi baru otomatis lewat GitHub Releases API (`andhicyber/asisten-koreksi-ljk`), tanpa telemetri.
- Pembaruan modul AI: Google Gemini via Interactions API (`v1beta/interactions`, `store: false`), pilihan dropdown model
  (`gemini-4-hydrogen`, `gemini-3.5-flash-lite`, dll.), normalisasi alamat server lokal (Ollama/LM Studio),
  retry otomatis HTTP 429/502/503/504, dan parsing JSON uraian yang lebih tangguh.
- Perbaikan tema terang eksplisit untuk Windows Dark Mode agar dropdown dan kotak pesan tetap terbaca jelas.
- Menu **Siswa**: tombol **Unduh format Excel** untuk mengekspor templat `.xlsx` siap isi yang kompatibel dengan impor.
- Menu dropdown **LJK** di sidebar: memuat **Upload soal**, **Buat lembar jawab**, **Kunci jawaban**, dan **Nilai lembar baru**.
- Halaman **Upload soal**: unggah naskah soal (PDF, Word `.docx`, `.txt`, atau gambar/scan) untuk membuat lembar jawab
  PDF & susunan soal serta usulan kunci jawaban secara otomatis (tetap dapat diubah di Buat lembar jawab dan Kunci jawaban).
  Kini mendukung **OCR offline bawaan Windows** (tanpa AI) untuk membaca naskah soal hasil scan/CamScanner.
- Kompatibilitas LJK 4-sudut (format lama): mendukung tata letak dinamis hingga **30 PG** (termasuk 20 PG Bahasa Indonesia),
  deteksi coretan pensil isian serta coret/angka `1`/`2` pensil pada uraian, pembaca QR lebih tahan bintik scan B&W, dan
  pembacaan bulatan yang memperhitungkan latar scan hitam-putih (B&W).
- Uji otomatis lengkap (41 pengujian: alur OMR, ketahanan cacat ekstrem & benchmark 40 lembar, AI, Upload soal + OCR offline,
  LJK 4-sudut 15/20 PG & koreksi pensil, format Excel siswa, mode portabel, serta seluruh 14 layar GUI).
