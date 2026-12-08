"""Buat arsip patch ringan (~3-5 MB) dari hasil build PyInstaller dist/AsistenKoreksiLJK.

Pemakaian (dari folder utama repositori):
    python packaging/buat_patch.py
    python packaging/buat_patch.py --versi 1.0.1

Keluaran:
    dist/AsistenKoreksiLJK-<versi>-Patch-Windows.zip
    dist/AsistenKoreksiLJK-<versi>-Patch-Windows.zip.sha256
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR / "src"))

from asisten_ljk import __version__  # noqa: E402
from asisten_ljk.pembaruan import NAMA_EXE_WINDOWS, NAMA_MANIFES  # noqa: E402


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for blok in iter(lambda: f.read(65536), b""):
            h.update(blok)
    return h.hexdigest().lower()


def buat_paket_patch(
    folder_dist: Path,
    tujuan_zip: Path,
    versi: str = __version__,
    sertakan_aset: bool = True,
) -> tuple[Path, str]:
    """Kemas AsistenKoreksiLJK.exe + berkas aset/lisensi + patch_manifest.json ke arsip ZIP patch."""
    exe = folder_dist / NAMA_EXE_WINDOWS
    if not exe.is_file():
        raise FileNotFoundError(f"Tidak ditemukan {exe}. Bangun aplikasi dulu dengan PyInstaller.")

    berkas_kandidat: list[tuple[Path, str]] = [(exe, NAMA_EXE_WINDOWS)]
    internal = folder_dist / "_internal"
    for nama_meta in ("LICENSE", "AUTHORS", "README.md"):
        p = internal / nama_meta
        if p.is_file():
            berkas_kandidat.append((p, f"_internal/{nama_meta}"))
    if sertakan_aset:
        aset_dir = internal / "asisten_ljk" / "aset"
        if aset_dir.is_dir():
            for f in sorted(aset_dir.rglob("*")):
                if f.is_file():
                    rel = f.relative_to(folder_dist).as_posix()
                    berkas_kandidat.append((f, rel))

    peta_hash = {rel: _sha256(src) for src, rel in berkas_kandidat}
    manifes = {
        "aplikasi": "Asisten Koreksi LJK",
        "versi": versi,
        "dibuat_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sha256": peta_hash,
    }

    tujuan_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(tujuan_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for src, rel in berkas_kandidat:
            zf.write(src, arcname=rel)
        zf.writestr(NAMA_MANIFES, json.dumps(manifes, indent=2, ensure_ascii=False))

    hash_zip = _sha256(tujuan_zip)
    tujuan_zip.with_suffix(tujuan_zip.suffix + ".sha256").write_text(
        f"{hash_zip}  {tujuan_zip.name}\n", encoding="utf-8"
    )
    return tujuan_zip, hash_zip


def main() -> int:
    parser = argparse.ArgumentParser(description="Buat paket patch Windows ringan Asisten Koreksi LJK.")
    parser.add_argument("--versi", default=__version__, help="Nomor versi patch (bawaan: __version__).")
    parser.add_argument(
        "--dist",
        default=str(AKAR / "dist" / "AsistenKoreksiLJK"),
        help="Folder hasil build PyInstaller (bawaan: dist/AsistenKoreksiLJK).",
    )
    parser.add_argument("--out", default="", help="Jalur berkas ZIP keluaran.")
    args = parser.parse_args()

    dist_dir = Path(args.dist)
    out_zip = Path(args.out) if args.out else (AKAR / "dist" / f"AsistenKoreksiLJK-{args.versi}-Patch-Windows.zip")
    zip_path, sha = buat_paket_patch(dist_dir, out_zip, versi=args.versi)
    uk_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"Patch berhasil dibuat: {zip_path} ({uk_mb:.2f} MB)")
    print(f"SHA-256: {sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
