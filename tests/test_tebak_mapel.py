"""Uji pencocokan mapel LJK format lama dan pengecekan halaman tanpa soal."""
from __future__ import annotations

import types

from asisten_ljk import baca
from asisten_ljk.nilai import _halaman_wajib
from asisten_ljk.proses import Penilai, _halaman_tanpa_soal


def _calon(nama: str):
    return types.SimpleNamespace(mapel=nama, susunan=lambda: {"pg": 15, "isian": 10, "uraian": 5})


def test_tebak_mapel_lama_singkatan_sbdp():
    calon = [_calon("Bahasa Sunda"), _calon("Seni Budaya")]
    hasil = Penilai._tebak_mapel_lama(None, "ASAS-SBDP-K3|KOSONG|1", calon, None)
    assert hasil is not None and hasil.mapel == "Seni Budaya"


def test_tebak_mapel_lama_kata_kunci_sunda():
    calon = [_calon("Seni Budaya"), _calon("Bahasa Sunda")]
    hasil = Penilai._tebak_mapel_lama(None, "ASAS-SUNDA-K3|KOSONG|2", calon, None)
    assert hasil is not None and hasil.mapel == "Bahasa Sunda"


def test_tebak_mapel_lama_berbagai_singkatan():
    calon = [
        _calon("Bahasa Indonesia"),
        _calon("Bahasa Sunda"),
        _calon("Matematika"),
        _calon("Pendidikan Pancasila"),
        _calon("PJOK"),
        _calon("Seni Budaya"),
    ]
    assert Penilai._tebak_mapel_lama(None, "ASAS-PPKN-K3|KOSONG|1", calon, None).mapel == "Pendidikan Pancasila"
    assert Penilai._tebak_mapel_lama(None, "ASAS-PJOK-K3|KOSONG|1", calon, None).mapel == "PJOK"
    assert Penilai._tebak_mapel_lama(None, "ASAS-MTK-K3|KOSONG|1", calon, None).mapel == "Matematika"
    assert Penilai._tebak_mapel_lama(None, "ASAS-BINDO-K3|KOSONG|1", calon, None).mapel == "Bahasa Indonesia"


def test_tebak_mapel_lama_tidak_cocok_tanpa_fallback_susunan():
    calon = [_calon("Bahasa Sunda"), _calon("Seni Budaya")]
    assert Penilai._tebak_mapel_lama(None, "ASAS-XYZ-K3|KOSONG|1", calon, None) is None


def test_tebak_mapel_lama_pakai_cadangan():
    sunda = _calon("Bahasa Sunda")
    sbdp = _calon("Seni Budaya")
    hasil = Penilai._tebak_mapel_lama(None, "ASAS-XYZ-K3|KOSONG|1", [sunda, sbdp], sbdp)
    assert hasil is sbdp


def test_tebak_mapel_lama_calon_tunggal():
    sunda = _calon("Bahasa Sunda")
    hasil = Penilai._tebak_mapel_lama(None, "ASAS-XYZ-K3|KOSONG|1", [sunda], None)
    assert hasil is sunda


def test_halaman_wajib_dan_tanpa_soal():
    layout_tanpa_uraian = baca.layout_empat_sudut({"pg": 15, "isian": 10, "uraian": 0, "opsi": "ABC"})
    u0 = types.SimpleNamespace(layout=lambda v: layout_tanpa_uraian)
    assert _halaman_wajib(u0, {1: {"versi": 0}}, "manual") == [1]

    layout_dengan_uraian = baca.layout_empat_sudut({"pg": 15, "isian": 10, "uraian": 5, "opsi": "ABC"})
    u5 = types.SimpleNamespace(layout=lambda v: layout_dengan_uraian)
    assert _halaman_wajib(u5, {1: {"versi": 0}}, "manual") == [1, 2]

    assert _halaman_tanpa_soal(layout_tanpa_uraian["halaman"].get("2")) is True
    assert _halaman_tanpa_soal(layout_tanpa_uraian["halaman"].get("1")) is False
    assert _halaman_tanpa_soal(None) is True
