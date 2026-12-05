"""Halaman Beranda, Identitas, dan Siswa."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView,
                               QLineEdit, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import siswa as modul_siswa
from ..konfigurasi import nama_folder_asesmen, nama_folder_kelas
from ..nilai import MODE, hitung
from .gaya import Pesan, buka, galat, gulir, kartu, kepala_halaman, label, tombol, tanya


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
        self.baris_angka.setSpacing(12)
        self.v.addLayout(self.baris_angka)
        self.tabel = QTableWidget(0, 5)
        self.tabel.setHorizontalHeaderLabels(["Mapel", "Mode", "Siswa dinilai", "Butuh validasi", ""])
        hh = self.tabel.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabel.verticalHeader().hide()
        self.tabel.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabel.setSelectionMode(QTableWidget.NoSelection)
        self.v.addWidget(kartu(label("Kemajuan penilaian per mapel", wrap=False), self.tabel))
        self.v.addStretch(1)

    def _angka(self, judul, nilai, catatan):
        return kartu(label(judul, "kecil"), label(f"<span style='font-size:26px;font-weight:700'>{nilai}</span>"),
                     label(catatan, "kecil"), jarak=4)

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
        while self.baris_angka.count():
            w = self.baris_angka.takeAt(0).widget()
            if w:
                w.deleteLater()
        mapel = ctx.daftar_mapel()
        jml_siswa = len(ctx.siswa())
        total_validasi, total_dinilai = 0, 0
        self.tabel.setRowCount(len(mapel))
        for i, m in enumerate(mapel):
            u = ctx.ujian(m)
            try:
                r = hitung(u)
                dinilai = len([s for s in r.siswa.values() if s.skor.get("total") is not None])
                val = len(r.cek) + len(r.kembar) + len(r.absen_ragu) + len(set(r.tanpa_koreksi))
            except Exception:  # noqa: BLE001
                dinilai, val = 0, 0
            total_validasi += val
            total_dinilai += dinilai
            self.tabel.setItem(i, 0, QTableWidgetItem(u.mapel))
            self.tabel.setItem(i, 1, QTableWidgetItem(MODE.get(u.mode, u.mode)))
            self.tabel.setItem(i, 2, QTableWidgetItem(f"{dinilai}/{jml_siswa or '-'}"))
            self.tabel.setItem(i, 3, QTableWidgetItem(str(val) if val else "-"))
            b = tombol("Rekap" if dinilai else "Nilai")
            b.clicked.connect(lambda _=False, mm=m, d=dinilai: (self.ctx.pilih_mapel(mm),
                                                                 self.ke.emit("rekap" if d else "nilai")))
            self.tabel.setCellWidget(i, 4, b)
        self.tabel.setFixedHeight(42 + 40 * max(1, len(mapel)))
        for j in range(self.tabel.rowCount()):
            self.tabel.setRowHeight(j, 40)
        self.baris_angka.addWidget(self._angka("Mapel", len(mapel), "lembar jawab dibuat"))
        self.baris_angka.addWidget(self._angka("Siswa", jml_siswa, f"Kelas {ident.get('kelas') or '-'}"))
        self.baris_angka.addWidget(self._angka("Lembar dinilai", total_dinilai, "semua mapel"))
        self.baris_angka.addWidget(self._angka("Butuh validasi", total_validasi, "periksa, kembar, absen"))


# ---------------------------------------------------------------------------
class HalIdentitas(Halaman):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.v.addWidget(kepala_halaman("Identitas", "Dipakai di kepala lembar jawab dan rekap Excel. "
                                                     "Disimpan di komputer ini saja."))
        f = QFormLayout()
        f.setSpacing(10)
        f.setLabelAlignment(Qt.AlignRight)
        self.isian = {}
        for kunci, judul, contoh in [
            ("sekolah", "Nama sekolah", "SD Negeri Contoh 01"),
            ("asesmen", "Nama asesmen", "Asesmen Sumatif Akhir Semester"),
            ("singkatan_asesmen", "Singkatan asesmen", "ASAS (untuk nama folder)"),
            ("tahun_pelajaran", "Tahun pelajaran", "2026/2027"),
            ("guru", "Nama guru", "Nama dan gelar"),
            ("nip", "NIP", "boleh dikosongkan"),
            ("kelas", "Kelas", "III A"),
        ]:
            e = QLineEdit()
            e.setPlaceholderText(contoh)
            self.isian[kunci] = e
            f.addRow(judul, e)
        self.semester = QComboBox()
        self.semester.addItems(["Ganjil", "Genap"])
        f.insertRow(4, "Semester", self.semester)
        self.pesan = Pesan()
        self.lokasi = label("", "kecil")
        tb = QHBoxLayout()
        tb.addWidget(tombol("Simpan", self.simpan, "utama"))
        tb.addStretch(1)
        tb.addWidget(tombol("Buka folder data", lambda: buka(self.ctx.peng.folder_data)))
        tb.addWidget(tombol("Ganti lokasi folder data...", self.ganti_lokasi))
        self.v.addWidget(kartu(f, tb, self.pesan, self.lokasi))
        self.v.addStretch(1)

    def segarkan(self):
        i = self.ctx.peng.identitas
        for k, e in self.isian.items():
            e.setText(i.get(k, ""))
        self.semester.setCurrentText(i.get("semester") or "Ganjil")
        self.pesan.sembunyi()
        self._lokasi()

    def _lokasi(self):
        i = self.ctx.peng.identitas
        self.lokasi.setText(f"Folder data: {self.ctx.peng.folder_data}\nFolder kelas ini: "
                            f"{nama_folder_asesmen(i)}/{nama_folder_kelas(i)}")

    def simpan(self):
        data = {k: e.text().strip() for k, e in self.isian.items()}
        data["semester"] = self.semester.currentText()
        if not data["kelas"] or not data["tahun_pelajaran"]:
            self.pesan.tampil("Kelas dan tahun pelajaran wajib diisi.", "galat")
            return
        self.ctx.peng.identitas.update(data)
        self.ctx.peng.simpan()
        self.ctx.folder_kelas.mkdir(parents=True, exist_ok=True)
        self.pesan.tampil("Identitas tersimpan. Lembar jawab yang dibuat sesudah ini memakai identitas baru.")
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
        self.sub = label("", "subjudul")
        self.v.addWidget(kepala_halaman("Siswa", "", [tombol("Impor dari Excel/CSV", self.impor)]))
        self.v.addWidget(self.sub)
        self.tabel = QTableWidget(0, 2)
        self.tabel.setHorizontalHeaderLabels(["No. Absen", "Nama siswa"])
        self.tabel.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tabel.verticalHeader().hide()
        self.tabel.setMinimumHeight(380)
        tb = QHBoxLayout()
        tb.addWidget(tombol("+ Tambah siswa", self.tambah))
        tb.addWidget(tombol("Hapus baris terpilih", self.hapus))
        tb.addStretch(1)
        tb.addWidget(tombol("Simpan", self.simpan, "utama"))
        self.pesan = Pesan()
        self.v.addWidget(kartu(self.tabel, tb, self.pesan))
        self.v.addWidget(label("Nama siswa hanya dipakai di rekap Excel. Lembar jawab dicocokkan lewat No. Absen, "
                               "tidak pernah lewat nama.", "kecil"))
        self.v.addStretch(1)

    def segarkan(self):
        i = self.ctx.peng.identitas
        daftar = self.ctx.siswa()
        self.sub.setText(f"Kelas {i.get('kelas') or '(isi dulu di Identitas)'} · {len(daftar)} siswa. "
                         "No. Absen dipakai untuk mencocokkan lembar jawab.")
        self._isi(daftar)
        self.pesan.sembunyi()

    def _isi(self, daftar):
        self.tabel.setRowCount(len(daftar))
        for r, d in enumerate(daftar):
            self.tabel.setItem(r, 0, QTableWidgetItem(str(d["absen"])))
            self.tabel.setItem(r, 1, QTableWidgetItem(d["nama"]))

    def tambah(self):
        r = self.tabel.rowCount()
        terbesar = 0
        for i in range(r):
            try:
                terbesar = max(terbesar, int(self.tabel.item(i, 0).text()))
            except (AttributeError, ValueError):
                pass
        self.tabel.insertRow(r)
        self.tabel.setItem(r, 0, QTableWidgetItem(str(terbesar + 1)))
        self.tabel.setItem(r, 1, QTableWidgetItem(""))
        self.tabel.editItem(self.tabel.item(r, 1))

    def hapus(self):
        for r in sorted({i.row() for i in self.tabel.selectedIndexes()}, reverse=True):
            self.tabel.removeRow(r)

    def simpan(self):
        if not self.ctx.identitas_lengkap():
            self.pesan.tampil("Isi Identitas (kelas dan tahun pelajaran) dulu.", "galat")
            return
        daftar, dipakai = [], set()
        for r in range(self.tabel.rowCount()):
            a = (self.tabel.item(r, 0).text() if self.tabel.item(r, 0) else "").strip()
            n = (self.tabel.item(r, 1).text() if self.tabel.item(r, 1) else "").strip()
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
        self.pesan.tampil(f"Daftar {len(daftar)} siswa tersimpan di komputer ini.")
        self.ctx.berubah.emit()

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
