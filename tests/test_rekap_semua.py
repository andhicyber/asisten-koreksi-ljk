"""Uji rekap 'Semua mapel': data, Excel, dan tampilan HalRekap."""
from __future__ import annotations

import os

import openpyxl
import pytest
from PySide6.QtWidgets import QApplication

from asisten_ljk import sintetis as si
from asisten_ljk.excel import buat_rekap_semua, data_semua_mapel
from asisten_ljk.proses import Penilai
from asisten_ljk.ui.app import Jendela
from asisten_ljk.ui.gaya import QSS, pasang_font
from asisten_ljk.ui.hal_nilai import HalRekap
from asisten_ljk.ui.konteks import Konteks

from bantu import KUNCI_PG, pengaturan, scan_siswa, ujian_contoh

KUNCI = KUNCI_PG + "B"


def _isi_benar(absen: int) -> si.IsiSiswa:
    pg = {i + 1: KUNCI[i] for i in range(20)}
    return si.IsiSiswa(absen=absen, pg=pg, isian={n: "jawab" for n in range(21, 31)},
                       uraian={n: "jawaban panjang" for n in range(31, 36)},
                       skor_guru={n: 2 for n in range(31, 36)})


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    pasang_font(app)
    app.setStyleSheet(QSS)
    return app


@pytest.fixture()
def dua_mapel(tmp_path):
    peng = pengaturan(tmp_path)
    u1 = ujian_contoh(peng, mapel="Pancasila")
    u2 = ujian_contoh(peng, mapel="Matematika")
    scan = tmp_path / "scanner"
    scan.mkdir()
    berkas = []
    berkas += scan_siswa(u1, _isi_benar(3), scan, "u1_s3", seed=1)
    berkas += scan_siswa(u1, _isi_benar(12), scan, "u1_s12", seed=2)
    berkas += scan_siswa(u2, _isi_benar(3), scan, "u2_s3", seed=3)
    p = Penilai(peng)
    imp = p.impor(berkas)
    assert imp.terbaca == 6, imp.pesan
    p.tutup()
    nama = {3: "Siswa Tiga", 12: "Siswa Dua Belas", 20: "Belum Ikut"}
    return peng, [u1, u2], nama


def test_data_semua_mapel(dua_mapel):
    _, daftar, nama = dua_mapel
    d = data_semua_mapel(daftar, nama)
    assert d["mapel"] == ["Pancasila", "Matematika"]
    baris = {b["absen"]: b for b in d["baris"]}
    assert list(baris) == [3, 12, 20]
    assert all(isinstance(v, (int, float)) for v in baris[3]["nilai"])
    assert isinstance(baris[12]["nilai"][0], (int, float))
    assert baris[12]["nilai"][1] is None
    assert baris[20]["nilai"] == [None, None]


def test_buat_rekap_semua_excel(dua_mapel, tmp_path):
    _, daftar, nama = dua_mapel
    xl = buat_rekap_semua(daftar, nama, tmp_path, kelas="III A")
    assert xl.exists()
    wb = openpyxl.load_workbook(xl)
    assert "Semua mapel" in wb.sheetnames
    ws = wb["Semua mapel"]
    assert [ws.cell(4, c).value for c in range(1, 7)] == [
        "No.", "Nama Siswa", "Pancasila", "Matematika", "Rata-rata", "Jumlah",
    ]
    assert ws["A5"].value == 3
    assert isinstance(ws["C5"].value, (int, float))
    assert isinstance(ws["D5"].value, (int, float))
    assert str(ws["E5"].value).startswith("=IF(COUNT(")
    assert str(ws["F5"].value).startswith("=SUM(")


def test_ui_rekap_semua_mapel(qapp, dua_mapel):
    peng, daftar, _ = dua_mapel
    ctx = Konteks(peng)
    win = Jendela(ctx)
    win.show()
    QApplication.processEvents()
    win.ke("rekap")
    hr = win.halaman["rekap"]
    teks_pil = [b.text().replace("&&", "&") for b in hr.pil.grup.buttons()]
    assert "Semua mapel" in teks_pil

    hr._pilih(HalRekap.SEMUA)
    assert hr.t_semua.columnCount() == 2 + len(daftar) + 2
    assert hr.tab.isHidden()
    assert not hr.kartu_semua.isHidden()

    hr._pilih(ctx.daftar_mapel()[0])
    assert not hr.tab.isHidden()
    assert hr.kartu_semua.isHidden()

    ctx.tutup_semua()
    win.close()
