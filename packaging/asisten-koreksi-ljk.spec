# -*- mode: python ; coding: utf-8 -*-
# Spesifikasi PyInstaller untuk Asisten Koreksi LJK (Windows dan Linux).
# Jalankan dari folder utama repositori: pyinstaller packaging/asisten-koreksi-ljk.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

AKAR = Path(SPECPATH).parent
WINDOWS = sys.platform.startswith("win")

datas = [
    (str(AKAR / "src" / "asisten_ljk" / "aset"), "asisten_ljk/aset"),
    (str(AKAR / "LICENSE"), "."),
    (str(AKAR / "AUTHORS"), "."),
    (str(AKAR / "README.md"), "."),
]

# Modul Qt yang tidak dipakai dibuang agar installer kecil.
buang = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.Qt3DCore", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia",
    "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtBluetooth", "PySide6.QtPositioning",
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtPdf", "PySide6.QtNetwork",
    "tkinter", "matplotlib", "scipy", "pandas", "IPython", "pytest",
]

a = Analysis(
    [str(AKAR / "packaging" / "jalankan.py")],
    pathex=[str(AKAR / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=["asisten_ljk.ui.app", "asisten_ljk.ui.hal_soal", "asisten_ljk.pembaruan", "asisten_ljk.soal"]
    + collect_submodules("reportlab.graphics.barcode"),
    excludes=buang,
    noarchive=False,
)
# Perampingan aman (~77 MB): buang DLL/aset yang tidak pernah dipakai aplikasi LJK.
_BUANG_BIN = (
    "opencv_videoio_ffmpeg",  # 39 MB: codec video OpenCV (aplikasi hanya gambar & PDF)
    "opengl32sw.dll",         # 20 MB: software OpenGL 3D
    "pil\\_avif",             # 7.5 MB: codec AVIF (aplikasi pakai JPG/PNG/TIFF/WEBP)
    "pil/_avif",
    "qt6network.dll",         # 1.7 MB: aplikasi pakai urllib Python, bukan QtNetwork
    "qtnetwork.pyd",
    "qdirect2d.dll",          # 1.0 MB: Windows memakai qwindows.dll
    "plugins\\tls\\",
    "plugins/tls/",
    "plugins\\networkinformation\\",
    "plugins/networkinformation/",
)
a.binaries = [b for b in a.binaries if not any(k in b[0].lower() for k in _BUANG_BIN)]
# Sisakan terjemahan Qt hanya bahasa Inggris & Indonesia (buang puluhan bahasa lain ~6.5 MB).
a.datas = [
    d for d in a.datas
    if ("pyside6\\translations\\" not in d[0].lower() and "pyside6/translations/" not in d[0].lower())
    or d[0].lower().endswith(("_en.qm", "_id.qm"))
]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AsistenKoreksiLJK" if WINDOWS else "asisten-koreksi-ljk",
    console=False,
    icon=str(AKAR / "packaging" / "windows" / "ikon.ico") if WINDOWS else None,
    version=str(AKAR / "packaging" / "windows" / "versi.txt") if WINDOWS else None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="AsistenKoreksiLJK")
