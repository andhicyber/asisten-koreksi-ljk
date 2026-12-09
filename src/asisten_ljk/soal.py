"""Analisis dokumen soal (.pdf, .docx, .txt, gambar) menjadi susunan LJK & usulan kunci jawaban.

Jika penyedia AI aktif, AI membaca isi soal (teks, gambar halaman, atau gabungan keduanya) dan menghasilkan:
- Nama mapel terdeteksi
- Susunan soal (PG maks 50, A–C / A–D, Isian maks 20, Uraian maks 10)
- Usulan kunci PG, isian, dan pedoman uraian

Jika Tanpa AI, parser lokal (offline) membaca struktur soal berbasis teks (.docx, .pdf teks, .txt)
termasuk penomoran otomatis Word (word/numbering.xml) dan mengekstrak kunci apabila tercantum di dokumen.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from .ai import GalatAI, KlienAI
from .data import NAMA_DB, Ujian, cari_mapel_serupa
from .konfigurasi import aman
from .lembar import BATAS, bagian_baku, format_rentang_nomor, nomor_soal, normalisasi_bagian, normalisasi_susunan, sesuaikan_bagian
from .nilai import bobot_otomatis

EKSTENSI_GAMBAR = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
EKSTENSI_SOAL = {".pdf", ".docx", ".txt"} | EKSTENSI_GAMBAR
MAKS_HALAMAN_GAMBAR = 20
MAKS_KARAKTER_TEKS = 60000

PROMPT_ANALISIS_SOAL = (
    "Kamu adalah asisten guru SD di Indonesia. Analisis naskah soal ujian yang diberikan dengan SANGAT TELITI.\n"
    "Aturan menghitung jumlah soal:\n"
    "- Hitung HANYA butir soal yang harus dijawab siswa pada tiap bagian: Pilihan Ganda (maks 50), "
    "Isian Singkat (maks 20), dan Uraian (maks 10).\n"
    "- JANGAN menghitung teks bacaan/stimulus, judul bagian (I. Pilihan Ganda, II. Isian, III. Uraian), "
    "petunjuk pengerjaan, contoh soal, atau daftar pernyataan bernomor di dalam sebuah soal "
    "(misalnya 1) ... 2) ... 3) ... atau (1) (2) (3) yang menjadi bagian dari satu soal).\n"
    "- Perhatikan bahwa penomoran soal bisa berlanjut (mis. PG 1-20, Isian 21-30, Uraian 31-35), "
    "dimulai ulang dari 1 pada setiap bagian, atau kadang salah cetak nomor (mis. Uraian tertulis 23-27 "
    "padahal Isian berakhir di 30). Urutan bagian juga bisa bebas (mis. Bagian I Isian sebelum Bagian II PG) "
    "dan jenis soal yang sama bisa muncul di lebih dari satu bagian (mis. Bagian I Isian 1-5 + Bagian III Isian 26-35 = 15 isian). "
    "Abaikan watermark pemindai (seperti 'Dipindai dengan CamScanner') dan nomor baris tabel di dalam soal. "
    "Hitung jumlah butir soal sebenarnya pada masing-masing jenis soal.\n"
    "- Periksa SETIAP halaman mulai dari baris pertama sampai terakhir, termasuk bagian soal pendek tepat di bawah "
    "teks bacaan/cerita pada halaman pertama (mis. Bagian I Isian 1-5 sebelum Bagian II Pilihan Ganda).\n"
    "- Catat urutan kemunculan bagian PERSIS seperti di naskah soal pada field \"bagian\" "
    "(daftar objek {\"jenis\": \"pg\"|\"isian\"|\"uraian\", \"jumlah\": N}). Contoh bila Bagian I Isian 1-5, "
    "Bagian II PG 6-25, Bagian III Isian 26-35, Bagian IV Uraian 36-40, tulis: "
    "[{\"jenis\": \"isian\", \"jumlah\": 5}, {\"jenis\": \"pg\", \"jumlah\": 20}, "
    "{\"jenis\": \"isian\", \"jumlah\": 10}, {\"jenis\": \"uraian\", \"jumlah\": 5}].\n"
    "- Tentukan apakah Pilihan Ganda memakai pilihan A-C (\"ABC\") atau A-D (\"ABCD\").\n"
    "- Deteksi nama mata pelajaran secara singkat (contoh: Matematika, IPAS, Pancasila, B. Indonesia, B. Sunda, PJOK, Seni Budaya).\n"
    "- Buat usulan kunci jawaban akurat untuk SETIAP nomor soal, urut dari soal pertama sampai terakhir per bagian:\n"
    "  * pg: daftar objek {\"no\": 1, \"kunci\": \"B\"} sebanyak tepat jumlah_pg (bila 2 jawaban benar, gabung mis. \"AC\").\n"
    "  * isian: daftar objek {\"no\": 1, \"kunci\": \"fotosintesis\"} sebanyak tepat jumlah_isian (alternatif pisah \" / \").\n"
    "  * uraian: daftar objek {\"no\": 1, \"kunci\": \"Skor 2 bila ...; Skor 1 bila ...\"} sebanyak tepat jumlah_uraian. "
    "Skala nilai uraian HANYA 0, 1, atau 2 (MAKSIMAL Skor 2; JANGAN menulis Skor 3 atau lebih).\n"
    "- Jika di naskah soal sudah tercantum kunci jawaban resmi, utamakan kunci tersebut.\n"
    "Pastikan len(pg) == jumlah_pg, len(isian) == jumlah_isian, dan len(uraian) == jumlah_uraian.\n"
    "Jawab HANYA dengan JSON valid tanpa teks lain:\n"
    "{\n"
    "  \"mapel\": \"...\",\n"
    "  \"opsi\": \"ABCD\",\n"
    "  \"jumlah_pg\": 2,\n"
    "  \"jumlah_isian\": 1,\n"
    "  \"jumlah_uraian\": 1,\n"
    "  \"bagian\": [{\"jenis\": \"pg\", \"jumlah\": 2}, {\"jenis\": \"isian\", \"jumlah\": 1}, {\"jenis\": \"uraian\", \"jumlah\": 1}],\n"
    "  \"pg\": [{\"no\": 1, \"kunci\": \"A\"}, {\"no\": 2, \"kunci\": \"B\"}],\n"
    "  \"isian\": [{\"no\": 1, \"kunci\": \"jawaban 1\"}],\n"
    "  \"uraian\": [{\"no\": 1, \"kunci\": \"pedoman 1\"}]\n"
    "}"
)


@dataclass
class DokumenSoal:
    teks: str = ""
    gambar_list: list[np.ndarray] = field(default_factory=list)
    info_baca: str = ""
    peringatan: list[str] = field(default_factory=list)


@dataclass
class HasilSoal:
    mapel: str = ""
    susunan: dict = field(default_factory=lambda: {"pg": 0, "isian": 0, "uraian": 0, "opsi": "ABCD"})
    kunci: dict = field(default_factory=lambda: {"pg": {}, "isian": {}, "uraian": {}})
    sumber: str = "offline"      # "ai" | "offline"
    catatan: list[str] = field(default_factory=list)
    info_baca: str = ""


# ---------------------------------------------------------------------------
# Ekstraksi isi dokumen (Word .docx dengan penomoran otomatis, PDF per halaman, gambar)
# ---------------------------------------------------------------------------
_NS_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_NS_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"


def _romawi(n: int) -> str:
    if n <= 0:
        return str(n)
    pasangan = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    hasil = []
    for nilai, huruf in pasangan:
        while n >= nilai:
            hasil.append(huruf)
            n -= nilai
    return "".join(hasil)


def _format_nomor_word(n: int, fmt: str) -> str:
    if fmt == "decimal":
        return str(n)
    if fmt == "lowerLetter":
        return chr(ord("a") + ((n - 1) % 26))
    if fmt == "upperLetter":
        return chr(ord("A") + ((n - 1) % 26))
    if fmt == "upperRoman":
        return _romawi(n)
    if fmt == "lowerRoman":
        return _romawi(n).lower()
    if fmt == "bullet":
        return "-"
    return str(n)


def _baca_numbering_docx(zf: zipfile.ZipFile) -> tuple[dict, dict, dict]:
    """Kembalikan (abstract_levels, num_to_abstract, style_numpr) dari numbering.xml & styles.xml."""
    abstract_levels: dict[str, dict[int, tuple[str, int, str]]] = {}
    num_to_abstract: dict[str, tuple[str, dict[int, int]]] = {}
    style_numpr: dict[str, tuple[str, int]] = {}

    if "word/numbering.xml" in zf.namelist():
        try:
            nroot = ET.fromstring(zf.read("word/numbering.xml"))
            for an in nroot.findall(f"{_NS_W}abstractNum"):
                aid = an.attrib.get(f"{_NS_W}abstractNumId")
                if not aid:
                    continue
                lvls: dict[int, tuple[str, int, str]] = {}
                for lvl in an.findall(f"{_NS_W}lvl"):
                    try:
                        ilvl = int(lvl.attrib.get(f"{_NS_W}ilvl", "0"))
                    except ValueError:
                        ilvl = 0
                    nf = lvl.find(f"{_NS_W}numFmt")
                    st = lvl.find(f"{_NS_W}start")
                    lt = lvl.find(f"{_NS_W}lvlText")
                    fmt = nf.attrib.get(f"{_NS_W}val", "decimal") if nf is not None else "decimal"
                    try:
                        start = int(st.attrib.get(f"{_NS_W}val", "1")) if st is not None else 1
                    except ValueError:
                        start = 1
                    ltext = lt.attrib.get(f"{_NS_W}val", f"%{ilvl + 1}.") if lt is not None else f"%{ilvl + 1}."
                    lvls[ilvl] = (fmt, start, ltext)
                abstract_levels[aid] = lvls
            for num in nroot.findall(f"{_NS_W}num"):
                nid = num.attrib.get(f"{_NS_W}numId")
                an_ref = num.find(f"{_NS_W}abstractNumId")
                if not nid or an_ref is None:
                    continue
                aid = an_ref.attrib.get(f"{_NS_W}val")
                overrides: dict[int, int] = {}
                for ov in num.findall(f"{_NS_W}lvlOverride"):
                    try:
                        ilvl = int(ov.attrib.get(f"{_NS_W}ilvl", "0"))
                    except ValueError:
                        continue
                    so = ov.find(f"{_NS_W}startOverride")
                    if so is not None:
                        try:
                            overrides[ilvl] = int(so.attrib.get(f"{_NS_W}val", "1"))
                        except ValueError:
                            pass
                if aid:
                    num_to_abstract[nid] = (aid, overrides)
        except ET.ParseError:
            pass

    if "word/styles.xml" in zf.namelist():
        try:
            sroot = ET.fromstring(zf.read("word/styles.xml"))
            for st in sroot.findall(f"{_NS_W}style"):
                sid = st.attrib.get(f"{_NS_W}styleId")
                if not sid:
                    continue
                ppr = st.find(f"{_NS_W}pPr")
                if ppr is None:
                    continue
                npr = ppr.find(f"{_NS_W}numPr")
                if npr is None:
                    continue
                nid_el = npr.find(f"{_NS_W}numId")
                ilvl_el = npr.find(f"{_NS_W}ilvl")
                if nid_el is not None:
                    nid = nid_el.attrib.get(f"{_NS_W}val", "0")
                    try:
                        ilvl = int(ilvl_el.attrib.get(f"{_NS_W}val", "0")) if ilvl_el is not None else 0
                    except ValueError:
                        ilvl = 0
                    if nid and nid != "0":
                        style_numpr[sid] = (nid, ilvl)
        except ET.ParseError:
            pass

    return abstract_levels, num_to_abstract, style_numpr


def _iter_paragraf_tanpa_fallback(elem: ET.Element):
    """Telusuri seluruh <w:p> sambil melewati <mc:Fallback> agar kotak teks tidak terbaca ganda."""
    if elem.tag == f"{_NS_MC}Fallback":
        return
    if elem.tag == f"{_NS_W}p":
        yield elem
        return
    for anak in elem:
        yield from _iter_paragraf_tanpa_fallback(anak)


def _kumpul_teks_elemen(elem: ET.Element, hasil: list[str]):
    if elem.tag == f"{_NS_MC}Fallback":
        return
    if elem.tag == f"{_NS_W}t" and elem.text:
        hasil.append(elem.text)
    elif elem.tag == f"{_NS_W}tab":
        hasil.append("\t")
    elif elem.tag == f"{_NS_W}br":
        hasil.append("\n")
    else:
        for anak in elem:
            _kumpul_teks_elemen(anak, hasil)


def ekstrak_teks_docx(path: Path) -> str:
    """Baca teks dari file .docx termasuk penomoran otomatis Word, tanpa duplikasi mc:Fallback."""
    try:
        with zipfile.ZipFile(path) as zf:
            xml_bytes = zf.read("word/document.xml")
            abstract_levels, num_to_abstract, style_numpr = _baca_numbering_docx(zf)
    except (OSError, KeyError, zipfile.BadZipFile) as e:
        raise ValueError(f"Berkas Word (.docx) tidak dapat dibuka: {path.name}") from e

    root = ET.fromstring(xml_bytes)
    counters: dict[tuple[str, int], int] = {}
    override_terpakai: set[tuple[str, int]] = set()
    baris: list[str] = []

    for p in _iter_paragraf_tanpa_fallback(root):
        potongan: list[str] = []
        _kumpul_teks_elemen(p, potongan)
        teks = "".join(potongan).strip()
        if not teks:
            continue

        # Rekonstruksi penomoran otomatis Word (jika ada <w:numPr> langsung atau dari gaya paragraf).
        awalan = ""
        ppr = p.find(f"{_NS_W}pPr")
        nid: str | None = None
        ilvl = 0
        if ppr is not None:
            npr = ppr.find(f"{_NS_W}numPr")
            if npr is not None:
                nid_el = npr.find(f"{_NS_W}numId")
                ilvl_el = npr.find(f"{_NS_W}ilvl")
                nid = nid_el.attrib.get(f"{_NS_W}val") if nid_el is not None else None
                if ilvl_el is not None:
                    try:
                        ilvl = int(ilvl_el.attrib.get(f"{_NS_W}val", "0"))
                    except ValueError:
                        ilvl = 0
            if nid is None:
                pst = ppr.find(f"{_NS_W}pStyle")
                if pst is not None:
                    sid = pst.attrib.get(f"{_NS_W}val", "")
                    if sid in style_numpr:
                        nid, ilvl = style_numpr[sid]

        if nid and nid != "0" and nid in num_to_abstract:
            aid, overrides = num_to_abstract[nid]
            lvls = abstract_levels.get(aid, {})
            fmt, start, ltext = lvls.get(ilvl, ("decimal", 1, f"%{ilvl + 1}."))
            kunci_c = (nid, ilvl)
            if kunci_c not in counters:
                if ilvl in overrides and kunci_c not in override_terpakai:
                    counters[kunci_c] = overrides[ilvl]
                    override_terpakai.add(kunci_c)
                else:
                    counters[kunci_c] = start
            else:
                counters[kunci_c] += 1
            # Reset sub-level yang lebih dalam bila level induk naik
            for k_lain in list(counters.keys()):
                if k_lain[0] == nid and k_lain[1] > ilvl:
                    del counters[k_lain]

            if fmt != "none":
                penanda = ltext
                for lv_i in range(ilvl + 1):
                    placeholder = f"%{lv_i + 1}"
                    if placeholder in penanda:
                        f_i, s_i, _ = lvls.get(lv_i, ("decimal", 1, ""))
                        val_i = counters.get((nid, lv_i), s_i)
                        penanda = penanda.replace(placeholder, _format_nomor_word(val_i, f_i))
                penanda = penanda.strip()
                if penanda and not teks.startswith(penanda):
                    awalan = penanda + " "

        baris.append(f"{awalan}{teks}")
    return "\n".join(baris)


def ekstrak_teks_pdf(path: Path) -> str:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(path))
    bagian: list[str] = []
    try:
        for i in range(len(pdf)):
            tp = pdf[i].get_textpage()
            try:
                t = tp.get_text_range().strip()
                if t:
                    bagian.append(t)
            finally:
                tp.close()
    finally:
        pdf.close()
    return "\n\n".join(bagian)


def _perkecil(img: np.ndarray, maks_lebar: int = 1280) -> np.ndarray:
    h, w = img.shape[:2]
    if w > maks_lebar:
        f = maks_lebar / float(w)
        img = cv2.resize(img, (int(w * f), int(h * f)), interpolation=cv2.INTER_AREA)
    return img


def muat_dokumen_soal_rinci(paths: list[Path]) -> DokumenSoal:
    """Muat berkas soal (.docx, .txt, .pdf per halaman teks/gambar, gambar) beserta ringkasan baca."""
    teks_list: list[str] = []
    gambar_list: list[np.ndarray] = []
    peringatan: list[str] = []
    jml_hal_teks = 0
    jml_hal_gambar = 0
    hal_terlewat = 0

    for p in paths:
        p = Path(p)
        ext = p.suffix.lower()
        if ext == ".docx":
            t = ekstrak_teks_docx(p)
            if t.strip():
                teks_list.append(t)
                jml_hal_teks += 1
        elif ext == ".txt":
            t = p.read_bytes().decode("utf-8-sig", errors="replace")
            if t.strip():
                teks_list.append(t)
                jml_hal_teks += 1
        elif ext == ".pdf":
            import pypdfium2 as pdfium

            pdf = pdfium.PdfDocument(str(p))
            try:
                for i in range(len(pdf)):
                    page = pdf[i]
                    tp = page.get_textpage()
                    try:
                        t_hal = tp.get_text_range().strip()
                    finally:
                        tp.close()
                    if len(re.sub(r"\s+", "", t_hal)) >= 80:
                        teks_list.append(f"--- Halaman {i + 1} ---\n{t_hal}")
                        jml_hal_teks += 1
                    else:
                        if len(gambar_list) < MAKS_HALAMAN_GAMBAR:
                            g = page.render(scale=150 / 72, grayscale=True).to_numpy()
                            if g.ndim == 3:
                                g = cv2.cvtColor(g, cv2.COLOR_BGR2GRAY)
                            gambar_list.append(_perkecil(np.ascontiguousarray(g)))
                            jml_hal_gambar += 1
                        else:
                            hal_terlewat += 1
            finally:
                pdf.close()
        elif ext in EKSTENSI_GAMBAR:
            if len(gambar_list) < MAKS_HALAMAN_GAMBAR:
                data = np.fromfile(str(p), dtype=np.uint8)
                g = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
                if g is None:
                    raise ValueError(f"Gambar soal tidak bisa dibuka: {p.name}")
                gambar_list.append(_perkecil(g))
                jml_hal_gambar += 1
            else:
                hal_terlewat += 1
        else:
            raise ValueError(f"Format berkas belum didukung: {p.name}")

    teks = "\n\n".join(t for t in teks_list if t.strip())
    if len(teks) > MAKS_KARAKTER_TEKS:
        peringatan.append(
            f"Naskah sangat panjang ({len(teks):,} karakter); hanya {MAKS_KARAKTER_TEKS:,} karakter pertama "
            "yang dikirim ke AI. Periksa jumlah soal sebelum menyimpan."
        )
    if hal_terlewat > 0:
        peringatan.append(
            f"{hal_terlewat} halaman gambar melewati batas maksimum {MAKS_HALAMAN_GAMBAR} halaman dan tidak ikut terbaca."
        )

    bagian_info: list[str] = []
    if teks:
        bagian_info.append(f"{len(teks):,} karakter teks" + (f" ({jml_hal_teks} bagian/halaman)" if jml_hal_teks else ""))
    if jml_hal_gambar:
        bagian_info.append(f"{jml_hal_gambar} halaman gambar")
    info_baca = "Dibaca: " + " + ".join(bagian_info) if bagian_info else ""
    return DokumenSoal(teks=teks, gambar_list=gambar_list, info_baca=info_baca, peringatan=peringatan)


def muat_dokumen_soal(paths: list[Path]) -> tuple[str, list[np.ndarray]]:
    """Kembalikan (teks_gabungan, daftar_gambar) dari berkas soal yang dipilih guru."""
    dok = muat_dokumen_soal_rinci(paths)
    return dok.teks, dok.gambar_list


_PS_WIN_OCR = r"""
param([string]$Manifest)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await-WinRT($op, $resultType) {
    $task = $asTaskGeneric.MakeGenericMethod($resultType).Invoke($null, @($op))
    $task.Wait() | Out-Null
    return $task.Result
}

$ocr = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $ocr) {
    $langs = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
    if ($langs.Count -gt 0) {
        $ocr = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langs[0])
    }
}
if ($null -eq $ocr) { exit 2 }

$paths = Get-Content -LiteralPath $Manifest -Encoding UTF8
$idx = 0
foreach ($path in $paths) {
    if ([string]::IsNullOrWhiteSpace($path)) { continue }
    $idx++
    Write-Output "--- Halaman $idx ---"
    $fs = [System.IO.File]::OpenRead($path)
    try {
        $ras = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($fs)
        try {
            $decoder = Await-WinRT ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($ras)) ([Windows.Graphics.Imaging.BitmapDecoder])
            $bitmap = Await-WinRT ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
            $res = Await-WinRT ($ocr.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
            $items = @()
            foreach ($line in $res.Lines) {
                $minY = 999999.0; $minX = 999999.0
                foreach ($w in $line.Words) {
                    if ($w.BoundingRect.Y -lt $minY) { $minY = $w.BoundingRect.Y }
                    if ($w.BoundingRect.X -lt $minX) { $minX = $w.BoundingRect.X }
                }
                $items += [PSCustomObject]@{ Y = $minY; X = $minX; Text = $line.Text }
            }
            $sorted = $items | Sort-Object @{Expression={$_.Y}}, @{Expression={$_.X}}
            $curY = -999.0; $buf = @()
            foreach ($it in $sorted) {
                if ($buf.Count -gt 0 -and [Math]::Abs($it.Y - $curY) -le 12) {
                    $buf += $it
                } else {
                    if ($buf.Count -gt 0) {
                        Write-Output ((($buf | Sort-Object X) | ForEach-Object { $_.Text }) -join " ")
                    }
                    $buf = @($it)
                    $curY = $it.Y
                }
            }
            if ($buf.Count -gt 0) {
                Write-Output ((($buf | Sort-Object X) | ForEach-Object { $_.Text }) -join " ")
            }
        } finally { $ras.Dispose() }
    } finally { $fs.Dispose() }
}
"""


def ocr_gambar_offline(gambar_list: list[np.ndarray]) -> str:
    """Ekstrak teks dari halaman scan/gambar secara offline (Windows OCR bawaan / Tesseract di Linux)."""
    if not gambar_list:
        return ""
    if sys.platform == "win32":
        try:
            with tempfile.TemporaryDirectory() as td:
                td_p = Path(td)
                ps_file = td_p / "ocr.ps1"
                ps_file.write_text(_PS_WIN_OCR, encoding="utf-8")
                img_paths: list[str] = []
                for i, g in enumerate(gambar_list):
                    p = td_p / f"hal_{i + 1}.png"
                    ok, buf = cv2.imencode(".png", g)
                    if ok:
                        p.write_bytes(buf.tobytes())
                        img_paths.append(str(p))
                if not img_paths:
                    return ""
                manifest = td_p / "daftar.txt"
                manifest.write_text("\n".join(img_paths), encoding="utf-8")
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                from .pembaruan import cari_powershell
                ps_exe = cari_powershell() or "powershell.exe"
                proc = subprocess.run(
                    [ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_file), str(manifest)],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=max(60, 15 * len(img_paths)), creationflags=flags,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    return proc.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
        return ""

    tess = shutil.which("tesseract")
    if tess:
        bagian: list[str] = []
        try:
            with tempfile.TemporaryDirectory() as td:
                td_p = Path(td)
                for i, g in enumerate(gambar_list):
                    p = td_p / f"hal_{i + 1}.png"
                    ok, buf = cv2.imencode(".png", g)
                    if not ok:
                        continue
                    p.write_bytes(buf.tobytes())
                    proc = subprocess.run(
                        [tess, str(p), "stdout", "--psm", "6"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                    )
                    if proc.returncode == 0 and proc.stdout.strip():
                        bagian.append(f"--- Halaman {i + 1} ---\n{proc.stdout.strip()}")
        except (OSError, subprocess.SubprocessError):
            pass
        return "\n\n".join(bagian)
    return ""


# ---------------------------------------------------------------------------
# Normalisasi susunan & kunci
# ---------------------------------------------------------------------------
def _bangun_hasil(mapel: str, opsi: str, pg_list: list[str], isian_list: list[str], uraian_list: list[str],
                  sumber: str, catatan: list[str], info_baca: str = "",
                  bagian: list[dict] | None = None) -> HasilSoal:
    opsi = "ABC" if str(opsi).upper().strip() == "ABC" else "ABCD"
    pg_list = pg_list[:BATAS["pg"]]
    isian_list = isian_list[:BATAS["isian"]]
    uraian_list = uraian_list[:BATAS["uraian"]]

    if len(pg_list) + len(isian_list) + len(uraian_list) == 0:
        raise ValueError("Tidak ada soal yang terdeteksi dari berkas tersebut.")

    susunan = normalisasi_susunan({
        "pg": len(pg_list), "isian": len(isian_list), "uraian": len(uraian_list),
        "opsi": opsi, "bagian": bagian,
    })
    no = nomor_soal(susunan)
    huruf_sah = set(opsi)

    k_pg = {}
    for n, val in zip(no["pg"], pg_list):
        bersih = "".join(sorted({c for c in str(val or "").upper() if c in huruf_sah}))
        k_pg[str(n)] = bersih
    k_is = {str(n): str(val or "").strip() for n, val in zip(no["isian"], isian_list)}
    k_ur = {str(n): str(val or "").strip() for n, val in zip(no["uraian"], uraian_list)}

    bobot = bobot_otomatis(susunan)
    kunci = {"pg": k_pg, "isian": k_is, "uraian": k_ur, "bobot": bobot, "bobot_manual": False}
    return HasilSoal(mapel=mapel.strip(), susunan=susunan, kunci=kunci, sumber=sumber, catatan=catatan,
                     info_baca=info_baca)


def sesuaikan_hasil_soal(hasil: HasilSoal, pg: int, isian: int, uraian: int, opsi: str,
                         bagian: list[dict] | None = None) -> HasilSoal:
    """Sesuaikan jumlah/urutan bagian PG/Isian/Uraian atau opsi A-C/A-D sambil mempertahankan kunci."""
    opsi = "ABC" if str(opsi).upper().strip() == "ABC" else "ABCD"
    if bagian is not None:
        sisa = dict(BATAS)
        bag_baru: list[dict] = []
        tot = {"pg": 0, "isian": 0, "uraian": 0}
        for b in bagian:
            if not isinstance(b, dict):
                continue
            j = str(b.get("jenis", "")).strip().lower()
            if j not in tot:
                continue
            jml = max(0, min(sisa[j], int(b.get("jumlah", 0) or 0)))
            if jml <= 0:
                continue
            sisa[j] -= jml
            tot[j] += jml
            bag_baru.append({"jenis": j, "jumlah": jml})
        pg, isian, uraian = tot["pg"], tot["isian"], tot["uraian"]
    else:
        pg = max(0, min(BATAS["pg"], int(pg)))
        isian = max(0, min(BATAS["isian"], int(isian)))
        uraian = max(0, min(BATAS["uraian"], int(uraian)))
        bag_baru = sesuaikan_bagian(hasil.susunan.get("bagian"), pg, isian, uraian)

    lama_pg = [v for _, v in sorted(hasil.kunci.get("pg", {}).items(), key=lambda x: int(x[0]))]
    lama_is = [v for _, v in sorted(hasil.kunci.get("isian", {}).items(), key=lambda x: int(x[0]))]
    lama_ur = [v for _, v in sorted(hasil.kunci.get("uraian", {}).items(), key=lambda x: int(x[0]))]

    pg_list = (lama_pg + [""] * pg)[:pg]
    is_list = (lama_is + [""] * isian)[:isian]
    ur_list = (lama_ur + [""] * uraian)[:uraian]
    return _bangun_hasil(hasil.mapel, opsi, pg_list, is_list, ur_list,
                         sumber=hasil.sumber, catatan=list(hasil.catatan),
                         info_baca=hasil.info_baca, bagian=bag_baru)


def _int_aman(val) -> int | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return max(0, int(val))
    m = re.search(r"\d+", str(val))
    return int(m.group(0)) if m else None


def _list_dari_field(val, target_jumlah: int | None = None) -> tuple[list[str], bool]:
    """Ubah list objek [{'no':1,'kunci':'A'}], list string, atau dict menjadi list berurutan.

    Kembalikan (daftar_kunci, ada_selisih_jumlah).
    """
    items: list[str] = []
    selisih = False
    if isinstance(val, list):
        if val and all(isinstance(x, dict) for x in val):
            terpetakan: dict[int, str] = {}
            urutan_tanpa_no: list[str] = []
            for x in val:
                k_val = str(x.get("kunci", x.get("jawaban", x.get("pedoman", ""))) or "").strip()
                no_i = _int_aman(x.get("no", x.get("nomor")))
                if no_i is not None and no_i > 0:
                    terpetakan[no_i] = k_val
                else:
                    urutan_tanpa_no.append(k_val)
            if terpetakan:
                kunci_urut = sorted(terpetakan.keys())
                # Bila nomor terlihat mulai dari 1 (atau 1..N) dan ada target_jumlah, jaga posisi nomor.
                if target_jumlah and kunci_urut[0] == 1 and kunci_urut[-1] <= target_jumlah:
                    if len(terpetakan) != target_jumlah:
                        selisih = True
                    items = [terpetakan.get(i, "") for i in range(1, target_jumlah + 1)]
                else:
                    items = [terpetakan[k] for k in kunci_urut] + urutan_tanpa_no
            else:
                items = urutan_tanpa_no
        else:
            items = [str(x or "").strip() for x in val]
    elif isinstance(val, dict):
        def _kunci_urut(item):
            m = re.search(r"\d+", str(item[0]))
            return (int(m.group(0)) if m else 9999, str(item[0]))
        items = [str(v or "").strip() for _, v in sorted(val.items(), key=_kunci_urut)]

    if target_jumlah is not None and target_jumlah >= 0 and len(items) != target_jumlah:
        selisih = True
        if len(items) < target_jumlah:
            items = items + [""] * (target_jumlah - len(items))
        else:
            items = items[:target_jumlah]
    return items, selisih


# ---------------------------------------------------------------------------
# Parser offline (tanpa AI)
# ---------------------------------------------------------------------------
_MAPEL_KENAL = (
    ("matematika", "Matematika"),
    ("ipas", "IPAS"),
    ("ilmu pengetahuan alam", "IPAS"),
    ("pancasila", "Pancasila"),
    ("ppkn", "Pancasila"),
    ("bahasa indonesia", "B. Indonesia"),
    ("b. indonesia", "B. Indonesia"),
    ("bahasa sunda", "B. Sunda"),
    ("b. sunda", "B. Sunda"),
    ("bahasa inggris", "B. Inggris"),
    ("b. inggris", "B. Inggris"),
    ("pjok", "PJOK"),
    ("pendidikan jasmani", "PJOK"),
    ("seni budaya", "Seni Budaya"),
    ("sbdp", "Seni Budaya"),
    ("pendidikan agama", "Pend. Agama"),
    ("pai", "Pend. Agama"),
)


def _deteksi_mapel(teks: str, nama_berkas: str = "") -> str:
    m = re.search(r"(?:mata\s+pelajaran|mapel)\s*(?:[:\-]|\s)\s*([^\n]{2,50})", teks, re.I)
    if m:
        calon = re.split(
            r"\s{2,}|\t|\||\b(?:kelas|semester|alokasi|waktu|hari|tanggal|nama|fase)\b",
            m.group(1), maxsplit=1, flags=re.I,
        )[0].strip(" .:-")
        if calon:
            return calon
    gabung = (teks[:1500] + "\n" + nama_berkas).lower()
    for kata, label_m in _MAPEL_KENAL:
        if kata in gabung:
            return label_m
    return ""


_PREFIKS_BAGIAN = r"^(?:(?:bagian|romawi)\s+)?(?:(?:[ivxil1]{1,4}|[a-d])\s*[\.\):\-]\s*)?"


def _deteksi_kepala_bagian(line: str) -> str | None:
    if len(line) > 140:
        return None
    low = line.lower().strip()
    # Judul bagian harus berada di awal baris (setelah opsional nomor romawi/huruf seperti I., II., III., IV., A.),
    # bukan kata di tengah kalimat soal (mis. "untuk melengkapi kalimat di atas adalah ...").
    if re.match(
        _PREFIKS_BAGIAN
        + r"(?:soal\s+)?(?:pilihan\s+ganda|berilah\s+tanda\s+silang|pilihlah\s+jawaban|pilih\s+salah\s+sahiji)\b",
        low,
    ) or re.match(_PREFIKS_BAGIAN + r".{0,45}\b(?:tanda\s+silang|cakra)\s*\(\s*x\s*\)", low):
        return "pg"
    if re.match(
        _PREFIKS_BAGIAN
        + r"(?:soal\s+)?(?:isian|[i1l\[]s[i1l/][l1/]?[aen]h\s+(?:[\(\[]?[tl]i[lt]ik|dengan|soal|pertanyaan|kolom|jawaban)|"
        r"jawablah\s+[\(\[]?[tl]i[lt]ik|"
        r"lengkapilah|melengkapi\s+(?:kalimat|pernyataan|titik)|jawaban\s+singkat|jawablah\s+dengan\s+singkat|"
        r"eusian\s+(?:titik|ku\s+jawaban|soal))\b",
        low,
    ):
        return "isian"
    if re.match(
        _PREFIKS_BAGIAN
        + r"(?:soal\s+)?(?:uraian|essay|esai|jawablah\s+(?:pertanyaan|soal)|pigaw[eé]\s+soal|kerjakan\s+soal)\b",
        low,
    ):
        return "uraian"
    return None


def _soal_bernomor_bukan_judul(baris: list[str], i: int, line: str) -> bool:
    """Prefiks judul bagian menerima '1'/'11' sebagai salah baca OCR untuk 'I'/'II'. Baris seperti
    '11. Isilah titik-titik ...' adalah soal bila nomor soal berikutnya tepat +1 (bukan nomor yang sama)."""
    m = re.match(r"^\s*(1{1,3})\s*[\.\):\-]", line)
    if not m:
        return False
    n = int(m.group(1))
    for nxt in baris[i + 1:]:
        m_no = re.match(r"^(\d{1,2})\s*[\.\)](?:\s|$|[A-Za-z\.\(])", _normalisasi_awal_nomor(nxt.strip()))
        if m_no:
            return int(m_no.group(1)) == n + 1
    return False


def _normalisasi_awal_nomor(line: str) -> str:
    """Rapikan salah baca OCR yang umum pada nomor soal di awal baris (mis. 'I.', 'IO.', 'I I.')."""
    s = re.sub(r"^([Il])\s*([\.\)])(?=\s|$|[A-Za-z\(])", r"1\2", line)
    s = re.sub(r"^([Il1]\s*[Oo0])\s*([\.\)])(?=\s|$|[A-Za-z\(])", r"10\2", s)
    s = re.sub(r"^([Il1]\s+[Il1]|[Il]1|1[Il])\s*([\.\)])(?=\s|$|[A-Za-z\(])", r"11\2", s)
    s = re.sub(r"^([2-8])[Oo]\s*([\.\)])(?=\s|$|[A-Za-z\(])", r"\g<1>0\2", s)
    return s


def analisis_soal_offline(teks: str, nama_berkas: str = "", info_baca: str = "",
                          peringatan: list[str] | None = None, sumber_ocr: bool = False) -> HasilSoal:
    """Deteksi jumlah soal PG/Isian/Uraian, opsi A-C/A-D, dan kunci bila tercantum di dokumen."""
    if not teks.strip():
        raise ValueError("Dokumen tidak berisi teks. Aktifkan AI di Pengaturan AI untuk membaca soal berbentuk scan/gambar.")

    mapel = _deteksi_mapel(teks, nama_berkas)
    bagian = "pg"
    pg_nos: list[int] = []
    is_nos: list[int] = []
    ur_nos: list[int] = []
    urutan_bagian: list[dict] = []
    blok_saat_ini: list[int] = []
    pemisah_blok = ""
    punya_kepala_bagian = False
    terakhir_global = 0
    ada_opsi_d = False
    kunci_pg_map: dict[int, str] = {}
    kunci_is_map: dict[int, str] = {}
    kunci_ur_map: dict[int, str] = {}
    sub_kunci = "pg"

    def _catat_blok():
        if bagian in ("pg", "isian", "uraian") and blok_saat_ini:
            if urutan_bagian and urutan_bagian[-1]["jenis"] == bagian:
                urutan_bagian[-1]["jumlah"] += len(blok_saat_ini)
            else:
                urutan_bagian.append({"jenis": bagian, "jumlah": len(blok_saat_ini)})

    semua_baris = teks.splitlines()
    for i_baris, raw in enumerate(semua_baris):
        line = raw.strip()
        if not line or line.startswith("--- Halaman "):
            continue
        low = line.lower()
        if "dipindai dengan camscanner" in low or "scanned with camscanner" in low:
            continue

        if re.match(r"^(?:kunci\s+jawaban|pembahasan|pedoman\s+penskoran)\b", low):
            _catat_blok()
            bagian = "kunci"
            sub_kunci = "pg"
            blok_saat_ini = []
            pemisah_blok = ""
            continue

        if bagian == "kunci":
            kep = _deteksi_kepala_bagian(line)
            if kep:
                sub_kunci = kep
                continue
            for m in re.finditer(r"(?:^|\s)(\d{1,2})\s*[\.\):\-]\s*([A-Da-d](?:/[A-Da-d])?)(?=\s|$|,|;)", line):
                if sub_kunci == "pg":
                    kunci_pg_map[int(m.group(1))] = m.group(2).replace("/", "").upper()
            m_baris = re.match(r"^(\d{1,2})\s*[\.\):\-]\s*(.+)$", line)
            if m_baris:
                no_k, isi_k = int(m_baris.group(1)), m_baris.group(2).strip()
                if sub_kunci == "isian":
                    kunci_is_map[no_k] = isi_k
                elif sub_kunci == "uraian":
                    kunci_ur_map[no_k] = isi_k
            continue

        kep = _deteksi_kepala_bagian(line)
        if kep and _soal_bernomor_bukan_judul(semua_baris, i_baris, line):
            kep = None
        if kep:
            _catat_blok()
            bagian = kep
            blok_saat_ini = []
            pemisah_blok = ""
            punya_kepala_bagian = True
            continue

        # Deteksi opsi D untuk membedakan A-C vs A-D
        if bagian == "pg" and re.search(r"(?:^|\s)[dD]\s*[\.\)]\s*\S", line):
            ada_opsi_d = True

        # Deteksi nomor soal di awal baris (mis. "1. ...", "12) ...", "29.Jieun", atau "6." saja).
        # Pada teks hasil OCR, spasi sesudah titik kadang hilang sebelum angka soal (mis. "24.6 km", "25.15.000 m").
        # Hindari salah hitung sub-poin pernyataan di dalam soal (mis. "1) ..." di dalam soal "5. ...").
        line_no = _normalisasi_awal_nomor(line)
        m_no = re.match(r"^(\d{1,2})\s*([\.\)])(?:\s|$|[A-Za-z\.\(])", line_no)
        if m_no is None and sumber_ocr and blok_saat_ini:
            m_padat = re.match(r"^(\d{1,2})(\.)\d", line_no)
            if m_padat and blok_saat_ini[-1] < int(m_padat.group(1)) <= blok_saat_ini[-1] + 2:
                m_no = m_padat
        if m_no:
            n = int(m_no.group(1))
            sep = m_no.group(2)
            if 1 <= n <= 80:
                target = {"pg": pg_nos, "isian": is_nos, "uraian": ur_nos}[bagian]
                if not blok_saat_ini:
                    # Soal pertama di suatu bagian wajarnya mulai dari 1 (atau 2 bila #1 terlewat OCR)
                    # atau lanjutan nomor terakhir bagian sebelumnya (termasuk bila jenis soal muncul 2x).
                    if n == 1:
                        blok_saat_ini.append(1)
                        target.append(1)
                        pemisah_blok = sep
                        terakhir_global = max(terakhir_global, 1)
                    elif sumber_ocr and n == 2 and terakhir_global == 0:
                        blok_saat_ini.extend([1, 2])
                        target.extend([1, 2])
                        pemisah_blok = sep
                        terakhir_global = 2
                    elif terakhir_global > 0 and terakhir_global < n <= terakhir_global + 3:
                        tambahan = list(range(terakhir_global + 1, n + 1)) if sumber_ocr else [n]
                        blok_saat_ini.extend(tambahan)
                        target.extend(tambahan)
                        pemisah_blok = sep
                        terakhir_global = max(terakhir_global, n)
                    elif punya_kepala_bagian and len(line_no) >= 12:
                        # Tangani salah cetak penomoran di awal bagian baru (mis. Uraian mulai dari 23 setelah Isian 30).
                        blok_saat_ini.append(n)
                        target.append(n)
                        pemisah_blok = sep
                        terakhir_global = max(terakhir_global, n)
                else:
                    # Jika bagian ini pakai "1.", abaikan sub-daftar "1)"
                    if pemisah_blok == "." and sep == ")":
                        continue
                    terakhir = blok_saat_ini[-1]
                    # Nomor soal dalam satu bagian harus naik berurutan (bukan mundur seperti sub-poin 1, 2, 3)
                    if terakhir < n <= terakhir + 3:
                        tambahan = list(range(terakhir + 1, n + 1)) if sumber_ocr else [n]
                        blok_saat_ini.extend(tambahan)
                        target.extend(tambahan)
                        terakhir_global = max(terakhir_global, n)

    _catat_blok()
    opsi = "ABCD" if ada_opsi_d or not pg_nos else "ABC"
    pg_list = [kunci_pg_map.get(n, "") for n in pg_nos]
    is_list = [kunci_is_map.get(n, "") for n in is_nos]
    ur_list = [kunci_ur_map.get(n, "") for n in ur_nos]

    catatan = list(peringatan or [])
    if sumber_ocr:
        catatan.append(
            "Analisis dilakukan secara offline dengan OCR bawaan (Tanpa AI): susunan soal dideteksi otomatis "
            "dari hasil scan/gambar. Periksa kembali jumlah soal sebelum menyimpan."
        )
    else:
        catatan.append(
            "Analisis dilakukan secara offline (Tanpa AI): susunan soal dideteksi otomatis dari teks dokumen."
        )
    if not any(pg_list) and not any(is_list):
        catatan.append(
            "Kunci jawaban tidak ditemukan di naskah soal. Aktifkan AI di Pengaturan AI untuk membuat usulan kunci "
            "otomatis, atau isi kunci secara manual di menu Kunci jawaban."
        )
    else:
        catatan.append("Kunci jawaban yang tercantum di naskah ikut terbaca. Periksa kembali di menu Kunci jawaban.")

    return _bangun_hasil(mapel, opsi, pg_list, is_list, ur_list, sumber="offline",
                         catatan=catatan, info_baca=info_baca, bagian=urutan_bagian)


# ---------------------------------------------------------------------------
# Analisis via AI (teks, gambar, atau gabungan keduanya)
# ---------------------------------------------------------------------------
def _ekstrak_json_soal(jawab: str) -> dict:
    bersih = re.sub(r"^```(?:json)?\s*|\s*```$", "", (jawab or "").strip(), flags=re.I | re.M)
    dec = json.JSONDecoder()
    for i, ch in enumerate(bersih):
        if ch == "{":
            try:
                obj, _ = dec.raw_decode(bersih, i)
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                continue
    raise GalatAI("Jawaban AI tidak berisi JSON susunan soal yang valid.")


def _infer_bagian_dari_ai(d: dict, n_pg: int, n_is: int, n_ur: int) -> list[dict] | None:
    """Ambil urutan bagian dari field 'bagian' AI, atau simpulkan dari nomor soal asli di pg/isian/uraian."""
    bag = d.get("bagian")
    if isinstance(bag, list) and bag:
        tot = {"pg": 0, "isian": 0, "uraian": 0}
        bersih = []
        sah = True
        for item in bag:
            if not isinstance(item, dict):
                sah = False
                break
            j = str(item.get("jenis", "")).strip().lower()
            jml = _int_aman(item.get("jumlah")) or 0
            if j not in tot or jml <= 0:
                if jml == 0 and j in tot:
                    continue
                sah = False
                break
            tot[j] += jml
            if bersih and bersih[-1]["jenis"] == j:
                bersih[-1]["jumlah"] += jml
            else:
                bersih.append({"jenis": j, "jumlah": jml})
        if sah and bersih and tot == {"pg": n_pg, "isian": n_is, "uraian": n_ur}:
            return bersih

    # Cadangan: simpulkan urutan dari nomor ('no') pada item pg/isian/uraian bila nomornya saling lepas.
    pasangan: list[tuple[int, str]] = []
    terlihat: set[int] = set()
    for jenis, field_val in (("pg", d.get("pg")), ("isian", d.get("isian")), ("uraian", d.get("uraian"))):
        if not isinstance(field_val, list):
            continue
        for x in field_val:
            if not isinstance(x, dict):
                return None
            no_i = _int_aman(x.get("no", x.get("nomor")))
            if no_i is None or no_i <= 0 or no_i in terlihat:
                return None
            terlihat.add(no_i)
            pasangan.append((no_i, jenis))
    if len(pasangan) != (n_pg + n_is + n_ur) or not pasangan:
        return None
    pasangan.sort(key=lambda t: t[0])
    hasil: list[dict] = []
    for _, jenis in pasangan:
        if hasil and hasil[-1]["jenis"] == jenis:
            hasil[-1]["jumlah"] += 1
        else:
            hasil.append({"jenis": jenis, "jumlah": 1})
    return hasil


def _ringkasan_panduan_struktur(pra: HasilSoal) -> str:
    """Susun petunjuk struktur awal dari parser lokal/OCR untuk disertakan pada prompt AI."""
    bag = normalisasi_bagian(pra.susunan)
    if not bag:
        return ""
    label_j = {"pg": "PILIHAN GANDA", "isian": "ISIAN", "uraian": "URAIAN"}
    baris = []
    cur = 1
    for i, b in enumerate(bag, start=1):
        j = int(b["jumlah"])
        awal, akhir = cur, cur + j - 1
        cur += j
        baris.append(f"  Bagian {i}: {label_j[b['jenis']]} (No. {awal}-{akhir}, {j} soal)")
    s = pra.susunan
    return (
        "--- PETUNJUK STRUKTUR TERDETEKSI OCR LOKAL (WAJIB DIPERIKSA TELITI) ---\n"
        "Urutan bagian yang terbaca dari naskah:\n"
        + "\n".join(baris)
        + f"\nTotal awal: {s['pg']} PG, {s['isian']} Isian, {s['uraian']} Uraian "
        f"({s['pg'] + s['isian'] + s['uraian']} soal).\n"
        "Pastikan SELURUH bagian di atas (termasuk Bagian 1 pada halaman pertama bila memang ada di gambar/teks) "
        "ikut dihitung, ditulis urutannya pada field \"bagian\", dan dibuatkan usulan kunci jawabannya."
    )


def _rekonsiliasi_bagian_ocr_ai(
    bag_ai: list[dict] | None,
    pg_list: list[str],
    is_list: list[str],
    ur_list: list[str],
    pra_offline: HasilSoal | None,
) -> tuple[list[dict] | None, list[str], list[str], list[str], str | None]:
    """Validasi silang struktur bagian AI terhadap hasil parser lokal/OCR.

    1. Bila jumlah soal sama persis tetapi AI tidak mengirim urutan non-baku yang jelas terdeteksi OCR,
       pertahankan urutan bagian OCR.
    2. Bila AI melewatkan satu atau lebih bagian utuh yang terdeteksi OCR (mis. Bagian I Isian 1-5
       terlewat sehingga hasil AI menjadi sub-urutan persis dari bagian OCR), pulihkan struktur lengkap
       OCR dan tempatkan kunci AI pada nomor bagian yang tepat (bagian yang terlewat dibiarkan kosong).
    """
    if pra_offline is None:
        return bag_ai, pg_list, is_list, ur_list, None

    bag_ocr = normalisasi_bagian(pra_offline.susunan)
    if not bag_ocr:
        return bag_ai, pg_list, is_list, ur_list, None

    sus_ai = {"pg": len(pg_list), "isian": len(is_list), "uraian": len(ur_list), "bagian": bag_ai}
    bag_ai_eff = normalisasi_bagian(sus_ai)

    # Kasus 1: total per jenis sama, tetapi AI tidak memberi urutan non-baku sementara OCR mendeteksinya.
    if (
        len(pg_list) == pra_offline.susunan["pg"]
        and len(is_list) == pra_offline.susunan["isian"]
        and len(ur_list) == pra_offline.susunan["uraian"]
    ):
        if (bag_ai is None or bagian_baku(bag_ai_eff)) and not bagian_baku(bag_ocr):
            return bag_ocr, pg_list, is_list, ur_list, None
        return bag_ai, pg_list, is_list, ur_list, None

    # Kasus 2: AI melewatkan >= 1 bagian utuh (bag_ai_eff adalah sub-urutan persis dari bag_ocr).
    if len(bag_ocr) <= len(bag_ai_eff):
        return bag_ai, pg_list, is_list, ur_list, None

    cocok_idx: list[int] = []
    pos = 0
    for b_ai in bag_ai_eff:
        ditemukan = -1
        for k in range(pos, len(bag_ocr)):
            if bag_ocr[k]["jenis"] == b_ai["jenis"] and int(bag_ocr[k]["jumlah"]) == int(b_ai["jumlah"]):
                ditemukan = k
                break
        if ditemukan < 0:
            return bag_ai, pg_list, is_list, ur_list, None
        cocok_idx.append(ditemukan)
        pos = ditemukan + 1

    cocok_set = set(cocok_idx)
    sumber_kunci = {"pg": list(pg_list), "isian": list(is_list), "uraian": list(ur_list)}
    kursor = {"pg": 0, "isian": 0, "uraian": 0}
    baru = {"pg": [], "isian": [], "uraian": []}
    terlewat_ket: list[str] = []
    label_j = {"pg": "PG", "isian": "Isian", "uraian": "Uraian"}
    cur_no = 1
    for i, b in enumerate(bag_ocr):
        j = b["jenis"]
        jml = int(b["jumlah"])
        awal, akhir = cur_no, cur_no + jml - 1
        cur_no += jml
        if i in cocok_set:
            mulai = kursor[j]
            baru[j].extend(sumber_kunci[j][mulai:mulai + jml])
            kursor[j] = mulai + jml
        else:
            baru[j].extend([""] * jml)
            terlewat_ket.append(f"{label_j[j]} No. {awal}–{akhir} ({jml} soal)")

    note = (
        f"Catatan lintas-cek OCR: AI sempat melewatkan {', '.join(terlewat_ket)}. "
        "Struktur & urutan LJK otomatis dipulihkan sesuai naskah asli; silakan lengkapi kunci yang kosong di Kunci jawaban."
    )
    return bag_ocr, baru["pg"], baru["isian"], baru["uraian"], note


def analisis_soal_ai(teks: str, gambar_list: list[np.ndarray], klien: KlienAI, nama_berkas: str = "",
                     info_baca: str = "", peringatan: list[str] | None = None,
                     pra_offline: HasilSoal | None = None) -> HasilSoal:
    if not klien.aktif:
        raise GalatAI("Penyedia AI belum aktif.")

    panduan = _ringkasan_panduan_struktur(pra_offline) if pra_offline is not None else ""
    tambahan_panduan = f"\n\n{panduan}" if panduan else ""

    if teks.strip() and gambar_list:
        potongan = teks[:MAKS_KARAKTER_TEKS]
        prompt = (
            f"{PROMPT_ANALISIS_SOAL}{tambahan_panduan}\n\n"
            "Dokumen terdiri dari gambar halaman soal beserta teks/hasil OCR. Cocokkan keduanya tanpa menghitung ganda "
            "dan jangan melewatkan satu bagian pun.\n"
            f"--- TEKS NASKAH SOAL ---\n{potongan}"
        )
        jawab = klien.tanya_multi(prompt, gambar_list)
    elif teks.strip():
        potongan = teks[:MAKS_KARAKTER_TEKS]
        prompt = f"{PROMPT_ANALISIS_SOAL}{tambahan_panduan}\n\n--- NASKAH SOAL ---\n{potongan}"
        jawab = klien.tanya_teks(prompt)
    elif gambar_list:
        prompt = f"{PROMPT_ANALISIS_SOAL}{tambahan_panduan}"
        jawab = klien.tanya_multi(prompt, gambar_list)
    else:
        raise ValueError("Tidak ada teks maupun gambar yang bisa dibaca dari berkas soal.")

    d = _ekstrak_json_soal(jawab)
    mapel = str(d.get("mapel") or "").strip() or (pra_offline.mapel if pra_offline else "") or _deteksi_mapel(teks, nama_berkas)
    opsi = str(d.get("opsi") or "ABCD").strip().upper()

    j_pg = _int_aman(d.get("jumlah_pg"))
    j_is = _int_aman(d.get("jumlah_isian"))
    j_ur = _int_aman(d.get("jumlah_uraian"))

    pg_list, sel_pg = _list_dari_field(d.get("pg"), j_pg)
    is_list, sel_is = _list_dari_field(d.get("isian"), j_is)
    ur_list, sel_ur = _list_dari_field(d.get("uraian"), j_ur)

    bag_ai = _infer_bagian_dari_ai(d, len(pg_list), len(is_list), len(ur_list))
    bag_final, pg_list, is_list, ur_list, cat_ocr = _rekonsiliasi_bagian_ocr_ai(
        bag_ai, pg_list, is_list, ur_list, pra_offline
    )

    catatan = list(peringatan or [])
    catatan.append(
        f"Susunan soal dan usulan kunci jawaban dibuat otomatis oleh {klien.info['nama']} ({klien.model})."
    )
    if cat_ocr:
        catatan.append(cat_ocr)
    if sel_pg or sel_is or sel_ur:
        catatan.append(
            "Ada selisih antara jumlah soal dan jumlah baris kunci dari AI; periksa jumlah soal di bawah "
            "dan lengkapi kunci yang masih kosong di menu Kunci jawaban."
        )
    catatan.append("Periksa kembali jumlah soal di bawah ini dan tinjau usulan kunci di menu Kunci jawaban sebelum menilai.")
    return _bangun_hasil(mapel, opsi, pg_list, is_list, ur_list, sumber="ai",
                         catatan=catatan, info_baca=info_baca, bagian=bag_final)


def analisis_berkas_soal(paths: list[Path], pengaturan_ai: dict | None = None) -> HasilSoal:
    """Alur lengkap: muat berkas soal -> analisis hibrida (OCR lokal + AI bila aktif) atau offline parser."""
    if not paths:
        raise ValueError("Pilih minimal satu berkas soal terlebih dahulu.")
    dok = muat_dokumen_soal_rinci(paths)
    nama_berkas = Path(paths[0]).stem
    klien = KlienAI(pengaturan_ai or {"penyedia": "none"})

    teks = dok.teks
    info_baca = dok.info_baca
    sumber_ocr = False
    if dok.gambar_list and (not klien.aktif or not teks.strip()):
        try:
            teks_ocr = ocr_gambar_offline(dok.gambar_list)
        except Exception:  # noqa: BLE001
            teks_ocr = ""
        if teks_ocr.strip():
            teks = "\n\n".join(t for t in (teks, teks_ocr) if t.strip())
            sumber_ocr = True
            info_baca = (info_baca + " · OCR lokal") if (klien.aktif and info_baca) else (
                (info_baca + " · OCR offline") if info_baca else "Dibaca: OCR offline"
            )

    if klien.aktif:
        pra_offline: HasilSoal | None = None
        if teks.strip():
            try:
                pra_offline = analisis_soal_offline(
                    teks, nama_berkas=nama_berkas, info_baca=info_baca,
                    peringatan=dok.peringatan, sumber_ocr=sumber_ocr,
                )
            except Exception:  # noqa: BLE001
                pra_offline = None
        return analisis_soal_ai(
            teks, dok.gambar_list, klien, nama_berkas=nama_berkas,
            info_baca=info_baca, peringatan=dok.peringatan, pra_offline=pra_offline,
        )

    return analisis_soal_offline(teks, nama_berkas=nama_berkas, info_baca=info_baca,
                                 peringatan=dok.peringatan, sumber_ocr=sumber_ocr)


# ---------------------------------------------------------------------------
# Upload soal banyak mapel sekaligus (1 subfolder = 1 mapel)
# ---------------------------------------------------------------------------
_KATA_FOLDER_JAWAB = ("jawab", "ljk", "gabung")


def _urut_alami(p: Path) -> list:
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.name)]


def _folder_jawaban(nama: str) -> bool:
    n = nama.lower()
    return any(k in n for k in _KATA_FOLDER_JAWAB)


def _berkas_soal_langsung(folder: Path) -> list[Path]:
    return sorted(
        (p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in EKSTENSI_SOAL
         and not p.name.startswith(("~$", "."))),
        key=_urut_alami,
    )


def _berkas_soal_mapel(folder: Path) -> list[Path]:
    """Berkas soal 1 mapel: dari subfolder bernama 'Soal'/'Scan Soal' bila ada, selain itu dari folder itu sendiri."""
    sub_soal = sorted(
        (d for d in folder.iterdir() if d.is_dir() and "soal" in d.name.lower() and not _folder_jawaban(d.name)),
        key=_urut_alami,
    )
    if sub_soal:
        hasil: list[Path] = []
        for d in sub_soal:
            hasil.extend(_berkas_soal_langsung(d))
        if hasil:
            return hasil
    return _berkas_soal_langsung(folder)


def nama_mapel_dari_folder(nama: str) -> str:
    """'4. B Indo' -> 'B Indo' (buang nomor urut di depan nama folder)."""
    bersih = re.sub(r"^\s*\d+\s*[\.\)\-_:]?\s*", "", nama).strip()
    return bersih or nama.strip()


def kelompokkan_folder_soal(akar: Path) -> list[tuple[str, list[Path]]]:
    """Kelompokkan berkas soal per mapel dari satu folder induk.

    - Folder induk berisi subfolder per mapel (mis. ``1. PAI``, ``4. B Indo``): tiap subfolder = 1 mapel.
      Di dalamnya dipakai subfolder bernama *Soal* / *Scan Soal* bila ada; folder jawaban/LJK dilewati.
    - Bila folder yang dipilih adalah folder 1 mapel (punya subfolder *Soal* atau berkas soal langsung),
      hasilnya 1 kelompok bernama folder tersebut.
    """
    akar = Path(akar)
    if not akar.is_dir():
        raise ValueError(f"Folder tidak ditemukan: {akar}")
    nama_akar = nama_mapel_dari_folder(akar.name)

    punya_sub_soal = any(
        d.is_dir() and "soal" in d.name.lower() and not _folder_jawaban(d.name) for d in akar.iterdir()
    )
    if punya_sub_soal:
        berkas = _berkas_soal_mapel(akar)
        return [(nama_akar, berkas)] if berkas else []

    kelompok: list[tuple[str, list[Path]]] = []
    for sub in sorted((d for d in akar.iterdir() if d.is_dir()), key=_urut_alami):
        if _folder_jawaban(sub.name):
            continue
        berkas = _berkas_soal_mapel(sub)
        if berkas:
            kelompok.append((nama_mapel_dari_folder(sub.name), berkas))
    if kelompok:
        return kelompok

    berkas = _berkas_soal_langsung(akar)
    return [(nama_akar, berkas)] if berkas else []


def pilih_nama_mapel(nama_folder: str, mapel_terdeteksi: str) -> str:
    """Pakai nama mapel dari naskah bila sinonim dengan nama folder (lebih lengkap), selain itu nama folder."""
    from .data import kunci_nama_mapel

    t = (mapel_terdeteksi or "").strip()
    if t and kunci_nama_mapel(t) == kunci_nama_mapel(nama_folder):
        return t
    return nama_folder or t


def terapkan_hasil_soal(folder_kelas: Path, identitas: dict, hasil: HasilSoal,
                        nama_mapel: str | None = None) -> tuple[Ujian, int, Path, bool]:
    """Simpan lembar jawab PDF + layout dan usulan kunci jawaban ke data_ujian.db."""
    mapel = (nama_mapel or hasil.mapel or "").strip()
    if not mapel:
        raise ValueError("Isi nama mata pelajaran terlebih dahulu.")
    folder = Path(folder_kelas) / aman(mapel)
    if (folder / NAMA_DB).exists():
        u = Ujian(folder)
    else:
        serupa = cari_mapel_serupa(folder_kelas, mapel)
        if serupa is not None:
            u = Ujian(serupa)
        else:
            u = Ujian.buat(folder_kelas, mapel, identitas)
    versi, path_pdf, baru = u.simpan_lembar_jawab(hasil.susunan, identitas)
    u.simpan_kunci(hasil.kunci)
    return u, versi, path_pdf, baru
