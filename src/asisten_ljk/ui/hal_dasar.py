"""Halaman Beranda, Identitas, dan Siswa."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from .. import siswa as modul_siswa
from ..konfigurasi import nama_folder_asesmen, nama_folder_kelas
from ..nilai import MODE, hitung
from .gaya import (Pesan, baris, buka, chip, galat, gulir, isi_tinggi_tabel, kartu, kartu_judul, kepala_halaman, kolom,
                   label, tabel_bersih, tombol, tanya)

JALUR = {"pg": "Hanya PG", "manual": "PG + manual", "semua": "Semua"}


class Halaman(QWidget):
    """Dasar semua halaman: punya konteks dan dipanggil segarkan() saat tampil."""
    ke = Signal(str)  # minta pindah halaman

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("isi")
        luar = QVBoxLayout(self)
        luar.setContentsMargins(0, 0, 0, 0)
        self.dalam = QWidget()
        self.dalam.setObjectName("isi")
        self.v = QVBoxLayout(self.dalam)
        self.v.setContentsMargins(32, 28, 32, 28)
        self.v.setSpacing(16)
        self.v.setSizeConstraint(QVBoxLayout.SetMinimumSize)
        luar.addWidget(gulir(self.dalam))

    def segarkan(self):
        pass


# ---------------------------------------------------------------------------
class HalBeranda(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.kepala = kepala_halaman("Beranda", "", [tombol("+ Nilai lembar baru", lambda: self.ke.emit("nilai"), "utama")])
        self.v.addWidget(self.kepala)
        self.pesan = Pesan()
        self.v.addWidget(self.pesan)
        self.baris_angka = QHBoxLayout()
        self.baris_angka.setSpacing(16)
        self.v.addLayout(self.baris_angka)
        self.tabel = tabel_bersih(["MAPEL", "JALUR", "SISWA DINILAI", ""])
        hh = self.tabel.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Fixed)
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        self.tabel.setColumnWidth(2, 230)
        self.tabel.setColumnWidth(3, 90)
        self.tabel.verticalHeader().setDefaultSectionSize(52)
        kiri = kartu_judul("Kemajuan penilaian per mapel", None, self.tabel, margin=18)
        kiri.badan.setContentsMargins(0, 0, 0, 0)
        self.tindakan = QVBoxLayout()
        self.tindakan.setSpacing(0)
        kanan = kartu_judul("Perlu tindakan", None, self.tindakan, margin=18)
        kanan.badan.setContentsMargins(0, 0, 0, 14)
        kanan.setMinimumWidth(380)
        kanan.setMaximumWidth(420)
        h = QHBoxLayout()
        h.setSpacing(20)
        h.addWidget(kiri, 1, Qt.AlignTop)
        h.addWidget(kanan, 0, Qt.AlignTop)
        self.v.addLayout(h)
        self.v.addStretch(1)

    def _angka(self, judul, nilai, catatan):
        return kartu(label(judul, "labelKolom"), label(str(nilai), "angkaBesar"), label(catatan, "kecil"), jarak=4)

    def _bersih(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                w = it.widget()
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def segarkan(self):
        ctx = self.ctx
        ident = ctx.peng.identitas
        sub = f"{ident.get('singkatan_asesmen') or ident.get('asesmen') or ''} {ident.get('semester', '')} " \
              f"TP {ident.get('tahun_pelajaran', '-')} · Kelas {ident.get('kelas') or '-'}"
        self.kepala.sub.setText(sub)
        self.kepala.sub.setVisible(True)
        if not ctx.identitas_lengkap():
            self.pesan.tampil("Mulai dari menu Identitas: isi nama sekolah, tahun pelajaran, dan kelas. "
                              "Lalu isi Siswa, buat lembar jawab, dan kunci jawaban.", "awas")
        else:
            self.pesan.sembunyi()
        self._bersih(self.baris_angka)
        self._bersih(self.tindakan)
        mapel = ctx.daftar_mapel()
        jml_siswa = len(ctx.siswa())
        self.tabel.clearSpans()
        self.tabel.setRowCount(0)
        tot = {"baru": 0, "dinilai": 0, "cek": 0, "kembar": 0, "validasi": 0, "absen": 0}
        di = {"cek": [], "kembar": [], "validasi": [], "absen": []}
        selesai = []
        self.tabel.setRowCount(len(mapel))
        for i, m in enumerate(mapel):
            u = ctx.ujian(m)
            baru = len(ctx.berkas_baru(m))
            tot["baru"] += baru
            try:
                r = hitung(u)
                dinilai = len([s for s in r.siswa.values() if s.skor.get("total") is not None])
                n = {"cek": len(r.cek), "kembar": len(r.kembar), "validasi": len(set(r.tanpa_koreksi)),
                     "absen": len(r.absen_ragu)}
            except Exception:  # noqa: BLE001
                dinilai, n = 0, {"cek": 0, "kembar": 0, "validasi": 0, "absen": 0}
            tot["dinilai"] += dinilai
            for k, v in n.items():
                tot[k] += v
                if v:
                    di[k].append(u.mapel)
            target = jml_siswa or dinilai
            if target and dinilai >= target and not any(n.values()):
                selesai.append(u.mapel)
            self.tabel.setItem(i, 0, QTableWidgetItem(u.mapel))
            f = self.tabel.item(i, 0).font()
            f.setBold(True)
            self.tabel.item(i, 0).setFont(f)
            self.tabel.setItem(i, 1, QTableWidgetItem(JALUR.get(u.mode, u.mode) if dinilai else "—"))
            bar = QProgressBar()
            bar.setObjectName("miniHijau" if target and dinilai >= target else "mini")
            bar.setRange(0, max(1, target))
            bar.setValue(min(dinilai, max(1, target)))
            bar.setTextVisible(False)
            bar.setFixedWidth(150)
            self.tabel.setCellWidget(i, 2, baris(bar, label(f"{dinilai}/{jml_siswa or '-'}", "kecil", wrap=False),
                                                 jarak=8))
            b = tombol("Rekap" if dinilai else "Nilai", nama="tautan")
            b.clicked.connect(lambda _=False, mm=m, d=dinilai: (self.ctx.pilih_mapel(mm),
                                                                 self.ke.emit("rekap" if d else "nilai")))
            self.tabel.setCellWidget(i, 3, b)
        isi_tinggi_tabel(self.tabel)
        if not mapel:
            self.tabel.setRowCount(1)
            self.tabel.setSpan(0, 0, 1, 4)
            self.tabel.setItem(0, 0, QTableWidgetItem("Belum ada mapel. Buat lembar jawab dulu."))
            isi_tinggi_tabel(self.tabel)
        self.baris_angka.addWidget(self._angka("Berkas baru", tot["baru"], "menunggu di scan_masuk"))
        self.baris_angka.addWidget(self._angka("Siswa dinilai", tot["dinilai"], f"dari {len(mapel)} mapel"))
        self.baris_angka.addWidget(self._angka("Perlu dicek", tot["cek"], "jawaban ragu menunggu guru"))
        self.baris_angka.addWidget(self._angka(
            "Mapel selesai", f"{len(selesai)} / {len(mapel)}",
            (", ".join(selesai[:3]) + " sudah lengkap") if selesai else "belum ada yang lengkap"))
        for k, judul, ket, satuan in [
            ("cek", "Periksa jawaban", "isian, uraian, dan PG ganda yang ragu", "jawaban"),
            ("kembar", "Pilih lembar kembar", None, "siswa"),
            ("validasi", "Validasi tanpa koreksi", None, "lembar"),
            ("absen", "Perbaiki No. Absen", "kotak absen kosong/ragu", "lembar"),
        ]:
            ket = ket if (ket and k in ("cek", "absen")) else (", ".join(di[k]) or "tidak ada")
            if k == "validasi" and di[k]:
                ket += " · PG + manual"
            w = QPushButton()
            w.setObjectName("barisTindakan")
            w.setCursor(Qt.PointingHandCursor)
            w.clicked.connect(lambda _=False, kk=k: self.ke.emit({"cek": "periksa"}.get(kk, kk)))
            hl = QHBoxLayout(w)
            hl.setContentsMargins(18, 10, 18, 10)
            tv = QVBoxLayout()
            tv.setSpacing(0)
            t1 = QLabel(f"<b>{judul}</b>")
            t2 = QLabel(ket)
            t2.setStyleSheet("color:#4B5565; font-size:12px;")
            tv.addWidget(t1)
            tv.addWidget(t2)
            hl.addLayout(tv, 1)
            hl.addWidget(chip(f"{tot[k]} {satuan}", "kuning" if tot[k] else "abu"))
            w.setMinimumHeight(62)
            self.tindakan.addWidget(w)
        bb = tombol(f"Nilai {tot['baru']} berkas baru di scan_masuk" if tot["baru"] else "Nilai lembar baru",
                    lambda: self.ke.emit("nilai"))
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(18, 12, 18, 0)
        wl.addWidget(bb)
        self.tindakan.addWidget(wrap)


# ---------------------------------------------------------------------------
class HalIdentitas(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.v.addWidget(kepala_halaman("Identitas", "Dipakai di kepala lembar jawab dan rekap Excel. "
                                                     "Disimpan di komputer ini saja."))
        self.isian = {}
        f = QVBoxLayout()
        f.setSpacing(14)
        for kunci, judul, contoh in [
            ("sekolah", "Nama sekolah", "contoh: SD Negeri Contoh 01"),
            ("asesmen", "Nama asesmen", "contoh: Asesmen Sumatif Akhir Semester"),
            ("singkatan_asesmen", "Singkatan asesmen (untuk nama folder)", "contoh: ASAS"),
            ("tahun_pelajaran", "Tahun pelajaran", "contoh: 2026/2027"),
            ("guru", "Nama guru", "Nama lengkap beserta gelar"),
            ("nip", "NIP", "18 digit, kosongkan bila belum ada"),
            ("kelas", "Kelas", "contoh: III A"),
        ]:
            e = QLineEdit()
            e.setPlaceholderText(contoh)
            e.setMinimumHeight(40)
            self.isian[kunci] = e
            if kunci == "tahun_pelajaran":
                self.semester = QComboBox()
                self.semester.addItems(["Ganjil", "Genap"])
                self.semester.setMinimumHeight(40)
                dua = QHBoxLayout()
                dua.setSpacing(12)
                dua.addWidget(kolom(judul, e), 1)
                dua.addWidget(kolom("Semester", self.semester), 1)
                f.addLayout(dua)
            else:
                f.addWidget(kolom(judul, e))
        self.pesan = Pesan()
        self.pesan_inline = label("", "kecil", wrap=False)
        self.pesan_inline.setStyleSheet("color:#166534; font-size:13px;")
        self.pesan_inline.hide()
        self.lokasi = label("", "kecil")
        tb = QHBoxLayout()
        tb.setSpacing(12)
        tb.addWidget(tombol("Simpan", self.simpan, "utama"))
        tb.addWidget(self.pesan_inline)
        tb.addStretch(1)
        k = kartu(f, tb, self.pesan, jarak=16, margin=20)
        k.setMaximumWidth(640)
        self.v.addWidget(k)
        lok = QHBoxLayout()
        lok.addWidget(tombol("Buka folder data", lambda: buka(self.ctx.peng.folder_data)))
        lok.addWidget(tombol("Ganti lokasi folder data...", self.ganti_lokasi))
        lok.addStretch(1)
        k2 = kartu(self.lokasi, lok, margin=16)
        k2.setMaximumWidth(640)
        self.v.addWidget(k2)
        self.v.addStretch(1)

    def segarkan(self):
        i = self.ctx.peng.identitas
        for k, e in self.isian.items():
            e.setText(i.get(k, ""))
        self.semester.setCurrentText(i.get("semester") or "Ganjil")
        self.pesan.sembunyi()
        self.pesan_inline.hide()
        self._lokasi()

    def _lokasi(self):
        i = self.ctx.peng.identitas
        self.lokasi.setText(f"Folder data: {self.ctx.peng.folder_data}\nFolder kelas ini: "
                            f"{nama_folder_asesmen(i)}/{nama_folder_kelas(i)}")

    def simpan(self):
        data = {k: e.text().strip() for k, e in self.isian.items()}
        data["semester"] = self.semester.currentText()
        if not data["kelas"] or not data["tahun_pelajaran"]:
            self.pesan_inline.hide()
            self.pesan.tampil("Kelas dan tahun pelajaran wajib diisi.", "galat")
            return
        self.ctx.peng.identitas.update(data)
        self.ctx.peng.simpan()
        self.ctx.folder_kelas.mkdir(parents=True, exist_ok=True)
        self.pesan.sembunyi()
        self.pesan_inline.setText("Identitas tersimpan.")
        self.pesan_inline.show()
        self._lokasi()
        self.ctx.segarkan()

    def ganti_lokasi(self):
        d = QFileDialog.getExistingDirectory(self, "Pilih folder untuk data Asisten Koreksi LJK",
                                             str(self.ctx.peng.folder_data.parent))
        if not d:
            return
        from pathlib import Path

        baru = Path(d)
        if baru.name != "Asisten Koreksi LJK":
            baru = baru / "Asisten Koreksi LJK"
        if not tanya(self, "Ganti lokasi", f"Data baru akan disimpan di:\n{baru}\n\nData lama tidak dipindah "
                                           "otomatis. Salin sendiri foldernya bila perlu. Lanjutkan?"):
            return
        self.ctx.peng.data["folder_data"] = str(baru)
        self.ctx.peng.simpan()
        from ..konfigurasi import siapkan_folder_utama

        siapkan_folder_utama(self.ctx.peng)
        self._lokasi()
        self.ctx.segarkan()


# ---------------------------------------------------------------------------
class HalSiswa(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.kepala = kepala_halaman("Siswa", "", [
            tombol("Unduh format Excel", self.ekspor_format),
            tombol("Impor dari Excel/CSV", self.impor),
        ])
        self.kepala.setMaximumWidth(760)
        self.v.addWidget(self.kepala)
        kartu_siswa = QFrame()
        kartu_siswa.setObjectName("kartu")
        kartu_siswa.setMaximumWidth(760)
        kv = QVBoxLayout(kartu_siswa)
        kv.setContentsMargins(0, 0, 0, 14)
        kv.setSpacing(0)
        kepala = QWidget()
        kepala.setStyleSheet("background:#F7F9FC; border-top-left-radius:14px; border-top-right-radius:14px;")
        kh = QHBoxLayout(kepala)
        kh.setContentsMargins(18, 10, 18, 10)
        a1 = label("NO. ABSEN", "kecil", wrap=False)
        a1.setFixedWidth(110)
        kh.addWidget(a1)
        kh.addWidget(label("NAMA SISWA", "kecil", wrap=False), 1)
        kv.addWidget(kepala)
        self.baris_lay = QVBoxLayout()
        self.baris_lay.setSpacing(0)
        kv.addLayout(self.baris_lay)
        self.pesan_inline = label("", "kecil", wrap=False)
        self.pesan_inline.setStyleSheet("color:#166534; font-size:13px;")
        self.pesan_inline.hide()
        tb = QHBoxLayout()
        tb.setContentsMargins(18, 12, 18, 0)
        tb.setSpacing(12)
        tb.addWidget(tombol("+ Tambah siswa", self.tambah, "garisPutus"))
        tb.addWidget(tombol("Simpan", self.simpan, "utama"))
        tb.addWidget(self.pesan_inline)
        tb.addStretch(1)
        kv.addLayout(tb)
        self.pesan = Pesan()
        self.pesan.setMaximumWidth(760)
        self.v.addWidget(kartu_siswa)
        self.v.addWidget(self.pesan)
        self.v.addWidget(label("Nama siswa hanya dipakai di rekap Excel. Lembar jawab dicocokkan lewat No. Absen, "
                               "tidak pernah lewat nama.", "kecil"))
        self.v.addStretch(1)
        self.baris_siswa: list[tuple[QWidget, QLineEdit, QLineEdit]] = []

    def segarkan(self):
        i = self.ctx.peng.identitas
        daftar = self.ctx.siswa()
        self.kepala.sub.setText(f"Kelas {i.get('kelas') or '(isi dulu di Identitas)'} (dari Identitas) · "
                                f"{len(daftar)} siswa. No. Absen mengikuti urutan dan dipakai untuk mencocokkan "
                                "lembar jawab.")
        self.kepala.sub.setVisible(True)
        self._isi(daftar)
        self.pesan.sembunyi()
        self.pesan_inline.hide()

    def _baris(self, absen, nama):
        w = QWidget()
        w.setStyleSheet("QWidget#barisSiswa { border-bottom: 1px solid #EEF1F5; }")
        w.setObjectName("barisSiswa")
        h = QHBoxLayout(w)
        h.setContentsMargins(18, 8, 18, 8)
        ea = QLineEdit(f"{absen:02d}" if isinstance(absen, int) else str(absen))
        ea.setFixedWidth(64)
        ea.setStyleSheet("border:none; background:transparent; font-weight:600;")
        ea.setToolTip("No. Absen (boleh diubah bila ada nomor yang dilewati)")
        sp = QWidget()
        sp.setFixedWidth(34)
        en = QLineEdit(nama)
        en.setMinimumHeight(38)
        en.setPlaceholderText("Nama siswa")
        hb = tombol("Hapus", nama="hapusTeks")
        hb.clicked.connect(lambda _=False, ww=w: self._hapus(ww))
        h.addWidget(ea)
        h.addWidget(sp)
        h.addWidget(en, 1)
        h.addSpacing(24)
        h.addWidget(hb)
        self.baris_lay.addWidget(w)
        self.baris_siswa.append((w, ea, en))
        return en

    def _isi(self, daftar):
        for w, _, _ in self.baris_siswa:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        self.baris_siswa = []
        for d in daftar:
            self._baris(d["absen"], d["nama"])

    def _hapus(self, w):
        self.baris_siswa = [b for b in self.baris_siswa if b[0] is not w]
        w.hide()
        w.setParent(None)
        w.deleteLater()

    def tambah(self):
        terbesar = 0
        for _, ea, _ in self.baris_siswa:
            try:
                terbesar = max(terbesar, int(ea.text()))
            except ValueError:
                pass
        self._baris(terbesar + 1, "").setFocus()

    def simpan(self):
        if not self.ctx.identitas_lengkap():
            self.pesan.tampil("Isi Identitas (kelas dan tahun pelajaran) dulu.", "galat")
            return
        daftar, dipakai = [], set()
        for r, (_, ea, en) in enumerate(self.baris_siswa):
            a, n = ea.text().strip(), en.text().strip()
            if not a and not n:
                continue
            try:
                ai = int(a)
                assert 1 <= ai <= 49
            except (ValueError, AssertionError):
                self.pesan.tampil(f"Baris {r + 1}: No. Absen harus angka 1 sampai 49.", "galat")
                return
            if ai in dipakai:
                self.pesan.tampil(f"No. Absen {ai} dipakai dua kali.", "galat")
                return
            dipakai.add(ai)
            daftar.append({"absen": ai, "nama": n})
        daftar.sort(key=lambda d: d["absen"])
        modul_siswa.simpan(self.ctx.folder_kelas, daftar)
        self._isi(daftar)
        i = self.ctx.peng.identitas
        self.kepala.sub.setText(f"Kelas {i.get('kelas') or '(isi dulu di Identitas)'} (dari Identitas) · "
                                f"{len(daftar)} siswa. No. Absen mengikuti urutan dan dipakai untuk mencocokkan "
                                "lembar jawab.")
        self.pesan.sembunyi()
        self.pesan_inline.setText("Daftar siswa tersimpan di komputer ini.")
        self.pesan_inline.show()
        self.ctx.berubah.emit()

    def ekspor_format(self):
        kelas = (self.ctx.peng.identitas.get("kelas") or "Kelas").strip().replace(" ", "_")
        saran = str(self.ctx.peng.folder_data / f"Format_Daftar_Siswa_{kelas}.xlsx")
        p, _ = QFileDialog.getSaveFileName(self, "Simpan format Excel daftar siswa", saran, "Excel (*.xlsx)")
        if not p:
            return
        try:
            hasil = modul_siswa.buat_templat_excel(p, daftar=self.ctx.siswa() or None)
        except Exception as e:  # noqa: BLE001
            galat(self, "Gagal menyimpan format", f"Format Excel tidak bisa dibuat: {e}")
            return
        self.pesan.tampil(f"Format Excel tersimpan: {hasil.name}. Isi nama siswa lalu impor kembali di sini.")
        buka(hasil)

    def impor(self):
        p, _ = QFileDialog.getOpenFileName(self, "Pilih file daftar siswa", "",
                                           "Excel atau CSV (*.xlsx *.csv *.txt)")
        if not p:
            return
        try:
            daftar = modul_siswa.impor(p)
        except Exception as e:  # noqa: BLE001
            galat(self, "Impor gagal", f"File tidak bisa dibaca: {e}")
            return
        if not daftar:
            galat(self, "Impor", "Tidak ada nama siswa yang ditemukan. Pastikan ada kolom Nama.")
            return
        self._isi(daftar)
        self.pesan.tampil(f"{len(daftar)} siswa dibaca dari file. Periksa, lalu klik Simpan.", "awas")


__all__ = ["Halaman", "HalBeranda", "HalIdentitas", "HalSiswa", "QGridLayout"]
