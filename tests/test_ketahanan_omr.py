"""Uji ketahanan & kalibrasi OMR sesuai syarat non-fungsional PRD:
- Miring ±5°, geser ±15 mm, terbalik 180°, sudut terpotong
- Resolusi 200, 300, 600 dpi
- Cetakan pucat, derau scanner, tinta guru pucat, bekas hapusan pensil
- Susunan ekstrem 3 halaman (50 PG, 20 Isian, 10 Uraian) & A–C
- Benchmark 40 lembar (< 120 detik, akurasi >= 99,9%, 0 salah nilai diam-diam)
"""
from __future__ import annotations

import time

import numpy as np
import pytest

from asisten_ljk import baca, sintetis as si
from asisten_ljk.nilai import hitung
from asisten_ljk.proses import Penilai
from bantu import KUNCI_PG, pengaturan, scan_siswa, ujian_contoh

KUNCI = KUNCI_PG + "B"


def _isi_standar(absen: int, **kw) -> si.IsiSiswa:
    pg = {i + 1: KUNCI[i] for i in range(20)}
    data = dict(
        absen=absen,
        pg=pg,
        isian={n: "jawab" for n in range(21, 31)},
        uraian={n: "jawaban uraian siswa" for n in range(31, 36)},
        skor_guru={n: 2 for n in range(31, 36)},
    )
    data.update(kw)
    return si.IsiSiswa(**data)


@pytest.mark.parametrize("nama,cacat", [
    ("miring_pos5", si.Cacat(dpi=200, sudut=5.0)),
    ("miring_neg5", si.Cacat(dpi=200, sudut=-5.0)),
    ("geser_kanan_15mm", si.Cacat(dpi=200, geser_mm=(15.0, 0.0))),
    ("geser_kiri_15mm", si.Cacat(dpi=200, geser_mm=(-15.0, 0.0))),
    ("geser_bawah_15mm", si.Cacat(dpi=200, geser_mm=(0.0, 15.0))),
    ("geser_atas_15mm", si.Cacat(dpi=200, geser_mm=(0.0, -15.0))),
    ("terbalik_180", si.Cacat(dpi=200, terbalik=True, sudut=2.0)),
    ("dpi_300", si.Cacat(dpi=300, sudut=-1.5)),
    ("dpi_600", si.Cacat(dpi=600, sudut=1.0)),
    ("pucat_derau_tinta_tipis", si.Cacat(dpi=200, hitam=85, derau=8.0, tinta_guru=205)),
])
def test_ketahanan_cacat_ekstrem(tmp_path, nama, cacat):
    peng = pengaturan(tmp_path)
    u = ujian_contoh(peng)
    scan = tmp_path / "scanner"
    scan.mkdir()
    isi = _isi_standar(14, coret={25, 33}, skor_guru={31: 2, 32: 1, 34: 2, 35: 1})
    berkas = scan_siswa(u, isi, scan, nama, cacat, seed=42)
    p = Penilai(peng)
    imp = p.impor(berkas)
    assert imp.terbaca == 2, f"{nama} gagal terbaca: {imp.pesan}"
    rk = hitung(u)
    assert 14 in rk.siswa, f"{nama}: absen 14 tidak terbaca (absen_ragu={len(rk.absen_ragu)})"
    hs = rk.siswa[14]
    assert hs.skor["pg"] == pytest.approx(30.0), f"{nama}: skor PG salah ({hs.pg})"
    assert hs.skor["isian"] == pytest.approx(18.0), f"{nama}: skor isian salah ({hs.isian})"
    assert hs.skor["uraian"] == pytest.approx(30.0), f"{nama}: skor uraian salah ({hs.uraian})"
    p.tutup()


def test_satu_sudut_terpotong_dan_hapusan_pensil(tmp_path):
    peng = pengaturan(tmp_path)
    u = ujian_contoh(peng)
    scan = tmp_path / "scanner"
    scan.mkdir()
    versi = u.versi_terakhir()
    L = u.layout(versi)
    pages = si.render_pdf(u.pdf(versi), 300)

    # Siswa 8: ada bekas hapusan pensil tipis pada PG 3 dan PG 10
    isi = _isi_standar(8, hapusan={3: "B", 10: "D"})
    berkas = []
    for h in (1, 2):
        img = si.isi_halaman(pages[h - 1], L["halaman"][str(h)], isi, 300, seed=100 + h)
        sc = si.pindai(img, 300, si.Cacat(dpi=200, sudut=2.0), seed=100 + h)
        # Tutup/potong sudut kiri atas (menghilangkan penanda ArUco sudut 1)
        sc[0:220, 0:220] = 255
        p_img = scan / f"sudut_hal{h}.jpg"
        baca.simpan_jpg(p_img, sc, 90)
        berkas.append(p_img)

    p = Penilai(peng)
    imp = p.impor(berkas)
    assert imp.terbaca == 2, imp.pesan
    rk = hitung(u)
    hs = rk.siswa[8]
    # Tidak boleh ada salah nilai diam-diam: PG 3 & 10 harus benar (atau masuk Perlu dicek)
    for no in range(1, 21):
        pg_info = hs.pg[no]
        if pg_info["status"] == "ok":
            assert pg_info["jawab"] == KUNCI[no - 1], f"Salah nilai diam-diam di PG {no}: {pg_info}"
    p.tutup()


def test_susunan_ekstrem_3_halaman_dan_opsi_ac(tmp_path):
    peng = pengaturan(tmp_path)
    # 1. Maksimal PRD: 50 PG A–D, 20 Isian, 10 Uraian (3 halaman)
    u3 = ujian_contoh(peng, mapel="Lengkap50", susunan={"pg": 50, "isian": 20, "uraian": 10, "opsi": "ABCD"})
    kunci3 = {
        "pg": {str(i): "ABCD"[(i - 1) % 4] for i in range(1, 51)},
        "isian": {str(i): "jawab" for i in range(51, 71)},
        "uraian": {},
    }
    u3.simpan_kunci(kunci3)
    assert len(u3.layout(u3.versi_terakhir())["halaman"]) == 3

    scan = tmp_path / "scan3"
    scan.mkdir()
    isi3 = si.IsiSiswa(
        absen=27,
        pg={i: "ABCD"[(i - 1) % 4] for i in range(1, 51)},
        isian={i: "jawab" for i in range(51, 71)},
        uraian={i: "jawaban panjang" for i in range(71, 81)},
        skor_guru={i: 2 for i in range(71, 81)},
    )
    berkas3 = scan_siswa(u3, isi3, scan, "s27", si.Cacat(dpi=200, sudut=-1.0), seed=5)
    assert len(berkas3) == 3

    # 2. 1 halaman khusus PG opsi A–C (30 PG, 0 Isian, 0 Uraian)
    u1 = ujian_contoh(peng, mapel="PG_AC", susunan={"pg": 30, "isian": 0, "uraian": 0, "opsi": "ABC"})
    u1.simpan_kunci({"pg": {str(i): "ABC"[(i - 1) % 3] for i in range(1, 31)}, "isian": {}, "uraian": {}})
    assert len(u1.layout(u1.versi_terakhir())["halaman"]) == 1
    isi1 = si.IsiSiswa(absen=6, pg={i: "ABC"[(i - 1) % 3] for i in range(1, 31)})
    berkas1 = scan_siswa(u1, isi1, scan, "s06", si.Cacat(dpi=200, sudut=1.5), seed=6)
    assert len(berkas1) == 1

    p = Penilai(peng)
    imp = p.impor(berkas3 + berkas1)
    assert imp.terbaca == 4, imp.pesan
    assert hitung(u3).siswa[27].skor["total"] == pytest.approx(100.0)
    rk1 = hitung(u1)
    assert sum(v["nilai"] for v in rk1.siswa[6].pg.values()) == 30
    assert rk1.siswa[6].skor["total"] == pytest.approx(rk1.maks["total"])
    p.tutup()


def test_benchmark_40_lembar_kecepatan_dan_akurasi(tmp_path):
    """Syarat PRD: 40 lembar dinilai (tanpa AI) <= 2 menit, akurasi PG & absen >= 99,9%."""
    peng = pengaturan(tmp_path)
    u = ujian_contoh(peng, mapel="Bench40", susunan={"pg": 20, "isian": 10, "uraian": 0, "opsi": "ABCD"})
    u.simpan_kunci({
        "pg": {str(i + 1): KUNCI[i] for i in range(20)},
        "isian": {str(n): "jawab" for n in range(21, 31)},
        "uraian": {},
    })
    scan = tmp_path / "scan40"
    scan.mkdir()
    versi = u.versi_terakhir()
    L = u.layout(versi)
    pages = si.render_pdf(u.pdf(versi), 250)

    berkas = []
    jawaban_benar = {}
    for absen in range(1, 41):
        pg = {i + 1: "ABCD"[(absen + i) % 4] for i in range(20)}
        jawaban_benar[absen] = pg
        isi = si.IsiSiswa(absen=absen, pg=pg, isian={n: "jawab" for n in range(21, 31)}, coret={21})
        img = si.isi_halaman(pages[0], L["halaman"]["1"], isi, 250, seed=absen)
        sudut = ((absen % 7) - 3) * 1.2   # -3,6° sampai +3,6°
        geser = (((absen % 5) - 2) * 4.0, ((absen % 3) - 1) * 5.0)
        sc = si.pindai(img, 250, si.Cacat(dpi=200, sudut=sudut, geser_mm=geser, hitam=(absen % 4) * 20), seed=absen)
        p_img = scan / f"s{absen:02d}.jpg"
        baca.simpan_jpg(p_img, sc, 88)
        berkas.append(p_img)

    t0 = time.perf_counter()
    p = Penilai(peng)
    imp = p.impor(berkas)
    rk = hitung(u)
    durasi = time.perf_counter() - t0
    p.tutup()

    assert imp.terbaca == 40, imp.pesan
    assert durasi < 120.0, f"Terlalu lambat: {durasi:.1f}s (batas PRD 120s)"

    total_kotak = 40 * 20
    benar = 0
    salah_diam = 0
    for absen in range(1, 41):
        assert absen in rk.siswa, f"Absen {absen} gagal terbaca"
        hs = rk.siswa[absen]
        for no in range(1, 21):
            info_pg = hs.pg[no]
            if info_pg["status"] == "ok":
                if info_pg["jawab"] == jawaban_benar[absen][no]:
                    benar += 1
                else:
                    salah_diam += 1
    akurasi = benar / total_kotak
    assert salah_diam == 0, f"Ada {salah_diam} salah nilai diam-diam!"
    assert akurasi >= 0.999, f"Akurasi {akurasi:.4%} di bawah 99,9% ({benar}/{total_kotak})"


def test_scan_hitam_putih_kontras_tinggi_dan_sudut_terlipat(tmp_path):
    """Scan B&W/kontras tinggi menghitamkan huruf abu-abu A/B/C/D, 0..9, 1/2 dan garis tipis,
    namun OMR harus tetap 100% ok (tidak ragu/ganda palsu) serta tahan 1 penanda sudut bergeser."""
    import cv2

    peng = pengaturan(tmp_path)
    u = ujian_contoh(peng)
    scan = tmp_path / "scan_bw"
    scan.mkdir()
    versi = u.versi_terakhir()
    L = u.layout(versi)
    pages = si.render_pdf(u.pdf(versi), 300)

    isi = _isi_standar(20, coret={25, 33}, skor_guru={31: 2, 32: 1, 34: 2, 35: 1})
    berkas = []
    for h in (1, 2):
        img = si.isi_halaman(pages[h - 1], L["halaman"][str(h)], isi, 300, tinta_guru=110, seed=70 + h)
        sc = si.pindai(img, 300, si.Cacat(dpi=200, sudut=1.0, geser_mm=(2.0, -2.0)), seed=70 + h)
        # Binarisasi kontras tinggi: semua huruf abu-abu muda (158) & garis tipis (184) jadi hitam pekat (0).
        _, sc_bw = cv2.threshold(sc, 210, 255, cv2.THRESH_BINARY)
        if h == 2:
            # Geser 1 penanda sudut kiri-bawah ~18 px (meniru kertas sedikit terlipat saat ditarik scanner).
            hh, ww = sc_bw.shape
            pot = sc_bw[hh - 260:hh, 0:260].copy()
            sc_bw[hh - 260:hh, 0:260] = 255
            sc_bw[hh - 242:hh, 18:260] = pot[:242, :242]
        p_img = scan / f"bw_hal{h}.jpg"
        baca.simpan_jpg(p_img, sc_bw, 92)
        berkas.append(p_img)

    p = Penilai(peng)
    imp = p.impor(berkas)
    assert imp.terbaca == 2, imp.pesan
    rk = hitung(u)
    assert 20 in rk.siswa, f"Absen 20 gagal terbaca pada scan B&W (absen_ragu={len(rk.absen_ragu)})"
    hs = rk.siswa[20]
    assert all(v["status"] == "ok" for v in hs.pg.values()), hs.pg
    assert hs.skor["pg"] == pytest.approx(30.0)
    assert hs.skor["isian"] == pytest.approx(18.0)
    assert hs.skor["uraian"] == pytest.approx(30.0)
    assert not rk.cek, f"Seharusnya tidak ada butir ragu palsu: {rk.cek}"
    p.tutup()
