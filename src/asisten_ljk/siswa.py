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
        dialek = csv.Sniffer().sniff(teks[:2000], delimiters=",;\t") if teks.strip() else csv.excel
        baris = [r for r in csv.reader(teks.splitlines(), dialek)]
    return _baris_ke_siswa(baris)
