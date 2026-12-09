"""Pemeriksaan pembaruan versi & pemasangan patch otomatis/lokal.

Hanya dijalankan ketika guru secara eksplisit mengklik tombol "Cek versi baru"
atau "Pasang patch (.zip)". Tidak ada pengiriman data pengguna atau telemetri.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import NAMA_APLIKASI, __version__

REPO_GITHUB = "andhicyber/asisten-koreksi-ljk"
URL_REPO = f"https://github.com/{REPO_GITHUB}"
URL_RILIS = f"{URL_REPO}/releases"
URL_API_TERBARU = f"https://api.github.com/repos/{REPO_GITHUB}/releases/latest"

NAMA_EXE_WINDOWS = "AsistenKoreksiLJK.exe"
NAMA_MANIFES = "patch_manifest.json"
BERKAS_DILARANG = {"portable.txt", "pengaturan.json"}


@dataclass
class HasilCekVersi:
    status: str         # "terbaru" | "ada_baru" | "belum_rilis" | "gagal"
    versi_baru: str = ""
    url: str = URL_RILIS
    pesan: str = ""
    url_patch: str = ""
    nama_patch: str = ""
    ukuran_patch: int = 0
    sha256_patch: str = ""
    catatan_rilis: str = ""


@dataclass
class PatchSiap:
    folder_staging: Path
    versi: str
    daftar_berkas: list[str]
    sha256_zip: str


def pecah_versi(teks: str) -> tuple[int, ...]:
    """'v1.2.3-beta' -> (1, 2, 3)."""
    angka = re.findall(r"\d+", (teks or "").lstrip("vV"))
    return tuple(int(x) for x in angka[:4]) if angka else (0,)


def format_ukuran(byte: int) -> str:
    if byte <= 0:
        return ""
    if byte < 1024 * 1024:
        return f"{max(1, round(byte / 1024))} KB"
    return f"{byte / (1024 * 1024):.1f} MB".replace(".", ",")


def _pilih_aset_patch(assets: list[dict]) -> tuple[str, str, int, str]:
    """Cari aset patch Windows (.zip) dan hash SHA-256 (bila tersedia di metadata rilis)."""
    if not isinstance(assets, list):
        return "", "", 0, ""
    calon = None
    for a in assets:
        if not isinstance(a, dict):
            continue
        nama = str(a.get("name") or "")
        low = nama.lower()
        if low.endswith(".zip") and "patch" in low and ("win" in low or "windows" in low or "linux" not in low):
            calon = a
            if "win" in low:
                break
    if not calon:
        return "", "", 0, ""

    url = str(calon.get("browser_download_url") or "").strip()
    nama = str(calon.get("name") or "").strip()
    ukuran = int(calon.get("size") or 0)
    sha256 = ""
    digest = str(calon.get("digest") or "").strip()
    if digest.lower().startswith("sha256:"):
        kandidat = digest.split(":", 1)[1].strip().lower()
        if re.fullmatch(r"[0-9a-f]{64}", kandidat):
            sha256 = kandidat
    return url, nama, ukuran, sha256


def _ambil_sha256_dari_catatan(catatan: str, nama_patch: str) -> str:
    if not catatan or not nama_patch:
        return ""
    pola = re.compile(rf"([0-9a-fA-F]{{64}})\s+\*?{re.escape(nama_patch)}\b")
    m = pola.search(catatan)
    return m.group(1).lower() if m else ""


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
    catatan = str(data.get("body") or "").strip()
    if not tag:
        return HasilCekVersi(
            status="belum_rilis",
            url=URL_RILIS,
            pesan=f"Versi terpasang: {versi_saat_ini}.\n\nBelum ada rilis resmi yang diterbitkan di GitHub.",
        )

    if pecah_versi(tag) > pecah_versi(versi_saat_ini):
        url_patch, nama_patch, ukuran_patch, sha256_patch = _pilih_aset_patch(data.get("assets") or [])
        if not sha256_patch and nama_patch:
            sha256_patch = _ambil_sha256_dari_catatan(catatan, nama_patch)
        if url_patch:
            ket_uk = f" ({format_ukuran(ukuran_patch)})" if ukuran_patch else ""
            pesan = (
                f"Versi baru tersedia: {tag} (terpasang: v{versi_saat_ini}).\n"
                f"Patch ringan tersedia: {nama_patch}{ket_uk} — data dan pengaturan tidak akan hilang."
            )
        else:
            pesan = (
                f"Versi baru tersedia: {tag} (terpasang: v{versi_saat_ini}).\n\n"
                "Apakah Anda ingin membuka halaman unduhan di browser sekarang?"
            )
        return HasilCekVersi(
            status="ada_baru",
            versi_baru=tag,
            url=url_unduh,
            pesan=pesan,
            url_patch=url_patch,
            nama_patch=nama_patch,
            ukuran_patch=ukuran_patch,
            sha256_patch=sha256_patch,
            catatan_rilis=catatan,
        )

    return HasilCekVersi(
        status="terbaru",
        versi_baru=tag,
        url=url_unduh,
        pesan=f"Aplikasi Anda sudah menggunakan versi terbaru (v{versi_saat_ini}).",
    )


# ---------------------------------------------------------------------------
# Unduh, verifikasi, dan pasang patch (.zip)
# ---------------------------------------------------------------------------
def hitung_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for blok in iter(lambda: f.read(65536), b""):
            h.update(blok)
    return h.hexdigest().lower()


def unduh_berkas_patch(
    url: str,
    tujuan: Path,
    kemajuan: Callable[[int, str], None] | None = None,
    batas_waktu: int = 30,
) -> Path:
    """Unduh arsip patch ke `tujuan` sambil melaporkan persentase kemajuan."""
    if not url.lower().startswith("https://"):
        raise ValueError("URL unduhan patch harus menggunakan HTTPS.")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": f"{NAMA_APLIKASI}/{__version__}"},
    )
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    tmp = tujuan.with_suffix(tujuan.suffix + ".part")
    try:
        with urllib.request.urlopen(req, timeout=batas_waktu) as r:
            total = int(r.headers.get("Content-Length") or 0)
            terunduh = 0
            with tmp.open("wb") as out:
                while True:
                    blok = r.read(65536)
                    if not blok:
                        break
                    out.write(blok)
                    terunduh += len(blok)
                    if kemajuan:
                        if total > 0:
                            pct = min(99, int(terunduh * 100 / total))
                            kemajuan(pct, f"Mengunduh patch… {format_ukuran(terunduh)} / {format_ukuran(total)}")
                        else:
                            kemajuan(50, f"Mengunduh patch… {format_ukuran(terunduh)}")
        os.replace(tmp, tujuan)
    except Exception:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise
    if kemajuan:
        kemajuan(100, "Unduhan selesai. Memverifikasi berkas patch…")
    return tujuan


def _path_patch_aman(nama: str) -> str:
    """Validasi jalur relatif di dalam arsip ZIP (anti Zip-Slip & lindungi data pengguna)."""
    norm = nama.replace("\\", "/").strip("/")
    if not norm or norm.startswith("/") or ":" in norm:
        raise ValueError(f"Jalur tidak sah di dalam arsip patch: {nama}")
    bagian = norm.split("/")
    if any(b in ("", ".", "..") for b in bagian):
        raise ValueError(f"Jalur berbahaya terdeteksi di arsip patch: {nama}")
    low = norm.lower()
    if bagian[0].lower() == "data_portabel" or bagian[-1].lower() in BERKAS_DILARANG or low.endswith(".db"):
        raise ValueError(f"Patch tidak boleh menyentuh berkas data pengguna: {nama}")
    if norm == NAMA_MANIFES or norm == NAMA_EXE_WINDOWS or bagian[0] == "_internal":
        return norm
    raise ValueError(f"Berkas tidak dikenali di dalam paket patch: {nama}")


def siapkan_patch_zip(
    path_zip: Path,
    sha256_diharapkan: str = "",
    folder_kerja: Path | None = None,
) -> PatchSiap:
    """Verifikasi integritas & ekstrak arsip patch ke folder staging sementara."""
    path_zip = Path(path_zip)
    if not path_zip.is_file():
        raise FileNotFoundError(f"Berkas patch tidak ditemukan: {path_zip}")

    sha_aktual = hitung_sha256(path_zip)
    if sha256_diharapkan:
        if sha_aktual != sha256_diharapkan.strip().lower():
            raise ValueError(
                "Checksum SHA-256 berkas patch tidak cocok. Unduhan mungkin rusak atau tidak valid."
            )

    staging = Path(folder_kerja) if folder_kerja else Path(tempfile.mkdtemp(prefix="aljk_patch_"))
    staging.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(path_zip, "r") as zf:
            entri = [info for info in zf.infolist() if not info.is_dir()]
            if not entri:
                raise ValueError("Arsip patch kosong.")

            # Jika arsip dibungkus dalam satu folder root yang aman, buang prefiks root tersebut.
            jalur_norm = [i.filename.replace("\\", "/").strip("/") for i in entri]
            awalan_list = [p.split("/")[0] for p in jalur_norm]
            prefiks = ""
            if (
                len(set(awalan_list)) == 1
                and all("/" in p for p in jalur_norm)
                and awalan_list[0] not in ("", ".", "..", NAMA_EXE_WINDOWS, "_internal", NAMA_MANIFES)
                and ":" not in awalan_list[0]
            ):
                prefiks = awalan_list[0] + "/"

            daftar_berkas: list[str] = []
            for info in entri:
                rel_raw = info.filename.replace("\\", "/").lstrip("/")
                if prefiks and rel_raw.startswith(prefiks):
                    rel_raw = rel_raw[len(prefiks):]
                rel = _path_patch_aman(rel_raw)
                tujuan = (staging / rel).resolve()
                if staging.resolve() not in tujuan.parents and tujuan != staging.resolve():
                    raise ValueError(f"Jalur keluar dari folder staging: {rel}")
                tujuan.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, tujuan.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                if rel != NAMA_MANIFES:
                    daftar_berkas.append(rel)

        if NAMA_EXE_WINDOWS not in daftar_berkas:
            raise ValueError(f"Arsip patch harus berisi berkas {NAMA_EXE_WINDOWS}.")

        exe_baru = staging / NAMA_EXE_WINDOWS
        with exe_baru.open("rb") as f:
            if f.read(2) != b"MZ":
                raise ValueError(f"Berkas {NAMA_EXE_WINDOWS} di dalam patch bukan berkas program Windows yang valid.")

        versi_patch = ""
        manifes_path = staging / NAMA_MANIFES
        if manifes_path.is_file():
            manifes = json.loads(manifes_path.read_text(encoding="utf-8"))
            versi_patch = str(manifes.get("versi") or "").strip()
            hash_map = manifes.get("sha256") or {}
            if isinstance(hash_map, dict):
                for rel, exp_hash in hash_map.items():
                    rel_bersih = _path_patch_aman(rel)
                    target = staging / rel_bersih
                    if not target.is_file():
                        raise ValueError(f"Berkas yang tercatat di manifes tidak ada: {rel_bersih}")
                    if hitung_sha256(target) != str(exp_hash).strip().lower():
                        raise ValueError(f"Integritas berkas rusak pada patch: {rel_bersih}")

        return PatchSiap(
            folder_staging=staging,
            versi=versi_patch,
            daftar_berkas=sorted(daftar_berkas),
            sha256_zip=sha_aktual,
        )
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def folder_program_terpasang() -> Path | None:
    """Kembalikan folder instalasi .exe saat berjalan sebagai aplikasi terpaket (frozen)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return None


def bisa_menulis_folder(folder: Path) -> bool:
    uji = folder / f".aljk_uji_tulis_{os.getpid()}.tmp"
    try:
        uji.write_text("ok", encoding="utf-8")
        uji.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def cari_powershell() -> str | None:
    """Cari jalur absolut powershell.exe / pwsh.exe tanpa bergantung pada PATH."""
    kandidat: list[Path] = []
    for env_var in ("SystemRoot", "WINDIR"):
        akar = os.environ.get(env_var)
        if akar:
            kandidat.append(Path(akar) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")
            kandidat.append(Path(akar) / "Sysnative" / "WindowsPowerShell" / "v1.0" / "powershell.exe")
    kandidat.append(Path(r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"))
    for nama in ("powershell.exe", "powershell", "pwsh.exe", "pwsh"):
        ditemukan = shutil.which(nama)
        if ditemukan:
            kandidat.append(Path(ditemukan))
    pf = os.environ.get("ProgramFiles")
    if pf:
        kandidat.append(Path(pf) / "PowerShell" / "7" / "pwsh.exe")

    terlihat: set[str] = set()
    for p in kandidat:
        kunci = str(p).lower()
        if kunci in terlihat:
            continue
        terlihat.add(kunci)
        try:
            if p.is_file():
                return str(p)
        except OSError:
            continue
    return None


def cari_cmd() -> str | None:
    """Cari jalur absolut cmd.exe sebagai cadangan bila PowerShell tidak tersedia."""
    kandidat: list[Path] = []
    comspec = os.environ.get("ComSpec") or os.environ.get("COMSPEC")
    if comspec:
        kandidat.append(Path(comspec))
    for env_var in ("SystemRoot", "WINDIR"):
        akar = os.environ.get(env_var)
        if akar:
            kandidat.append(Path(akar) / "System32" / "cmd.exe")
    kandidat.append(Path(r"C:\Windows\System32\cmd.exe"))
    for nama in ("cmd.exe", "cmd"):
        ditemukan = shutil.which(nama)
        if ditemukan:
            kandidat.append(Path(ditemukan))

    terlihat: set[str] = set()
    for p in kandidat:
        kunci = str(p).lower()
        if kunci in terlihat:
            continue
        terlihat.add(kunci)
        try:
            if p.is_file():
                return str(p)
        except OSError:
            continue
    return None


def buat_skrip_terapkan_patch(
    patch: PatchSiap,
    folder_target: Path,
    pid_induk: int,
    buka_ulang: bool = True,
) -> Path:
    """Buat skrip PowerShell terpisah untuk menimpa file setelah aplikasi keluar + rollback otomatis bila gagal."""
    sumber_dir = patch.folder_staging.resolve()
    target_dir = Path(folder_target).resolve()
    skrip_path = sumber_dir / "terapkan_patch.ps1"
    exe_target = target_dir / NAMA_EXE_WINDOWS

    def _ps_quote(s: str) -> str:
        return "'" + s.replace("'", "''") + "'"

    baris = [
        "$ErrorActionPreference = 'Stop'",
        f"$pidInduk = {int(pid_induk)}",
        f"$sumber = {_ps_quote(str(sumber_dir))}",
        f"$tujuan = {_ps_quote(str(target_dir))}",
        f"$exeTujuan = {_ps_quote(str(exe_target))}",
        "$cadangan = $exeTujuan + '.bak'",
        "for ($i = 0; $i -lt 60; $i++) {",
        "  if (-not (Get-Process -Id $pidInduk -ErrorAction SilentlyContinue)) { break }",
        "  Start-Sleep -Milliseconds 250",
        "}",
        "Start-Sleep -Milliseconds 300",
        "function Salin-DenganUlang([string]$asal, [string]$tuj) {",
        "  $akhirErr = $null",
        "  for ($c = 0; $c -lt 12; $c++) {",
        "    try {",
        "      Copy-Item -LiteralPath $asal -Destination $tuj -Force",
        "      return",
        "    } catch {",
        "      $akhirErr = $_",
        "      Start-Sleep -Milliseconds 300",
        "    }",
        "  }",
        "  throw $akhirErr",
        "}",
        "try {",
        "  $sumber = (Get-Item -LiteralPath $sumber).FullName",
        "  if (Test-Path -LiteralPath $exeTujuan) { Copy-Item -LiteralPath $exeTujuan -Destination $cadangan -Force }",
        "  $daftar = Get-ChildItem -LiteralPath $sumber -Recurse -File | Where-Object { $_.Name -notin @('patch_manifest.json','terapkan_patch.ps1','terapkan_patch.cmd') }",
        "  foreach ($f in $daftar) {",
        "    $rel = $f.FullName.Substring($sumber.Length).TrimStart('\\','/')",
        "    $dst = Join-Path $tujuan $rel",
        "    $dir = Split-Path -Parent $dst",
        "    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }",
        "    Salin-DenganUlang $f.FullName $dst",
        "  }",
        "  if (Test-Path -LiteralPath $cadangan) { Remove-Item -LiteralPath $cadangan -Force -ErrorAction SilentlyContinue }",
        "} catch {",
        "  if (Test-Path -LiteralPath $cadangan) { Copy-Item -LiteralPath $cadangan -Destination $exeTujuan -Force -ErrorAction SilentlyContinue }",
        "  exit 1",
        "}",
        f"if ({'$true' if buka_ulang else '$false'} -and (Test-Path -LiteralPath $exeTujuan)) {{ Start-Process -FilePath $exeTujuan -WorkingDirectory $tujuan }}",
        "Remove-Item -LiteralPath $sumber -Recurse -Force -ErrorAction SilentlyContinue",
    ]
    skrip_path.write_text("\r\n".join(baris) + "\r\n", encoding="utf-8-sig")
    return skrip_path


def buat_skrip_terapkan_patch_cmd(
    patch: PatchSiap,
    folder_target: Path,
    pid_induk: int,
    buka_ulang: bool = True,
) -> Path:
    """Buat skrip Batch (.cmd) cadangan bila PowerShell tidak tersedia/diblokir di komputer pengguna."""
    sumber_dir = patch.folder_staging.resolve()
    target_dir = Path(folder_target).resolve()
    skrip_path = sumber_dir / "terapkan_patch.cmd"
    exe_target = target_dir / NAMA_EXE_WINDOWS
    cadangan = target_dir / f"{NAMA_EXE_WINDOWS}.bak"

    def _bat_esc(s: str) -> str:
        return s.replace("%", "%%")

    baris = [
        "@echo off",
        "setlocal EnableExtensions",
        "chcp 65001 >nul 2>&1",
        f"set \"PID_INDUK={int(pid_induk)}\"",
        f"set \"SUMBER={_bat_esc(str(sumber_dir))}\"",
        f"set \"TUJUAN={_bat_esc(str(target_dir))}\"",
        f"set \"EXE_TUJUAN={_bat_esc(str(exe_target))}\"",
        f"set \"CADANGAN={_bat_esc(str(cadangan))}\"",
        "set \"TASKLIST_EXE=%SystemRoot%\\System32\\tasklist.exe\"",
        "set \"FINDSTR_EXE=%SystemRoot%\\System32\\findstr.exe\"",
        "set \"PING_EXE=%SystemRoot%\\System32\\ping.exe\"",
        "for /L %%I in (1,1,30) do (",
        "  if exist \"%TASKLIST_EXE%\" if exist \"%FINDSTR_EXE%\" (",
        "    \"%TASKLIST_EXE%\" /FI \"PID eq %PID_INDUK%\" /NH 2>nul | \"%FINDSTR_EXE%\" /C:\"%PID_INDUK%\" >nul",
        "    if errorlevel 1 goto :mulai_salin",
        "  ) else (",
        "    goto :mulai_salin",
        "  )",
        "  if exist \"%PING_EXE%\" \"%PING_EXE%\" -n 2 127.0.0.1 >nul 2>&1",
        ")",
        ":mulai_salin",
        "if exist \"%EXE_TUJUAN%\" copy /Y \"%EXE_TUJUAN%\" \"%CADANGAN%\" >nul || goto :gagal",
    ]
    for rel in patch.daftar_berkas:
        src_file = sumber_dir / rel
        dst_file = target_dir / rel
        baris.append(f'if not exist "{_bat_esc(str(dst_file.parent))}" mkdir "{_bat_esc(str(dst_file.parent))}"')
        baris.append(f'call :salin_ulang "{_bat_esc(str(src_file))}" "{_bat_esc(str(dst_file))}" || goto :gagal')

    baris.extend([
        "if exist \"%CADANGAN%\" del /F /Q \"%CADANGAN%\" >nul 2>&1",
        "if exist \"%SUMBER%\\_internal\" rd /S /Q \"%SUMBER%\\_internal\" >nul 2>&1",
        f"if exist \"%SUMBER%\\{NAMA_EXE_WINDOWS}\" del /F /Q \"%SUMBER%\\{NAMA_EXE_WINDOWS}\" >nul 2>&1",
    ])
    if buka_ulang:
        baris.append("if exist \"%EXE_TUJUAN%\" start \"\" /D \"%TUJUAN%\" \"%EXE_TUJUAN%\"")
    baris.extend([
        "exit /b 0",
        ":gagal",
        "if exist \"%CADANGAN%\" copy /Y \"%CADANGAN%\" \"%EXE_TUJUAN%\" >nul 2>&1",
        "exit /b 1",
        ":salin_ulang",
        "for /L %%C in (1,1,12) do (",
        "  copy /Y \"%~1\" \"%~2\" >nul 2>&1 && exit /b 0",
        "  if exist \"%PING_EXE%\" \"%PING_EXE%\" -n 2 127.0.0.1 >nul 2>&1",
        ")",
        "exit /b 1",
    ])
    skrip_path.write_text("\r\n".join(baris) + "\r\n", encoding="utf-8")
    return skrip_path


def jalankan_pasang_patch(patch: PatchSiap, folder_target: Path | None = None) -> None:
    """Luncurkan skrip pemasang patch secara terpisah (meminta UAC hanya bila folder butuh izin admin)."""
    if not sys.platform.startswith("win"):
        raise RuntimeError("Pemasangan patch otomatis saat ini hanya tersedia untuk Windows.")
    target = folder_target or folder_program_terpasang()
    if target is None:
        raise RuntimeError(
            "Aplikasi sedang berjalan dari kode sumber (bukan .exe terpasang). "
            "Patch otomatis hanya berlaku pada versi Windows terpasang atau Portable."
        )
    target = Path(target).resolve()
    pid_induk = os.getpid()
    ps_exe = cari_powershell()
    cmd_exe = cari_cmd()

    kandidat_peluncur: list[tuple[str, list[str], str]] = []
    if ps_exe:
        skrip_ps = buat_skrip_terapkan_patch(patch, target, pid_induk, buka_ulang=True)
        arg_ps = f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{skrip_ps}"'
        kandidat_peluncur.append(
            (ps_exe, [ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(skrip_ps)], arg_ps)
        )
    if cmd_exe:
        skrip_cmd = buat_skrip_terapkan_patch_cmd(patch, target, pid_induk, buka_ulang=True)
        arg_cmd = f'/d /c "{skrip_cmd}"'
        kandidat_peluncur.append((cmd_exe, [cmd_exe, "/d", "/c", str(skrip_cmd)], arg_cmd))

    if not kandidat_peluncur:
        raise RuntimeError(
            "Windows PowerShell maupun Command Prompt (cmd.exe) tidak ditemukan di sistem ini. "
            "Silakan pasang pembaruan secara manual menggunakan installer terbaru."
        )

    if bisa_menulis_folder(target):
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        galat_terakhir: Exception | None = None
        for _, argv, _ in kandidat_peluncur:
            try:
                subprocess.Popen(argv, creationflags=flags, close_fds=True)
                return
            except OSError as e:
                galat_terakhir = e
        raise RuntimeError(f"Gagal menjalankan pemasang patch: {galat_terakhir}")
    else:
        import ctypes

        galat_uac = False
        for exe_path, _, arg_str in kandidat_peluncur:
            rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe_path, arg_str, str(target), 0)
            if rc > 32:
                return
            if rc in (5, 1223):
                galat_uac = True
                break
        if galat_uac:
            raise RuntimeError("Pemasangan patch dibatalkan atau izin administrator ditolak.")
        raise RuntimeError(
            "Pemasangan patch tidak dapat dijalankan dengan izin administrator. "
            "Coba jalankan aplikasi sebagai Administrator atau pasang ulang lewat installer."
        )
