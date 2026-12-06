"""Uji ekspor format Excel siswa, ekstraksi dokumen soal, parser offline/AI, dan penerapan otomatis LJK + kunci."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import numpy as np
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from asisten_ljk import siswa as modul_siswa
from asisten_ljk.ai import KlienAI
from asisten_ljk.soal import (
    HasilSoal,
    analisis_berkas_soal,
    analisis_soal_ai,
    analisis_soal_offline,
    ekstrak_teks_docx,
    ekstrak_teks_pdf,
    muat_dokumen_soal_rinci,
    sesuaikan_hasil_soal,
    terapkan_hasil_soal,
)


def _buat_docx(path: Path, paragraf: list[str]) -> Path:
    body = "".join(
        f"<w:p><w:r><w:t>{p.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')}</w:t></w:r></w:p>"
        for p in paragraf
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", xml)
    return path


def _buat_pdf_teks(path: Path, baris: list[str]) -> Path:
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 780
    for b in baris:
        c.drawString(50, y, b)
        y -= 18
    c.save()
    return path


def test_ekspor_format_excel_siswa_roundtrip(tmp_path):
    # Templat kosong berisi header & contoh siap diisi
    p_kosong = tmp_path / "Format_Daftar_Siswa.xlsx"
    modul_siswa.buat_templat_excel(p_kosong, daftar=None, jumlah_baris=15)
    assert p_kosong.exists()
    hasil_kosong = modul_siswa.impor(p_kosong)
    assert hasil_kosong == []  # baris kosong tidak ikut diimpor

    # Templat terisi data siswa sekarang -> diimpor balik persis sama
    daftar = [
        {"absen": 1, "nama": "Alya Putri"},
        {"absen": 2, "nama": "Bima Saputra"},
        {"absen": 5, "nama": "Elsa Fitriani"},
    ]
    p_isi = tmp_path / "Format_Daftar_Siswa_Terisi.xlsx"
    modul_siswa.buat_templat_excel(p_isi, daftar=daftar, jumlah_baris=10)
    hasil_isi = modul_siswa.impor(p_isi)
    assert hasil_isi == daftar


def test_ekstrak_docx_dan_analisis_offline_dengan_kunci(tmp_path):
    baris = [
        "ASESMEN SUMATIF AKHIR SEMESTER",
        "Mata Pelajaran: Matematika",
        "I. Pilihan Ganda",
        "1. Hasil dari 3 x 4 adalah ...",
        "A. 7   B. 10   C. 12   D. 14",
        "2. Bangun datar yang memiliki 3 sisi adalah ...",
        "A. Persegi   B. Segitiga   C. Lingkaran   D. Trapesium",
        "3. Nilai tempat angka 5 pada 540 adalah ...",
        "A. Ratusan   B. Puluhan   C. Satuan   D. Ribuan",
        "II. Isian Singkat",
        "4. 20 dibagi 4 sama dengan ...",
        "5. Satu minggu terdiri dari ... hari.",
        "III. Uraian",
        "6. Sebutkan dua contoh benda berbentuk kubus!",
        "Kunci Jawaban",
        "Pilihan Ganda",
        "1. C  2. B  3. A",
        "Isian",
        "4. 5 / lima",
        "5. 7 / tujuh",
        "Uraian",
        "6. Skor 2 bila menyebut 2 benda (dadu, rubik), skor 1 bila 1 benda.",
    ]
    docx_path = _buat_docx(tmp_path / "soal_mtk.docx", baris)
    teks = ekstrak_teks_docx(docx_path)
    assert "Mata Pelajaran: Matematika" in teks

    hasil = analisis_berkas_soal([docx_path], {"penyedia": "none"})
    assert hasil.sumber == "offline"
    assert hasil.mapel == "Matematika"
    assert hasil.susunan == {"pg": 3, "isian": 2, "uraian": 1, "opsi": "ABCD"}
    assert hasil.kunci["pg"] == {"1": "C", "2": "B", "3": "A"}
    assert hasil.kunci["isian"] == {"4": "5 / lima", "5": "7 / tujuh"}
    assert "dadu" in hasil.kunci["uraian"]["6"]


def test_ekstrak_pdf_teks_dan_opsi_abc(tmp_path):
    baris = [
        "PENILAIAN HARIAN",
        "Mata Pelajaran: Bahasa Indonesia",
        "I. Pilihan Ganda",
        "1. Antonim kata tinggi adalah ...",
        "A. Pendek   B. Besar   C. Panjang",
        "2. Ibu memasak di ...",
        "A. Dapur   B. Jalan   C. Kebun",
        "II. Isian",
        "3. Ibukota Indonesia adalah ...",
    ]
    pdf_path = _buat_pdf_teks(tmp_path / "soal_bindo.pdf", baris)
    teks = ekstrak_teks_pdf(pdf_path)
    assert "Bahasa Indonesia" in teks

    hasil = analisis_soal_offline(teks, nama_berkas="soal_bindo")
    assert hasil.mapel == "Bahasa Indonesia"
    assert hasil.susunan == {"pg": 2, "isian": 1, "uraian": 0, "opsi": "ABC"}
    assert hasil.kunci["pg"] == {"1": "", "2": ""}


def test_analisis_soal_ai_teks_dan_gambar(monkeypatch):
    payload = {
        "mapel": "IPAS",
        "opsi": "ABCD",
        "pg": ["B", "D", "AC"],
        "isian": ["fotosintesis", "akar"],
        "uraian": ["Skor 2 bila menyebut 2 tahap metamorfosis sempurna."],
    }
    klien = KlienAI({"penyedia": "gemini", "api_key": {"gemini": "kunci-uji"}, "model": {"gemini": "gemini-3.5-flash-lite"}})
    monkeypatch.setattr(klien, "tanya_teks", lambda prompt: f"```json\n{json.dumps(payload)}\n```")
    monkeypatch.setattr(klien, "tanya_multi", lambda prompt, imgs: json.dumps(payload))

    h_teks = analisis_soal_ai("Naskah soal IPAS kelas 4", [], klien, nama_berkas="ipas")
    assert h_teks.sumber == "ai"
    assert h_teks.mapel == "IPAS"
    assert h_teks.susunan == {"pg": 3, "isian": 2, "uraian": 1, "opsi": "ABCD"}
    assert h_teks.kunci["pg"] == {"1": "B", "2": "D", "3": "AC"}
    assert h_teks.kunci["isian"] == {"4": "fotosintesis", "5": "akar"}
    assert "metamorfosis" in h_teks.kunci["uraian"]["6"]

    img_palsu = np.full((200, 150), 255, dtype=np.uint8)
    h_img = analisis_soal_ai("", [img_palsu], klien, nama_berkas="scan_ipas")
    assert h_img.mapel == "IPAS"
    assert h_img.susunan["pg"] == 3


def test_terapkan_hasil_soal_membuat_ljk_dan_kunci(tmp_path):
    identitas = {"sekolah": "SDN Uji 01", "asesmen": "ASAS", "semester": "Ganjil",
                 "tahun_pelajaran": "2026/2027", "kelas": "IV A"}
    hasil = HasilSoal(
        mapel="IPAS",
        susunan={"pg": 10, "isian": 5, "uraian": 2, "opsi": "ABCD"},
        kunci={
            "pg": {str(i): "ABCD"[(i - 1) % 4] for i in range(1, 11)},
            "isian": {str(i): f"jawab {i}" for i in range(11, 16)},
            "uraian": {"16": "Pedoman 16", "17": "Pedoman 17"},
            "bobot": {"pg": 1.0, "isian": 2.0, "uraian": 4.0},
            "bobot_manual": False,
        },
        sumber="ai",
    )
    u, versi, path_pdf, baru = terapkan_hasil_soal(tmp_path, identitas, hasil)
    try:
        assert versi == 1
        assert baru is True
        assert path_pdf.exists()
        assert u.susunan() == hasil.susunan
        kunci_db = u.kunci()
        assert kunci_db["pg"]["1"] == "A"
        assert kunci_db["pg"]["10"] == "B"
        assert kunci_db["isian"]["11"] == "jawab 11"
        assert kunci_db["uraian"]["17"] == "Pedoman 17"
    finally:
        u.tutup()


def test_docx_penomoran_otomatis_word_dan_mc_fallback(tmp_path):
    """Word automatic numbering (word/numbering.xml) harus terekstrak & mc:Fallback tidak boleh ganda."""
    numbering_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '  <w:abstractNum w:abstractNumId="1">'
        '    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl>'
        '    <w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="upperLetter"/><w:lvlText w:val="%2."/></w:lvl>'
        '  </w:abstractNum>'
        '  <w:num w:numId="1"><w:abstractNumId w:val="1"/></w:num>'
        '  <w:num w:numId="2"><w:abstractNumId w:val="1"/>'
        '    <w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride>'
        '  </w:num>'
        '</w:numbering>'
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        ' xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
        '<w:body>'
        '<w:p><w:r><w:t>Mata Pelajaran: Pancasila</w:t></w:r></w:p>'
        '<w:p><w:r><w:t>I. Pilihan Ganda</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Lambang sila pertama adalah ...</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Bintang</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Rantai</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Pohon beringin</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Padi dan kapas</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Musyawarah sesuai sila ke ...</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Gotong royong mencerminkan persatuan.</w:t></w:r></w:p>'
        '<mc:AlternateContent>'
        '  <mc:Choice><w:p><w:r><w:t>Kotak bacaan sekali saja</w:t></w:r></w:p></mc:Choice>'
        '  <mc:Fallback><w:p><w:r><w:t>4. Jangan terhitung ganda!</w:t></w:r></w:p></mc:Fallback>'
        '</mc:AlternateContent>'
        '<w:p><w:r><w:t>II. Isian Singkat</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr></w:pPr><w:r><w:t>Dasar negara Indonesia adalah ...</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr></w:pPr><w:r><w:t>Semboyan bangsa Indonesia adalah ...</w:t></w:r></w:p>'
        '</w:body></w:document>'
    )
    p = tmp_path / "soal_word_otomatis.docx"
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("word/numbering.xml", numbering_xml)
        zf.writestr("word/document.xml", doc_xml)

    teks = ekstrak_teks_docx(p)
    assert "1. Lambang sila pertama" in teks
    assert "D. Padi dan kapas" in teks
    assert "Jangan terhitung ganda" not in teks

    hasil = analisis_berkas_soal([p], {"penyedia": "none"})
    assert hasil.mapel == "Pancasila"
    assert hasil.susunan == {"pg": 3, "isian": 2, "uraian": 0, "opsi": "ABCD"}


def test_offline_tidak_salah_hitung_subpoin_dan_penomoran_reset():
    teks = (
        "Mata Pelajaran: IPAS\n"
        "I. Pilihan Ganda\n"
        "1. Perhatikan pernyataan berikut:\n"
        "1) Matahari terbit di timur\n"
        "2) Air mengalir ke tempat rendah\n"
        "3) Batu dapat tumbuh besar\n"
        "Pernyataan yang benar adalah ...\n"
        "A. 1 dan 2  B. 2 dan 3  C. 1 dan 3  D. Semua benar\n"
        "2. Tumbuhan hijau membuat makanan sendiri melalui ...\n"
        "A. Fotosintesis  B. Respirasi  C. Penguapan  D. Penyerbukan\n"
        "II. Isian Singkat\n"
        "1. Sumber energi terbesar di bumi adalah ...\n"
        "2. Hewan pemakan tumbuhan disebut ...\n"
        "III. Uraian\n"
        "1. Sebutkan dua cara menghemat listrik!\n"
    )
    hasil = analisis_soal_offline(teks)
    assert hasil.susunan == {"pg": 2, "isian": 2, "uraian": 1, "opsi": "ABCD"}


def test_pdf_campuran_teks_dan_halaman_gambar(tmp_path):
    """PDF dengan halaman 1 teks panjang dan halaman 2 hanya gambar/sedikit teks harus memuat keduanya."""
    p = tmp_path / "campuran.pdf"
    c = canvas.Canvas(str(p), pagesize=A4)
    c.drawString(50, 780, "Mata Pelajaran: Matematika - Asesmen Sumatif Akhir Semester Ganjil Kelas IV")
    c.drawString(50, 750, "I. Pilihan Ganda: 1. Hasil 5 x 6 adalah ... A. 20 B. 25 C. 30 D. 35")
    c.showPage()
    # Halaman 2 hanya judul kecil (<80 karakter non-spasi) -> dianggap halaman scan/gambar
    c.drawString(50, 780, "Hal 2")
    c.rect(60, 500, 300, 150, fill=0)
    c.save()

    dok = muat_dokumen_soal_rinci([p])
    assert "Matematika" in dok.teks
    assert len(dok.gambar_list) == 1
    assert "karakter teks" in dok.info_baca and "1 halaman gambar" in dok.info_baca


def test_ai_format_bernomor_dan_sesuaikan_hasil(monkeypatch):
    payload = {
        "mapel": "Matematika",
        "opsi": "ABCD",
        "jumlah_pg": 4,
        "jumlah_isian": 2,
        "jumlah_uraian": 1,
        "pg": [{"no": 1, "kunci": "A"}, {"no": 2, "kunci": "C"}, {"no": 4, "kunci": "B"}],
        "isian": [{"no": 1, "kunci": "12"}, {"no": 2, "kunci": "25"}],
        "uraian": [{"no": 1, "kunci": "Skor 2 bila langkah dan hasil benar."}],
    }
    klien = KlienAI({"penyedia": "gemini", "api_key": {"gemini": "kunci-uji"}, "model": {"gemini": "gemini-3.5-flash-lite"}})
    monkeypatch.setattr(klien, "tanya_teks", lambda prompt: json.dumps(payload))

    h = analisis_soal_ai("Naskah soal matematika", [], klien)
    # Jumlah PG mengikuti jumlah_pg=4, nomor 3 kosong agar tidak menggeser nomor 4!
    assert h.susunan == {"pg": 4, "isian": 2, "uraian": 1, "opsi": "ABCD"}
    assert h.kunci["pg"] == {"1": "A", "2": "C", "3": "", "4": "B"}
    assert any("selisih" in c.lower() for c in h.catatan)

    # Guru menyesuaikan jumlah PG dari 4 menjadi 5 di UI sebelum menyimpan
    h2 = sesuaikan_hasil_soal(h, pg=5, isian=2, uraian=1, opsi="ABC")
    assert h2.susunan == {"pg": 5, "isian": 2, "uraian": 1, "opsi": "ABC"}
    assert h2.kunci["pg"] == {"1": "A", "2": "C", "3": "", "4": "B", "5": ""}
    assert h2.kunci["isian"] == {"6": "12", "7": "25"}
    assert h2.kunci["uraian"] == {"8": "Skor 2 bila langkah dan hasil benar."}


def test_format_empat_sudut_sintetis_dan_impor(tmp_path):
    """Uji jalur kompatibilitas LJK 4-sudut (versi lama) tanpa bergantung file eksternal."""
    import io
    import cv2
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode import qr as rl_qr
    from reportlab.graphics.shapes import Drawing
    from asisten_ljk import baca, sintetis
    from asisten_ljk.data import Ujian
    from asisten_ljk.konfigurasi import Pengaturan
    from asisten_ljk.lembar import H, W
    from asisten_ljk.proses import Penilai

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setFillColorRGB(0, 0, 0)
    # 4 kotak hitam solid di sudut (koordinat ReportLab y dari bawah)
    for cx, cy in ((20.0, 17.0), (W - 20.0, 17.0), (W - 20.0, H - 17.0), (20.0, H - 17.0)):
        c.rect(cx - 7.0, H - cy - 7.0, 14.0, 14.0, fill=1, stroke=0)
    # QR kanan atas format lama: ASAS-SUNDA-K3|KOSONG|1
    w_qr = rl_qr.QrCodeWidget("ASAS-SUNDA-K3|KOSONG|1")
    b = w_qr.getBounds()
    sz = 64.0
    dw = Drawing(sz, sz, transform=[sz / (b[2] - b[0]), 0, 0, sz / (b[3] - b[1]), 0, 0])
    dw.add(w_qr)
    renderPDF.draw(dw, c, 522.0 - sz / 2.0, H - 62.7 - sz / 2.0)
    c.save()

    img = sintetis.render_pdf(buf.getvalue(), int(72 * baca.SKALA))[0]
    s = img.shape[1] / W
    # Hitamkan absen 12 (puluhan=1, satuan=2) dan PG #1=B, #2=C
    L = baca.layout_empat_sudut()
    h1 = L["halaman"]["1"]
    for rect in (h1["absen"]["puluhan"]["1"], h1["absen"]["satuan"]["2"], h1["pg"]["1"]["B"], h1["pg"]["2"]["C"]):
        cx, cy = int((rect[0] + rect[2] / 2) * s), int((rect[1] + rect[2] / 2) * s)
        cv2.circle(img, (cx, cy), int(rect[2] * 0.42 * s), 20, -1)

    p_scan = tmp_path / "scan_lama.jpg"
    baca.simpan_jpg(p_scan, img)

    peng = Pengaturan(tmp_path / "peng.json")
    peng.data["folder_data"] = str(tmp_path / "data")
    u = Ujian.buat(tmp_path / "data" / "kelas", "Bahasa Sunda", {"kelas": "III A", "tahun_pelajaran": "2026/2027"})
    u.simpan_lembar_jawab({"pg": 15, "isian": 10, "uraian": 5, "opsi": "ABCD"}, {"kelas": "III A"})
    pen = Penilai(peng)
    try:
        rk = pen.impor([p_scan], target=u)
    finally:
        pen.tutup()
    assert rk.terbaca == 1 and rk.tidak_dikenali == 0

    u2 = Ujian(u.folder)
    try:
        lembar = u2.lembar("aktif")
        assert len(lembar) == 1
        assert lembar[0]["versi"] == 0
        assert lembar[0]["absen"] == 12
        assert lembar[0]["bacaan"]["pg"]["1"]["jawab"] == "B"
        assert lembar[0]["bacaan"]["pg"]["2"]["jawab"] == "C"
    finally:
        u2.tutup()


def test_mode_portabel_mulai_dari_nol(tmp_path, monkeypatch):
    from asisten_ljk.konfigurasi import Pengaturan, folder_konfigurasi

    monkeypatch.delenv("ASISTEN_LJK_KONFIG", raising=False)
    monkeypatch.delenv("ASISTEN_LJK_DATA", raising=False)
    monkeypatch.setenv("ASISTEN_LJK_PORTABEL", str(tmp_path))
    p = Pengaturan()
    assert folder_konfigurasi() == tmp_path / "data_portabel" / "konfigurasi"
    assert p.folder_data == tmp_path / "data_portabel" / "Data_LJK"
    assert p.identitas["kelas"] == ""
    assert p.identitas["sekolah"] == ""
    assert p.ai["penyedia"] == "none"



