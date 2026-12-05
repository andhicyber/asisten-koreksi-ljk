"""Halaman Pengaturan AI dan Tentang."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import (QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QVBoxLayout)

from .. import NAMA_APLIKASI, PEMBUAT_ASLI, __version__
from ..ai import PENYEDIA
from .gaya import Pesan, baris, buka, chip, info, kartu, kepala_halaman, kolom, label, tombol
from .hal_dasar import Halaman
from .pekerja import PekerjaTesAI

URL_RILIS = ""  # diisi setelah halaman unduhan resmi tersedia


class HalAI(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.v.addWidget(kepala_halaman(
            "Pengaturan AI", "AI hanya membaca tulisan tangan isian dan uraian di mode \"Semua (PG + AI)\". "
            "Hasilnya selalu usulan yang ditinjau guru. PG, No. Absen, dan tanda koreksi guru tetap dibaca tanpa AI."))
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
        self.model = QLineEdit()
        self.ket_model = label("", "kecil")
        for e in (self.key, self.alamat, self.model):
            e.setMinimumHeight(40)
        self.k_key = kolom("API key", self.key)
        self.k_alamat = kolom("Alamat server", self.alamat)
        self.k_model = kolom("Model", self.model)
        self.privasi = Pesan()
        self.pesan = Pesan()
        tb = QHBoxLayout()
        self.b_tes = tombol("Tes koneksi", self.tes)
        tb.addWidget(self.b_tes)
        tb.addWidget(tombol("Simpan", self.simpan, "utama"))
        tb.addStretch(1)
        k = kartu(kolom("Penyedia AI aktif", self.pilih), baris(self.chip), self.catatan, self.k_key, self.k_alamat,
                  self.k_model, self.ket_model, self.privasi, tb, self.pesan, jarak=12, margin=20)
        k.setMaximumWidth(720)
        self.v.addWidget(k)
        self.v.addStretch(1)
        self.pekerja = None

    def segarkan(self):
        a = self.ctx.peng.ai
        i = self.pilih.findData(a.get("penyedia", "none"))
        self.pilih.setCurrentIndex(max(0, i))
        self._ganti()
        self.pesan.sembunyi()

    def _id(self):
        return self.pilih.currentData()

    def _ganti(self):
        k = self._id()
        p = PENYEDIA[k]
        a = self.ctx.peng.ai
        self.catatan.setText(p["catatan"])
        self.key.setText(a.get("api_key", {}).get(k, ""))
        self.alamat.setText(a.get("alamat", {}).get(k) or p["alamat"])
        self.model.setText(a.get("model", {}).get(k) or p["model"])
        self.ket_model.setText(f"Pilih model yang bisa membaca gambar (vision). Nama model bisa dilihat di {p['situs']}."
                               if p["situs"] else "")
        tanpa = k == "none"
        self.chip.setText(p["nama"] if tanpa else f"{p['jenis']}")
        for w, tampil in ((self.k_key, p["key"]), (self.k_alamat, not tanpa), (self.k_model, not tanpa),
                          (self.ket_model, not tanpa)):
            w.setVisible(tampil)
        self.b_tes.setEnabled(not tanpa)
        if not tanpa and not p["lokal"]:
            self.privasi.tampil("Penyedia online: potongan gambar kotak jawaban (tanpa nama dan No. Absen) dikirim "
                                "ke server penyedia di internet. Pastikan sekolah dan orang tua setuju. Penyedia lokal "
                                "(Ollama, LM Studio) tidak mengirim apa pun ke luar komputer.", "awas")
        else:
            self.privasi.sembunyi()

    def _isi_pengaturan(self, a: dict):
        k = self._id()
        a["penyedia"] = k
        a.setdefault("api_key", {})[k] = self.key.text().strip()
        a.setdefault("alamat", {})[k] = self.alamat.text().strip()
        a.setdefault("model", {})[k] = self.model.text().strip()
        return a

    def simpan(self):
        self._isi_pengaturan(self.ctx.peng.ai)
        self.ctx.peng.simpan()
        k = self._id()
        if k == "none":
            self.pesan.tampil("Tersimpan. Aplikasi menilai tanpa AI; mode \"Semua (PG + AI)\" dimatikan.")
        else:
            self.pesan.tampil(f"Tersimpan. Mode \"Semua\" sekarang memakai {PENYEDIA[k]['nama']}.")
        self.ctx.berubah.emit()

    def tes(self):
        import copy

        a = self._isi_pengaturan(copy.deepcopy(self.ctx.peng.ai))
        self.b_tes.setEnabled(False)
        self.pesan.tampil("Menghubungi AI...", "awas")
        self.pekerja = PekerjaTesAI(a)
        self.pekerja.selesai.connect(self._hasil_tes)
        self.pekerja.start()

    def _hasil_tes(self, ok, teks):
        self.b_tes.setEnabled(True)
        if ok:
            self.pesan.tampil(f"Terhubung. Model membaca gambar uji sebagai: \"{teks[:60]}\". Klik Simpan untuk memakai.")
        else:
            self.pesan.tampil(f"Gagal: {teks}", "galat")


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
        self.v.addWidget(kepala_halaman("Tentang aplikasi"))
        nama = ", ".join(PEMBUAT_ASLI[:-1]) + ", dan " + PEMBUAT_ASLI[-1]
        logo = QLabel()
        from ..lembar import ASET

        if (ASET / "ikon.png").exists():
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QPixmap

            logo.setPixmap(QPixmap(str(ASET / "ikon.png")).scaled(52, 52, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        judul = label(f"<span style='font-size:22px;font-weight:700'>{NAMA_APLIKASI}</span><br>"
                      f"<span style='color:#4B5565'>Versi {__version__} · Aplikasi gratis untuk guru SD</span>", wrap=False)
        oleh = QFrame()
        oleh.setObjectName("kotakInfo")
        ov = QVBoxLayout(oleh)
        ov.setContentsMargins(16, 14, 16, 14)
        ov.addWidget(label("<b>DIBUAT OLEH</b>", "kecil"))
        ov.addWidget(label("<ul style='margin:0; -qt-list-indent:1'>" +
                           "".join(f"<li>{n}</li>" for n in PEMBUAT_ASLI) + "</ul>"))
        lis = QFrame()
        lis.setObjectName("kotakInfo")
        lv = QVBoxLayout(lis)
        lv.setContentsMargins(16, 14, 16, 14)
        lv.addWidget(label("<b>LISENSI</b>", "kecil"))
        lv.addWidget(label("GNU GPL versi 3 dengan syarat tambahan pasal 7(b). Boleh dipakai, disalin, diubah, dan "
                           "dibagikan ulang secara gratis."))
        lv.addStretch(1)
        dua = QHBoxLayout()
        dua.setSpacing(16)
        dua.addWidget(oleh, 1)
        dua.addWidget(lis, 1)
        syarat = QFrame()
        syarat.setObjectName("peringatan")
        sv = QVBoxLayout(syarat)
        sv.setContentsMargins(16, 12, 16, 12)
        sv.addWidget(label(f"Syarat tambahan: nama pembuat ({nama}) di layar ini dan di berkas LICENSE serta AUTHORS "
                           "wajib dipertahankan pada setiap salinan atau versi yang diubah. Versi yang diubah boleh "
                           "menambahkan nama pengubah, tetapi tidak boleh menghapus atau mengganti nama pembuat asli."))
        berkas = label("Berkas di folder program: <b>LICENSE</b> (teks GPL-3.0 dan syarat tambahan), <b>AUTHORS</b> "
                       "(daftar pembuat). Semua lembar dibaca dan dinilai di komputer ini; data hanya keluar dari "
                       "komputer bila guru memilih penyedia AI online di Pengaturan AI.", "kecil")
        tb = QHBoxLayout()
        tb.addWidget(tombol("Buka berkas lisensi", self.lisensi))
        tb.addWidget(tombol("Buka AUTHORS", lambda: self._buka("AUTHORS")))
        if URL_RILIS:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            tb.addWidget(tombol("Cek versi baru", lambda: QDesktopServices.openUrl(QUrl(URL_RILIS))))
        tb.addStretch(1)
        k = kartu(baris(logo, judul, jarak=14), dua, syarat, berkas, tb, jarak=16, margin=24)
        k.setMaximumWidth(860)
        self.v.addWidget(k)
        self.v.addStretch(1)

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
        t = QPlainTextEdit()
        t.setReadOnly(True)
        t.setPlainText("Berkas LICENSE tidak ditemukan di folder program.")
        t.show()
