"""Uji menyeluruh seluruh 13 layar GUI dan interaksi (sesuai mockup) + tangkapan layar."""
from __future__ import annotations

import os
from pathlib import Path

import openpyxl
import pytest
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit, QPushButton

from asisten_ljk import siswa as modul_siswa
from asisten_ljk import sintetis as si
from asisten_ljk.data import Ujian
from asisten_ljk.excel import buat_rekap
from asisten_ljk.konfigurasi import Pengaturan
from asisten_ljk.nilai import hitung
from asisten_ljk.proses import Penilai
from asisten_ljk.ui.app import Jendela
from asisten_ljk.ui.gaya import QSS, pasang_font
from asisten_ljk.ui.konteks import Konteks
from bantu import scan_siswa


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    pasang_font(app)
    app.setStyleSheet(QSS)
    return app


def _tombol_teks(widget, teks: str) -> QPushButton:
    for b in widget.findChildren(QPushButton):
        if b.text().replace("&&", "&") == teks and b.isVisibleTo(widget):
            return b
    for b in widget.findChildren(QPushButton):
        if b.text().replace("&&", "&") == teks:
            return b
    raise AssertionError(f"Tombol '{teks}' tidak ditemukan di {type(widget).__name__}")


def _ambil_screenshot(jendela: Jendela, nama: str):
    folder = os.environ.get("SIMPAN_SCREENSHOT_DIR")
    if not folder:
        return
    p = Path(folder)
    p.mkdir(parents=True, exist_ok=True)
    QApplication.processEvents()
    jendela.grab().save(str(p / f"{nama}.png"))


def test_impor_siswa_csv_satu_kolom_dan_excel(tmp_path):
    # 1 kolom teks biasa (sebelumnya menyebabkan csv.Sniffer error)
    p1 = tmp_path / "satu_kolom.txt"
    p1.write_text("Alya Putri\nBima Saputra\nCahya Ramadhan\n", encoding="utf-8")
    r1 = modul_siswa.impor(p1)
    assert [d["nama"] for d in r1] == ["Alya Putri", "Bima Saputra", "Cahya Ramadhan"]
    assert [d["absen"] for d in r1] == [1, 2, 3]

    # 2 kolom CSV dengan header
    p2 = tmp_path / "siswa.csv"
    p2.write_text("No. Absen;Nama Siswa\n02;Bima\n05;Elsa\n", encoding="utf-8")
    r2 = modul_siswa.impor(p2)
    assert r2 == [{"absen": 2, "nama": "Bima"}, {"absen": 5, "nama": "Elsa"}]

    # Excel .xlsx
    p3 = tmp_path / "siswa.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["No", "Nama"])
    ws.append([1, "Alya Putri"])
    ws.append([3, "Cahya Ramadhan"])
    wb.save(p3)
    r3 = modul_siswa.impor(p3)
    assert r3 == [{"absen": 1, "nama": "Alya Putri"}, {"absen": 3, "nama": "Cahya Ramadhan"}]


def test_seluruh_13_halaman_dan_interaksi_mockup(qapp, tmp_path):
    peng = Pengaturan(tmp_path / "pengaturan.json")
    peng.data["folder_data"] = str(tmp_path / "data")
    ctx = Konteks(peng)
    win = Jendela(ctx)
    win.show()
    QApplication.processEvents()

    # 1. Startup di Beranda + sidebar 14 halaman (13 tombol + footer Tentang) dengan grup dropdown LJK & Butuh Validasi
    assert win.aktif == "beranda"
    assert len(win.tombol) == 13  # 13 tombol utama/submenu + footer Tentang = 14 halaman
    assert "tentang" in win.halaman
    assert "upload_soal" in win.tombol

    # Lipat & buka grup LJK
    win._lipat("ljk_grup")
    assert win.terlipat_grup["ljk_grup"] is True
    assert not win.tombol["upload_soal"].isVisibleTo(win)
    assert not win.tombol["kunci"].isVisibleTo(win)
    assert not win.tombol["nilai"].isVisibleTo(win)
    win._lipat("ljk_grup")
    assert win.terlipat_grup["ljk_grup"] is False

    # Lipat & buka grup Butuh Validasi
    win._lipat()
    assert win.terlipat is True
    assert not win.tombol["periksa"].isVisibleTo(win)
    win._lipat()
    assert win.terlipat is False

    # 2. Identitas: validasi kosong -> galat, lalu isi lengkap -> pesan inline hijau
    win.ke("identitas")
    hi = win.halaman["identitas"]
    hi.simpan()
    assert hi.pesan.isVisibleTo(hi)
    hi.isian["sekolah"].setText("SD Negeri Contoh 01")
    hi.isian["asesmen"].setText("Asesmen Sumatif Akhir Semester")
    hi.isian["singkatan_asesmen"].setText("ASAS")
    hi.isian["tahun_pelajaran"].setText("2026/2027")
    hi.isian["guru"].setText("Andhi, S.Pd.")
    hi.isian["nip"].setText("198501012010011001")
    hi.isian["kelas"].setText("III A")
    hi.simpan()
    assert hi.pesan_inline.isVisibleTo(hi)
    assert "Identitas tersimpan" in hi.pesan_inline.text()
    assert "Kelas III A" in win.sub_app.text()
    _ambil_screenshot(win, "02_identitas")

    # 3. Siswa: tambah, edit, hapus, simpan
    win.ke("siswa")
    hs = win.halaman["siswa"]
    nama_awal = ["Alya Putri", "Bima Saputra", "Cahya Ramadhan", "Dafa Kurniawan",
                 "Elsa Fitriani", "Fikri Maulana", "Gilang Permana", "Hana Salsabila"]
    for nm in nama_awal:
        hs.tambah()
        hs.baris_siswa[-1][2].setText(nm)
    hs.simpan()
    assert hs.pesan_inline.isVisibleTo(hs)
    assert len(ctx.siswa()) == 8
    assert _tombol_teks(hs, "Unduh format Excel") is not None
    _ambil_screenshot(win, "03_siswa")

    # 3b. Upload soal: analisis offline berkas .txt -> buat lembar jawab & kunci otomatis -> bisa diubah di Buat lembar jawab & Kunci jawaban
    win.ke("upload_soal")
    hu = win.halaman["upload_soal"]
    p_soal = tmp_path / "soal_ipas.txt"
    p_soal.write_text(
        "Mata Pelajaran: IPAS\n"
        "I. Pilihan Ganda\n"
        "1. Organ pernapasan ikan adalah ...\nA. Paru-paru B. Insang C. Kulit D. Trakea\n"
        "2. Tumbuhan membuat makanan sendiri melalui ...\nA. Fotosintesis B. Respirasi C. Penguapan D. Penyerbukan\n"
        "II. Isian Singkat\n"
        "3. Sumber energi terbesar di bumi adalah ...\n"
        "III. Uraian\n"
        "4. Jelaskan manfaat air bagi tumbuhan!\n"
        "Kunci Jawaban\n"
        "Pilihan Ganda\n1. B  2. A\n"
        "Isian\n3. Matahari\n"
        "Uraian\n4. Membantu fotosintesis dan menjaga kesegaran.\n",
        encoding="utf-8",
    )
    from asisten_ljk.soal import analisis_berkas_soal

    hu.tambah_berkas([p_soal])
    hu.tampilkan_hasil(analisis_berkas_soal([p_soal], {"penyedia": "none"}))
    assert hu.kartu_hasil.isVisibleTo(hu)
    # Guru bisa langsung mengubah jumlah/urutan soal di pratinjau Upload soal sebelum menyimpan
    assert hu.editor_bagian.baris_widget[0]["spin"].value() == 2
    hu.editor_bagian.baris_widget[0]["spin"].setValue(3)
    assert hu.hasil.susunan["pg"] == 3
    hu.editor_bagian.baris_widget[0]["spin"].setValue(2)
    assert hu.simpan_otomatis() is True
    assert hu.kartu_selesai.isVisibleTo(hu)
    _ambil_screenshot(win, "03b_upload_soal")
    # Pastikan masuk ke Buat lembar jawab & Kunci jawaban serta tetap dapat diubah
    win.ke("kunci")
    hk_auto = win.halaman["kunci"]
    assert hk_auto.mapel == "IPAS"
    assert hk_auto.e_isian[3].text() == "Matahari"

    # 4. Buat lembar jawab: buat mapel v1, ubah jadi v2, cek pratinjau PDF
    win.ke("lembar")
    hl = win.halaman["lembar"]
    hl._pilih("__baru__")
    hl.nama.setText("B. Sunda")
    hl.editor_bagian.baris_widget[0]["spin"].setValue(15)
    hl.editor_bagian.baris_widget[1]["spin"].setValue(10)
    hl.editor_bagian.baris_widget[2]["spin"].setValue(5)
    assert "LJK_B.Sunda_v1.pdf" in hl.info.text()
    hl._gambar_pratinjau()
    assert hl.pratinjau.count() == 2
    assert hl.simpan() is True
    assert hl.pesan.isVisibleTo(hl)
    _ambil_screenshot(win, "04_buat_lembar")

    # Buat versi 2 untuk menguji lencana 'ikut perubahan lembar' di Kunci jawaban
    hl.editor_bagian.baris_widget[0]["spin"].setValue(20)
    assert hl.simpan() is True

    # 5. Kunci jawaban: lencana ikut perubahan lembar, multi-jawaban PG, bobot otomatis
    win.ke("kunci")
    hk = win.halaman["kunci"]
    assert hk.lencana_ubah.isVisibleTo(hk)
    kunci_pg = "BCAACCBAABBBBCAABCDE"[:20].replace("E", "D")
    for idx, ch in enumerate(kunci_pg, start=1):
        for b in hk.pg_tombol[idx]:
            b.setChecked(b.text() == ch or (idx == 6 and b.text() == "A"))
    for idx in range(21, 31):
        hk.e_isian[idx].setText("bolotot" if idx == 23 else f"jawab{idx}")
    for idx in range(31, 36):
        hk.e_uraian[idx].setPlainText("Skor 2 bila 2 contoh benar, skor 1 bila 1 contoh")
    hk.bobot["pg"].setValue(2.0)
    assert hk.b_otomatis.isVisibleTo(hk)
    hk._bobot_otomatis()
    assert not hk.b_otomatis.isVisibleTo(hk)
    hk.simpan()
    assert "tersimpan" in hk.pesan.text().lower()
    _ambil_screenshot(win, "05_kunci")

    # Siapkan scan sintetis mencakup semua kasus validasi!
    u = ctx.ujian(ctx.mapel_sah())
    scan_dir = tmp_path / "scanner"
    scan_dir.mkdir()
    berkas = []

    def buat_scan(isi: si.IsiSiswa, awalan: str, seed: int, hal_list=None):
        berkas.extend(scan_siswa(u, isi, scan_dir, awalan, si.Cacat(dpi=200, sudut=0.5), seed=seed, halaman=hal_list))

    # Siswa 1: nilai sempurna
    pg_ok = {i + 1: kunci_pg[i] for i in range(20)}
    buat_scan(si.IsiSiswa(absen=1, pg=pg_ok, isian={n: "jawab" for n in range(21, 31)},
                          uraian={n: "uraian lengkap" for n in range(31, 36)},
                          skor_guru={n: 2 for n in range(31, 36)}), "s01", 10)

    # Siswa 2: PG nomor 7 disilang ganda (A dan C) -> masuk Periksa jawaban
    pg_ganda = dict(pg_ok)
    pg_ganda[7] = "AC"
    buat_scan(si.IsiSiswa(absen=2, pg=pg_ganda, isian={n: "jawab" for n in range(21, 31)},
                          uraian={n: "uraian lengkap" for n in range(31, 36)},
                          skor_guru={n: 2 for n in range(31, 36)}), "s02", 20)

    # Siswa 3: lembar kembar berbeda kertas (hal 1) -> masuk Pilih lembar kembar
    buat_scan(si.IsiSiswa(absen=3, pg=pg_ok, isian={n: "jawab" for n in range(21, 31)}), "s03_k1", 30, hal_list=(1,))
    buat_scan(si.IsiSiswa(absen=3, pg={i: "D" for i in range(1, 21)}, isian={n: "beda jauh" for n in range(21, 31)}),
              "s03_k2", 40, hal_list=(1,))

    # Siswa 4: tanpa tanda koreksi guru -> masuk Validasi tanpa koreksi
    buat_scan(si.IsiSiswa(absen=4, pg=pg_ok, isian={n: "jawab" for n in range(21, 31)},
                          uraian={n: "uraian" for n in range(31, 36)}, skor_guru={}), "s04", 50)

    # Lembar tanpa No. Absen -> masuk Perbaiki No. Absen (2 lembar: 1 diperbaiki, 1 dihapus)
    buat_scan(si.IsiSiswa(absen=None, pg=pg_ok, isian={n: "jawab" for n in range(21, 31)}), "tanpa1", 60, hal_list=(1,))
    buat_scan(si.IsiSiswa(absen=None, pg=pg_ok, isian={n: "jawab" for n in range(21, 31)}), "tanpa2", 70, hal_list=(1,))

    # 6. Nilai lembar baru (uji tahap form -> selesai -> Nilai lagi)
    win.ke("nilai")
    hn = win.halaman["nilai"]
    hn._tambah(berkas)
    assert hn.tumpuk.currentIndex() == 0
    _ambil_screenshot(win, "06_nilai_form")

    # Jalankan Penilai secara sinkron lalu teruskan hasil ke _selesai untuk uji UI tahap selesai
    uid, u_mapel, u_folder, u_mode = u.ujian_id, u.mapel, u.folder, u.mode
    ctx.tutup_semua()
    pen = Penilai(peng)
    rk_imp = pen.impor(berkas)
    assert rk_imp.terbaca == len(berkas), rk_imp.pesan
    u_fresh = pen.ujian_dari_id(uid)
    xl_path = buat_rekap(u_fresh, ctx.nama_siswa())
    rk_hitung = hitung(u_fresh)
    pen.tutup()
    assert len(rk_hitung.cek) >= 1
    assert len(rk_hitung.kembar) == 1
    assert len(set(rk_hitung.tanpa_koreksi)) >= 1
    assert len(rk_hitung.absen_ragu) == 2

    hn._selesai({
        "ringkasan": rk_imp,
        "hasil": [{
            "mapel": u_mapel, "folder": str(u_folder), "excel": str(xl_path),
            "siswa": len([s for s in rk_hitung.siswa.values() if s.skor.get("total") is not None]),
            "lengkap": 2, "kembar": len(rk_hitung.kembar), "absen": len(rk_hitung.absen_ragu),
            "tanpa_koreksi": len(set(rk_hitung.tanpa_koreksi)), "cek": len(rk_hitung.cek),
            "kunci_kurang": rk_hitung.kunci_kurang, "mode": u_mode,
        }],
    })
    assert hn.tumpuk.currentIndex() == 2
    _ambil_screenshot(win, "06b_nilai_selesai")
    hn.reset_form()
    assert hn.tumpuk.currentIndex() == 0

    # Screenshot Beranda saat sudah terisi data nyata + lencana Butuh Validasi aktif!
    win.ke("beranda")
    assert win.lencana["periksa"].isVisibleTo(win)
    assert win.lencana["kembar"].isVisibleTo(win)
    assert win.lencana["validasi"].isVisibleTo(win)
    assert win.lencana["absen"].isVisibleTo(win)
    _ambil_screenshot(win, "01_beranda")

    # 7. Periksa jawaban: cek usulan konsisten & simpan
    win.ke("periksa")
    hp = win.halaman["periksa"]
    _ambil_screenshot(win, "07_periksa")
    u_cur = ctx.ujian(ctx.mapel_sah())
    sebelum_cek = len(hitung(u_cur).cek)
    _tombol_teks(hp, "Simpan & lanjut").click()
    QApplication.processEvents()
    assert len(hitung(u_cur).cek) == sebelum_cek - 1

    # 8. Pilih lembar kembar: form inline Absen salah + Batalkan, lalu Ini yang benar + Batalkan + Ini yang benar
    win.ke("kembar")
    hkm = win.halaman["kembar"]
    _ambil_screenshot(win, "08_kembar")
    _tombol_teks(hkm, "Absen salah…").click()
    QApplication.processEvents()
    cb_list = hkm.isi.findChildren(QComboBox)
    assert len(cb_list) == 1  # form inline dropdown muncul di dalam kartu
    _ambil_screenshot(win, "08b_kembar_form_inline")
    _tombol_teks(hkm, "Pindahkan").click()
    QApplication.processEvents()
    assert len(hitung(u_cur).kembar) == 0
    _tombol_teks(hkm, "Batalkan").click()
    QApplication.processEvents()
    assert len(hitung(u_cur).kembar) == 1  # undo berhasil memulihkan kasus kembar!

    _tombol_teks(hkm, "Ini yang benar").click()
    QApplication.processEvents()
    assert len(hitung(u_cur).kembar) == 0
    _ambil_screenshot(win, "08c_kembar_selesai")
    _tombol_teks(hkm, "Batalkan").click()
    QApplication.processEvents()
    assert len(hitung(u_cur).kembar) == 1  # pulihkan_lembar mengembalikan file ke 3_terbaca!
    _tombol_teks(hkm, "Ini yang benar").click()
    QApplication.processEvents()
    assert len(hitung(u_cur).kembar) == 0

    # 9. Validasi tanpa koreksi: Benar semua + Batalkan, Salah jawaban + Batalkan, Tidak terbaca + Batalkan + Benar semua
    win.ke("validasi")
    hv = win.halaman["validasi"]
    _ambil_screenshot(win, "09_validasi")
    _tombol_teks(hv, "Ada koreksi, tidak terbaca").click()
    QApplication.processEvents()
    assert _tombol_teks(hv, "Buka di Periksa jawaban") is not None
    _ambil_screenshot(win, "09b_validasi_selesai")
    _tombol_teks(hv, "Batalkan").click()
    QApplication.processEvents()
    assert len(set(hitung(u_cur).tanpa_koreksi)) >= 1

    _tombol_teks(hv, "Salah jawaban (pindahkan)").click()
    QApplication.processEvents()
    _tombol_teks(hv, "Batalkan").click()
    QApplication.processEvents()
    assert len(set(hitung(u_cur).tanpa_koreksi)) >= 1

    _tombol_teks(hv, "Benar semua").click()
    QApplication.processEvents()

    # 10. Perbaiki No. Absen: galat inline -> simpan + Ubah (Undo) -> simpan lagi -> konfirmasi hapus inline -> hapus
    win.ke("absen")
    ha = win.halaman["absen"]
    _ambil_screenshot(win, "10_absen")
    inputs = ha.isi.findChildren(QLineEdit)
    assert len(inputs) == 2
    inputs[0].setText("99")  # tidak sah
    _tombol_teks(ha, "Simpan").click()
    QApplication.processEvents()
    assert any("1 sampai 49" in lbl.text() for lbl in ha.isi.findChildren(type(ha.hitung_kanan)))

    inputs = ha.isi.findChildren(QLineEdit)
    inputs[0].setText("5")
    _tombol_teks(ha, "Simpan").click()
    QApplication.processEvents()
    assert len(hitung(u_cur).absen_ragu) == 1
    _tombol_teks(ha, "Ubah").click()
    QApplication.processEvents()
    assert len(hitung(u_cur).absen_ragu) == 2

    inputs = ha.isi.findChildren(QLineEdit)
    inputs[0].setText("5")
    _tombol_teks(ha, "Simpan").click()
    QApplication.processEvents()

    # Konfirmasi hapus inline pada lembar kedua
    _tombol_teks(ha, "Hapus lembar").click()
    QApplication.processEvents()
    _ambil_screenshot(win, "10b_absen_konfirmasi_hapus")
    _tombol_teks(ha, "Ya, hapus").click()
    QApplication.processEvents()
    assert len(hitung(u_cur).absen_ragu) == 0

    # 11. Rekap & Excel: uji semua 4 tab + ganti jalur + buat Excel 6 sheet
    win.ke("rekap")
    hr = win.halaman["rekap"]
    _ambil_screenshot(win, "11_rekap")
    hr.tab.setCurrentIndex(1)
    _ambil_screenshot(win, "11b_rekap_detail")
    hr.tab.setCurrentIndex(2)
    _ambil_screenshot(win, "11c_rekap_analisis")
    hr.tab.setCurrentIndex(3)
    _ambil_screenshot(win, "11d_rekap_cek")
    xl = buat_rekap(u_cur, ctx.nama_siswa())
    wb = openpyxl.load_workbook(xl)
    assert {"Rekap", "Detail jawaban", "Analisis soal", "Pengaturan", "Perlu dicek", "Catatan validasi"} <= set(wb.sheetnames)
    # Rumus skor PG wajib peka huruf besar/kecil (FIND): huruf kecil = jawaban ragu yang diputuskan salah.
    rumus_pg = [c.value for row in list(wb["Detail jawaban"].iter_rows()) + list(wb["Analisis soal"].iter_rows())
                for c in row if isinstance(c.value, str) and "SUMPRODUCT" in c.value]
    assert rumus_pg and all("FIND(" in f and "SEARCH(" not in f for f in rumus_pg)

    # 12. Pengaturan AI: cek ganti penyedia, dropdown model Gemini, validasi API key kosong, simpan lokal
    win.ke("ai")
    hai = win.halaman["ai"]
    idx_gem = hai.pilih.findData("gemini")
    hai.pilih.setCurrentIndex(idx_gem)
    QApplication.processEvents()
    assert hai.k_key.isVisibleTo(hai)
    assert not hai.k_alamat.isVisibleTo(hai)
    assert hai.privasi.isVisibleTo(hai)
    daftar_gem = [hai.model.itemText(i) for i in range(hai.model.count())]
    assert "gemini-4-hydrogen" in daftar_gem
    assert "gemini-3.5-flash-lite" in daftar_gem
    hai.model.setCurrentText("gemini-3.5-flash-lite")
    assert hai.model.currentText() == "gemini-3.5-flash-lite"
    hai.tes()
    assert "API key" in hai.pesan_inline.text()
    _ambil_screenshot(win, "12_ai_gemini")

    idx_oll = hai.pilih.findData("ollama")
    hai.pilih.setCurrentIndex(idx_oll)
    QApplication.processEvents()
    assert not hai.k_key.isVisibleTo(hai)
    assert hai.k_alamat.isVisibleTo(hai)
    hai.simpan()
    assert ctx.peng.ai["penyedia"] == "ollama"

    # 13. Tentang + Pratinjau installer 2 langkah interaktif
    win.ke("tentang")
    ht = win.halaman["tentang"]
    _ambil_screenshot(win, "13_tentang")
    _tombol_teks(ht, "Pratinjau installer").click()
    QApplication.processEvents()
    assert ht.inst_tumpuk.currentIndex() == 0
    _ambil_screenshot(win, "13b_installer_step1")
    ht._inst_lanjut()
    QApplication.processEvents()
    assert ht.inst_tumpuk.currentIndex() == 1
    assert ht.b_inst_kembali.isEnabled()
    assert ht.b_inst_lanjut.text() == "Pasang"
    _ambil_screenshot(win, "13c_installer_step2")
    ht._inst_kembali()
    assert ht.inst_tumpuk.currentIndex() == 0

    win.close()
    ctx.tutup_semua()


def test_cek_versi_baru_semua_kondisi(monkeypatch):
    import io
    import json
    import urllib.error
    import urllib.request

    from asisten_ljk import pembaruan

    assert pembaruan.URL_REPO == "https://github.com/andhicyber/asisten-koreksi-ljk"
    assert pembaruan.URL_RILIS == "https://github.com/andhicyber/asisten-koreksi-ljk/releases"
    assert pembaruan.pecah_versi("v1.2.3") > pembaruan.pecah_versi("1.0.0")
    assert pembaruan.pecah_versi("v1.0.0") == pembaruan.pecah_versi("1.0.0")

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self
        def __exit__(self, *a):
            self.close()

    # 1. Ada versi baru
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=8: _Resp(json.dumps({
            "tag_name": "v1.2.0",
            "html_url": "https://github.com/andhicyber/asisten-koreksi-ljk/releases/tag/v1.2.0",
        }).encode("utf-8")),
    )
    h1 = pembaruan.cek_rilis_terbaru("1.0.0")
    assert h1.status == "ada_baru" and h1.versi_baru == "v1.2.0"

    # 2. Sudah versi terbaru
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=8: _Resp(json.dumps({"tag_name": "v1.0.0"}).encode("utf-8")),
    )
    h2 = pembaruan.cek_rilis_terbaru("1.0.0")
    assert h2.status == "terbaru"

    # 3. Belum ada rilis (HTTP 404)
    def _404(req, timeout=8):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
    monkeypatch.setattr(urllib.request, "urlopen", _404)
    h3 = pembaruan.cek_rilis_terbaru("1.0.0")
    assert h3.status == "belum_rilis"

    # 4. Offline / tidak ada internet
    def _offline(req, timeout=8):
        raise urllib.error.URLError("offline")
    monkeypatch.setattr(urllib.request, "urlopen", _offline)
    h4 = pembaruan.cek_rilis_terbaru("1.0.0")
    assert h4.status == "gagal" and "internet" in h4.pesan.lower()


def test_undo_permanen_lintas_halaman_dan_buka_ulang(qapp, tmp_path):
    """Keputusan di 4 layar Butuh Validasi tetap bisa dibatalkan meski aplikasi ditutup & dibuka lagi."""
    from bantu import KUNCI_PG, pengaturan, ujian_contoh

    peng = pengaturan(tmp_path)
    u = ujian_contoh(peng)
    scan = tmp_path / "scanner"
    scan.mkdir()
    kunci = KUNCI_PG + "B"
    pg_ok = {i + 1: kunci[i] for i in range(20)}

    # Siapkan 4 jenis kasus validasi
    pg_ganda = dict(pg_ok)
    pg_ganda[7] = "AC"
    berkas = []
    berkas += scan_siswa(u, si.IsiSiswa(absen=2, pg=pg_ganda, isian={n: "jawab" for n in range(21, 31)},
                                        uraian={n: "uraian" for n in range(31, 36)},
                                        skor_guru={n: 2 for n in range(31, 36)}), scan, "p2", seed=1)
    berkas += scan_siswa(u, si.IsiSiswa(absen=3, pg=pg_ok, isian={n: "jawab" for n in range(21, 31)}),
                         scan, "k1", seed=2, halaman=[1])
    berkas += scan_siswa(u, si.IsiSiswa(absen=3, pg={i: "D" for i in range(1, 21)},
                                        isian={n: "beda jauh" for n in range(21, 31)}),
                         scan, "k2", seed=3, halaman=[1])
    berkas += scan_siswa(u, si.IsiSiswa(absen=4, pg=pg_ok, isian={n: "jawab" for n in range(21, 31)},
                                        uraian={n: "uraian" for n in range(31, 36)}, skor_guru={}), scan, "v4", seed=4)
    berkas += scan_siswa(u, si.IsiSiswa(absen=None, pg=pg_ok, isian={n: "jawab" for n in range(21, 31)}),
                         scan, "a0", seed=5, halaman=[1])
    u.tutup()

    pen = Penilai(peng)
    assert pen.impor(berkas).terbaca == len(berkas)
    pen.tutup()

    # Sesi 1: buat keputusan di keempat layar lalu tutup aplikasi
    ctx1 = Konteks(peng)
    win1 = Jendela(ctx1)
    win1.show()
    QApplication.processEvents()

    win1.ke("periksa")
    _tombol_teks(win1.halaman["periksa"], "Simpan & lanjut").click()
    QApplication.processEvents()

    win1.ke("kembar")
    _tombol_teks(win1.halaman["kembar"], "Ini yang benar").click()
    QApplication.processEvents()

    win1.ke("validasi")
    _tombol_teks(win1.halaman["validasi"], "Benar semua").click()
    QApplication.processEvents()

    win1.ke("absen")
    ha = win1.halaman["absen"]
    ha.isi.findChildren(QLineEdit)[0].setText("9")
    _tombol_teks(ha, "Simpan").click()
    QApplication.processEvents()

    win1.close()
    ctx1.tutup_semua()

    # Sesi 2: buka aplikasi baru dari disk, lalu batalkan semua keputusan dari riwayat persisten!
    ctx2 = Konteks(Pengaturan(peng.path))
    win2 = Jendela(ctx2)
    win2.show()
    QApplication.processEvents()
    u2 = ctx2.ujian(ctx2.mapel_sah())

    # 1. Undo Periksa jawaban
    assert len(hitung(u2).cek) == 0
    win2.ke("periksa")
    _tombol_teks(win2.halaman["periksa"], "Batalkan").click()
    QApplication.processEvents()
    assert len(hitung(u2).cek) == 1

    # 2. Undo Validasi tanpa koreksi (sebelum kembar dibatalkan agar lembar Absen 03 masih aktif)
    assert len(u2.validasi()) == 1
    sebelum_val = len(set(hitung(u2).tanpa_koreksi))
    win2.ke("validasi")
    _tombol_teks(win2.halaman["validasi"], "Batalkan").click()
    QApplication.processEvents()
    assert len(u2.validasi()) == 0
    assert len(set(hitung(u2).tanpa_koreksi)) >= sebelum_val + 1

    # 3. Undo Pilih lembar kembar
    assert len(hitung(u2).kembar) == 0
    win2.ke("kembar")
    _tombol_teks(win2.halaman["kembar"], "Batalkan").click()
    QApplication.processEvents()
    assert len(hitung(u2).kembar) == 1

    # 4. Undo Perbaiki No. Absen
    assert len(hitung(u2).absen_ragu) == 0
    win2.ke("absen")
    _tombol_teks(win2.halaman["absen"], "Batalkan").click()
    QApplication.processEvents()
    assert len(hitung(u2).absen_ragu) == 1

    win2.close()
    ctx2.tutup_semua()


def test_ui_urutan_ljk_sesuai_soal_tetap_terjaga(tmp_path):
    """Pastikan urutan bagian dari Upload soal tetap terjaga di Buat lembar jawab & Kunci jawaban."""
    from asisten_ljk.soal import analisis_soal_offline
    from bantu import pengaturan

    QApplication.instance() or QApplication([])
    peng = pengaturan(tmp_path)
    ctx = Konteks(peng)
    win = Jendela(ctx)
    win.show()
    QApplication.processEvents()

    teks = (
        "Mata Pelajaran : B. Indonesia\n"
        "I. Isilah dengan jawaban yang paling tepat!\n"
        "1. Siapa tokoh utama cerita tersebut?\n"
        "2. Di mana latar tempat cerita tersebut?\n"
        "3. Apa pesan moral cerita tersebut?\n"
        "II. Berilah tanda silang (X) pada huruf A, B, C, atau D!\n"
        "4. Penyebab perubahan iklim adalah ....\nA. a B. b C. c D. d\n"
        "5. Kata hubung sebab akibat adalah ....\n"
        "6. Gagasan utama paragraf tersebut adalah ....\n"
        "III. Isilah titik-titik berikut!\n"
        "7. Teks yang menjelaskan fenomena disebut ....\n"
        "8. Makna ungkapan buah tangan adalah ....\n"
        "IV. Jawablah pertanyaan berikut!\n"
        "9. Tuliskan tiga struktur teks eksplanasi!\n"
        "10. Jelaskan akibat tidak jujur di masyarakat!\n"
    )
    hasil = analisis_soal_offline(teks)
    win.ke("upload_soal")
    hs = win.halaman["upload_soal"]
    hs.tampilkan_hasil(hasil)
    assert [(r["huruf"].text(), r["jenis"], r["rentang"].text()) for r in hs.editor_bagian.baris_widget] == [
        ("A", "isian", "No. 1–3"),
        ("B", "pg", "No. 4–6"),
        ("C", "isian", "No. 7–8"),
        ("D", "uraian", "No. 9–10"),
    ]
    assert hs.simpan_otomatis() is True

    # Pindah ke Buat lembar jawab: urutan & versi v1 harus tetap terjaga (bukan jadi v2 / 1-3 PG!)
    win.ke("lembar")
    hl = win.halaman["lembar"]
    assert hl.editor_bagian.bagian() == [
        {"jenis": "isian", "jumlah": 3},
        {"jenis": "pg", "jumlah": 3},
        {"jenis": "isian", "jumlah": 2},
        {"jenis": "uraian", "jumlah": 2},
    ]
    assert [(r["huruf"].text(), r["rentang"].text()) for r in hl.editor_bagian.baris_widget] == [
        ("A", "Nomor 1–3"),
        ("B", "Nomor 4–6"),
        ("C", "Nomor 7–8"),
        ("D", "Nomor 9–10"),
    ]
    assert "v1.pdf" in hl.info.text()

    # Pindah ke Kunci jawaban: nomor soal & urutan kartu sesuai urutan naskah
    win.ke("kunci")
    hk = win.halaman["kunci"]
    assert sorted(hk.e_isian.keys()) == [1, 2, 3, 7, 8]
    assert sorted(hk.pg_tombol.keys()) == [4, 5, 6]
    assert sorted(hk.e_uraian.keys()) == [9, 10]
    from PySide6.QtWidgets import QLabel

    judul_seksi = [k.findChild(QLabel, "judulKartu").text() for k in hk.kartu_seksi]
    assert len(judul_seksi) == 4
    assert "A. Isian" in judul_seksi[0] and "No. 1–3" in judul_seksi[0]
    assert "B. Pilihan ganda" in judul_seksi[1] and "No. 4–6" in judul_seksi[1]
    assert "C. Isian" in judul_seksi[2] and "No. 7–8" in judul_seksi[2]
    assert "D. Uraian" in judul_seksi[3] and "No. 9–10" in judul_seksi[3]

    win.close()
    ctx.tutup_semua()


def test_ui_editor_bagian_semua_mapel_dan_mapel_baru(tmp_path):
    """Editor urutan bagian (tambah, hapus, geser atas/bawah) bekerja di mapel usulan, mapel ada, & + Mapel baru."""
    from PySide6.QtWidgets import QLabel
    from bantu import pengaturan

    QApplication.instance() or QApplication([])
    peng = pengaturan(tmp_path)
    ctx = Konteks(peng)
    win = Jendela(ctx)
    win.show()
    QApplication.processEvents()

    win.ke("lembar")
    hl = win.halaman["lembar"]

    # 1. Mapel usulan (~Pancasila): hapus Uraian, geser Isian ke atas PG -> [Isian 10, PG 20]
    hl._pilih("~Pancasila")
    assert len(hl.editor_bagian.baris_widget) == 3
    hl.editor_bagian.baris_widget[2]["hapus"].click()  # hapus Uraian
    hl.editor_bagian.baris_widget[1]["naik"].click()   # naikkan Isian di atas PG
    assert hl.editor_bagian.bagian() == [
        {"jenis": "isian", "jumlah": 10},
        {"jenis": "pg", "jumlah": 20},
    ]
    assert hl.simpan() is True

    # 2. + Mapel baru: buat B. Arab dengan susunan Isian 5 -> PG 20 -> Isian 10 -> Uraian 5
    hl._pilih("__baru__")
    hl.nama.setText("B. Arab")
    hl.editor_bagian.tombol_tambah["isian"].click()  # append Isian 5 di indeks 3
    hl.editor_bagian.baris_widget[3]["naik"].click()  # 3 -> 2 (di atas Uraian)
    hl.editor_bagian.baris_widget[2]["naik"].click()  # 2 -> 1 (di atas Isian 10, tidak tergabung saat edit!)
    hl.editor_bagian.baris_widget[1]["naik"].click()  # 1 -> 0 (paling atas, sebelum PG 20)
    assert hl.editor_bagian.bagian() == [
        {"jenis": "isian", "jumlah": 5},
        {"jenis": "pg", "jumlah": 20},
        {"jenis": "isian", "jumlah": 10},
        {"jenis": "uraian", "jumlah": 5},
    ]
    assert hl.simpan() is True
    assert ctx.ujian("B. Arab").susunan()["bagian"] == [
        {"jenis": "isian", "jumlah": 5},
        {"jenis": "pg", "jumlah": 20},
        {"jenis": "isian", "jumlah": 10},
        {"jenis": "uraian", "jumlah": 5},
    ]

    # Cek Kunci jawaban B. Arab: 4 kartu sesuai urutan A, B, C, D
    win.ke("kunci")
    hk = win.halaman["kunci"]
    assert hk.mapel == "B. Arab"
    judul_seksi = [k.findChild(QLabel, "judulKartu").text() for k in hk.kartu_seksi]
    assert len(judul_seksi) == 4
    assert "A. Isian" in judul_seksi[0] and "No. 1–5" in judul_seksi[0]
    assert "B. Pilihan ganda" in judul_seksi[1] and "No. 6–25" in judul_seksi[1]
    assert "C. Isian" in judul_seksi[2] and "No. 26–35" in judul_seksi[2]
    assert "D. Uraian" in judul_seksi[3] and "No. 36–40" in judul_seksi[3]

    # 3. Mapel yang sudah tersimpan (Pancasila): tambah + Uraian -> otomatis jadi v2
    win.ke("lembar")
    hl._pilih("Pancasila")
    assert hl.editor_bagian.bagian() == [
        {"jenis": "isian", "jumlah": 10},
        {"jenis": "pg", "jumlah": 20},
    ]
    hl.editor_bagian.tombol_tambah["uraian"].click()
    assert "v2.pdf" in hl.info.text()
    assert hl.simpan() is True
    assert ctx.ujian("Pancasila").versi_terakhir() == 2

    win.close()
    ctx.tutup_semua()


def test_zoom_isi_dan_tutup_buka_sidebar(qapp, tmp_path):
    """Zoom area isi (80%-160%) tidak mengubah sidebar, serta tombol & Ctrl+B tutup/buka sidebar tersimpan."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QKeyEvent, QWheelEvent

    from asisten_ljk.ui.gaya import ZOOM_MAKS, ZOOM_MIN, skalakan_qss

    # 1. Uji skalakan_qss
    contoh = "QWidget { font-size: 14px; padding: 10px 0px; border: 1px solid #000; }"
    assert skalakan_qss(contoh, 1.0) == contoh
    qss_120 = skalakan_qss(contoh, 1.2)
    assert "17px" in qss_120
    assert "12px 0px" in qss_120
    assert "border: 1px solid" in qss_120

    # 2. Buat jendela & uji Ctrl + mouse wheel hanya mengubah area isi (sidebar tetap 232px)
    jalur_peng = tmp_path / "pengaturan.json"
    peng = Pengaturan(jalur_peng)
    peng.data["folder_data"] = str(tmp_path / "data")
    ctx = Konteks(peng)
    win = Jendela(ctx)
    win.show()
    QApplication.processEvents()

    assert win.sisi.width() == 232
    assert win.sisi.isVisibleTo(win)
    assert not win.rel_kiri.isVisibleTo(win)
    win.ke("absen")
    hal_absen = win.halaman["absen"]
    assert hal_absen.isi.maximumWidth() == 900

    def _kirim_wheel(dy: int, ctrl: bool = True):
        ev = QWheelEvent(
            QPointF(100, 100),
            QPointF(100, 100),
            QPoint(0, 0),
            QPoint(0, dy),
            Qt.NoButton,
            Qt.ControlModifier if ctrl else Qt.NoModifier,
            Qt.NoScrollPhase,
            False,
        )
        QApplication.sendEvent(hal_absen, ev)
        QApplication.processEvents()
        return ev

    # Tanpa Ctrl tidak boleh mengubah zoom
    _kirim_wheel(120, ctrl=False)
    assert win._zoom_persen == 100

    # Ctrl + scroll ke atas -> 110%, lalu 120% (sidebar tetap 232px, area isi membesar)
    ev1 = _kirim_wheel(120, ctrl=True)
    assert ev1.isAccepted()
    assert win._zoom_persen == 110
    _kirim_wheel(120, ctrl=True)
    assert win._zoom_persen == 120
    assert win.sisi.width() == 232
    assert qapp.font().pixelSize() == 14
    assert win.tumpuk.font().pixelSize() == round(14 * 1.2)
    assert hal_absen.isi.maximumWidth() == round(900 * 1.2)
    assert win._toast_zoom.text() == "Zoom isi 120%"

    # Ctrl + scroll ke bawah -> 110%
    _kirim_wheel(-120, ctrl=True)
    assert win._zoom_persen == 110

    # Pintasan keyboard: Ctrl + + -> 120%, Ctrl + - -> 110%, Ctrl + 0 -> 100%
    QApplication.sendEvent(hal_absen, QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Plus, Qt.ControlModifier))
    assert win._zoom_persen == 120
    QApplication.sendEvent(hal_absen, QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Minus, Qt.ControlModifier))
    assert win._zoom_persen == 110
    QApplication.sendEvent(hal_absen, QKeyEvent(QKeyEvent.KeyPress, Qt.Key_0, Qt.ControlModifier))
    assert win._zoom_persen == 100
    assert hal_absen.isi.maximumWidth() == 900
    assert win.tumpuk.font().pixelSize() == 14
    assert win.tumpuk.styleSheet() == ""

    # Batas clamping 80% .. 160%
    assert win.atur_zoom(250, tampil_toast=False) == ZOOM_MAKS
    assert win.atur_zoom(30, tampil_toast=False) == ZOOM_MIN

    # 3. Uji tombol tutup / buka sidebar & pintasan Ctrl+B
    win.b_tutup_sidebar.click()
    QApplication.processEvents()
    assert win.sidebar_tertutup is True
    assert not win.sisi.isVisibleTo(win)
    assert win.rel_kiri.isVisibleTo(win)

    win.b_buka_sidebar.click()
    QApplication.processEvents()
    assert win.sidebar_tertutup is False
    assert win.sisi.isVisibleTo(win)
    assert not win.rel_kiri.isVisibleTo(win)

    QApplication.sendEvent(hal_absen, QKeyEvent(QKeyEvent.KeyPress, Qt.Key_B, Qt.ControlModifier))
    QApplication.processEvents()
    assert win.sidebar_tertutup is True
    assert not win.sisi.isVisibleTo(win)

    # 4. Simpan & muat ulang saat jendela dibuka lagi
    assert win.atur_zoom(130, tampil_toast=False) == 130
    win.close()
    ctx.tutup_semua()

    peng2 = Pengaturan(jalur_peng)
    assert peng2.zoom_ui == 130
    assert peng2.sidebar_tutup is True
    ctx2 = Konteks(peng2)
    win2 = Jendela(ctx2)
    win2.show()
    QApplication.processEvents()
    assert win2._zoom_persen == 130
    assert win2.sidebar_tertutup is True
    assert not win2.sisi.isVisibleTo(win2)
    assert win2.rel_kiri.isVisibleTo(win2)
    assert win2.sisi.minimumWidth() == 232
    win2.atur_zoom(100, tampil_toast=False, simpan=False)
    win2.close()
    ctx2.tutup_semua()


def _soal_txt(p: Path, mapel: str, n_pg: int, n_isian: int, n_uraian: int) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    baris_soal = [f"Mata Pelajaran: {mapel}", "I. Pilihan Ganda"]
    no = 1
    for _ in range(n_pg):
        baris_soal += [f"{no}. Pertanyaan pilihan ganda nomor {no} adalah ...", "A. satu B. dua C. tiga D. empat"]
        no += 1
    baris_soal.append("II. Isian Singkat")
    for _ in range(n_isian):
        baris_soal.append(f"{no}. Isilah titik-titik nomor {no} ...")
        no += 1
    baris_soal.append("III. Uraian")
    for _ in range(n_uraian):
        baris_soal.append(f"{no}. Jelaskan jawaban nomor {no}!")
        no += 1
    p.write_text("\n".join(baris_soal) + "\n", encoding="utf-8")
    return p


def test_ui_upload_soal_banyak_mapel_sekaligus(tmp_path):
    from asisten_ljk.data import NAMA_DB
    from bantu import pengaturan

    QApplication.instance() or QApplication([])
    peng = pengaturan(tmp_path)
    ctx = Konteks(peng)
    win = Jendela(ctx)
    win.show()
    QApplication.processEvents()
    win.ke("upload_soal")
    hu = win.halaman["upload_soal"]
    assert _tombol_teks(hu, "+ Pilih folder banyak mapel...") is not None

    akar = tmp_path / "Sumber ASAS" / "Kelas 3 A"
    _soal_txt(akar / "4. B Indo" / "Scan Soal" / "soal.txt", "Bahasa Indonesia", 4, 2, 1)
    _soal_txt(akar / "7. Matematika" / "Soal" / "soal.txt", "Matematika", 3, 2, 2)
    _soal_txt(akar / "8. IPAS" / "Soal" / "soal.txt", "IPAS", 5, 0, 1)
    (akar / "7. Matematika" / "Lembar jawab" / "PG").mkdir(parents=True)

    assert hu.atur_folder_banyak(akar) == 3
    assert hu.daftar.count() == 3
    assert hu.b_analisis.text() == "Analisis semua mapel (3)"

    hu.mulai_analisis()
    assert hu._pekerja is not None
    hu._pekerja.wait(60000)
    for _ in range(20):
        QApplication.processEvents()
        if hu._pekerja is None:
            break
    assert hu._pekerja is None
    assert hu.kartu_banyak.isVisibleTo(hu)
    assert hu.tabel_banyak.rowCount() == 3
    assert [e.text() for e in hu.e_mapel_banyak] == ["Bahasa Indonesia", "Matematika", "IPAS"]
    assert "4 PG" in hu.tabel_banyak.item(0, 2).text()
    assert hu.tabel_banyak.item(2, 4).text() == "Siap"
    _ambil_screenshot(win, "03c_upload_soal_banyak")

    # Nama kembar (sinonim) ditolak agar lembar jawab tidak saling menimpa
    hu.e_mapel_banyak[1].setText("B. Indonesia")
    assert hu.simpan_banyak() is False
    assert "dianggap mapel yang sama" in hu.pesan_banyak.text()
    hu.e_mapel_banyak[1].setText("Matematika")

    assert hu.simpan_banyak() is True
    assert hu.kartu_selesai.isVisibleTo(hu)
    assert "3 mapel" in hu.pesan_selesai.text()
    for nama in ("Bahasa Indonesia", "Matematika", "IPAS"):
        assert (ctx.folder_kelas / nama / NAMA_DB).is_file(), nama
    u = Ujian(ctx.folder_kelas / "Matematika")
    assert u.layout(u.versi_terakhir())["susunan"]["pg"] == 3
    u.tutup()

    # Kembali ke mode 1 mapel: pilihan folder dikosongkan
    hu.tambah_berkas([akar / "8. IPAS" / "Soal" / "soal.txt"])
    assert hu.kelompok == [] and not hu.kartu_banyak.isVisibleTo(hu)
    assert hu.b_analisis.text() == "Analisis soal"
    win.close()
    ctx.tutup_semua()

