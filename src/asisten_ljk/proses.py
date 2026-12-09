"""Alur menilai: impor scan -> kenali -> baca -> rapikan -> (AI) -> rekap.

Dipakai oleh tampilan (di thread terpisah) dan bisa diuji tanpa tampilan.
"""
from __future__ import annotations

import hashlib
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from . import baca
from .data import Katalog, Ujian, _nama_bebas
from .konfigurasi import Pengaturan

Laporan = Callable[[int, str], None]

SINGKATAN_MAPEL: dict[str, tuple[str, ...]] = {
    "sbdp": ("seni budaya", "seni rupa", "sbdp"),
    "sbk": ("seni budaya", "sbk"),
    "senbud": ("seni budaya",),
    "pjok": ("pjok", "jasmani", "penjas"),
    "penjas": ("pjok", "jasmani", "penjas"),
    "or": ("pjok", "jasmani", "olahraga"),
    "ppkn": ("pancasila", "ppkn", "pkn"),
    "pkn": ("pancasila", "ppkn", "pkn"),
    "pp": ("pancasila",),
    "pancasila": ("pancasila",),
    "mtk": ("matematika",),
    "mat": ("matematika",),
    "mm": ("matematika",),
    "bi": ("bahasa indonesia",),
    "bindo": ("bahasa indonesia",),
    "indo": ("bahasa indonesia",),
    "bsunda": ("bahasa sunda",),
    "bs": ("bahasa sunda",),
    "sunda": ("bahasa sunda",),
    "bing": ("bahasa inggris",),
    "inggris": ("bahasa inggris",),
    "ipas": ("ipas",),
    "ipa": ("ipa",),
    "ips": ("ips",),
    "pai": ("agama",),
    "agama": ("agama",),
    "plh": ("lingkungan", "plh"),
    "mulok": ("mulok", "muatan lokal"),
}
_TOKEN_GENERIK = {"asas", "asts", "sas", "sts", "pts", "pas", "uts", "uas", "pat", "kosong", "lembar", "ljk"}


def _halaman_tanpa_soal(layout_halaman: dict | None) -> bool:
    """True bila halaman layout tidak memuat PG, isian, maupun uraian."""
    return not layout_halaman or not any(layout_halaman.get(j) for j in ("pg", "isian", "uraian"))


@dataclass
class Ringkasan:
    berkas: int = 0
    halaman: int = 0
    terbaca: int = 0
    dobel_berkas: int = 0
    tidak_dikenali: int = 0
    scan_dobel: int = 0
    per_ujian: dict = field(default_factory=dict)   # folder -> jumlah lembar baru
    galat_ai: int = 0
    dilewati: int = 0
    halaman_tanpa_soal: int = 0
    pesan: list = field(default_factory=list)
    ujian: list = field(default_factory=list)       # Ujian yang mendapat lembar baru
    qr_asing: dict = field(default_factory=dict)    # ujian_id dari komputer/mapel lain yang belum cocok -> jumlah halaman


def sidik_berkas(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blok in iter(lambda: f.read(1 << 20), b""):
            h.update(blok)
    return h.hexdigest()


class Penilai:
    def __init__(self, peng: Pengaturan, laporan: Laporan | None = None):
        self.peng = peng
        self.laporan = laporan or (lambda p, t: None)
        self.katalog = Katalog(peng.folder_data)
        self._ujian: dict[str, Ujian] = {}
        self._templat: dict[tuple, list[np.ndarray]] = {}

    # -- bantuan --
    def ujian_dari_id(self, ujian_id: str) -> Ujian | None:
        if ujian_id in self._ujian:
            return self._ujian[ujian_id]
        folder = self.katalog.cari(ujian_id)
        if folder is None:
            return None
        u = Ujian(folder)
        self._ujian[ujian_id] = u
        return u

    def templat(self, u: Ujian, versi: int) -> list[np.ndarray]:
        kunci = (u.ujian_id, versi)
        if kunci not in self._templat:
            self._templat[kunci] = baca.render_templat(u.pdf(versi))
        return self._templat[kunci]

    def tutup(self):
        for u in self._ujian.values():
            u.tutup()
        self._ujian.clear()

    @staticmethod
    def _kata_kunci_mapel(teks: str) -> set[str]:
        umum = {
            "scan", "jawaban", "lembar", "masuk", "kelas", "sdn", "smp", "sma", "madrasah",
            "asas", "uts", "uas", "pts", "pas", "ganjil", "genap", "pendidikan", "bahasa",
            "pelajaran", "mapel", "soal", "baru", "hasil", "gabung",
        }
        return {k for k in re.findall(r"[a-z0-9]+", (teks or "").lower()) if len(k) >= 3 and k not in umum}

    @staticmethod
    def _cocok_struktur(pearson: float, recall: float) -> bool:
        return (recall >= 0.88 and pearson >= 0.65) or (pearson >= 0.78 and recall >= 0.80)

    def _tebak_tanpa_qr(
        self,
        k: baca.Kenal,
        calon: list[Ujian],
        path: Path | None = None,
        cadangan: Ujian | None = None,
    ) -> tuple[Ujian, int] | None:
        """QR tidak terbaca atau berasal dari komputer lain: cocokkan dengan templat ujian yang cocok."""
        terbaik_per_ujian: list[tuple[float, float, float, Ujian, int]] = []
        for u in calon:
            calon_v: list[tuple[float, float, float, int]] = []
            for v in u.daftar_versi():
                if v <= 0:
                    continue
                t = self.templat(u, v)
                if k.hal and k.hal <= len(t):
                    pearson, recall = baca.kemiripan_struktur(k.lurus, t[k.hal - 1])
                    if self._cocok_struktur(pearson, recall):
                        gab = 0.5 * pearson + 0.5 * recall
                        calon_v.append((gab, pearson, recall, v))
            if calon_v:
                # Pilih versi dengan skor tertinggi; jika nyaris seri (< 0.01), pilih versi terbaru.
                maks_gab = max(x[0] for x in calon_v)
                dekat = [x for x in calon_v if maks_gab - x[0] < 0.01]
                pilih = max(dekat, key=lambda x: x[3])
                terbaik_per_ujian.append((pilih[0], pilih[1], pilih[2], u, pilih[3]))

        if not terbaik_per_ujian:
            return None
        terbaik_per_ujian.sort(key=lambda x: -x[0])
        if len(terbaik_per_ujian) == 1:
            return terbaik_per_ujian[0][3], terbaik_per_ujian[0][4]
        if terbaik_per_ujian[0][0] - terbaik_per_ujian[1][0] >= 0.04:
            return terbaik_per_ujian[0][3], terbaik_per_ujian[0][4]

        # Beberapa mapel punya susunan templat identik (mis. sama-sama 20 PG + 10 Isian + 5 Uraian).
        # Gunakan petunjuk folder asal, nama folder sumber, atau mapel aktif sebagai pemecah seri.
        seri = [x for x in terbaik_per_ujian if terbaik_per_ujian[0][0] - x[0] < 0.04]
        if path is not None:
            try:
                p_res = Path(path).resolve()
                for _, _, _, u, v in seri:
                    if u.folder.resolve() in p_res.parents:
                        return u, v
            except OSError:
                pass
            kata_jalur = self._kata_kunci_mapel(f"{path.parent.name} {path.parent.parent.name}")
            if kata_jalur:
                cocok_nama = [x for x in seri if self._kata_kunci_mapel(x[3].mapel) & kata_jalur]
                if len(cocok_nama) == 1:
                    return cocok_nama[0][3], cocok_nama[0][4]
        if cadangan is not None:
            for _, _, _, u, v in seri:
                if u.ujian_id == cadangan.ujian_id:
                    return u, v
        return None

    def _tebak_mapel_lama(self, qr_mentah: str, calon: list[Ujian], cadangan: Ujian | None = None) -> Ujian | None:
        """Cocokkan QR format lama (mis. 'ASAS-SUNDA-K3|KOSONG|1') dengan mapel yang ada."""
        if not calon:
            return cadangan
        kode = qr_mentah.split("|")[0].lower() if qr_mentah else ""
        tokens = [
            t for t in re.split(r"[^a-z0-9]+", kode)
            if t and t not in _TOKEN_GENERIK and not re.fullmatch(r"k(elas)?\d+", t) and not t.isdigit()
        ]
        for t in tokens:
            kata_kunci = SINGKATAN_MAPEL.get(t)
            if not kata_kunci:
                continue
            for u in calon:
                m_low = u.mapel.lower()
                if any(k in m_low for k in kata_kunci):
                    return u
        for t in tokens:
            if len(t) < 3:
                continue
            for u in calon:
                if t in u.mapel.lower():
                    return u
        if cadangan is not None:
            return cadangan
        return calon[0] if len(calon) == 1 else None
    def _dalam_scan_masuk(self, path: Path) -> bool:
        """True bila berkas berada di folder 2_scan_masuk milik suatu mapel (antrean masuk, bukan sumber luar)."""
        try:
            p = Path(path).resolve()
        except OSError:
            return False
        if p.parent.name != "2_scan_masuk":
            return False
        if (p.parent.parent / "data_ujian.db").is_file():
            return True
        try:
            return self.peng.folder_data.resolve() in p.parents
        except OSError:
            return False

    def impor(self, berkas: list[Path], target: Ujian | None = None, folder_tidak_dikenali: Path | None = None,
              absen: set[int] | None = None, cadangan: Ujian | None = None) -> Ringkasan:
        """absen: bila diisi, hanya lembar dengan No. Absen ini yang dinilai; lainnya dilewati (tetap 'baru').
        cadangan: mapel aktif di UI sebagai pemecah seri bila QR berasal dari komputer lain.
        Berkas dari 2_scan_masuk berpindah ke 3_terbaca atau 4_cek_gagal_scan tanpa duplikasi;
        berkas dari folder sumber luar tidak dihapus dan tidak disalin dobel ke 2_scan_masuk."""
        rk = Ringkasan(berkas=len(berkas))
        calon = [target] if target else [Ujian(f) for f in self.katalog.semua()]
        if cadangan is not None and all(x.ujian_id != cadangan.ujian_id for x in calon) and target is None:
            calon.append(cadangan)
        for u in calon:
            self._ujian.setdefault(u.ujian_id, u)
        tersentuh: dict[str, Ujian] = {}
        peta_qr_asing: dict[tuple[str, int], tuple[Ujian, int]] = {}
        absen_kelas: dict[Path, set[int]] = {}
        qr_lama_gagal: set[str] = set()
        for i, path in enumerate(berkas):
            path = Path(path)
            dari_scan_masuk = self._dalam_scan_masuk(path)
            self.laporan(int(5 + 55 * i / max(1, len(berkas))), f"Meluruskan lembar dan membaca QR ({i + 1}/{len(berkas)})...")
            try:
                sidik = sidik_berkas(path)
                gambar_list = baca.muat_gambar(path)
            except (OSError, ValueError) as e:
                rk.pesan.append(f"{path.name}: {e}")
                rk.tidak_dikenali += 1
                if dari_scan_masuk and path.exists():
                    tujuan_rusak = (target.folder if target else path.parent.parent) / "4_cek_gagal_scan" / "tidak_terbaca"
                    tujuan_rusak.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(path), str(_nama_bebas(tujuan_rusak / path.name)))
                continue
            ada_dilewati_absen = False
            diproses_atau_dipindah = False
            for idx, gray in enumerate(gambar_list):
                rk.halaman += 1
                sid = f"{sidik[:20]}-{idx}"
                if any(u.ada_sidik(sid) for u in self._ujian.values()):
                    rk.dobel_berkas += 1
                    diproses_atau_dipindah = True
                    continue
                k = baca.kenali(gray)
                u, versi = None, None
                dicocokkan_asing = False
                if k.format_lama and k.berhasil:
                    u = target or self._tebak_mapel_lama(k.qr_mentah, calon, cadangan)
                    if u is not None:
                        layout_lama = baca.layout_empat_sudut(u.susunan())
                        versi = u.simpan_layout_lama(layout_lama)
                else:
                    if k.qr:
                        u = self.ujian_dari_id(k.qr[0])
                        versi = k.qr[1]
                        if u and target and u.ujian_id != target.ujian_id:
                            rk.pesan.append(f"{path.name} hal. {idx + 1}: lembar mapel {u.mapel}, bukan {target.mapel}")
                        if u is None and (k.qr[0], k.qr[1]) in peta_qr_asing and k.berhasil:
                            u_peta, v_peta = peta_qr_asing[(k.qr[0], k.qr[1])]
                            t_peta = self.templat(u_peta, v_peta)
                            if k.hal and k.hal <= len(t_peta):
                                p_s, r_s = baca.kemiripan_struktur(k.lurus, t_peta[k.hal - 1])
                                if r_s >= 0.85 or p_s >= 0.65:
                                    u, versi = u_peta, v_peta
                                    dicocokkan_asing = True
                    if u is None and k.berhasil:
                        calon_v = [x for x in calon if any(v > 0 for v in x.daftar_versi())]
                        tebak = self._tebak_tanpa_qr(k, calon_v, path=path, cadangan=target or cadangan)
                        if tebak:
                            u, versi = tebak
                            if k.qr:
                                peta_qr_asing[(k.qr[0], k.qr[1])] = (u, versi)
                                dicocokkan_asing = True
                if u is None or not k.berhasil or versi not in u.daftar_versi():
                    rk.tidak_dikenali += 1
                    if k.format_lama and k.berhasil and u is None:
                        alasan = (
                            f"LJK format lama dengan QR {k.qr_mentah}: mapel tidak dikenali. "
                            "Pilih mapel tujuan lalu impor ulang"
                        )
                        kunci_qr = k.qr_mentah or ""
                        if kunci_qr not in qr_lama_gagal:
                            qr_lama_gagal.add(kunci_qr)
                            rk.pesan.append(alasan)
                    elif k.berhasil and k.qr and u is None:
                        rk.qr_asing[k.qr[0]] = rk.qr_asing.get(k.qr[0], 0) + 1
                        alasan = f"QR terbaca ({k.qr[0]}), tetapi belum cocok dengan lembar jawab di kelas ini"
                    else:
                        alasan = k.pesan or "QR tidak terbaca"
                    tujuan = (target.folder / "4_cek_gagal_scan" / "tidak_terbaca") if target else (
                        folder_tidak_dikenali or ((path.parent.parent / "4_cek_gagal_scan" / "tidak_terbaca") if dari_scan_masuk else None)
                    )
                    if tujuan:
                        tujuan.mkdir(parents=True, exist_ok=True)
                        nama = path.stem + (f"_hal{idx + 1}" if len(gambar_list) > 1 else "") + ".jpg"
                        baca.simpan_jpg(_nama_bebas(tujuan / nama), gray)
                        diproses_atau_dipindah = True
                    if target:
                        target.tambah_lembar(berkas_asli=path.name, halaman_berkas=idx, sidik=sid,
                                             status="tidak_terbaca",
                                             pelurusan=alasan)
                    continue
                L = u.layout(versi)
                hal = k.hal
                if _halaman_tanpa_soal(L["halaman"].get(str(hal))):
                    rk.halaman_tanpa_soal += 1
                    diproses_atau_dipindah = True
                    continue
                if k.format_lama:
                    bacaan = baca.baca_isi_halaman_lama(k.lurus, L["halaman"][str(hal)], L["susunan"].get("opsi", "ABCD"))
                    info_lurus = f"format 4-sudut ({k.jumlah_penanda} titik), QR {k.qr_mentah}"
                else:
                    if k.qr and k.qr[2] != hal:
                        rk.pesan.append(f"{path.name}: halaman QR ({k.qr[2]}) beda dengan penanda ({hal})")
                    tmpl = self.templat(u, versi)
                    halaman = baca.Halaman(k.lurus, tmpl[hal - 1], L["halaman"][str(hal)])
                    bacaan = baca.baca_isi_halaman(halaman, L["susunan"].get("opsi", "ABCD"))
                    ket_qr = (
                        f"lintas komputer ({k.qr[0]}, dicocokkan)" if dicocokkan_asing
                        else ("ya" if k.qr else "tidak (dicocokkan)")
                    )
                    info_lurus = f"{k.jumlah_penanda} penanda, galat {k.galat_pt:.2f} pt, QR {ket_qr}"
                if absen is not None and bacaan.get("no_absen") not in absen:
                    rk.dilewati += 1
                    ada_dilewati_absen = True
                    continue
                if u.folder not in absen_kelas:
                    from . import siswa as modul_siswa
                    absen_kelas[u.folder] = {d["absen"] for d in modul_siswa.muat(u.folder.parent)}
                if (bacaan.get("absen_status") == "ok" and absen_kelas[u.folder]
                        and bacaan.get("no_absen") not in absen_kelas[u.folder]):
                    # Terbaca jelas tetapi tidak ada di daftar siswa (mis. 13 tertukar jadi 31): minta guru memeriksa.
                    bacaan["absen_status"] = "ragu"
                from .nilai import kekuatan_tanda_guru

                lid = u.tambah_lembar(
                    berkas_asli=path.name, halaman_berkas=idx, sidik=sid, versi=versi, hal=hal,
                    absen=bacaan.get("no_absen"), absen_status=bacaan.get("absen_status"),
                    bacaan=bacaan, tanda_guru=kekuatan_tanda_guru(bacaan),
                    pelurusan=info_lurus)
                rel = Path("3_terbaca") / f"lembar_{lid}.jpg"
                baca.simpan_jpg(u.folder / rel, k.lurus)
                u.ubah_lembar(lid, berkas_lurus=str(rel))
                diproses_atau_dipindah = True
                rk.terbaca += 1
                rk.per_ujian[str(u.folder)] = rk.per_ujian.get(str(u.folder), 0) + 1
                tersentuh[u.ujian_id] = u
            if dari_scan_masuk and diproses_atau_dipindah and not ada_dilewati_absen and path.exists():
                path.unlink(missing_ok=True)
        for n, u in enumerate(tersentuh.values()):
            self.laporan(62, f"Memasangkan halaman dan memeriksa scan dobel ({u.mapel})...")
            rk.scan_dobel += pisah_scan_dobel(u)
            rapikan_nama(u)
        rk.ujian = list(tersentuh.values())
        return rk

    # -- AI --
    def baca_ai(self, u: Ujian, klien, absen: set[int] | None = None) -> int:
        """Isi cache AI untuk kotak isian/uraian yang berisi tulisan. Hasil: jumlah galat."""
        from .nilai import kunci_ai

        kunci = u.kunci()
        tugas = []
        for l in u.lembar("aktif"):
            if absen and u.absen_lembar(l) not in absen:
                continue
            b = l["bacaan"]
            for jenis in ("isian", "uraian"):
                for no, v in b.get(jenis, {}).items():
                    if not baca.ada_tulisan(v.get("tulisan", 0)):
                        continue
                    k = kunci_ai(l["id"], jenis, no)
                    lama = u.ai_cache(k)
                    pedoman = kunci.get("uraian", {}).get(no, "") if jenis == "uraian" else ""
                    if lama and not lama.get("galat") and lama.get("model") == klien.tanda() and \
                            lama.get("pedoman", "") == pedoman:
                        continue
                    tugas.append((l, jenis, no, k, pedoman))
        galat = 0
        cache_gambar: dict[int, tuple] = {}
        for i, (l, jenis, no, k, pedoman) in enumerate(tugas):
            self.laporan(65 + int(25 * i / max(1, len(tugas))),
                         f"Membaca tulisan tangan ({klien.info['nama']}) {i + 1}/{len(tugas)}...")
            if l["id"] not in cache_gambar:
                img = baca.baca_jpg(u.folder / l["berkas_lurus"])
                L = u.layout(l["versi"])["halaman"][str(l["hal"])]
                cache_gambar = {l["id"]: (img, L)}
            img, L = cache_gambar[l["id"]]
            rect = L[jenis][no]["kotak"]
            potong = img[int(rect[1] * baca.SKALA):int((rect[1] + rect[3]) * baca.SKALA),
                         int(rect[0] * baca.SKALA):int((rect[0] + rect[2]) * baca.SKALA)]
            try:
                hasil = klien.baca_isian(potong) if jenis == "isian" else klien.baca_uraian(potong, pedoman)
                hasil["pedoman"] = pedoman
            except Exception as e:  # noqa: BLE001 - galat AI dicatat, penilaian lanjut
                hasil = {"galat": str(e), "model": klien.tanda()}
                galat += 1
            u.set_ai_cache(k, hasil)
        return galat


def _peta_tinta(u: Ujian, l: dict, tmpl_cache: dict) -> np.ndarray | None:
    path = u.folder / (l["berkas_lurus"] or "")
    if not l["berkas_lurus"] or not path.exists():
        return None
    img = baca.baca_jpg(path)
    if l["versi"] == 0:
        tinta = (img < 180).astype(np.float32)
        return cv2.resize(cv2.GaussianBlur(tinta, (9, 9), 0), None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    kunci = (l["versi"], l["hal"])
    if kunci not in tmpl_cache:
        tmpl_cache[kunci] = cv2.erode(baca.render_templat(u.pdf(l["versi"]))[l["hal"] - 1], np.ones((5, 5), np.uint8))
    t = tmpl_cache[kunci]
    if t.shape != img.shape:
        return None
    tinta = ((t.astype(np.int16) - img.astype(np.int16)) >= baca.TINTA_PENSIL).astype(np.float32)
    kecil = cv2.resize(cv2.GaussianBlur(tinta, (9, 9), 0), None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    return kecil


def _korelasi(a: np.ndarray, b: np.ndarray) -> float:
    a = a - a.mean()
    b = b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d else 0.0


def _latar_cetakan(peta: list[np.ndarray]) -> np.ndarray | None:
    """Median piksel dari peta tinta lembar versi 0 satu halaman (bagian cetakan yang sama di semua lembar).
    None bila kurang dari 3 peta, atau tidak ada >= 3 peta dengan shape yang sama."""
    if len(peta) < 3:
        return None
    kelompok: dict[tuple[int, ...], list[np.ndarray]] = {}
    for p in peta:
        kelompok.setdefault(p.shape, []).append(p)
    peta_terpilih = max(kelompok.values(), key=len)
    if len(peta_terpilih) < 3:
        return None
    return np.median(np.stack(peta_terpilih), axis=0).astype(np.float32)


def pisah_scan_dobel(u: Ujian) -> int:
    """Kertas yang sama dipindai dua kali: simpan satu, pindahkan sisanya.

    Mode manual: simpan lembar dengan tanda guru terbanyak (sesudah dikoreksi).
    Mode lain: simpan lembar terbaru. Kertas berbeda tetap kembar untuk guru.
    """
    aktif = u.lembar("aktif")
    kelompok: dict[tuple, list[dict]] = {}
    for l in aktif:
        a = u.absen_lembar(l)
        if a is not None:
            kelompok.setdefault((a, l["hal"]), []).append(l)

    peta_cache: dict[int, np.ndarray | None] = {}
    tmpl_cache: dict = {}

    def ambil_peta(l: dict) -> np.ndarray | None:
        lid = l["id"]
        if lid not in peta_cache:
            peta_cache[lid] = _peta_tinta(u, l, tmpl_cache)
        return peta_cache[lid]

    hal_butuh_latar = {
        hal
        for (_, hal), daftar in kelompok.items()
        if len(daftar) >= 2 and sum(1 for l in daftar if l["versi"] == 0) >= 2
    }
    latar: dict[int, np.ndarray | None] = {}
    for hal in hal_butuh_latar:
        peta_hal = []
        for l in aktif:
            if l["versi"] == 0 and l["hal"] == hal:
                p = ambil_peta(l)
                if p is not None:
                    peta_hal.append(p)
        latar[hal] = _latar_cetakan(peta_hal)

    dipindah = 0
    for (absen, hal), daftar in kelompok.items():
        if len(daftar) < 2:
            continue
        peta = {l["id"]: ambil_peta(l) for l in daftar}
        if any(p is None for p in peta.values()):
            continue
        if any(l["versi"] == 0 for l in daftar):
            latar_hal = latar.get(hal)
            if latar_hal is None or any(p.shape != latar_hal.shape for p in peta.values()):
                continue
            peta_banding = {
                l["id"]: (np.clip(peta[l["id"]] - latar_hal, 0, None) if l["versi"] == 0 else peta[l["id"]])
                for l in daftar
            }
        else:
            peta_banding = peta
        ids = [l["id"] for l in daftar]
        sama = all(_korelasi(peta_banding[ids[0]], peta_banding[j]) >= 0.80 for j in ids[1:])
        if not sama:
            continue
        if u.mode == "manual":
            simpan = max(daftar, key=lambda l: (l["tanda_guru"] or 0, l["id"]))
        else:
            simpan = max(daftar, key=lambda l: l["id"])
        for l in daftar:
            if l["id"] != simpan["id"]:
                u.pindahkan_lembar(l["id"], "scan_dobel", "kembar")
                u.catat("Scan dobel (otomatis)", absen, f"Halaman {hal}", "kertas sama dipindai ulang", "-",
                        f"Lembar {simpan['berkas_asli']} dipakai, salinan lain ke 4_cek_gagal_scan/kembar")
                dipindah += 1
    return dipindah


def rapikan_nama(u: Ujian) -> None:
    """Beri nama gambar lurus menurut No. Absen: absen05_hal1.jpg."""
    aktif = u.lembar("aktif")
    hitung: dict[tuple, int] = {}
    for l in aktif:
        a = u.absen_lembar(l)
        hitung[(a, l["hal"])] = hitung.get((a, l["hal"]), 0) + 1
    urut: dict[tuple, int] = {}
    rencana = []
    for l in aktif:
        if not l["berkas_lurus"]:
            continue
        a = u.absen_lembar(l)
        kunci = (a, l["hal"])
        if a is None:
            nama = f"tanpa_absen_{l['id']}_hal{l['hal']}.jpg"
        elif hitung[kunci] > 1:
            urut[kunci] = urut.get(kunci, 0) + 1
            nama = f"absen{a:02d}_hal{l['hal']}_kembar{urut[kunci]}.jpg"
        else:
            nama = f"absen{a:02d}_hal{l['hal']}.jpg"
        rencana.append((l, Path("3_terbaca") / nama))
    # Dua tahap agar nama yang bertukar tidak saling menimpa.
    sementara = []
    for l, baru in rencana:
        lama = u.folder / l["berkas_lurus"]
        if Path(l["berkas_lurus"]) == baru or not lama.exists():
            continue
        tmp = lama.with_name(f".pindah_{l['id']}.jpg")
        lama.rename(tmp)
        sementara.append((l, tmp, baru))
    for l, tmp, baru in sementara:
        tujuan = _nama_bebas(u.folder / baru)
        tmp.rename(tujuan)
        u.ubah_lembar(l["id"], berkas_lurus=str(tujuan.relative_to(u.folder)))
