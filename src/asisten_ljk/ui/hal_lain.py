"""Halaman Pengaturan AI dan Tentang."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QComboBox, QFormLayout, QHBoxLayout, QLineEdit, QPlainTextEdit

from .. import NAMA_APLIKASI, PEMBUAT_ASLI, __version__
from ..ai import PENYEDIA
from .gaya import Pesan, buka, info, kartu, kepala_halaman, label, tombol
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
            self.pilih.addItem(p["nama"] if k == "none" else f"{p['nama']}  ·  {p['jenis']}", k)
        self.pilih.currentIndexChanged.connect(self._ganti)
        self.catatan = label("", "kecil")
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText("tempel API key di sini")
        self.alamat = QLineEdit()
        self.model = QLineEdit()
        self.ket_model = label("", "kecil")
        self.f = QFormLayout()
        self.f.addRow("Penyedia AI aktif", self.pilih)
        self.f.addRow("", self.catatan)
        self.f.addRow("API key", self.key)
        self.f.addRow("Alamat server", self.alamat)
        self.f.addRow("Model", self.model)
        self.f.addRow("", self.ket_model)
        self.privasi = Pesan()
        self.pesan = Pesan()
        tb = QHBoxLayout()
        self.b_tes = tombol("Tes koneksi", self.tes)
        tb.addWidget(self.b_tes)
        tb.addWidget(tombol("Simpan", self.simpan, "utama"))
        tb.addStretch(1)
        self.v.addWidget(kartu(self.f, self.privasi, tb, self.pesan))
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
        for w, tampil in ((self.key, p["key"]), (self.alamat, not tanpa), (self.model, not tanpa),
                          (self.ket_model, not tanpa)):
            w.setVisible(tampil)
            lbl = self.f.labelForField(w)
            if lbl:
                lbl.setVisible(tampil)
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
        teks = (f"<span style='font-size:22px;font-weight:700'>{NAMA_APLIKASI}</span><br>"
                f"Versi {__version__} · Aplikasi gratis untuk guru SD<br><br>"
                f"<b>DIBUAT OLEH</b><br>{'<br>'.join(PEMBUAT_ASLI)}<br><br>"
                "<b>LISENSI</b><br>GNU GPL versi 3 dengan syarat tambahan pasal 7(b). Boleh dipakai, disalin, diubah, "
                "dan dibagikan ulang secara gratis.<br><br>"
                f"Syarat tambahan: nama pembuat ({nama}) di layar ini dan di berkas LICENSE serta AUTHORS wajib "
                "dipertahankan pada setiap salinan atau versi yang diubah. Versi yang diubah boleh menambahkan nama "
                "pengubah, tetapi tidak boleh menghapus atau mengganti nama pembuat asli.<br><br>"
                "Semua lembar dibaca dan dinilai di komputer ini. Data hanya keluar dari komputer bila guru "
                "memilih penyedia AI online di Pengaturan AI.")
        tb = QHBoxLayout()
        tb.addWidget(tombol("Buka berkas lisensi", self.lisensi))
        tb.addWidget(tombol("Buka AUTHORS", lambda: self._buka("AUTHORS")))
        if URL_RILIS:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            tb.addWidget(tombol("Cek versi baru", lambda: QDesktopServices.openUrl(QUrl(URL_RILIS))))
        tb.addStretch(1)
        self.v.addWidget(kartu(label(teks), tb))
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
