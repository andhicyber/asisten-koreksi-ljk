"""Pemeriksaan pembaruan versi lewat GitHub Releases API.

Hanya dijalankan ketika guru secara eksplisit mengklik tombol "Cek versi baru".
Tidak ada pengiriman data pengguna atau telemetri.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import NAMA_APLIKASI, __version__

REPO_GITHUB = "andhicyber/asisten-koreksi-ljk"
URL_REPO = f"https://github.com/{REPO_GITHUB}"
URL_RILIS = f"{URL_REPO}/releases"
URL_API_TERBARU = f"https://api.github.com/repos/{REPO_GITHUB}/releases/latest"


@dataclass
class HasilCekVersi:
    status: str         # "terbaru" | "ada_baru" | "belum_rilis" | "gagal"
    versi_baru: str = ""
    url: str = URL_RILIS
    pesan: str = ""


def pecah_versi(teks: str) -> tuple[int, ...]:
    """'v1.2.3-beta' -> (1, 2, 3)."""
    angka = re.findall(r"\d+", (teks or "").lstrip("vV"))
    return tuple(int(x) for x in angka[:4]) if angka else (0,)


def cek_rilis_terbaru(versi_saat_ini: str = __version__, batas_waktu: int = 8) -> HasilCekVersi:
    req = urllib.request.Request(
        URL_API_TERBARU,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{NAMA_APLIKASI}/{versi_saat_ini}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=batas_waktu) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return HasilCekVersi(
                status="belum_rilis",
                url=URL_RILIS,
                pesan=f"Versi terpasang: {versi_saat_ini}.\n\nBelum ada rilis resmi yang diterbitkan di GitHub.",
            )
        return HasilCekVersi(
            status="gagal",
            url=URL_RILIS,
            pesan=f"Gagal memeriksa pembaruan (server GitHub menjawab galat {e.code}).\n"
                  f"Versi terpasang: {versi_saat_ini}.",
        )
    except (urllib.error.URLError, TimeoutError, OSError):
        return HasilCekVersi(
            status="gagal",
            url=URL_RILIS,
            pesan="Tidak dapat memeriksa versi baru. Pastikan komputer terhubung ke internet.\n"
                  f"Versi terpasang: {versi_saat_ini}.",
        )
    except ValueError:
        return HasilCekVersi(
            status="gagal",
            url=URL_RILIS,
            pesan=f"Respons server tidak dapat dibaca.\nVersi terpasang: {versi_saat_ini}.",
        )

    tag = str(data.get("tag_name") or "").strip()
    url_unduh = str(data.get("html_url") or URL_RILIS).strip()
    if not tag:
        return HasilCekVersi(
            status="belum_rilis",
            url=URL_RILIS,
            pesan=f"Versi terpasang: {versi_saat_ini}.\n\nBelum ada rilis resmi yang diterbitkan di GitHub.",
        )

    if pecah_versi(tag) > pecah_versi(versi_saat_ini):
        return HasilCekVersi(
            status="ada_baru",
            versi_baru=tag,
            url=url_unduh,
            pesan=f"Versi baru tersedia: {tag} (terpasang: v{versi_saat_ini}).\n\n"
                  "Apakah Anda ingin membuka halaman unduhan di browser sekarang?",
        )

    return HasilCekVersi(
        status="terbaru",
        versi_baru=tag,
        url=url_unduh,
        pesan=f"Aplikasi Anda sudah menggunakan versi terbaru (v{versi_saat_ini}).",
    )
