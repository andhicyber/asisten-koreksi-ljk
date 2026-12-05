"""Bantuan uji: membuat ujian + scan sintetis di folder sementara."""
from __future__ import annotations

from pathlib import Path

from asisten_ljk import baca, sintetis as si
from asisten_ljk.data import Ujian
from asisten_ljk.konfigurasi import Pengaturan, folder_kelas, siapkan_folder_utama

IDENT = {"sekolah": "SD Negeri Contoh 01", "asesmen": "Asesmen Sumatif Akhir Semester",
         "singkatan_asesmen": "ASAS", "tahun_pelajaran": "2026/2027", "semester": "Ganjil",
         "guru": "Guru Contoh, S.Pd.", "nip": "-", "kelas": "III A"}
KUNCI_PG = "CBDAACABAADDABADAAB"  # 19 huruf; nomor 20 diisi terpisah


def pengaturan(tmp: Path) -> Pengaturan:
    p = Pengaturan(tmp / "konfig" / "pengaturan.json")
    p.data["folder_data"] = str(tmp / "data")
    p.identitas.update(IDENT)
    siapkan_folder_utama(p)
    return p


def ujian_contoh(peng: Pengaturan, mapel="Pancasila", susunan=None) -> Ujian:
    susunan = susunan or {"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"}
    u = Ujian.buat(folder_kelas(peng), mapel, peng.identitas)
    u.simpan_lembar_jawab(susunan, peng.identitas)
    kunci_pg = {str(i + 1): h for i, h in enumerate(KUNCI_PG + "B")}
    kunci_pg["6"] = "AC"  # dua jawaban benar
    u.simpan_kunci({"pg": {k: v for k, v in kunci_pg.items() if int(k) <= susunan["pg"]},
                    "isian": {str(n): "jawab" for n in range(susunan["pg"] + 1, susunan["pg"] + susunan["isian"] + 1)},
                    "uraian": {}})
    return u


def scan_siswa(u: Ujian, isi: si.IsiSiswa, folder: Path, nama: str, cacat: si.Cacat | None = None,
               seed: int = 0, halaman=None) -> list[Path]:
    versi = u.versi_terakhir()
    L = u.layout(versi)
    pages = si.render_pdf(u.pdf(versi), 300)
    hasil = []
    for h in halaman or range(1, len(pages) + 1):
        img = si.isi_halaman(pages[h - 1], L["halaman"][str(h)], isi, 300,
                             tinta_guru=(cacat.tinta_guru if cacat else 170), seed=seed + h)
        sc = si.pindai(img, 300, cacat or si.Cacat(dpi=200), seed=seed + h)
        p = folder / f"{nama}_hal{h}.jpg"
        baca.simpan_jpg(p, sc, 90)
        hasil.append(p)
    return hasil
