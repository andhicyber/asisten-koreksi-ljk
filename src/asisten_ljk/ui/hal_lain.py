"""Halaman Pengaturan AI dan Tentang."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QProgressBar, QRadioButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from .. import NAMA_APLIKASI, PEMBUAT_ASLI, __version__
from ..ai import PENYEDIA
from ..pembaruan import (HasilCekVersi, URL_RILIS, format_ukuran, jalankan_pasang_patch, siapkan_patch_zip)
from .gaya import Pesan, baris, buka, chip, info, kartu, kepala_halaman, kolom, label, tanya, tombol
from .hal_dasar import Halaman
from .pekerja import PekerjaCekVersi, PekerjaTesAI, PekerjaUnduhPatch


class HalAI(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        kp = kepala_halaman(
            "Pengaturan AI", "AI hanya membaca tulisan tangan isian dan uraian di mode \"Semua (PG + AI)\". "
            "Hasilnya selalu usulan yang ditinjau guru. PG, No. Absen, dan tanda koreksi guru tetap dibaca tanpa AI.")
        kp.kiri.setMaximumWidth(720)
        self.v.addWidget(kp)
        self.pilih = QComboBox()
        for k, p in PENYEDIA.items():
            self.pilih.addItem(p["nama"], k)
        self.pilih.currentIndexChanged.connect(self._ganti)
        self.pilih.setMinimumHeight(42)
        self.chip = chip("", "abu")
        self.catatan = label("", "kecil")
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText("tempel API key di sini")
        self.alamat = QLineEdit()
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.setInsertPolicy(QComboBox.NoInsert)
        self.model.lineEdit().setPlaceholderText("Pilih atau ketik nama model vision")
        self.ket_model = label("", "kecil")
        for e in (self.key, self.alamat, self.model):
            e.setMinimumHeight(42)
        self.k_key = kolom("API key", self.key)
        self.k_alamat = kolom("Alamat server lokal", self.alamat)
        self.k_model = kolom("Model", self.model)
        self.privasi = Pesan()
        self.pesan_inline = label("", wrap=True)
        self.pesan_inline.hide()
        tb = QHBoxLayout()
        tb.setSpacing(10)
        self.b_tes = tombol("Tes koneksi", self.tes)
        tb.addWidget(self.b_tes)
        tb.addWidget(tombol("Simpan", self.simpan, "utama"))
        tb.addWidget(self.pesan_inline, 1)
        baris_tag = QHBoxLayout()
        baris_tag.setSpacing(8)
        baris_tag.addWidget(self.chip, 0)
        baris_tag.addWidget(self.catatan, 1)
        k = kartu(kolom("Penyedia AI aktif", self.pilih), baris_tag, self.k_key, self.k_alamat,
                  self.k_model, self.ket_model, self.privasi, tb, jarak=14, margin=20)
        k.setMaximumWidth(720)
        self.v.addWidget(k)
        self.v.addStretch(1)
        self.pekerja = None

    def segarkan(self):
        a = self.ctx.peng.ai
        i = self.pilih.findData(a.get("penyedia", "none"))
        self.pilih.setCurrentIndex(max(0, i))
        self._ganti()
        self.pesan_inline.hide()

    def _id(self):
        return self.pilih.currentData()

    def _tampil_status(self, teks: str, galat: bool = False):
        self.pesan_inline.setStyleSheet(f"color:{'#B42318' if galat else '#166534'}; font-size:14px;")
        self.pesan_inline.setText(teks)
        self.pesan_inline.show()

    def _ganti(self):
        k = self._id()
        p = PENYEDIA[k]
        a = self.ctx.peng.ai
        self.catatan.setText(p["catatan"])
        self.key.setText(a.get("api_key", {}).get(k, ""))
        self.key.setPlaceholderText(f"Tempel API key dari {p['situs']}" if p["situs"] else "Tempel API key di sini")
        self.alamat.setText(a.get("alamat", {}).get(k) or p["alamat"])
        model_aktif = (a.get("model", {}).get(k) or p["model"]).strip()
        daftar_model = list(p.get("daftar_model") or [])
        if model_aktif and model_aktif not in daftar_model:
            daftar_model.insert(0, model_aktif)
        self.model.blockSignals(True)
        self.model.clear()
        self.model.addItems(daftar_model)
        self.model.setCurrentText(model_aktif)
        self.model.blockSignals(False)
        self.ket_model.setText(f"Pilih model dari daftar atau ketik nama model vision lain dari {p['situs']}."
                               if p["situs"] else "")
        tanpa = k == "none"
        self.chip.setText(p["nama"] if tanpa else f"{p['jenis']}")
        self.chip.setObjectName("chipAbu" if tanpa else ("chipHijau" if p["lokal"] else "chipOranye"))
        self.chip.style().unpolish(self.chip)
        self.chip.style().polish(self.chip)
        for w, tampil in ((self.k_key, p["key"]), (self.k_alamat, p["lokal"]), (self.k_model, not tanpa),
                          (self.ket_model, not tanpa)):
            w.setVisible(tampil)
        if not tanpa and not p["lokal"]:
            self.privasi.tampil("Penyedia online: potongan gambar kotak jawaban (tanpa nama dan No. Absen) dikirim "
                                "ke server penyedia di internet. Pastikan sekolah dan orang tua setuju. Penyedia lokal "
                                "(Ollama, LM Studio) tidak mengirim apa pun ke luar komputer.", "awas")
        else:
            self.privasi.sembunyi()
        self.pesan_inline.hide()

    def _isi_pengaturan(self, a: dict):
        k = self._id()
        p = PENYEDIA[k]
        a["penyedia"] = k
        a.setdefault("api_key", {})[k] = self.key.text().strip()
        a.setdefault("alamat", {})[k] = self.alamat.text().strip() if p["lokal"] else p["alamat"]
        a.setdefault("model", {})[k] = self.model.currentText().strip()
        return a

    def simpan(self):
        self._isi_pengaturan(self.ctx.peng.ai)
        self.ctx.peng.simpan()
        k = self._id()
        if k == "none":
            self._tampil_status("Tersimpan. Aplikasi menilai tanpa AI; mode \"Semua (PG + AI)\" dimatikan.")
        else:
            self._tampil_status(f"Tersimpan. Mode \"Semua\" sekarang memakai {PENYEDIA[k]['nama']}.")
        self.ctx.berubah.emit()

    def tes(self):
        import copy

        if self._id() == "none":
            self._tampil_status("Tanpa AI tidak perlu koneksi.")
            return
        k = self._id()
        if PENYEDIA[k]["key"] and not self.key.text().strip():
            self._tampil_status("Isi API key dulu.", galat=True)
            return
        a = self._isi_pengaturan(copy.deepcopy(self.ctx.peng.ai))
        self.b_tes.setEnabled(False)
        self._tampil_status("Menghubungi AI...")
        self.pekerja = PekerjaTesAI(a)
        self.pekerja.selesai.connect(self._hasil_tes)
        self.pekerja.start()

    def _hasil_tes(self, ok, teks):
        self.b_tes.setEnabled(True)
        if ok:
            self._tampil_status(f"Terhubung. Model membaca gambar uji sebagai: \"{teks[:60]}\". Klik Simpan untuk memakai.")
        else:
            self._tampil_status(f"Gagal: {teks}", galat=True)


def folder_program() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[3]


def berkas_lisensi(nama: str) -> Path | None:
    for d in (folder_program(), Path(sys.executable).parent, Path(__file__).resolve().parents[1] / "aset"):
        p = d / nama
        if p.exists():
            return p
    return None


class HalTentang(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QPixmap
        from PySide6.QtWidgets import QStackedWidget, QWidget

        from ..lembar import ASET
        from .gaya import FONT_JUDUL, BarisPil

        self.v.addWidget(kepala_halaman("Tentang aplikasi"))
        self.pil = BarisPil()
        self.pil.isi([("tentang", "Tentang"), ("installer", "Pratinjau installer")], "tentang")
        self.v.addWidget(self.pil)
        self.tumpuk = QStackedWidget()
        self.pil.dipilih.connect(lambda k: self.tumpuk.setCurrentIndex(0 if k == "tentang" else 1))
        nama = ", ".join(PEMBUAT_ASLI[:-1]) + ", dan " + PEMBUAT_ASLI[-1]
        logo = QLabel()
        if (ASET / "ikon.png").exists():
            pm = QPixmap(str(ASET / "ikon.png")).scaled(104, 104, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(2)
            logo.setPixmap(pm)
        logo.setFixedSize(52, 52)
        judul = label(f"<span style='font-family:\"{FONT_JUDUL}\";font-size:24px;font-weight:700'>{NAMA_APLIKASI}"
                      f"</span><br><span style='color:#4B5565'>Versi {__version__} · Aplikasi gratis untuk guru SD"
                      "</span>", wrap=False)
        oleh = QFrame()
        oleh.setObjectName("kotakInfo")
        ov = QVBoxLayout(oleh)
        ov.setContentsMargins(16, 14, 16, 14)
        ov.setSpacing(8)
        ov.addWidget(label("<b style='letter-spacing:0.5px'>DIBUAT OLEH</b>", "kecil"))
        for n in PEMBUAT_ASLI:
            ov.addWidget(label(f"•   {n}"))
        ov.addStretch(1)
        lis = QFrame()
        lis.setObjectName("kotakInfo")
        lv = QVBoxLayout(lis)
        lv.setContentsMargins(16, 14, 16, 14)
        lv.setSpacing(8)
        lv.addWidget(label("<b style='letter-spacing:0.5px'>LISENSI</b>", "kecil"))
        teks_lis = label("GNU GPL versi 3 dengan syarat tambahan pasal 7(b). Boleh dipakai, disalin, diubah, dan "
                         "dibagikan ulang secara gratis.")
        teks_lis.setStyleSheet("line-height: 160%;")
        lv.addWidget(teks_lis)
        lv.addStretch(1)
        dua = QHBoxLayout()
        dua.setSpacing(16)
        dua.addWidget(oleh, 1)
        dua.addWidget(lis, 1)
        syarat = QFrame()
        syarat.setObjectName("peringatan")
        sv = QVBoxLayout(syarat)
        sv.setContentsMargins(16, 12, 16, 12)
        sv.addWidget(label(f"Syarat tambahan: nama pembuat ({', '.join(PEMBUAT_ASLI)}) di layar ini dan di berkas "
                           "LICENSE serta AUTHORS wajib dipertahankan pada setiap salinan atau versi yang diubah. Versi "
                           "yang diubah boleh menambahkan nama pengubah, tetapi tidak boleh menghapus atau mengganti "
                           "nama pembuat asli."))
        berkas = label("Berkas di folder program: <b>LICENSE</b> (teks GPL-3.0 dan syarat tambahan), <b>AUTHORS</b> "
                       "(daftar pembuat). Semua data diproses di komputer ini; data hanya keluar dari komputer bila "
                       "guru memilih penyedia AI online di Pengaturan AI.", "kecil")
        tb = QHBoxLayout()
        tb.addWidget(tombol("Buka berkas lisensi", self.lisensi))
        self.b_cek_versi = tombol("Cek versi baru", self.cek_versi)
        tb.addWidget(self.b_cek_versi)
        self.b_patch_lokal = tombol("Pasang patch (.zip)", self.pilih_patch_lokal)
        tb.addWidget(self.b_patch_lokal)
        tb.addStretch(1)
        self.pekerja_versi = None
        self.pekerja_patch = None
        self._rilis_terakhir: HasilCekVersi | None = None

        self.pesan_patch = Pesan()
        self.kemajuan_patch = QProgressBar()
        self.kemajuan_patch.setRange(0, 100)
        self.kemajuan_patch.setFixedHeight(8)
        self.kemajuan_patch.setTextVisible(False)
        self.kemajuan_patch.hide()
        self.b_pasang_patch = tombol("Unduh & pasang patch", self.mulai_unduh_patch, "utama")
        self.b_buka_rilis = tombol("Buka halaman rilis", self._buka_halaman_rilis, "tautan")
        self.panel_patch_aksi = baris(self.b_pasang_patch, self.b_buka_rilis, jarak=10)
        self.panel_patch_aksi.hide()

        k = kartu(
            baris(logo, judul, jarak=14), dua, syarat, berkas, tb,
            self.pesan_patch, self.kemajuan_patch, self.panel_patch_aksi,
            jarak=16, margin=24,
        )
        k.setMaximumWidth(860)
        h0 = QWidget()
        hl = QHBoxLayout(h0)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(k, 1)
        hl.addStretch(0)
        self.tumpuk.addWidget(h0)
        self.tumpuk.addWidget(self._pratinjau_installer(nama))
        self.v.addWidget(self.tumpuk)
        self.v.addStretch(1)

    def _pratinjau_installer(self, nama):
        """Pratinjau installer Windows (Inno Setup) interaktif 2 langkah, persis seperti mockup."""
        from PySide6.QtCore import Qt

        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        v.addWidget(label("Pratinjau installer Windows (Inno Setup). Installer Linux menampilkan teks yang sama.",
                          "subjudul"))
        jendela = QFrame()
        jendela.setStyleSheet("QFrame#jendelaInst { background: white; border: 1px solid #A9B4CC; border-radius: 8px; }")
        jendela.setObjectName("jendelaInst")
        jendela.setFixedWidth(640)
        jv = QVBoxLayout(jendela)
        jv.setContentsMargins(1, 1, 1, 1)
        jv.setSpacing(0)
        atas = QFrame()
        atas.setStyleSheet("background:#F3F3F3; border-bottom:1px solid #D0D5DD; border-top-left-radius:7px;"
                           "border-top-right-radius:7px;")
        ah = QHBoxLayout(atas)
        ah.setContentsMargins(12, 8, 12, 8)
        ah.addWidget(label(f"Pemasangan {NAMA_APLIKASI} {__version__}", wrap=False))
        ah.addStretch(1)
        ah.addWidget(label("–     □     ×", wrap=False))
        for l in atas.findChildren(QLabel):
            l.setStyleSheet("font-size:12px; border:none; background:transparent;")
        jv.addWidget(atas)
        badan = QHBoxLayout()
        badan.setSpacing(0)
        sisi = QFrame()
        sisi.setFixedWidth(160)
        sisi.setMinimumHeight(300)
        sisi.setStyleSheet("background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #0F1B3D, stop:1 #1D4ED8);"
                           "border-bottom-left-radius:7px;")
        sv = QVBoxLayout(sisi)
        sv.setContentsMargins(16, 16, 16, 16)
        sv.addStretch(1)
        nm = label(NAMA_APLIKASI)
        nm.setStyleSheet("color:white; font-weight:700; font-size:16px; background:transparent;")
        sv.addWidget(nm)
        badan.addWidget(sisi)
        kanan = QVBoxLayout()
        kanan.setContentsMargins(22, 20, 22, 16)
        kanan.setSpacing(10)

        self.inst_tumpuk = QStackedWidget()
        # Langkah 1: Selamat datang
        l1 = QWidget()
        v1 = QVBoxLayout(l1)
        v1.setContentsMargins(0, 0, 0, 0)
        v1.setSpacing(10)
        j1 = label("Selamat datang")
        j1.setStyleSheet("font-size:17px; font-weight:700;")
        v1.addWidget(j1)
        v1.addWidget(label(f"Program ini akan memasang <b>{NAMA_APLIKASI} {__version__}</b> di komputer Anda."))
        v1.addWidget(label(f"Dibuat oleh <b>{nama}</b>. Gratis untuk semua guru dan sekolah."))
        v1.addWidget(label("Tutup aplikasi lain sebelum melanjutkan. Klik Berikutnya untuk lanjut.", "subjudul"))
        v1.addStretch(1)
        self.inst_tumpuk.addWidget(l1)

        # Langkah 2: Perjanjian lisensi
        l2 = QWidget()
        v2 = QVBoxLayout(l2)
        v2.setContentsMargins(0, 0, 0, 0)
        v2.setSpacing(10)
        j2 = label("Perjanjian lisensi")
        j2.setStyleSheet("font-size:17px; font-weight:700;")
        v2.addWidget(j2)
        teks_perjanjian = QPlainTextEdit()
        teks_perjanjian.setReadOnly(True)
        teks_perjanjian.setFixedHeight(130)
        teks_perjanjian.setStyleSheet("font-family:monospace; font-size:11px; background:#FAFAFA; "
                                      "border:1px solid #D0D5DD; padding:8px;")
        teks_perjanjian.setPlainText(
            f"{NAMA_APLIKASI}\n"
            f"Hak cipta (C) 2026 {', '.join(PEMBUAT_ASLI)}\n\n"
            "Program ini perangkat lunak bebas: Anda boleh membagikan dan/atau mengubahnya menurut "
            "GNU General Public License versi 3.\n\n"
            f"Syarat tambahan (pasal 7b): nama pembuat {nama} wajib dipertahankan di layar Tentang "
            "serta di berkas LICENSE dan AUTHORS pada setiap salinan dan versi yang diubah.\n\n"
            "GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007 ..."
        )
        v2.addWidget(teks_perjanjian)
        rb = QRadioButton("Saya menerima perjanjian ini")
        rb.setChecked(True)
        v2.addWidget(rb)
        v2.addStretch(1)
        self.inst_tumpuk.addWidget(l2)

        kanan.addWidget(self.inst_tumpuk, 1)
        g = QFrame()
        g.setFixedHeight(1)
        g.setStyleSheet("background:#E3E8EF;")
        kanan.addWidget(g)
        tb = QHBoxLayout()
        tb.addStretch(1)
        self.b_inst_kembali = tombol("< Kembali", self._inst_kembali)
        self.b_inst_lanjut = tombol("Berikutnya >", self._inst_lanjut, "utama")
        self.b_inst_batal = tombol("Batal", self._inst_kembali)
        for b in (self.b_inst_kembali, self.b_inst_lanjut, self.b_inst_batal):
            b.setStyleSheet("padding:6px 16px; border-radius:4px; font-size:13px; font-weight:500;")
            tb.addWidget(b)
        self._perbarui_inst()
        kanan.addLayout(tb)
        badan.addLayout(kanan, 1)
        jv.addLayout(badan)
        v.addWidget(jendela)
        v.addStretch(1)
        return w

    def _perbarui_inst(self):
        langkah1 = self.inst_tumpuk.currentIndex() == 0
        self.b_inst_kembali.setEnabled(not langkah1)
        self.b_inst_lanjut.setText("Berikutnya >" if langkah1 else "Pasang")

    def _inst_kembali(self):
        self.inst_tumpuk.setCurrentIndex(0)
        self._perbarui_inst()

    def _inst_lanjut(self):
        if self.inst_tumpuk.currentIndex() == 0:
            self.inst_tumpuk.setCurrentIndex(1)
            self._perbarui_inst()
        else:
            info(self, "Pratinjau installer", "Ini hanya pratinjau tampilan installer Windows (Inno Setup).")

    def cek_versi(self):
        if (self.pekerja_versi and self.pekerja_versi.isRunning()) or (
            self.pekerja_patch and self.pekerja_patch.isRunning()
        ):
            return
        self.pesan_patch.sembunyi()
        self.panel_patch_aksi.hide()
        self.kemajuan_patch.hide()
        self.b_cek_versi.setEnabled(False)
        self.b_cek_versi.setText("Memeriksa…")
        self.pekerja_versi = PekerjaCekVersi()
        self.pekerja_versi.selesai.connect(self._hasil_cek_versi)
        self.pekerja_versi.start()

    def _hasil_cek_versi(self, hasil: HasilCekVersi):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        self.b_cek_versi.setEnabled(True)
        self.b_cek_versi.setText("Cek versi baru")
        self._rilis_terakhir = hasil
        if hasil.status == "ada_baru":
            if hasil.url_patch:
                uk = f" · {format_ukuran(hasil.ukuran_patch)}" if hasil.ukuran_patch else ""
                self.pesan_patch.tampil(
                    f"<b>Versi baru tersedia: {hasil.versi_baru}</b> (terpasang: v{__version__}).<br>"
                    f"Patch ringan siap dipasang: <code>{hasil.nama_patch}</code>{uk}. "
                    "Data identitas, siswa, mapel, dan nilai tidak akan berubah.",
                    "biru",
                )
                self.b_pasang_patch.setEnabled(True)
                self.b_pasang_patch.setText(f"Unduh & pasang patch ({hasil.versi_baru})")
                self.panel_patch_aksi.show()
            elif tanya(self, "Versi baru tersedia", hasil.pesan):
                QDesktopServices.openUrl(QUrl(hasil.url))
        elif hasil.status == "belum_rilis":
            if tanya(self, "Cek versi baru", hasil.pesan + "\n\nBuka halaman rilis GitHub di browser?"):
                QDesktopServices.openUrl(QUrl(hasil.url))
        elif hasil.status == "terbaru":
            info(self, "Cek versi baru", hasil.pesan)
        else:
            if tanya(self, "Cek versi baru", hasil.pesan + "\n\nBuka halaman rilis di browser?"):
                QDesktopServices.openUrl(QUrl(hasil.url or URL_RILIS))

    def _buka_halaman_rilis(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        url = (self._rilis_terakhir.url if self._rilis_terakhir else "") or URL_RILIS
        QDesktopServices.openUrl(QUrl(url))

    def mulai_unduh_patch(self):
        if not self._rilis_terakhir or not self._rilis_terakhir.url_patch:
            return
        if self.pekerja_patch and self.pekerja_patch.isRunning():
            return
        self.b_pasang_patch.setEnabled(False)
        self.b_cek_versi.setEnabled(False)
        self.b_patch_lokal.setEnabled(False)
        self.kemajuan_patch.setValue(0)
        self.kemajuan_patch.show()
        self.pesan_patch.tampil("Mengunduh berkas patch…", "biru")
        self.pekerja_patch = PekerjaUnduhPatch(
            self._rilis_terakhir.url_patch,
            self._rilis_terakhir.sha256_patch,
        )
        self.pekerja_patch.kemajuan.connect(self._kemajuan_patch)
        self.pekerja_patch.selesai.connect(self._selesai_unduh_patch)
        self.pekerja_patch.gagal.connect(self._gagal_unduh_patch)
        self.pekerja_patch.start()

    def _kemajuan_patch(self, pct: int, teks: str):
        self.kemajuan_patch.setValue(pct)
        self.pesan_patch.tampil(teks, "biru")

    def _gagal_unduh_patch(self, pesan: str):
        self.kemajuan_patch.hide()
        self.b_pasang_patch.setEnabled(True)
        self.b_cek_versi.setEnabled(True)
        self.b_patch_lokal.setEnabled(True)
        self.pesan_patch.tampil(f"Gagal mengunduh atau memverifikasi patch: {pesan}", "galat")

    def _selesai_unduh_patch(self, patch):
        self.kemajuan_patch.hide()
        self.b_pasang_patch.setEnabled(True)
        self.b_cek_versi.setEnabled(True)
        self.b_patch_lokal.setEnabled(True)
        self._konfirmasi_terapkan_patch(patch)

    def pilih_patch_lokal(self):
        if self.pekerja_patch and self.pekerja_patch.isRunning():
            return
        jalur, _ = QFileDialog.getOpenFileName(
            self, "Pilih file patch (.zip)", "", "Arsip patch (*.zip)"
        )
        if not jalur:
            return
        self.pasang_patch_lokal(Path(jalur))

    def pasang_patch_lokal(self, path_zip: Path) -> bool:
        try:
            patch = siapkan_patch_zip(path_zip)
        except Exception as e:  # noqa: BLE001
            self.pesan_patch.tampil(f"Berkas patch tidak valid: {e}", "galat")
            return False
        return self._konfirmasi_terapkan_patch(patch)

    def _konfirmasi_terapkan_patch(self, patch) -> bool:
        import shutil

        ket_versi = f" ke versi {patch.versi}" if patch.versi else ""
        konf = tanya(
            self,
            "Pasang patch pembaruan",
            f"Patch siap dipasang{ket_versi} ({len(patch.daftar_berkas)} berkas diperbarui).\n\n"
            "Aplikasi akan menutup sebentar untuk mengganti berkas program lalu terbuka kembali secara otomatis. "
            "Data identitas, siswa, mapel, dan nilai tetap aman.\n\nLanjutkan sekarang?",
        )
        if not konf:
            shutil.rmtree(patch.folder_staging, ignore_errors=True)
            self.pesan_patch.tampil("Pemasangan patch dibatalkan.", "awas")
            return False
        try:
            self.ctx.tutup_semua()
            jalankan_pasang_patch(patch)
        except Exception as e:  # noqa: BLE001
            shutil.rmtree(patch.folder_staging, ignore_errors=True)
            self.pesan_patch.tampil(f"Patch tidak dapat diterapkan: {e}", "galat")
            return False
        self.pesan_patch.tampil("Patch sedang dipasang… aplikasi akan dibuka ulang otomatis.", "ok")
        app = QApplication.instance()
        if app is not None:
            app.quit()
        return True

    def _buka(self, nama):
        p = berkas_lisensi(nama)
        if p:
            buka(p)
        else:
            info(self, nama, f"Berkas {nama} tidak ditemukan di folder program.")

    def lisensi(self):
        p = berkas_lisensi("LICENSE")
        if p:
            buka(p)
            return
        self._jendela_lisensi = QPlainTextEdit()
        self._jendela_lisensi.setWindowTitle("LICENSE")
        self._jendela_lisensi.resize(640, 480)
        self._jendela_lisensi.setReadOnly(True)
        self._jendela_lisensi.setPlainText("Berkas LICENSE tidak ditemukan di folder program.")
        self._jendela_lisensi.show()
