"""Gaya tampilan (mengikuti mockup) dan komponen kecil yang dipakai ulang."""
from __future__ import annotations

import re

import numpy as np
from PySide6.QtCore import QPoint, QRect, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QLayout, QMessageBox, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

BIRU = "#1D4ED8"
NAVY = "#0F1B3D"
LATAR = "#F4F6FA"
GARIS = "#E3E8EF"
TEKS = "#141A26"
TEKS2 = "#4B5565"

ZOOM_MIN = 80
ZOOM_MAKS = 160
ZOOM_LANGKAH = 10
ZOOM_BAWAAN = 100
_ZOOM_PERSEN = ZOOM_BAWAAN
_FONT_TERPASANG = False
_RE_PX = re.compile(r"(-?\d+(?:\.\d+)?)px\b")
_RE_HTML_FS = re.compile(r"(font-size\s*:\s*)(\d+(?:\.\d+)?)px\b", re.IGNORECASE)

from ..lembar import ASET as _ASET

PANAH = (_ASET / "panah_bawah.png").as_posix()
FONT_JUDUL = "Space Grotesk"

# Widget yang sedang menunggu deleteLater(). Rujukan Python ditahan di sini supaya garbage collector tidak
# menghapus objek C++-nya lebih awal (mis. tombol yang sedang diklik saat tampilannya dibangun ulang), penyebab
# crash "access violation" di pyside6.abi3.dll.
_MENUNGGU_HAPUS: dict[int, QWidget] = {}


def buang_widget(w: QWidget) -> None:
    """Lepaskan widget dari tampilan lalu hapus dengan aman sesudah event yang sedang berjalan selesai."""
    k = id(w)
    _MENUNGGU_HAPUS[k] = w
    w.destroyed.connect(lambda *_a, k=k: _MENUNGGU_HAPUS.pop(k, None))
    w.hide()
    w.setParent(None)
    w.deleteLater()


def zoom_persen() -> int:
    return _ZOOM_PERSEN


def skala_zoom() -> float:
    return _ZOOM_PERSEN / 100.0


def atur_zoom_persen(persen: int) -> int:
    global _ZOOM_PERSEN
    _ZOOM_PERSEN = max(ZOOM_MIN, min(ZOOM_MAKS, int(round(persen))))
    return _ZOOM_PERSEN


def skalakan_qss(qss: str, skala: float) -> str:
    """Skalakan seluruh nilai `...px` di dalam stylesheet QSS secara proporsional."""
    if not qss or abs(skala - 1.0) < 1e-6:
        return qss

    def _ganti(m: re.Match) -> str:
        val = float(m.group(1))
        if val == 0:
            return "0px"
        if 0 < val <= 1.0:
            return "2px" if skala >= 1.4 else "1px"
        if 1.0 < val <= 1.5:
            bulat = max(1.0, round(val * skala * 2) / 2)
            return f"{bulat:g}px"
        n = round(val * skala)
        return f"{max(1, n) if val > 0 else min(-1, n)}px"

    return _RE_PX.sub(_ganti, qss)


def ikon_sidebar(tutup: bool, warna: str = "#E2E8F0") -> QIcon:
    """Ikon panel tutup/buka sidebar (sama dengan ikon SVG di mockup, HiDPI 2x)."""
    pm = QPixmap(32, 32)
    pm.setDevicePixelRatio(2.0)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(warna), 1.4)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.drawRoundedRect(1.5, 2.5, 13.0, 11.0, 2.0, 2.0)
    p.drawLine(6, 3, 6, 13)
    if tutup:
        p.drawLine(11, 6, 9, 8)
        p.drawLine(9, 8, 11, 10)
    else:
        p.drawLine(9, 6, 11, 8)
        p.drawLine(11, 8, 9, 10)
    p.end()
    return QIcon(pm)


def pasang_font(app, skala: float = 1.0) -> None:
    """Pasang font mockup (Inter untuk teks, Space Grotesk untuk judul) dari folder aset.

    Font ikut dibawa aplikasi agar tampilan sama di Windows dan Linux walau font itu tidak terpasang."""
    global _FONT_TERPASANG
    from PySide6.QtGui import QFont, QFontDatabase

    if not _FONT_TERPASANG:
        for nama in ("Inter-Regular.otf", "Inter-Medium.otf", "Inter-SemiBold.otf", "Inter-Bold.otf",
                     "SpaceGrotesk-Medium.ttf", "SpaceGrotesk-Bold.ttf"):
            f = _ASET / nama
            if f.exists():
                QFontDatabase.addApplicationFont(str(f))
        _FONT_TERPASANG = True
    font = QFont("Inter")
    font.setPixelSize(max(10, round(14 * skala)))
    font.setHintingPreference(QFont.PreferNoHinting)
    app.setFont(font)


def pasang_palet_terang(app) -> None:
    """Kunci palet terang agar dropdown/dialog tidak menjadi hitam saat Windows memakai Dark Mode."""
    from PySide6.QtGui import QColor, QPalette

    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(LATAR))
    pal.setColor(QPalette.WindowText, QColor(TEKS))
    pal.setColor(QPalette.Base, QColor("#FFFFFF"))
    pal.setColor(QPalette.AlternateBase, QColor("#F8FAFC"))
    pal.setColor(QPalette.ToolTipBase, QColor("#FFFFFF"))
    pal.setColor(QPalette.ToolTipText, QColor(TEKS))
    pal.setColor(QPalette.Text, QColor(TEKS))
    pal.setColor(QPalette.Button, QColor("#FFFFFF"))
    pal.setColor(QPalette.ButtonText, QColor(TEKS))
    pal.setColor(QPalette.Highlight, QColor("#E8EEFC"))
    pal.setColor(QPalette.HighlightedText, QColor(BIRU))
    pal.setColor(QPalette.PlaceholderText, QColor("#94A3B8"))
    app.setPalette(pal)

QSS = f"""
QMainWindow, QWidget#isi {{ background: {LATAR}; }}
QWidget {{ font-family: "Inter"; font-size: 14px; color: {TEKS}; }}
QFrame#sisi {{ background: {NAVY}; }}
QScrollArea#gulirMenu, QWidget#wadahMenu, QScrollArea#gulirMenu > QWidget#qt_scrollarea_viewport {{ background: transparent; border: none; }}
QScrollArea#gulirMenu QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 0; }}
QScrollArea#gulirMenu QScrollBar::handle:vertical {{ background: #2D3E6E; border-radius: 3px; min-height: 24px; }}
QScrollArea#gulirMenu QScrollBar::add-line:vertical, QScrollArea#gulirMenu QScrollBar::sub-line:vertical {{ height: 0; }}
QFrame#sisi QLabel {{ color: #C9D2E6; background: transparent; }}
QFrame#sisi QLabel#subApp {{ color: #A9B4CC; font-size: 12px; }}
QLabel#namaApp {{ color: white; font-family: "{FONT_JUDUL}"; font-size: 18px; font-weight: 700; }}
QPushButton#menu, QPushButton#submenu {{ text-align: left; padding: 0; border: none; border-radius: 10px;
    background: transparent; min-height: 38px; }}
QPushButton#submenu {{ min-height: 33px; }}
QPushButton#menu:hover, QPushButton#submenu:hover {{ background: #1B2A55; }}
QPushButton#menu:checked, QPushButton#submenu:checked {{ background: {BIRU}; }}
QFrame#sisi QLabel#teksMenu {{ color: #C9D2E6; font-size: 14px; font-weight: 500; }}
QFrame#sisi QLabel#teksMenu[anak="true"] {{ font-size: 13px; }}
QFrame#sisi QLabel#teksMenu[aktif="true"] {{ color: white; }}
QFrame#sisi QLabel#titikMenu {{ background: #C9D2E6; border-radius: 2px; }}
QFrame#sisi QLabel#titikMenu[aktif="true"] {{ background: white; }}
QPushButton#kakiSisi {{ border: none; border-radius: 8px; background: transparent; padding: 0; text-align: left; }}
QPushButton#kakiSisi:hover, QPushButton#kakiSisi:checked {{ background: #1B2A55; }}
QLabel#judul {{ font-family: "{FONT_JUDUL}"; font-size: 28px; font-weight: 700; }}
QLabel#judulKartu {{ font-size: 15px; font-weight: 700; }}
QLabel#judulGrotesk {{ font-family: "{FONT_JUDUL}"; font-size: 15px; font-weight: 700; }}
QLabel#angkaBesar {{ font-family: "{FONT_JUDUL}"; font-size: 28px; font-weight: 700; }}
QLabel#labelKolom {{ color: {TEKS2}; font-size: 13px; }}
QLabel#kotakAbu {{ background: #F4F6FA; border-radius: 8px; padding: 10px; }}
QLabel#chipOranye {{ background: #FFF7ED; color: #9A3412; border-radius: 10px; padding: 3px 10px; font-size: 12px; font-weight: 700; }}
QLabel#chipKuning {{ background: #FEF3C7; color: #92400E; border-radius: 10px; padding: 3px 10px; font-size: 12px; font-weight: 600; }}
QLabel#chipHijau {{ background: #E7F6EC; color: #166534; border-radius: 10px; padding: 3px 10px; font-size: 12px; font-weight: 700; }}
QLabel#chipBiru {{ background: #E8EEFC; color: #1E3A8A; border-radius: 10px; padding: 3px 10px; font-size: 12px; font-weight: 700; }}
QLabel#chipAbu {{ background: #EEF1F5; color: #4B5565; border-radius: 10px; padding: 3px 10px; font-size: 12px; font-weight: 700; }}
QFrame#kartuPilih {{ background: white; border: 1.5px solid {GARIS}; border-radius: 12px; }}
QFrame#kartuPilih[aktif="true"] {{ background: #E8EEFC; border: 1.5px solid {BIRU}; }}
QFrame#peringatan {{ background: #FFFBEB; border: none; border-left: 3px solid #F59E0B; border-radius: 4px; }}
QFrame#kotakInfo {{ background: #F4F6FA; border: none; border-radius: 10px; }}
QFrame#bannerBiru {{ background: #E8EEFC; border: none; border-radius: 10px; }}
QFrame#bannerOranye {{ background: #FFF7ED; border: 1px solid #F5C6A5; border-radius: 12px; }}
QFrame#bannerMerah {{ background: #FEF3F2; border: 1px solid #FECDCA; border-radius: 10px; }}
QFrame#bannerHijau {{ background: #E7F6EC; border: none; border-radius: 12px; }}
QFrame#bannerAbu {{ background: #F2F4F7; border: none; border-radius: 12px; }}
QFrame#kotakForm {{ background: #F8FAFC; border: 1px solid {GARIS}; border-radius: 10px; }}
QFrame#pratinjau {{ background: #E6EAF0; border: none; border-radius: 14px; }}
QPushButton#barisTindakan {{ border: none; border-bottom: 1px solid #EEF1F5; border-radius: 0; background: white;
    text-align: left; padding: 0; }}
QPushButton#barisTindakan:hover {{ background: #F8FAFC; }}
QPushButton#tautan {{ border: none; background: transparent; color: {BIRU}; font-weight: 600; padding: 4px 6px; }}
QPushButton#tautan:hover {{ text-decoration: underline; }}
QPushButton#langkah {{ min-width: 42px; max-width: 42px; min-height: 42px; max-height: 42px; padding: 0;
    border-radius: 10px; font-size: 18px; font-weight: 600; }}
QSpinBox#angkaLangkah {{ min-width: 62px; max-width: 62px; min-height: 42px; font-size: 18px; font-weight: 700;
    padding: 0; border-radius: 10px; }}
QFrame#barisBagian {{ background: #FAFBFE; border: 1px solid {GARIS}; border-radius: 10px; }}
QLabel#lencanaHuruf {{ background: #E8EEFC; color: {BIRU}; border-radius: 6px; font-size: 12px; font-weight: 700;
    min-width: 24px; max-width: 24px; min-height: 24px; max-height: 24px; qproperty-alignment: AlignCenter; }}
QPushButton#langkahMini {{ min-width: 32px; max-width: 32px; min-height: 34px; max-height: 34px; padding: 0;
    border-radius: 8px; font-size: 16px; font-weight: 600; }}
QSpinBox#angkaMini {{ min-width: 48px; max-width: 48px; min-height: 34px; max-height: 34px; font-size: 15px;
    font-weight: 700; padding: 0; border-radius: 8px; }}
QPushButton#urutMini {{ min-width: 28px; max-width: 28px; min-height: 34px; max-height: 34px; padding: 0;
    border-radius: 8px; border: 1px solid #E2E7F0; background: white; color: {TEKS2}; font-size: 12px; font-weight: 700; }}
QPushButton#urutMini:disabled {{ color: #CBD2DC; background: #F8FAFC; border-color: #EEF1F5; }}
QPushButton#hapusMini {{ min-width: 28px; max-width: 28px; min-height: 34px; max-height: 34px; padding: 0;
    border-radius: 8px; border: 1px solid #F3D4D4; background: white; color: #B91C1C; font-size: 14px; font-weight: 700; }}
QPushButton#hapusMini:disabled {{ color: #CBD2DC; background: #F8FAFC; border-color: #EEF1F5; }}
QPushButton#tambahBagian {{ border: 1px dashed #93A4C1; background: #F8FAFC; color: {BIRU}; border-radius: 8px;
    padding: 5px 10px; font-size: 12px; font-weight: 600; min-height: 30px; }}
QPushButton#tambahBagian:hover {{ background: #E8EEFC; border-color: {BIRU}; }}
QPushButton#tambahBagian:disabled {{ color: #9AA3B2; background: #F1F3F7; border-color: #CBD2DC; }}
QPushButton#opsiPG {{ min-width: 52px; min-height: 38px; max-height: 38px; padding: 0 10px; }}
QPushButton#opsiPG:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#nomor {{ min-width: 32px; max-width: 32px; min-height: 32px; max-height: 32px; padding: 0; border-radius: 8px;
    font-size: 13px; font-weight: 600; border: 1.5px solid #CBD2DC; background: white; color: {TEKS}; }}
QPushButton#nomor[selesai="true"] {{ background: #E7F6EC; color: #166534; border-color: #16A34A; }}
QPushButton#nomor:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#lingkaran {{ min-width: 40px; max-width: 40px; min-height: 40px; max-height: 40px; padding: 0;
    border-radius: 20px; border: 1.5px solid #CBD2DC; color: {TEKS2}; font-weight: 700; }}
QPushButton#lingkaran:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#garisPutus {{ border: 1px dashed #94A3B8; color: {BIRU}; font-weight: 600; }}
QPushButton#hapusTeks {{ border: none; background: transparent; color: #B42318; font-size: 13px; font-weight: 600; }}
QPushButton#garisBiru {{ border: 1px solid {BIRU}; color: {BIRU}; font-weight: 600; }}
QPushButton#garisBiruMuda {{ border: 1px solid #A9BCEB; background: white; color: {BIRU}; border-radius: 8px;
    padding: 7px 12px; font-size: 13px; font-weight: 600; }}
QPushButton#garisOranye {{ border: 1px solid #9A3412; background: white; color: #9A3412; font-weight: 600; }}
QPushButton#garisMerah {{ border: 1px solid #B42318; background: white; color: #B42318; font-weight: 600; }}
QPushButton#oranyeUtama {{ border: none; background: #9A3412; color: white; border-radius: 8px;
    padding: 9px 14px; font-size: 13px; font-weight: 600; }}
QPushButton#oranyeUtama:hover {{ background: #7C2D12; }}
QPushButton#merahUtama {{ border: none; background: #B42318; color: white; border-radius: 8px;
    padding: 9px 14px; font-size: 14px; font-weight: 600; }}
QPushButton#merahUtama:hover {{ background: #912018; }}
QPushButton#abuLembut {{ border: none; background: #F1F3F7; color: {TEKS}; border-radius: 10px;
    padding: 11px 18px; font-weight: 600; }}
QPushButton#abuLembut:hover {{ background: #E5E9F0; }}
QTableWidget#bersih {{ border: none; border-radius: 0; background: white; }}
QTableWidget#bersih::item {{ border-bottom: 1px solid #EEF1F5; padding-left: 8px; }}
QTableWidget#bersih QHeaderView::section {{ background: white; color: {TEKS2}; font-size: 12px; font-weight: 600;
    border: none; border-bottom: 1px solid {GARIS}; padding: 8px 10px; }}
QProgressBar#mini {{ border: none; background: #E6EAF0; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar#mini::chunk {{ background: {BIRU}; border-radius: 4px; }}
QProgressBar#miniBiru {{ border: none; background: #EEF1F5; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar#miniBiru::chunk {{ background: #3B6FE0; border-radius: 4px; }}
QProgressBar#miniOranye {{ border: none; background: #EEF1F5; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar#miniOranye::chunk {{ background: #E8590C; border-radius: 4px; }}
QProgressBar#miniHijau {{ border: none; background: #E6EAF0; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar#miniHijau::chunk {{ background: #16A34A; border-radius: 4px; }}
QTabBar::tab {{ background: transparent; border: none; border-bottom: 2px solid transparent; padding: 10px 14px;
    margin-bottom: -1px; color: {TEKS2}; font-weight: 600; }}
QTabBar::tab:selected {{ color: {BIRU}; border-bottom: 2px solid {BIRU}; }}
QTabWidget::pane {{ border: none; border-top: 1px solid {GARIS}; }}
QLabel#subjudul {{ color: {TEKS2}; }}
QLabel#kecil {{ color: {TEKS2}; font-size: 12px; }}
QFrame#kartu {{ background: white; border: 1px solid {GARIS}; border-radius: 14px; }}
QPushButton {{ padding: 9px 16px; border: 1px solid #CBD2DC; border-radius: 9px; background: white; font-weight: 600; }}
QPushButton:hover {{ border-color: {BIRU}; }}
QPushButton:disabled {{ color: #9AA3B2; background: #F1F3F7; }}
QPushButton#utama {{ background: {BIRU}; color: white; border-color: {BIRU}; font-weight: 600; }}
QPushButton#utama:hover {{ background: #1E40AF; }}
QPushButton#bahaya {{ color: #B91C1C; border-color: #F5C2C2; }}
QPushButton#pil {{ border-radius: 20px; padding: 0 14px; min-height: 40px; max-height: 40px; font-size: 13px; font-weight: 600; }}
QPushButton#pil:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#pilGaris {{ border-radius: 20px; padding: 0 16px; min-height: 40px; max-height: 40px; font-weight: 600;
    border: 1px solid {BIRU}; color: {BIRU}; }}
QPushButton#pilGaris:checked {{ background: {BIRU}; color: white; }}
QPushButton#segmen {{ border-radius: 8px; padding: 0 12px; min-height: 38px; max-height: 38px; font-size: 13px; font-weight: 600; }}
QPushButton#segmen:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#pilUsul {{ border-radius: 20px; padding: 0 14px; min-height: 40px; max-height: 40px; font-size: 13px; font-weight: 600; border: 1px dashed #94A3B8; color: #4B5565; background: transparent; }}
QPushButton#pilUsul:checked {{ background: #E8EEFC; color: {BIRU}; border: 1px dashed {BIRU}; }}
QPushButton#skor {{ min-width: 64px; padding: 0 14px; min-height: 48px; max-height: 48px; font-size: 16px; font-weight: 700;
    border-radius: 10px; border: 1.5px solid #CBD2DC; }}
QPushButton#skor:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#huruf {{ min-width: 30px; max-width: 30px; min-height: 28px; padding: 2px; font-weight: 600; }}
QPushButton#huruf:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {{ padding: 8px 10px; border: 1px solid #CBD2DC;
    border-radius: 8px; background: white; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 20px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {BIRU}; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox::down-arrow {{ image: url({PANAH}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: white; color: {TEKS}; border: 1px solid #CBD2DC;
    border-radius: 8px; padding: 4px; outline: none; selection-background-color: #E8EEFC;
    selection-color: {BIRU}; }}
QComboBox QAbstractItemView::item {{ min-height: 32px; padding: 4px 10px; color: {TEKS}; background: white; }}
QComboBox QAbstractItemView::item:selected, QComboBox QAbstractItemView::item:hover {{ background: #E8EEFC; color: {BIRU}; }}
QMessageBox {{ background: white; color: {TEKS}; }}
QMessageBox QLabel {{ color: {TEKS}; background: transparent; }}
QTableWidget {{ background: white; border: 1px solid {GARIS}; border-radius: 8px; gridline-color: {GARIS}; }}
QHeaderView::section {{ background: #F1F5F9; padding: 6px; border: none; border-bottom: 1px solid {GARIS};
    font-weight: 600; }}
QProgressBar {{ border: 1px solid {GARIS}; border-radius: 6px; background: white; height: 14px; text-align: center; }}
QProgressBar::chunk {{ background: {BIRU}; border-radius: 6px; }}
QLabel#lencana, QFrame#sisi QLabel#lencana {{ background: #F59E0B; color: #1F1300; border-radius: 10px;
    min-width: 20px; max-width: 34px; min-height: 20px; max-height: 20px; padding: 0 4px; font-size: 12px; font-weight: 700;
    qproperty-alignment: AlignCenter; }}
QLabel#pesanOk {{ background: #DCFCE7; color: #166534; border-radius: 10px; padding: 10px 14px; }}
QLabel#pesanBiru {{ background: #E8EEFC; color: #141A26; border-radius: 10px; padding: 10px 14px; }}
QLabel#pesanAwas {{ background: #FEF3C7; color: #92400E; border-radius: 10px; padding: 10px 14px; }}
QLabel#pesanOranye {{ background: #FFF7ED; color: #141A26; border: 1px solid #F5C6A5; border-radius: 10px; padding: 12px 14px; }}
QLabel#pesanGalat {{ background: #FEE2E2; color: #991B1B; border-radius: 10px; padding: 10px 14px; }}
QScrollArea {{ border: none; background: transparent; }}
"""


def angka(v) -> str:
    """Angka gaya Indonesia: 25,5 (bukan 25.5); None -> '-'."""
    if v is None:
        return "-"
    return f"{v:g}".replace(".", ",")


def kartu(*isi, arah="v", jarak=12, margin=18) -> QFrame:
    f = QFrame()
    f.setObjectName("kartu")
    f.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    lay = QVBoxLayout(f) if arah == "v" else QHBoxLayout(f)
    lay.setContentsMargins(margin, margin, margin, margin)
    lay.setSpacing(jarak)
    for w in isi:
        if isinstance(w, QWidget):
            lay.addWidget(w)
        else:
            lay.addLayout(w)
    return f


def label(teks="", nama=None, wrap=True) -> QLabel:
    l = QLabel(teks)
    if nama:
        l.setObjectName(nama)
    l.setWordWrap(wrap)
    if wrap:
        l.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    l.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return l


def tombol(teks, aksi=None, nama=None) -> QPushButton:
    b = QPushButton(teks.replace("&", "&&"))
    if nama:
        b.setObjectName(nama)
    b.setCursor(Qt.PointingHandCursor)
    if aksi:
        b.clicked.connect(aksi)
    return b


class Pesan(QLabel):
    """Kotak pesan berwarna di dalam halaman (ok / awas / galat)."""

    def __init__(self):
        super().__init__()
        self.setWordWrap(True)
        self.setContentsMargins(2, 4, 2, 4)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self.hide()

    def tampil(self, teks: str, jenis: str = "ok"):
        peta = {"ok": "pesanOk", "biru": "pesanBiru", "awas": "pesanAwas", "oranye": "pesanOranye",
                "galat": "pesanGalat"}
        self.setObjectName(peta[jenis])
        self.setStyleSheet("")
        self.style().unpolish(self)
        self.style().polish(self)
        self.setText(teks)
        self.show()
        self.updateGeometry()

    def sembunyi(self):
        self.hide()


class AlurLayout(QLayout):
    """Tata letak yang membungkus ke baris berikutnya bila tidak muat (untuk deretan pil)."""

    def __init__(self, parent=None, jarak: int = 8):
        super().__init__(parent)
        self._item = []
        self._jarak = jarak
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._item.append(item)

    def count(self):
        return len(self._item)

    def itemAt(self, i):
        return self._item[i] if 0 <= i < len(self._item) else None

    def takeAt(self, i):
        return self._item.pop(i) if 0 <= i < len(self._item) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._atur(QRect(0, 0, w, 0), True)

    def setGeometry(self, r):
        super().setGeometry(r)
        self._atur(r, False)

    def sizeHint(self):
        lebar = sum(it.sizeHint().width() for it in self._item) + self._jarak * max(0, len(self._item) - 1)
        tinggi = max((it.sizeHint().height() for it in self._item), default=0)
        return QSize(lebar, tinggi)

    def minimumSize(self):
        uk = QSize()
        for it in self._item:
            uk = uk.expandedTo(it.minimumSize())
        return uk

    def _atur(self, r, uji):
        x, y, tinggi = r.x(), r.y(), 0
        for it in self._item:
            uk = it.sizeHint()
            if x + uk.width() > r.right() + 1 and tinggi > 0:
                x, y, tinggi = r.x(), y + tinggi + self._jarak, 0
            if not uji:
                it.setGeometry(QRect(QPoint(x, y), uk))
            x += uk.width() + self._jarak
            tinggi = max(tinggi, uk.height())
        return y + tinggi - r.y()


class BarisPil(QWidget):
    """Deretan tombol pil (pilih satu), misalnya daftar mapel. Kunci berawalan "~" tampil sebagai usulan."""
    dipilih = Signal(str)

    def __init__(self, gaya: str = "pil"):
        super().__init__()
        self.gaya = gaya
        self.lay = AlurLayout(self)
        self.grup = QButtonGroup(self)
        self.grup.setExclusive(True)
        self.nilai: str | None = None

    def isi(self, pilihan: list[tuple[str, str]], aktif: str | None):
        for b in self.grup.buttons():
            self.grup.removeButton(b)
        while self.lay.count():
            it = self.lay.takeAt(0)
            if it.widget():
                w = it.widget()
                buang_widget(w)
        self.nilai = None
        for kunci, teks in pilihan:
            b = tombol(teks, nama="pilUsul" if kunci.startswith("~") else self.gaya)
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=kunci: self._klik(k))
            self.grup.addButton(b)
            self.lay.addWidget(b)
            if kunci == aktif:
                b.setChecked(True)
                self.nilai = kunci
        self.lay.invalidate()

    def _klik(self, k):
        self.nilai = k
        self.dipilih.emit(k)


def gulir(w: QWidget) -> QScrollArea:
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setWidget(w)
    s.setFrameShape(QFrame.NoFrame)
    return s


def pixmap_dari(gambar: np.ndarray, lebar: int | None = None) -> QPixmap:
    g = np.ascontiguousarray(gambar)
    if g.ndim == 2:
        img = QImage(g.data, g.shape[1], g.shape[0], g.strides[0], QImage.Format_Grayscale8).copy()
    else:
        img = QImage(g.data, g.shape[1], g.shape[0], g.strides[0], QImage.Format_BGR888).copy()
    pm = QPixmap.fromImage(img)
    if lebar and pm.width() > lebar:
        pm = pm.scaledToWidth(lebar, Qt.SmoothTransformation)
    return pm


def _terapkan_pixmap_zoom(lb: QLabel, skala: float) -> None:
    pm_penuh = getattr(lb, "_zoom_pm_penuh", None)
    if pm_penuh is None or pm_penuh.isNull():
        return
    lebar = getattr(lb, "_zoom_pm_lebar", None)
    tinggi = getattr(lb, "_zoom_pm_tinggi", None)
    dpr = float(getattr(lb, "_zoom_pm_dpr", 1.0) or 1.0)
    if tinggi:
        target_h = max(1, round(tinggi * skala * dpr))
        pm = pm_penuh.scaledToHeight(target_h, Qt.SmoothTransformation)
    else:
        w_asli = pm_penuh.width() / dpr
        w_100 = min(w_asli, lebar) if lebar else w_asli
        target_w = max(1, round(w_100 * skala * dpr))
        if target_w == pm_penuh.width() and abs(dpr - 1.0) < 1e-6:
            pm = pm_penuh
        else:
            pm = pm_penuh.scaledToWidth(target_w, Qt.SmoothTransformation)
    if abs(dpr - 1.0) > 1e-6:
        pm.setDevicePixelRatio(dpr)
    lb.setPixmap(pm)


def pasang_pixmap_zoom(lb: QLabel, pm_penuh: QPixmap, lebar: int | None = None,
                       tinggi: int | None = None, dpr: float = 1.0) -> None:
    """Pasang pixmap ke QLabel sambil menyimpan sumber aslinya agar tetap tajam saat zoom isi berubah."""
    lb._zoom_pm_penuh = pm_penuh
    lb._zoom_pm_lebar = lebar
    lb._zoom_pm_tinggi = tinggi
    lb._zoom_pm_dpr = dpr
    _terapkan_pixmap_zoom(lb, skala_zoom())


def _skalakan_html_fs(teks: str, skala: float) -> str:
    if abs(skala - 1.0) < 1e-6:
        return teks

    def _g(m: re.Match) -> str:
        val = float(m.group(2))
        return f"{m.group(1)}{max(8, round(val * skala))}px"

    return _RE_HTML_FS.sub(_g, teks)


def _skalakan_layout(lay: QLayout | None, skala: float) -> None:
    if lay is None:
        return
    skala_lama = getattr(lay, "_zoom_skala", None)
    if skala_lama is None or abs(skala_lama - skala) > 1e-6:
        asal = getattr(lay, "_zoom_lay_asal", None)
        if asal is None:
            m = lay.contentsMargins()
            asal = (m.left(), m.top(), m.right(), m.bottom(), lay.spacing())
            lay._zoom_lay_asal = asal
        l, t, r, b, sp = asal
        lay.setContentsMargins(
            round(l * skala) if l > 0 else l,
            round(t * skala) if t > 0 else t,
            round(r * skala) if r > 0 else r,
            round(b * skala) if b > 0 else b,
        )
        if sp >= 0:
            lay.setSpacing(max(1, round(sp * skala)) if sp > 0 else 0)
        if isinstance(lay, AlurLayout):
            j_asal = getattr(lay, "_zoom_jarak_asal", None)
            if j_asal is None:
                j_asal = lay._jarak
                lay._zoom_jarak_asal = j_asal
            lay._jarak = max(1, round(j_asal * skala)) if j_asal > 0 else 0
        lay._zoom_skala = skala
        lay.invalidate()
    for i in range(lay.count()):
        it = lay.itemAt(i)
        if it is not None and it.layout() is not None:
            _skalakan_layout(it.layout(), skala)


def skalakan_pohon(akar: QWidget, skala: float) -> None:
    """Skalakan ukuran widget, stylesheet inline, layout, tabel, dan gambar di dalam area isi (`akar`)."""
    from PySide6.QtWidgets import QHeaderView, QMainWindow, QScrollBar, QTableWidget

    QWIDGETSIZE_MAX = 16777215
    daftar = [akar, *akar.findChildren(QWidget)]
    for w in daftar:
        nama = w.objectName()
        if nama.startswith("qt_") or nama == "toastZoom" or isinstance(w, (QScrollBar, QHeaderView)):
            continue
        _skalakan_layout(w.layout(), skala)
        skala_lama = getattr(w, "_zoom_skala", None)
        if skala_lama is not None and abs(skala_lama - skala) < 1e-6 and not isinstance(w, QTableWidget):
            continue

        # 1. Stylesheet inline yang memiliki satuan px
        qss_kini = w.styleSheet()
        if qss_kini and "px" in qss_kini and w is not akar:
            terpasang = getattr(w, "_zoom_qss_terpasang", None)
            if qss_kini != terpasang:
                w._zoom_qss_asal = qss_kini
            asal_qss = getattr(w, "_zoom_qss_asal", qss_kini)
            baru_qss = skalakan_qss(asal_qss, skala)
            w._zoom_qss_terpasang = baru_qss
            if qss_kini != baru_qss:
                w.setStyleSheet(baru_qss)

        # 2. Label dengan inline HTML font-size:...px atau pixmap terdaftar
        if isinstance(w, QLabel):
            teks = w.text()
            if teks and "<" in teks and "font-size" in teks.lower() and "px" in teks.lower():
                t_terpasang = getattr(w, "_zoom_teks_terpasang", None)
                if teks != t_terpasang:
                    w._zoom_teks_asal = teks
                asal_teks = getattr(w, "_zoom_teks_asal", teks)
                baru_teks = _skalakan_html_fs(asal_teks, skala)
                w._zoom_teks_terpasang = baru_teks
                if teks != baru_teks:
                    w.setText(baru_teks)
            if getattr(w, "_zoom_pm_penuh", None) is not None:
                _terapkan_pixmap_zoom(w, skala)

        # 3. Tabel: tinggi baris, kolom tetap, dan tinggi otomatis tabel
        if isinstance(w, QTableWidget):
            vh = w.verticalHeader()
            row_asal = getattr(w, "_zoom_row_h", None)
            if row_asal is None:
                row_asal = vh.defaultSectionSize()
                w._zoom_row_h = row_asal
            if row_asal > 0:
                vh.setDefaultSectionSize(max(24, round(row_asal * skala)))
            hh = w.horizontalHeader()
            col_asal = getattr(w, "_zoom_col_w", None)
            if col_asal is None:
                col_asal = {}
                for c in range(w.columnCount()):
                    if hh.sectionResizeMode(c) == QHeaderView.Fixed:
                        col_asal[c] = w.columnWidth(c)
                w._zoom_col_w = col_asal
            for c, cw in col_asal.items():
                if c < w.columnCount() and cw > 0:
                    w.setColumnWidth(c, max(20, round(cw * skala)))
            if getattr(w, "_zoom_pakai_tinggi_otomatis", False):
                isi_tinggi_tabel(w, getattr(w, "_zoom_maks_tabel", None))
        elif w is not akar and not isinstance(w, QMainWindow) and not getattr(w, "_zoom_lewat_batas", False):
            # 4. Ukuran minimum/maksimum eksplisit (setFixedWidth, setMaximumWidth, setMinimumHeight, dll.)
            batas = getattr(w, "_zoom_batas", None)
            if batas is None:
                mw, xw = w.minimumWidth(), w.maximumWidth()
                mh, xh = w.minimumHeight(), w.maximumHeight()
                garis_tipis = isinstance(w, QFrame) and mh == 1 and xh == 1
                batas = {}
                if mw > 0:
                    batas["mw"] = mw
                if xw < QWIDGETSIZE_MAX:
                    batas["xw"] = xw
                if not garis_tipis:
                    if mh > 0:
                        batas["mh"] = mh
                    if xh < QWIDGETSIZE_MAX:
                        batas["xh"] = xh
                w._zoom_batas = batas
            if "mw" in batas:
                w.setMinimumWidth(max(1, round(batas["mw"] * skala)))
            if "xw" in batas:
                w.setMaximumWidth(max(1, round(batas["xw"] * skala)))
            if "mh" in batas:
                w.setMinimumHeight(max(1, round(batas["mh"] * skala)))
            if "xh" in batas:
                w.setMaximumHeight(max(1, round(batas["xh"] * skala)))

        if isinstance(w, KartuPilih) and w.ket.width() > 0:
            w.ket.setMinimumHeight(w.ket.heightForWidth(w.ket.width()))

        w._zoom_skala = skala
        w.updateGeometry()


def buka(path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def tanya(induk, judul, teks) -> bool:
    return QMessageBox.question(induk, judul, teks, QMessageBox.Yes | QMessageBox.No,
                                QMessageBox.No) == QMessageBox.Yes


def info(induk, judul, teks):
    QMessageBox.information(induk, judul, teks)


def galat(induk, judul, teks):
    QMessageBox.warning(induk, judul, teks)


def kepala_halaman(judul: str, sub: str = "", kanan: list[QWidget] | None = None) -> QWidget:
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    kiri = QWidget()
    kiri.setMaximumWidth(900)
    v = QVBoxLayout(kiri)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(4)
    v.addWidget(label(judul, "judul"))
    w.sub = label(sub, "subjudul")
    w.kiri = kiri
    v.addWidget(w.sub)
    w.sub.setVisible(bool(sub))
    h.addWidget(kiri, 1)
    h.addStretch(0)
    for b in kanan or []:
        b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        h.addWidget(b, 0, Qt.AlignTop)
    return w


def pemisah() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.HLine)
    f.setStyleSheet(f"color: {GARIS};")
    return f


def lebar_tetap(w: QWidget, lebar: int) -> QWidget:
    w.setFixedWidth(lebar)
    w.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
    return w


# --- komponen tambahan sesuai mockup -------------------------------------------------------------
def chip(teks: str, warna: str = "oranye") -> QLabel:
    l = QLabel(teks)
    l.setObjectName("chip" + warna.capitalize())
    l.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    return l


def baris(*isi, jarak=10, regang=None) -> QWidget:
    """Satu baris widget. regang: indeks posisi spasi elastis (None = di akhir, -1 = tanpa)."""
    w = QWidget()
    w.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(jarak)
    for i, x in enumerate(isi):
        if regang == i:
            h.addStretch(1)
        if isinstance(x, QWidget):
            h.addWidget(x)
        elif x is not None:
            h.addLayout(x)
    if regang is None:
        h.addStretch(1)
    return w


class KartuPilih(QFrame):
    """Kartu yang bisa dipilih (mode penilaian)."""
    diklik = Signal()

    def __init__(self, judul: str, ket: str):
        super().__init__()
        self.setObjectName("kartuPilih")
        self.setCursor(Qt.PointingHandCursor)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(4)
        self.judul = QLabel(judul)
        self.judul.setStyleSheet("font-weight:700; font-size:15px; background:transparent;")
        self.ket = QLabel(ket)
        self.ket.setWordWrap(True)
        self.ket.setStyleSheet(f"color:{TEKS2}; font-size:13px; background:transparent;")
        self.ket._zoom_lewat_batas = True
        v.addWidget(self.judul)
        v.addWidget(self.ket)
        self.aktif = False

    def set_aktif(self, aktif: bool):
        self.aktif = aktif
        self.setProperty("aktif", "true" if aktif else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, e):
        self.diklik.emit()
        super().mousePressEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w = self.ket.width()
        if w > 0:
            self.ket.setMinimumHeight(self.ket.heightForWidth(w))


class Langkah(QWidget):
    """Tombol − [angka] + seperti mockup."""
    valueChanged = Signal(int)

    def __init__(self, minimum=0, maksimum=50):
        super().__init__()
        from PySide6.QtWidgets import QAbstractSpinBox, QSpinBox

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        self.kurang = tombol("−", lambda: self.spin.stepDown(), "langkah")
        self.spin = QSpinBox()
        self.spin.setObjectName("angkaLangkah")
        self.spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin.setAlignment(Qt.AlignCenter)
        self.spin.setRange(minimum, maksimum)
        self.tambah = tombol("+", lambda: self.spin.stepUp(), "langkah")
        self.spin.valueChanged.connect(self.valueChanged.emit)
        h.addWidget(self.kurang)
        h.addWidget(self.spin)
        h.addWidget(self.tambah)

    def value(self) -> int:
        return self.spin.value()

    def setValue(self, v: int):
        self.spin.setValue(v)

    def setRange(self, a, b):
        self.spin.setRange(a, b)


_INFO_BAGIAN = {
    "pg": ("Pilihan ganda", 5),
    "isian": ("Isian singkat", 5),
    "uraian": ("Uraian", 5),
}


class EditorBagianSoal(QWidget):
    """Editor urutan bagian soal (A, B, C, D...) dengan tombol − [N] +, ↑, ↓, ×, dan + PG / + Isian / + Uraian."""
    berubah = Signal()

    def __init__(self, judul_atas: str = "Urutan bagian soal (sesuai naskah)",
                 sub_atas: str = "Pakai ↑ ↓ untuk ubah urutan",
                 awalan_nomor: str = "Nomor ",
                 tombol_tambah_di_atas: bool = False):
        super().__init__()
        from ..lembar import BATAS

        self._batas = dict(BATAS)
        self._awalan_nomor = awalan_nomor
        self._bagian: list[dict] = []
        self._isi_ulang = False
        self.baris_widget: list[dict] = []
        self.tombol_tambah: dict[str, QPushButton] = {}

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)

        # Baris judul atas
        atas = QHBoxLayout()
        atas.setContentsMargins(0, 0, 0, 0)
        atas.setSpacing(8)
        l_judul = label(judul_atas, wrap=True)
        l_judul.setStyleSheet("font-size: 13px; font-weight: 600; color: #33415C;")
        atas.addWidget(l_judul, 1)

        if tombol_tambah_di_atas:
            grup_t = QHBoxLayout()
            grup_t.setContentsMargins(0, 0, 0, 0)
            grup_t.setSpacing(6)
            for j, teks in (("pg", "+ PG"), ("isian", "+ Isian"), ("uraian", "+ Uraian")):
                b = tombol(teks, lambda _=False, jj=j: self.tambah(jj), "tambahBagian")
                self.tombol_tambah[j] = b
                grup_t.addWidget(b)
            atas.addLayout(grup_t)
        elif sub_atas:
            l_sub = label(sub_atas, "kecil", wrap=False)
            atas.addWidget(l_sub)
        v.addLayout(atas)

        # Wadah daftar baris bagian
        self._wadah = QWidget()
        self._lay_baris = QVBoxLayout(self._wadah)
        self._lay_baris.setContentsMargins(0, 0, 0, 0)
        self._lay_baris.setSpacing(8)
        v.addWidget(self._wadah)

        if not tombol_tambah_di_atas:
            bawah = QHBoxLayout()
            bawah.setContentsMargins(0, 2, 0, 0)
            bawah.setSpacing(6)
            bawah.addWidget(label("Tambah bagian:", "kecil", wrap=False))
            for j, teks in (("pg", "+ PG"), ("isian", "+ Isian"), ("uraian", "+ Uraian")):
                b = tombol(teks, lambda _=False, jj=j: self.tambah(jj), "tambahBagian")
                self.tombol_tambah[j] = b
                bawah.addWidget(b)
            bawah.addStretch(1)
            v.addLayout(bawah)

    def atur(self, bagian: list[dict] | None):
        """Muat daftar bagian tanpa memicu sinyal berubah."""
        self._isi_ulang = True
        bersih = []
        sisa = dict(self._batas)
        for b in bagian or []:
            if not isinstance(b, dict):
                continue
            j = str(b.get("jenis", "")).strip().lower()
            if j not in self._batas:
                continue
            jml = max(0, min(sisa[j], int(b.get("jumlah", 0) or 0)))
            if jml <= 0:
                continue
            sisa[j] -= jml
            bersih.append({"jenis": j, "jumlah": jml})
        if not bersih:
            bersih = [{"jenis": "pg", "jumlah": 20}, {"jenis": "isian", "jumlah": 10}, {"jenis": "uraian", "jumlah": 5}]
        self._bagian = bersih
        self._bangun_baris()
        self._isi_ulang = False

    def bagian(self) -> list[dict]:
        return [{"jenis": b["jenis"], "jumlah": int(b["jumlah"])} for b in self._bagian if int(b["jumlah"]) > 0]

    def total(self, jenis: str) -> int:
        return sum(int(b["jumlah"]) for b in self._bagian if b["jenis"] == jenis)

    def tambah(self, jenis: str, jumlah: int | None = None):
        if jenis not in self._batas:
            return
        sisa = self._batas[jenis] - self.total(jenis)
        if sisa <= 0:
            return
        jml_awal = _INFO_BAGIAN[jenis][1] if jumlah is None else int(jumlah)
        jml = max(1, min(sisa, jml_awal))
        self._bagian.append({"jenis": jenis, "jumlah": jml})
        self._bangun_baris()
        if not self._isi_ulang:
            self.berubah.emit()

    def pindah(self, idx: int, delta: int):
        tujuan = idx + delta
        if not (0 <= idx < len(self._bagian) and 0 <= tujuan < len(self._bagian)):
            return
        self._bagian[idx], self._bagian[tujuan] = self._bagian[tujuan], self._bagian[idx]
        self._bangun_baris()
        if not self._isi_ulang:
            self.berubah.emit()

    def hapus(self, idx: int):
        if len(self._bagian) <= 1 or not (0 <= idx < len(self._bagian)):
            return
        self._bagian.pop(idx)
        self._bangun_baris()
        if not self._isi_ulang:
            self.berubah.emit()

    def atur_jumlah(self, idx: int, nilai: int):
        if not (0 <= idx < len(self._bagian)):
            return
        j = self._bagian[idx]["jenis"]
        lain = self.total(j) - int(self._bagian[idx]["jumlah"])
        sisa_maks = max(1, self._batas[j] - lain)
        baru = max(1, min(sisa_maks, int(nilai)))
        self._bagian[idx]["jumlah"] = baru
        self._segarkan_meta()
        if not self._isi_ulang:
            self.berubah.emit()

    def _bangun_baris(self):
        from PySide6.QtWidgets import QAbstractSpinBox, QSpinBox

        while self._lay_baris.count():
            it = self._lay_baris.takeAt(0)
            if it and it.widget():
                w = it.widget()
                buang_widget(w)
        self.baris_widget = []
        n_total = len(self._bagian)
        for idx, b in enumerate(self._bagian):
            j = b["jenis"]
            judul_j = _INFO_BAGIAN[j][0]
            f = QFrame()
            f.setObjectName("barisBagian")
            h = QHBoxLayout(f)
            h.setContentsMargins(10, 8, 10, 8)
            h.setSpacing(6)

            l_hrf = QLabel(chr(65 + idx))
            l_hrf.setObjectName("lencanaHuruf")
            h.addWidget(l_hrf)

            info_v = QVBoxLayout()
            info_v.setContentsMargins(2, 0, 0, 0)
            info_v.setSpacing(1)
            l_jdl = label(f"<b>{judul_j}</b>", wrap=False)
            l_rtg = label("", "kecil", wrap=False)
            info_v.addWidget(l_jdl)
            info_v.addWidget(l_rtg)
            h.addLayout(info_v, 1)

            sp = QSpinBox()
            sp.setObjectName("angkaMini")
            sp.setButtonSymbols(QAbstractSpinBox.NoButtons)
            sp.setAlignment(Qt.AlignCenter)
            lain = self.total(j) - int(b["jumlah"])
            sisa_maks = max(1, self._batas[j] - lain)
            sp.setRange(1, sisa_maks)
            sp.setValue(int(b["jumlah"]))
            sp.valueChanged.connect(lambda val, ii=idx: self.atur_jumlah(ii, val))

            b_min = tombol("−", lambda _=False, s=sp: s.stepDown(), "langkahMini")
            b_plus = tombol("+", lambda _=False, s=sp: s.stepUp(), "langkahMini")
            b_naik = tombol("↑", lambda _=False, ii=idx: self.pindah(ii, -1), "urutMini")
            b_naik.setToolTip("Pindah ke atas")
            b_naik.setEnabled(idx > 0)
            b_turun = tombol("↓", lambda _=False, ii=idx: self.pindah(ii, 1), "urutMini")
            b_turun.setToolTip("Pindah ke bawah")
            b_turun.setEnabled(idx < n_total - 1)
            b_hapus = tombol("×", lambda _=False, ii=idx: self.hapus(ii), "hapusMini")
            b_hapus.setToolTip("Hapus bagian")
            b_hapus.setEnabled(n_total > 1)

            for btn in (b_min, sp, b_plus, b_naik, b_turun, b_hapus):
                h.addWidget(btn)

            self._lay_baris.addWidget(f)
            self.baris_widget.append({
                "frame": f, "jenis": j, "huruf": l_hrf, "judul": l_jdl, "rentang": l_rtg,
                "kurang": b_min, "spin": sp, "tambah": b_plus,
                "naik": b_naik, "turun": b_turun, "hapus": b_hapus,
            })
        self._segarkan_meta()

    def _segarkan_meta(self):
        no = 1
        for idx, (b, rw) in enumerate(zip(self._bagian, self.baris_widget)):
            j = b["jenis"]
            jml = int(b["jumlah"])
            awal, akhir = no, no + jml - 1
            no += jml
            rw["huruf"].setText(chr(65 + idx))
            rw["rentang"].setText(f"{self._awalan_nomor}{awal}" if awal == akhir else f"{self._awalan_nomor}{awal}–{akhir}")
            lain = self.total(j) - jml
            sisa_maks = max(1, self._batas[j] - lain)
            sp = rw["spin"]
            sp.blockSignals(True)
            sp.setRange(1, sisa_maks)
            if sp.value() != jml:
                sp.setValue(jml)
            sp.blockSignals(False)
            rw["kurang"].setEnabled(jml > 1)
            rw["tambah"].setEnabled(jml < sisa_maks)
        for j, b in self.tombol_tambah.items():
            sisa = self._batas[j] - self.total(j)
            b.setEnabled(sisa > 0)
            b.setToolTip(f"Maksimal {self._batas[j]} soal {_INFO_BAGIAN[j][0].lower()}" if sisa <= 0 else "")


class NavKasus(QFrame):
    """Kartu navigasi kasus: 'Kasus 1 dari 3 · 3 kasus belum dipilih' + tombol nomor + Sebelumnya/Berikutnya."""
    pindah = Signal(int)

    def __init__(self, kata: str = "Kasus", ket: str = "kasus belum dipilih"):
        super().__init__()
        self.setObjectName("kartu")
        self.kata, self.ket = kata, ket
        self.h = QHBoxLayout(self)
        self.h.setContentsMargins(14, 10, 14, 10)
        self.h.setSpacing(8)

    def atur(self, i: int, n: int, selesai: set[int] | None = None, teks_semua: str | None = None):
        selesai = selesai or set()
        while self.h.count():
            it = self.h.takeAt(0)
            if it.widget():
                w = it.widget()
                buang_widget(w)
        sisa = sum(1 for k in range(n) if k not in selesai)
        ket = f"{sisa} {self.ket}" if sisa else (teks_semua or f"Semua {self.kata.lower()} sudah selesai")
        self.h.addWidget(QLabel(f"<b>{self.kata} {i + 1} dari {n}</b>&nbsp;&nbsp;"
                                f"<span style='color:{TEKS2}'>{ket}</span>"))
        self.h.addStretch(1)
        mulai = max(0, min(i - 5, n - 12)) if n > 12 else 0
        for k in range(mulai, min(n, mulai + 12)):
            b = tombol(str(k + 1), lambda _=False, kk=k: self.pindah.emit(kk), "nomor")
            b.setCheckable(True)
            b.setProperty("selesai", "true" if k in selesai else "false")
            b.setChecked(k == i)
            self.h.addWidget(b)
        self.h.addStretch(1)
        sb = tombol("Sebelumnya", lambda: self.pindah.emit(i - 1))
        bb = tombol("Berikutnya", lambda: self.pindah.emit(i + 1))
        sb.setEnabled(i > 0)
        bb.setEnabled(i < n - 1)
        self.h.addWidget(sb)
        self.h.addWidget(bb)


def tabel_bersih(judul: list[str]):
    from PySide6.QtWidgets import QAbstractItemView, QTableWidget

    t = QTableWidget(0, len(judul))
    t.setObjectName("bersih")
    t.setHorizontalHeaderLabels(judul)
    t.setShowGrid(False)
    t.verticalHeader().hide()
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionMode(QAbstractItemView.NoSelection)
    t.setFocusPolicy(Qt.NoFocus)
    t.verticalHeader().setDefaultSectionSize(40)
    hh = t.horizontalHeader()
    hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    hh.setHighlightSections(False)
    return t


def isi_tinggi_tabel(t, maks: int | None = None):
    """Tinggi tabel mengikuti jumlah baris (tanpa gulir di dalam kartu)."""
    t._zoom_pakai_tinggi_otomatis = True
    t._zoom_maks_tabel = maks
    s = skala_zoom()
    h = t.horizontalHeader().height() + sum(t.rowHeight(r) for r in range(t.rowCount())) + max(4, round(4 * s))
    if maks:
        h = min(h, max(60, round(maks * s)))
    t.setFixedHeight(max(h, max(48, round(60 * s))))


def kolom(judul: str, w: QWidget, ket: str | None = None) -> QWidget:
    """Label di atas kolom isian (gaya formulir mockup)."""
    k = QWidget()
    k.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    v = QVBoxLayout(k)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(6)
    v.addWidget(label(judul, "labelKolom"))
    v.addWidget(w)
    if ket:
        v.addWidget(label(ket, "kecil"))
    return k


def kartu_judul(judul: str, kanan: QWidget | str | None = None, *isi, margin=18, garis=True) -> QFrame:
    """Kartu dengan baris judul + garis pemisah (seperti 'A. Pilihan ganda' di mockup)."""
    f = QFrame()
    f.setObjectName("kartu")
    f.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
    v = QVBoxLayout(f)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(0)
    kepala = QWidget()
    h = QHBoxLayout(kepala)
    h.setContentsMargins(margin, 14, margin, 14)
    h.addWidget(label(judul, "judulKartu", wrap=False))
    h.addStretch(1)
    if isinstance(kanan, str):
        h.addWidget(label(kanan, "kecil", wrap=False))
    elif kanan is not None:
        h.addWidget(kanan)
    v.addWidget(kepala)
    if garis:
        g = QFrame()
        g.setFixedHeight(1)
        g.setStyleSheet(f"background:{GARIS};")
        v.addWidget(g)
    else:
        h.setContentsMargins(margin, 16, margin, 0)
    badan = QWidget()
    bv = QVBoxLayout(badan)
    bv.setContentsMargins(margin, 14, margin, 16)
    bv.setSpacing(10)
    for w in isi:
        if isinstance(w, QWidget):
            bv.addWidget(w)
        else:
            bv.addLayout(w)
    v.addWidget(badan)
    f.badan = bv
    return f


class TabGaris(QWidget):
    """Tab seperti mockup: deretan tab dengan garis tipis di bawahnya selebar halaman.

    Halaman tab disusun dalam satu kolom dan hanya yang aktif yang tampil, sehingga tinggi selalu pas isinya."""

    def __init__(self):
        super().__init__()
        from PySide6.QtWidgets import QTabBar

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.bar = QTabBar()
        self.bar.setDrawBase(False)
        self.bar.setExpanding(False)
        v.addWidget(self.bar)
        garis = QFrame()
        garis.setFixedHeight(1)
        garis.setStyleSheet(f"background:{GARIS};")
        v.addWidget(garis)
        self.isi = QVBoxLayout()
        self.isi.setContentsMargins(0, 0, 0, 0)
        v.addLayout(self.isi)
        self.halaman: list[QWidget] = []
        self.bar.currentChanged.connect(self._ganti)

    def _ganti(self, i: int):
        for k, w in enumerate(self.halaman):
            w.setVisible(k == i)
        self.perbarui()

    def addTab(self, w: QWidget, judul: str):
        self.halaman.append(w)
        self.isi.addWidget(w)
        self.bar.addTab(judul)
        self._ganti(self.bar.currentIndex())

    def setCurrentIndex(self, i: int):
        self.bar.setCurrentIndex(i)

    def currentIndex(self) -> int:
        return self.bar.currentIndex()

    def setTabText(self, i: int, teks: str):
        self.bar.setTabText(i, teks)

    def perbarui(self):
        """Hitung ulang tinggi setelah isi tab berubah (juga bila halaman sedang tersembunyi)."""
        for anak in self.findChildren(QWidget):
            if anak.layout():
                anak.layout().invalidate()
            anak.updateGeometry()
        self.isi.invalidate()
        w = self
        while w is not None:
            if w.layout():
                w.layout().invalidate()
            w.updateGeometry()
            w = w.parentWidget()
