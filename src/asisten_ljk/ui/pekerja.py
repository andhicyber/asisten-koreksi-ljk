"""Pekerjaan berat (menilai, AI) di thread terpisah agar jendela tidak macet."""
from __future__ import annotations

import traceback
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from ..ai import KlienAI
from ..data import NAMA_DB, Ujian
from ..excel import buat_rekap
from ..konfigurasi import Pengaturan
from ..nilai import hitung
from ..proses import Penilai, Ringkasan
from .. import siswa as modul_siswa


class PekerjaNilai(QThread):
    kemajuan = Signal(int, str)
    selesai = Signal(object)
    gagal = Signal(str)

    def __init__(self, peng: Pengaturan, berkas: list[Path], folder_target: Path | None, mode: str | None,
                 folder_kelas: Path, nilai_ulang: bool = False, absen: set[int] | None = None,
                 folder_cadangan: Path | None = None):
        super().__init__()
        self.absen = absen
        self.peng, self.berkas, self.folder_target = peng, berkas, folder_target
        self.mode, self.folder_kelas, self.nilai_ulang = mode, folder_kelas, nilai_ulang
        self.folder_cadangan = folder_cadangan

    def run(self):
        penilai = None
        target = None
        cadangan = None
        try:
            penilai = Penilai(self.peng, lambda p, t: self.kemajuan.emit(p, t))
            target = Ujian(self.folder_target) if self.folder_target else None
            if self.folder_cadangan and (not self.folder_target or Path(self.folder_cadangan) != Path(self.folder_target)):
                if (Path(self.folder_cadangan) / NAMA_DB).is_file():
                    cadangan = Ujian(self.folder_cadangan)
            if target and self.mode:
                target.set_meta("mode", self.mode)
            if self.berkas:
                rk = penilai.impor(self.berkas, target=target,
                                   folder_tidak_dikenali=self.folder_kelas / "tidak_dikenali",
                                   absen=self.absen, cadangan=cadangan)
            else:
                rk = Ringkasan()
            daftar = list(rk.ujian)
            if self.nilai_ulang and target and all(u.ujian_id != target.ujian_id for u in daftar):
                daftar.append(target)
            hasil = []
            klien = KlienAI(self.peng.ai)
            for u in daftar:
                if self.mode and u.mode != self.mode:
                    u.set_meta("mode", self.mode)
                if u.mode == "semua" and klien.aktif:
                    rk.galat_ai += penilai.baca_ai(u, klien, self.absen)
                self.kemajuan.emit(92, f"Menulis rekap Excel ({u.mapel})...")
                nama = modul_siswa.peta_nama(u.folder.parent)
                xl = buat_rekap(u, nama)
                u.cadangkan(self.peng.folder_data / "cadangan")
                r = hitung(u)
                lengkap = sum(
                    1 for s in r.siswa.values()
                    if s.skor.get("total") is not None
                    and not any("belum dipindai" in c for c in s.catatan)
                )
                hasil.append({"mapel": u.mapel, "folder": str(u.folder), "excel": str(xl),
                              "siswa": len([s for s in r.siswa.values() if s.skor.get("total") is not None]),
                              "lengkap": lengkap,
                              "kembar": len(r.kembar), "absen": len(r.absen_ragu),
                              "tanpa_koreksi": len(set(r.tanpa_koreksi)), "cek": len(r.cek),
                              "kunci_kurang": r.kunci_kurang, "mode": u.mode})
            self.kemajuan.emit(100, "Selesai")
            self.selesai.emit({"ringkasan": rk, "hasil": hasil})
        except Exception as e:  # noqa: BLE001
            self.gagal.emit(f"{e}\n\n{traceback.format_exc(limit=3)}")
        finally:
            if penilai:
                penilai.tutup()
            if target:
                target.tutup()
            if cadangan:
                cadangan.tutup()


class PekerjaTesAI(QThread):
    selesai = Signal(bool, str)

    def __init__(self, pengaturan_ai: dict):
        super().__init__()
        self.p = pengaturan_ai

    def run(self):
        try:
            teks = KlienAI(self.p).tes()
            self.selesai.emit(True, teks)
        except Exception as e:  # noqa: BLE001
            self.selesai.emit(False, str(e))


class PekerjaCekVersi(QThread):
    selesai = Signal(object)

    def run(self):
        from ..pembaruan import cek_rilis_terbaru

        self.selesai.emit(cek_rilis_terbaru())


class PekerjaUnduhPatch(QThread):
    kemajuan = Signal(int, str)
    selesai = Signal(object)
    gagal = Signal(str)

    def __init__(self, url: str, sha256: str = ""):
        super().__init__()
        self.url = url
        self.sha256 = sha256

    def run(self):
        import tempfile

        from ..pembaruan import siapkan_patch_zip, unduh_berkas_patch

        tmp_zip = Path(tempfile.gettempdir()) / f"aljk_patch_{id(self)}.zip"
        try:
            unduh_berkas_patch(self.url, tmp_zip, lambda p, t: self.kemajuan.emit(p, t))
            patch = siapkan_patch_zip(tmp_zip, sha256_diharapkan=self.sha256)
            self.selesai.emit(patch)
        except Exception as e:  # noqa: BLE001
            self.gagal.emit(str(e))
        finally:
            tmp_zip.unlink(missing_ok=True)


class PekerjaAnalisisSoal(QThread):
    selesai = Signal(object)
    gagal = Signal(str)

    def __init__(self, berkas: list[Path], pengaturan_ai: dict):
        super().__init__()
        self.berkas = [Path(b) for b in berkas]
        self.pengaturan_ai = pengaturan_ai

    def run(self):
        from ..soal import analisis_berkas_soal

        try:
            hasil = analisis_berkas_soal(self.berkas, self.pengaturan_ai)
            self.selesai.emit(hasil)
        except Exception as e:  # noqa: BLE001
            self.gagal.emit(str(e))


class PekerjaAnalisisBanyakSoal(QThread):
    """Analisis naskah soal banyak mapel berurutan; galat 1 mapel tidak menghentikan mapel lain."""
    kemajuan = Signal(int, int, str)
    selesai = Signal(object)

    def __init__(self, kelompok: list[tuple[str, list[Path]]], pengaturan_ai: dict):
        super().__init__()
        self.kelompok = [(n, [Path(b) for b in bs]) for n, bs in kelompok]
        self.pengaturan_ai = pengaturan_ai

    def run(self):
        from ..soal import analisis_berkas_soal

        hasil = []
        n = len(self.kelompok)
        for i, (nama, berkas) in enumerate(self.kelompok):
            self.kemajuan.emit(i, n, nama)
            try:
                hasil.append({"folder": nama, "berkas": berkas,
                              "hasil": analisis_berkas_soal(berkas, self.pengaturan_ai), "galat": ""})
            except Exception as e:  # noqa: BLE001
                hasil.append({"folder": nama, "berkas": berkas, "hasil": None, "galat": str(e)})
        self.kemajuan.emit(n, n, "")
        self.selesai.emit(hasil)
