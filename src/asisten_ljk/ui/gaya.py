"""Gaya tampilan (mengikuti mockup) dan komponen kecil yang dipakai ulang."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QImage, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

BIRU = "#1D4ED8"
NAVY = "#0F1A3A"
LATAR = "#F4F6FA"
GARIS = "#E3E8EF"
TEKS = "#141A26"
TEKS2 = "#4B5565"

QSS = f"""
QMainWindow, QWidget#isi {{ background: {LATAR}; }}
QWidget {{ font-size: 14px; color: {TEKS}; }}
QFrame#sisi {{ background: {NAVY}; }}
QFrame#sisi QLabel {{ color: #C9D2E6; }}
QLabel#namaApp {{ color: white; font-size: 18px; font-weight: 700; }}
QPushButton#menu {{ text-align: left; padding: 10px 12px; border: none; border-radius: 8px;
    color: #C9D2E6; background: transparent; font-size: 14px; }}
QPushButton#menu:hover {{ background: #1B2A55; }}
QPushButton#menu:checked {{ background: {BIRU}; color: white; }}
QPushButton#submenu {{ text-align: left; padding: 7px 12px 7px 28px; border: none; border-radius: 8px;
    color: #C9D2E6; background: transparent; font-size: 13px; }}
QPushButton#submenu:hover {{ background: #1B2A55; }}
QPushButton#submenu:checked {{ background: {BIRU}; color: white; }}
QLabel#judul {{ font-size: 24px; font-weight: 700; }}
QLabel#subjudul {{ color: {TEKS2}; }}
QLabel#kecil {{ color: {TEKS2}; font-size: 12px; }}
QFrame#kartu {{ background: white; border: 1px solid {GARIS}; border-radius: 12px; }}
QPushButton {{ padding: 8px 14px; border: 1px solid #CBD2DC; border-radius: 8px; background: white; }}
QPushButton:hover {{ border-color: {BIRU}; }}
QPushButton:disabled {{ color: #9AA3B2; background: #F1F3F7; }}
QPushButton#utama {{ background: {BIRU}; color: white; border-color: {BIRU}; font-weight: 600; }}
QPushButton#utama:hover {{ background: #1E40AF; }}
QPushButton#bahaya {{ color: #B91C1C; border-color: #F5C2C2; }}
QPushButton#pil {{ border-radius: 16px; padding: 6px 14px; font-weight: 600; }}
QPushButton#pil:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#skor {{ min-width: 54px; min-height: 40px; font-size: 16px; font-weight: 700; }}
QPushButton#skor:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#huruf {{ min-width: 30px; max-width: 30px; min-height: 28px; padding: 2px; font-weight: 600; }}
QPushButton#huruf:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {{ padding: 6px 8px; border: 1px solid #CBD2DC;
    border-radius: 8px; background: white; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 20px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {BIRU}; }}
QTableWidget {{ background: white; border: 1px solid {GARIS}; border-radius: 8px; gridline-color: {GARIS}; }}
QHeaderView::section {{ background: #F1F5F9; padding: 6px; border: none; border-bottom: 1px solid {GARIS};
    font-weight: 600; }}
QProgressBar {{ border: 1px solid {GARIS}; border-radius: 6px; background: white; height: 14px; text-align: center; }}
QProgressBar::chunk {{ background: {BIRU}; border-radius: 6px; }}
QLabel#lencana {{ background: #F59E0B; color: #111; border-radius: 9px; padding: 0 6px; font-size: 12px;
    font-weight: 700; }}
QLabel#pesanOk {{ background: #DCFCE7; color: #166534; border-radius: 8px; padding: 8px 12px; }}
QLabel#pesanAwas {{ background: #FEF3C7; color: #92400E; border-radius: 8px; padding: 8px 12px; }}
QLabel#pesanGalat {{ background: #FEE2E2; color: #991B1B; border-radius: 8px; padding: 8px 12px; }}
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
        self.hide()

    def tampil(self, teks: str, jenis: str = "ok"):
        self.setObjectName({"ok": "pesanOk", "awas": "pesanAwas", "galat": "pesanGalat"}[jenis])
        self.setStyleSheet("")
        self.style().unpolish(self)
        self.style().polish(self)
        self.setText(teks)
        self.show()

    def sembunyi(self):
        self.hide()


class BarisPil(QWidget):
    """Deretan tombol pil (pilih satu), misalnya daftar mapel."""
    dipilih = Signal(str)

    def __init__(self):
        super().__init__()
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(8)
        self.grup = QButtonGroup(self)
        self.grup.setExclusive(True)
        self.nilai: str | None = None

    def isi(self, pilihan: list[tuple[str, str]], aktif: str | None):
        for b in self.grup.buttons():
            self.grup.removeButton(b)
            b.deleteLater()
        while self.lay.count():
            it = self.lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.nilai = None
        for kunci, teks in pilihan:
            b = tombol(teks, nama="pil")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=kunci: self._klik(k))
            self.grup.addButton(b)
            self.lay.addWidget(b)
            if kunci == aktif:
                b.setChecked(True)
                self.nilai = kunci
        self.lay.addStretch(1)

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
    v = QVBoxLayout()
    v.setSpacing(4)
    v.addWidget(label(judul, "judul"))
    w.sub = label(sub, "subjudul")
    v.addWidget(w.sub)
    w.sub.setVisible(bool(sub))
    h.addLayout(v, 1)
    for b in kanan or []:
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
