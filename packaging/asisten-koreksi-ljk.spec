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
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtPdf",
    "tkinter", "matplotlib", "scipy", "pandas", "IPython", "pytest",
]

a = Analysis(
    [str(AKAR / "packaging" / "jalankan.py")],
    pathex=[str(AKAR / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=["asisten_ljk.ui.app"] + collect_submodules("reportlab.graphics.barcode"),
    excludes=buang,
    noarchive=False,
)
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
