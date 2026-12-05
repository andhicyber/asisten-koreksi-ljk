"""Keadaan bersama tampilan: pengaturan, kelas aktif, daftar mapel."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Signal

from .. import siswa as modul_siswa
from ..data import NAMA_DB, Ujian
from ..konfigurasi import Pengaturan, folder_kelas, siapkan_folder_utama


class Konteks(QObject):
    berubah = Signal()          # identitas/mapel/data berubah: halaman menyegarkan diri
    mapel_ganti = Signal(str)   # nama folder mapel aktif

    def __init__(self, peng: Pengaturan | None = None):
        super().__init__()
        self.peng = peng or Pengaturan()
        siapkan_folder_utama(self.peng)
        self._ujian: dict[str, Ujian] = {}
        self.mapel_aktif: str | None = self.peng.data.get("mapel_terakhir") or None

    # -- kelas & mapel --
    @property
    def folder_kelas(self) -> Path:
        return folder_kelas(self.peng)

    def identitas_lengkap(self) -> bool:
        i = self.peng.identitas
        return bool(i.get("kelas") and i.get("tahun_pelajaran"))

    def daftar_mapel(self) -> list[str]:
        f = self.folder_kelas
        if not f.exists():
            return []
        return sorted(p.name for p in f.iterdir() if (p / NAMA_DB).exists())

    def ujian(self, nama: str | None = None) -> Ujian | None:
        nama = nama or self.mapel_aktif
        if not nama:
            return None
        folder = self.folder_kelas / nama
        if not (folder / NAMA_DB).exists():
            return None
        kunci = str(folder)
        if kunci not in self._ujian:
            self._ujian[kunci] = Ujian(folder)
        return self._ujian[kunci]

    def pilih_mapel(self, nama: str | None):
        if nama == self.mapel_aktif:
            return
        self.mapel_aktif = nama
        self.peng.data["mapel_terakhir"] = nama or ""
        self.peng.simpan()
        self.mapel_ganti.emit(nama or "")

    def mapel_sah(self) -> str | None:
        daftar = self.daftar_mapel()
        if self.mapel_aktif in daftar:
            return self.mapel_aktif
        return daftar[0] if daftar else None

    def tutup_semua(self):
        for u in self._ujian.values():
            u.tutup()
        self._ujian.clear()

    def segarkan(self):
        self.tutup_semua()
        self.berubah.emit()

    # -- siswa --
    def siswa(self) -> list[dict]:
        return modul_siswa.muat(self.folder_kelas)

    def nama_siswa(self) -> dict[int, str]:
        return modul_siswa.peta_nama(self.folder_kelas)
