"""Pengujian sistem pembaruan & patch otomatis/lokal (pembaruan.py, buat_patch.py, HalTentang)."""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from asisten_ljk import pembaruan
from asisten_ljk.konfigurasi import Pengaturan
from asisten_ljk.ui.app import Jendela
from asisten_ljk.ui.konteks import Konteks

AKAR = Path(__file__).resolve().parent.parent


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().lower()


def test_deteksi_aset_patch_github_dan_sha256(monkeypatch):
    sha_contoh = "a" * 64

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self
        def __exit__(self, *a):
            self.close()

    # 1. Aset patch dengan field digest sha256 bawaan GitHub Releases API
    payload = {
        "tag_name": "v1.0.1",
        "html_url": "https://github.com/andhicyber/asisten-koreksi-ljk/releases/tag/v1.0.1",
        "body": "Perbaikan editor urutan soal.",
        "assets": [
            {
                "name": "AsistenKoreksiLJK-1.0.1-Windows-Setup.exe",
                "size": 57000000,
                "browser_download_url": "https://github.com/andhicyber/asisten-koreksi-ljk/releases/download/v1.0.1/setup.exe",
            },
            {
                "name": "AsistenKoreksiLJK-1.0.1-Patch-Windows.zip",
                "size": 3950000,
                "digest": f"sha256:{sha_contoh}",
                "browser_download_url": "https://github.com/andhicyber/asisten-koreksi-ljk/releases/download/v1.0.1/AsistenKoreksiLJK-1.0.1-Patch-Windows.zip",
            },
        ],
    }
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=8: _Resp(json.dumps(payload).encode("utf-8")))
    h = pembaruan.cek_rilis_terbaru("1.0.0")
    assert h.status == "ada_baru"
    assert h.versi_baru == "v1.0.1"
    assert h.nama_patch == "AsistenKoreksiLJK-1.0.1-Patch-Windows.zip"
    assert h.ukuran_patch == 3950000
    assert h.sha256_patch == sha_contoh
    assert "Patch ringan tersedia" in h.pesan

    # 2. Fallback SHA-256 dari catatan rilis (body) bila digest tidak ada
    sha_body = "b" * 64
    del payload["assets"][1]["digest"]
    payload["body"] = f"Checksum:\n{sha_body}  AsistenKoreksiLJK-1.0.1-Patch-Windows.zip\n"
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=8: _Resp(json.dumps(payload).encode("utf-8")))
    h2 = pembaruan.cek_rilis_terbaru("1.0.0")
    assert h2.sha256_patch == sha_body


def test_buat_dan_siapkan_patch_zip_valid(tmp_path):
    sys.path.insert(0, str(AKAR / "packaging"))
    from buat_patch import buat_paket_patch

    dist_palsu = tmp_path / "dist" / "AsistenKoreksiLJK"
    (dist_palsu / "_internal" / "asisten_ljk" / "aset").mkdir(parents=True)
    (dist_palsu / "AsistenKoreksiLJK.exe").write_bytes(b"MZ" + b"EXE_BARU_101" * 100)
    (dist_palsu / "_internal" / "LICENSE").write_text("GNU GPL-3.0 + pasal 7b", encoding="utf-8")
    (dist_palsu / "_internal" / "AUTHORS").write_text("Andhi, Nurul, Fitri", encoding="utf-8")
    (dist_palsu / "_internal" / "asisten_ljk" / "aset" / "tes.txt").write_text("aset baru", encoding="utf-8")

    out_zip = tmp_path / "AsistenKoreksiLJK-1.0.1-Patch-Windows.zip"
    zip_path, sha_zip = buat_paket_patch(dist_palsu, out_zip, versi="1.0.1")
    assert zip_path.is_file()
    assert out_zip.with_suffix(".zip.sha256").is_file()

    siap = pembaruan.siapkan_patch_zip(zip_path, sha256_diharapkan=sha_zip, folder_kerja=tmp_path / "staging")
    assert siap.versi == "1.0.1"
    assert "AsistenKoreksiLJK.exe" in siap.daftar_berkas
    assert "_internal/LICENSE" in siap.daftar_berkas
    assert "_internal/asisten_ljk/aset/tes.txt" in siap.daftar_berkas
    assert (siap.folder_staging / "AsistenKoreksiLJK.exe").read_bytes().startswith(b"MZ")


def test_keamanan_patch_tolak_zip_slip_data_pengguna_dan_hash_salah(tmp_path):
    # 1. Zip-Slip (..)
    z_slip = tmp_path / "slip.zip"
    with zipfile.ZipFile(z_slip, "w") as zf:
        zf.writestr("../jahat.exe", b"MZ123")
    with pytest.raises(ValueError, match="berbahaya"):
        pembaruan.siapkan_patch_zip(z_slip)

    # 2. Menyentuh data pengguna (portable.txt / data_portabel / .db)
    for jalur_larang in ("portable.txt", "data_portabel/konfigurasi/pengaturan.json", "_internal/ujian.db"):
        z_data = tmp_path / "data.zip"
        with zipfile.ZipFile(z_data, "w") as zf:
            zf.writestr("AsistenKoreksiLJK.exe", b"MZok")
            zf.writestr(jalur_larang, b"jangan sentuh")
        with pytest.raises(ValueError, match="data pengguna"):
            pembaruan.siapkan_patch_zip(z_data)

    # 3. SHA-256 tidak cocok
    z_ok = tmp_path / "ok.zip"
    with zipfile.ZipFile(z_ok, "w") as zf:
        zf.writestr("AsistenKoreksiLJK.exe", b"MZok")
    with pytest.raises(ValueError, match="SHA-256"):
        pembaruan.siapkan_patch_zip(z_ok, sha256_diharapkan="0" * 64)

    # 4. Header bukan program Windows (MZ)
    z_bukan_mz = tmp_path / "bukan_mz.zip"
    with zipfile.ZipFile(z_bukan_mz, "w") as zf:
        zf.writestr("AsistenKoreksiLJK.exe", b"BUKAN_EXE")
    with pytest.raises(ValueError, match="program Windows"):
        pembaruan.siapkan_patch_zip(z_bukan_mz)

    # 5. Hash manifes tidak cocok (berkas dimodifikasi)
    z_tamper = tmp_path / "tamper.zip"
    with zipfile.ZipFile(z_tamper, "w") as zf:
        zf.writestr("AsistenKoreksiLJK.exe", b"MZ_ISI_DIUBAH")
        zf.writestr(
            "patch_manifest.json",
            json.dumps({"versi": "1.0.1", "sha256": {"AsistenKoreksiLJK.exe": _sha256_bytes(b"MZ_ASLI")}}),
        )
    with pytest.raises(ValueError, match="Integritas"):
        pembaruan.siapkan_patch_zip(z_tamper)


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Skrip PowerShell khusus Windows")
def test_skrip_terapkan_patch_menimpa_exe_dan_jaga_data_pengguna(tmp_path):
    # Siapkan folder instalasi simulasi (berisi exe lama + data pengguna portabel)
    app_dir = tmp_path / "AppTerpasang"
    (app_dir / "_internal" / "asisten_ljk" / "aset").mkdir(parents=True)
    (app_dir / "data_portabel" / "konfigurasi").mkdir(parents=True)
    (app_dir / "AsistenKoreksiLJK.exe").write_bytes(b"MZ_VERSI_LAMA_100")
    (app_dir / "portable.txt").write_text("mode portabel", encoding="utf-8")
    (app_dir / "data_portabel" / "konfigurasi" / "pengaturan.json").write_text(
        '{"identitas":{"sekolah":"SDN Asli"}}', encoding="utf-8"
    )

    # Siapkan ZIP patch versi baru
    z_patch = tmp_path / "patch.zip"
    exe_baru = b"MZ_VERSI_BARU_101"
    with zipfile.ZipFile(z_patch, "w") as zf:
        zf.writestr("AsistenKoreksiLJK.exe", exe_baru)
        zf.writestr("_internal/asisten_ljk/aset/baru.txt", "aset-v101")
        zf.writestr(
            "patch_manifest.json",
            json.dumps({"versi": "1.0.1", "sha256": {"AsistenKoreksiLJK.exe": _sha256_bytes(exe_baru)}}),
        )

    patch = pembaruan.siapkan_patch_zip(z_patch, folder_kerja=tmp_path / "staging_ps")
    skrip = pembaruan.buat_skrip_terapkan_patch(patch, app_dir, pid_induk=99999999, buka_ulang=False)

    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(skrip)],
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert (app_dir / "AsistenKoreksiLJK.exe").read_bytes() == exe_baru
    assert (app_dir / "_internal" / "asisten_ljk" / "aset" / "baru.txt").read_text(encoding="utf-8") == "aset-v101"
    # Data pengguna tidak tersentuh sama sekali!
    assert (app_dir / "portable.txt").read_text(encoding="utf-8") == "mode portabel"
    assert "SDN Asli" in (app_dir / "data_portabel" / "konfigurasi" / "pengaturan.json").read_text(encoding="utf-8")
    assert not (app_dir / "AsistenKoreksiLJK.exe.bak").exists()
    assert not (app_dir / "patch_manifest.json").exists()


def test_ui_tentang_patch_online_dan_lokal(tmp_path):
    QApplication.instance() or QApplication([])
    peng = Pengaturan(tmp_path / "peng.json")
    peng.data["folder_data"] = str(tmp_path / "data")
    ctx = Konteks(peng)
    win = Jendela(ctx)
    win.show()
    QApplication.processEvents()

    win.ke("tentang")
    ht = win.halaman["tentang"]
    QApplication.processEvents()
    assert ht.b_cek_versi.isVisibleTo(ht)
    assert ht.b_patch_lokal.isVisibleTo(ht)
    assert not ht.panel_patch_aksi.isVisibleTo(ht)

    # Simulasikan rilis GitHub yang membawa aset patch
    ht._hasil_cek_versi(
        pembaruan.HasilCekVersi(
            status="ada_baru",
            versi_baru="v1.0.1",
            url="https://github.com/andhicyber/asisten-koreksi-ljk/releases/tag/v1.0.1",
            url_patch="https://github.com/andhicyber/asisten-koreksi-ljk/releases/download/v1.0.1/AsistenKoreksiLJK-1.0.1-Patch-Windows.zip",
            nama_patch="AsistenKoreksiLJK-1.0.1-Patch-Windows.zip",
            ukuran_patch=3950000,
        )
    )
    QApplication.processEvents()
    assert ht.pesan_patch.isVisibleTo(ht)
    assert "v1.0.1" in ht.pesan_patch.text()
    assert ht.panel_patch_aksi.isVisibleTo(ht)
    assert "v1.0.1" in ht.b_pasang_patch.text()

    # Uji berkas patch lokal yang rusak -> tampil pesan galat rapi
    rusak = tmp_path / "rusak.zip"
    rusak.write_bytes(b"bukan zip")
    assert ht.pasang_patch_lokal(rusak) is False
    assert "tidak valid" in ht.pesan_patch.text().lower()

    win.close()
    ctx.tutup_semua()


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Khusus Windows")
def test_cari_powershell_dan_cmd_tanpa_path(monkeypatch):
    # Simulasikan komputer Windows yang PATH-nya kosong / tidak berisi WindowsPowerShell\v1.0
    monkeypatch.setenv("PATH", "")
    ps_exe = pembaruan.cari_powershell()
    cmd_exe = pembaruan.cari_cmd()
    assert ps_exe and Path(ps_exe).is_file()
    assert cmd_exe and Path(cmd_exe).is_file()


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Khusus Windows")
def test_skrip_terapkan_patch_path_kurung_siku_dan_cmd_cadangan(tmp_path):
    # Uji folder target mengandung spasi, tanda kurung, dan kurung siku [2026]
    for nama_mode in ("ps1", "cmd"):
        app_dir = tmp_path / f"[2026] App ({nama_mode})"
        (app_dir / "_internal" / "asisten_ljk" / "aset").mkdir(parents=True)
        (app_dir / "AsistenKoreksiLJK.exe").write_bytes(b"MZ_LAMA")
        (app_dir / "portable.txt").write_text("aman", encoding="utf-8")

        z_patch = tmp_path / f"patch_{nama_mode}.zip"
        exe_baru = f"MZ_BARU_{nama_mode}".encode("ascii")
        with zipfile.ZipFile(z_patch, "w") as zf:
            zf.writestr("AsistenKoreksiLJK.exe", exe_baru)
            zf.writestr("_internal/asisten_ljk/aset/info.txt", f"isi-{nama_mode}")

        patch = pembaruan.siapkan_patch_zip(z_patch, folder_kerja=tmp_path / f"staging [{nama_mode}]")
        if nama_mode == "ps1":
            skrip = pembaruan.buat_skrip_terapkan_patch(patch, app_dir, pid_induk=99999999, buka_ulang=False)
            ps_exe = pembaruan.cari_powershell()
            assert ps_exe
            proc = subprocess.run(
                [ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(skrip)],
                capture_output=True, text=True, timeout=30,
            )
        else:
            skrip = pembaruan.buat_skrip_terapkan_patch_cmd(patch, app_dir, pid_induk=99999999, buka_ulang=False)
            cmd_exe = pembaruan.cari_cmd()
            assert cmd_exe
            proc = subprocess.run(
                [cmd_exe, "/d", "/c", str(skrip)],
                capture_output=True, text=True, timeout=30,
            )

        assert proc.returncode == 0, proc.stderr or proc.stdout
        assert (app_dir / "AsistenKoreksiLJK.exe").read_bytes() == exe_baru
        assert (app_dir / "_internal" / "asisten_ljk" / "aset" / "info.txt").read_text(encoding="utf-8") == f"isi-{nama_mode}"
        assert (app_dir / "portable.txt").read_text(encoding="utf-8") == "aman"
        assert not (app_dir / "AsistenKoreksiLJK.exe.bak").exists()


@pytest.mark.skipif(not sys.platform.startswith("win"), reason="Khusus Windows")
def test_jalankan_pasang_patch_fallback_cmd_bila_powershell_gagal(tmp_path, monkeypatch):
    app_dir = tmp_path / "AppPortabel"
    app_dir.mkdir()
    (app_dir / "AsistenKoreksiLJK.exe").write_bytes(b"MZ_LAMA")

    z_patch = tmp_path / "patch.zip"
    with zipfile.ZipFile(z_patch, "w") as zf:
        zf.writestr("AsistenKoreksiLJK.exe", b"MZ_BARU")
    patch = pembaruan.siapkan_patch_zip(z_patch, folder_kerja=tmp_path / "staging_fb")

    # Simulasikan PowerShell gagal diluncurkan (mis. [WinError 2] atau diblokir kebijakan)
    dipanggil: list[list[str]] = []

    def _fake_popen(argv, **kwargs):
        dipanggil.append(list(argv))
        if "powershell" in argv[0].lower() or "pwsh" in argv[0].lower():
            raise FileNotFoundError(2, "The system cannot find the file specified")
        return object()

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    pembaruan.jalankan_pasang_patch(patch, folder_target=app_dir)

    assert len(dipanggil) == 2
    assert "powershell" in dipanggil[0][0].lower() or "pwsh" in dipanggil[0][0].lower()
    assert dipanggil[1][0].lower().endswith("cmd.exe")
    assert dipanggil[1][-1].endswith("terapkan_patch.cmd")
