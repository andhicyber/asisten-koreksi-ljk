"""Halaman Upload soal: unggah naskah soal -> lembar jawab & kunci jawaban dibuat otomatis."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QHBoxLayout, QHeaderView, QLineEdit, QListWidget,
                               QProgressBar, QTableWidgetItem, QVBoxLayout, QWidget)

from ..ai import PENYEDIA
from ..lembar import normalisasi_bagian, rencana_halaman
from ..data import kunci_nama_mapel
from ..soal import (HasilSoal, kelompokkan_folder_soal, pilih_nama_mapel, sesuaikan_hasil_soal,
                    terapkan_hasil_soal)
from .gaya import (EditorBagianSoal, Pesan, baris, buka, isi_tinggi_tabel, kartu, kartu_judul, kepala_halaman, kolom,
                   label, tabel_bersih, tombol)
from .hal_dasar import Halaman
from .pekerja import PekerjaAnalisisBanyakSoal, PekerjaAnalisisSoal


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
        self._pekerja: PekerjaAnalisisSoal | PekerjaAnalisisBanyakSoal | None = None
        self._isi_ulang = False
        # Mode banyak mapel: [(nama folder mapel, [berkas soal])] dan hasil analisisnya
        self.kelompok: list[tuple[str, list[Path]]] = []
        self.hasil_banyak: list[dict] = []
        self.e_mapel_banyak: list[QLineEdit | None] = []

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
            tombol("+ Pilih folder banyak mapel...", self.pilih_folder_banyak),
            self.b_kosong,
            jarak=8,
        ))
        k1.addWidget(label(
            "Format yang didukung: <b>PDF</b> (teks atau hasil scan), <b>Word (.docx)</b>, <b>teks (.txt)</b>, "
            "dan <b>gambar</b> (JPG, PNG, WEBP). Bisa pilih beberapa halaman sekaligus. "
            "<b>Banyak mapel sekaligus:</b> pilih folder yang berisi 1 subfolder per mapel "
            "(mis. <i>4. B Indo</i>, <i>7. Matematika</i>); folder <i>Soal</i>/<i>Scan Soal</i> di dalamnya "
            "dipakai otomatis dan folder jawaban dilewati.",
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

        # Kontrol urutan & jumlah bagian soal yang bisa langsung disesuaikan guru sebelum membuat LJK
        self.editor_bagian = EditorBagianSoal(
            judul_atas="Urutan bagian soal (mengikuti naskah; bisa ditambah atau diubah urutannya)",
            sub_atas="",
            awalan_nomor="No. ",
            tombol_tambah_di_atas=True,
        )
        self.editor_bagian.berubah.connect(self._ubah_susunan)
        k2.addWidget(self.editor_bagian)

        # Pilihan opsi PG (A-C / A-D)
        row_opsi_bar = QHBoxLayout()
        row_opsi_bar.setSpacing(8)
        row_opsi_bar.addWidget(
            label("<b>Pilihan PG</b> <span style='font-weight:400; color:#56627A'>(opsi huruf)</span>", wrap=False), 1
        )
        self.opsi = QButtonGroup(self)
        for t in ("A–C", "A–D"):
            b = tombol(t, nama="opsiPG")
            b.setCheckable(True)
            self.opsi.addButton(b)
            row_opsi_bar.addWidget(b)
        self.opsi.buttonClicked.connect(lambda _: self._ubah_susunan())
        k2.addLayout(row_opsi_bar)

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
        k2.addWidget(label("Pratinjau kunci jawaban (urut sesuai bagian di atas; bisa diubah lagi di menu Kunci jawaban)", "labelKolom"))
        k2.addWidget(self.tabel_kunci)

        self.pesan_simpan = Pesan()
        k2.addWidget(self.pesan_simpan)

        self.b_simpan = tombol("Buat Lembar Jawab & Simpan Kunci", self.simpan_otomatis, "utama")
        k2.addWidget(baris(self.b_simpan))

        self.kartu_hasil = kartu_judul("Hasil analisis naskah soal", None, k2, margin=22)
        self.kartu_hasil.setMaximumWidth(860)
        self.kartu_hasil.hide()
        self.v.addWidget(self.kartu_hasil)

        # --- Kartu 2b: Ringkasan hasil analisis banyak mapel ---
        kb = QVBoxLayout()
        kb.setSpacing(14)
        kb.addWidget(label(
            "Periksa nama mapel dan susunan soal tiap mapel. Nama mapel bisa diubah langsung di tabel; susunan "
            "dan kunci tetap bisa diubah per mapel di menu <b>Buat lembar jawab</b> dan <b>Kunci jawaban</b>.",
            "kecil",
        ))
        self.tabel_banyak = tabel_bersih(["NAMA MAPEL", "BERKAS", "SUSUNAN SOAL", "KUNCI", "STATUS"])
        hb = self.tabel_banyak.horizontalHeader()
        hb.setSectionResizeMode(0, QHeaderView.Fixed)
        hb.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hb.setSectionResizeMode(2, QHeaderView.Stretch)
        hb.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hb.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.tabel_banyak.setColumnWidth(0, 200)
        self.tabel_banyak.verticalHeader().setDefaultSectionSize(48)
        kb.addWidget(self.tabel_banyak)
        self.pesan_banyak = Pesan()
        kb.addWidget(self.pesan_banyak)
        self.b_simpan_banyak = tombol("Buat Semua Lembar Jawab & Simpan Kunci", self.simpan_banyak, "utama")
        kb.addWidget(baris(self.b_simpan_banyak))
        self.kartu_banyak = kartu_judul("Hasil analisis banyak mapel", None, kb, margin=22)
        self.kartu_banyak.setMaximumWidth(860)
        self.kartu_banyak.hide()
        self.v.addWidget(self.kartu_banyak)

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
                "Mode Tanpa AI: aplikasi mendeteksi susunan soal otomatis dari file teks (.docx, .pdf, .txt) "
                "maupun hasil scan/CamScanner (OCR bawaan). Untuk membuat usulan kunci jawaban otomatis, "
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
        if self.kelompok:
            self.kelompok = []
            self.hasil_banyak = []
            self.kartu_banyak.hide()
        sudah = {str(p) for p in self.berkas}
        for p in paths:
            p = Path(p)
            if str(p) not in sudah:
                self.berkas.append(p)
                sudah.add(str(p))
        self._segarkan_daftar()

    def pilih_folder_banyak(self):
        jalur = QFileDialog.getExistingDirectory(self, "Pilih folder yang berisi subfolder soal per mapel")
        if jalur:
            self.atur_folder_banyak(Path(jalur))

    def atur_folder_banyak(self, akar: Path) -> int:
        """Pindai folder induk -> daftar mapel beserta berkas soalnya (mode banyak mapel)."""
        self._kosongkan()
        try:
            kelompok = kelompokkan_folder_soal(akar)
        except Exception as e:  # noqa: BLE001
            self.pesan_analisis.tampil(f"Gagal membaca folder: {e}", "galat")
            return 0
        if not kelompok:
            self.pesan_analisis.tampil(
                "Tidak ditemukan berkas soal di folder ini. Pastikan tiap mapel punya subfolder sendiri berisi "
                "berkas soal (PDF, Word, TXT, atau gambar), boleh di dalam folder bernama <i>Soal</i>.",
                "awas",
            )
            return 0
        self.kelompok = kelompok
        self._segarkan_daftar()
        return len(kelompok)

    def _kosongkan(self):
        self.berkas.clear()
        self.kelompok = []
        self.hasil_banyak = []
        self.hasil = None
        self.pdf_terakhir = None
        self.pesan_analisis.sembunyi()
        self.pesan_simpan.sembunyi()
        self.kartu_hasil.hide()
        self.kartu_banyak.hide()
        self.kartu_selesai.hide()
        self._segarkan_daftar()

    def _segarkan_daftar(self):
        self.daftar.clear()
        if self.kelompok:
            for nama, bs in self.kelompok:
                self.daftar.addItem(f"{nama} — {len(bs)} berkas soal")
            self.b_analisis.setText(f"Analisis semua mapel ({len(self.kelompok)})")
        else:
            for p in self.berkas:
                self.daftar.addItem(p.name)
            self.b_analisis.setText("Analisis soal")
        self.daftar.setMaximumHeight(150 if self.kelompok else 76)
        ada = bool(self.berkas or self.kelompok)
        self.daftar.setVisible(ada)
        self.b_kosong.setVisible(ada)
        self.b_analisis.setEnabled(ada and self._pekerja is None)

    def mulai_analisis(self):
        if self.kelompok:
            self.mulai_analisis_banyak()
            return
        if not self.berkas or self._pekerja is not None:
            return
        self.pesan_analisis.sembunyi()
        self.pesan_simpan.sembunyi()
        self.kartu_hasil.hide()
        self.kartu_banyak.hide()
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

    # ------------------------------------------------------------------
    # Mode banyak mapel
    # ------------------------------------------------------------------
    def mulai_analisis_banyak(self):
        if not self.kelompok or self._pekerja is not None:
            return
        self.pesan_analisis.sembunyi()
        self.kartu_hasil.hide()
        self.kartu_banyak.hide()
        self.kartu_selesai.hide()
        self.kemajuan.setRange(0, len(self.kelompok))
        self.kemajuan.setValue(0)
        self.kemajuan.show()
        self.status_analisis.setText("Menyiapkan analisis semua mapel...")
        self.status_analisis.show()
        self.b_analisis.setEnabled(False)

        self._pekerja = PekerjaAnalisisBanyakSoal(list(self.kelompok), dict(self.ctx.peng.ai))
        self._pekerja.kemajuan.connect(self._kemajuan_banyak)
        self._pekerja.selesai.connect(self._selesai_banyak)
        self._pekerja.start()

    def _kemajuan_banyak(self, i: int, n: int, nama: str):
        self.kemajuan.setValue(i)
        if nama:
            self.status_analisis.setText(f"Menganalisis mapel {i + 1} dari {n}: <b>{nama}</b>...")

    def _selesai_banyak(self, hasil: list):
        self._pekerja = None
        self.kemajuan.hide()
        self.kemajuan.setRange(0, 0)
        self.status_analisis.hide()
        self.b_analisis.setEnabled(bool(self.kelompok))
        self.tampilkan_hasil_banyak(hasil)

    def tampilkan_hasil_banyak(self, hasil: list[dict]):
        self.hasil_banyak = hasil
        self.e_mapel_banyak = []
        t = self.tabel_banyak
        t.setRowCount(0)
        t.setRowCount(len(hasil))
        for i, h in enumerate(hasil):
            hs: HasilSoal | None = h["hasil"]
            it_berkas = QTableWidgetItem(f"{len(h['berkas'])} berkas")
            it_berkas.setToolTip("\n".join(p.name for p in h["berkas"]))
            t.setItem(i, 1, it_berkas)
            if hs is None:
                self.e_mapel_banyak.append(None)
                t.setItem(i, 0, QTableWidgetItem(h["folder"]))
                t.setItem(i, 2, QTableWidgetItem(f"Gagal dianalisis: {h['galat']}"))
                t.setItem(i, 3, QTableWidgetItem("–"))
                t.setItem(i, 4, QTableWidgetItem("Dilewati"))
                continue
            e = QLineEdit(pilih_nama_mapel(h["folder"], hs.mapel))
            e.setMinimumHeight(34)
            self.e_mapel_banyak.append(e)
            t.setCellWidget(i, 0, e)
            sus = hs.susunan
            opsi_label = "A–C" if sus.get("opsi") == "ABC" else "A–D"
            try:
                hal = f"{len(rencana_halaman(sus))} hal."
                status = "Siap"
            except ValueError:
                hal = "tidak muat"
                status = "Terlalu banyak soal"
            t.setItem(i, 2, QTableWidgetItem(
                f"{sus['pg']} PG ({opsi_label}) · {sus['isian']} Isian · {sus['uraian']} Uraian · {hal}"))
            semua = [v for jenis in ("pg", "isian", "uraian") for v in hs.kunci.get(jenis, {}).values()]
            terisi = sum(1 for v in semua if v)
            t.setItem(i, 3, QTableWidgetItem(f"{terisi}/{len(semua)} terisi"))
            t.setItem(i, 4, QTableWidgetItem(status))
        isi_tinggi_tabel(t, maks=480)
        self.pesan_banyak.sembunyi()
        ok = sum(1 for h in hasil if h["hasil"] is not None)
        self.b_simpan_banyak.setEnabled(ok > 0)
        if ok < len(hasil):
            self.pesan_banyak.tampil(
                f"{len(hasil) - ok} mapel gagal dianalisis dan akan dilewati. Mapel tersebut bisa diunggah "
                "ulang satu per satu lewat <b>+ Pilih file soal...</b>.",
                "awas",
            )
        self.kartu_banyak.show()

    def simpan_banyak(self) -> bool:
        if not self.hasil_banyak:
            return False
        if not self.ctx.identitas_lengkap():
            self.pesan_banyak.tampil("Isi Identitas (kelas dan tahun pelajaran) terlebih dahulu.", "galat")
            return False

        rencana: list[tuple[str, HasilSoal]] = []
        for h, e in zip(self.hasil_banyak, self.e_mapel_banyak):
            if h["hasil"] is None or e is None:
                continue
            nama = e.text().strip()
            if not nama:
                self.pesan_banyak.tampil(f"Nama mapel untuk folder <b>{h['folder']}</b> masih kosong.", "galat")
                return False
            try:
                rencana_halaman(h["hasil"].susunan)
            except ValueError:
                self.pesan_banyak.tampil(
                    f"Susunan soal <b>{nama}</b> tidak muat di lembar. Unggah mapel ini sendiri lewat "
                    "<b>+ Pilih file soal...</b> lalu kurangi jumlah soalnya.",
                    "galat",
                )
                return False
            rencana.append((nama, h["hasil"]))

        dipakai: dict[str, str] = {}
        for nama, _ in rencana:
            k = kunci_nama_mapel(nama)
            if k in dipakai:
                self.pesan_banyak.tampil(
                    f"Nama mapel <b>{dipakai[k]}</b> dan <b>{nama}</b> dianggap mapel yang sama. "
                    "Ubah salah satu nama agar lembar jawabnya tidak saling menimpa.",
                    "galat",
                )
                return False
            dipakai[k] = nama

        self.ctx.tutup_semua()
        tersimpan: list[str] = []
        galat: list[str] = []
        folder_terakhir = None
        for nama, hs in rencana:
            try:
                u, versi, path_pdf, _ = terapkan_hasil_soal(
                    self.ctx.folder_kelas, self.ctx.peng.identitas, hs, nama_mapel=nama,
                )
                folder_terakhir = u.folder.name
                tersimpan.append(f"<b>{u.mapel}</b> (v{versi}, <code>{path_pdf.name}</code>)")
                self.pdf_terakhir = path_pdf
                u.tutup()
            except Exception as e:  # noqa: BLE001
                galat.append(f"{nama}: {e}")

        if folder_terakhir:
            self.ctx.pilih_mapel(folder_terakhir)
            self.ctx.berubah.emit()
        if galat:
            self.pesan_banyak.tampil("Sebagian mapel gagal disimpan: " + "; ".join(galat), "galat")
        else:
            self.pesan_banyak.sembunyi()
        if not tersimpan:
            return False
        self.b_buka_pdf.hide()
        self.pesan_selesai.tampil(
            f"Lembar jawab dan kunci jawaban untuk <b>{len(tersimpan)} mapel</b> berhasil dibuat otomatis: "
            + ", ".join(tersimpan)
            + ". Silakan periksa atau ubah per mapel di <b>Buat lembar jawab</b> dan <b>Kunci jawaban</b>.",
            "ok",
        )
        self.kartu_selesai.show()
        return not galat

    def _susunan_terpilih(self) -> tuple[list[dict], int, int, int, str]:
        opsi = "ABC" if any(b.isChecked() and b.text() == "A–C" for b in self.opsi.buttons()) else "ABCD"
        bag = self.editor_bagian.bagian()
        pg = sum(b["jumlah"] for b in bag if b["jenis"] == "pg")
        isian = sum(b["jumlah"] for b in bag if b["jenis"] == "isian")
        uraian = sum(b["jumlah"] for b in bag if b["jenis"] == "uraian")
        return bag, pg, isian, uraian, opsi

    def _ubah_susunan(self):
        if self._isi_ulang or self.hasil is None:
            return
        bag, pg, isian, uraian, opsi = self._susunan_terpilih()
        if pg + isian + uraian == 0:
            self.ringkasan_susunan.setText("Minimal harus ada 1 soal (PG, Isian, atau Uraian).")
            self.tabel_kunci.setRowCount(0)
            isi_tinggi_tabel(self.tabel_kunci, maks=360)
            return
        self.hasil = sesuaikan_hasil_soal(self.hasil, pg, isian, uraian, opsi, bagian=bag)
        self._segarkan_pratinjau_hasil()

    def _segarkan_pratinjau_hasil(self):
        if self.hasil is None:
            return
        sus = self.hasil.susunan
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
        for n, v in self.hasil.kunci.get("pg", {}).items():
            baris_kunci.append((n, "PG", v or "(belum terisi)"))
        for n, v in self.hasil.kunci.get("isian", {}).items():
            baris_kunci.append((n, "Isian", v or "(belum terisi)"))
        for n, v in self.hasil.kunci.get("uraian", {}).items():
            baris_kunci.append((n, "Uraian", v or "(belum terisi)"))
        baris_kunci.sort(key=lambda x: int(x[0]))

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
        self.editor_bagian.atur(normalisasi_bagian(sus))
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
        bag, pg, isian, uraian, opsi = self._susunan_terpilih()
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

        self.hasil = sesuaikan_hasil_soal(self.hasil, pg, isian, uraian, opsi, bagian=bag)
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
        self.b_buka_pdf.show()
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
