"""Rekap Excel, selalu dibuat ulang dari data_ujian.db.

Lembar: Rekap, Detail jawaban, Analisis soal, Pengaturan, Perlu dicek,
Catatan validasi. Skor memakai rumus yang merujuk ke lembar Pengaturan,
jadi guru masih bisa mengubah bobot atau KKTP di Excel.
"""
from __future__ import annotations

import io
from pathlib import Path

import cv2
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as kol

from . import NAMA_APLIKASI, baca
from .konfigurasi import aman
from .nilai import MODE, hitung
from .lembar import nomor_soal

BIRU = PatternFill("solid", fgColor="1D4ED8")
BIRU_MUDA = PatternFill("solid", fgColor="DBEAFE")
KUNING = PatternFill("solid", fgColor="FEF3C7")
ABU = PatternFill("solid", fgColor="F1F5F9")
MERAH_TEKS = Font(color="B91C1C")
TEBAL = Font(bold=True)
PUTIH_TEBAL = Font(bold=True, color="FFFFFF")
TIPIS = Side(style="thin", color="CBD2DC")
GARIS = Border(left=TIPIS, right=TIPIS, top=TIPIS, bottom=TIPIS)
TENGAH = Alignment(horizontal="center", vertical="center", wrap_text=True)


def nama_berkas_rekap(u) -> str:
    return f"Rekap_{aman(u.mapel).replace(' ', '')}_{aman(u.meta('kelas', '')).replace(' ', '')}.xlsx"


def _judul(ws, sel, teks, ukuran=14):
    ws[sel] = teks
    ws[sel].font = Font(bold=True, size=ukuran)


def _kepala_tabel(ws, baris, judul):
    for j, t in enumerate(judul, start=1):
        c = ws.cell(baris, j, t)
        c.font = PUTIH_TEBAL
        c.fill = BIRU
        c.alignment = TENGAH
        c.border = GARIS


def buat_rekap(u, nama_siswa: dict[int, str], tujuan: Path | None = None) -> Path:
    rk = hitung(u)
    ident = u.identitas()
    sus = rk.susunan
    no = nomor_soal(sus)
    mode_pg = rk.mode == "pg"
    wb = Workbook()

    # ---------------- Pengaturan ----------------
    wp = wb.active
    wp.title = "Pengaturan"
    _judul(wp, "A1", "Pengaturan penilaian")
    wp["A2"] = "Sel biru boleh diubah guru; semua nilai di Rekap ikut menyesuaikan."
    _kepala_tabel(wp, 3, ["Pengaturan", "Nilai", "Keterangan"])
    b = rk.bobot
    isi = [
        ("Bobot per soal PG", b["pg"], f"{sus['pg']} soal × {b['pg']}"),
        ("Skor isian per nomor benar", b["isian"], f"{sus['isian']} nomor × {b['isian']}"),
        ("Pengali skor uraian (0/1/2)", b["uraian"], f"{sus['uraian']} nomor × 2 × {b['uraian']}"),
        ("KKTP (nilai minimal tuntas)", 70, "Kriteria ketercapaian tujuan pembelajaran"),
    ]
    for i, (a, v, k) in enumerate(isi, start=4):
        wp.cell(i, 1, a)
        c = wp.cell(i, 2, v)
        c.fill = BIRU_MUDA
        wp.cell(i, 3, k)
    _kepala_tabel(wp, 9, ["Skor maksimum", "Nilai", ""])
    wp["A10"], wp["B10"] = "PG", f"={sus['pg']}*B4"
    wp["A11"], wp["B11"] = "Isian", 0 if mode_pg else f"={sus['isian']}*B5"
    wp["A12"], wp["B12"] = "Uraian", 0 if mode_pg else f"={sus['uraian']}*2*B6"
    wp["A13"], wp["B13"] = "Total", "=SUM(B10:B12)"
    wp["A15"] = f"Mode penilaian: {MODE.get(rk.mode, rk.mode)}"
    wp.column_dimensions["A"].width = 32
    wp.column_dimensions["B"].width = 12
    wp.column_dimensions["C"].width = 44

    # ---------------- Detail jawaban ----------------
    wd = wb.create_sheet("Detail jawaban")
    _judul(wd, "A1", f"Detail jawaban per siswa · {u.mapel} · Kelas {ident.get('kelas', '')}", 13)
    wd["A2"] = ("PG: huruf yang disilang siswa (merah = salah). Isian: skor per nomor. "
                "Uraian: level 0/1/2 per nomor (coret nomor = 0). Baris KUNCI berisi kunci PG.")
    judul = ["No. Absen", "Nama Siswa"] + [f"PG {n}" for n in no["pg"]] + ["Skor PG"]
    c_pg0, c_pg1 = 3, 2 + len(no["pg"])
    c_spg = c_pg1 + 1
    if not mode_pg:
        judul += [f"Isian {n}" for n in no["isian"]] + ["Skor Isian"]
        judul += [f"Uraian {n}" for n in no["uraian"]] + ["Skor Uraian"]
    c_is0 = c_spg + 1
    c_is1 = c_is0 + len(no["isian"]) - 1
    c_sis = c_is1 + 1
    c_ur0 = c_sis + 1
    c_ur1 = c_ur0 + len(no["uraian"]) - 1
    c_sur = c_ur1 + 1
    _kepala_tabel(wd, 4, judul)
    kunci = u.kunci()
    wd.cell(5, 1, "KUNCI").font = TEBAL
    wd.cell(5, 2, "Kunci jawaban").font = TEBAL
    for j, n in enumerate(no["pg"]):
        c = wd.cell(5, c_pg0 + j, (kunci.get("pg", {}).get(str(n)) or "").upper())
        c.fill, c.font, c.alignment = KUNING, TEBAL, TENGAH
    if not mode_pg:
        for j, n in enumerate(no["isian"]):
            c = wd.cell(5, c_is0 + j, kunci.get("isian", {}).get(str(n), ""))
            c.fill, c.alignment = KUNING, TENGAH

    semua_absen = sorted(set(nama_siswa) | set(rk.siswa))
    baris_siswa = {}
    r = 6
    for absen in semua_absen:
        hs = rk.siswa.get(absen)
        wd.cell(r, 1, f"{absen:02d}")
        wd.cell(r, 2, nama_siswa.get(absen, ""))
        baris_siswa[absen] = r
        if hs and hs.skor.get("total") is not None:
            for j, n in enumerate(no["pg"]):
                p = hs.pg.get(n, {})
                k = (kunci.get("pg", {}).get(str(n)) or "").upper()
                huruf = p.get("jawab", "").rstrip("?")
                if p.get("status") != "ok" and p.get("nilai") == 1:
                    huruf = huruf if huruf and huruf in k else (k[:1] or huruf)
                elif p.get("status") != "ok":
                    huruf = huruf.lower() if huruf else "-"
                c = wd.cell(r, c_pg0 + j, huruf)
                c.alignment = TENGAH
                if p.get("status") != "ok":
                    c.comment = Comment(f"Dibaca: {p.get('status')}; keputusan: {p.get('nilai')}", NAMA_APLIKASI)
                if not (huruf and huruf in k):
                    c.font = MERAH_TEKS
            rng = f"{kol(c_pg0)}{r}:{kol(c_pg1)}{r}"
            krng = f"{kol(c_pg0)}$5:{kol(c_pg1)}$5"
            # FIND (peka huruf besar/kecil): huruf kecil = jawaban ragu yang diputuskan salah, tidak boleh cocok kunci.
            wd.cell(r, c_spg, f'=SUMPRODUCT(({rng}<>"")*({rng}<>"-")*ISNUMBER(FIND({rng},{krng})))*Pengaturan!$B$4'
                    if no["pg"] else 0)
            if not mode_pg:
                for j, n in enumerate(no["isian"]):
                    v = hs.isian.get(n, {}).get("nilai")
                    c = wd.cell(r, c_is0 + j, None if v is None else round(v * b["isian"], 2))
                    c.alignment = TENGAH
                    if hs.isian.get(n, {}).get("teks"):
                        c.comment = Comment(f"Dibaca AI: {hs.isian[n]['teks']}", NAMA_APLIKASI)
                wd.cell(r, c_sis, f"=SUM({kol(c_is0)}{r}:{kol(c_is1)}{r})" if no["isian"] else 0)
                for j, n in enumerate(no["uraian"]):
                    v = hs.uraian.get(n, {}).get("level")
                    c = wd.cell(r, c_ur0 + j, v)
                    c.alignment = TENGAH
                wd.cell(r, c_sur, f"=SUM({kol(c_ur0)}{r}:{kol(c_ur1)}{r})*Pengaturan!$B$6" if no["uraian"] else 0)
        r += 1
    akhir = max(6, r - 1)
    wd.freeze_panes = "C6"
    wd.column_dimensions["B"].width = 26
    for j in range(3, len(judul) + 1):
        wd.column_dimensions[kol(j)].width = 7.5

    # ---------------- Rekap ----------------
    wr = wb.create_sheet("Rekap", 0)
    _judul(wr, "A1", "REKAP NILAI", 15)
    info = [("Nama Sekolah", ident.get("sekolah")), ("Nama Asesmen", ident.get("asesmen")),
            ("Tahun Pelajaran", f"{ident.get('tahun_pelajaran', '')} {ident.get('semester', '')}".strip()),
            ("Kelas", ident.get("kelas")), ("Mata Pelajaran", u.mapel), ("Nama Guru", ident.get("guru")),
            ("NIP", ident.get("nip") or "-")]
    for i, (a, v) in enumerate(info, start=2):
        wr.cell(i, 1, a)
        wr.cell(i, 3, f": {v or ''}")
    hdr = 11
    judul_r = ["No", "No. Absen", "Nama Siswa", "PG", "Isian", "Uraian", "Nilai Akhir", "Keterangan", "Catatan"]
    _kepala_tabel(wr, hdr, judul_r)
    wr.cell(hdr + 1, 3, "Skor maksimum").font = TEBAL
    for j, ref in enumerate(["B10", "B11", "B12", "B13"], start=4):
        wr.cell(hdr + 1, j, f"=Pengaturan!{ref}").font = TEBAL
    r = hdr + 2
    awal = r
    for i, absen in enumerate(semua_absen, start=1):
        rd = baris_siswa[absen]
        hs = rk.siswa.get(absen)
        wr.cell(r, 1, i)
        wr.cell(r, 2, f"='Detail jawaban'!A{rd}")
        wr.cell(r, 3, f"='Detail jawaban'!B{rd}")
        catatan = []
        if hs is None:
            catatan.append("Belum ada lembar jawab")
        else:
            catatan += hs.catatan
            if hs.cek:
                catatan.append(f"{hs.cek} jawaban perlu dicek")
        if hs is not None and hs.skor.get("total") is not None:
            wr.cell(r, 4, f"='Detail jawaban'!{kol(c_spg)}{rd}")
            if not mode_pg:
                wr.cell(r, 5, f"='Detail jawaban'!{kol(c_sis)}{rd}")
                wr.cell(r, 6, f"='Detail jawaban'!{kol(c_sur)}{rd}")
            wr.cell(r, 7, f"=ROUND(SUM(D{r}:F{r}),1)").font = TEBAL
            wr.cell(r, 8, f'=IF(G{r}>=Pengaturan!$B$7,"Tuntas","Belum tuntas")')
        wr.cell(r, 9, "; ".join(catatan))
        for j in range(1, 10):
            wr.cell(r, j).border = GARIS
        r += 1
    akhir_r = max(awal, r - 1)
    for lbl, f in (("Rata-rata", "AVERAGE"), ("Nilai tertinggi", "MAX"), ("Nilai terendah", "MIN")):
        wr.cell(r, 3, lbl).font = TEBAL
        for j in range(4, 8):
            c = wr.cell(r, j, f'=IFERROR(ROUND({f}({kol(j)}{awal}:{kol(j)}{akhir_r}),1),"-")')
            c.fill = ABU
        r += 1
    wr.cell(r, 3, "Jumlah tuntas").font = TEBAL
    wr.cell(r, 7, f'=COUNTIF(H{awal}:H{akhir_r},"Tuntas")&" dari "&COUNT(G{awal}:G{akhir_r})')
    r += 2
    wr.cell(r, 1, f"Dibuat oleh {NAMA_APLIKASI}. Mode: {MODE.get(rk.mode, rk.mode)}. "
                  "Nilai akhir = jumlah skor; guru tetap memutuskan nilai.")
    r += 2
    wr.cell(r, 7, f"Guru Kelas {ident.get('kelas', '')}")
    wr.cell(r + 4, 7, ident.get("guru") or "")
    wr.cell(r + 5, 7, f"NIP {ident.get('nip') or '-'}")
    lebar = [5, 10, 28, 9, 9, 9, 11, 14, 46]
    for j, w in enumerate(lebar, start=1):
        wr.column_dimensions[kol(j)].width = w
    if mode_pg:
        wr.column_dimensions["E"].hidden = True
        wr.column_dimensions["F"].hidden = True
    wr.freeze_panes = wr.cell(hdr + 2, 4)

    # ---------------- Analisis soal ----------------
    wa = wb.create_sheet("Analisis soal")
    _judul(wa, "A1", f"Analisis butir soal · {u.mapel} · Kelas {ident.get('kelas', '')}", 13)
    wa["A2"] = "Tingkat kesukaran = rata-rata skor siswa ÷ skor maksimum soal. Mudah ≥ 70%, Sedang 30–69%, Sukar < 30%."
    _kepala_tabel(wa, 4, ["No. Soal", "Jenis", "Kunci", "Siswa benar / skor penuh", "Tingkat kesukaran", "Kategori"])
    rr = 5
    for j, n in enumerate(no["pg"]):
        cl = kol(c_pg0 + j)
        wa.cell(rr, 1, n)
        wa.cell(rr, 2, "PG")
        wa.cell(rr, 3, f"='Detail jawaban'!{cl}5")
        wa.cell(rr, 4, f"=SUMPRODUCT(('Detail jawaban'!{cl}$6:{cl}${akhir}<>\"\")*ISNUMBER(FIND('Detail jawaban'!{cl}$6:{cl}${akhir},'Detail jawaban'!{cl}$5)))")
        wa.cell(rr, 5, f"=IFERROR(D{rr}/COUNTIF('Detail jawaban'!{cl}$6:{cl}${akhir},\"?*\"),0)")
        rr += 1
    if not mode_pg:
        for j, n in enumerate(no["isian"]):
            cl = kol(c_is0 + j)
            wa.cell(rr, 1, n)
            wa.cell(rr, 2, "Isian")
            wa.cell(rr, 4, f"=COUNTIF('Detail jawaban'!{cl}$6:{cl}${akhir},Pengaturan!$B$5)")
            wa.cell(rr, 5, f"=IFERROR(AVERAGE('Detail jawaban'!{cl}$6:{cl}${akhir})/Pengaturan!$B$5,0)")
            rr += 1
        for j, n in enumerate(no["uraian"]):
            cl = kol(c_ur0 + j)
            wa.cell(rr, 1, n)
            wa.cell(rr, 2, "Uraian")
            wa.cell(rr, 4, f"=COUNTIF('Detail jawaban'!{cl}$6:{cl}${akhir},2)")
            wa.cell(rr, 5, f"=IFERROR(AVERAGE('Detail jawaban'!{cl}$6:{cl}${akhir})/2,0)")
            rr += 1
    for i in range(5, rr):
        wa.cell(i, 5).number_format = "0%"
        wa.cell(i, 6, f'=IF(E{i}>=0.7,"Mudah",IF(E{i}>=0.3,"Sedang","Sukar"))')
    for j, w in enumerate([10, 9, 12, 24, 18, 12], start=1):
        wa.column_dimensions[kol(j)].width = w

    # ---------------- Perlu dicek ----------------
    wc = wb.create_sheet("Perlu dicek")
    _judul(wc, "A1", "Jawaban yang masih perlu dicek guru", 13)
    wc["A2"] = "Putuskan lewat menu Butuh Validasi > Periksa jawaban, lalu buat ulang rekap."
    _kepala_tabel(wc, 4, ["No. Absen", "Soal", "Gambar potongan", "Alasan", "Usulan", "Dibaca"])
    rr = 5
    gambar_cache: dict[int, tuple] = {}
    for item in rk.cek:
        wc.cell(rr, 1, f"{item.absen:02d}")
        wc.cell(rr, 2, f"{item.jenis.upper() if item.jenis == 'pg' else item.jenis.capitalize()} {item.nomor}")
        wc.cell(rr, 4, item.alasan)
        wc.cell(rr, 5, "-" if item.usulan is None else item.usulan)
        wc.cell(rr, 6, item.teks)
        img = _potongan_item(u, item, gambar_cache)
        if img is not None:
            h = 46
            f = h / img.shape[0]
            kecil = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".png", kecil)
            if ok:
                xi = XLImage(io.BytesIO(buf.tobytes()))
                wc.add_image(xi, f"C{rr}")
                wc.row_dimensions[rr].height = h * 0.78
                wc.column_dimensions["C"].width = max(wc.column_dimensions["C"].width or 0,
                                                      min(80, kecil.shape[1] / 7))
        rr += 1
    for j, w in enumerate([10, 11, 40, 40, 8, 30], start=1):
        if j != 3:
            wc.column_dimensions[kol(j)].width = w

    # ---------------- Catatan validasi ----------------
    wv = wb.create_sheet("Catatan validasi")
    _judul(wv, "A1", "Catatan keputusan guru (dari menu Butuh Validasi)", 13)
    _kepala_tabel(wv, 3, ["Waktu", "No. Absen", "Menu", "Soal / lembar", "Jawaban siswa", "Usulan", "Keputusan guru"])
    for i, c in enumerate(u.daftar_catatan(), start=4):
        for j, v in enumerate([c["waktu"], c["absen"], c["menu"], c["soal"], c["jawaban"], c["usulan"], c["keputusan"]], 1):
            wv.cell(i, j, v)
    for j, w in enumerate([19, 10, 24, 18, 26, 10, 50], start=1):
        wv.column_dimensions[kol(j)].width = w

    wb.active = 0
    tujuan = tujuan or (u.folder / "5_rekap" / nama_berkas_rekap(u))
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    try:
        wb.save(tujuan)
    except PermissionError:
        # Berkas sedang dibuka di Excel: simpan dengan nama lain.
        from datetime import datetime

        tujuan = tujuan.with_name(f"{tujuan.stem}_{datetime.now():%H%M%S}.xlsx")
        wb.save(tujuan)
    return tujuan


def data_semua_mapel(daftar_ujian: list, nama_siswa: dict[int, str]) -> dict:
    """Kumpulkan nilai total per siswa untuk setiap mapel.
    Hasil: {"mapel": [nama mapel...], "baris": [{"absen": int, "nama": str, "nilai": [float|None per mapel],
            "catatan": [str per mapel]}...]}"""
    hasil_ujian = []
    semua_absen = set(nama_siswa)
    for u in daftar_ujian:
        try:
            rk = hitung(u)
            semua_absen.update(rk.siswa)
            hasil_ujian.append((rk, ""))
        except Exception as e:  # noqa: BLE001
            hasil_ujian.append((None, str(e)))

    baris = []
    for absen in sorted(semua_absen):
        nilai = []
        catatan = []
        for rk, galat_u in hasil_ujian:
            if rk is None:
                nilai.append(None)
                catatan.append(galat_u)
            else:
                hs = rk.siswa.get(absen)
                if hs is not None:
                    nilai.append(hs.skor.get("total"))
                    catatan.append("; ".join(hs.catatan))
                else:
                    nilai.append(None)
                    catatan.append("")
        baris.append({
            "absen": absen,
            "nama": nama_siswa.get(absen, ""),
            "nilai": nilai,
            "catatan": catatan,
        })
    return {"mapel": [u.mapel for u in daftar_ujian], "baris": baris}


def buat_rekap_semua(daftar_ujian: list, nama_siswa: dict[int, str], folder_kelas: Path, kelas: str = "",
                     tujuan: Path | None = None) -> Path:
    d = data_semua_mapel(daftar_ujian, nama_siswa)
    mapel = d["mapel"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Semua mapel"
    _judul(ws, "A1", f"Rekap nilai semua mapel · Kelas {kelas}")
    ws["A2"] = "Nilai = total skor tiap mapel. Sel kosong = belum dinilai. Rata-rata dan Jumlah memakai rumus Excel."

    judul = ["No.", "Nama Siswa", *mapel, "Rata-rata", "Jumlah"]
    _kepala_tabel(ws, 4, judul)
    n_mapel = len(mapel)
    c_rata = 2 + n_mapel + 1
    c_jml = 2 + n_mapel + 2
    kol_akhir = kol(2 + n_mapel) if n_mapel else None

    for idx, b in enumerate(d["baris"], start=5):
        ws.cell(idx, 1, b["absen"])
        ws.cell(idx, 2, b["nama"])
        for j, (v, cat) in enumerate(zip(b["nilai"], b["catatan"]), start=3):
            c = ws.cell(idx, j, v)
            c.alignment = TENGAH
            if cat:
                c.comment = Comment(cat, NAMA_APLIKASI)
        if kol_akhir:
            rng = f"C{idx}:{kol_akhir}{idx}"
            c_r = ws.cell(idx, c_rata, f'=IF(COUNT({rng})=0,"",ROUND(AVERAGE({rng}),2))')
            c_j = ws.cell(idx, c_jml, f"=SUM({rng})")
        else:
            c_r = ws.cell(idx, c_rata, "")
            c_j = ws.cell(idx, c_jml, "")
        c_r.alignment = TENGAH
        c_j.alignment = TENGAH
        for col in range(1, c_jml + 1):
            ws.cell(idx, col).border = GARIS

    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 32
    for j in range(3, 3 + n_mapel):
        ws.column_dimensions[kol(j)].width = 14
    ws.column_dimensions[kol(c_rata)].width = 12
    ws.column_dimensions[kol(c_jml)].width = 12
    ws.freeze_panes = "C5"

    kls = aman(kelas).replace(" ", "") if kelas else ""
    nama_file = f"Rekap_SemuaMapel_{kls}.xlsx" if kls else "Rekap_SemuaMapel.xlsx"
    tujuan = tujuan or (folder_kelas / nama_file)
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    wb.save(tujuan)
    return tujuan


def _potongan_item(u, item, cache):
    if not item.lembar_id:
        return None
    if item.lembar_id not in cache:
        l = u.satu_lembar(item.lembar_id)
        if not l["berkas_lurus"] or not (u.folder / l["berkas_lurus"]).exists():
            cache[item.lembar_id] = None
        else:
            img = baca.baca_jpg(u.folder / l["berkas_lurus"])
            cache[item.lembar_id] = (img, u.layout(l["versi"])["halaman"][str(l["hal"])])
    isi = cache[item.lembar_id]
    if isi is None:
        return None
    return potongan_soal(isi[0], isi[1], item.jenis, item.nomor)


def rect_soal(L: dict, jenis: str, nomor) -> list | None:
    """Daerah gambar satu soal (pt) untuk ditampilkan ke guru."""
    nomor = str(nomor)
    if jenis == "pg":
        kotak = L.get("pg", {}).get(nomor)
        if not kotak:
            return None
        xs = [v[0] for v in kotak.values()]
        y = list(kotak.values())[0][1]
        d = max(v[2] for v in kotak.values())
        return [min(xs) - 30, y - 1, max(xs) - min(xs) + d + 36, max(16, d + 2)]
    el = L.get(jenis, {}).get(nomor)
    if not el:
        return None
    if jenis == "isian":
        x = el["nomor"][0]
        k = el["kotak"]
        return [x, k[1], k[0] + k[2] - x, k[3]]
    k = el["kotak"]
    x = el["nomor"][0] - 4
    return [x, k[1], k[0] + k[2] - x, k[3]]


def potongan_soal(img, L, jenis, nomor):
    r = rect_soal(L, jenis, nomor)
    if r is None:
        return None
    s = baca.SKALA
    m = 4
    my = 1 if jenis == "pg" else m
    y0, y1 = max(0, int((r[1] - my) * s)), int((r[1] + r[3] + my) * s)
    x0, x1 = max(0, int((r[0] - m) * s)), int((r[0] + r[2] + m) * s)
    return img[y0:y1, x0:x1]
