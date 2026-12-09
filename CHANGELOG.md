# Catatan perubahan

## 1.0.8 (belum dirilis)
- Tambah pilihan **"Semua mapel"** di menu **Rekap & Excel**: menampilkan tabel nilai total seluruh mata pelajaran
  per siswa lengkap dengan Rata-rata dan Jumlah, serta ekspor ke file Excel (`Rekap_SemuaMapel_*.xlsx`) memakai rumus.
- Perbaiki aplikasi tertutup sendiri (access violation di Qt) di layar Butuh Validasi, mis. sesudah *Pindahkan*
  atau *Lanjut ke kasus berikutnya* pada *Pilih lembar kembar*: tampilan kini dibangun ulang sesudah klik selesai
  diproses, dan widget lama dibuang lewat `buang_widget` yang menahan rujukannya sampai Qt menghapusnya.
- Perbaiki analisis soal tanpa AI: soal bernomor 1 atau 11 yang kalimatnya diawali kata judul bagian
  (mis. *"11. Isilah titik-titik ..."*, *"1. Lengkapilah kalimat ..."*) kini ikut terhitung, tidak lagi dianggap
  judul bagian. Judul *"II."* yang terbaca OCR sebagai *"11."* tetap dikenali sebagai judul.
- Perbaiki deteksi scan dobel pada lembar LJK 4-sudut lama (tanpa templat PDF): bagian cetakan yang sama di semua
  lembar halaman tersebut (median piksel) kini dikurangi terlebih dahulu sebelum menghitung korelasi, sehingga lembar
  dua siswa berbeda di halaman yang minim tulisan tidak lagi keliru disingkirkan sebagai scan dobel.
- No. Absen yang terbaca jelas tetapi tidak ada di daftar siswa kelas (mis. 13 dihitamkan terbalik jadi 31) kini
  masuk ke *Perbaiki No. Absen*, tidak lagi diam-diam dinilai sebagai siswa yang tidak ada.
- Tambah `crash.log` di folder konfigurasi: bila aplikasi tertutup sendiri, jejak Python saat crash tersimpan
  untuk dianalisis.
- Perbaiki pencocokan mapel LJK format lama (4-sudut): kenali singkatan mapel pada QR (seperti `SBdP` -> Seni Budaya,
  `PPKn`, `PJOK`, `MTK`, `BINDO`, dll.) dan hapus tebakan buta berdasarkan susunan soal; bila tidak cocok, gunakan
  mapel aktif sebagai cadangan atau catat sebagai tidak dikenali.
- Lewati halaman LJK tanpa soal (mis. halaman 2 kosong pada mapel tanpa uraian) saat impor dan jangan anggap wajib di
  rekap nilai.

## 1.0.7 (2026-12-09)
- Tambah **Upload soal banyak mapel sekaligus**: tombol *+ Pilih folder banyak mapel...* memindai folder induk
  (1 subfolder = 1 mapel, mis. `4. B Indo`, `7. Matematika`), otomatis memakai subfolder `Soal`/`Scan Soal` dan
  melewati folder jawaban/LJK, menganalisis semua mapel berurutan, lalu menampilkan ringkasan susunan & kunci per mapel
  (nama mapel bisa diubah) sebelum 1 klik **Buat Semua Lembar Jawab & Simpan Kunci**. Nama mapel sinonim yang kembar
  ditolak agar lembar jawab tidak saling menimpa.
- Tambah sinonim mapel `B Sund` → Bahasa Sunda.
- Perbaiki rumus skor PG di Excel (*Detail jawaban* & *Analisis soal*): jawaban ragu (mis. silang ganda) yang
  diputuskan guru **salah** kini tidak lagi ikut terhitung benar, sehingga nilai di Excel sama dengan nilai di aplikasi.

## 1.0.6 (2026-12-09)
- Tambah fitur **Zoom area isi (`80%–160%`)** secara *real-time* menggunakan `Ctrl + scroll tetikus` (serta pintasan
  `Ctrl + +`, `Ctrl + -`, dan `Ctrl + 0` untuk reset ke `100%`) tanpa memengaruhi ukuran menu samping (*sidebar*),
  lengkap dengan indikator singkat di pojok kanan bawah dan penyimpanan otomatis.
- Tambah tombol **tutup/buka sidebar** (di pojok kanan atas sidebar saat terbuka, berpindah rapi ke pojok kiri atas
  saat tertutup, serta pintasan `Ctrl + B`) dan statusnya tersimpan otomatis.
- Perbaikan alur berkas scan tanpa duplikasi: berkas yang diproses dari `2_scan_masuk` kini berpindah ke `3_terbaca`
  atau `4_cek_gagal_scan/tidak_terbaca` (termasuk PDF multi-halaman yang dihapus dari `2_scan_masuk` setelah seluruh
  halamannya selesai diproses), dan berkas dari folder sumber luar tetap utuh tanpa disalin dobel ke `2_scan_masuk`.

## 1.0.5 (2026-12-09)
- Perbaikan pelurusan LJK format 4-sudut saat tepi bawah kertas terpotong miring: mendeteksi kotak sudut atas/bawah
  yang terpotong sebagian dan merekonstruksi pusat aslinya, serta memakai transformasi kesebangunan (skala seragam)
  bila hanya tersisa 2 sudut agar baris bulatan PG tidak bergeser.

## 1.0.4 (2026-12-09)
- Pencegahan duplikat sinonim mata pelajaran: **Upload soal** dan **Buat lembar jawab** kini mengenali sinonim umum
  (seperti `B. Indonesia` / `Bahasa Indonesia`, `PPKn` / `Pancasila`, `B. Sunda` / `Bahasa Sunda`, `MTK` / `Matematika`,
  `PAI` / `Pend. Agama`, `SBdP` / `Seni Budaya`, `PJOK` / `Penjas`) sehingga tidak lagi membuat folder mapel kembar.
- Fitur **Reset penilaian mapel** di menu **Nilai lembar baru**: guru kini dapat membatalkan seluruh hasil penilaian
  awal satu mapel (menghapus scan, keputusan, validasi, dan rekap Excel lama dengan cadangan otomatis) tanpa menghapus
  Lembar jawab PDF dan Kunci jawaban agar dapat dinilai ulang dari awal.

## 1.0.3 (2026-12-09)
- Perbaikan menu **Periksa jawaban**: kunci jawaban Isian dan rubrik/pedoman Uraian kini selalu tampil pada mode
  **PG + koreksi guru** (sebelumnya tampil `(kunci kosong)` meski kunci sudah disimpan), serta karakter `<`/`>`
  pada kunci Matematika ditampilkan aman sebagai teks polos.

## 1.0.2 (2026-12-09)
- Perbaikan pemasangan patch (`[WinError 2] The system cannot find the file specified`): kini mencari jalur absolut
  `powershell.exe` / `pwsh.exe` tanpa bergantung pada variabel `PATH`, otomatis jatuh ke cadangan skrip `cmd.exe`
  bila PowerShell tidak tersedia atau diblokir, menggunakan UTF-8 BOM + `-LiteralPath` + retry salin untuk mengatasi
  kunci berkas sementara dari antivirus, serta perbaikan yang sama pada OCR offline Windows.
- Perbaikan pencocokan lembar jawab lintas komputer: lembar yang dicetak dari komputer lain (kode QR berbeda) kini
  tetap terbaca penuh termasuk halaman 2 yang padat tulisan tangan serta saat ada beberapa mapel bersusunan identik,
  dan tidak lagi menampilkan pesan keliru "QR tidak terbaca" jika susunan lembar jawab belum cocok di kelas aktif.

## 1.0.1 (2026-12-09)
- Perbaikan OMR pada hasil scan hitam-putih (B&W), editor urutan bagian soal pada seluruh mapel, serta fitur
  pembaruan patch otomatis/lokal (`.zip`) tanpa menghapus data pengguna.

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
