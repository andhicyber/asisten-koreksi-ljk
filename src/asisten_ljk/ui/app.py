"""Jendela utama: menu samping (sesuai mockup) + halaman."""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QScrollArea,
                               QStackedWidget, QVBoxLayout, QWidget)

from .. import NAMA_APLIKASI, PEMBUAT_ASLI, __version__
from ..ai import PENYEDIA
from ..lembar import ASET
from ..nilai import hitung
from .gaya import QSS, label, pasang_font, pasang_palet_terang
from .hal_dasar import HalBeranda, HalIdentitas, HalSiswa
from .hal_lain import HalAI, HalTentang
from .hal_lembar import HalKunci, HalLembar
from .hal_nilai import HalNilai, HalRekap
from .hal_soal import HalSoal
from .hal_validasi import HalAbsen, HalKembar, HalPeriksa, HalValidasi
from .konteks import Konteks

MENU = [
    ("beranda", "Beranda", HalBeranda),
    ("identitas", "Identitas", HalIdentitas),
    ("siswa", "Siswa", HalSiswa),
    ("ljk_grup", "LJK", None),
    ("upload_soal", "Upload soal", HalSoal),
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
ANAK_LJK = ("upload_soal", "lembar", "kunci", "nilai")
ANAK_VALIDASI = ("periksa", "kembar", "validasi", "absen")
GRUP = {
    "ljk_grup": ANAK_LJK,
    "validasi_grup": ANAK_VALIDASI,
}


class TombolMenu(QPushButton):
    """Butir menu samping: [titik] teks ... [lencana | panah], sesuai mockup."""

    def __init__(self, teks: str, anak: bool = False, grup: bool = False):
        super().__init__()
        self.setObjectName("submenu" if anak else "menu")
        self.setCheckable(not grup)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(0)
        sp = self.sizePolicy()
        sp.setHorizontalPolicy(sp.Policy.Ignored)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        h = QHBoxLayout(self)
        h.setContentsMargins(26 if anak else 12, 8, 12, 8)
        h.setSpacing(8)
        self.titik = None
        if anak:
            self.titik = QLabel()
            self.titik.setObjectName("titikMenu")
            self.titik.setFixedSize(5, 5)
            h.addWidget(self.titik, 0, Qt.AlignVCenter)
        self.teks = QLabel(teks)
        self.teks.setObjectName("teksMenu")
        self.teks.setProperty("anak", "true" if anak else "false")
        self.teks.setWordWrap(True)
        h.addWidget(self.teks, 1)
        self.lencana = QLabel("")
        self.lencana.setObjectName("lencana")
        self.lencana.hide()
        h.addWidget(self.lencana, 0, Qt.AlignVCenter)
        self.panah = None
        if grup:
            self.panah = QLabel("⌃")
            self.panah.setObjectName("teksMenu")
            h.addWidget(self.panah, 0, Qt.AlignVCenter)
        for w in (self.titik, self.teks, self.lencana, self.panah):
            if w is not None:
                w.setAttribute(Qt.WA_TransparentForMouseEvents)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return max(self.minimumHeight(), 33 if self.objectName() == "submenu" else 38,
                   self.layout().totalHeightForWidth(w))

    def sizeHint(self):
        from PySide6.QtCore import QSize

        w = self.width() if self.width() > 40 else 196
        return QSize(w, self.heightForWidth(w))

    def set_aktif(self, aktif: bool):
        if self.isCheckable():
            self.setChecked(aktif)
        else:
            self.setStyleSheet(f"QPushButton#menu {{ background:{'#1D4ED8' if aktif else 'transparent'}; }}")
        for w in (self.titik, self.teks, self.panah):
            if w is not None:
                w.setProperty("aktif", "true" if aktif else "false")
                w.style().unpolish(w)
                w.style().polish(w)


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
        sisi.setFixedWidth(232)
        sv = QVBoxLayout(sisi)
        sv.setContentsMargins(14, 24, 14, 16)
        sv.setSpacing(4)
        kepala = QHBoxLayout()
        kepala.setContentsMargins(8, 0, 8, 6)
        kepala.setSpacing(10)
        logo = QLabel()
        if (ASET / "ikon.png").exists():
            pm = QPixmap(str(ASET / "ikon.png")).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(2)
            logo.setPixmap(pm)
        logo.setFixedSize(32, 32)
        kepala.addWidget(logo, 0, Qt.AlignVCenter)
        nm = QLabel(NAMA_APLIKASI)
        nm.setObjectName("namaApp")
        nm.setWordWrap(True)
        kepala.addWidget(nm, 1)
        sv.addLayout(kepala)
        self.sub_app = QLabel("")
        self.sub_app.setObjectName("subApp")
        self.sub_app.setWordWrap(True)
        self.sub_app.setContentsMargins(8, 0, 8, 14)
        sv.addWidget(self.sub_app)
        self.terlipat_grup: dict[str, bool] = {gid: False for gid in GRUP}
        self.b_grup_map: dict[str, TombolMenu] = {}
        self.tumpuk = QStackedWidget()
        self.halaman: dict[str, QWidget] = {}
        self.tombol: dict[str, TombolMenu] = {}
        self.lencana: dict[str, QLabel] = {}
        semua_anak = {k for daftar in GRUP.values() for k in daftar}

        wadah_menu = QWidget()
        wadah_menu.setObjectName("wadahMenu")
        mv = QVBoxLayout(wadah_menu)
        mv.setContentsMargins(0, 0, 0, 0)
        mv.setSpacing(2)

        for kunci, teks, kelas in MENU:
            if kelas is None:
                b = TombolMenu(teks, anak=False, grup=True)
                b.clicked.connect(lambda _=False, gid=kunci: self._lipat(gid))
                self.b_grup_map[kunci] = b
                mv.addWidget(b)
                continue
            anak = kunci in semua_anak
            b = TombolMenu(teks, anak=anak)
            b.clicked.connect(lambda _=False, k=kunci: self.ke(k))
            mv.addWidget(b)
            if kunci in ANAK_VALIDASI:
                self.lencana[kunci] = b.lencana
            self.tombol[kunci] = b
            hal = kelas(ctx)
            hal.ke.connect(self.ke)
            self.halaman[kunci] = hal
            self.tumpuk.addWidget(hal)
        mv.addStretch(1)
        self.b_grup = self.b_grup_map["validasi_grup"]

        gulir_menu = QScrollArea()
        gulir_menu.setObjectName("gulirMenu")
        gulir_menu.setWidgetResizable(True)
        gulir_menu.setFrameShape(QFrame.NoFrame)
        gulir_menu.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        gulir_menu.setWidget(wadah_menu)
        sv.addWidget(gulir_menu, 1)

        self.tentang = HalTentang(ctx)
        self.tumpuk.addWidget(self.tentang)
        self.halaman["tentang"] = self.tentang
        self.status_ai = QLabel("")
        self.status_ai.setObjectName("subApp")
        self.status_ai.setWordWrap(True)
        self.status_ai.setContentsMargins(8, 0, 8, 8)
        sv.addWidget(self.status_ai)
        garis = QFrame()
        garis.setFixedHeight(1)
        garis.setStyleSheet("background:#24335F; margin: 0 8px;")
        sv.addWidget(garis)
        sv.addSpacing(6)
        versi = ".".join(__version__.split(".")[:2])
        self.kaki = QPushButton()
        self.kaki.setObjectName("kakiSisi")
        self.kaki.setCheckable(True)
        self.kaki.setCursor(Qt.PointingHandCursor)
        kl = QVBoxLayout(self.kaki)
        kl.setContentsMargins(8, 8, 8, 8)
        kl.setSpacing(2)
        k1 = QLabel(f"<b style='color:white'>{NAMA_APLIKASI} v{versi}</b>")
        k1.setStyleSheet("font-size:12px;")
        k2 = QLabel(f"oleh {', '.join(PEMBUAT_ASLI)} · Tentang")
        k2.setStyleSheet("font-size:12px;")
        for l in (k1, k2):
            l.setAttribute(Qt.WA_TransparentForMouseEvents)
            kl.addWidget(l)
        self.kaki.setMinimumHeight(52)
        self.kaki.clicked.connect(lambda: self.ke("tentang"))
        sv.addWidget(self.kaki)
        h.addWidget(sisi)
        h.addWidget(self.tumpuk, 1)
        self.setCentralWidget(akar)
        ctx.berubah.connect(self._perbarui)
        self._perbarui()
        self.ke("beranda")

    @property
    def terlipat(self) -> bool:
        return self.terlipat_grup["validasi_grup"]

    def _lipat(self, grup_id: str = "validasi_grup"):
        status = not self.terlipat_grup[grup_id]
        self.terlipat_grup[grup_id] = status
        for k in GRUP[grup_id]:
            self.tombol[k].setVisible(not status)
        self.b_grup_map[grup_id].panah.setText("⌄" if status else "⌃")
        self._perbarui_lencana()

    def ke(self, kunci: str):
        hal = self.halaman.get(kunci)
        if hal is None:
            return
        for k, b in self.tombol.items():
            b.set_aktif(k == kunci)
        self.kaki.setChecked(kunci == "tentang")
        self.aktif = kunci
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
        total = sum(hitungan.values())
        g = self.b_grup_map["validasi_grup"]
        g.lencana.setText(str(total))
        g.lencana.setVisible(self.terlipat_grup["validasi_grup"] and total > 0)
        aktif = getattr(self, "aktif", "")
        for gid, daftar_anak in GRUP.items():
            self.b_grup_map[gid].set_aktif(self.terlipat_grup[gid] and aktif in daftar_anak)

    def closeEvent(self, e):
        self.ctx.tutup_semua()
        super().closeEvent(e)


def main(argv=None) -> int:
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(NAMA_APLIKASI)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    pasang_palet_terang(app)
    from PySide6.QtCore import QLocale

    QLocale.setDefault(QLocale(QLocale.Indonesian, QLocale.Indonesia))
    pasang_font(app)
    app.setStyleSheet(QSS)
    ikon = ASET / "ikon.png"
    if ikon.exists():
        app.setWindowIcon(QIcon(str(ikon)))
    ctx = Konteks()
    w = Jendela(ctx)
    w.show()
    return app.exec()


__all__ = ["main", "label"]
