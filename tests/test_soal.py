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


def test_offline_camscanner_multi_bagian_dan_ocr_quirks():
    """Uji struktur naskah hasil OCR CamScanner: 2 bagian isian terpisah, salah baca angka OCR, & kata 'melengkapi' di soal PG."""
    teks_ocr = (
        "Mata Pelajaran B. Indonesia Semester : I (Satu)\n"
        "I. Isilah dengan jawaban yang paling tepat!\n"
        "I. Siapa tokoh utama cerita tersebut?\n"
        "2. Mengapa burung pipit menyimpan biji?\n"
        "3. Kenapa kancil meminta maaf?\n"
        "4. Apa pesan moral cerita itu?\n"
        "5. Bagaimana watak kancil di akhir cerita?\n"
        "11. Berilah tanda silang (X) pada huruf A, B, C atau D, pada jawaban yang benar!\n"
        "6. Perubahan iklim terjadi karena ...\n"
        "A. menanam pohon  B. hemat air  C. bahan bakar fosil  D. pilah sampah\n"
        "7. Efek rumah kaca disebabkan oleh ...\n"
        "8. Dampak pemanasan global adalah ...\n"
        "9. Bagian teks eksplanasi disebut ...\n"
        "IO. Perhatikan pernyataan berikut!\n"
        "(1) Suhu bumi meningkat.\n"
        "(2) Bahan bakar fosil dibakar.\n"
        "I I. Deretan penjelas sebaiknya berisi ...\n"
        "12. Kata hubung sebab-akibat adalah ...\n"
        "13. Kata hubung yang tepat untuk melengkapi kalimat di atas adalah ...\n"
        "A. sehingga  B. tapi  C. kemudian  D. akhirnya\n"
        "14. Kalimat yang menggunakan kata penghubung urutan adalah ...\n"
        "15. Kata yang mengandung konsonan rangkap adalah ...\n"
        "Dipindai dengan CamScanner\n"
        "Ill. Isilah titik-titik pada soal-soal di bawah ini dengan jawaban yang tepat!\n"
        "16. Teks yang menjelaskan fenomena disebut ...\n"
        "17. Latar belakang gambar tersebut adalah ...\n"
        "18. Andi ingin membeli sepeda ... uangnya belum cukup.\n"
        "IV. Jawablah soal-soal di bawah ini secara jelas dan lengkap!\n"
        "19. Tuliskan tiga struktur teks eksplanasi!\n"
        "20. Jelaskan pesan moral cerita tersebut!\n"
    )
    hasil = analisis_soal_offline(teks_ocr, sumber_ocr=True)
    assert hasil.mapel == "B. Indonesia"
    assert hasil.susunan == {
        "pg": 10, "isian": 8, "uraian": 2, "opsi": "ABCD",
        "bagian": [
            {"jenis": "isian", "jumlah": 5},
            {"jenis": "pg", "jumlah": 10},
            {"jenis": "isian", "jumlah": 3},
            {"jenis": "uraian", "jumlah": 2},
        ],
    }

    # Kasus Pancasila: judul Isian salah baca OCR ("B. Isilnh Titik-Titik") & Uraian salah cetak nomor 23..27 setelah 30
    teks_pancasila = (
        "Mata Pelajaran : Pancasila Kelas : Enam (VI)\n"
        "A. Pilihan Ganda\n"
        "1. Soal PG satu ...\n"
        "A. satu  B. dua  C. tiga  D. empat\n"
        "2. Soal PG dua ...\n"
        "B. Isilnh Titik-Titik\n"
        "3. Soal isian satu ...\n"
        "4. Soal isian dua ...\n"
        "5. Soal isian tiga ...\n"
        "C. Uraian\n"
        "Jawablah pertanyaan berikut dengan jelas dan lengkap!\n"
        "23. Sebutkan dua contoh sikap terpuji di lingkungan sekolah!\n"
        "24. Apa yang dimaksud dengan norma, hak, dan kewajiban?\n"
        "25. Sebutkan 4 jenis norma yang berlaku di masyarakat!\n"
    )
    hasil_p = analisis_soal_offline(teks_pancasila, sumber_ocr=True)
    assert hasil_p.mapel == "Pancasila"
    assert hasil_p.susunan == {"pg": 2, "isian": 3, "uraian": 3, "opsi": "ABCD"}

    # Kasus PJOK/Matematika: judul Isian "Jawablah titik — titik" & spasi hilang sesudah nomor ("6.12 meter")
    teks_mtk = (
        "Mata Pelajaran Matematika Kelas III (Tiga)\n"
        "I. Berilah tanda Silang (X) pada huruf A, B, atau C!\n"
        "1. 2 x 3 = ...\n"
        "A. 5  B. 6  C. 7\n"
        "2. 15 : 3 = ...\n"
        "II. Jawablah titik — titik di bawah ini dengan benar!\n"
        "3. Hasil 3 x 5 adalah ...\n"
        "4.2x4 = ...\n"
        "5.15.000 m = ... km\n"
        "III. Jawablah pertanyaan di bawah ini dengan benar!\n"
        "6. Tuliskan 2 alat ukur panjang!\n"
    )
    hasil_m = analisis_soal_offline(teks_mtk, sumber_ocr=True)
    assert hasil_m.mapel == "Matematika"
    assert hasil_m.susunan == {"pg": 2, "isian": 3, "uraian": 1, "opsi": "ABC"}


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


def test_format_lama_coret_isian_dan_skor_uraian_pensil():
    """Uji deteksi coretan pensil isian & coret/angka 1/angka 2 uraian pada LJK 4-sudut."""
    import cv2
    import numpy as np
    from asisten_ljk import baca

    L = baca.layout_empat_sudut()
    w_px, h_px = baca.ukuran_kanvas()
    S = baca.SKALA

    # Halaman 1: cetak nomor 16..25, coret pensil tipis (abu 175) pada nomor 16, 19, 21, 23
    h1_img = np.full((h_px, w_px), 252, dtype=np.uint8)
    for no, el in L["halaman"]["1"]["isian"].items():
        kx, ky, kw, kh = el["kotak"]
        cv2.rectangle(h1_img, (int(kx * S), int(ky * S)), (int((kx + kw) * S), int((ky + kh) * S)), 40, 2)
        cv2.putText(h1_img, f"{no}.", (int((kx - 24) * S), int((ky + 20) * S)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.72, 35, 2, cv2.LINE_AA)
        if no in {"16", "19", "21", "23"}:
            # Coretan miring pensil tipis melewati nomor soal
            cv2.line(h1_img, (int((kx - 26) * S), int((ky + 30) * S)),
                     (int((kx - 10) * S), int((ky + 4) * S)), 175, 2, cv2.LINE_AA)
    b1 = baca.baca_isi_halaman_lama(h1_img, L["halaman"]["1"])
    for no in [str(i) for i in range(16, 26)]:
        st = baca.status_coret(b1["isian"][no]["coret"])
        if no in {"16", "19", "21", "23"}:
            assert st == "dicoret", f"Isian {no} seharusnya dicoret, dapat {b1['isian'][no]}"
        else:
            assert st == "tidak", f"Isian {no} seharusnya bersih, dapat {b1['isian'][no]}"

    # Halaman 2: cetak nomor 26..30: 26=bersih, 27=coret (/), 28=angka 1, 29=angka 2, 30=coret (/)
    h2_img = np.full((h_px, w_px), 252, dtype=np.uint8)
    for no, el in L["halaman"]["2"]["uraian"].items():
        kx, ky, kw, kh = el["kotak"]
        cv2.rectangle(h2_img, (int(kx * S), int(ky * S)), (int((kx + kw) * S), int((ky + kh) * S)), 40, 2)
        cv2.putText(h2_img, f"{no}.", (int(42 * S), int((ky + 20) * S)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.72, 35, 2, cv2.LINE_AA)
        if no in {"27", "30"}:
            # Garis coret pensil miring (/)
            cv2.line(h2_img, (int(36 * S), int((ky + 28) * S)),
                     (int(64 * S), int((ky + 6) * S)), 170, 3, cv2.LINE_AA)
        elif no == "28":
            # Angka 1 vertikal di bawah nomor
            cv2.line(h2_img, (int(50 * S), int((ky + 30) * S)),
                     (int(48 * S), int((ky + 48) * S)), 165, 3, cv2.LINE_AA)
        elif no == "29":
            # Angka 2 melengkung di bawah nomor
            pts = np.array([
                [42, ky + 34], [47, ky + 29], [54, ky + 30], [56, ky + 35],
                [50, ky + 42], [42, ky + 48], [58, ky + 48],
            ], dtype=np.float32) * S
            cv2.polylines(h2_img, [pts.astype(np.int32)], False, 165, 3, cv2.LINE_AA)

    b2 = baca.baca_isi_halaman_lama(h2_img, L["halaman"]["2"])
    # 26: kosong (tanpa koreksi)
    assert baca.status_coret(b2["uraian"]["26"]["coret"]) == "tidak"
    assert baca.pilih_kotak(b2["uraian"]["26"]["skor_kotak"])[1] == "kosong"
    # 27 & 30: coret -> 0
    for no in ("27", "30"):
        assert baca.status_coret(b2["uraian"][no]["coret"]) == "dicoret", b2["uraian"][no]
        assert baca.pilih_kotak(b2["uraian"][no]["skor_kotak"])[1] == "kosong"
    # 28: angka 1
    assert baca.status_coret(b2["uraian"]["28"]["coret"]) == "tidak", b2["uraian"]["28"]
    assert baca.pilih_kotak(b2["uraian"]["28"]["skor_kotak"]) == ("1", "ok")
    # 29: angka 2
    assert baca.status_coret(b2["uraian"]["29"]["coret"]) == "tidak", b2["uraian"]["29"]
    assert baca.pilih_kotak(b2["uraian"]["29"]["skor_kotak"]) == ("2", "ok")


def test_format_empat_sudut_20_pg_dan_bulatan_bw():
    """Uji layout dinamis 20 PG (mis. Bahasa Indonesia) dan pembacaan bulatan scan B&W."""
    from asisten_ljk import baca

    L20 = baca.layout_empat_sudut({"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"})
    h1 = L20["halaman"]["1"]
    h2 = L20["halaman"]["2"]
    assert len(h1["pg"]) == 20
    assert "16" in h1["pg"] and "20" in h1["pg"]
    # 20 PG -> 7 baris per kolom: soal 1..7 kol 0, 8..14 kol 1, 15..20 kol 2
    assert h1["pg"]["7"]["A"][0] == h1["pg"]["1"]["A"][0]
    assert h1["pg"]["8"]["A"][0] > h1["pg"]["7"]["A"][0]
    assert h1["pg"]["15"]["A"][0] > h1["pg"]["8"]["A"][0]
    # Isian bergeser ke nomor 21..30 dan turun ke y ~517 pt
    assert list(h1["isian"].keys()) == [str(i) for i in range(21, 31)]
    assert h1["isian"]["21"]["kotak"][1] > 510.0
    # Uraian bernomor 31..35
    assert list(h2["uraian"].keys()) == [str(i) for i in range(31, 36)]

    # Scan B&W (latar huruf/angka tercetak di bulatan kosong ~0.17..0.20)
    assert baca._pilih_bulatan_lama({"A": 0.17, "B": 0.19, "C": 0.18, "D": 0.91}) == ("D", "ok")
    assert baca._pilih_bulatan_lama({"A": 0.18, "B": 0.19, "C": 0.17, "D": 0.19}) == ("", "kosong")
    assert baca._pilih_bulatan_lama({"A": 0.89, "B": 0.18, "C": 0.17, "D": 0.86}) == ("A", "ganda")
    assert baca._pilih_bulatan_lama({"A": 0.85, "B": 0.26, "C": 0.06, "D": 0.05}) == ("A", "ragu")
    assert baca._pilih_bulatan_lama({"A": 0.05, "B": 0.13, "C": 0.05, "D": 0.06}) == ("B", "ragu")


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


def test_urutan_ljk_sesuai_soal_dan_nilai_end_to_end(tmp_path):
    """LJK mengikuti urutan bagian asli naskah (Isian 1-5 -> PG 6-25 -> Isian 26-35 -> Uraian 36-40)
    mulai dari pembuatan PDF, pembacaan OMR scan B&W, penilaian, hingga ekspor Excel."""
    import cv2
    from openpyxl import load_workbook
    from asisten_ljk import baca, lembar, sintetis as si
    from asisten_ljk.data import Ujian
    from asisten_ljk.excel import buat_rekap
    from asisten_ljk.konfigurasi import Pengaturan, folder_kelas, siapkan_folder_utama
    from asisten_ljk.nilai import hitung
    from asisten_ljk.proses import Penilai

    sus = {
        "pg": 20, "isian": 15, "uraian": 5, "opsi": "ABCD",
        "bagian": [
            {"jenis": "isian", "jumlah": 5},
            {"jenis": "pg", "jumlah": 20},
            {"jenis": "isian", "jumlah": 10},
            {"jenis": "uraian", "jumlah": 5},
        ],
    }
    no = lembar.nomor_soal(sus)
    assert no["isian"] == list(range(1, 6)) + list(range(26, 36))
    assert no["pg"] == list(range(6, 26))
    assert no["uraian"] == list(range(36, 41))
    assert lembar.format_rentang_nomor(no["isian"]) == "1–5, 26–35"
    assert lembar.format_rentang_nomor(no["pg"]) == "6–25"

    peng = Pengaturan(tmp_path / "cfg.json")
    peng.data["folder_data"] = str(tmp_path / "data")
    peng.identitas.update({
        "sekolah": "SDN Cibitung 01", "asesmen": "Asesmen Sumatif Akhir Semester",
        "singkatan_asesmen": "ASAS", "tahun_pelajaran": "2026/2027",
        "semester": "Ganjil", "kelas": "VI",
    })
    siapkan_folder_utama(peng)
    u = Ujian.buat(folder_kelas(peng), "B. Indonesia", peng.identitas)
    versi, path_pdf, _ = u.simpan_lembar_jawab(sus, peng.identitas)
    assert path_pdf.exists()
    L = u.layout(versi)
    assert len(L["halaman"]) == 2
    assert list(L["halaman"]["1"]["pg"].keys()) == [str(n) for n in range(6, 26)]
    assert list(L["halaman"]["1"]["isian"].keys()) == [str(n) for n in range(1, 6)] + [str(n) for n in range(26, 36)]
    assert list(L["halaman"]["2"]["uraian"].keys()) == [str(n) for n in range(36, 41)]

    kunci_pg = {str(n): "ABCD"[(n - 6) % 4] for n in no["pg"]}
    u.simpan_kunci({
        "pg": kunci_pg,
        "isian": {str(n): f"j{n}" for n in no["isian"]},
        "uraian": {str(n): f"p{n}" for n in no["uraian"]},
    })

    pages = si.render_pdf(u.pdf(versi), 300)
    isi = si.IsiSiswa(
        absen=12,
        pg={n: kunci_pg[str(n)] for n in no["pg"]},
        isian={n: "jawab" for n in no["isian"]},
        uraian={n: "uraian siswa" for n in no["uraian"]},
        coret={2, 28, 38},
        skor_guru={36: 2, 37: 2, 39: 1, 40: 2},
    )
    scan_dir = tmp_path / "scan"
    scan_dir.mkdir()
    berkas = []
    for h_i in (1, 2):
        g = si.isi_halaman(pages[h_i - 1], L["halaman"][str(h_i)], isi, 300, tinta_guru=110, seed=20 + h_i)
        sc = si.pindai(g, 300, si.Cacat(dpi=200, sudut=1.0), seed=20 + h_i)
        _, sc_bw = cv2.threshold(sc, 210, 255, cv2.THRESH_BINARY)
        p_img = scan_dir / f"s12_h{h_i}.jpg"
        baca.simpan_jpg(p_img, sc_bw, 92)
        berkas.append(p_img)

    p = Penilai(peng)
    imp = p.impor(berkas)
    assert imp.terbaca == 2, imp.pesan
    rk = hitung(u)
    assert not rk.cek, rk.cek
    hs = rk.siswa[12]
    assert all(hs.pg[n]["status"] == "ok" and hs.pg[n]["nilai"] == 1 for n in no["pg"])
    assert sum(hs.isian[n]["nilai"] for n in no["isian"]) == 13
    assert hs.uraian[38]["level"] == 0 and hs.uraian[39]["level"] == 1 and hs.uraian[36]["level"] == 2

    xlsx = buat_rekap(u, {12: "Siti Aminah"})
    wb = load_workbook(xlsx, data_only=False)
    wd = wb["Detail jawaban"]
    headers = [wd.cell(4, c).value for c in range(1, wd.max_column + 1)]
    assert "PG 6" in headers and "PG 25" in headers
    assert "Isian 1" in headers and "Isian 5" in headers and "Isian 26" in headers and "Isian 35" in headers
    assert "Uraian 36" in headers and "Uraian 40" in headers
    wb.close()
    p.tutup()
    u.tutup()


def test_infer_bagian_dari_ai_tanpa_field_bagian():
    """Bila AI tidak mengirim field 'bagian', urutan bagian tetap disimpulkan dari nomor 'no'."""
    from asisten_ljk.soal import _infer_bagian_dari_ai

    d = {
        "isian": [{"no": i, "kunci": f"is{i}"} for i in (1, 2, 3, 4, 5, 26, 27, 28, 29, 30)],
        "pg": [{"no": i, "kunci": "A"} for i in range(6, 26)],
        "uraian": [{"no": i, "kunci": f"ur{i}"} for i in range(31, 36)],
    }
    bag = _infer_bagian_dari_ai(d, 20, 10, 5)
    assert bag == [
        {"jenis": "isian", "jumlah": 5},
        {"jenis": "pg", "jumlah": 20},
        {"jenis": "isian", "jumlah": 5},
        {"jenis": "uraian", "jumlah": 5},
    ]


def test_hibrida_ocr_ai_pulihkan_bagian_terlewat_dan_prompt():
    """Saat AI ringan (mis. flash-lite) melewatkan Bagian I Isian 1-5 pada scan soal B. Indonesia,
    validasi silang OCR otomatis memulihkan urutan lengkap dan menempatkan kunci Isian AI di No. 26-35."""
    import json
    import numpy as np
    from asisten_ljk.soal import analisis_soal_ai, analisis_soal_offline

    # Bangun hasil OCR awal: Isian 1-5 -> PG 6-25 -> Isian 26-35 -> Uraian 36-40
    baris = [
        "Mata Pelajaran : B. Indonesia",
        "I. Isilah dengan jawaban yang paling tepat!",
        *[f"{i}. Pertanyaan bacaan ke-{i}?" for i in range(1, 6)],
        "II. Berilah tanda silang (X) pada huruf A, B, C, atau D!",
        *[f"{i}. Soal pilihan ganda ke-{i}\nA. a B. b C. c D. d" for i in range(6, 26)],
        "III. Isilah titik-titik pada soal di bawah ini!",
        *[f"{i}. Soal isian singkat ke-{i} ...." for i in range(26, 36)],
        "IV. Jawablah soal-soal di bawah ini secara jelas dan lengkap!",
        *[f"{i}. Soal uraian ke-{i}!" for i in range(36, 41)],
    ]
    teks_ocr = "\n".join(baris)
    pra = analisis_soal_offline(teks_ocr, sumber_ocr=True)
    assert pra.susunan["bagian"] == [
        {"jenis": "isian", "jumlah": 5},
        {"jenis": "pg", "jumlah": 20},
        {"jenis": "isian", "jumlah": 10},
        {"jenis": "uraian", "jumlah": 5},
    ]

    # 1. Kasus terburuk: AI ringan melewatkan Bagian I (hanya kirim 20 PG, 10 Isian, 5 Uraian)
    prompt_terkirim = []

    class _KlienMockMelewatkan:
        aktif = True
        info = {"nama": "Google Gemini"}
        model = "gemini-3.5-flash-lite"

        def tanya_multi(self, prompt, gambar_list):
            prompt_terkirim.append(prompt)
            return json.dumps({
                "mapel": "B. Indonesia",
                "opsi": "ABCD",
                "jumlah_pg": 20,
                "jumlah_isian": 10,
                "jumlah_uraian": 5,
                "pg": [{"no": i, "kunci": "ABCD"[(i - 1) % 4]} for i in range(1, 21)],
                "isian": [
                    {"no": 1, "kunci": "eksplanasi"},
                    *[{"no": i, "kunci": f"is_{i}"} for i in range(2, 10)],
                    {"no": 10, "kunci": "protagonis"},
                ],
                "uraian": [{"no": i, "kunci": f"Skor 2 bila tepat {i}"} for i in range(1, 6)],
            })

    img_dummy = [np.full((100, 100), 255, dtype=np.uint8)]
    h1 = analisis_soal_ai(teks_ocr, img_dummy, _KlienMockMelewatkan(), pra_offline=pra)
    assert "PETUNJUK STRUKTUR TERDETEKSI OCR LOKAL" in prompt_terkirim[0]
    assert "Bagian 1: ISIAN (No. 1-5, 5 soal)" in prompt_terkirim[0]
    assert h1.susunan == {
        "pg": 20, "isian": 15, "uraian": 5, "opsi": "ABCD",
        "bagian": [
            {"jenis": "isian", "jumlah": 5},
            {"jenis": "pg", "jumlah": 20},
            {"jenis": "isian", "jumlah": 10},
            {"jenis": "uraian", "jumlah": 5},
        ],
    }
    # Kunci Bagian I (No. 1-5) kosong, sementara 10 kunci AI tepat di No. 26-35!
    assert [h1.kunci["isian"][str(i)] for i in range(1, 6)] == ["", "", "", "", ""]
    assert h1.kunci["isian"]["26"] == "eksplanasi"
    assert h1.kunci["isian"]["35"] == "protagonis"
    assert list(h1.kunci["pg"].keys()) == [str(i) for i in range(6, 26)]
    assert list(h1.kunci["uraian"].keys()) == [str(i) for i in range(36, 41)]
    assert any("lintas-cek OCR" in c for c in h1.catatan)

    # 2. Kasus normal: AI mengembalikan semua 40 kunci tapi lupa field 'bagian' -> urutan OCR tetap dipakai
    class _KlienMockLengkapTanpaBagian:
        aktif = True
        info = {"nama": "Google Gemini"}
        model = "gemini-3.5-flash-lite"

        def tanya_multi(self, prompt, gambar_list):
            return json.dumps({
                "mapel": "B. Indonesia",
                "opsi": "ABCD",
                "jumlah_pg": 20,
                "jumlah_isian": 15,
                "jumlah_uraian": 5,
                "pg": [{"no": i, "kunci": "A"} for i in range(1, 21)],
                "isian": [{"no": i, "kunci": f"k{i}"} for i in range(1, 16)],
                "uraian": [{"no": i, "kunci": f"u{i}"} for i in range(1, 6)],
            })

    h2 = analisis_soal_ai(teks_ocr, img_dummy, _KlienMockLengkapTanpaBagian(), pra_offline=pra)
    assert h2.susunan["bagian"] == pra.susunan["bagian"]
    assert h2.kunci["isian"]["1"] == "k1" and h2.kunci["isian"]["5"] == "k5"
    assert h2.kunci["isian"]["26"] == "k6" and h2.kunci["isian"]["35"] == "k15"


def test_cegah_duplikat_sinonim_mapel(tmp_path):
    from asisten_ljk.data import Ujian
    from asisten_ljk.soal import HasilSoal, terapkan_hasil_soal

    fk = tmp_path / "Kelas III A"
    fk.mkdir(parents=True)
    ident = {"sekolah": "SDN 1", "kelas": "III A", "tahun_pelajaran": "2026/2027", "semester": "Ganjil"}

    u1 = Ujian.buat(fk, "B. Indonesia", ident)
    u1.simpan_lembar_jawab({"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"}, ident)
    id_awal = u1.ujian_id
    u1.tutup()

    # 1. Buat mapel baru dengan sinonim ('Bahasa Indonesia', 'B. Indo') harus ditolak agar tidak kembar
    with pytest.raises(FileExistsError, match="B. Indonesia"):
        Ujian.buat(fk, "Bahasa Indonesia", ident)
    with pytest.raises(FileExistsError, match="B. Indonesia"):
        Ujian.buat(fk, "B. Indo", ident)

    # 2. Upload soal dengan nama sinonim ('Bahasa Indonesia') otomatis memakai mapel 'B. Indonesia' yang sudah ada
    hasil = HasilSoal(
        mapel="Bahasa Indonesia",
        susunan={"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"},
        kunci={"pg": {str(i): "A" for i in range(1, 21)}, "isian": {}, "uraian": {}},
    )
    u2, _, _, _ = terapkan_hasil_soal(fk, ident, hasil)
    assert u2.folder.name == "B. Indonesia"
    assert u2.ujian_id == id_awal
    assert not (fk / "Bahasa Indonesia").exists()
    u2.tutup()


def test_format_empat_sudut_tepi_bawah_terpotong_tidak_geser_pg():
    """Saat tepi bawah LJK 4-sudut terpotong (BL kepotong setengah & BR hilang, atau keduanya hilang),
    pelurusan tetap presisi tanpa melencengkan baris PG."""
    import io
    import cv2
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode import qr as rl_qr
    from reportlab.graphics.shapes import Drawing
    from asisten_ljk import baca, sintetis
    from asisten_ljk.lembar import H, W

    sus = {"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"}
    lay = baca.layout_empat_sudut(sus)
    l_h1 = lay["halaman"]["1"]

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setFillColorRGB(0, 0, 0)
    for cx, cy in ((20.0, 17.0), (W - 20.0, 17.0), (W - 20.0, H - 17.0), (20.0, H - 17.0)):
        c.rect(cx - 7.0, H - cy - 7.0, 14.0, 14.0, fill=1, stroke=0)
    w_qr = rl_qr.QrCodeWidget("ASAS-INDONESIA-K3|KOSONG|1")
    b_qr = w_qr.getBounds()
    sz = 64.0
    dw = Drawing(sz, sz, transform=[sz / (b_qr[2] - b_qr[0]), 0, 0, sz / (b_qr[3] - b_qr[1]), 0, 0])
    dw.add(w_qr)
    renderPDF.draw(dw, c, 522.0 - sz / 2.0, H - 62.7 - sz / 2.0)
    c.save()

    dasar = sintetis.render_pdf(buf.getvalue(), int(72 * baca.SKALA))[0]
    h, w = dasar.shape[:2]
    s = w / W
    jwb = {i: "ABCD"[(i * 3) % 4] for i in range(1, 21)}
    for bag, val_d in (("puluhan", "0"), ("satuan", "8")):
        for d, rect in l_h1["absen"][bag].items():
            cx, cy = int(round((rect[0] + rect[2] / 2) * s)), int(round((rect[1] + rect[2] / 2) * s))
            rad = int(round(rect[2] * 0.45 * s))
            cv2.circle(dasar, (cx, cy), rad, 0, 2)
            if d == val_d:
                cv2.circle(dasar, (cx, cy), int(rad * 0.78), 25, -1)
    for no_s, kotak in l_h1["pg"].items():
        for h_opt, rect in kotak.items():
            cx, cy = int(round((rect[0] + rect[2] / 2) * s)), int(round((rect[1] + rect[2] / 2) * s))
            rad = int(round(rect[2] * 0.45 * s))
            cv2.circle(dasar, (cx, cy), rad, 0, 2)
            if jwb[int(no_s)] == h_opt:
                cv2.circle(dasar, (cx, cy), int(rad * 0.78), 25, -1)

    # Putar 2.2 derajat agar menyerupai kertas miring pemindai
    M_rot = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), 2.2, 0.96)
    miring = cv2.warpAffine(dasar, M_rot, (w, h), borderValue=255)

    # Kasus 1: BL terpotong setengah di tepi bawah & BR hilang sama sekali
    kasus1 = miring.copy()
    kasus1[int(h * 0.90):, int(w * 0.80):] = 255
    # Kasus 2: Kedua sudut bawah (BL & BR) hilang sama sekali -> hanya TL + TR + QR
    kasus2 = miring.copy()
    kasus2[int(h * 0.88):, :] = 255

    for label_k, g_uji in (("BL_terpotong_BR_hilang", kasus1), ("hanya_TL_TR", kasus2)):
        k = baca.kenali(g_uji)
        assert k.berhasil and k.format_lama, f"Gagal kenali pada {label_k}"
        res = baca.baca_isi_halaman_lama(k.lurus, l_h1, "ABCD")
        assert res["no_absen"] == 8 and res["absen_status"] == "ok", (label_k, res["no_absen"], res["absen_status"])
        for no_i in range(1, 21):
            assert res["pg"][str(no_i)]["jawab"] == jwb[no_i], (label_k, no_i, res["pg"][str(no_i)])
            assert res["pg"][str(no_i)]["status"] == "ok", (label_k, no_i, res["pg"][str(no_i)])


def _tulis(p: Path, isi: str = "x") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(isi, encoding="utf-8")
    return p


def test_kelompokkan_folder_soal_banyak_mapel(tmp_path):
    from asisten_ljk.soal import kelompokkan_folder_soal, nama_mapel_dari_folder, pilih_nama_mapel

    akar = tmp_path / "Kelas 3 A"
    # Pola folder guru: subfolder per mapel, soal di folder 'Soal'/'Scan Soal', jawaban dilewati
    _tulis(akar / "10. B Inggris" / "soal.txt")
    _tulis(akar / "2. PPKn" / "Scan soal" / "2.jpg")
    _tulis(akar / "2. PPKn" / "Scan soal" / "10.jpg")
    _tulis(akar / "2. PPKn" / "Scan soal" / "1.jpg")
    _tulis(akar / "4. B Indo" / "Scan Soal" / "1.pdf")
    _tulis(akar / "4. B Indo" / "Scan jawaban" / "PG" / "Scan_001.jpg")
    _tulis(akar / "7. Matematika" / "Soal" / "hal1.png")
    _tulis(akar / "7. Matematika" / "Lembar jawab" / "Esai" / "a.jpg")
    _tulis(akar / "7. Matematika" / "catatan.xlsx")
    (akar / "1. PAI").mkdir(parents=True)  # belum ada soal -> dilewati
    _tulis(akar / "Lembar Jawaban" / "buat_lembar_jawab.txt")  # folder jawaban di induk -> dilewati

    kel = kelompokkan_folder_soal(akar)
    assert [n for n, _ in kel] == ["PPKn", "B Indo", "Matematika", "B Inggris"]
    assert [p.name for p in kel[0][1]] == ["1.jpg", "2.jpg", "10.jpg"]  # urut alami
    assert [p.name for p in kel[1][1]] == ["1.pdf"]
    assert [p.name for p in kel[2][1]] == ["hal1.png"]

    # Memilih folder 1 mapel langsung -> 1 kelompok bernama folder itu
    assert kelompokkan_folder_soal(akar / "4. B Indo") == [("B Indo", [akar / "4. B Indo" / "Scan Soal" / "1.pdf"])]
    # Folder tanpa subfolder, berkas soal langsung di dalamnya
    assert kelompokkan_folder_soal(akar / "10. B Inggris") == [("B Inggris", [akar / "10. B Inggris" / "soal.txt"])]
    assert kelompokkan_folder_soal(akar / "1. PAI") == []

    assert nama_mapel_dari_folder("4. B Indo") == "B Indo"
    assert nama_mapel_dari_folder("Matematika") == "Matematika"
    # Nama dari naskah dipakai hanya bila sinonim dengan nama folder
    assert pilih_nama_mapel("B Indo", "Bahasa Indonesia") == "Bahasa Indonesia"
    assert pilih_nama_mapel("B Sund", "Bahasa Sunda") == "Bahasa Sunda"
    assert pilih_nama_mapel("PPKn", "Matematika") == "PPKn"
    assert pilih_nama_mapel("IPAS", "") == "IPAS"


def test_offline_soal_bernomor_diawali_kata_judul_bagian_tetap_terhitung():
    from asisten_ljk.soal import analisis_soal_offline

    def naskah(baris_isian: list[str], judul_isian: str = "II. Isian Singkat") -> str:
        b = ["Mata Pelajaran: Matematika", "I. Pilihan Ganda"]
        for n in range(1, 11):
            b += [f"{n}. Pertanyaan nomor {n} adalah ...", "A. satu B. dua C. tiga D. empat"]
        b.append(judul_isian)
        b += baris_isian
        b += ["III. Uraian", "16. Jelaskan jawaban nomor 16!", "17. Jelaskan jawaban nomor 17!"]
        return "\n".join(b)

    # Soal nomor 11 diawali "Isilah titik-titik" / "Lengkapilah" bukan judul bagian
    isian = [f"{n}. Isilah titik-titik nomor {n} ..." for n in range(11, 16)]
    h = analisis_soal_offline(naskah(isian))
    assert (h.susunan["pg"], h.susunan["isian"], h.susunan["uraian"]) == (10, 5, 2)
    isian = ["11. Lengkapilah kalimat berikut: ibu kota Indonesia adalah ...."] + \
            [f"{n}. Hasil dari {n} ditambah 2 adalah ...." for n in range(12, 16)]
    h = analisis_soal_offline(naskah(isian))
    assert (h.susunan["pg"], h.susunan["isian"], h.susunan["uraian"]) == (10, 5, 2)

    # Soal nomor 1 diawali kata judul (penomoran tiap bagian mulai dari 1)
    teks = "\n".join([
        "I. Pilihan Ganda", "1. Pertanyaan satu ...", "A. a B. b C. c D. d", "2. Pertanyaan dua ...", "A. a B. b C. c D. d",
        "II. Isian Singkat", "1. Lengkapilah kalimat berikut dengan tepat ....", "2. Ibu kota Jawa Barat adalah ....",
        "III. Uraian", "1. Jelaskan manfaat air!",
    ])
    h = analisis_soal_offline(teks)
    assert (h.susunan["pg"], h.susunan["isian"], h.susunan["uraian"]) == (2, 2, 1)

    # Judul "II." yang terbaca OCR sebagai "11." tetap dikenali sebagai judul bagian
    isian = [f"{n}. Hasil dari {n} ditambah 2 adalah ...." for n in range(11, 16)]
    h = analisis_soal_offline(naskah(isian, judul_isian="11. Isilah titik-titik di bawah ini dengan benar!"))
    assert (h.susunan["pg"], h.susunan["isian"], h.susunan["uraian"]) == (10, 5, 2)
