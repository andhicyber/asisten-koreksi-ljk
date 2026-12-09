"""Uji alur lengkap: lembar -> scan sintetis -> impor -> nilai -> Excel."""
from __future__ import annotations

from pathlib import Path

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


def test_absen_di_luar_daftar_siswa_jadi_ragu(lingkungan):
    """Nomor terbaca jelas tetapi tidak ada di daftar siswa (13 tertukar jadi 31) -> Perbaiki No. Absen."""
    import json
    peng, u, scan = lingkungan
    (u.folder.parent / "daftar_siswa.json").write_text(
        json.dumps([{"absen": n, "nama": f"Siswa {n}"} for n in range(1, 29)]), encoding="utf-8")
    berkas = scan_siswa(u, isi_benar(31), scan, "terbalik", seed=11, halaman=[1])
    berkas += scan_siswa(u, isi_benar(13), scan, "benar", seed=12, halaman=[1])
    p = Penilai(peng)
    assert p.impor(berkas).terbaca == 2
    p.tutup()
    rk = hitung(u)
    assert [l["absen"] for l in rk.absen_ragu] == [31]
    assert rk.absen_ragu[0]["absen_status"] == "ragu"
    assert 13 in rk.siswa and 31 not in rk.siswa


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


def test_qr_lintas_komputer_cocok_dengan_mapel_identik_dan_pesan_qr_asing(tmp_path):
    from asisten_ljk.data import Ujian

    # Laptop A: buat lembar jawab dan hasilkan scan siswa (hal 1 & hal 2)
    peng_a = pengaturan(tmp_path / "laptop_a")
    u_a = ujian_contoh(peng_a, mapel="Pendidikan Pancasila")
    scan_dir = tmp_path / "scan_pancasila"
    scan_dir.mkdir()
    berkas = scan_siswa(u_a, isi_benar(6), scan_dir, "s6", si.Cacat(dpi=200, sudut=1.2, hitam=75), seed=11)
    id_asing = u_a.ujian_id
    u_a.tutup()

    # Laptop B: punya 2 mapel dengan susunan IDENTIK (ID berbeda dari Laptop A) + 2 versi di mapel target
    peng_b = pengaturan(tmp_path / "laptop_b")
    ident = peng_b.identitas
    fk = peng_b.folder_data / "2026-2027 Ganjil - ASAS" / "Kelas IV A"
    fk.mkdir(parents=True, exist_ok=True)

    u_pkn = Ujian.buat(fk, "Pendidikan Pancasila", ident)
    u_pkn.simpan_lembar_jawab({"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"}, ident)
    u_pkn.simpan_lembar_jawab({"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"}, {**ident, "kelas": "IV B"})
    u_pkn.simpan_kunci({"pg": {str(i + 1): KUNCI[i] for i in range(20)},
                        "isian": {str(n): "jawab" for n in range(21, 31)},
                        "uraian": {}})

    u_ipas = Ujian.buat(fk, "IPAS", ident)
    u_ipas.simpan_lembar_jawab({"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"}, ident)
    assert u_pkn.ujian_id != id_asing and u_ipas.ujian_id != id_asing

    pen = Penilai(peng_b)
    imp = pen.impor(berkas, cadangan=u_pkn)
    assert imp.terbaca == 2, imp
    assert imp.tidak_dikenali == 0
    assert imp.qr_asing == {}
    assert hitung(u_pkn).siswa[6].skor["total"] == pytest.approx(100)
    pen.tutup()
    u_pkn.tutup()
    u_ipas.tutup()

    # Laptop C: susunan tidak cocok (25 PG) -> tidak berbohong "QR tidak terbaca", melainkan catat qr_asing
    peng_c = pengaturan(tmp_path / "laptop_c")
    fk_c = peng_c.folder_data / "2026-2027 Ganjil - ASAS" / "Kelas IV A"
    fk_c.mkdir(parents=True, exist_ok=True)
    u_beda = Ujian.buat(fk_c, "Pendidikan Pancasila", peng_c.identitas)
    u_beda.simpan_lembar_jawab({"pg": 25, "isian": 5, "uraian": 5, "opsi": "ABCD"}, peng_c.identitas)
    pen_c = Penilai(peng_c)
    imp_c = pen_c.impor(berkas[:1], cadangan=u_beda)
    assert imp_c.terbaca == 0
    assert imp_c.tidak_dikenali == 1
    assert imp_c.qr_asing == {id_asing: 1}
    pen_c.tutup()
    u_beda.tutup()


def test_periksa_jawaban_tampilkan_kunci_isian_dan_rubrik_uraian_mode_manual(lingkungan):
    peng, u, scan = lingkungan
    # Lengkapi kunci PG, isian, dan rubrik uraian
    kunci_awal = u.kunci()
    kunci_awal["isian"]["21"] = "Bhineka Tunggal Ika / Bhinneka Tunggal Ika"
    kunci_awal["uraian"]["31"] = "Menyebutkan minimal 2 contoh pengamalan sila ke-3 (skor 2)"
    u.simpan_kunci(kunci_awal)

    # Buat 1 siswa mode manual dengan: PG 1 ganda, Isian 21 kosong tanpa coretan, Uraian 31 tanpa tanda nilai
    isi = isi_benar(8)
    isi.pg[1] = "AB"
    isi.isian.pop(21, None)
    isi.skor_guru.pop(31, None)
    berkas = scan_siswa(u, isi, scan, "s8", seed=15)

    p = Penilai(peng)
    imp = p.impor(berkas)
    assert imp.terbaca == 2
    rk = hitung(u)
    peta = {(it.jenis, it.nomor): it.kunci_jawab for it in rk.cek}
    assert peta.get(("pg", 1)) == KUNCI[0]
    assert peta.get(("isian", 21)) == "Bhineka Tunggal Ika / Bhinneka Tunggal Ika"
    assert peta.get(("uraian", 31)) == "Menyebutkan minimal 2 contoh pengamalan sila ke-3 (skor 2)"
    p.tutup()


def test_reset_penilaian_batalkan_awal_dan_jaga_kunci_lembar(lingkungan):
    peng, u, scan = lingkungan
    berkas = scan_siswa(u, isi_benar(5), scan, "s5", seed=21)
    p = Penilai(peng)
    assert p.impor(berkas).terbaca == 2
    u.set_keputusan("5:pg:1", 0.0, "uji")
    xl = buat_rekap(u, {5: "Siswa Lima"})
    assert xl.is_file()
    id_awal = u.ujian_id
    kunci_awal = u.kunci()
    versi_awal = u.daftar_versi()

    # Reset penilaian awal (cadangan otomatis tersimpan)
    hasil = u.reset_penilaian(peng.folder_data / "cadangan")
    assert hasil["lembar"] == 2
    assert hasil["cadangan"] and Path(hasil["cadangan"]).is_file()
    assert u.lembar() == []
    assert u.keputusan() == {}
    assert u.validasi() == {}
    assert not xl.exists()
    # Lembar jawab PDF, layout, ujian_id, dan kunci jawaban tetap utuh!
    assert u.ujian_id == id_awal
    assert u.daftar_versi() == versi_awal
    assert u.kunci() == kunci_awal

    # Scan yang sama persis bisa diimpor ulang dari awal (tidak ditolak dobel_berkas)
    imp2 = p.impor(berkas)
    assert imp2.terbaca == 2 and imp2.dobel_berkas == 0
    assert hitung(u).siswa[5].skor["total"] == pytest.approx(100)
    p.tutup()


def test_berkas_berpindah_tanpa_duplikasi(lingkungan, tmp_path):
    """Berkas dari 2_scan_masuk berpindah tanpa duplikasi; sumber luar tetap utuh dan tidak disalin ke 2_scan_masuk."""
    import shutil
    import numpy as np
    from PIL import Image
    from asisten_ljk import baca

    peng, u, scan_luar = lingkungan
    scan_masuk = u.folder / "2_scan_masuk"
    terbaca = u.folder / "3_terbaca"
    tidak_terbaca = u.folder / "4_cek_gagal_scan" / "tidak_terbaca"
    p = Penilai(peng)

    # 1. File dari folder sumber luar: tetap utuh di sumber luar, TIDAK diduplikasi ke 2_scan_masuk
    berkas_luar = scan_siswa(u, isi_benar(1), scan_luar, "luar1", seed=31)
    rk1 = p.impor(berkas_luar)
    assert rk1.terbaca == 2
    assert all(f.exists() for f in berkas_luar)
    assert list(scan_masuk.iterdir()) == []
    assert len(list(terbaca.glob("*.jpg"))) == 2

    # 2. JPG langsung di 2_scan_masuk: berpindah ke 3_terbaca, 2_scan_masuk kosong
    berkas_masuk = scan_siswa(u, isi_benar(2), scan_masuk, "masuk2", seed=32)
    salinan_dobel = tmp_path / "salinan_dobel.jpg"
    shutil.copy2(berkas_masuk[0], salinan_dobel)
    rk2 = p.impor(berkas_masuk)
    assert rk2.terbaca == 2
    assert list(scan_masuk.iterdir()) == []
    assert len(list(terbaca.glob("*.jpg"))) == 4

    # 3. PDF multi-halaman di 2_scan_masuk: semua halaman masuk 3_terbaca, PDF dihapus dari 2_scan_masuk
    tmp_s3 = tmp_path / "tmp_s3"
    tmp_s3.mkdir()
    jpg_s3 = scan_siswa(u, isi_benar(3), tmp_s3, "s3", seed=33)
    pdf_masuk = scan_masuk / "s3_gabung.pdf"
    imgs = [Image.open(f).convert("RGB") for f in jpg_s3]
    imgs[0].save(pdf_masuk, save_all=True, append_images=imgs[1:])
    for im in imgs:
        im.close()
    rk3 = p.impor([pdf_masuk])
    assert rk3.terbaca == 2
    assert not pdf_masuk.exists()
    assert list(scan_masuk.iterdir()) == []
    assert len(list(terbaca.glob("*.jpg"))) == 6

    # 4. Gambar gagal dibaca & berkas rusak di 2_scan_masuk: pindah ke 4_cek_gagal_scan/tidak_terbaca
    polos = scan_masuk / "kertas_kosong.jpg"
    baca.simpan_jpg(polos, np.full((600, 420), 255, dtype=np.uint8))
    rusak = scan_masuk / "rusak.jpg"
    rusak.write_bytes(b"bukan gambar valid")
    rk4 = p.impor([polos, rusak])
    assert rk4.tidak_dikenali == 2
    assert list(scan_masuk.iterdir()) == []
    assert len(list(tidak_terbaca.iterdir())) == 2

    # 5. Berkas duplikat (sidik sama) ditaruh lagi ke 2_scan_masuk: dihitung dobel_berkas & dibersihkan
    dobel_di_masuk = scan_masuk / "masuk2_hal1_ulang.jpg"
    shutil.copy2(salinan_dobel, dobel_di_masuk)
    rk5 = p.impor([dobel_di_masuk])
    assert rk5.dobel_berkas == 1
    assert list(scan_masuk.iterdir()) == []

    # 6. Filter absen tertentu: lembar yang dinilai pindah, yang dilewati tetap menunggu di 2_scan_masuk
    b4 = scan_siswa(u, isi_benar(4), scan_masuk, "s4", seed=34, halaman=(1,))
    b5 = scan_siswa(u, isi_benar(5), scan_masuk, "s5", seed=35, halaman=(1,))
    rk6 = p.impor(b4 + b5, absen={4})
    assert rk6.terbaca == 1 and rk6.dilewati == 1
    assert not b4[0].exists()
    assert b5[0].exists()
    p.tutup()

