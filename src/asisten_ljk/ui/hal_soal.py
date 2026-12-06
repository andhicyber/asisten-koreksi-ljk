"""Halaman Upload soal: unggah naskah soal -> lembar jawab & kunci jawaban dibuat otomatis."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QHBoxLayout, QHeaderView, QLineEdit, QListWidget,
                               QProgressBar, QTableWidgetItem, QVBoxLayout, QWidget)

from ..ai import PENYEDIA
from ..lembar import BATAS, nomor_soal, rencana_halaman
from ..soal import HasilSoal, sesuaikan_hasil_soal, terapkan_hasil_soal
from .gaya import (Langkah, Pesan, baris, buka, isi_tinggi_tabel, kartu, kartu_judul, kepala_halaman, kolom, label,
                   tabel_bersih, tombol)
from .hal_dasar import Halaman
from .pekerja import PekerjaAnalisisSoal


class HalSoal(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.v.addWidget(kepala_halaman(
            "Upload soal",
            "Unggah naskah soal (PDF, Word .docx, TXT, atau foto/scan). Lembar jawab dan kunci jawaban dibuat "
            "otomatis, dan tetap dapat diubah di sini maupun di menu Buat lembar jawab serta Kunci jawaban.",
        ))

        self.pesan_ident = Pesan()
        self.v.addWidget(self.pesan_ident)

        self.berkas: list[Path] = []
        self.hasil: HasilSoal | None = None
        self.pdf_terakhir: Path | None = None
        self._pekerja: PekerjaAnalisisSoal | None = None
        self._isi_ulang = False

        # --- Kartu 1: Pilih & analisis berkas soal ---
        k1 = QVBoxLayout()
        k1.setSpacing(12)
        self.info_mode = Pesan()
        k1.addWidget(self.info_mode)
        self.b_ke_ai = tombol("Buka Pengaturan AI", lambda: self.ke.emit("ai"), "tautan")
        self.b_ke_ai.hide()
        k1.addWidget(baris(self.b_ke_ai))

        self.daftar = QListWidget()
        self.daftar.setMaximumHeight(76)
        self.daftar.setStyleSheet("QListWidget { border: 1px solid #E2E7F0; border-radius: 8px; padding: 4px; background: #F8FAFC; }")
        self.daftar.hide()
        k1.addWidget(self.daftar)

        self.b_kosong = tombol("Kosongkan", self._kosongkan, "tautan")
        self.b_kosong.hide()
        k1.addWidget(baris(
            tombol("+ Pilih file soal...", self.pilih_berkas),
            self.b_kosong,
            jarak=8,
        ))
        k1.addWidget(label(
            "Format yang didukung: <b>PDF</b> (teks atau hasil scan), <b>Word (.docx)</b>, <b>teks (.txt)</b>, "
            "dan <b>gambar</b> (JPG, PNG, WEBP). Bisa pilih beberapa halaman sekaligus.",
            "kecil",
        ))

        self.kemajuan = QProgressBar()
        self.kemajuan.setRange(0, 0)
        self.kemajuan.setFixedHeight(8)
        self.kemajuan.setTextVisible(False)
        self.kemajuan.hide()
        k1.addWidget(self.kemajuan)

        self.status_analisis = label("", "kecil")
        self.status_analisis.hide()
        k1.addWidget(self.status_analisis)

        self.pesan_analisis = Pesan()
        k1.addWidget(self.pesan_analisis)

        self.b_analisis = tombol("Analisis soal", self.mulai_analisis, "utama")
        self.b_analisis.setEnabled(False)
        k1.addWidget(baris(self.b_analisis))

        kartu1 = kartu(k1, margin=22)
        kartu1.setMaximumWidth(860)
        self.v.addWidget(kartu1)

        # --- Kartu 2: Pratinjau hasil & sesuaikan jumlah sebelum simpan ---
        k2 = QVBoxLayout()
        k2.setSpacing(14)

        self.l_info_baca = label("", "kecil")
        self.l_info_baca.hide()
        k2.addWidget(self.l_info_baca)

        self.e_mapel = QLineEdit()
        self.e_mapel.setPlaceholderText("contoh: Matematika")
        self.e_mapel.setMinimumHeight(40)
        self.l_kelas = label("", "kotakAbu", wrap=False)
        self.l_kelas.setMinimumHeight(40)
        atas = QHBoxLayout()
        atas.setSpacing(14)
        atas.addWidget(kolom("Nama mapel", self.e_mapel, "Bisa diubah sebelum menyimpan"), 2, Qt.AlignTop)
        atas.addWidget(kolom("Kelas", self.l_kelas, "Dari menu Identitas"), 1, Qt.AlignTop)
        k2.addLayout(atas)

        # Kontrol susunan soal yang bisa langsung disesuaikan guru sebelum membuat LJK
        k2.addWidget(label("Susunan soal (bisa langsung disesuaikan bila jumlah berbeda dengan naskah)", "labelKolom"))
        baris_sus = QHBoxLayout()
        baris_sus.setSpacing(16)
        self.spin: dict[str, Langkah] = {}
        self.rentang: dict[str, QWidget] = {}
        for kode, judul in [("pg", "Pilihan ganda"), ("isian", "Isian singkat"), ("uraian", "Uraian")]:
            s = Langkah(0, BATAS[kode])
            s.valueChanged.connect(self._ubah_susunan)
            self.spin[kode] = s
            rt = label("", "kecil")
            self.rentang[kode] = rt
            col = QVBoxLayout()
            col.setSpacing(4)
            col.addWidget(label(f"<b>{judul}</b>", wrap=False))
            col.addWidget(s)
            col.addWidget(rt)
            baris_sus.addLayout(col)
        # Pilihan opsi PG (A-C / A-D)
        col_opsi = QVBoxLayout()
        col_opsi.setSpacing(4)
        col_opsi.addWidget(label("<b>Pilihan PG</b>", wrap=False))
        self.opsi = QButtonGroup(self)
        row_opsi = QHBoxLayout()
        row_opsi.setSpacing(6)
        for t in ("A–C", "A–D"):
            b = tombol(t, nama="opsiPG")
            b.setCheckable(True)
            self.opsi.addButton(b)
            row_opsi.addWidget(b)
        self.opsi.buttonClicked.connect(lambda _: self._ubah_susunan())
        col_opsi.addLayout(row_opsi)
        col_opsi.addWidget(label("Opsi huruf", "kecil"))
        baris_sus.addLayout(col_opsi)
        baris_sus.addStretch(1)
        k2.addLayout(baris_sus)

        self.ringkasan_susunan = label("", "kotakAbu")
        k2.addWidget(self.ringkasan_susunan)

        self.catatan_hasil = Pesan()
        k2.addWidget(self.catatan_hasil)

        self.tabel_kunci = tabel_bersih(["NO.", "JENIS", "USULAN KUNCI / PEDOMAN"])
        hh = self.tabel_kunci.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.tabel_kunci.setColumnWidth(0, 64)
        self.tabel_kunci.verticalHeader().setDefaultSectionSize(36)
        k2.addWidget(label("Pratinjau kunci jawaban (bisa diubah lagi di menu Kunci jawaban)", "labelKolom"))
        k2.addWidget(self.tabel_kunci)

        self.pesan_simpan = Pesan()
        k2.addWidget(self.pesan_simpan)

        self.b_simpan = tombol("Buat Lembar Jawab & Simpan Kunci", self.simpan_otomatis, "utama")
        k2.addWidget(baris(self.b_simpan))

        self.kartu_hasil = kartu_judul("Hasil analisis naskah soal", None, k2, margin=22)
        self.kartu_hasil.setMaximumWidth(860)
        self.kartu_hasil.hide()
        self.v.addWidget(self.kartu_hasil)

        # --- Kartu 3: Berhasil disimpan ---
        k3 = QVBoxLayout()
        k3.setSpacing(12)
        self.pesan_selesai = Pesan()
        k3.addWidget(self.pesan_selesai)
        self.b_buka_pdf = tombol("Buka PDF lembar jawab", self._buka_pdf)
        k3.addWidget(baris(
            tombol("Ubah di Buat lembar jawab", lambda: self.ke.emit("lembar"), "utama"),
            tombol("Periksa di Kunci jawaban", lambda: self.ke.emit("kunci")),
            self.b_buka_pdf,
            jarak=8,
        ))
        self.kartu_selesai = kartu(k3, margin=20)
        self.kartu_selesai.setMaximumWidth(860)
        self.kartu_selesai.hide()
        self.v.addWidget(self.kartu_selesai)

        self.v.addStretch(1)

    def segarkan(self):
        self.l_kelas.setText(self.ctx.peng.identitas.get("kelas") or "Belum diisi")
        if not self.ctx.identitas_lengkap():
            self.pesan_ident.tampil(
                "Identitas belum lengkap. Isi kelas dan tahun pelajaran di menu Identitas dulu agar lembar jawab "
                "tersimpan di folder kelas yang benar.",
                "awas",
            )
        else:
            self.pesan_ident.sembunyi()

        ai_p = self.ctx.peng.ai
        kode = ai_p.get("penyedia", "none")
        info = PENYEDIA.get(kode, PENYEDIA["none"])
        model_map = ai_p.get("model", {}) or {}
        model = (model_map.get(kode) if isinstance(model_map, dict) else model_map) or info.get("model", "")
        if kode != "none":
            self.info_mode.tampil(
                f"Mode AI aktif (<b>{info['nama']}</b> · {model}): aplikasi akan membaca naskah soal dan membuat "
                "susunan lembar jawab beserta usulan kunci PG, isian, dan uraian secara otomatis.",
                "biru",
            )
            self.b_ke_ai.hide()
        else:
            self.info_mode.tampil(
                "Mode Tanpa AI: aplikasi tetap membaca susunan soal dari file teks (.docx, .pdf teks, .txt) "
                "serta kunci jika tertulis di dokumen. Untuk soal hasil scan/gambar atau pembuatan kunci otomatis, "
                "aktifkan AI di Pengaturan AI.",
                "awas",
            )
            self.b_ke_ai.show()

    def pilih_berkas(self):
        jalur, _ = QFileDialog.getOpenFileNames(
            self,
            "Pilih file soal",
            "",
            "Dokumen soal (*.pdf *.docx *.txt *.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff)",
        )
        if not jalur:
            return
        self.tambah_berkas([Path(j) for j in jalur])

    def tambah_berkas(self, paths: list[Path]):
        sudah = {str(p) for p in self.berkas}
        for p in paths:
            p = Path(p)
            if str(p) not in sudah:
                self.berkas.append(p)
                sudah.add(str(p))
        self._segarkan_daftar()

    def _kosongkan(self):
        self.berkas.clear()
        self.hasil = None
        self.pdf_terakhir = None
        self.pesan_analisis.sembunyi()
        self.pesan_simpan.sembunyi()
        self.kartu_hasil.hide()
        self.kartu_selesai.hide()
        self._segarkan_daftar()

    def _segarkan_daftar(self):
        self.daftar.clear()
        for p in self.berkas:
            self.daftar.addItem(p.name)
        ada = bool(self.berkas)
        self.daftar.setVisible(ada)
        self.b_kosong.setVisible(ada)
        self.b_analisis.setEnabled(ada and self._pekerja is None)

    def mulai_analisis(self):
        if not self.berkas or self._pekerja is not None:
            return
        self.pesan_analisis.sembunyi()
        self.pesan_simpan.sembunyi()
        self.kartu_hasil.hide()
        self.kartu_selesai.hide()
        self.kemajuan.show()
        self.status_analisis.setText("Sedang membaca dan menganalisis naskah soal...")
        self.status_analisis.show()
        self.b_analisis.setEnabled(False)

        self._pekerja = PekerjaAnalisisSoal(list(self.berkas), dict(self.ctx.peng.ai))
        self._pekerja.selesai.connect(self._selesai_analisis)
        self._pekerja.gagal.connect(self._gagal_analisis)
        self._pekerja.start()

    def _selesai_analisis(self, hasil: HasilSoal):
        self._pekerja = None
        self.kemajuan.hide()
        self.status_analisis.hide()
        self.b_analisis.setEnabled(bool(self.berkas))
        self.tampilkan_hasil(hasil)

    def _gagal_analisis(self, pesan: str):
        self._pekerja = None
        self.kemajuan.hide()
        self.status_analisis.hide()
        self.b_analisis.setEnabled(bool(self.berkas))
        self.pesan_analisis.tampil(f"Gagal menganalisis soal: {pesan}", "galat")

    def _susunan_terpilih(self) -> tuple[int, int, int, str]:
        opsi = "ABC" if any(b.isChecked() and b.text() == "A–C" for b in self.opsi.buttons()) else "ABCD"
        return self.spin["pg"].value(), self.spin["isian"].value(), self.spin["uraian"].value(), opsi

    def _ubah_susunan(self):
        if self._isi_ulang or self.hasil is None:
            return
        pg, isian, uraian, opsi = self._susunan_terpilih()
        if pg + isian + uraian == 0:
            self.ringkasan_susunan.setText("Minimal harus ada 1 soal (PG, Isian, atau Uraian).")
            self.tabel_kunci.setRowCount(0)
            isi_tinggi_tabel(self.tabel_kunci, maks=360)
            return
        self.hasil = sesuaikan_hasil_soal(self.hasil, pg, isian, uraian, opsi)
        self._segarkan_pratinjau_hasil()

    def _segarkan_pratinjau_hasil(self):
        if self.hasil is None:
            return
        sus = self.hasil.susunan
        no = nomor_soal(sus)
        for kode in ("pg", "isian", "uraian"):
            n = no[kode]
            self.rentang[kode].setText(f"No. {n[0]}–{n[-1]}" if n else "Tidak ada")

        opsi_label = "A–C" if sus.get("opsi") == "ABC" else "A–D"
        try:
            hal = len(rencana_halaman(sus))
            teks_hal = f"<b>{hal} halaman</b> A4"
            self._susunan_sah = True
        except ValueError as e:
            teks_hal = f"<span style='color:#B42318'>{e}</span>"
            self._susunan_sah = False
        self.ringkasan_susunan.setText(
            f"<b>{sus['pg']}</b> Pilihan Ganda ({opsi_label}) · "
            f"<b>{sus['isian']}</b> Isian singkat · "
            f"<b>{sus['uraian']}</b> Uraian · {teks_hal}"
        )

        baris_kunci: list[tuple[str, str, str]] = []
        for n, v in sorted(self.hasil.kunci.get("pg", {}).items(), key=lambda x: int(x[0])):
            baris_kunci.append((n, "PG", v or "(belum terisi)"))
        for n, v in sorted(self.hasil.kunci.get("isian", {}).items(), key=lambda x: int(x[0])):
            baris_kunci.append((n, "Isian", v or "(belum terisi)"))
        for n, v in sorted(self.hasil.kunci.get("uraian", {}).items(), key=lambda x: int(x[0])):
            baris_kunci.append((n, "Uraian", v or "(belum terisi)"))

        self.tabel_kunci.setRowCount(len(baris_kunci))
        for i, (no_s, jenis, isi) in enumerate(baris_kunci):
            it_no = QTableWidgetItem(no_s)
            it_no.setTextAlignment(Qt.AlignCenter)
            self.tabel_kunci.setItem(i, 0, it_no)
            self.tabel_kunci.setItem(i, 1, QTableWidgetItem(jenis))
            self.tabel_kunci.setItem(i, 2, QTableWidgetItem(isi))
        isi_tinggi_tabel(self.tabel_kunci, maks=360)

    def tampilkan_hasil(self, hasil: HasilSoal):
        self.hasil = hasil
        self._susunan_sah = True
        self._isi_ulang = True
        self.e_mapel.setText(hasil.mapel)
        sus = hasil.susunan
        for kode in ("pg", "isian", "uraian"):
            self.spin[kode].setValue(sus[kode])
        for b in self.opsi.buttons():
            b.setChecked(b.text() == ("A–C" if sus.get("opsi") == "ABC" else "A–D"))
        self._isi_ulang = False

        if hasil.info_baca:
            self.l_info_baca.setText(hasil.info_baca)
            self.l_info_baca.show()
        else:
            self.l_info_baca.hide()

        if hasil.catatan:
            self.catatan_hasil.tampil(" ".join(hasil.catatan), "oranye" if hasil.sumber == "ai" else "awas")
        else:
            self.catatan_hasil.sembunyi()

        self._segarkan_pratinjau_hasil()
        self.pesan_simpan.sembunyi()
        self.kartu_hasil.show()

    def simpan_otomatis(self):
        if self.hasil is None:
            return False
        pg, isian, uraian, opsi = self._susunan_terpilih()
        if pg + isian + uraian == 0:
            self.pesan_simpan.tampil("Minimal harus ada 1 soal sebelum membuat lembar jawab.", "galat")
            return False
        if not getattr(self, "_susunan_sah", True):
            self.pesan_simpan.tampil("Susunan soal belum muat di lembar. Kurangi jumlah soal.", "galat")
            return False
        if not self.ctx.identitas_lengkap():
            self.pesan_simpan.tampil("Isi Identitas (kelas dan tahun pelajaran) terlebih dahulu.", "galat")
            return False
        mapel = self.e_mapel.text().strip()
        if not mapel:
            self.pesan_simpan.tampil("Isi nama mata pelajaran terlebih dahulu.", "galat")
            return False

        self.hasil = sesuaikan_hasil_soal(self.hasil, pg, isian, uraian, opsi)
        self.ctx.tutup_semua()
        try:
            u, versi, path_pdf, _ = terapkan_hasil_soal(
                self.ctx.folder_kelas,
                self.ctx.peng.identitas,
                self.hasil,
                nama_mapel=mapel,
            )
            folder_mapel = u.folder.name
            nama_resmi = u.mapel
            u.tutup()
        except Exception as e:  # noqa: BLE001
            self.pesan_simpan.tampil(f"Gagal menyimpan lembar jawab dan kunci: {e}", "galat")
            return False

        self.pdf_terakhir = path_pdf
        self.pesan_simpan.sembunyi()
        self.ctx.pilih_mapel(folder_mapel)
        self.ctx.berubah.emit()
        self.pesan_selesai.tampil(
            f"Lembar jawab <b>{nama_resmi}</b> (v{versi}, <code>{path_pdf.name}</code>) dan kunci jawabannya "
            "berhasil dibuat otomatis. Silakan periksa atau ubah di <b>Buat lembar jawab</b> dan <b>Kunci jawaban</b>.",
            "ok",
        )
        self.kartu_selesai.show()
        return True

    def _buka_pdf(self):
        if self.pdf_terakhir and self.pdf_terakhir.exists():
            buka(self.pdf_terakhir)
