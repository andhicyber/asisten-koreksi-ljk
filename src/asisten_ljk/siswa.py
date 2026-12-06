"""Daftar siswa per kelas (daftar_siswa.json di folder kelas)."""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path

NAMA_BERKAS = "daftar_siswa.json"


def muat(folder_kelas: Path) -> list[dict]:
    p = Path(folder_kelas) / NAMA_BERKAS
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return [{"absen": int(d["absen"]), "nama": str(d.get("nama", ""))} for d in data]
    except (ValueError, KeyError, TypeError):
        return []


def simpan(folder_kelas: Path, daftar: list[dict]) -> None:
    folder_kelas = Path(folder_kelas)
    folder_kelas.mkdir(parents=True, exist_ok=True)
    p = folder_kelas / NAMA_BERKAS
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(daftar, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def peta_nama(folder_kelas: Path) -> dict[int, str]:
    return {d["absen"]: d["nama"] for d in muat(folder_kelas)}


def _baris_ke_siswa(baris: list[list]) -> list[dict]:
    """Cari kolom No/Absen dan Nama dari baris judul, lalu ambil isinya."""
    i_absen = i_nama = None
    mulai = 0
    for r, row in enumerate(baris[:10]):
        teks = [str(c or "").strip().lower() for c in row]
        for j, t in enumerate(teks):
            if i_absen is None and ("absen" in t or t in ("no", "no.", "nomor")):
                i_absen = j
            if i_nama is None and "nama" in t:
                i_nama = j
        if i_nama is not None:
            mulai = r + 1
            break
    if i_nama is None:
        i_absen, i_nama, mulai = (0, 1, 0) if baris and len(baris[0]) > 1 else (None, 0, 0)
    hasil = []
    for k, row in enumerate(baris[mulai:], start=1):
        if i_nama >= len(row):
            continue
        nama = str(row[i_nama] or "").strip()
        if not nama:
            continue
        absen = k
        if i_absen is not None and i_absen < len(row):
            try:
                absen = int(float(str(row[i_absen]).strip()))
            except (TypeError, ValueError):
                pass
        hasil.append({"absen": absen, "nama": nama})
    hasil.sort(key=lambda d: d["absen"])
    return hasil


def buat_templat_excel(path: Path, daftar: list[dict] | None = None, jumlah_baris: int = 30) -> Path:
    """Buat file Excel (.xlsx) format baku yang siap diisi dan diimpor kembali di menu Siswa."""
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    path = Path(path)
    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Daftar Siswa"

    biru = PatternFill("solid", fgColor="1D4ED8")
    abu = PatternFill("solid", fgColor="F8FAFC")
    putih_tebal = Font(bold=True, color="FFFFFF")
    tipis = Side(style="thin", color="CBD2DC")
    garis = Border(left=tipis, right=tipis, top=tipis, bottom=tipis)

    for kol_i, judul in enumerate(("No. Absen", "Nama Siswa"), start=1):
        c = ws.cell(1, kol_i, judul)
        c.font = putih_tebal
        c.fill = biru
        c.alignment = Alignment(horizontal="center" if kol_i == 1 else "left", vertical="center")
        c.border = garis
    ws.row_dimensions[1].height = 24

    isi = list(daftar or [])
    if isi:
        baris_data = [(d["absen"], d["nama"]) for d in isi]
    else:
        baris_data = [(n, "") for n in range(1, max(1, jumlah_baris) + 1)]

    for r, (no, nama) in enumerate(baris_data, start=2):
        c1 = ws.cell(r, 1, no)
        c1.alignment = Alignment(horizontal="center", vertical="center")
        c1.border = garis
        c2 = ws.cell(r, 2, nama)
        c2.border = garis
        if r % 2 == 1:
            c1.fill = abu
            c2.fill = abu

    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 36
    ws.freeze_panes = "A2"

    wp = wb.create_sheet("Petunjuk")
    wp["A1"] = "Petunjuk pengisian format daftar siswa"
    wp["A1"].font = Font(bold=True, size=12)
    wp["A3"] = "1. Isi kolom 'No. Absen' (angka 1 sampai 49) dan 'Nama Siswa' pada lembar 'Daftar Siswa'."
    wp["A4"] = "2. Baris yang nama siswanya kosong akan dilewati otomatis saat diimpor."
    wp["A5"] = "3. Simpan berkas ini, lalu buka menu Siswa > Impor dari Excel/CSV di Asisten Koreksi LJK."
    wp.column_dimensions["A"].width = 76

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def impor(path: Path) -> list[dict]:
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        baris = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
    else:
        teks = path.read_bytes().decode("utf-8-sig", errors="replace")
        dialek = csv.excel
        if teks.strip():
            try:
                dialek = csv.Sniffer().sniff(teks[:2000], delimiters=",;\t")
            except csv.Error:
                dialek = csv.excel
        baris = [r for r in csv.reader(teks.splitlines(), dialek)]
    return _baris_ke_siswa(baris)
