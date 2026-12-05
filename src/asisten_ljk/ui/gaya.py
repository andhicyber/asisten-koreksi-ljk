"""Gaya tampilan (mengikuti mockup) dan komponen kecil yang dipakai ulang."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPoint, QRect, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QImage, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QLayout, QMessageBox, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

BIRU = "#1D4ED8"
NAVY = "#0F1A3A"
LATAR = "#F4F6FA"
GARIS = "#E3E8EF"
TEKS = "#141A26"
TEKS2 = "#4B5565"

from ..lembar import ASET as _ASET

PANAH = (_ASET / "panah_bawah.png").as_posix()

QSS = f"""
QMainWindow, QWidget#isi {{ background: {LATAR}; }}
QWidget {{ font-size: 14px; color: {TEKS}; }}
QFrame#sisi {{ background: {NAVY}; }}
QFrame#sisi QLabel {{ color: #C9D2E6; }}
QLabel#namaApp {{ color: white; font-size: 18px; font-weight: 700; }}
QPushButton#menu {{ text-align: left; padding: 10px 12px; border: none; border-radius: 8px;
    color: #C9D2E6; background: transparent; font-size: 14px; font-weight: 500; }}
QPushButton#menu:hover {{ background: #1B2A55; }}
QPushButton#menu:checked {{ background: {BIRU}; color: white; }}
QPushButton#submenu {{ text-align: left; padding: 7px 12px 7px 18px; border: none; border-radius: 8px;
    color: #C9D2E6; background: transparent; font-size: 13px; font-weight: 500; }}
QPushButton#submenu:hover {{ background: #1B2A55; }}
QPushButton#submenu:checked {{ background: {BIRU}; color: white; }}
QLabel#judul {{ font-size: 28px; font-weight: 700; }}
QLabel#judulKartu {{ font-size: 15px; font-weight: 700; }}
QLabel#angkaBesar {{ font-size: 30px; font-weight: 700; }}
QLabel#labelKolom {{ color: {TEKS2}; font-size: 13px; }}
QLabel#kotakAbu {{ background: #F4F6FA; border-radius: 8px; padding: 10px; }}
QLabel#chipOranye {{ background: #FFEDD5; color: #9A3412; border-radius: 10px; padding: 3px 9px; font-size: 12px; font-weight: 600; }}
QLabel#chipKuning {{ background: #FEF3C7; color: #92400E; border-radius: 10px; padding: 3px 9px; font-size: 12px; font-weight: 600; }}
QLabel#chipHijau {{ background: #DCFCE7; color: #166534; border-radius: 10px; padding: 3px 9px; font-size: 13px; font-weight: 700; }}
QLabel#chipBiru {{ background: #E8EEFC; color: #1E3A8A; border-radius: 10px; padding: 3px 9px; font-size: 12px; font-weight: 700; }}
QLabel#chipAbu {{ background: #EEF1F5; color: #4B5565; border-radius: 10px; padding: 3px 9px; font-size: 12px; font-weight: 700; }}
QFrame#kartuPilih {{ background: white; border: 1px solid {GARIS}; border-radius: 10px; }}
QFrame#kartuPilih[aktif="true"] {{ background: #EEF3FE; border: 1px solid {BIRU}; }}
QFrame#peringatan {{ background: #FFFBEB; border: none; border-left: 3px solid #F59E0B; border-radius: 4px; }}
QFrame#kotakInfo {{ background: #F4F6FA; border: none; border-radius: 10px; }}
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
QPushButton#opsiPG {{ min-width: 52px; min-height: 38px; max-height: 38px; padding: 0 10px; }}
QPushButton#opsiPG:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#nomor {{ min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px; padding: 0; border-radius: 8px;
    font-weight: 600; }}
QPushButton#nomor:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#lingkaran {{ min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px; padding: 0;
    border-radius: 18px; font-weight: 600; }}
QPushButton#lingkaran:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#garisPutus {{ border: 1px dashed #94A3B8; color: {BIRU}; font-weight: 600; }}
QPushButton#hapusTeks {{ border: none; background: transparent; color: #B91C1C; font-weight: 600; }}
QPushButton#garisBiru {{ border: 1px solid {BIRU}; color: {BIRU}; font-weight: 600; }}
QPushButton#garisMerah {{ border: 1px solid #B91C1C; color: #B91C1C; font-weight: 600; }}
QTableWidget#bersih {{ border: none; border-radius: 0; background: white; }}
QTableWidget#bersih::item {{ border-bottom: 1px solid #EEF1F5; padding-left: 8px; }}
QTableWidget#bersih QHeaderView::section {{ background: white; color: {TEKS2}; font-size: 12px; font-weight: 600;
    border: none; border-bottom: 1px solid {GARIS}; padding: 8px 10px; }}
QProgressBar#mini {{ border: none; background: #E6EAF0; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar#mini::chunk {{ background: {BIRU}; border-radius: 4px; }}
QProgressBar#miniHijau {{ border: none; background: #E6EAF0; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar#miniHijau::chunk {{ background: #16A34A; border-radius: 4px; }}
QTabBar::tab {{ background: transparent; border: none; border-bottom: 2px solid transparent; padding: 10px 14px;
    color: {TEKS2}; font-weight: 600; }}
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
QPushButton#pil {{ border-radius: 17px; padding: 0 14px; min-height: 34px; max-height: 34px; font-weight: 600; }}
QPushButton#pil:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#pilUsul {{ border-radius: 17px; padding: 0 14px; min-height: 34px; max-height: 34px; font-weight: 600; border: 1px dashed #94A3B8; color: #4B5565; background: transparent; }}
QPushButton#pilUsul:checked {{ background: #E8EEFC; color: {BIRU}; border: 1px dashed {BIRU}; }}
QPushButton#skor {{ min-width: 54px; min-height: 40px; font-size: 16px; font-weight: 700; }}
QPushButton#skor:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QPushButton#huruf {{ min-width: 30px; max-width: 30px; min-height: 28px; padding: 2px; font-weight: 600; }}
QPushButton#huruf:checked {{ background: {BIRU}; color: white; border-color: {BIRU}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {{ padding: 8px 10px; border: 1px solid #CBD2DC;
    border-radius: 8px; background: white; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 20px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {BIRU}; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox::down-arrow {{ image: url({PANAH}); width: 12px; height: 12px; }}
QTableWidget {{ background: white; border: 1px solid {GARIS}; border-radius: 8px; gridline-color: {GARIS}; }}
QHeaderView::section {{ background: #F1F5F9; padding: 6px; border: none; border-bottom: 1px solid {GARIS};
    font-weight: 600; }}
QProgressBar {{ border: 1px solid {GARIS}; border-radius: 6px; background: white; height: 14px; text-align: center; }}
QProgressBar::chunk {{ background: {BIRU}; border-radius: 6px; }}
QLabel#lencana {{ background: #F59E0B; color: #111; border-radius: 9px; min-width: 18px; max-height: 18px;
    padding: 0 3px; font-size: 12px; font-weight: 700; qproperty-alignment: AlignCenter; }}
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
        self.setMargin(10)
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

    def __init__(self):
        super().__init__()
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
                it.widget().deleteLater()
        self.nilai = None
        for kunci, teks in pilihan:
            b = tombol(teks, nama="pilUsul" if kunci.startswith("~") else "pil")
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


# --- komponen tambahan sesuai mockup -------------------------------------------------------------
def chip(teks: str, warna: str = "oranye") -> QLabel:
    l = QLabel(teks)
    l.setObjectName("chip" + warna.capitalize())
    l.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    return l


def baris(*isi, jarak=10, regang=None) -> QWidget:
    """Satu baris widget. regang: indeks posisi spasi elastis (None = di akhir, -1 = tanpa)."""
    w = QWidget()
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

    def atur(self, i: int, n: int):
        while self.h.count():
            it = self.h.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.h.addWidget(QLabel(f"<b>{self.kata} {i + 1} dari {n}</b>&nbsp;&nbsp;"
                                f"<span style='color:{TEKS2}'>{n} {self.ket}</span>"))
        self.h.addStretch(1)
        mulai = max(0, min(i - 5, n - 12)) if n > 12 else 0
        for k in range(mulai, min(n, mulai + 12)):
            b = tombol(str(k + 1), lambda _=False, kk=k: self.pindah.emit(kk), "nomor")
            b.setCheckable(True)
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
    h = t.horizontalHeader().height() + sum(t.rowHeight(r) for r in range(t.rowCount())) + 4
    if maks:
        h = min(h, maks)
    t.setFixedHeight(max(h, 60))


def kolom(judul: str, w: QWidget, ket: str | None = None) -> QWidget:
    """Label di atas kolom isian (gaya formulir mockup)."""
    k = QWidget()
    v = QVBoxLayout(k)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(6)
    v.addWidget(label(judul, "labelKolom"))
    v.addWidget(w)
    if ket:
        v.addWidget(label(ket, "kecil"))
    return k


def kartu_judul(judul: str, kanan: QWidget | str | None = None, *isi, margin=18) -> QFrame:
    """Kartu dengan baris judul + garis pemisah (seperti 'A. Pilihan ganda' di mockup)."""
    f = QFrame()
    f.setObjectName("kartu")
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
    garis = QFrame()
    garis.setFixedHeight(1)
    garis.setStyleSheet(f"background:{GARIS};")
    v.addWidget(garis)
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
