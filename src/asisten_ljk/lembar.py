"""Pembuat lembar jawab (PDF) dan layout-nya.

PDF dan layout selalu dibuat dalam satu langkah dari fungsi yang sama,
sehingga keduanya tidak mungkin berbeda.

Koordinat layout: satuan pt (1/72 inci), titik asal kiri-atas halaman A4.

Desain (keputusan 2026-12-05):
- Semua pilihan berupa kotak yang disilang (X): No. Absen, PG, dan kotak
  nilai 1/2 di bawah nomor uraian (kotak 1/2 diisi guru).
- Guru mencoret nomor soal untuk nilai 0. Aturan guru tidak dicetak.
- Kotak isian/uraian bergaris tipis, jarak 8 mm.
- Enam penanda ArUco bernomor per halaman (4 sudut + tengah kiri/kanan),
  15 mm dari tepi kertas; cukup 2 yang terbaca untuk meluruskan.
- QR berisi kode ujian, versi, dan halaman; kode yang sama juga dicetak.
"""
from __future__ import annotations

import io
import math
from pathlib import Path

from reportlab.lib.colors import Color, black
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.graphics.barcode import qr as rl_qr
from reportlab.graphics.shapes import Drawing
from reportlab.graphics import renderPDF

from . import NAMA_APLIKASI

ASET = Path(__file__).resolve().parent / "aset"
_FONT_SIAP = False


def _font():
    global _FONT_SIAP
    if not _FONT_SIAP:
        pdfmetrics.registerFont(TTFont("LJK", str(ASET / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("LJK-B", str(ASET / "DejaVuSans-Bold.ttf")))
        _FONT_SIAP = True


W, H = A4
MM = 72 / 25.4
PENANDA = 28.0            # sisi penanda ArUco (pt), sekitar 9,9 mm
TEPI = 15 * MM            # jarak penanda dari tepi kertas
X0 = TEPI + PENANDA + 12  # batas kiri isi
X1 = W - X0               # batas kanan isi
Y_BAWAH = H - TEPI - 62  # ruang QR kedua di bawah
BARIS = 8 * MM            # jarak garis tulis
KOTAK = 14.0              # sisi kotak silang
JARAK_KOTAK = 20.0
PG_BARIS = 20.0
ABU = Color(0.45, 0.45, 0.45)
ABU_MUDA = Color(0.62, 0.62, 0.62)
GARIS_TIPIS = Color(0.72, 0.72, 0.72)
MAKS_HALAMAN = 3
BATAS = {"pg": 50, "isian": 20, "uraian": 10}
PREFIKS_QR = "ALJK"


def posisi_penanda(hal: int) -> dict[int, tuple[float, float]]:
    """id ArUco -> (x, y) kiri-atas penanda untuk halaman `hal` (1..3)."""
    dasar = (hal - 1) * 6
    kanan = W - TEPI - PENANDA
    bawah = H - TEPI - PENANDA
    tengah = H / 2 - PENANDA / 2
    return {
        dasar + 0: (TEPI, TEPI),
        dasar + 1: (kanan, TEPI),
        dasar + 2: (TEPI, bawah),
        dasar + 3: (kanan, bawah),
        dasar + 4: (TEPI, tengah),
        dasar + 5: (kanan, tengah),
    }


def isi_qr(ujian_id: str, versi: int, hal: int) -> str:
    return f"{PREFIKS_QR}|{ujian_id}|{versi}|{hal}"


def urai_qr(teks: str):
    """'ALJK|K7Q2M9|1|2' -> ('K7Q2M9', 1, 2) atau None."""
    try:
        bag = teks.strip().split("|")
        if len(bag) == 4 and bag[0] == PREFIKS_QR:
            return bag[1], int(bag[2]), int(bag[3])
    except (ValueError, AttributeError):
        pass
    return None


def nomor_soal(susunan: dict) -> dict[str, list[int]]:
    n_pg, n_is, n_ur = susunan["pg"], susunan["isian"], susunan["uraian"]
    return {
        "pg": list(range(1, n_pg + 1)),
        "isian": list(range(n_pg + 1, n_pg + n_is + 1)),
        "uraian": list(range(n_pg + n_is + 1, n_pg + n_is + n_ur + 1)),
    }


def periksa_susunan(susunan: dict) -> None:
    for k, maks in BATAS.items():
        n = int(susunan.get(k, 0))
        if n < 0 or n > maks:
            raise ValueError(f"Jumlah {k} harus 0 sampai {maks}.")
    if susunan["pg"] + susunan["isian"] + susunan["uraian"] == 0:
        raise ValueError("Lembar jawab harus punya minimal satu soal.")
    if susunan.get("opsi", "ABCD") not in ("ABC", "ABCD"):
        raise ValueError("Pilihan PG harus A-C atau A-D.")


# ---------------------------------------------------------------------------
# Perencanaan halaman (tanpa menggambar)
# ---------------------------------------------------------------------------
Y_ISI = 222.0  # isi soal dimulai di bawah kepala + identitas
JUDUL_BAGIAN = 22.0


def _kolom_pg(n: int) -> int:
    return 3 if n <= 36 else 4


def _tinggi_pg(n: int) -> float:
    if n == 0:
        return 0
    baris = math.ceil(n / _kolom_pg(n))
    return JUDUL_BAGIAN + baris * PG_BARIS + 8


def _tinggi_isian(n: int, baris_tulis: int) -> float:
    if n == 0:
        return 0
    return JUDUL_BAGIAN + math.ceil(n / 2) * (baris_tulis * BARIS + 6) + 4


def rencana_halaman(susunan: dict) -> list[dict]:
    """Bagi bagian soal ke halaman. Hasil: daftar halaman berisi bagian."""
    periksa_susunan(susunan)
    no = nomor_soal(susunan)
    ruang = Y_BAWAH - Y_ISI
    hal1: dict = {"pg": no["pg"], "isian": [], "isian_baris": 2, "uraian": [], "uraian_baris": 0}
    sisa = ruang - _tinggi_pg(len(no["pg"]))
    isian_dipindah = False
    if no["isian"]:
        if _tinggi_isian(len(no["isian"]), 2) <= sisa:
            hal1["isian"] = no["isian"]
        elif _tinggi_isian(len(no["isian"]), 1) <= sisa:
            hal1["isian"], hal1["isian_baris"] = no["isian"], 1
        else:
            isian_dipindah = True
    halaman = [hal1]
    if not isian_dipindah and not no["uraian"]:
        return halaman

    antre_isian = no["isian"] if isian_dipindah else []
    antre_uraian = list(no["uraian"])
    while antre_isian or antre_uraian:
        if len(halaman) >= MAKS_HALAMAN:
            raise ValueError("Soal terlalu banyak untuk lembar jawab (maksimal 3 halaman).")
        h = {"pg": [], "isian": [], "isian_baris": 2, "uraian": [], "uraian_baris": 0}
        sisa = ruang
        if antre_isian:
            for baris_tulis in (2, 1):
                muat = antre_isian
                while muat and _tinggi_isian(len(muat), baris_tulis) > sisa:
                    muat = muat[:-2] if len(muat) > 2 else muat[:-1]
                if len(muat) == len(antre_isian) or baris_tulis == 1:
                    break
            h["isian"], h["isian_baris"] = muat, baris_tulis
            antre_isian = antre_isian[len(muat):]
            sisa -= _tinggi_isian(len(muat), baris_tulis)
        if antre_uraian and not antre_isian:
            tersedia = sisa - JUDUL_BAGIAN - 4
            per_soal_min = 2 * BARIS + 8
            muat_n = min(len(antre_uraian), int(tersedia // per_soal_min))
            if muat_n > 0:
                baris_tulis = int(((tersedia / muat_n) - 8) // BARIS)
                h["uraian"] = antre_uraian[:muat_n]
                h["uraian_baris"] = max(2, min(8, baris_tulis))
                antre_uraian = antre_uraian[muat_n:]
        if not (h["isian"] or h["uraian"]):
            raise ValueError("Susunan soal tidak muat di lembar jawab.")
        halaman.append(h)
    return halaman


# ---------------------------------------------------------------------------
# Menggambar
# ---------------------------------------------------------------------------
class _Kanvas:
    def __init__(self, c: canvas.Canvas):
        self.c = c

    def teks(self, x, y, s, font="LJK", size=10, warna=black, rata="kiri"):
        c = self.c
        c.setFillColor(warna)
        c.setFont(font, size)
        yy = H - y
        if rata == "tengah":
            c.drawCentredString(x, yy, s)
        elif rata == "kanan":
            c.drawRightString(x, yy, s)
        else:
            c.drawString(x, yy, s)
        c.setFillColor(black)

    def kotak(self, x, y, w, h, tebal=1.0, isi=None, garis=black, r=0):
        c = self.c
        c.setLineWidth(tebal)
        c.setStrokeColor(garis if garis is not None else black)
        if isi is not None:
            c.setFillColor(isi)
        if r:
            c.roundRect(x, H - y - h, w, h, r, stroke=1 if garis is not None else 0,
                        fill=1 if isi is not None else 0)
        else:
            c.rect(x, H - y - h, w, h, stroke=1 if garis is not None else 0,
                   fill=1 if isi is not None else 0)
        c.setFillColor(black)
        c.setStrokeColor(black)

    def garis(self, x1, y1, x2, y2, tebal=0.6, warna=GARIS_TIPIS):
        c = self.c
        c.setLineWidth(tebal)
        c.setStrokeColor(warna)
        c.line(x1, H - y1, x2, H - y2)
        c.setStrokeColor(black)


def _gambar_penanda(k: _Kanvas, hal: int, L: dict) -> None:
    import cv2

    kamus = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    L["penanda"] = {}
    for mid, (x, y) in posisi_penanda(hal).items():
        sel = cv2.aruco.generateImageMarker(kamus, mid, 6)
        s = PENANDA / 6
        k.c.setFillColor(black)
        for i in range(6):
            for j in range(6):
                if sel[i, j] < 128:
                    k.c.rect(x + j * s, H - (y + (i + 1) * s), s + 0.02, s + 0.02, stroke=0, fill=1)
        L["penanda"][str(mid)] = [x, y, PENANDA]


def kotak_qr() -> list[float]:
    """QR utama di kanan atas (x, y, sisi) dalam pt."""
    return [W - TEPI - PENANDA - 16 - 72.0, TEPI - 2, 72.0]


def kotak_qr2() -> list[float]:
    """QR cadangan di kanan bawah, untuk kertas yang bergeser ke atas."""
    return [W - TEPI - PENANDA - 16 - 50.0, H - TEPI - 50.0, 50.0]


def _gambar_qr_kecil(k: _Kanvas, data: str, L: dict) -> None:
    x, y, ukuran = kotak_qr2()
    w = rl_qr.QrCodeWidget(data)
    w.barLevel = "M"
    w.barBorder = 2
    b = w.getBounds()
    bw, bh = b[2] - b[0], b[3] - b[1]
    d = Drawing(ukuran, ukuran, transform=[ukuran / bw, 0, 0, ukuran / bh, 0, 0])
    d.add(w)
    renderPDF.draw(d, k.c, x, H - y - ukuran)
    L["qr2"] = [x, y, ukuran]


def _gambar_qr(k: _Kanvas, data: str, L: dict) -> None:
    x, y, ukuran = kotak_qr()
    w = rl_qr.QrCodeWidget(data)
    w.barLevel = "M"
    w.barBorder = 2
    b = w.getBounds()
    bw, bh = b[2] - b[0], b[3] - b[1]
    d = Drawing(ukuran, ukuran, transform=[ukuran / bw, 0, 0, ukuran / bh, 0, 0])
    d.add(w)
    renderPDF.draw(d, k.c, x, H - y - ukuran)
    kode = data.replace("|", "-")
    k.teks(x + ukuran / 2, y + ukuran + 7, kode, size=6, warna=ABU, rata="tengah")
    L["qr"] = [x, y, ukuran]
    L["qr_isi"] = data


def _kepala(k: _Kanvas, ident: dict, mapel: str, hal: int, n_hal: int, L: dict, qr_data: str) -> None:
    _gambar_qr(k, qr_data, L)
    tengah = (X0 + L["qr"][0] - 8) / 2
    k.teks(tengah, TEPI + 14, (ident.get("sekolah") or "").upper(), "LJK-B", 12.5, rata="tengah")
    k.teks(tengah, TEPI + 30, ident.get("asesmen") or "", "LJK-B", 10.5, rata="tengah")
    baris3 = " · ".join(
        s for s in [
            f"Tahun Pelajaran {ident['tahun_pelajaran']}" if ident.get("tahun_pelajaran") else "",
            ident.get("semester") and f"Semester {ident['semester']}",
            f"Kelas {ident['kelas']}" if ident.get("kelas") else "",
            mapel,
        ] if s)
    k.teks(tengah, TEPI + 45, baris3, size=9.5, rata="tengah")
    k.teks(tengah, TEPI + 60, f"LEMBAR JAWABAN · Halaman {hal} dari {n_hal}", "LJK-B", 9,
           warna=ABU, rata="tengah")
    k.garis(X0, 126, X1, 126, 1.0, black)


def _identitas(k: _Kanvas, L: dict) -> None:
    y = 136
    k.teks(X0, y + 6, "Beri tanda silang (X) pada kotak No. Absen dan jawaban pilihan ganda.",
           size=8.5, warna=ABU)
    # Nama siswa + kotak tulis No. Absen
    y = 150
    k.teks(X0, y + 15, "Nama siswa", "LJK-B", 10)
    k.kotak(X0 + 72, y, 226, 22, 1)
    L["nama"] = [X0 + 72, y, 226, 22]
    xt = X1 - 2 * 24 - 4
    k.teks(xt - 8, y + 15, "No. Absen", "LJK-B", 10, rata="kanan")
    L["absen_tulis"] = []
    for i in range(2):
        k.kotak(xt + i * 26, y - 2, 24, 26, 1)
        L["absen_tulis"].append([xt + i * 26, y - 2, 24, 26])
    # Kotak silang No. Absen
    y = 186
    absen: dict = {"puluhan": {}, "satuan": {}}
    k.teks(X0, y + 11, "Puluhan", size=9)
    for i in range(5):
        x = X0 + 48 + i * JARAK_KOTAK
        _kotak_pilihan(k, x, y, str(i))
        absen["puluhan"][str(i)] = [x, y, KOTAK]
    xs = X0 + 48 + 5 * JARAK_KOTAK + 22
    k.teks(xs, y + 11, "Satuan", size=9)
    for i in range(10):
        x = xs + 42 + i * JARAK_KOTAK
        _kotak_pilihan(k, x, y, str(i))
        absen["satuan"][str(i)] = [x, y, KOTAK]
    L["absen"] = absen
    L.setdefault("blok", []).append({"nama": "absen", "kotak": [X0 - 4, 146, X1 - X0 + 8, 60]})


def _kotak_pilihan(k: _Kanvas, x, y, label, tebal=1.0):
    k.kotak(x, y, KOTAK, KOTAK, tebal)
    k.teks(x + KOTAK / 2, y + KOTAK / 2 + 3.2, label, size=8.5, warna=ABU_MUDA, rata="tengah")


def _judul_bagian(k: _Kanvas, y, huruf, judul):
    k.teks(X0, y + 12, f"{huruf}. {judul}", "LJK-B", 10.5)


def _bagian_pg(k: _Kanvas, y, nomor: list[int], opsi: str, huruf: str, L: dict) -> float:
    _judul_bagian(k, y, huruf, "PILIHAN GANDA")
    y += JUDUL_BAGIAN
    kol = _kolom_pg(len(nomor))
    lebar_kol = (X1 - X0) / kol
    baris = math.ceil(len(nomor) / kol)
    pg = L.setdefault("pg", {})
    for idx, n in enumerate(nomor):
        r, cidx = divmod(idx, kol)
        xk = X0 + cidx * lebar_kol
        yy = y + r * PG_BARIS
        k.teks(xk + 22, yy + 11, f"{n}.", "LJK-B", 10, rata="kanan")
        pg[str(n)] = {}
        for j, hrf in enumerate(opsi):
            x = xk + 28 + j * JARAK_KOTAK
            _kotak_pilihan(k, x, yy, hrf)
            pg[str(n)][hrf] = [x, yy, KOTAK]
    for cidx in range(kol):
        L.setdefault("blok", []).append({
            "nama": f"pg-{cidx + 1}",
            "kotak": [X0 + cidx * lebar_kol, y - 4, lebar_kol, baris * PG_BARIS + 4]})
    return y + baris * PG_BARIS + 8


def _kotak_tulis(k: _Kanvas, x, y, w, baris_tulis):
    h = baris_tulis * BARIS
    k.kotak(x, y, w, h, 1.0)
    for i in range(1, baris_tulis):
        k.garis(x + 4, y + i * BARIS, x + w - 4, y + i * BARIS)
    return h


def _bagian_isian(k: _Kanvas, y, nomor: list[int], baris_tulis: int, huruf: str, L: dict) -> float:
    _judul_bagian(k, y, huruf, "ISIAN")
    y += JUDUL_BAGIAN
    lebar = (X1 - X0 - 12) / 2
    tinggi = baris_tulis * BARIS
    isian = L.setdefault("isian", {})
    baris = math.ceil(len(nomor) / 2)
    for idx, n in enumerate(nomor):
        r, cidx = divmod(idx, 2)
        xk = X0 + cidx * (lebar + 12)
        yy = y + r * (tinggi + 6)
        k.teks(xk + 22, yy + 15, f"{n}.", "LJK-B", 11, rata="kanan")
        _kotak_tulis(k, xk + 28, yy, lebar - 28, baris_tulis)
        isian[str(n)] = {"kotak": [xk + 28, yy, lebar - 28, tinggi], "nomor": [xk, yy, 27, min(tinggi, 22)]}
    L.setdefault("blok", []).append({"nama": f"isian-{nomor[0]}",
                                     "kotak": [X0 - 2, y - 2, X1 - X0 + 4, baris * (tinggi + 6) + 2]})
    return y + baris * (tinggi + 6) + 4


def _bagian_uraian(k: _Kanvas, y, nomor: list[int], baris_tulis: int, huruf: str, L: dict) -> float:
    _judul_bagian(k, y, huruf, "URAIAN")
    y += JUDUL_BAGIAN
    tinggi = baris_tulis * BARIS
    lebar_no = 46
    uraian = L.setdefault("uraian", {})
    y_awal = y
    for n in nomor:
        k.kotak(X0, y, X1 - X0, tinggi, 1.0)
        k.garis(X0 + lebar_no, y, X0 + lebar_no, y + tinggi, 1.0, black)
        for i in range(1, baris_tulis):
            k.garis(X0 + lebar_no + 4, y + i * BARIS, X1 - 4, y + i * BARIS)
        k.teks(X0 + lebar_no / 2, y + 15, str(n), "LJK-B", 12, rata="tengah")
        skor = {}
        for j, lbl in enumerate(("1", "2")):
            x = X0 + 7 + j * 18
            _kotak_pilihan(k, x, y + 24, lbl, 0.9)
            skor[lbl] = [x, y + 24, KOTAK]
        uraian[str(n)] = {"kotak": [X0 + lebar_no, y, X1 - X0 - lebar_no, tinggi],
                          "nomor": [X0 + 4, y + 2, lebar_no - 8, 18], "skor": skor}
        y += tinggi + 8
    L.setdefault("blok", []).append({"nama": f"uraian-{nomor[0]}",
                                     "kotak": [X0 - 2, y_awal - 2, X1 - X0 + 4, y - y_awal]})
    return y


def buat_lembar(path_pdf: Path | str | None, *, ujian_id: str, versi: int, mapel: str,
                identitas: dict, susunan: dict) -> tuple[dict, bytes]:
    """Gambar lembar jawab. Mengembalikan (layout, isi PDF)."""
    _font()
    rencana = rencana_halaman(susunan)
    opsi = susunan.get("opsi", "ABCD")
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"Lembar Jawaban {mapel}")
    c.setAuthor(NAMA_APLIKASI)
    c.setCreator(NAMA_APLIKASI)
    k = _Kanvas(c)
    layout = {
        "format": "ALJK-1",
        "satuan": "pt",
        "asal": "kiri-atas",
        "ukuran": [W, H],
        "ujian_id": ujian_id,
        "versi": versi,
        "mapel": mapel,
        "susunan": dict(susunan, opsi=opsi),
        "nomor": nomor_soal(susunan),
        "halaman": {},
    }
    n_hal = len(rencana)
    huruf_iter = iter("ABCDEF")
    huruf_bagian = {}
    for bag in ("pg", "isian", "uraian"):
        if susunan[bag]:
            huruf_bagian[bag] = next(huruf_iter)
    for i, r in enumerate(rencana, start=1):
        L: dict = {}
        _gambar_penanda(k, i, L)
        _kepala(k, identitas, mapel, i, n_hal, L, isi_qr(ujian_id, versi, i))
        _identitas(k, L)
        y = Y_ISI
        if r["pg"]:
            y = _bagian_pg(k, y, r["pg"], opsi, huruf_bagian["pg"], L) + 6
        if r["isian"]:
            y = _bagian_isian(k, y, r["isian"], r["isian_baris"], huruf_bagian["isian"], L) + 6
        if r["uraian"]:
            y = _bagian_uraian(k, y, r["uraian"], r["uraian_baris"], huruf_bagian["uraian"], L)
        pesan = ("Lanjutkan ke halaman berikutnya." if i < n_hal
                 else "Periksa lagi jawabanmu sebelum dikumpulkan.")
        k.teks(W / 2, H - TEPI - 8, pesan, size=8, warna=ABU, rata="tengah")
        _gambar_qr_kecil(k, isi_qr(ujian_id, versi, i), L)
        layout["halaman"][str(i)] = L
        c.showPage()
    c.save()
    data = buf.getvalue()
    if path_pdf:
        Path(path_pdf).write_bytes(data)
    return layout, data
