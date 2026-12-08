"""Halaman Buat lembar jawab dan Kunci jawaban."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget)

from ..data import Ujian
from ..lembar import buat_lembar, normalisasi_bagian, normalisasi_susunan, rencana_halaman
from ..nilai import bobot_kunci, bobot_otomatis, kunci_lengkap, skor_maks
from .gaya import (AlurLayout, BarisPil, EditorBagianSoal, Pesan, angka, baris, buka, chip, kartu, kartu_judul,
                   kepala_halaman, kolom, label, pemisah, pixmap_dari, tombol, tanya)
from .hal_dasar import Halaman

BARU = "__baru__"
# Mapel SD Kurikulum Merdeka, ditawarkan sebagai usulan bila belum dibuat (nama tetap bisa diubah guru).
MAPEL_SD = ("Pancasila", "B. Indonesia", "Matematika", "IPAS", "PJOK", "Seni Budaya", "B. Inggris",
            "Pend. Agama", "B. Sunda")
SAMA = {"ppkn": "pancasila", "pendidikanpancasila": "pancasila", "bahasaindonesia": "bindonesia",
        "mtk": "matematika", "sbdp": "senibudaya", "senidanbudaya": "senibudaya", "bahasainggris": "binggris",
        "pai": "pendagama", "pendidikanagama": "pendagama",
        "bahasasunda": "bsunda", "basasunda": "bsunda", "bahasadaerah": "bsunda", "bdaerah": "bsunda"}


def _kunci_nama(t: str) -> str:
    k = "".join(c for c in t.lower() if c.isalnum())
    return SAMA.get(k, k)


def _pil_mapel(ctx, dengan_baru=False):
    ada = ctx.daftar_mapel()
    daftar = [(m, m) for m in ada]
    if dengan_baru:
        sudah = {_kunci_nama(m) for m in ada}
        daftar += [("~" + n, n) for n in MAPEL_SD if _kunci_nama(n) not in sudah]
        daftar.append((BARU, "+ Mapel baru"))
    return daftar


class HalLembar(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.v.addWidget(kepala_halaman(
            "Buat lembar jawab", "A4, 1–3 halaman sesuai jumlah soal. PDF dan file layout selalu dibuat berpasangan.",
            [tombol("Unduh PDF", self.unduh, "utama"), tombol("Cetak", self.cetak)]))
        self.pil = BarisPil()
        self.pil.dipilih.connect(self._pilih)
        self.v.addWidget(self.pil)

        kiri = QWidget()
        g = QVBoxLayout(kiri)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(14)
        self.catatan_lama = Pesan()
        g.addWidget(self.catatan_lama)
        self.nama = QLineEdit()
        self.nama.setPlaceholderText("contoh: Pancasila")
        self.nama.setMinimumHeight(40)
        self.nama.textChanged.connect(lambda _: self._ubah())
        self.kelas = label("", "kotakAbu", wrap=False)
        self.kelas.setMinimumHeight(40)
        atas = QHBoxLayout()
        atas.setSpacing(12)
        atas.addWidget(kolom("Nama mapel", self.nama), 1, Qt.AlignTop)
        atas.addWidget(kolom("Kelas", self.kelas, "Dari menu Identitas"), 1, Qt.AlignTop)
        g.addLayout(atas)
        self.editor_bagian = EditorBagianSoal(
            judul_atas="Urutan bagian soal (sesuai naskah)",
            sub_atas="Pakai ↑ ↓ untuk ubah urutan",
            awalan_nomor="Nomor ",
            tombol_tambah_di_atas=False,
        )
        self.editor_bagian.berubah.connect(self._ubah)
        g.addWidget(self.editor_bagian)
        opsi = QHBoxLayout()
        opsi.addWidget(label("<b>Pilihan PG</b>", wrap=False), 1)
        self.opsi = QButtonGroup(self)
        for t in ("A–C", "A–D"):
            b = tombol(t, nama="opsiPG")
            b.setCheckable(True)
            self.opsi.addButton(b)
            opsi.addWidget(b)
        self.opsi.buttonClicked.connect(lambda _: self._ubah())
        g.addLayout(opsi)
        g.addWidget(pemisah())
        self.info = label("", "kecil")
        self.info.setStyleSheet("font-size:13px; color:#4B5565; line-height:150%;")
        self.info.setMinimumHeight(96)
        g.addWidget(self.info)
        self.pesan = Pesan()
        g.addWidget(self.pesan)
        g.addWidget(baris(tombol("Buka folder lembar jawab", self.buka_folder, "tautan")))

        kanan = QFrame()
        kanan.setObjectName("pratinjau")
        kv = QVBoxLayout(kanan)
        kv.setContentsMargins(24, 24, 24, 24)
        wadah = QWidget()
        wadah.setStyleSheet("background: transparent;")
        self.pratinjau = AlurLayout(wadah, jarak=20)
        kv.addWidget(wadah)
        kv.addStretch(1)
        h = QHBoxLayout()
        h.setSpacing(24)
        kk = kartu(kiri, margin=20)
        kk.setFixedWidth(452)
        h.addWidget(kk, 0, Qt.AlignTop)
        h.addWidget(kanan, 1, Qt.AlignTop)
        self.v.addLayout(h)
        self.v.addStretch(1)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._gambar_pratinjau)
        self._isi_ulang = False

    # --
    def segarkan(self):
        self.kelas.setText(self.ctx.peng.identitas.get("kelas") or "Belum diisi")
        self.catatan_lama.sembunyi()
        pilihan = _pil_mapel(self.ctx, True)
        m = self.ctx.mapel_sah() or next((k for k, _ in pilihan if k.startswith("~")), BARU)
        self.pil.isi(pilihan, m)
        self._pilih(m)
        if not self.ctx.identitas_lengkap():
            self.pesan.tampil("Identitas belum lengkap. Isi kelas dan tahun pelajaran di menu Identitas dulu, "
                              "karena lembar jawab disimpan di folder kelas tersebut.", "awas")

    def _pilih(self, m):
        self.pesan.sembunyi()
        self._isi_ulang = True
        self.mapel = None if (m == BARU or m.startswith("~")) else m
        if self.mapel:
            self.ctx.pilih_mapel(self.mapel)
            u = self.ctx.ujian(self.mapel)
            sus = u.susunan() or {"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"}
            self.nama.setText(u.mapel)
            self.nama.setReadOnly(True)
        else:
            sus = {"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"}
            self.nama.setText(m[1:] if m.startswith("~") else "")
            self.nama.setReadOnly(False)
        self.editor_bagian.atur(normalisasi_bagian(sus))
        for b in self.opsi.buttons():
            b.setChecked(b.text() == ("A–C" if sus.get("opsi") == "ABC" else "A–D"))
        self._isi_ulang = False
        if self.mapel and self.ctx.ujian(self.mapel).versi_terakhir():
            self.catatan_lama.tampil(
                f"Lembar <b>{self.ctx.ujian(self.mapel).mapel}</b> pernah dicetak, tetapi tetap bisa diubah dan dibuat "
                "ulang. Jika susunan soal diubah, aplikasi menyimpannya sebagai versi baru dengan QR berbeda, sehingga "
                "lembar lama yang sudah dikerjakan siswa tetap bisa dinilai.", "oranye")
        else:
            self.catatan_lama.sembunyi()
        self._ubah()

    def susunan(self):
        opsi = "ABC" if any(b.isChecked() and b.text() == "A–C" for b in self.opsi.buttons()) else "ABCD"
        bag = self.editor_bagian.bagian()
        pg = sum(b["jumlah"] for b in bag if b["jenis"] == "pg")
        isian = sum(b["jumlah"] for b in bag if b["jenis"] == "isian")
        uraian = sum(b["jumlah"] for b in bag if b["jenis"] == "uraian")
        return normalisasi_susunan({"pg": pg, "isian": isian, "uraian": uraian, "opsi": opsi, "bagian": bag})

    def _ubah(self):
        if self._isi_ulang:
            return
        sus = self.susunan()
        info = []
        nama_f = "".join(c for c in (self.nama.text().strip() or "Mapel") if c.isalnum() or c in "._-")
        if self.mapel:
            u = self.ctx.ujian(self.mapel)
            v = u.versi_terakhir()
            vb = (v + 1) if (v and u.susunan(v) != sus) else (v or 1)
            info.append(f"Isi QR: <code style='color:#141A26'>ALJK|{u.ujian_id}|{vb}|1</code>")
            nama_f = u.folder.name.replace(" ", "")
        else:
            v, vb = None, 1
            info.append("Isi QR: <code style='color:#141A26'>ALJK|(kode dibuat saat disimpan)|1|1</code>")
        info.append(f"File: <code style='color:#141A26'>LJK_{nama_f}_v{vb}.pdf</code> + "
                    f"<code style='color:#141A26'>layout_v{vb}.json</code>")
        try:
            n_hal = len(rencana_halaman(sus))
            info.append(f"Jumlah halaman: <b style='color:#141A26'>{n_hal}</b>. Bagian yang jumlah soalnya 0 tidak dicetak.")
            self._sah = True
        except ValueError as e:
            info.append(f"<span style='color:#B91C1C'>{e}</span>")
            self._sah = False
        if v and u.susunan(v) != sus:
            info.append(f"<b style='color:#92400E'>Susunan berubah: disimpan sebagai versi {v + 1} dengan QR baru.</b> "
                        f"Lembar versi {v} yang sudah dikerjakan siswa tetap bisa dinilai.")
        if not self.mapel:
            info.append("<b style='color:#141A26'>Mapel belum dibuat.</b> Atur jumlah soal, lalu klik <b>Unduh PDF</b>. "
                        "Mapel bergaris putus-putus adalah usulan yang belum dibuat; namanya boleh diubah.")
        info.append("Siswa memberi tanda silang pada kotak No. Absen (puluhan 0–4, satuan 0–9) di setiap halaman.")
        self.info.setText("<br>".join(info))
        self._timer.start(350)

    def _gambar_pratinjau(self):
        while self.pratinjau.count():
            it = self.pratinjau.takeAt(0)
            if it and it.widget():
                w = it.widget()
                w.hide()
                w.setParent(None)
                w.deleteLater()
        try:
            sus = self.susunan()
            _, pdf = buat_lembar(None, ujian_id="CONTOH", versi=1, mapel=self.nama.text() or "Mapel",
                                 identitas=self.ctx.peng.identitas, susunan=sus)
        except ValueError:
            return
        import pypdfium2 as pdfium

        doc = pdfium.PdfDocument(pdf)
        try:
            for i in range(len(doc)):
                g = doc[i].render(scale=0.41, grayscale=True).to_numpy()
                l = QLabel()
                l.setPixmap(pixmap_dari(g))
                l.setStyleSheet("background: white; border: none;")
                from PySide6.QtWidgets import QGraphicsDropShadowEffect
                from PySide6.QtGui import QColor

                bayang = QGraphicsDropShadowEffect(l)
                bayang.setBlurRadius(16)
                bayang.setOffset(0, 2)
                bayang.setColor(QColor(15, 27, 61, 50))
                l.setGraphicsEffect(bayang)
                self.pratinjau.addWidget(l)
        finally:
            doc.close()
        self.pratinjau.invalidate()

    def unduh(self):
        if self.simpan():
            self.buka_folder()

    def cetak(self):
        if self.simpan():
            self.buka_pdf()

    def simpan(self):
        if not self.ctx.identitas_lengkap():
            self.pesan.tampil("Isi Identitas (kelas dan tahun pelajaran) dulu.", "galat")
            return False
        if not getattr(self, "_sah", True):
            self.pesan.tampil("Susunan soal belum muat di lembar. Kurangi jumlah soal.", "galat")
            return False
        sus = self.susunan()
        try:
            if self.mapel:
                u = self.ctx.ujian(self.mapel)
            else:
                nama = self.nama.text().strip()
                if not nama:
                    self.pesan.tampil("Isi nama mapel dulu.", "galat")
                    return False
                u = Ujian.buat(self.ctx.folder_kelas, nama, self.ctx.peng.identitas)
                u.tutup()
                self.mapel = u.folder.name
                u = self.ctx.ujian(self.mapel)
            versi_lama = u.versi_terakhir()
            versi, path, baru = u.simpan_lembar_jawab(sus, self.ctx.peng.identitas)
        except (ValueError, FileExistsError) as e:
            self.pesan.tampil(str(e), "galat")
            return False
        if versi_lama is None:
            teks = (f"PDF dan layout dibuat: {path.name}. Kunci jawaban mapel ini masih kosong: isi di menu "
                    "Kunci jawaban (boleh sesudah ujian, wajib sebelum menilai).")
        elif baru:
            teks = (f"Versi baru (v{versi}) dibuat: PDF, layout, dan QR baru. Periksa kembali kunci jawaban "
                    f"karena susunan soal berubah. Lembar versi lama tetap bisa dinilai.")
        else:
            teks = "Susunan tidak berubah: PDF yang sama diperbarui (identitas terbaru) dan siap dicetak ulang."
        self.ctx.pilih_mapel(self.mapel)
        self.ctx.berubah.emit()
        self.pil.isi(_pil_mapel(self.ctx, True), self.mapel)
        self._pilih(self.mapel)
        self.pesan.tampil(teks, "biru")
        return True

    def buka_pdf(self):
        if not self.mapel:
            return
        u = self.ctx.ujian(self.mapel)
        v = u.versi_terakhir()
        if v:
            r = u.db.execute("SELECT berkas_pdf FROM versi WHERE versi=?", (v,)).fetchone()
            buka(u.folder / "1_lembar_jawab" / r[0])

    def buka_folder(self):
        if self.mapel:
            buka(self.ctx.ujian(self.mapel).folder / "1_lembar_jawab")
        else:
            buka(self.ctx.folder_kelas if self.ctx.folder_kelas.exists() else self.ctx.peng.folder_data)


class SpinBobot(QDoubleSpinBox):
    """Kotak bobot: tampil 2 atau 1,5 (bukan 2.00)."""

    def textFromValue(self, v):
        return angka(round(v, 2))

    def valueFromText(self, teks):
        try:
            return float(teks.replace(",", ".").strip() or 0)
        except ValueError:
            return 0.0

    def validate(self, teks, pos):
        from PySide6.QtGui import QValidator

        t = teks.replace(",", ".").strip()
        if t == "":
            return QValidator.Intermediate, teks, pos
        try:
            float(t)
            return QValidator.Acceptable, teks, pos
        except ValueError:
            return QValidator.Invalid, teks, pos


# ---------------------------------------------------------------------------
class HalKunci(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.v.addWidget(kepala_halaman(
            "Kunci jawaban", "Nomor soal mengikuti lembar jawab mapel ini. Boleh diisi sebelum atau sesudah ujian, "
            "tetapi wajib lengkap sebelum menilai.", [tombol("Simpan kunci", self.simpan, "utama")]))
        self.pil = BarisPil()
        self.pil.dipilih.connect(self._pilih)
        self.v.addWidget(self.pil)
        self.pesan = Pesan()
        self.v.addWidget(self.pesan)
        self.ringkas = label("", wrap=False)
        self.lencana_ubah = chip("ikut perubahan lembar", "biru")
        self.lencana_ubah.hide()
        self.v.addWidget(baris(self.ringkas, self.lencana_ubah,
                               tombol("Ubah susunan di Buat lembar jawab", lambda: self.ke.emit("lembar"), "tautan")))
        # Bobot
        self.bobot, self.ket_bobot = {}, {}
        gb = QHBoxLayout()
        gb.setSpacing(24)
        for k, judul in [("pg", "PG, per soal benar"), ("isian", "Isian, per soal benar"),
                         ("uraian", "Uraian, per level (0–2)")]:
            s = SpinBobot()
            s.setRange(0, 100)
            s.setDecimals(2)
            s.setSingleStep(0.5)
            s.setFixedWidth(80)
            s.setMinimumHeight(44)
            s.setButtonSymbols(QDoubleSpinBox.NoButtons)
            s.setAlignment(Qt.AlignCenter)
            s.setStyleSheet("font-weight:700;")
            s.valueChanged.connect(self._total)
            self.bobot[k] = s
            self.ket_bobot[k] = label("", "kecil", wrap=False)
            kol = kolom(judul, baris(s, self.ket_bobot[k], jarak=8))
            self.bobot[k + "_kolom"] = kol
            gb.addWidget(kol, 1)
        self.total = chip("Total 100 / 100", "hijau")
        self.catatan_bobot = label("Bobot terisi otomatis agar total 100. Guru boleh mengubahnya; bila total bukan 100, "
                                   "nilai akhir tetap dihitung dari jumlah skor.", "kecil")
        self.b_otomatis = tombol("Kembalikan otomatis", self._bobot_otomatis, "tautan")
        self.v.addWidget(kartu_judul("Bobot nilai", baris(self.b_otomatis, self.total, regang=0), gb,
                                     self.catatan_bobot, garis=False))
        # Kunci: kartu bagian dibuat dinamis mengikuti urutan bagian pada lembar jawab
        self.wadah_seksi = QWidget()
        self.lay_seksi = QVBoxLayout(self.wadah_seksi)
        self.lay_seksi.setContentsMargins(0, 0, 0, 0)
        self.lay_seksi.setSpacing(14)
        self.v.addWidget(self.wadah_seksi)
        self.kartu_seksi: list[QFrame] = []
        self.v.addStretch(1)
        self.mapel = None

    def segarkan(self):
        m = self.ctx.mapel_sah()
        self.pil.isi(_pil_mapel(self.ctx), m)
        self._pilih(m)

    def _bersih(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            w = it.widget() if it else None
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _pilih(self, m):
        self.pesan.sembunyi()
        self.mapel = m
        self._bersih(self.lay_seksi)
        self.kartu_seksi = []
        self.pg_tombol, self.e_isian, self.e_uraian = {}, {}, {}
        u = self.ctx.ujian(m) if m else None
        sus = u.susunan() if u else None
        if not sus:
            self.ringkas.setText("Belum ada lembar jawab. Buat dulu di menu Buat lembar jawab.")
            self.lencana_ubah.hide()
            return
        self.ctx.pilih_mapel(m)
        self.sus = sus
        kunci = u.kunci()
        opsi = sus.get("opsi", "ABCD")
        versi_akhir = u.versi_terakhir() or 1
        self.ringkas.setText(f"Susunan dari lembar jawab:&nbsp;&nbsp;<b>{sus['pg']} PG "
                             f"({opsi[0]}–{opsi[-1]}) · {sus['isian']} isian · {sus['uraian']} uraian</b>")
        self.lencana_ubah.setVisible(versi_akhir > 1)

        meta_seksi = {
            "pg": ("Pilihan ganda", "Klik huruf yang benar. Bila ada dua jawaban benar, klik keduanya."),
            "isian": ("Isian", "Jawaban lain yang juga benar dipisah dengan tanda / (contoh: 8 / delapan)"),
            "uraian": ("Uraian", "Pedoman untuk guru; skor 0/1/2 diberi guru lewat tanda di lembar"),
        }
        no_saat_ini = 1
        for idx_bag, bag in enumerate(normalisasi_bagian(sus)):
            jenis = bag["jenis"]
            jml = int(bag["jumlah"])
            huruf = chr(65 + idx_bag)
            awal, akhir = no_saat_ini, no_saat_ini + jml - 1
            no_saat_ini += jml
            rentang = f"No. {awal}" if awal == akhir else f"No. {awal}–{akhir}"
            judul_bag, ket_bag = meta_seksi[jenis]
            kotak = QWidget()
            grid = QGridLayout(kotak)
            grid.setContentsMargins(0, 0, 0, 0)
            if jenis == "pg":
                grid.setVerticalSpacing(12)
                kol = 3
                for idx, n in enumerate(range(awal, akhir + 1)):
                    r, c = divmod(idx, kol)
                    w = QWidget()
                    h = QHBoxLayout(w)
                    h.setContentsMargins(0, 0, 30, 0)
                    h.setSpacing(8)
                    nl = label(str(n), wrap=False)
                    nl.setFixedWidth(26)
                    h.addWidget(nl)
                    pilihan = (kunci.get("pg", {}).get(str(n)) or "").upper()
                    self.pg_tombol[n] = []
                    for hrf in opsi:
                        b = tombol(hrf, nama="lingkaran")
                        b.setCheckable(True)
                        b.setChecked(hrf in pilihan)
                        h.addWidget(b)
                        self.pg_tombol[n].append(b)
                    h.addStretch(1)
                    grid.addWidget(w, r, c)
            elif jenis == "isian":
                grid.setVerticalSpacing(10)
                grid.setHorizontalSpacing(12)
                for idx, n in enumerate(range(awal, akhir + 1)):
                    e = QLineEdit(kunci.get("isian", {}).get(str(n), ""))
                    e.setPlaceholderText("Ketik jawaban")
                    e.setMinimumHeight(40)
                    self.e_isian[n] = e
                    r, c = divmod(idx, 2)
                    nl = label(f"<b>{n}</b>", wrap=False)
                    nl.setFixedWidth(26)
                    grid.addWidget(nl, r, c * 2)
                    grid.addWidget(e, r, c * 2 + 1)
            else:
                grid.setVerticalSpacing(10)
                for idx, n in enumerate(range(awal, akhir + 1)):
                    e = QPlainTextEdit(kunci.get("uraian", {}).get(str(n), ""))
                    e.setPlaceholderText("Contoh: skor 2 bila menyebut 2 contoh benar, skor 1 bila 1 contoh")
                    e.setFixedHeight(58)
                    self.e_uraian[n] = e
                    nl = label(f"<b>{n}</b>", wrap=False)
                    nl.setFixedWidth(26)
                    grid.addWidget(nl, idx, 0, Qt.AlignTop)
                    grid.addWidget(e, idx, 1)
            k_seksi = kartu_judul(
                f"{huruf}. {judul_bag} <span style='font-size:13px; font-weight:500; color:#56627A'>· {rentang}</span>",
                ket_bag,
                kotak,
            )
            self.lay_seksi.addWidget(k_seksi)
            self.kartu_seksi.append(k_seksi)
        b = bobot_kunci(kunci, sus)
        for k in ("pg", "isian", "uraian"):
            s = self.bobot[k]
            s.blockSignals(True)
            s.setValue(b[k])
            s.blockSignals(False)
            self.bobot[k + "_kolom"].setVisible(sus[k] > 0)
            self.ket_bobot[k].setText(f"poin × 2 × {sus[k]} soal" if k == "uraian" else f"poin × {sus[k]} soal")
        self._total()

    def _bobot_otomatis(self):
        if not getattr(self, "sus", None):
            return
        b = bobot_otomatis(self.sus)
        for k in ("pg", "isian", "uraian"):
            self.bobot[k].setValue(b[k])
        self._total()

    def _total(self):
        if not getattr(self, "sus", None):
            return
        b = {k: self.bobot[k].value() for k in ("pg", "isian", "uraian")}
        m = skor_maks(self.sus, b)
        t = m["total"]
        self.total.setText(f"Total {angka(t)} / 100")
        self.total.setObjectName("chipHijau" if abs(t - 100) < 0.05 else "chipKuning")
        self.total.style().unpolish(self.total)
        self.total.style().polish(self.total)
        oto = bobot_otomatis(self.sus)
        self.b_otomatis.setVisible(any(abs(b[k] - oto[k]) > 1e-6 for k in b))

    def data(self) -> dict:
        return {
            "pg": {str(n): "".join(b.text() for b in bs if b.isChecked()) for n, bs in self.pg_tombol.items()},
            "isian": {str(n): e.text().strip() for n, e in self.e_isian.items()},
            "uraian": {str(n): e.toPlainText().strip() for n, e in self.e_uraian.items()},
            "bobot": {k: self.bobot[k].value() for k in ("pg", "isian", "uraian")},
            "bobot_manual": any(abs(self.bobot[k].value() - v) > 1e-6
                                for k, v in bobot_otomatis(self.sus).items() if k in ("pg", "isian", "uraian")),
        }

    def simpan(self):
        if not self.mapel or not getattr(self, "sus", None):
            return
        u = self.ctx.ujian(self.mapel)
        lama = u.kunci()
        d = self.data()
        d["isian_review"] = lama.get("isian_review", {})
        u.simpan_kunci(d)
        kurang = kunci_lengkap(d, self.sus)
        if kurang:
            self.pesan.tampil(f"{len(kurang)} nomor masih kosong ({', '.join(kurang[:6])}"
                              f"{'...' if len(kurang) > 6 else ''}). Kunci tersimpan sebagai draf; lengkapi sebelum "
                              "menilai.", "awas")
        else:
            self.pesan.tampil(f"Kunci {u.mapel} tersimpan dan siap dipakai menilai.")
        self.ctx.berubah.emit()


__all__ = ["HalLembar", "HalKunci", "QInputDialog", "tanya"]
