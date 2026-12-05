"""Jendela utama: menu samping (sesuai mockup) + halaman."""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import NAMA_APLIKASI, PEMBUAT_ASLI, __version__
from ..ai import PENYEDIA
from ..lembar import ASET
from ..nilai import hitung
from .gaya import QSS, label
from .hal_dasar import HalBeranda, HalIdentitas, HalSiswa
from .hal_lain import HalAI, HalTentang
from .hal_lembar import HalKunci, HalLembar
from .hal_nilai import HalNilai, HalRekap
from .hal_validasi import HalAbsen, HalKembar, HalPeriksa, HalValidasi
from .konteks import Konteks

MENU = [
    ("beranda", "Beranda", HalBeranda),
    ("identitas", "Identitas", HalIdentitas),
    ("siswa", "Siswa", HalSiswa),
    ("lembar", "Buat lembar jawab", HalLembar),
    ("kunci", "Kunci jawaban", HalKunci),
    ("nilai", "Nilai lembar baru", HalNilai),
    ("validasi_grup", "Butuh Validasi", None),
    ("periksa", "Periksa jawaban", HalPeriksa),
    ("kembar", "Pilih lembar kembar", HalKembar),
    ("validasi", "Validasi tanpa koreksi", HalValidasi),
    ("absen", "Perbaiki No. Absen", HalAbsen),
    ("rekap", "Rekap & Excel", HalRekap),
    ("ai", "Pengaturan AI", HalAI),
]
ANAK_VALIDASI = ("periksa", "kembar", "validasi", "absen")


class Jendela(QMainWindow):
    def __init__(self, ctx: Konteks):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(NAMA_APLIKASI)
        ikon = ASET / "ikon.png"
        if ikon.exists():
            self.setWindowIcon(QIcon(str(ikon)))
        self.resize(1320, 860)
        akar = QWidget()
        h = QHBoxLayout(akar)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        # -- menu samping --
        sisi = QFrame()
        sisi.setObjectName("sisi")
        sisi.setFixedWidth(250)
        sv = QVBoxLayout(sisi)
        sv.setContentsMargins(14, 20, 14, 16)
        sv.setSpacing(4)
        kepala = QHBoxLayout()
        kepala.setSpacing(10)
        logo = QLabel()
        if (ASET / "ikon.png").exists():
            from PySide6.QtGui import QPixmap

            logo.setPixmap(QPixmap(str(ASET / "ikon.png")).scaled(30, 30, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo.setFixedSize(30, 30)
        kepala.addWidget(logo, 0, Qt.AlignTop)
        nm = QLabel(NAMA_APLIKASI)
        nm.setObjectName("namaApp")
        nm.setWordWrap(True)
        kepala.addWidget(nm, 1)
        sv.addLayout(kepala)
        self.sub_app = QLabel("")
        self.sub_app.setWordWrap(True)
        self.sub_app.setStyleSheet("font-size:12px; margin-bottom:14px;")
        sv.addWidget(self.sub_app)
        self.tumpuk = QStackedWidget()
        self.halaman: dict[str, QWidget] = {}
        self.tombol: dict[str, QPushButton] = {}
        self.lencana: dict[str, QLabel] = {}
        for kunci, teks, kelas in MENU:
            if kelas is None:
                b = QPushButton(teks + "   ⌃")
                b.setObjectName("menu")
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(self._lipat)
                self.b_grup = b
                sv.addWidget(b)
                continue
            anak = kunci in ANAK_VALIDASI
            b = QPushButton(("•  " if anak else "") + teks.replace("&", "&&"))
            b.setObjectName("submenu" if anak else "menu")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=kunci: self.ke(k))
            if anak:
                baris = QWidget()
                bl = QHBoxLayout(baris)
                bl.setContentsMargins(0, 0, 6, 0)
                bl.addWidget(b, 1)
                lc = QLabel("")
                lc.setObjectName("lencana")
                lc.hide()
                bl.addWidget(lc)
                self.lencana[kunci] = lc
                sv.addWidget(baris)
                b._baris = baris
            else:
                sv.addWidget(b)
            self.tombol[kunci] = b
            hal = kelas(ctx)
            hal.ke.connect(self.ke)
            self.halaman[kunci] = hal
            self.tumpuk.addWidget(hal)
        self.tentang = HalTentang(ctx)
        self.tumpuk.addWidget(self.tentang)
        self.halaman["tentang"] = self.tentang
        sv.addStretch(1)
        self.status_ai = QLabel("")
        self.status_ai.setStyleSheet("font-size:12px;")
        sv.addWidget(self.status_ai)
        garis = QFrame()
        garis.setFixedHeight(1)
        garis.setStyleSheet("background:#24335F;")
        sv.addWidget(garis)
        kaki = QLabel(f"<b style='color:white'>{NAMA_APLIKASI} v{__version__}</b><br>"
                      f"oleh {', '.join(PEMBUAT_ASLI)} · <a href='#' style='color:#C9D2E6;text-decoration:none'>Tentang</a>")
        kaki.setWordWrap(True)
        kaki.setStyleSheet("font-size:12px;")
        kaki.linkActivated.connect(lambda _: self.ke("tentang"))
        sv.addWidget(kaki)
        h.addWidget(sisi)
        h.addWidget(self.tumpuk, 1)
        self.setCentralWidget(akar)
        self.terlipat = False
        ctx.berubah.connect(self._perbarui)
        self._perbarui()
        self.ke("beranda" if ctx.identitas_lengkap() else "identitas")

    def _lipat(self):
        self.terlipat = not self.terlipat
        for k in ANAK_VALIDASI:
            self.tombol[k]._baris.setVisible(not self.terlipat)
        self.b_grup.setText("Butuh Validasi   " + ("⌄" if self.terlipat else "⌃"))

    def ke(self, kunci: str):
        hal = self.halaman.get(kunci)
        if hal is None:
            return
        for k, b in self.tombol.items():
            b.setChecked(k == kunci)
        self.tumpuk.setCurrentWidget(hal)
        hal.segarkan()
        self._perbarui_lencana()

    def _perbarui(self):
        i = self.ctx.peng.identitas
        self.sub_app.setText(f"Kelas {i.get('kelas') or '-'} · {i.get('semester', '')} TP {i.get('tahun_pelajaran') or '-'}")
        p = self.ctx.peng.ai.get("penyedia", "none")
        self.status_ai.setText(f"AI tulisan tangan: {PENYEDIA.get(p, PENYEDIA['none'])['nama']}")
        self._perbarui_lencana()

    def _perbarui_lencana(self):
        hitungan = {k: 0 for k in ANAK_VALIDASI}
        for m in self.ctx.daftar_mapel():
            try:
                r = hitung(self.ctx.ujian(m))
            except Exception:  # noqa: BLE001
                continue
            hitungan["periksa"] += len(r.cek)
            hitungan["kembar"] += len(r.kembar)
            hitungan["validasi"] += len(set(r.tanpa_koreksi))
            hitungan["absen"] += len(r.absen_ragu)
        for k, lc in self.lencana.items():
            lc.setText(str(hitungan[k]))
            lc.setVisible(hitungan[k] > 0)

    def closeEvent(self, e):
        self.ctx.tutup_semua()
        super().closeEvent(e)


def main(argv=None) -> int:
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(NAMA_APLIKASI)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    from PySide6.QtCore import QLocale

    QLocale.setDefault(QLocale(QLocale.Indonesian, QLocale.Indonesia))
    app.setStyleSheet(QSS)
    ikon = ASET / "ikon.png"
    if ikon.exists():
        app.setWindowIcon(QIcon(str(ikon)))
    ctx = Konteks()
    w = Jendela(ctx)
    w.show()
    return app.exec()


__all__ = ["main", "label"]
