"""Halaman Nilai lembar baru dan Rekap & Excel."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QHeaderView, QLineEdit, QListWidget, QProgressBar, QRadioButton, QStackedWidget,
                               QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..ai import PENYEDIA
from ..baca import EKSTENSI
from ..excel import buat_rekap, buat_rekap_semua, data_semua_mapel, nama_berkas_rekap, potongan_soal
from ..nilai import MODE, hitung
from .gaya import (buang_widget, BarisPil, KartuPilih, Pesan, angka, baris, buka, chip, galat, isi_tinggi_tabel, kartu, kepala_halaman,
                   label, pasang_pixmap_zoom, pixmap_dari, tabel_bersih, tanya, tombol, TabGaris)
from .hal_dasar import Halaman
from .pekerja import PekerjaNilai

KETERANGAN_MODE = {
    "pg": "Tanpa AI. Halaman 2 tidak wajib. Total = skor PG.",
    "manual": "Tanpa AI. Lembar sudah dikoreksi guru: nomor dicoret = 0, silang kotak 1 atau 2 di bawah nomor "
              "uraian dibaca sebagai nilai.",
    "semua": "Isian dan uraian dibaca AI yang dipilih di Pengaturan AI, usulan nilai ditinjau guru.",
}
OTOMATIS = "__otomatis__"


def urai_absen(teks: str) -> set[int]:
    """'3, 5-7' -> {3, 5, 6, 7}. ValueError bila tidak sah."""
    hasil = set()
    for bagian in teks.replace(";", ",").split(","):
        bagian = bagian.strip()
        if not bagian:
            continue
        if "-" in bagian:
            a, b = (int(x) for x in bagian.split("-", 1))
            hasil.update(range(min(a, b), max(a, b) + 1))
        else:
            hasil.add(int(bagian))
    if not hasil or any(not 1 <= x <= 49 for x in hasil):
        raise ValueError
    return hasil


class HalNilai(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.v.addWidget(kepala_halaman("Nilai lembar baru", "Mapel dikenali dari QR. Halaman 1 dan 2 dipasangkan "
                                                             "lewat No. Absen."))
        self.tumpuk = QStackedWidget()
        self.tumpuk.setMaximumWidth(760)

        # --- Tahap 1: Formulir ---
        k = QVBoxLayout()
        k.setSpacing(14)
        self.terdeteksi = label("")
        k.addWidget(self.terdeteksi)
        self.daftar = QListWidget()
        self.daftar.setMaximumHeight(110)
        self.daftar.hide()
        k.addWidget(self.daftar)
        self.b_kosong = tombol("Kosongkan", self._kosongkan, "tautan")
        k.addWidget(baris(tombol("+ Tambah file scan...", self.pilih_berkas, "tautan"),
                          tombol("+ Tambah folder...", self.pilih_folder, "tautan"), self.b_kosong, jarak=4))
        self.b_kosong.hide()
        self.petunjuk = label("Simpan hasil scan ke folder <b>2_scan_masuk</b> mapelnya, atau tambahkan file di sini. "
                              "PDF, JPG, PNG, atau TIFF, 200–600 dpi.", "kecil")
        k.addWidget(self.petunjuk)
        k.addWidget(label("Mode penilaian", "labelKolom"))
        self.mode_kartu = {}
        for m in ("pg", "manual", "semua"):
            kp = KartuPilih(MODE[m], KETERANGAN_MODE[m])
            kp.diklik.connect(lambda mm=m: self._pilih_mode(mm))
            self.mode_kartu[m] = kp
            k.addWidget(kp)
        k.addSpacing(4)
        k.addWidget(label("Yang dinilai", "labelKolom"))
        self.pil_siswa = BarisPil("pilGaris")
        self.pil_siswa.isi([("semua", "Semua siswa"), ("tertentu", "Absen tertentu")], "semua")
        self.pil_siswa.dipilih.connect(self._ubah_cakupan)
        self.l_absen = label("No. Absen", "labelKolom", wrap=False)
        self.e_absen = QLineEdit()
        self.e_absen.setPlaceholderText("3, 12")
        self.e_absen.setFixedWidth(120)
        self.e_absen.setMinimumHeight(40)
        self.l_absen.hide()
        self.e_absen.hide()
        k.addWidget(baris(self.pil_siswa, self.l_absen, self.e_absen, jarak=10))
        self.b_mulai = tombol("Mulai menilai", self.mulai, "utama")
        self.b_ulang = tombol("Nilai ulang mapel aktif", self.nilai_ulang, "tautan")
        self.b_reset = tombol("Reset penilaian mapel", self.reset_penilaian, "tautan")
        self.b_reset.setStyleSheet("color:#B42318;")
        k.addWidget(baris(self.b_mulai, self.b_ulang, self.b_reset))
        self.pesan = Pesan()
        k.addWidget(self.pesan)
        self.w_form = kartu(k, margin=20)
        self.tumpuk.addWidget(self.w_form)

        # --- Tahap 2: Sedang berjalan ---
        self.judul_sibuk = label("Menilai…")
        self.judul_sibuk.setStyleSheet("font-weight:700; font-size:15px;")
        self.progres = QProgressBar()
        self.progres.setObjectName("mini")
        self.progres.setRange(0, 100)
        self.progres.setTextVisible(False)
        self.progres.setFixedHeight(10)
        self.teks_progres = label("Meluruskan lembar dan membaca QR…", "kecil")
        self.w_sibuk = kartu(self.judul_sibuk, self.progres, self.teks_progres, jarak=14, margin=24)
        self.tumpuk.addWidget(self.w_sibuk)

        # --- Tahap 3: Selesai ---
        self.hasil = QWidget()
        self.hasil_lay = QVBoxLayout(self.hasil)
        self.hasil_lay.setContentsMargins(0, 0, 0, 0)
        self.hasil_lay.setSpacing(14)
        self.tumpuk.addWidget(self.hasil)

        self.v.addWidget(self.tumpuk)
        self.v.addStretch(1)
        self.pekerja = None
        self.mode = "manual"
        self._tahap("form")

    def _tahap(self, nama: str):
        indeks = {"form": 0, "busy": 1, "done": 2}[nama]
        self.tumpuk.setCurrentIndex(indeks)

    def _ubah_cakupan(self, v: str):
        tampil = v == "tertentu"
        self.l_absen.setVisible(tampil)
        self.e_absen.setVisible(tampil)

    def reset_form(self):
        self.progres.setValue(0)
        self._tahap("form")
        self.segarkan()

    def segarkan(self):
        ai_on = self.ctx.peng.ai.get("penyedia", "none") != "none"
        ks = self.mode_kartu["semua"]
        ks.judul.setText(MODE["semua"] + ("" if ai_on else " (belum aktif)"))
        ks.ket.setText(KETERANGAN_MODE["semua"] if ai_on
                       else "Pilih penyedia AI dulu di Pengaturan AI. Klik untuk membukanya.")
        u = self.ctx.ujian(self.ctx.mapel_sah())
        mode = u.mode if u else "manual"
        if mode == "semua" and not ai_on:
            mode = "manual"
        self._pilih_mode(mode)
        # berkas baru di 2_scan_masuk tiap mapel
        self.baru = {}
        for m in self.ctx.daftar_mapel():
            for p in self.ctx.berkas_baru(m):
                self.baru[str(p)] = self.ctx.ujian(m).mapel
        self.b_ulang.setText(f"Nilai ulang {u.mapel}" if u else "Nilai ulang mapel aktif")
        self.b_ulang.setVisible(bool(u))
        ada_hasil = bool(u and u.lembar())
        self.b_reset.setText(f"Reset penilaian {u.mapel}" if u else "Reset penilaian mapel")
        self.b_reset.setVisible(ada_hasil)
        self._perbarui_terdeteksi()

    def _pilih_mode(self, m):
        if m == "semua" and self.ctx.peng.ai.get("penyedia", "none") == "none":
            self.ke.emit("ai")
            return
        self.mode = m
        for k, kp in self.mode_kartu.items():
            kp.set_aktif(k == m)

    def _kosongkan(self):
        self.daftar.clear()
        self._perbarui_terdeteksi()

    def _semua_berkas(self) -> list[Path]:
        pil = [Path(self.daftar.item(i).data(Qt.UserRole)) for i in range(self.daftar.count())]
        ada = {str(p) for p in pil}
        return [Path(p) for p in getattr(self, "baru", {}) if p not in ada] + pil

    def _perbarui_terdeteksi(self):
        baru = getattr(self, "baru", {})
        mapel = sorted(set(baru.values()))
        n_pil = self.daftar.count()
        self.daftar.setVisible(n_pil > 0)
        self.b_kosong.setVisible(n_pil > 0)
        bagian = []
        if baru:
            bagian.append(f"<span style='color:#4B5565'>Mapel terdeteksi:</span> <b>{', '.join(mapel)}</b> · {len(baru)} berkas")
        if n_pil:
            bagian.append(f"{n_pil} berkas dipilih (mapel dikenali dari QR saat dinilai)")
        self.terdeteksi.setText("<br>".join(bagian) or "<span style='color:#4B5565'>Belum ada berkas baru di 2_scan_masuk.</span>")

    def _tambah(self, paths):
        ada = {self.daftar.item(i).data(Qt.UserRole) for i in range(self.daftar.count())}
        for p in paths:
            p = Path(p)
            if p.suffix.lower() in EKSTENSI and str(p) not in ada:
                self.daftar.addItem(p.name)
                self.daftar.item(self.daftar.count() - 1).setData(Qt.UserRole, str(p))
        self._perbarui_terdeteksi()

    def pilih_berkas(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Pilih file hasil scan", "",
                                                "Hasil scan (*.pdf *.jpg *.jpeg *.png *.tif *.tiff *.bmp)")
        self._tambah(paths)

    def pilih_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Pilih folder hasil scan")
        if d:
            self._tambah(sorted(p for p in Path(d).iterdir() if p.is_file()))

    def _mode(self):
        return self.mode

    def _jalan(self, berkas, folder_target, nilai_ulang=False):
        if self.pekerja and self.pekerja.isRunning():
            return
        absen = None
        if self.pil_siswa.nilai == "tertentu":
            try:
                absen = urai_absen(self.e_absen.text())
            except ValueError:
                self.pesan.tampil("Tulis No. Absen yang dinilai, misalnya 3, 5-7 (angka 1 sampai 49).", "galat")
                return
        self.ctx.tutup_semua()
        self.b_mulai.setEnabled(False)
        self.b_ulang.setEnabled(False)
        self.b_reset.setEnabled(False)
        self.pesan.sembunyi()
        self._bersih_hasil()
        nama_target = Path(folder_target).name if folder_target else (
            ", ".join(sorted(set(getattr(self, "baru", {}).values()))) or "lembar baru"
        )
        self.judul_sibuk.setText(f"Menilai {nama_target} · {MODE.get(self._mode(), self._mode())}")
        self.progres.setValue(0)
        self.teks_progres.setText("Meluruskan lembar dan membaca QR…")
        self._tahap("busy")
        m_aktif = self.ctx.mapel_sah()
        folder_cadangan = (self.ctx.folder_kelas / m_aktif) if m_aktif else None
        self.pekerja = PekerjaNilai(self.ctx.peng, berkas, folder_target, self._mode(), self.ctx.folder_kelas,
                                    nilai_ulang, absen=absen, folder_cadangan=folder_cadangan)
        self.pekerja.kemajuan.connect(lambda p, t: (self.progres.setValue(p), self.teks_progres.setText(t)))
        self.pekerja.selesai.connect(self._selesai)
        self.pekerja.gagal.connect(self._gagal)
        self.pekerja.start()

    def mulai(self):
        berkas = self._semua_berkas()
        if not berkas:
            self.pesan.tampil("Belum ada berkas. Klik \"+ Tambah file scan...\" atau simpan hasil scan ke folder "
                              "2_scan_masuk mapelnya.", "awas")
            return
        if not self.ctx.daftar_mapel():
            self.pesan.tampil("Belum ada lembar jawab di kelas ini. Buat dulu di menu Buat lembar jawab.", "galat")
            return
        self._jalan(berkas, None)

    def nilai_ulang(self):
        m = self.ctx.mapel_sah()
        if not m:
            return
        self._jalan([], self.ctx.folder_kelas / m, nilai_ulang=True)

    def reset_penilaian(self):
        if self.pekerja and self.pekerja.isRunning():
            return
        m = self.ctx.mapel_sah()
        u = self.ctx.ujian(m) if m else None
        if u is None:
            return
        nama = u.mapel
        n_lembar = len(u.lembar())
        if not tanya(
            self,
            f"Reset penilaian {nama}",
            f"Batalkan seluruh hasil penilaian awal untuk mapel {nama} ({n_lembar} lembar)?\n\n"
            "Semua hasil scan, keputusan Periksa jawaban, validasi, dan rekap Excel lama akan dihapus "
            "agar Anda dapat menilai ulang dari awal.\n\n"
            "Lembar jawab PDF dan Kunci jawaban TIDAK akan dihapus (cadangan otomatis juga disimpan).",
        ):
            return
        try:
            hasil = u.reset_penilaian(self.ctx.peng.folder_data / "cadangan")
        except OSError as e:
            galat(self, "Gagal mereset penilaian", f"Pastikan file Excel rekap tidak sedang dibuka.\n\n{e}")
            return
        self.daftar.clear()
        self._bersih_hasil()
        self.ctx.segarkan()
        self.pesan.tampil(
            f"Penilaian {nama} berhasil direset ({hasil['lembar']} lembar dihapus). "
            "Lembar jawab dan kunci tetap aman — silakan nilai ulang dari awal.",
            "ok",
        )

    def _bersih_hasil(self):
        while self.hasil_lay.count():
            w = self.hasil_lay.takeAt(0).widget()
            if w:
                buang_widget(w)

    def _gagal(self, teks):
        self.b_mulai.setEnabled(True)
        self.b_ulang.setEnabled(True)
        self.b_reset.setEnabled(True)
        self._tahap("form")
        self.pesan.tampil("Penilaian berhenti karena galat:\n" + teks, "galat")
        self.ctx.segarkan()

    def _selesai(self, data):
        self.b_mulai.setEnabled(True)
        self.b_ulang.setEnabled(True)
        self.b_reset.setEnabled(True)
        rk = data["ringkasan"]
        hasil = data["hasil"]
        self._bersih_hasil()

        bagian = []
        if rk.halaman:
            bagian.append(f"{rk.terbaca} dari {rk.halaman} halaman terbaca.")
        if rk.dilewati:
            bagian.append(f"{rk.dilewati} halaman milik absen lain dilewati.")
        if getattr(rk, "halaman_tanpa_soal", 0):
            bagian.append(f"{rk.halaman_tanpa_soal} halaman tanpa soal (mis. halaman uraian kosong) dilewati.")
        if rk.dobel_berkas:
            bagian.append(f"{rk.dobel_berkas} halaman sudah pernah diimpor (dilewati).")
        if rk.scan_dobel:
            bagian.append(f"{rk.scan_dobel} scan dobel dari kertas yang sama dipindah ke 4_cek_gagal_scan/kembar.")
        if rk.tidak_dikenali:
            n_asing = sum((rk.qr_asing or {}).values())
            n_gagal = max(0, rk.tidak_dikenali - n_asing)
            if n_asing:
                kode = ", ".join(sorted(rk.qr_asing))
                bagian.append(
                    f"{n_asing} halaman memiliki QR dari komputer/mapel lain ({kode}) yang belum cocok dengan "
                    "lembar jawab di kelas ini: buat lembar jawab dengan susunan soal yang sama pada mapel aktif lalu coba lagi."
                )
            if n_gagal:
                bagian.append(f"{n_gagal} halaman tidak dikenali (penanda/QR tidak terbaca): pindai ulang.")
        if rk.galat_ai:
            bagian.append(f"{rk.galat_ai} kotak gagal dibaca AI; masuk Periksa jawaban.")

        tot_siswa = sum(h["siswa"] for h in hasil)
        tot_lengkap = sum(h.get("lengkap", h["siswa"]) for h in hasil)
        excel_pertama = hasil[0]["excel"] if hasil else ""
        nama_excel = Path(excel_pertama).name if excel_pertama else "—"

        # Kartu ringkasan 3 kolom (sesuai mockup)
        g3 = QHBoxLayout()
        g3.setSpacing(16)
        for judul_k, isi_k, besar in (
            ("Siswa dinilai", str(tot_siswa), True),
            ("Pasangan hal. 1–2", f"{tot_lengkap} lengkap", True),
            ("Rekap Excel", nama_excel, False),
        ):
            kol_v = QVBoxLayout()
            kol_v.setSpacing(4)
            kol_v.addWidget(label(judul_k, "labelKolom"))
            val = label(isi_k, "angkaBesar" if besar else None)
            if not besar:
                val.setStyleSheet("font-size:15px; font-weight:600; margin-top:4px;")
            kol_v.addWidget(val)
            g3.addLayout(kol_v, 1)
        self.hasil_lay.addWidget(kartu(g3, margin=20))

        if bagian:
            p_info = Pesan()
            p_info.tampil(" ".join(bagian), "awas" if rk.tidak_dikenali else "ok")
            self.hasil_lay.addWidget(p_info)

        # Bagian PERHATIAN dengan kartu oranye (sesuai mockup)
        perhatian = []
        for h in hasil:
            m_nama = Path(h["folder"]).name
            if h["kunci_kurang"]:
                perhatian.append((f"{h['mapel']}: kunci belum lengkap ({len(h['kunci_kurang'])} nomor)",
                                  "Isi kunci", "kunci", m_nama))
            if h["kembar"]:
                perhatian.append((f"{h['kembar']} No. Absen punya lembar kembar ({h['mapel']})",
                                  "Pilih lembar", "kembar", m_nama))
            if h["absen"]:
                perhatian.append((f"{h['absen']} lembar No. Absen kosong/ragu ({h['mapel']})",
                                  "Perbaiki", "absen", m_nama))
            if h["tanpa_koreksi"]:
                perhatian.append((f"{h['tanpa_koreksi']} lembar tanpa tanda koreksi guru ({h['mapel']})",
                                  "Validasi", "validasi", m_nama))
            if h["cek"]:
                perhatian.append((f"{h['cek']} jawaban perlu dicek ({h['mapel']})",
                                  "Periksa", "periksa", m_nama))

        if perhatian:
            lbl_p = label("PERHATIAN")
            lbl_p.setStyleSheet("font-size:13px; font-weight:700; color:#9A3412;")
            self.hasil_lay.addWidget(lbl_p)
            for teks, cta, hal_tujuan, m_nama in perhatian:
                box = QFrame()
                box.setObjectName("bannerOranye")
                bh = QHBoxLayout(box)
                bh.setContentsMargins(16, 12, 16, 12)
                bh.setSpacing(12)
                bh.addWidget(label(teks), 1)
                bh.addWidget(tombol(cta, lambda _=False, hh=hal_tujuan, mm=m_nama:
                                    (self.ctx.pilih_mapel(mm), self.ke.emit(hh)), "oranyeUtama"))
                self.hasil_lay.addWidget(box)

        tb = QHBoxLayout()
        tb.setSpacing(10)
        if excel_pertama:
            tb.addWidget(tombol("Buka Excel", lambda _=False, p=excel_pertama: buka(p)))
        elif hasil:
            tb.addWidget(tombol("Buka Rekap", lambda: self.ke.emit("rekap")))
        tb.addWidget(tombol("Nilai lagi", self.reset_form, "abuLembut"))
        if hasil:
            tb.addWidget(tombol("Lihat rekap", lambda _=False, mm=Path(hasil[0]["folder"]).name:
                                (self.ctx.pilih_mapel(mm), self.ke.emit("rekap")), "tautan"))
        tb.addStretch(1)
        w_tb = QWidget()
        w_tb.setLayout(tb)
        self.hasil_lay.addWidget(w_tb)

        self.daftar.clear()
        self._tahap("done")
        self.ctx.segarkan()
        self.segarkan()


# ---------------------------------------------------------------------------
class HalRekap(Halaman):
    SEMUA = "__semua_mapel__"

    def __init__(self, ctx):
        super().__init__(ctx)
        self.kepala = kepala_halaman("Rekap & Excel", "", [tombol("Buka rekap Excel", self.excel, "utama"),
                                                          tombol("Buka folder rekap", self.folder)])
        self.v.addWidget(self.kepala)
        self.pil = BarisPil()
        self.pil.dipilih.connect(self._pilih)
        self.v.addWidget(self.pil)
        self.pil_mode = BarisPil("segmen")
        self.pil_mode.dipilih.connect(self._ganti_mode)
        self.baris_mode = baris(label("Jalur:", "labelKolom", wrap=False), self.pil_mode)
        self.v.addWidget(self.baris_mode)
        self.pesan = Pesan()
        self.v.addWidget(self.pesan)
        self.tab = TabGaris()
        self.t_rekap = tabel_bersih(["Absen", "Nama", "PG", "Isian", "Uraian", "Total", "Perlu dicek", "Catatan"])
        self.t_detail = tabel_bersih([])
        self.t_analisis = QWidget()
        self.grid_analisis = QGridLayout(self.t_analisis)
        self.grid_analisis.setContentsMargins(12, 12, 12, 12)
        self.grid_analisis.setHorizontalSpacing(28)
        self.grid_analisis.setVerticalSpacing(14)
        self.t_cek = tabel_bersih(["Absen", "Soal", "Gambar potongan", "Usulan", "Skor guru", ""])
        for t, judul in ((self.t_rekap, "Rekap"), (self.t_detail, "Detail jawaban"),
                         (self.t_analisis, "Analisis soal"), (self.t_cek, "Perlu dicek")):
            k = kartu(t, margin=8)
            w = QWidget()
            wl = QVBoxLayout(w)
            wl.setContentsMargins(0, 16, 0, 0)
            wl.addWidget(k)
            wl.addStretch(1)
            self.tab.addTab(w, judul)
        self.v.addWidget(self.tab)
        self.t_semua = tabel_bersih([])
        self.kartu_semua = kartu(self.t_semua, margin=8)
        self.kartu_semua.hide()
        self.v.addWidget(self.kartu_semua)
        self.v.addWidget(label("Excel dibuat ulang dari data_ujian.db setiap kali dibuka. Keputusan guru disimpan di "
                               "aplikasi (menu Butuh Validasi), bukan di Excel.", "kecil"))
        self.v.addStretch(1)
        self.mapel = None

    def segarkan(self):
        daftar = self.ctx.daftar_mapel()
        pilihan = [(x, self.ctx.ujian(x).mapel) for x in daftar]
        if pilihan:
            pilihan.append((self.SEMUA, "Semua mapel"))
        m = self.SEMUA if (self.mapel == self.SEMUA and pilihan) else self.ctx.mapel_sah()
        self.pil.isi(pilihan, m)
        self._pilih(m)

    def _pilih(self, m):
        self.mapel = m
        self.pesan.sembunyi()
        if m == self.SEMUA:
            self._isi_semua()
            return
        self.baris_mode.show()
        self.tab.show()
        self.kartu_semua.hide()
        u = self.ctx.ujian(m) if m else None
        if not u:
            for t in (self.t_rekap, self.t_detail, self.t_cek):
                t.setRowCount(0)
            self._kosongkan_grid()
            self.kepala.sub.setText("Belum ada mapel. Buat lembar jawab dulu.")
            self.kepala.sub.setVisible(True)
            return
        self.ctx.pilih_mapel(m)
        self.pil_mode.isi([("semua", "Semua"), ("manual", "PG + manual"), ("pg", "Hanya PG")], u.mode)
        self.kepala.sub.setText(f"{nama_berkas_rekap(u)} · nilai akhir = total skor, guru tetap memutuskan.")
        self.kepala.sub.setVisible(True)
        self._isi(u)

    def _ganti_mode(self, mode):
        u = self.ctx.ujian(self.mapel)
        if not u:
            return
        if mode == "semua" and self.ctx.peng.ai.get("penyedia", "none") == "none" and u.mode != "semua":
            self.pil_mode.isi([("semua", "Semua"), ("manual", "PG + manual"), ("pg", "Hanya PG")], u.mode)
            self.pesan.tampil("Mode Semua butuh AI untuk membaca tulisan tangan. Pilih penyedia AI dulu di menu "
                              "Pengaturan AI.", "awas")
            return
        if u.mode != mode:
            u.set_meta("mode", mode)
            msg = "Mode diganti. Nilai dihitung ulang dari hasil baca yang sudah ada."
            if mode == "semua":
                msg += " Tulisan tangan belum dibaca AI: jalankan Nilai ulang di menu Nilai lembar baru."
            self.pesan.tampil(msg, "awas" if mode == "semua" else "ok")
            self._isi(u)
            self.ctx.berubah.emit()

    @staticmethod
    def _sel(t, r, c, teks, tebal=False, warna=None, tengah=False):
        it = QTableWidgetItem(teks)
        if tebal:
            f = it.font()
            f.setBold(True)
            it.setFont(f)
        if warna:
            from PySide6.QtGui import QColor

            it.setForeground(QColor(warna))
        if tengah:
            it.setTextAlignment(Qt.AlignCenter)
        t.setItem(r, c, it)

    def _isi(self, u):
        rk = hitung(u)
        nama = self.ctx.nama_siswa()
        mode_pg = rk.mode == "pg"
        m = rk.maks
        absen = sorted(set(nama) | set(rk.siswa))
        # --- Rekap
        t = self.t_rekap
        t.setHorizontalHeaderLabels(["Absen", "Nama", f"PG ({angka(m['pg'])})", f"Isian ({angka(m['isian'])})",
                                     f"Uraian ({angka(m['uraian'])})", "Total", "Perlu dicek", "Catatan"])
        t.setRowCount(len(absen))
        for r, a in enumerate(absen):
            hs = rk.siswa.get(a)
            self._sel(t, r, 0, f"{a:02d}")
            self._sel(t, r, 1, nama.get(a, ""))
            t.removeCellWidget(r, 6)
            if hs and hs.skor.get("total") is not None:
                self._sel(t, r, 2, angka(hs.skor["pg"]))
                self._sel(t, r, 3, angka(hs.skor["isian"]))
                self._sel(t, r, 4, angka(hs.skor["uraian"]))
                self._sel(t, r, 5, angka(hs.skor["total"]), tebal=True)
                self._sel(t, r, 6, "")
                if hs.cek:
                    t.setCellWidget(r, 6, baris(chip(f"{hs.cek} jawaban", "oranye")))
                self._sel(t, r, 7, "; ".join(hs.catatan), warna="#4B5565")
            else:
                for c in (2, 3, 4, 5, 6):
                    self._sel(t, r, c, "")
                self._sel(t, r, 7, "; ".join(hs.catatan) if hs else "Belum ada lembar jawab", warna="#4B5565")
        hh = t.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(7, QHeaderView.Stretch)
        t.setColumnHidden(3, mode_pg)
        t.setColumnHidden(4, mode_pg)
        isi_tinggi_tabel(t)
        # --- Detail jawaban
        sus = rk.susunan
        from ..lembar import nomor_soal

        no = nomor_soal(sus)
        kolom = [("pg", n) for n in no["pg"]]
        if not mode_pg:
            kolom += [("isian", n) for n in no["isian"]] + [("uraian", n) for n in no["uraian"]]
        t = self.t_detail
        t.setColumnCount(2 + len(kolom))
        t.setHorizontalHeaderLabels(["Absen", "Nama"] + [str(n) for _, n in kolom])
        kunci = u.kunci()
        t.setRowCount(len(absen) + 1)
        self._sel(t, 0, 0, "Kunci", tebal=True)
        for c, (j, n) in enumerate(kolom, 2):
            k = kunci.get(j, {}).get(str(n), "")
            self._sel(t, 0, c, (k if j == "pg" else ("✓" if k else "")) or "?", tebal=True, tengah=True,
                      warna="#1D4ED8")
        for r, a in enumerate(absen, 1):
            hs = rk.siswa.get(a)
            self._sel(t, r, 0, f"{a:02d}")
            self._sel(t, r, 1, nama.get(a, ""))
            for c, (j, n) in enumerate(kolom, 2):
                if not hs:
                    self._sel(t, r, c, "")
                    continue
                d = getattr(hs, j).get(n) or getattr(hs, j).get(str(n)) or {}
                if j == "pg":
                    teks = d.get("jawab") or "-"
                    warna = None if d.get("nilai") else "#B91C1C"
                elif j == "isian":
                    v = d.get("nilai")
                    teks, warna = ("?", "#92400E") if v is None else (("✓", "#166534") if v else ("✗", "#B91C1C"))
                else:
                    v = d.get("level")
                    teks, warna = ("?", "#92400E") if v is None else (angka(v), None)
                self._sel(t, r, c, teks, warna=warna, tengah=True)
        hh = t.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setMinimumSectionSize(30)
        isi_tinggi_tabel(t)
        # --- Analisis soal: kisi tiga kolom "PG 1 · kunci B ... 90%" dengan bar di bawahnya
        self._kosongkan_grid()
        jml = [rk.siswa[a] for a in absen if a in rk.siswa and rk.siswa[a].skor.get("total") is not None]
        for i, (j, n) in enumerate(kolom):
            benar = 0
            for hs in jml:
                d = getattr(hs, j).get(n) or getattr(hs, j).get(str(n)) or {}
                if j == "uraian":
                    benar += (d.get("level") or 0) / 2
                else:
                    benar += d.get("nilai") or 0
            pct = round(100 * benar / len(jml)) if jml else 0
            jenis = {"pg": "PG", "isian": "Isian", "uraian": "Uraian"}[j]
            k = kunci.get(j, {}).get(str(n), "")
            judul = f"{jenis} {n}" + (f" · kunci {k}" if j == "pg" and k else "")
            sel = QWidget()
            sv = QVBoxLayout(sel)
            sv.setContentsMargins(0, 0, 0, 0)
            sv.setSpacing(4)
            atas = baris(label(f"<b style='font-size:13px'>{judul}</b>", wrap=False),
                         label(f"<span style='font-size:13px'>{pct}%</span>", wrap=False), regang=1)
            atas.setToolTip(f"Benar {angka(benar)} dari {len(jml)} siswa")
            sv.addWidget(atas)
            bar = QProgressBar()
            bar.setObjectName("miniOranye" if pct < 50 else "miniBiru")
            bar.setRange(0, 100)
            bar.setValue(pct)
            bar.setTextVisible(False)
            sv.addWidget(bar)
            self.grid_analisis.addWidget(sel, i // 3, i % 3)
        for c in range(3):
            self.grid_analisis.setColumnStretch(c, 1)
        # --- Perlu dicek
        t = self.t_cek
        t.setRowCount(len(rk.cek))
        t.verticalHeader().setDefaultSectionSize(52)
        for r, it in enumerate(rk.cek):
            jenis = {"pg": "PG", "isian": "Isian", "uraian": "Uraian"}[it.jenis]
            self._sel(t, r, 0, f"{it.absen:02d}")
            self._sel(t, r, 1, f"{jenis} {it.nomor}")
            t.removeCellWidget(r, 2)
            self._sel(t, r, 2, "")
            pot = self._potongan(u, it)
            if pot is not None:
                g = QLabel()
                pasang_pixmap_zoom(g, pixmap_dari(pot), tinggi=40)
                g.setToolTip(it.alasan)
                t.setCellWidget(r, 2, baris(g))
            else:
                self._sel(t, r, 2, it.teks or "(gambar tidak tersedia)", warna="#4B5565")
            self._sel(t, r, 3, "-" if it.usulan is None else angka(it.usulan))
            self._sel(t, r, 4, "")
            t.setCellWidget(r, 5, tombol("Periksa", lambda _=False, i=r: self._ke_periksa(i), "tautan"))
        hh = t.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Stretch)
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(5, QHeaderView.Fixed)
        t.setColumnWidth(5, 90)
        isi_tinggi_tabel(t)
        self.tab.setTabText(3, f"Perlu dicek ({len(rk.cek)})" if rk.cek else "Perlu dicek")
        self.tab.perbarui()
        if rk.kunci_kurang:
            self.pesan.tampil(f"Kunci belum lengkap: {', '.join(rk.kunci_kurang[:8])}"
                              f"{'...' if len(rk.kunci_kurang) > 8 else ''}. Nomor tanpa kunci dihitung salah.",
                              "awas")

    def _kosongkan_grid(self):
        while self.grid_analisis.count():
            it = self.grid_analisis.takeAt(0)
            if it.widget():
                w = it.widget()
                buang_widget(w)

    @staticmethod
    def _potongan(u, it):
        """Potongan gambar jawaban (hanya untuk ditampilkan ke guru)."""
        from .hal_validasi import _gambar

        try:
            l = u.satu_lembar(it.lembar_id) if it.lembar_id else None
            img = _gambar(u, l) if l else None
            if img is None:
                return None
            return potongan_soal(img, u.layout(l["versi"])["halaman"][str(l["hal"])], it.jenis, it.nomor)
        except Exception:  # noqa: BLE001
            return None

    def _ke_periksa(self, i):
        self.ctx.mulai_periksa = i
        self.ke.emit("periksa")

    def _isi_semua(self):
        self.baris_mode.hide()
        self.tab.hide()
        self.kartu_semua.show()
        daftar = [u for x in self.ctx.daftar_mapel() if (u := self.ctx.ujian(x)) is not None]
        d = data_semua_mapel(daftar, self.ctx.nama_siswa())
        t = self.t_semua
        header = ["No.", "Nama Siswa", *d["mapel"], "Rata-rata", "Jumlah"]
        t.setColumnCount(len(header))
        t.setHorizontalHeaderLabels(header)
        t.setRowCount(len(d["baris"]))
        c_rata = 2 + len(d["mapel"])
        c_jml = c_rata + 1
        for r, b in enumerate(d["baris"]):
            self._sel(t, r, 0, f"{b['absen']:02d}")
            self._sel(t, r, 1, b["nama"])
            for i, (v, cat) in enumerate(zip(b["nilai"], b["catatan"])):
                c = 2 + i
                self._sel(t, r, c, angka(v) if v is not None else "–", tengah=True)
                if cat:
                    t.item(r, c).setToolTip(cat)
            valid = [v for v in b["nilai"] if v is not None]
            if valid:
                jml = sum(valid)
                rata = round(jml / len(valid), 2)
                t_rata, t_jml = angka(rata), angka(jml)
            else:
                t_rata, t_jml = "–", "–"
            self._sel(t, r, c_rata, t_rata, tebal=True, tengah=True)
            self._sel(t, r, c_jml, t_jml, tebal=True, tengah=True)
        hh = t.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        isi_tinggi_tabel(t)
        self.kepala.sub.setText("Nilai total semua mapel per siswa · Rata-rata dan Jumlah dihitung dari mapel yang sudah dinilai.")
        self.kepala.sub.setVisible(True)

    def excel(self):
        if self.mapel == self.SEMUA:
            daftar = [u for x in self.ctx.daftar_mapel() if (u := self.ctx.ujian(x)) is not None]
            if not daftar:
                self.pesan.tampil("Belum ada mapel.", "awas")
                return
            folder_kelas = daftar[0].folder.parent
            kelas = self.ctx.peng.identitas.get("kelas", "")
            try:
                p = buat_rekap_semua(daftar, self.ctx.nama_siswa(), folder_kelas, kelas=kelas)
            except Exception as e:  # noqa: BLE001
                galat(self, "Excel gagal dibuat", str(e))
                return
            self.pesan.tampil(f"Rekap disimpan: {p}")
            buka(p)
            return
        u = self.ctx.ujian(self.mapel)
        if not u:
            return
        try:
            p = buat_rekap(u, self.ctx.nama_siswa())
        except Exception as e:  # noqa: BLE001
            galat(self, "Excel gagal dibuat", str(e))
            return
        self.pesan.tampil(f"Rekap disimpan: {p}")
        buka(p)

    def folder(self):
        if self.mapel == self.SEMUA:
            daftar = [u for x in self.ctx.daftar_mapel() if (u := self.ctx.ujian(x)) is not None]
            if daftar:
                buka(daftar[0].folder.parent)
            return
        u = self.ctx.ujian(self.mapel)
        if u:
            buka(u.folder / "5_rekap")
