"""Uji deteksi scan dobel pada lembar tanpa templat (versi 0)."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from asisten_ljk import baca
from asisten_ljk.data import Ujian
from asisten_ljk.proses import _korelasi, _peta_tinta, pisah_scan_dobel

KOTAK_Y = [150, 285, 420, 555, 690]
KOTAK_H = 120


def cetakan(h: int = 850, w: int = 600) -> np.ndarray:
    """Gambar LJK versi 0 kosong dengan cetakan hitam dominan."""
    img = np.full((h, w), 255, dtype=np.uint8)
    # 4 kotak hitam sudut
    for x0, y0 in ((15, 15), (w - 45, 15), (15, h - 45), (w - 45, h - 45)):
        cv2.rectangle(img, (x0, y0), (x0 + 30, y0 + 30), 30, -1)
    # Blok teks judul
    judul = [
        "LEMBAR JAWABAN URAIAN BAHASA SUNDA",
        "PENILAIAN AKHIR SEMESTER - KELAS III",
        "Jawablah pertanyaan di bawah ini dengan jelas",
        "pada kotak yang telah disediakan.",
    ]
    for i, baris in enumerate(judul):
        cv2.putText(img, baris, (60, 42 + i * 24), cv2.FONT_HERSHEY_SIMPLEX, 0.58, 30, 2, cv2.LINE_AA)
    cv2.line(img, (30, 128), (w - 30, 128), 30, 3)
    # 5 kotak besar bergaris tebal beserta garis bantu
    for idx, y0 in enumerate(KOTAK_Y, start=1):
        cv2.rectangle(img, (30, y0), (w - 30, y0 + KOTAK_H), 30, 3)
        cv2.putText(img, f"{idx}.", (40, y0 + 26), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 30, 2, cv2.LINE_AA)
        for g in (35, 63, 91):
            cv2.line(img, (40, y0 + g), (w - 40, y0 + g), 30, 2)
    return img


def tulisan(img: np.ndarray, seed: int) -> np.ndarray:
    """Tambahkan coretan tangan acak tipis di dalam kotak."""
    out = img.copy()
    rng = np.random.default_rng(seed)
    for y0 in KOTAK_Y:
        for _ in range(2):
            n_titik = int(rng.integers(5, 8))
            xs = np.sort(rng.integers(65, 535, size=n_titik))
            ys = rng.integers(y0 + 18, y0 + KOTAK_H - 12, size=n_titik)
            pts = np.column_stack((xs, ys)).reshape(-1, 1, 2)
            cv2.polylines(out, [pts], False, 90, 2, cv2.LINE_AA)
        tx = int(rng.integers(80, 380))
        ty = int(rng.integers(y0 + 30, y0 + KOTAK_H - 15))
        cv2.putText(out, f"jwb {seed}", (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.5, 90, 2, cv2.LINE_AA)
    return out


def tambah(u: Ujian, img: np.ndarray, absen: int, hal: int, tanda: int, nama: str) -> int:
    baca.simpan_jpg(u.folder / "3_terbaca" / nama, img)
    return u.tambah_lembar(
        berkas_asli=nama,
        halaman_berkas=0,
        sidik=nama,
        versi=0,
        hal=hal,
        absen=absen,
        absen_status="ok",
        bacaan={},
        tanda_guru=tanda,
        berkas_lurus=str(Path("3_terbaca") / nama),
    )


def test_versi0_beda_siswa_absen_sama_bukan_dobel(tmp_path: Path):
    u = Ujian.buat(tmp_path / "kelas", "Bahasa Sunda", {"kelas": "III A"})
    try:
        dasar = cetakan()
        tambah(u, tulisan(dasar, 1), absen=1, hal=2, tanda=1, nama="a1.jpg")
        tambah(u, tulisan(dasar, 2), absen=2, hal=2, tanda=1, nama="a2.jpg")
        tambah(u, tulisan(dasar, 3), absen=3, hal=2, tanda=1, nama="a3.jpg")
        id6a = tambah(u, tulisan(dasar, 4), absen=6, hal=2, tanda=1, nama="a6a.jpg")
        id6b = tambah(u, tulisan(dasar, 5), absen=6, hal=2, tanda=2, nama="a6b.jpg")

        p6a = _peta_tinta(u, u.satu_lembar(id6a), {})
        p6b = _peta_tinta(u, u.satu_lembar(id6b), {})
        assert p6a is not None and p6b is not None
        assert _korelasi(p6a, p6b) >= 0.80

        assert pisah_scan_dobel(u) == 0
        assert u.satu_lembar(id6a)["status"] == "aktif"
        assert u.satu_lembar(id6b)["status"] == "aktif"
    finally:
        u.tutup()


def test_versi0_kertas_sama_dipindai_ulang_tetap_dobel(tmp_path: Path):
    u = Ujian.buat(tmp_path / "kelas", "Bahasa Sunda", {"kelas": "III A"})
    try:
        dasar = cetakan()
        tambah(u, tulisan(dasar, 1), absen=1, hal=2, tanda=1, nama="a1.jpg")
        tambah(u, tulisan(dasar, 2), absen=2, hal=2, tanda=1, nama="a2.jpg")
        tambah(u, tulisan(dasar, 3), absen=3, hal=2, tanda=1, nama="a3.jpg")
        img6 = tulisan(dasar, 4)
        id6_asli = tambah(u, img6, absen=6, hal=2, tanda=2, nama="a6_asli.jpg")

        rng = np.random.default_rng(99)
        derau = rng.normal(0.0, 4.0, size=img6.shape)
        salinan = np.clip(np.roll(img6, 2, axis=1).astype(np.float32) + derau, 0, 255).astype(np.uint8)
        id6_salinan = tambah(u, salinan, absen=6, hal=2, tanda=5, nama="a6_salinan.jpg")

        assert pisah_scan_dobel(u) == 1
        assert u.satu_lembar(id6_asli)["status"] == "scan_dobel"
        assert u.satu_lembar(id6_salinan)["status"] == "aktif"
    finally:
        u.tutup()


def test_versi0_tanpa_latar_tidak_dipindah(tmp_path: Path):
    u = Ujian.buat(tmp_path / "kelas", "Bahasa Sunda", {"kelas": "III A"})
    try:
        img = tulisan(cetakan(), 7)
        id1 = tambah(u, img, absen=6, hal=2, tanda=1, nama="a6_1.jpg")
        id2 = tambah(u, img, absen=6, hal=2, tanda=3, nama="a6_2.jpg")

        assert pisah_scan_dobel(u) == 0
        assert u.satu_lembar(id1)["status"] == "aktif"
        assert u.satu_lembar(id2)["status"] == "aktif"
    finally:
        u.tutup()
