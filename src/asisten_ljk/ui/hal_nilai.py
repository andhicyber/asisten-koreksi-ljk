"""Halaman Nilai lembar baru dan Rekap & Excel."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QListWidget,
                               QProgressBar, QRadioButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..ai import PENYEDIA
from ..baca import EKSTENSI
from ..excel import buat_rekap, nama_berkas_rekap
from ..nilai import MODE, hitung
from .gaya import BarisPil, Pesan, angka, buka, galat, kartu, kepala_halaman, label, tombol
from .hal_dasar import Halaman
from .pekerja import PekerjaNilai

KETERANGAN_MODE = {
    "pg": "Tanpa AI. Halaman tanpa PG tidak wajib dipindai. Total = skor PG.",
    "manual": "Tanpa AI. Lembar sudah dikoreksi guru: nomor dicoret = 0, silang kotak 1 atau 2 di bawah nomor "
              "uraian dibaca sebagai nilai.",
    "semua": "Isian dan uraian dibaca AI yang dipilih di Pengaturan AI. Usulan nilai ditinjau guru.",
}
OTOMATIS = "__otomatis__"


class HalNilai(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.v.addWidget(kepala_halaman("Nilai lembar baru", "Mapel dikenali dari QR. Halaman 1 dan 2 dipasangkan "
                                                             "lewat No. Absen. Urutan dan halaman scan bebas."))
        # 1. berkas
        self.daftar = QListWidget()
        self.daftar.setMinimumHeight(120)
        self.daftar.setAcceptDrops(True)
        tb = QHBoxLayout()
        tb.addWidget(tombol("Pilih file scan...", self.pilih_berkas))
        tb.addWidget(tombol("Pilih folder...", self.pilih_folder))
        tb.addWidget(tombol("Kosongkan", self.daftar.clear))
        tb.addStretch(1)
        self.v.addWidget(kartu(label("<b>1. File hasil scan</b> · PDF, JPG, PNG, atau TIFF dari scanner apa pun "
                                     "(200–600 dpi). File asli disalin ke 2_scan_masuk dan tidak diubah."),
                               tb, self.daftar))
        # 2. mapel & mode
        self.target = QComboBox()
        self.mode_grup = QButtonGroup(self)
        self.mode_tombol = {}
        mv = QVBoxLayout()
        for k in ("pg", "manual", "semua"):
            r = QRadioButton(MODE[k].replace("&", "&&"))
            r.setStyleSheet("font-weight:600")
            self.mode_grup.addButton(r)
            self.mode_tombol[k] = r
            mv.addWidget(r)
            ket = label(KETERANGAN_MODE[k], "kecil")
            ket.setContentsMargins(24, 0, 0, 6)
            mv.addWidget(ket)
            self.mode_tombol[k + "_ket"] = ket
        self.v.addWidget(kartu(label("<b>2. Mapel</b>"), self.target, label("<b>3. Mode penilaian</b>"), mv))
        # jalan
        self.b_mulai = tombol("Mulai menilai", self.mulai, "utama")
        self.b_ulang = tombol("Nilai ulang mapel terpilih", self.nilai_ulang)
        bb = QHBoxLayout()
        bb.addWidget(self.b_mulai)
        bb.addWidget(self.b_ulang)
        bb.addStretch(1)
        self.progres = QProgressBar()
        self.progres.setRange(0, 100)
        self.teks_progres = label("", "kecil")
        self.pesan = Pesan()
        self.hasil = QWidget()
        self.hasil_lay = QVBoxLayout(self.hasil)
        self.hasil_lay.setContentsMargins(0, 0, 0, 0)
        self.v.addWidget(kartu(bb, self.progres, self.teks_progres, self.pesan, self.hasil))
        self.v.addStretch(1)
        self.pekerja = None
        self.progres.hide()

    def segarkan(self):
        self.target.blockSignals(True)
        self.target.clear()
        self.target.addItem("Otomatis dari QR (semua mapel kelas ini)", OTOMATIS)
        for m in self.ctx.daftar_mapel():
            self.target.addItem(m, m)
        self.target.blockSignals(False)
        ai_on = self.ctx.peng.ai.get("penyedia", "none") != "none"
        r = self.mode_tombol["semua"]
        r.setEnabled(ai_on)
        r.setText(MODE["semua"].replace("&", "&&") + ("" if ai_on else " (belum aktif)"))
        self.mode_tombol["semua_ket"].setText(
            KETERANGAN_MODE["semua"] + (f" AI: {PENYEDIA[self.ctx.peng.ai['penyedia']]['nama']}." if ai_on else
                                        " Pilih penyedia AI dulu di menu Pengaturan AI."))
        u = self.ctx.ujian(self.ctx.mapel_sah())
        mode = u.mode if u else "manual"
        if mode == "semua" and not ai_on:
            mode = "manual"
        self.mode_tombol[mode].setChecked(True)

    def _tambah(self, paths):
        ada = {self.daftar.item(i).data(Qt.UserRole) for i in range(self.daftar.count())}
        for p in paths:
            p = Path(p)
            if p.suffix.lower() in EKSTENSI and str(p) not in ada:
                self.daftar.addItem(p.name)
                self.daftar.item(self.daftar.count() - 1).setData(Qt.UserRole, str(p))

    def pilih_berkas(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Pilih file hasil scan", "",
                                                "Hasil scan (*.pdf *.jpg *.jpeg *.png *.tif *.tiff *.bmp)")
        self._tambah(paths)

    def pilih_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Pilih folder hasil scan")
        if d:
            self._tambah(sorted(p for p in Path(d).iterdir() if p.is_file()))

    def _mode(self):
        for k in ("pg", "manual", "semua"):
            if self.mode_tombol[k].isChecked():
                return k
        return "manual"

    def _jalan(self, berkas, folder_target, nilai_ulang=False):
        if self.pekerja and self.pekerja.isRunning():
            return
        self.ctx.tutup_semua()
        self.b_mulai.setEnabled(False)
        self.b_ulang.setEnabled(False)
        self.progres.show()
        self.progres.setValue(0)
        self.pesan.sembunyi()
        self._bersih_hasil()
        self.pekerja = PekerjaNilai(self.ctx.peng, berkas, folder_target, self._mode(), self.ctx.folder_kelas,
                                    nilai_ulang)
        self.pekerja.kemajuan.connect(lambda p, t: (self.progres.setValue(p), self.teks_progres.setText(t)))
        self.pekerja.selesai.connect(self._selesai)
        self.pekerja.gagal.connect(self._gagal)
        self.pekerja.start()

    def mulai(self):
        berkas = [Path(self.daftar.item(i).data(Qt.UserRole)) for i in range(self.daftar.count())]
        if not berkas:
            self.pesan.tampil("Pilih file hasil scan dulu.", "awas")
            return
        if not self.ctx.daftar_mapel():
            self.pesan.tampil("Belum ada lembar jawab di kelas ini. Buat dulu di menu Buat lembar jawab.", "galat")
            return
        t = self.target.currentData()
        folder = None if t == OTOMATIS else self.ctx.folder_kelas / t
        self._jalan(berkas, folder)

    def nilai_ulang(self):
        t = self.target.currentData()
        if t == OTOMATIS:
            self.pesan.tampil("Pilih satu mapel di bagian 2 untuk dinilai ulang.", "awas")
            return
        self._jalan([], self.ctx.folder_kelas / t, nilai_ulang=True)

    def _bersih_hasil(self):
        while self.hasil_lay.count():
            w = self.hasil_lay.takeAt(0).widget()
            if w:
                w.deleteLater()

    def _gagal(self, teks):
        self.b_mulai.setEnabled(True)
        self.b_ulang.setEnabled(True)
        self.pesan.tampil("Penilaian berhenti karena galat:\n" + teks, "galat")
        self.ctx.segarkan()

    def _selesai(self, data):
        self.b_mulai.setEnabled(True)
        self.b_ulang.setEnabled(True)
        rk = data["ringkasan"]
        bagian = []
        if rk.halaman:
            bagian.append(f"{rk.terbaca} dari {rk.halaman} halaman terbaca.")
        if rk.dobel_berkas:
            bagian.append(f"{rk.dobel_berkas} halaman sudah pernah diimpor (dilewati).")
        if rk.scan_dobel:
            bagian.append(f"{rk.scan_dobel} scan dobel dari kertas yang sama dipindah ke 4_cek_gagal_scan/kembar.")
        if rk.tidak_dikenali:
            bagian.append(f"{rk.tidak_dikenali} halaman tidak dikenali (penanda/QR tidak terbaca): pindai ulang.")
        if rk.galat_ai:
            bagian.append(f"{rk.galat_ai} kotak gagal dibaca AI; masuk Periksa jawaban.")
        self.pesan.tampil(" ".join(bagian) or "Selesai.", "awas" if rk.tidak_dikenali else "ok")
        for h in data["hasil"]:
            baris = [f"<b>{h['mapel']}</b> · {MODE.get(h['mode'])} · {h['siswa']} siswa dinilai"]
            if h["kunci_kurang"]:
                baris.append(f"<span style='color:#B91C1C'>Kunci belum lengkap ({len(h['kunci_kurang'])} nomor). "
                             "Lengkapi di Kunci jawaban, lalu nilai ulang.</span>")
            perhatian = []
            if h["kembar"]:
                perhatian.append(("Pilih lembar kembar", f"{h['kembar']} No. Absen punya lembar kembar", "kembar"))
            if h["absen"]:
                perhatian.append(("Perbaiki No. Absen", f"{h['absen']} lembar No. Absen kosong/ragu", "absen"))
            if h["tanpa_koreksi"]:
                perhatian.append(("Validasi", f"{h['tanpa_koreksi']} lembar tanpa tanda koreksi guru", "validasi"))
            if h["cek"]:
                perhatian.append(("Periksa", f"{h['cek']} jawaban perlu dicek", "periksa"))
            isi = [label("<br>".join(baris))]
            for teks_b, teks, hal in perhatian:
                row = QHBoxLayout()
                row.addWidget(label("PERHATIAN: " + teks), 1)
                row.addWidget(tombol(teks_b, lambda _=False, hh=hal, m=Path(h["folder"]).name:
                                     (self.ctx.pilih_mapel(m), self.ke.emit(hh))))
                w = QWidget()
                w.setLayout(row)
                isi.append(w)
            tb = QHBoxLayout()
            tb.addWidget(tombol("Buka Excel", lambda _=False, p=h["excel"]: buka(p), "utama"))
            tb.addWidget(tombol("Lihat rekap", lambda _=False, m=Path(h["folder"]).name:
                                (self.ctx.pilih_mapel(m), self.ke.emit("rekap"))))
            tb.addStretch(1)
            w = QWidget()
            w.setLayout(tb)
            isi.append(w)
            self.hasil_lay.addWidget(kartu(*isi, margin=12))
        self.daftar.clear()
        self.ctx.segarkan()


# ---------------------------------------------------------------------------
class HalRekap(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.kepala = kepala_halaman("Rekap & Excel", "", [tombol("Buat & buka Excel", self.excel, "utama"),
                                                          tombol("Buka folder rekap", self.folder)])
        self.v.addWidget(self.kepala)
        self.pil = BarisPil()
        self.pil.dipilih.connect(self._pilih)
        self.v.addWidget(self.pil)
        mh = QHBoxLayout()
        mh.addWidget(label("Mode penilaian:", wrap=False))
        self.pil_mode = BarisPil()
        self.pil_mode.dipilih.connect(self._ganti_mode)
        mh.addWidget(self.pil_mode, 1)
        self.v.addLayout(mh)
        self.pesan = Pesan()
        self.v.addWidget(self.pesan)
        self.tabel = QTableWidget(0, 8)
        self.tabel.verticalHeader().hide()
        self.tabel.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabel.setMinimumHeight(420)
        self.v.addWidget(kartu(self.tabel))
        self.v.addWidget(label("Excel dibuat ulang dari data_ujian.db setiap kali tombol ditekan. Keputusan guru "
                               "disimpan di aplikasi (menu Butuh Validasi), bukan di Excel.", "kecil"))
        self.mapel = None

    def segarkan(self):
        m = self.ctx.mapel_sah()
        self.pil.isi([(x, x) for x in self.ctx.daftar_mapel()], m)
        self._pilih(m)

    def _pilih(self, m):
        self.mapel = m
        self.pesan.sembunyi()
        u = self.ctx.ujian(m) if m else None
        if not u:
            self.tabel.setRowCount(0)
            self.kepala.sub.setText("Belum ada mapel.")
            return
        self.ctx.pilih_mapel(m)
        ai_on = self.ctx.peng.ai.get("penyedia", "none") != "none"
        pil = [("semua", "Semua (AI)")] if ai_on or u.mode == "semua" else []
        self.pil_mode.isi(pil + [("manual", "PG + manual"), ("pg", "Hanya PG")], u.mode)
        self.kepala.sub.setText(f"{nama_berkas_rekap(u)} · nilai akhir = total skor, guru tetap memutuskan.")
        self._isi(u)

    def _ganti_mode(self, mode):
        u = self.ctx.ujian(self.mapel)
        if u and u.mode != mode:
            u.set_meta("mode", mode)
            msg = "Mode diganti. Nilai dihitung ulang dari hasil baca yang sudah ada."
            if mode == "semua":
                msg += " Tulisan tangan belum dibaca AI: jalankan Nilai ulang di menu Nilai lembar baru."
            self.pesan.tampil(msg, "awas" if mode == "semua" else "ok")
            self._isi(u)
            self.ctx.berubah.emit()

    def _isi(self, u):
        rk = hitung(u)
        nama = self.ctx.nama_siswa()
        mode_pg = rk.mode == "pg"
        m = rk.maks
        judul = ["Absen", "Nama", f"PG ({angka(m['pg'])})", f"Isian ({angka(m['isian'])})", f"Uraian ({angka(m['uraian'])})",
                 "Total", "Perlu dicek", "Catatan"]
        self.tabel.setHorizontalHeaderLabels(judul)
        absen = sorted(set(nama) | set(rk.siswa))
        self.tabel.setRowCount(len(absen))
        for r, a in enumerate(absen):
            hs = rk.siswa.get(a)
            sel = [f"{a:02d}", nama.get(a, "")]
            if hs and hs.skor.get("total") is not None:
                sel += [angka(hs.skor["pg"]), angka(hs.skor["isian"]), angka(hs.skor["uraian"]),
                        angka(hs.skor["total"]),
                        str(hs.cek) if hs.cek else "", "; ".join(hs.catatan)]
            else:
                sel += ["", "", "", "", "", "; ".join(hs.catatan) if hs else "Belum ada lembar jawab"]
            for c, t in enumerate(sel):
                it = QTableWidgetItem(t)
                if c == 5:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.tabel.setItem(r, c, it)
        hh = self.tabel.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(7, QHeaderView.Stretch)
        self.tabel.setColumnHidden(3, mode_pg)
        self.tabel.setColumnHidden(4, mode_pg)
        if rk.kunci_kurang:
            self.pesan.tampil(f"Kunci belum lengkap: {', '.join(rk.kunci_kurang[:8])}"
                              f"{'...' if len(rk.kunci_kurang) > 8 else ''}. Nomor tanpa kunci dihitung salah.",
                              "awas")

    def excel(self):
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
        u = self.ctx.ujian(self.mapel)
        if u:
            buka(u.folder / "5_rekap")
