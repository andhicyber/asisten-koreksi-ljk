"""Penyimpanan data satu ujian (satu mapel di satu kelas) dalam SQLite.

`data_ujian.db` adalah satu-satunya sumber kebenaran: susunan lembar dan
layout setiap versi, kunci jawaban, hasil baca setiap lembar, dan semua
keputusan guru. Excel selalu dibuat ulang dari sini.
"""
from __future__ import annotations

import json
import secrets
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from .konfigurasi import aman, siapkan_folder_mapel

NAMA_DB = "data_ujian.db"
SKEMA_VERSI = 1
HURUF_ID = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

SKEMA = """
CREATE TABLE IF NOT EXISTS meta (kunci TEXT PRIMARY KEY, nilai TEXT);
CREATE TABLE IF NOT EXISTS versi (
    versi INTEGER PRIMARY KEY, susunan TEXT NOT NULL, layout TEXT NOT NULL,
    pdf BLOB NOT NULL, berkas_pdf TEXT, dibuat TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kunci (id INTEGER PRIMARY KEY CHECK (id = 1), data TEXT NOT NULL, diubah TEXT);
CREATE TABLE IF NOT EXISTS lembar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    berkas_asli TEXT NOT NULL,
    halaman_berkas INTEGER NOT NULL DEFAULT 0,
    sidik TEXT NOT NULL UNIQUE,
    versi INTEGER, hal INTEGER,
    absen INTEGER, absen_status TEXT, absen_guru INTEGER,
    status TEXT NOT NULL DEFAULT 'aktif',
    berkas_lurus TEXT,
    bacaan TEXT,
    tanda_guru REAL DEFAULT 0,
    pelurusan TEXT,
    waktu TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS validasi (lembar_id INTEGER PRIMARY KEY, keputusan TEXT NOT NULL, waktu TEXT);
CREATE TABLE IF NOT EXISTS keputusan (kunci TEXT PRIMARY KEY, skor REAL, catatan TEXT, waktu TEXT);
CREATE TABLE IF NOT EXISTS ai_cache (sidik TEXT PRIMARY KEY, hasil TEXT NOT NULL, waktu TEXT);
CREATE TABLE IF NOT EXISTS catatan (
    id INTEGER PRIMARY KEY AUTOINCREMENT, waktu TEXT, menu TEXT, absen TEXT,
    soal TEXT, jawaban TEXT, usulan TEXT, keputusan TEXT);
CREATE TABLE IF NOT EXISTS riwayat_aksi (
    id INTEGER PRIMARY KEY AUTOINCREMENT, menu TEXT NOT NULL,
    ringkasan TEXT NOT NULL, payload TEXT NOT NULL, waktu TEXT NOT NULL);
"""


def sekarang() -> str:
    return datetime.now().isoformat(timespec="seconds")


def id_baru() -> str:
    return "".join(secrets.choice(HURUF_ID) for _ in range(6))


SINONIM_MAPEL = {
    "ppkn": "pancasila",
    "pkn": "pancasila",
    "pendidikanpancasila": "pancasila",
    "pendpancasila": "pancasila",
    "pendidikankewarganegaraan": "pancasila",
    "bahasaindonesia": "bindonesia",
    "bindo": "bindonesia",
    "bind": "bindonesia",
    "bhsindonesia": "bindonesia",
    "bhsindo": "bindonesia",
    "mtk": "matematika",
    "mat": "matematika",
    "ilmupengetahuanalamdansosial": "ipas",
    "sbdp": "senibudaya",
    "sbk": "senibudaya",
    "senidanbudaya": "senibudaya",
    "senibudayadanprakarya": "senibudaya",
    "bahasainggris": "binggris",
    "bing": "binggris",
    "bhsinggris": "binggris",
    "pai": "pendagama",
    "paibp": "pendagama",
    "pabp": "pendagama",
    "pendidikanagama": "pendagama",
    "pendidikanagamaislam": "pendagama",
    "pendidikanagamaislamdanbudipekerti": "pendagama",
    "agamaislam": "pendagama",
    "agama": "pendagama",
    "bahasasunda": "bsunda",
    "basasunda": "bsunda",
    "bhssunda": "bsunda",
    "bsund": "bsunda",
    "bahasadaerah": "bsunda",
    "bdaerah": "bsunda",
    "bhsdaerah": "bsunda",
    "penjas": "pjok",
    "penjaskes": "pjok",
    "penjasorkes": "pjok",
    "olahraga": "pjok",
}


def kunci_nama_mapel(teks: str) -> str:
    """Normalisasi nama mapel termasuk sinonim umum SD agar tidak tercipta mapel kembar."""
    k = "".join(c for c in (teks or "").lower() if c.isalnum())
    return SINONIM_MAPEL.get(k, k)


def cari_mapel_serupa(folder_kelas: Path, mapel: str) -> Path | None:
    """Cari folder mapel yang sudah ada di kelas ini dengan nama sama atau sinonim."""
    target = kunci_nama_mapel(mapel)
    if not target:
        return None
    akar = Path(folder_kelas)
    if not akar.is_dir():
        return None
    for sub in sorted(akar.iterdir()):
        if not sub.is_dir() or not (sub / NAMA_DB).is_file():
            continue
        if kunci_nama_mapel(sub.name) == target:
            return sub
        try:
            con = sqlite3.connect(str(sub / NAMA_DB))
            r = con.execute("SELECT nilai FROM meta WHERE kunci='mapel'").fetchone()
            con.close()
            if r and kunci_nama_mapel(str(r[0])) == target:
                return sub
        except sqlite3.Error:
            continue
    return None


class Ujian:
    """Satu folder mapel beserta data_ujian.db-nya."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        siapkan_folder_mapel(self.folder)
        self.db = sqlite3.connect(str(self.folder / NAMA_DB), timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SKEMA)
        self.db.execute("PRAGMA journal_mode=DELETE")
        if self.meta("skema") is None:
            self.set_meta("skema", str(SKEMA_VERSI))
        self.db.commit()

    # -- pembuatan --
    @classmethod
    def buat(cls, folder_kelas: Path, mapel: str, identitas: dict) -> "Ujian":
        folder = Path(folder_kelas) / aman(mapel)
        if (folder / NAMA_DB).exists():
            raise FileExistsError(f"Mapel {mapel} sudah ada di kelas ini.")
        serupa = cari_mapel_serupa(folder_kelas, mapel)
        if serupa is not None:
            raise FileExistsError(
                f"Mapel {mapel} sudah ada di kelas ini sebagai '{serupa.name}'. "
                "Pilih mapel tersebut agar tidak terjadi duplikat."
            )
        u = cls(folder)
        u.set_meta("ujian_id", id_baru())
        u.set_meta("mapel", mapel)
        u.set_meta("mode", "manual")
        u.set_meta("dibuat", sekarang())
        for k in ("sekolah", "asesmen", "tahun_pelajaran", "semester", "kelas", "guru", "nip"):
            u.set_meta(k, identitas.get(k, ""))
        u.db.commit()
        return u

    def tutup(self):
        try:
            self.db.close()
        except sqlite3.Error:
            pass

    # -- meta --
    def meta(self, kunci: str, bawaan=None):
        r = self.db.execute("SELECT nilai FROM meta WHERE kunci=?", (kunci,)).fetchone()
        return r[0] if r else bawaan

    def set_meta(self, kunci: str, nilai) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (kunci, str(nilai)))
        self.db.commit()

    @property
    def ujian_id(self) -> str:
        return self.meta("ujian_id")

    @property
    def mapel(self) -> str:
        return self.meta("mapel", self.folder.name)

    @property
    def mode(self) -> str:
        return self.meta("mode", "manual")

    def identitas(self) -> dict:
        return {k: self.meta(k, "") for k in
                ("sekolah", "asesmen", "tahun_pelajaran", "semester", "kelas", "guru", "nip")}

    # -- versi lembar --
    def versi_terakhir(self) -> int | None:
        r = self.db.execute("SELECT MAX(versi) FROM versi WHERE versi > 0").fetchone()
        return r[0]

    def daftar_versi(self) -> list[int]:
        return [r[0] for r in self.db.execute("SELECT versi FROM versi ORDER BY versi")]

    def susunan(self, versi: int | None = None) -> dict | None:
        if versi is None:
            versi = self.versi_terakhir()
            if versi is None:
                r0 = self.db.execute("SELECT versi FROM versi WHERE versi = 0").fetchone()
                versi = 0 if r0 else None
        if versi is None:
            return None
        r = self.db.execute("SELECT susunan FROM versi WHERE versi=?", (versi,)).fetchone()
        return json.loads(r[0]) if r else None

    def simpan_layout_lama(self, layout: dict) -> int:
        """Simpan layout format LJK 4-sudut lama sebagai versi 0 (tanpa mengubah versi PDF cetak v1+)."""
        sus = layout["susunan"]
        self.db.execute(
            "INSERT OR REPLACE INTO versi VALUES (?,?,?,?,?,?)",
            (0, json.dumps(sus), json.dumps(layout), b"", "", sekarang()),
        )
        self.db.commit()
        return 0

    def layout(self, versi: int) -> dict:
        r = self.db.execute("SELECT layout FROM versi WHERE versi=?", (versi,)).fetchone()
        if not r:
            raise KeyError(f"Versi lembar {versi} tidak ada")
        return json.loads(r[0])

    def pdf(self, versi: int) -> bytes:
        r = self.db.execute("SELECT pdf FROM versi WHERE versi=?", (versi,)).fetchone()
        return bytes(r[0])

    def simpan_lembar_jawab(self, susunan: dict, identitas: dict) -> tuple[int, Path, bool]:
        """Buat PDF + layout. Susunan sama = versi lama dipakai lagi.

        Hasil: (versi, path PDF, versi_baru?)
        """
        from .lembar import buat_lembar, normalisasi_susunan

        susunan = normalisasi_susunan(susunan)
        akhir = self.versi_terakhir()
        if akhir is not None and self.susunan(akhir) == susunan:
            versi, baru = akhir, False
        else:
            versi, baru = (akhir or 0) + 1, True
        nama = f"LJK_{aman(self.mapel).replace(' ', '')}_v{versi}.pdf"
        path_pdf = self.folder / "1_lembar_jawab" / nama
        layout, data = buat_lembar(None, ujian_id=self.ujian_id, versi=versi, mapel=self.mapel,
                                   identitas=identitas, susunan=susunan)
        if baru:
            self.db.execute("INSERT INTO versi VALUES (?,?,?,?,?,?)",
                            (versi, json.dumps(susunan), json.dumps(layout), data, nama, sekarang()))
        else:
            # Identitas boleh diperbarui (misalnya nama sekolah), tata letak tetap sama.
            lama = self.layout(versi)
            if _posisi_sama(lama, layout):
                self.db.execute("UPDATE versi SET layout=?, pdf=?, berkas_pdf=? WHERE versi=?",
                                (json.dumps(layout), data, nama, versi))
            else:
                data = self.pdf(versi)
        self.db.commit()
        path_pdf.write_bytes(data)
        (self.folder / "1_lembar_jawab" / f"layout_v{versi}.json").write_text(
            json.dumps(self.layout(versi), indent=1), encoding="utf-8")
        return versi, path_pdf, baru

    # -- kunci --
    def kunci(self) -> dict:
        r = self.db.execute("SELECT data FROM kunci WHERE id=1").fetchone()
        return json.loads(r[0]) if r else {}

    def simpan_kunci(self, data: dict) -> None:
        self.db.execute("INSERT OR REPLACE INTO kunci VALUES (1,?,?)", (json.dumps(data, ensure_ascii=False), sekarang()))
        self.db.commit()

    # -- lembar --
    def ada_sidik(self, sidik: str) -> bool:
        return self.db.execute("SELECT 1 FROM lembar WHERE sidik=?", (sidik,)).fetchone() is not None

    def tambah_lembar(self, **kol) -> int:
        kol.setdefault("waktu", sekarang())
        if isinstance(kol.get("bacaan"), dict):
            kol["bacaan"] = json.dumps(kol["bacaan"])
        nama = ",".join(kol)
        tanya = ",".join("?" * len(kol))
        cur = self.db.execute(f"INSERT INTO lembar ({nama}) VALUES ({tanya})", tuple(kol.values()))
        self.db.commit()
        return cur.lastrowid

    def ubah_lembar(self, lembar_id: int, **kol) -> None:
        if isinstance(kol.get("bacaan"), dict):
            kol["bacaan"] = json.dumps(kol["bacaan"])
        isi = ",".join(f"{k}=?" for k in kol)
        self.db.execute(f"UPDATE lembar SET {isi} WHERE id=?", (*kol.values(), lembar_id))
        self.db.commit()

    def lembar(self, status: str | None = "aktif") -> list[dict]:
        if status is None:
            rows = self.db.execute("SELECT * FROM lembar ORDER BY id").fetchall()
        else:
            rows = self.db.execute("SELECT * FROM lembar WHERE status=? ORDER BY id", (status,)).fetchall()
        hasil = []
        for r in rows:
            d = dict(r)
            d["bacaan"] = json.loads(d["bacaan"]) if d["bacaan"] else {}
            hasil.append(d)
        return hasil

    def satu_lembar(self, lembar_id: int) -> dict:
        r = self.db.execute("SELECT * FROM lembar WHERE id=?", (lembar_id,)).fetchone()
        d = dict(r)
        d["bacaan"] = json.loads(d["bacaan"]) if d["bacaan"] else {}
        return d

    def absen_lembar(self, l: dict) -> int | None:
        return l["absen_guru"] if l.get("absen_guru") else (l["absen"] if l.get("absen_status") == "ok" else None)

    def pindahkan_lembar(self, lembar_id: int, status: str, subfolder: str) -> None:
        """Pindahkan gambar lurus ke 4_cek_gagal_scan/<subfolder> (bukan dihapus)."""
        l = self.satu_lembar(lembar_id)
        tujuan_dir = self.folder / "4_cek_gagal_scan" / subfolder
        tujuan_dir.mkdir(parents=True, exist_ok=True)
        baru = l["berkas_lurus"]
        if l["berkas_lurus"]:
            asal = self.folder / l["berkas_lurus"]
            if asal.exists():
                tujuan = _nama_bebas(tujuan_dir / asal.name)
                shutil.move(str(asal), str(tujuan))
                baru = str(tujuan.relative_to(self.folder))
        self.ubah_lembar(lembar_id, status=status, berkas_lurus=baru)

    def pulihkan_lembar(self, lembar_id: int) -> None:
        """Kembalikan lembar yang pernah dipindah ke 4_cek_gagal_scan kembali aktif di 3_terbaca."""
        l = self.satu_lembar(lembar_id)
        baru = l["berkas_lurus"]
        if l["berkas_lurus"]:
            asal = self.folder / l["berkas_lurus"]
            tujuan_dir = self.folder / "3_terbaca"
            tujuan_dir.mkdir(parents=True, exist_ok=True)
            if asal.exists() and asal.parent != tujuan_dir:
                tujuan = _nama_bebas(tujuan_dir / asal.name)
                shutil.move(str(asal), str(tujuan))
                baru = str(tujuan.relative_to(self.folder))
        self.ubah_lembar(lembar_id, status="aktif", berkas_lurus=baru)

    def hapus_lembar_permanen(self, lembar_id: int) -> None:
        l = self.satu_lembar(lembar_id)
        for rel in (l["berkas_lurus"],):
            if rel and (self.folder / rel).exists():
                (self.folder / rel).unlink()
        asal = self.folder / "2_scan_masuk" / l["berkas_asli"]
        sisa = self.db.execute("SELECT COUNT(*) FROM lembar WHERE berkas_asli=? AND id<>? AND status<>'dihapus'",
                               (l["berkas_asli"], lembar_id)).fetchone()[0]
        if asal.exists() and sisa == 0:
            asal.unlink()
        self.ubah_lembar(lembar_id, status="dihapus", berkas_lurus=None)

    # -- validasi & keputusan --
    def validasi(self) -> dict[int, str]:
        return {r[0]: r[1] for r in self.db.execute("SELECT lembar_id, keputusan FROM validasi")}

    def set_validasi(self, lembar_id: int, keputusan: str | None) -> None:
        if keputusan is None:
            self.db.execute("DELETE FROM validasi WHERE lembar_id=?", (lembar_id,))
        else:
            self.db.execute("INSERT OR REPLACE INTO validasi VALUES (?,?,?)", (lembar_id, keputusan, sekarang()))
        self.db.commit()

    def keputusan(self) -> dict[str, dict]:
        return {r["kunci"]: dict(r) for r in self.db.execute("SELECT * FROM keputusan")}

    def set_keputusan(self, kunci: str, skor: float | None, catatan: str = "") -> None:
        if skor is None:
            self.db.execute("DELETE FROM keputusan WHERE kunci=?", (kunci,))
        else:
            self.db.execute("INSERT OR REPLACE INTO keputusan VALUES (?,?,?,?)", (kunci, skor, catatan, sekarang()))
        self.db.commit()

    def catat(self, menu: str, absen="", soal="", jawaban="", usulan="", keputusan="") -> None:
        self.db.execute("INSERT INTO catatan (waktu, menu, absen, soal, jawaban, usulan, keputusan) VALUES (?,?,?,?,?,?,?)",
                        (sekarang(), menu, str(absen), soal, jawaban, str(usulan), keputusan))
        self.db.commit()

    def daftar_catatan(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM catatan ORDER BY id")]

    # -- riwayat aksi (undo persisten) --
    def tambah_riwayat(self, menu: str, ringkasan: str, payload: dict) -> int:
        cur = self.db.execute(
            "INSERT INTO riwayat_aksi (menu, ringkasan, payload, waktu) VALUES (?,?,?,?)",
            (menu, ringkasan, json.dumps(payload, ensure_ascii=False), sekarang()),
        )
        self.db.commit()
        return cur.lastrowid

    def riwayat_aksi(self, menu: str | None = None, batas: int = 10) -> list[dict]:
        if menu:
            rows = self.db.execute(
                "SELECT * FROM riwayat_aksi WHERE menu=? ORDER BY id DESC LIMIT ?", (menu, batas)
            ).fetchall()
        else:
            rows = self.db.execute(
                "SELECT * FROM riwayat_aksi ORDER BY id DESC LIMIT ?", (batas,)
            ).fetchall()
        hasil = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d["payload"])
            hasil.append(d)
        return hasil

    def hapus_riwayat(self, riwayat_id: int) -> None:
        self.db.execute("DELETE FROM riwayat_aksi WHERE id=?", (riwayat_id,))
        self.db.commit()

    def batalkan_riwayat(self, riwayat_id: int) -> dict | None:
        """Pulihkan keadaan sebelum aksi `riwayat_id` dilakukan, lalu hapus catatan riwayatnya."""
        r = self.db.execute("SELECT * FROM riwayat_aksi WHERE id=?", (riwayat_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        p = json.loads(d["payload"])
        jenis = p.get("kind")
        if jenis == "periksa":
            lama = p.get("lama")
            if lama is None:
                self.set_keputusan(p["kunci"], None)
            else:
                self.set_keputusan(p["kunci"], lama["skor"], lama.get("catatan", ""))
            if "isian_no" in p:
                k = self.kunci()
                k.setdefault("isian", {})[str(p["isian_no"])] = p.get("isian_lama", "")
                self.simpan_kunci(k)
        elif jenis == "kembar_pick":
            for lid in p.get("dipindah", []):
                self.pulihkan_lembar(lid)
        elif jenis == "kembar_fix":
            self.ubah_lembar(p["lid"], absen_guru=p.get("absen_guru_lama"))
        elif jenis == "validasi_pindah":
            self.pulihkan_lembar(p["lid"])
        elif jenis == "validasi_set":
            self.set_validasi(p["lid"], p.get("val_lama"))
        elif jenis == "absen_simpan":
            self.ubah_lembar(p["lid"], absen_guru=p.get("absen_guru_lama"))
        self.hapus_riwayat(riwayat_id)
        self.catat(f"Batalkan ({d['menu']})", "-", d["ringkasan"], "-", "-", "Dibatalkan oleh guru")
        return d

    # -- cache AI --
    def ai_cache(self, sidik: str) -> dict | None:
        r = self.db.execute("SELECT hasil FROM ai_cache WHERE sidik=?", (sidik,)).fetchone()
        return json.loads(r[0]) if r else None

    def set_ai_cache(self, sidik: str, hasil: dict) -> None:
        self.db.execute("INSERT OR REPLACE INTO ai_cache VALUES (?,?,?)", (sidik, json.dumps(hasil, ensure_ascii=False), sekarang()))
        self.db.commit()

    # -- cadangan --
    def cadangkan(self, folder_cadangan: Path, simpan: int = 10) -> Path:
        folder_cadangan.mkdir(parents=True, exist_ok=True)
        dasar = aman(f"{self.meta('kelas', '')} {self.mapel} {self.ujian_id}").replace(" ", "_")
        tujuan = folder_cadangan / f"{dasar}_{datetime.now():%Y%m%d-%H%M%S}.db"
        bak = sqlite3.connect(str(tujuan))
        with bak:
            self.db.backup(bak)
        bak.close()
        lama = sorted(folder_cadangan.glob(f"{dasar}_*.db"))
        for p in lama[:-simpan]:
            p.unlink(missing_ok=True)
        return tujuan

    def reset_penilaian(self, folder_cadangan: Path | None = None) -> dict:
        """Batalkan seluruh hasil penilaian awal mapel ini tanpa menghapus lembar jawab PDF & kunci."""
        cadangan_path = self.cadangkan(Path(folder_cadangan)) if folder_cadangan else None
        jml_lembar = int(self.db.execute("SELECT COUNT(*) FROM lembar").fetchone()[0])
        for tabel in ("lembar", "validasi", "keputusan", "ai_cache", "catatan", "riwayat_aksi"):
            self.db.execute(f"DELETE FROM {tabel}")
        self.db.commit()

        # Bersihkan berkas scan masuk, gambar lurus, gagal scan, dan rekap Excel lama.
        # Folder 1_lembar_jawab dan data_ujian.db (PDF, layout, kunci, identitas) tetap utuh.
        for sub in ("2_scan_masuk", "3_terbaca", "4_cek_gagal_scan", "5_rekap", "5_rekap_excel"):
            d = self.folder / sub
            if not d.is_dir():
                continue
            for item in list(d.iterdir()):
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                elif sub not in ("5_rekap", "5_rekap_excel") or item.suffix.lower() in (".xlsx", ".xls"):
                    item.unlink(missing_ok=True)
        siapkan_folder_mapel(self.folder)
        return {"lembar": jml_lembar, "cadangan": str(cadangan_path) if cadangan_path else ""}


def _posisi_sama(a: dict, b: dict) -> bool:
    def bersih(L):
        return {h: {k: v for k, v in isi.items() if k != "qr_isi"} for h, isi in L["halaman"].items()}
    return bersih(a) == bersih(b)


def _nama_bebas(p: Path) -> Path:
    if not p.exists():
        return p
    i = 2
    while True:
        calon = p.with_name(f"{p.stem}_{i}{p.suffix}")
        if not calon.exists():
            return calon
        i += 1


class Katalog:
    """Semua ujian di folder data, dicari lewat ujian_id (isi QR)."""

    def __init__(self, root: Path):
        self.root = Path(root)

    def semua(self) -> list[Path]:
        if not self.root.exists():
            return []
        return sorted(p.parent for p in self.root.glob(f"*/*/*/{NAMA_DB}"))

    def cari(self, ujian_id: str) -> Path | None:
        for folder in self.semua():
            try:
                con = sqlite3.connect(str(folder / NAMA_DB))
                r = con.execute("SELECT nilai FROM meta WHERE kunci='ujian_id'").fetchone()
                con.close()
            except sqlite3.Error:
                continue
            if r and r[0] == ujian_id:
                return folder
        return None
