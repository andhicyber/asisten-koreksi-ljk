"""Letak folder data dan pengaturan aplikasi.

Struktur data (disetujui 2026-12-05):

    Dokumen/Asisten Koreksi LJK/
      <TP Semester - Asesmen>/Kelas <x>/
         daftar_siswa.json
         <Mapel>/
            data_ujian.db
            1_lembar_jawab/   2_scan_masuk/   3_terbaca/
            4_cek_gagal_scan/{kembar,salah_jawaban,tidak_terbaca}/
            5_rekap/
      cadangan/

Pengaturan aplikasi (identitas, AI, lokasi data) disimpan di folder
konfigurasi pengguna, bukan di folder program.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from . import NAMA_APLIKASI

SUBFOLDER_MAPEL = (
    "1_lembar_jawab",
    "2_scan_masuk",
    "3_terbaca",
    "4_cek_gagal_scan/kembar",
    "4_cek_gagal_scan/salah_jawaban",
    "4_cek_gagal_scan/tidak_terbaca",
    "5_rekap",
)


def folder_dokumen() -> Path:
    """Folder Dokumen milik pengguna (Windows: Documents, Linux: XDG)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes

            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            # CSIDL_PERSONAL = 5 (Documents)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:
                return Path(buf.value)
        except Exception:
            pass
        return Path.home() / "Documents"
    xdg = os.environ.get("XDG_DOCUMENTS_DIR")
    if xdg:
        return Path(xdg)
    user_dirs = Path.home() / ".config" / "user-dirs.dirs"
    if user_dirs.exists():
        for baris in user_dirs.read_text(encoding="utf-8", errors="ignore").splitlines():
            if baris.startswith("XDG_DOCUMENTS_DIR="):
                nilai = baris.split("=", 1)[1].strip().strip('"')
                return Path(nilai.replace("$HOME", str(Path.home())))
    for nama in ("Dokumen", "Documents"):
        if (Path.home() / nama).is_dir():
            return Path.home() / nama
    return Path.home() / "Documents"


def folder_portabel() -> Path | None:
    """Jika berkas 'portable.txt' ada di sebelah berkas program (.exe), aktifkan mode portabel."""
    if os.environ.get("ASISTEN_LJK_PORTABEL"):
        return Path(os.environ["ASISTEN_LJK_PORTABEL"])
    if getattr(sys, "frozen", False):
        dasar = Path(sys.executable).resolve().parent
        if (dasar / "portable.txt").exists():
            return dasar
    return None


def folder_konfigurasi() -> Path:
    if os.environ.get("ASISTEN_LJK_KONFIG"):
        p = Path(os.environ["ASISTEN_LJK_KONFIG"])
    elif (port := folder_portabel()) is not None:
        p = port / "data_portabel" / "konfigurasi"
    elif sys.platform.startswith("win"):
        p = Path(os.environ.get("APPDATA", Path.home())) / NAMA_APLIKASI
    else:
        p = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "asisten-koreksi-ljk"
    p.mkdir(parents=True, exist_ok=True)
    return p


IDENTITAS_KOSONG = {
    "sekolah": "",
    "asesmen": "Asesmen Sumatif Akhir Semester",
    "singkatan_asesmen": "ASAS",
    "tahun_pelajaran": "",
    "semester": "Ganjil",
    "guru": "",
    "nip": "",
    "kelas": "",
}

AI_KOSONG = {"penyedia": "none", "api_key": {}, "model": {}, "alamat": {}}


class Pengaturan:
    """Pengaturan aplikasi dalam satu file JSON."""

    def __init__(self, path: Path | None = None):
        self.path = path or (folder_konfigurasi() / "pengaturan.json")
        self.data = {"identitas": dict(IDENTITAS_KOSONG), "ai": json.loads(json.dumps(AI_KOSONG)),
                     "folder_data": "", "mapel_terakhir": "", "zoom_ui": 100, "sidebar_tutup": False}
        if self.path.exists():
            try:
                simpanan = json.loads(self.path.read_text(encoding="utf-8"))
                for k, v in simpanan.items():
                    if isinstance(v, dict) and isinstance(self.data.get(k), dict):
                        self.data[k].update(v)
                    else:
                        self.data[k] = v
            except (OSError, ValueError):
                pass

    def simpan(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    @property
    def identitas(self) -> dict:
        return self.data["identitas"]

    @property
    def ai(self) -> dict:
        return self.data["ai"]

    @property
    def zoom_ui(self) -> int:
        try:
            v = int(round(float(self.data.get("zoom_ui", 100))))
        except (TypeError, ValueError):
            v = 100
        return max(80, min(160, v))

    @zoom_ui.setter
    def zoom_ui(self, persen: int) -> None:
        self.data["zoom_ui"] = max(80, min(160, int(round(persen))))

    @property
    def sidebar_tutup(self) -> bool:
        return bool(self.data.get("sidebar_tutup", False))

    @sidebar_tutup.setter
    def sidebar_tutup(self, tutup: bool) -> None:
        self.data["sidebar_tutup"] = bool(tutup)

    @property
    def folder_data(self) -> Path:
        if os.environ.get("ASISTEN_LJK_DATA"):
            return Path(os.environ["ASISTEN_LJK_DATA"])
        if self.data.get("folder_data"):
            return Path(self.data["folder_data"])
        if (port := folder_portabel()) is not None:
            return port / "data_portabel" / "Data_LJK"
        return folder_dokumen() / NAMA_APLIKASI


def aman(nama: str) -> str:
    """Nama yang aman dipakai sebagai nama folder/file di Windows dan Linux."""
    nama = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", nama.strip())
    nama = re.sub(r"\s+", " ", nama).strip(" .")
    return nama or "Tanpa nama"


def nama_folder_asesmen(identitas: dict) -> str:
    tp = (identitas.get("tahun_pelajaran") or "TP").replace("/", "-")
    sem = identitas.get("semester") or ""
    singkat = identitas.get("singkatan_asesmen") or identitas.get("asesmen") or "Asesmen"
    return aman(f"{tp} {sem} - {singkat}")


def nama_folder_kelas(identitas: dict) -> str:
    return aman(f"Kelas {identitas.get('kelas') or '-'}")


def folder_kelas(peng: Pengaturan) -> Path:
    return peng.folder_data / nama_folder_asesmen(peng.identitas) / nama_folder_kelas(peng.identitas)


def siapkan_folder_utama(peng: Pengaturan) -> Path:
    root = peng.folder_data
    (root / "cadangan").mkdir(parents=True, exist_ok=True)
    baca = root / "BACA SAYA.txt"
    if not baca.exists():
        baca.write_text(
            f"Folder ini dibuat oleh {NAMA_APLIKASI}.\n\n"
            "Setiap ujian punya folder <Tahun Pelajaran Semester - Asesmen>/Kelas <x>/<Mapel>/\n"
            "  data_ujian.db       kunci, nilai, dan semua keputusan guru\n"
            "  1_lembar_jawab      PDF lembar jawab untuk dicetak + layout\n"
            "  2_scan_masuk        antrean scan baru (berpindah ke 3_terbaca / 4_cek_gagal_scan saat dinilai)\n"
            "  3_terbaca           lembar yang sudah diluruskan, dinamai menurut No. Absen\n"
            "  4_cek_gagal_scan    lembar kembar, salah jawaban, atau tidak terbaca\n"
            "  5_rekap             Rekap Excel (selalu dibuat ulang dari data_ujian.db)\n\n"
            "Untuk pindah komputer, salin folder mapel atau seluruh folder ini.\n",
            encoding="utf-8",
        )
    return root


def siapkan_folder_mapel(folder: Path) -> Path:
    for sub in SUBFOLDER_MAPEL:
        (folder / sub).mkdir(parents=True, exist_ok=True)
    return folder
