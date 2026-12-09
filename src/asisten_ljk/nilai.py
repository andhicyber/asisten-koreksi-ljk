"""Penghitungan nilai dari hasil baca + kunci + keputusan guru.

Fungsi `hitung` tidak mengubah apa pun: nilai selalu dihitung ulang dari
data_ujian.db, sehingga mengganti mode, kunci, atau keputusan guru langsung
berlaku tanpa memindai ulang.

Mode penilaian:
- pg      Hanya PG. Halaman tanpa PG tidak wajib. Total = skor PG.
- manual  PG + koreksi manual guru. Isian: nomor dicoret = 0, tidak dicoret
          dan berisi tulisan = benar. Uraian: kotak 1/2 yang disilang guru =
          level, nomor dicoret = 0. Lembar tanpa tanda guru sama sekali
          menunggu "Validasi tanpa koreksi".
- semua   PG + isian dan uraian dibaca AI. Hasil AI selalu usulan.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import baca
from .cocok import nilai_isian

PORSI_BAWAAN = {"pg": 30, "isian": 20, "uraian": 50}
MODE = {
    "pg": "Hanya PG",
    "manual": "PG + koreksi manual guru",
    "semua": "Semua (PG + AI isian & uraian)",
}


def bobot_otomatis(susunan: dict) -> dict:
    """Bobot per soal agar total 100 (PG 30, isian 20, uraian 50 bila ada)."""
    ada = {k: susunan.get(k, 0) > 0 for k in PORSI_BAWAAN}
    jml = sum(v for k, v in PORSI_BAWAAN.items() if ada[k]) or 1
    hasil = {}
    for k, porsi in PORSI_BAWAAN.items():
        n = susunan.get(k, 0)
        if not n:
            hasil[k] = 0
            continue
        per = porsi * 100 / jml / (n * (2 if k == "uraian" else 1))
        hasil[k] = round(per, 2)
    return hasil


def bobot_kunci(kunci: dict, susunan: dict) -> dict:
    b = kunci.get("bobot")
    if b and kunci.get("bobot_manual"):
        return {k: float(b.get(k, 0) or 0) for k in ("pg", "isian", "uraian")}
    return bobot_otomatis(susunan)


def skor_maks(susunan: dict, bobot: dict) -> dict:
    m = {
        "pg": susunan.get("pg", 0) * bobot["pg"],
        "isian": susunan.get("isian", 0) * bobot["isian"],
        "uraian": susunan.get("uraian", 0) * 2 * bobot["uraian"],
    }
    m = {k: round(v, 2) for k, v in m.items()}
    m["total"] = round(sum(m.values()), 2)
    return m


def kunci_lengkap(kunci: dict, susunan: dict) -> list[str]:
    """Daftar nomor yang kuncinya belum diisi (PG dan isian)."""
    from .lembar import nomor_soal

    no = nomor_soal(susunan)
    kurang = [f"PG {n}" for n in no["pg"] if not (kunci.get("pg", {}).get(str(n)) or "").strip()]
    kurang += [f"Isian {n}" for n in no["isian"] if not (kunci.get("isian", {}).get(str(n)) or "").strip()]
    return kurang


@dataclass
class ItemCek:
    kunci: str          # "<absen>:<jenis>:<nomor>"
    absen: int
    jenis: str          # pg / isian / uraian
    nomor: int
    lembar_id: int
    alasan: str
    usulan: float | None   # dalam satuan butir: pg/isian 0-1, uraian level 0-2
    opsi: list
    teks: str = ""
    kunci_jawab: str = ""
    sumber_usulan: str = ""   # kode / AI / guru


@dataclass
class HasilSiswa:
    absen: int
    lembar: dict = field(default_factory=dict)      # hal -> lembar_id
    pg: dict = field(default_factory=dict)          # no -> {jawab, status, benar}
    isian: dict = field(default_factory=dict)       # no -> {nilai(0/1|None), sumber, teks}
    uraian: dict = field(default_factory=dict)      # no -> {level(0-2|None), sumber, teks}
    skor: dict = field(default_factory=dict)
    cek: int = 0
    catatan: list = field(default_factory=list)
    tanpa_koreksi: bool = False


@dataclass
class Rekap:
    susunan: dict
    bobot: dict
    maks: dict
    mode: str
    siswa: dict = field(default_factory=dict)       # absen -> HasilSiswa
    cek: list = field(default_factory=list)         # ItemCek
    kembar: list = field(default_factory=list)      # (absen, hal, [lembar_id])
    absen_ragu: list = field(default_factory=list)  # lembar dict
    tanpa_koreksi: list = field(default_factory=list)  # lembar_id
    kunci_kurang: list = field(default_factory=list)


def ada_tanda_guru(bacaan: dict) -> bool:
    for el in bacaan.get("isian", {}).values():
        if el.get("coret", 0) >= baca.T_CORET_RAGU:
            return True
    for el in bacaan.get("uraian", {}).values():
        if el.get("coret", 0) >= baca.T_CORET_RAGU:
            return True
        if max(el.get("skor_kotak", {}).values() or [0]) >= baca.T_RAGU:
            return True
    return False


def kekuatan_tanda_guru(bacaan: dict) -> float:
    total = 0.0
    for el in bacaan.get("isian", {}).values():
        total += el.get("coret", 0)
    for el in bacaan.get("uraian", {}).values():
        total += el.get("coret", 0) + sum(el.get("skor_kotak", {}).values())
    return round(total, 4)


def kunci_ai(lembar_id: int, jenis: str, nomor) -> str:
    return f"L{lembar_id}:{jenis}:{nomor}"


def hitung(u) -> Rekap:
    from .lembar import nomor_soal

    susunan = u.susunan() or {"pg": 0, "isian": 0, "uraian": 0, "opsi": "ABCD"}
    kunci = u.kunci()
    bobot = bobot_kunci(kunci, susunan)
    maks = skor_maks(susunan, bobot)
    mode = u.mode
    rk = Rekap(susunan=susunan, bobot=bobot, maks=maks, mode=mode,
               kunci_kurang=kunci_lengkap(kunci, susunan))
    keputusan = u.keputusan()
    validasi = u.validasi()
    nomor = nomor_soal(susunan)

    # 1. Kelompokkan lembar per (absen, halaman).
    kelompok: dict[tuple[int, int], list[dict]] = {}
    for l in u.lembar("aktif"):
        absen = u.absen_lembar(l)
        if absen is None:
            rk.absen_ragu.append(l)
            continue
        kelompok.setdefault((absen, l["hal"]), []).append(l)

    per_siswa: dict[int, dict[int, dict]] = {}
    for (absen, hal), daftar in sorted(kelompok.items()):
        if len(daftar) > 1:
            rk.kembar.append((absen, hal, [l["id"] for l in daftar]))
            per_siswa.setdefault(absen, {})["kembar"] = True
            continue
        per_siswa.setdefault(absen, {})[hal] = daftar[0]

    for absen, halaman in sorted(per_siswa.items()):
        if halaman.get("kembar"):
            hs = HasilSiswa(absen=absen)
            hs.catatan.append("Lembar kembar: belum dinilai sampai dipilih")
            hs.skor = {"pg": None, "isian": None, "uraian": None, "total": None}
            rk.siswa[absen] = hs
            continue
        rk.siswa[absen] = _nilai_siswa(u, rk, absen, halaman, kunci, keputusan, validasi, nomor, mode)
    return rk


def _nilai_siswa(u, rk: Rekap, absen, halaman, kunci, keputusan, validasi, nomor, mode) -> HasilSiswa:
    hs = HasilSiswa(absen=absen, lembar={h: l["id"] for h, l in halaman.items()})
    bacaan_pg, bacaan_is, bacaan_ur = {}, {}, {}
    asal = {}
    for h, l in halaman.items():
        b = l["bacaan"]
        for no, v in b.get("pg", {}).items():
            bacaan_pg[int(no)] = v
            asal[("pg", int(no))] = l
        for no, v in b.get("isian", {}).items():
            bacaan_is[int(no)] = v
            asal[("isian", int(no))] = l
        for no, v in b.get("uraian", {}).items():
            bacaan_ur[int(no)] = v
            asal[("uraian", int(no))] = l

    def kep(jenis, no):
        d = keputusan.get(f"{absen}:{jenis}:{no}")
        return None if d is None else d["skor"]

    def antre(jenis, no, alasan, usulan, opsi, teks="", kunci_jawab="", sumber=""):
        l = asal.get((jenis, no))
        kj = (kunci_jawab or "").strip()
        if not kj:
            raw_k = kunci.get(jenis, {}).get(str(no)) or ""
            kj = raw_k.upper().strip() if jenis == "pg" else str(raw_k).strip()
        rk.cek.append(ItemCek(f"{absen}:{jenis}:{no}", absen, jenis, no, l["id"] if l else 0,
                              alasan, usulan, opsi, teks, kj, sumber))
        hs.cek += 1

    # -- PG --
    benar_pg = 0.0
    for no in nomor["pg"]:
        k = (kunci.get("pg", {}).get(str(no)) or "").upper()
        v = bacaan_pg.get(no)
        if v is None:
            hs.pg[no] = {"jawab": "", "status": "tidak_ada", "nilai": 0}
            continue
        jawab, status = v["jawab"], v["status"]
        nilai = 1 if (status == "ok" and jawab and jawab in k) else 0
        d = kep("pg", no)
        if d is not None:
            nilai = d
        elif status != "ok":
            usul = 1 if (jawab and jawab in k and status == "ragu") else 0
            alasan = {"ganda": "lebih dari satu kotak disilang", "kosong": "tidak ada kotak disilang",
                      "ragu": "silang tipis atau terhapus"}[status]
            antre("pg", no, alasan, usul, [0, 1], teks=f"terbaca: {jawab or '-'} ({status})",
                  kunci_jawab=k, sumber="kode")
            nilai = usul
        hs.pg[no] = {"jawab": jawab if status == "ok" else (jawab + "?" if jawab else ""), "status": status,
                     "nilai": nilai}
        benar_pg += nilai

    # -- Isian & uraian --
    cek_semua = False
    if mode == "manual":
        punya_tanda = any(ada_tanda_guru(l["bacaan"]) for l in halaman.values()
                          if l["bacaan"].get("isian") or l["bacaan"].get("uraian"))
        ada_isian_uraian = any(l["bacaan"].get("isian") or l["bacaan"].get("uraian") for l in halaman.values())
        keputusan_val = None
        for l in halaman.values():
            if l["id"] in validasi:
                keputusan_val = validasi[l["id"]]
        if ada_isian_uraian and not punya_tanda and keputusan_val is None:
            hs.tanpa_koreksi = True
            for l in halaman.values():
                if l["bacaan"].get("isian") or l["bacaan"].get("uraian"):
                    rk.tanpa_koreksi.append(l["id"])
        if keputusan_val == "tidak_terbaca":
            cek_semua = True

    skor_isian = 0.0
    for no in nomor["isian"]:
        v = bacaan_is.get(no)
        d = kep("isian", no)
        if mode == "pg":
            hs.isian[no] = {"nilai": None, "sumber": "-"}
            continue
        if v is None:
            hs.isian[no] = {"nilai": d if d is not None else 0, "sumber": "halaman belum ada" if d is None else "guru"}
            skor_isian += hs.isian[no]["nilai"]
            continue
        nilai, sumber, teks = None, "kode", ""
        kunci_is = str(kunci.get("isian", {}).get(str(no)) or "").strip()
        if mode == "manual":
            if hs.tanpa_koreksi:
                hs.isian[no] = {"nilai": None, "sumber": "menunggu validasi"}
                continue
            if _validasi_benar(halaman, validasi):
                nilai, sumber = 1, "validasi guru"
            else:
                st = baca.status_coret(v.get("coret", 0))
                tulis = baca.ada_tulisan(v.get("tulisan", 0))
                if cek_semua:
                    usul = 0 if st == "dicoret" else (1 if tulis else 0)
                    if d is None:
                        antre("isian", no, "ada koreksi guru yang tidak terbaca", usul, [0, 1],
                              kunci_jawab=kunci_is, sumber="kode")
                    nilai = usul
                elif st == "dicoret":
                    nilai = 0
                elif st == "ragu":
                    if d is None:
                        antre("isian", no, "coretan nomor tipis, mungkin dicoret guru", 0, [0, 1],
                              kunci_jawab=kunci_is, sumber="kode")
                    nilai = 0
                elif tulis:
                    nilai = 1
                else:
                    if d is None:
                        antre("isian", no, "kotak kosong dan nomor tidak dicoret", 0, [0, 1],
                              kunci_jawab=kunci_is, sumber="kode")
                    nilai = 0
        else:  # semua (AI)
            if not baca.ada_tulisan(v.get("tulisan", 0)):
                nilai, sumber = 0, "kosong"
            else:
                l = asal[("isian", no)]
                ai = u.ai_cache(kunci_ai(l["id"], "isian", no))
                if not ai or ai.get("galat"):
                    nilai = 0
                    if d is None:
                        antre("isian", no, "AI belum membaca tulisan" if not ai else f"AI gagal: {ai.get('galat')}",
                              0, [0, 1], kunci_jawab=kunci_is, sumber="-")
                else:
                    teks = ai.get("teks", "")
                    hasil = nilai_isian(teks, kunci_is)
                    nilai, sumber = (1 if hasil["benar"] else 0), "AI"
                    if (hasil["ragu"] or kunci.get("isian_review", {}).get(str(no))) and d is None:
                        antre("isian", no, hasil["alasan"], nilai, [0, 1], teks=teks, kunci_jawab=kunci_is,
                              sumber="AI")
        if d is not None:
            nilai, sumber = d, "guru"
        hs.isian[no] = {"nilai": nilai, "sumber": sumber, "teks": teks}
        skor_isian += nilai or 0

    skor_uraian = 0.0
    for no in nomor["uraian"]:
        v = bacaan_ur.get(no)
        d = kep("uraian", no)
        if mode == "pg":
            hs.uraian[no] = {"level": None, "sumber": "-"}
            continue
        if v is None:
            hs.uraian[no] = {"level": d if d is not None else 0, "sumber": "halaman belum ada" if d is None else "guru"}
            skor_uraian += hs.uraian[no]["level"]
            continue
        level, sumber, teks = None, "kode", ""
        pedoman = str(kunci.get("uraian", {}).get(str(no)) or "").strip()
        if mode == "manual":
            if hs.tanpa_koreksi:
                hs.uraian[no] = {"level": None, "sumber": "menunggu validasi"}
                continue
            if _validasi_benar(halaman, validasi):
                level, sumber = 2, "validasi guru"
            else:
                st = baca.status_coret(v.get("coret", 0))
                pilih, st_k = baca.pilih_kotak(v.get("skor_kotak", {}))
                if cek_semua:
                    usul = 0 if st == "dicoret" else (int(pilih) if pilih else None)
                    if d is None:
                        antre("uraian", no, "ada koreksi guru yang tidak terbaca", usul, [0, 1, 2],
                              kunci_jawab=pedoman, sumber="kode")
                    level = usul
                elif st == "dicoret" and st_k == "kosong":
                    level = 0
                elif st_k == "ok" and st != "dicoret":
                    level = int(pilih)
                elif st_k == "kosong" and st == "tidak":
                    if d is None:
                        antre("uraian", no, "belum dinilai guru (tanpa silang 1/2 dan tanpa coretan)", None,
                              [0, 1, 2], kunci_jawab=pedoman, sumber="-")
                    level = None
                else:
                    alasan = ("nomor dicoret tetapi kotak nilai juga disilang" if st == "dicoret"
                              else "tanda guru tidak jelas")
                    usul = int(pilih) if pilih and st != "dicoret" else 0
                    if d is None:
                        antre("uraian", no, alasan, usul, [0, 1, 2], kunci_jawab=pedoman, sumber="kode")
                    level = usul
        else:  # semua (AI)
            if not baca.ada_tulisan(v.get("tulisan", 0)):
                level, sumber = 0, "kosong"
            else:
                l = asal[("uraian", no)]
                ai = u.ai_cache(kunci_ai(l["id"], "uraian", no))
                teks = (ai or {}).get("teks", "")
                usul = (ai or {}).get("level")
                level, sumber = usul, "AI"
                if d is None:
                    alasan = "uraian selalu ditinjau guru" if ai and not ai.get("galat") else (
                        "AI belum membaca tulisan" if not ai else f"AI gagal: {ai.get('galat')}")
                    antre("uraian", no, alasan, usul, [0, 1, 2], teks=teks, kunci_jawab=pedoman, sumber="AI")
        if d is not None:
            level, sumber = d, "guru"
        hs.uraian[no] = {"level": level, "sumber": sumber, "teks": teks}
        skor_uraian += level or 0

    b = rk.bobot
    hs.skor = {
        "pg": round(benar_pg * b["pg"], 2),
        "isian": None if mode == "pg" else round(skor_isian * b["isian"], 2),
        "uraian": None if mode == "pg" else round(skor_uraian * b["uraian"], 2),
    }
    if hs.tanpa_koreksi:
        hs.skor["isian"] = hs.skor["uraian"] = None
    hs.skor["total"] = round(sum(v for v in hs.skor.values() if v is not None), 2)
    halaman_wajib = _halaman_wajib(u, halaman, mode)
    kurang = [h for h in halaman_wajib if h not in halaman]
    if kurang:
        hs.catatan.append("Halaman " + ", ".join(map(str, kurang)) + " belum dipindai")
    if hs.tanpa_koreksi:
        hs.catatan.append("Isian/uraian menunggu Validasi tanpa koreksi")
    return hs


def _validasi_benar(halaman, validasi) -> bool:
    return any(validasi.get(l["id"]) == "benar_semua" for l in halaman.values())


def _halaman_wajib(u, halaman, mode) -> list[int]:
    versi = next(iter(halaman.values()))["versi"]
    try:
        L = u.layout(versi)
    except KeyError:
        return []
    wajib = []
    for h, isi in L["halaman"].items():
        if not any(isi.get(j) for j in ("pg", "isian", "uraian")):
            continue
        if mode == "pg" and not isi.get("pg"):
            continue
        wajib.append(int(h))
    return wajib
