"""Pencocokan jawaban isian (teks hasil baca AI) dengan kunci.

Aturan dari sistem ASAS yang sudah teruji:
- Setiap kata dari frasa kunci harus ada di jawaban.
- Kata pendek (<= 4 huruf) harus persis; kata panjang boleh salah huruf
  sedikit (kemiripan >= 80).
- Angka: pemisah ribuan dibuang (5.000 = 5000), huruf yang menempel angka
  dipisah (Rp5000, 10cm), desimal 9,5 jadi "9 5".
- Kata ingkar ("tidak", "bukan") di jawaban yang tidak ada di kunci: ragu.
- Kunci boleh berisi beberapa jawaban benar dipisah "/".
"""
from __future__ import annotations

import re
from collections import Counter

from rapidfuzz import fuzz

KATA_INGKAR = {"tidak", "bukan", "tak", "tdk", "belum", "jangan"}


def bersih(teks: str) -> list[str]:
    t = (teks or "").lower()
    t = re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", t)          # 5.000 -> 5000
    t = re.sub(r"(?<=\d),(?=\d)", " ", t)               # 9,5 -> 9 5
    t = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", t)  # rp5000 -> rp 5000
    t = re.sub(r"[^0-9a-z+\-=/ ]+", " ", t)
    t = t.replace("/", " ")
    return t.split()


def alternatif(kunci: str) -> list[str]:
    return [k.strip() for k in (kunci or "").split("/") if k.strip()]


def _cocok_satu(jawab: list[str], kunci: list[str]) -> bool:
    if not kunci:
        return False
    sisa = Counter(jawab)
    for kata in kunci:
        if len(kata) <= 4 or kata.isdigit():
            if sisa[kata] > 0:
                sisa[kata] -= 1
                continue
            return False
        terbaik = max((fuzz.ratio(kata, j) for j in sisa if sisa[j] > 0), default=0)
        if terbaik >= 80:
            calon = max((j for j in sisa if sisa[j] > 0), key=lambda j: fuzz.ratio(kata, j))
            sisa[calon] -= 1
            continue
        return False
    return True


def nilai_isian(teks_siswa: str, kunci: str) -> dict:
    """Hasil: {benar: bool, ragu: bool, alasan: str, kemiripan: int}."""
    jawab = bersih(teks_siswa)
    if not jawab or teks_siswa.strip() in ("-", "?"):
        return {"benar": False, "ragu": False, "alasan": "kosong", "kemiripan": 0}
    terbaik = 0
    for alt in alternatif(kunci):
        k = bersih(alt)
        if _cocok_satu(jawab, k):
            ingkar = (set(jawab) & KATA_INGKAR) - set(k)
            if ingkar:
                return {"benar": True, "ragu": True,
                        "alasan": f"ada kata '{sorted(ingkar)[0]}' yang tidak ada di kunci", "kemiripan": 100}
            return {"benar": True, "ragu": False, "alasan": "cocok dengan kunci", "kemiripan": 100}
        terbaik = max(terbaik, int(fuzz.token_set_ratio(" ".join(jawab), " ".join(k))))
    return {"benar": False, "ragu": True, "alasan": "tidak cocok dengan kunci", "kemiripan": terbaik}
