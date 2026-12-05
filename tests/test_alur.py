"""Uji alur lengkap: lembar -> scan sintetis -> impor -> nilai -> Excel."""
from __future__ import annotations

import openpyxl
import pytest

from asisten_ljk import sintetis as si
from asisten_ljk.excel import buat_rekap
from asisten_ljk.nilai import hitung
from asisten_ljk.proses import Penilai

from bantu import KUNCI_PG, pengaturan, scan_siswa, ujian_contoh

KUNCI = KUNCI_PG + "B"


def isi_benar(absen, **kw) -> si.IsiSiswa:
    pg = {i + 1: KUNCI[i] for i in range(20)}
    return si.IsiSiswa(absen=absen, pg=pg, isian={n: "jawab" for n in range(21, 31)},
                       uraian={n: "jawaban panjang" for n in range(31, 36)},
                       skor_guru={n: 2 for n in range(31, 36)}, **kw)


@pytest.fixture()
def lingkungan(tmp_path):
    peng = pengaturan(tmp_path)
    u = ujian_contoh(peng)
    scan = tmp_path / "scanner"
    scan.mkdir()
    return peng, u, scan


def test_nilai_sempurna_dan_salah(lingkungan):
    peng, u, scan = lingkungan
    berkas = []
    berkas += scan_siswa(u, isi_benar(3), scan, "s3", si.Cacat(dpi=200, sudut=1.5, hitam=70), seed=1)
    salah = isi_benar(12)
    salah.pg[1] = "A"          # salah
    salah.pg[6] = "C"          # kunci AC -> benar
    salah.coret = {22, 31}     # isian 22 = 0, uraian 31 = 0
    salah.skor_guru = {32: 1, 33: 2, 34: 2, 35: 1}
    berkas += scan_siswa(u, salah, scan, "s12", si.Cacat(dpi=200, geser_mm=(6, -10), sudut=-2), seed=2)
    p = Penilai(peng)
    rk_imp = p.impor(berkas)
    assert rk_imp.terbaca == 4, rk_imp.pesan
    rk = hitung(u)
    assert rk.maks["total"] == pytest.approx(100)
    s3, s12 = rk.siswa[3], rk.siswa[12]
    assert s3.skor["total"] == pytest.approx(100), s3
    assert s12.skor["pg"] == pytest.approx(28.5)       # 19 benar x 1,5
    assert s12.skor["isian"] == pytest.approx(18)
    assert s12.skor["uraian"] == pytest.approx(30)     # (0+1+2+2+1) x 5
    assert not rk.cek and not rk.kembar and not rk.absen_ragu
    xl = buat_rekap(u, {3: "Siswa Tiga", 12: "Siswa Dua Belas", 20: "Belum Ikut"})
    wb = openpyxl.load_workbook(xl)
    assert {"Rekap", "Detail jawaban", "Analisis soal", "Pengaturan", "Perlu dicek", "Catatan validasi"} <= set(wb.sheetnames)
    p.tutup()


def test_lembar_dobel_dan_absen_kosong(lingkungan):
    peng, u, scan = lingkungan
    berkas = scan_siswa(u, isi_benar(5), scan, "a", seed=3)
    # Kertas yang sama dipindai ulang sesudah guru mengoreksi lebih banyak.
    ulang = isi_benar(5)
    berkas += scan_siswa(u, ulang, scan, "a_ulang", si.Cacat(dpi=200, sudut=0.8), seed=4)
    # Kertas berbeda dengan absen sama -> kembar untuk guru.
    lain = isi_benar(7)
    berkas += scan_siswa(u, lain, scan, "b", seed=5, halaman=[1])
    lain2 = isi_benar(7)
    lain2.pg = {i: "D" for i in range(1, 21)}
    lain2.isian = {n: "lain sekali" for n in range(21, 31)}
    berkas += scan_siswa(u, lain2, scan, "c", seed=6, halaman=[1])
    # Absen kosong.
    berkas += scan_siswa(u, isi_benar(None), scan, "d", seed=7, halaman=[1])
    p = Penilai(peng)
    imp = p.impor(berkas)
    assert imp.terbaca == 7
    assert imp.scan_dobel == 2
    rk = hitung(u)
    assert [k[:2] for k in rk.kembar] == [(7, 1)]
    assert len(rk.absen_ragu) == 1
    # File yang sama diimpor lagi tidak dihitung dua kali.
    imp2 = p.impor(berkas[:2])
    assert imp2.dobel_berkas == 2 and imp2.terbaca == 0
    p.tutup()


def test_tanpa_koreksi_dan_mode(lingkungan):
    peng, u, scan = lingkungan
    isi = isi_benar(9)
    isi.skor_guru = {}
    berkas = scan_siswa(u, isi, scan, "t", seed=8)
    p = Penilai(peng)
    p.impor(berkas)
    rk = hitung(u)
    assert rk.siswa[9].tanpa_koreksi and rk.tanpa_koreksi
    lid = rk.tanpa_koreksi[0]
    u.set_validasi(lid, "benar_semua")
    rk = hitung(u)
    assert rk.siswa[9].skor["total"] == pytest.approx(100)
    u.set_meta("mode", "pg")
    rk = hitung(u)
    assert rk.siswa[9].skor["total"] == pytest.approx(30)
    p.tutup()


def test_qr_terpotong_dicocokkan_templat(lingkungan):
    peng, u, scan = lingkungan
    berkas = scan_siswa(u, isi_benar(4), scan, "q", si.Cacat(dpi=200, potong_atas_mm=30, hitam=80), seed=9)
    p = Penilai(peng)
    imp = p.impor(berkas)
    assert imp.terbaca == 2
    assert hitung(u).siswa[4].skor["pg"] == pytest.approx(30)
    p.tutup()
