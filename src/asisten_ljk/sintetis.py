"""Pembuat lembar jawab sintetis (pura-pura sudah diisi dan dipindai).

Dipakai untuk uji otomatis dan untuk mencoba aplikasi tanpa lembar siswa
sungguhan. Cacat scanner bisa ditiru: geser, miring, resolusi rendah,
hitam jadi abu-abu, tepi terpotong, dan tinta guru yang pucat.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass
class IsiSiswa:
    absen: int | None
    pg: dict[int, str] = field(default_factory=dict)        # nomor -> huruf ("" = kosong, "AB" = ganda)
    isian: dict[int, str] = field(default_factory=dict)     # nomor -> teks ("" = kosong)
    uraian: dict[int, str] = field(default_factory=dict)
    coret: set[int] = field(default_factory=set)            # nomor dicoret guru
    skor_guru: dict[int, int] = field(default_factory=dict)  # uraian -> 1/2 disilang guru
    hapusan: dict[int, str] = field(default_factory=dict)   # PG: silang yang dihapus (tipis)


@dataclass
class Cacat:
    dpi: int = 200
    sudut: float = 0.0
    geser_mm: tuple[float, float] = (0.0, 0.0)
    hitam: int = 0          # 0..100: hitam cetakan terekam abu-abu
    derau: float = 0.0
    potong_atas_mm: float = 0.0
    tinta_guru: int = 170   # makin tinggi makin pucat (0 hitam, 255 putih)
    terbalik: bool = False


def render_pdf(pdf_bytes: bytes, dpi: int) -> list[np.ndarray]:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        out = []
        for i in range(len(pdf)):
            g = pdf[i].render(scale=dpi / 72, grayscale=True).to_numpy()
            if g.ndim == 3:
                g = cv2.cvtColor(g, cv2.COLOR_BGR2GRAY)
            out.append(np.ascontiguousarray(g))
        return out
    finally:
        pdf.close()


def _silang(img, x, y, s, f, warna=70, tebal_pt=1.3, rng=None):
    rng = rng or random
    j = lambda: rng.uniform(-1.2, 1.2)
    p = lambda a, b: (int((a + j()) * f), int((b + j()) * f))
    t = max(1, int(round(tebal_pt * f)))
    m = s * 0.12
    cv2.line(img, p(x + m, y + m), p(x + s - m, y + s - m), warna, t, cv2.LINE_AA)
    cv2.line(img, p(x + s - m, y + m), p(x + m, y + s - m), warna, t, cv2.LINE_AA)


def _tulis(img, rect, teks, f, warna=80):
    x, y, w, h = rect
    if not teks:
        return
    skala = 0.55 * f / 3.0 * 2.2
    cv2.putText(img, teks, (int((x + 6) * f), int((y + min(h, 22) - 6) * f)),
                cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, skala, warna, max(1, int(f * 0.6)), cv2.LINE_AA)


def isi_halaman(gambar: np.ndarray, layout_hal: dict, isi: IsiSiswa, dpi: int,
                tinta_guru: int = 170, seed: int = 0) -> np.ndarray:
    rng = random.Random(seed)
    img = gambar.copy()
    f = dpi / 72.0
    L = layout_hal
    if isi.absen is not None:
        pul, sat = divmod(isi.absen, 10)
        x, y, s = L["absen"]["puluhan"][str(pul)]
        _silang(img, x, y, s, f, rng=rng)
        x, y, s = L["absen"]["satuan"][str(sat)]
        _silang(img, x, y, s, f, rng=rng)
        _tulis(img, L["absen_tulis"][0], str(pul), f)
        _tulis(img, L["absen_tulis"][1], str(sat), f)
    _tulis(img, L["nama"], "Siswa Contoh", f)
    for no, kotak in L.get("pg", {}).items():
        for h in isi.pg.get(int(no), ""):
            if h in kotak:
                x, y, s = kotak[h]
                _silang(img, x, y, s, f, rng=rng)
        for h in isi.hapusan.get(int(no), ""):
            if h in kotak:
                x, y, s = kotak[h]
                _silang(img, x, y, s, f, warna=215, tebal_pt=1.0, rng=rng)
    for no, el in L.get("isian", {}).items():
        _tulis(img, el["kotak"], isi.isian.get(int(no), ""), f)
        if int(no) in isi.coret:
            _coret(img, el["nomor"], f, tinta_guru, rng)
    for no, el in L.get("uraian", {}).items():
        teks = isi.uraian.get(int(no), "")
        if teks:
            _tulis(img, el["kotak"], teks, f)
        if int(no) in isi.coret:
            _coret(img, el["nomor"], f, tinta_guru, rng)
        sk = isi.skor_guru.get(int(no))
        if sk in (1, 2):
            x, y, s = el["skor"][str(sk)]
            _silang(img, x, y, s, f, warna=tinta_guru, tebal_pt=1.1, rng=rng)
    return img


def _coret(img, rect, f, warna, rng):
    """Guru mencoret nomor dengan garis miring tajam (/)."""
    x, y, w, h = rect
    cx, cy = x + 12, y + h / 2
    sudut = math.radians(rng.uniform(55, 75))
    pj = 14
    p1 = (int((cx - pj * math.cos(sudut)) * f), int((cy + pj * math.sin(sudut)) * f))
    p2 = (int((cx + pj * math.cos(sudut)) * f), int((cy - pj * math.sin(sudut)) * f))
    cv2.line(img, p1, p2, warna, max(1, int(1.3 * f)), cv2.LINE_AA)


def pindai(gambar: np.ndarray, dpi_asal: int, c: Cacat, seed: int = 0) -> np.ndarray:
    """Tiru hasil scanner dari gambar halaman."""
    rng = np.random.default_rng(seed)
    img = gambar.astype(np.float32)
    if c.hitam:
        img = c.hitam + img * (255 - c.hitam) / 255.0
    h, w = img.shape
    pusat = (w / 2, h / 2)
    M = cv2.getRotationMatrix2D(pusat, c.sudut, 1.0)
    px = dpi_asal / 25.4
    M[0, 2] += c.geser_mm[0] * px
    M[1, 2] += c.geser_mm[1] * px
    img = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                         borderValue=40)
    if c.potong_atas_mm:
        img = img[int(c.potong_atas_mm * px):, :]
    if c.dpi != dpi_asal:
        f = c.dpi / dpi_asal
        img = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    if c.derau:
        img = img + rng.normal(0, c.derau, img.shape)
    img = np.clip(img, 0, 255).astype(np.uint8)
    if c.terbalik:
        img = cv2.rotate(img, cv2.ROTATE_180)
    return img
