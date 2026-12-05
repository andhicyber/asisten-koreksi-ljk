"""Halaman Buat lembar jawab dan Kunci jawaban."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QInputDialog,
                               QLabel, QLineEdit, QSpinBox, QVBoxLayout, QWidget)

from ..data import Ujian
from ..lembar import BATAS, buat_lembar, nomor_soal, rencana_halaman
from ..nilai import bobot_kunci, bobot_otomatis, kunci_lengkap, skor_maks
from .gaya import BarisPil, Pesan, angka, buka, kartu, kepala_halaman, label, pixmap_dari, tombol, tanya
from .hal_dasar import Halaman

BARU = "__baru__"


def _pil_mapel(ctx, dengan_baru=False):
    daftar = [(m, m) for m in ctx.daftar_mapel()]
    if dengan_baru:
        daftar.append((BARU, "+ Mapel baru"))
    return daftar


class HalLembar(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.b_pdf = tombol("Buka PDF", self.buka_pdf)
        self.v.addWidget(kepala_halaman(
            "Buat lembar jawab", "A4, 1–3 halaman sesuai jumlah soal. PDF dan file layout selalu dibuat berpasangan.",
            [self.b_pdf, tombol("Buka folder", self.buka_folder)]))
        self.pil = BarisPil()
        self.pil.dipilih.connect(self._pilih)
        self.v.addWidget(self.pil)

        kiri = QWidget()
        g = QGridLayout(kiri)
        g.setContentsMargins(0, 0, 0, 0)
        g.setVerticalSpacing(12)
        self.nama = QLineEdit()
        self.nama.setPlaceholderText("contoh: Pancasila")
        self.kelas = QLabel()
        g.addWidget(label("Nama mapel", "kecil"), 0, 0)
        g.addWidget(self.nama, 1, 0, 1, 2)
        g.addWidget(label("Kelas (dari menu Identitas)", "kecil"), 0, 2)
        g.addWidget(self.kelas, 1, 2)
        self.spin = {}
        for i, (k, judul) in enumerate([("pg", "Pilihan ganda"), ("isian", "Isian singkat"), ("uraian", "Uraian")]):
            s = QSpinBox()
            s.setRange(0, BATAS[k])
            s.setFixedWidth(90)
            s.valueChanged.connect(self._ubah)
            self.spin[k] = s
            self.spin[k + "_rentang"] = label("", "kecil")
            g.addWidget(label(f"<b>{judul}</b>"), 2 + i * 2, 0)
            g.addWidget(self.spin[k + "_rentang"], 3 + i * 2, 0)
            g.addWidget(s, 2 + i * 2, 2, 2, 1, Qt.AlignRight)
        g.addWidget(label("<b>Pilihan PG</b>"), 8, 0)
        opsi = QHBoxLayout()
        self.opsi = QButtonGroup(self)
        for t in ("A–C", "A–D"):
            b = tombol(t, nama="pil")
            b.setCheckable(True)
            self.opsi.addButton(b)
            opsi.addWidget(b)
        self.opsi.buttonClicked.connect(lambda _: self._ubah())
        g.addLayout(opsi, 8, 2)
        self.info = label("", "kecil")
        g.addWidget(self.info, 9, 0, 1, 3)
        self.pesan = Pesan()
        g.addWidget(self.pesan, 10, 0, 1, 3)
        self.b_simpan = tombol("Simpan & buat PDF", self.simpan, "utama")
        g.addWidget(self.b_simpan, 11, 0, 1, 3)

        self.pratinjau = QHBoxLayout()
        self.pratinjau.setSpacing(12)
        kanan = QWidget()
        kv = QVBoxLayout(kanan)
        kv.addWidget(label("Pratinjau", "kecil"))
        kv.addLayout(self.pratinjau)
        kv.addStretch(1)
        h = QHBoxLayout()
        kk = kartu(kiri)
        kk.setMinimumWidth(400)
        h.addWidget(kk, 0)
        h.addWidget(kartu(kanan), 1)
        self.v.addLayout(h)
        self.v.addStretch(1)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._gambar_pratinjau)
        self._isi_ulang = False

    # --
    def segarkan(self):
        self.kelas.setText(self.ctx.peng.identitas.get("kelas") or "Belum diisi")
        m = self.ctx.mapel_sah() or BARU
        self.pil.isi(_pil_mapel(self.ctx, True), m)
        self._pilih(m)

    def _pilih(self, m):
        self.pesan.sembunyi()
        self._isi_ulang = True
        self.mapel = None if m == BARU else m
        if self.mapel:
            self.ctx.pilih_mapel(self.mapel)
            u = self.ctx.ujian(self.mapel)
            sus = u.susunan() or {"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"}
            self.nama.setText(u.mapel)
            self.nama.setReadOnly(True)
        else:
            sus = {"pg": 20, "isian": 10, "uraian": 5, "opsi": "ABCD"}
            self.nama.setText("")
            self.nama.setReadOnly(False)
        for k in ("pg", "isian", "uraian"):
            self.spin[k].setValue(sus[k])
        for b in self.opsi.buttons():
            b.setChecked(b.text() == ("A–C" if sus.get("opsi") == "ABC" else "A–D"))
        self._isi_ulang = False
        self.b_pdf.setEnabled(bool(self.mapel and self.ctx.ujian(self.mapel).versi_terakhir()))
        self._ubah()

    def susunan(self):
        opsi = "ABC" if any(b.isChecked() and b.text() == "A–C" for b in self.opsi.buttons()) else "ABCD"
        return {"pg": self.spin["pg"].value(), "isian": self.spin["isian"].value(),
                "uraian": self.spin["uraian"].value(), "opsi": opsi}

    def _ubah(self):
        if self._isi_ulang:
            return
        sus = self.susunan()
        no = nomor_soal(sus)
        for k in ("pg", "isian", "uraian"):
            n = no[k]
            self.spin[k + "_rentang"].setText(f"Nomor {n[0]}–{n[-1]}" if n else "Tidak ada")
        info = []
        try:
            n_hal = len(rencana_halaman(sus))
            info.append(f"Jumlah halaman: <b>{n_hal}</b>. Bagian yang jumlah soalnya 0 tidak dicetak.")
            self.b_simpan.setEnabled(True)
        except ValueError as e:
            info.append(f"<span style='color:#B91C1C'>{e}</span>")
            self.b_simpan.setEnabled(False)
        if self.mapel:
            u = self.ctx.ujian(self.mapel)
            v = u.versi_terakhir()
            if v and u.susunan(v) != sus:
                info.append(f"Susunan berubah: disimpan sebagai <b>versi {v + 1}</b> dengan QR baru. "
                            f"Lembar versi {v} yang sudah dikerjakan siswa tetap bisa dinilai.")
            elif v:
                info.append(f"Versi {v} · file {u.folder.name}/1_lembar_jawab/")
        info.append("Siswa memberi tanda silang pada kotak No. Absen (puluhan 0–4, satuan 0–9) di setiap halaman.")
        self.info.setText("<br>".join(info))
        self._timer.start(350)

    def _gambar_pratinjau(self):
        while self.pratinjau.count():
            w = self.pratinjau.takeAt(0).widget()
            if w:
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
                g = doc[i].render(scale=0.55, grayscale=True).to_numpy()
                l = QLabel()
                l.setPixmap(pixmap_dari(g))
                l.setStyleSheet("border: 1px solid #CBD2DC; background: white;")
                self.pratinjau.addWidget(l)
        finally:
            doc.close()
        self.pratinjau.addStretch(1)

    def simpan(self):
        if not self.ctx.identitas_lengkap():
            self.pesan.tampil("Isi Identitas (kelas dan tahun pelajaran) dulu.", "galat")
            return
        sus = self.susunan()
        try:
            if self.mapel:
                u = self.ctx.ujian(self.mapel)
            else:
                nama = self.nama.text().strip()
                if not nama:
                    self.pesan.tampil("Isi nama mapel dulu.", "galat")
                    return
                u = Ujian.buat(self.ctx.folder_kelas, nama, self.ctx.peng.identitas)
                u.tutup()
                self.mapel = u.folder.name
                u = self.ctx.ujian(self.mapel)
            versi_lama = u.versi_terakhir()
            versi, path, baru = u.simpan_lembar_jawab(sus, self.ctx.peng.identitas)
        except (ValueError, FileExistsError) as e:
            self.pesan.tampil(str(e), "galat")
            return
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
        self.pesan.tampil(teks)
        self.b_pdf.setEnabled(True)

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
        self.ringkas = label("")
        self.v.addWidget(kartu(self.ringkas, tombol("Ubah susunan di Buat lembar jawab", lambda: self.ke.emit("lembar"))))
        # Bobot
        self.otomatis = QCheckBox("Bobot otomatis (total 100: PG 30, isian 20, uraian 50)")
        self.otomatis.toggled.connect(self._bobot_otomatis)
        self.bobot = {}
        gb = QGridLayout()
        for i, (k, judul) in enumerate([("pg", "PG, per soal benar"), ("isian", "Isian, per soal benar"),
                                        ("uraian", "Uraian, per level (0–2)")]):
            s = QDoubleSpinBox()
            s.setRange(0, 100)
            s.setDecimals(2)
            s.setSingleStep(0.5)
            s.valueChanged.connect(self._total)
            self.bobot[k] = s
            gb.addWidget(label(judul), i, 0)
            gb.addWidget(s, i, 1)
        self.total = label("")
        self.v.addWidget(kartu(label("<b>Bobot nilai</b>"), self.otomatis, gb, self.total))
        # Kunci
        self.kotak_pg = QWidget()
        self.grid_pg = QGridLayout(self.kotak_pg)
        self.grid_pg.setHorizontalSpacing(4)
        self.k_pg = kartu(label("<b>A. Pilihan ganda</b> · Klik huruf yang benar. Bila ada dua jawaban benar, "
                                "klik keduanya."), self.kotak_pg)
        self.v.addWidget(self.k_pg)
        self.kotak_is = QWidget()
        self.grid_is = QGridLayout(self.kotak_is)
        self.k_is = kartu(label("<b>Isian</b> · Jawaban lain yang juga benar dipisah dengan tanda / "
                                "(contoh: 8 / delapan)"), self.kotak_is)
        self.v.addWidget(self.k_is)
        self.kotak_ur = QWidget()
        self.grid_ur = QGridLayout(self.kotak_ur)
        self.k_ur = kartu(label("<b>Uraian</b> · Pedoman untuk guru dan AI; skor 0/1/2 diberi guru lewat tanda "
                                "di lembar."), self.kotak_ur)
        self.v.addWidget(self.k_ur)
        self.v.addStretch(1)
        self.mapel = None

    def segarkan(self):
        m = self.ctx.mapel_sah()
        self.pil.isi(_pil_mapel(self.ctx), m)
        self._pilih(m)

    def _bersih(self, grid):
        while grid.count():
            w = grid.takeAt(0).widget()
            if w:
                w.deleteLater()

    def _pilih(self, m):
        self.pesan.sembunyi()
        self.mapel = m
        for g in (self.grid_pg, self.grid_is, self.grid_ur):
            self._bersih(g)
        self.pg_tombol, self.e_isian, self.e_uraian = {}, {}, {}
        u = self.ctx.ujian(m) if m else None
        sus = u.susunan() if u else None
        if not sus:
            self.ringkas.setText("Belum ada lembar jawab. Buat dulu di menu Buat lembar jawab.")
            for k in (self.k_pg, self.k_is, self.k_ur):
                k.hide()
            return
        self.ctx.pilih_mapel(m)
        self.sus = sus
        kunci = u.kunci()
        opsi = sus.get("opsi", "ABCD")
        self.ringkas.setText(f"Susunan dari lembar jawab versi {u.versi_terakhir()}: <b>{sus['pg']} PG "
                             f"({opsi[0]}–{opsi[-1]}) · {sus['isian']} isian · {sus['uraian']} uraian</b>")
        no = nomor_soal(sus)
        kol = 4
        for idx, n in enumerate(no["pg"]):
            r, c = divmod(idx, kol)
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 2, 18, 2)
            h.setSpacing(4)
            h.addWidget(label(f"<b>{n}.</b>", wrap=False))
            pilihan = (kunci.get("pg", {}).get(str(n)) or "").upper()
            self.pg_tombol[n] = []
            for hrf in opsi:
                b = tombol(hrf, nama="huruf")
                b.setCheckable(True)
                b.setChecked(hrf in pilihan)
                h.addWidget(b)
                self.pg_tombol[n].append(b)
            self.grid_pg.addWidget(w, r, c)
        for idx, n in enumerate(no["isian"]):
            e = QLineEdit(kunci.get("isian", {}).get(str(n), ""))
            e.setPlaceholderText("jawaban benar")
            self.e_isian[n] = e
            r, c = divmod(idx, 2)
            self.grid_is.addWidget(label(f"<b>{n}.</b>", wrap=False), r, c * 2)
            self.grid_is.addWidget(e, r, c * 2 + 1)
        for idx, n in enumerate(no["uraian"]):
            e = QLineEdit(kunci.get("uraian", {}).get(str(n), ""))
            e.setPlaceholderText("pedoman / poin jawaban yang diharapkan (boleh kosong)")
            self.e_uraian[n] = e
            self.grid_ur.addWidget(label(f"<b>{n}.</b>", wrap=False), idx, 0)
            self.grid_ur.addWidget(e, idx, 1)
        self.k_pg.setVisible(bool(no["pg"]))
        self.k_is.setVisible(bool(no["isian"]))
        self.k_ur.setVisible(bool(no["uraian"]))
        manual = bool(kunci.get("bobot_manual"))
        b = bobot_kunci(kunci, sus)
        self.otomatis.blockSignals(True)
        self.otomatis.setChecked(not manual)
        self.otomatis.blockSignals(False)
        for k, s in self.bobot.items():
            s.blockSignals(True)
            s.setValue(b[k])
            s.setEnabled(manual and sus[k] > 0)
            s.blockSignals(False)
        self._total()

    def _bobot_otomatis(self, on):
        if on:
            b = bobot_otomatis(self.sus)
            for k, s in self.bobot.items():
                s.setValue(b[k])
        for k, s in self.bobot.items():
            s.setEnabled(not on and self.sus[k] > 0)
        self._total()

    def _total(self):
        if not getattr(self, "sus", None):
            return
        b = {k: s.value() for k, s in self.bobot.items()}
        m = skor_maks(self.sus, b)
        t = m["total"]
        warna = "#166534" if abs(t - 100) < 0.05 else "#92400E"
        self.total.setText(f"<span style='color:{warna}'><b>Total {angka(t)} / 100</b></span> · "
                           f"PG {angka(m['pg'])}, isian {angka(m['isian'])}, uraian {angka(m['uraian'])}. "
                           "Bila total bukan 100, nilai akhir tetap dihitung dari jumlah skor.")

    def data(self) -> dict:
        return {
            "pg": {str(n): "".join(b.text() for b in bs if b.isChecked()) for n, bs in self.pg_tombol.items()},
            "isian": {str(n): e.text().strip() for n, e in self.e_isian.items()},
            "uraian": {str(n): e.text().strip() for n, e in self.e_uraian.items()},
            "bobot": {k: s.value() for k, s in self.bobot.items()},
            "bobot_manual": not self.otomatis.isChecked(),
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
