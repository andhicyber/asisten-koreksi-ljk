"""Menu Butuh Validasi: Periksa jawaban, Pilih lembar kembar,
Validasi tanpa koreksi, Perbaiki No. Absen.

Gambar lembar hanya ditampilkan ke guru di layar ini.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QInputDialog, QLabel, QSpinBox, QVBoxLayout, QWidget)

from .. import baca
from ..excel import potongan_soal
from ..lembar import X0, X1
from ..nilai import hitung
from ..proses import rapikan_nama
from .gaya import BarisPil, Pesan, angka, buka, gulir, kartu, kepala_halaman, label, pixmap_dari, tanya, tombol
from .hal_dasar import Halaman


def _gambar(u, l):
    if not l.get("berkas_lurus"):
        return None
    p = u.folder / l["berkas_lurus"]
    return baca.baca_jpg(p) if p.exists() else None


def _gambar_label(img, lebar):
    lb = QLabel()
    if img is None:
        lb.setText("(gambar tidak ditemukan)")
    else:
        lb.setPixmap(pixmap_dari(img, lebar))
    lb.setStyleSheet("background:white; border:1px solid #CBD2DC;")
    return lb


class _DasarValidasi(Halaman):
    judul = ""
    sub = ""

    def __init__(self, ctx):
        super().__init__(ctx)
        self.kepala = kepala_halaman(self.judul, self.sub)
        self.v.addWidget(self.kepala)
        self.pil = BarisPil()
        self.pil.dipilih.connect(self._pilih)
        self.v.addWidget(self.pil)
        self.pesan = Pesan()
        self.v.addWidget(self.pesan)
        self.isi = QWidget()
        self.isi_lay = QVBoxLayout(self.isi)
        self.isi_lay.setContentsMargins(0, 0, 0, 0)
        self.isi_lay.setSpacing(12)
        self.v.addWidget(self.isi)
        self.v.addStretch(1)
        self.mapel = None
        self.i = 0

    def segarkan(self):
        m = self.ctx.mapel_sah()
        self.pil.isi([(x, x) for x in self.ctx.daftar_mapel()], m)
        self.pesan.sembunyi()
        self._pilih(m, reset=True)

    def _pilih(self, m, reset=True):
        self.mapel = m
        if reset:
            self.i = 0
            self.pesan.sembunyi()
        if m:
            self.ctx.pilih_mapel(m)
        self._bersih()
        u = self.ctx.ujian(m) if m else None
        if not u:
            self.isi_lay.addWidget(label("Belum ada mapel."))
            return
        self.tampil(u)

    def _bersih(self):
        while self.isi_lay.count():
            it = self.isi_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
            elif it.layout():
                _hapus_layout(it.layout())

    def ulang(self):
        self._pilih(self.mapel, reset=False)
        self.ctx.berubah.emit()

    def tampil(self, u):
        raise NotImplementedError

    def navigasi(self, n, teks_sisa=""):
        h = QHBoxLayout()
        h.addWidget(label(f"<b>{self.i + 1} dari {n}</b> {teks_sisa}", wrap=False))
        h.addStretch(1)
        sb = tombol("Sebelumnya", lambda: self._geser(-1, n))
        bb = tombol("Berikutnya", lambda: self._geser(1, n))
        sb.setEnabled(self.i > 0)
        bb.setEnabled(self.i < n - 1)
        h.addWidget(sb)
        h.addWidget(bb)
        w = QWidget()
        w.setLayout(h)
        return w

    def _geser(self, d, n):
        self.i = max(0, min(n - 1, self.i + d))
        self._pilih(self.mapel, reset=False)


def _hapus_layout(lay):
    while lay.count():
        it = lay.takeAt(0)
        if it.widget():
            it.widget().deleteLater()
        elif it.layout():
            _hapus_layout(it.layout())


# ---------------------------------------------------------------------------
class HalPeriksa(_DasarValidasi):
    judul = "Periksa jawaban"
    sub = "Jawaban yang ragu. Usulan sudah terpilih, guru yang memutuskan."

    def tampil(self, u):
        rk = hitung(u)
        daftar = rk.cek
        if not daftar:
            self.isi_lay.addWidget(kartu(label("Tidak ada jawaban yang perlu dicek untuk mapel ini.")))
            return
        self.i = min(self.i, len(daftar) - 1)
        it = daftar[self.i]
        nama = self.ctx.nama_siswa().get(it.absen, "")
        l = u.satu_lembar(it.lembar_id) if it.lembar_id else None
        img = _gambar(u, l) if l else None
        pot = potongan_soal(img, u.layout(l["versi"])["halaman"][str(l["hal"])], it.jenis, it.nomor) \
            if img is not None else None
        jenis = {"pg": "PG", "isian": "Isian", "uraian": "Uraian"}[it.jenis]
        b = rk.bobot
        satuan = b["uraian"] if it.jenis == "uraian" else (b["pg"] if it.jenis == "pg" else b["isian"])
        self.isi_lay.addWidget(self.navigasi(len(daftar), "jawaban belum diputuskan"))
        info = [f"<span style='font-size:18px;font-weight:700'>{jenis} {it.nomor}</span> · Absen {it.absen:02d}"
                f" {('· ' + nama) if nama else ''}"]
        if it.teks:
            info.append(f"<b>Dibaca:</b> {it.teks}")
        if it.kunci_jawab:
            info.append(f"<b>Kunci / pedoman:</b> {it.kunci_jawab}")
        info.append(f"<b>Alasan perlu dicek:</b> {it.alasan}")
        g = _gambar_label(pot, 900) if pot is not None else label("(potongan gambar tidak tersedia)")
        self.pilihan = QButtonGroup(self)
        bar = QHBoxLayout()
        for o in it.opsi:
            teks = f"{o}" if it.jenis == "uraian" else ("0" if o == 0 else angka(satuan))
            bt = tombol(teks, nama="skor")
            bt.setCheckable(True)
            bt.setProperty("nilai", o)
            if it.usulan is not None and o == it.usulan:
                bt.setChecked(True)
            self.pilihan.addButton(bt)
            bar.addWidget(bt)
        bar.addStretch(1)
        ket = ("Level uraian 0/1/2 (skor = level × " + angka(satuan) + ")") if it.jenis == "uraian" else "Skor soal ini"
        usul = "-" if it.usulan is None else it.usulan
        tb = QHBoxLayout()
        tb.addWidget(tombol("Simpan & lanjut", lambda: self.simpan(u, it), "utama"))
        if it.jenis == "isian" and it.teks:
            tb.addWidget(tombol("Benar + jadikan kunci", lambda: self.jadikan_kunci(u, it)))
        tb.addStretch(1)
        self.isi_lay.addWidget(kartu(label("<br>".join(info)), g,
                                     label(f"{ket} · usulan {it.sumber_usulan or 'kode'}: {usul}", "kecil"), bar, tb))

    def _nilai_terpilih(self):
        b = self.pilihan.checkedButton()
        return None if b is None else b.property("nilai")

    def simpan(self, u, it):
        v = self._nilai_terpilih()
        if v is None:
            self.pesan.tampil("Pilih skor dulu.", "awas")
            return
        u.set_keputusan(it.kunci, float(v), it.alasan)
        u.catat("Periksa jawaban", f"{it.absen:02d}", f"{it.jenis.capitalize()} {it.nomor}", it.teks,
                "-" if it.usulan is None else it.usulan, f"Skor {v}")
        self.pesan.tampil(f"Tersimpan: {it.jenis} {it.nomor} absen {it.absen:02d} = {v}.")
        self.ulang()

    def jadikan_kunci(self, u, it):
        k = u.kunci()
        lama = k.get("isian", {}).get(str(it.nomor), "")
        alt = [a.strip() for a in lama.split("/") if a.strip()]
        if it.teks.strip() and it.teks.strip() not in alt:
            alt.append(it.teks.strip())
        k.setdefault("isian", {})[str(it.nomor)] = " / ".join(alt)
        u.simpan_kunci(k)
        u.set_keputusan(it.kunci, 1.0, "dijadikan kunci")
        u.catat("Periksa jawaban", f"{it.absen:02d}", f"Isian {it.nomor}", it.teks, it.usulan,
                "Benar + dijadikan kunci")
        self.pesan.tampil(f"\"{it.teks}\" ditambahkan sebagai jawaban benar isian {it.nomor}. "
                          "Siswa lain dengan jawaban sama ikut benar.")
        self.ulang()


# ---------------------------------------------------------------------------
class HalKembar(_DasarValidasi):
    judul = "Pilih lembar kembar"
    sub = ("Satu No. Absen punya lebih dari satu lembar untuk halaman yang sama, dan kertasnya berbeda. "
           "Siswa ini belum dinilai sampai dipilih. Lembar yang tidak dipilih dipindah, tidak dihapus.")

    def tampil(self, u):
        rk = hitung(u)
        daftar = rk.kembar
        if not daftar:
            self.isi_lay.addWidget(kartu(label("Tidak ada lembar kembar untuk mapel ini.")))
            return
        self.i = min(self.i, len(daftar) - 1)
        absen, hal, ids = daftar[self.i]
        nama = self.ctx.nama_siswa().get(absen, "")
        self.isi_lay.addWidget(self.navigasi(len(daftar), f"· Absen {absen:02d} {nama} · halaman {hal}"))
        baris = QHBoxLayout()
        for lid in ids:
            l = u.satu_lembar(lid)
            img = _gambar(u, l)
            v = QVBoxLayout()
            v.addWidget(label(f"<b>{l['berkas_asli']}</b> · dipindai {l['waktu'].replace('T', ' ')}", "kecil"))
            v.addWidget(gulir(_gambar_label(img, 520)), 1)
            tb = QHBoxLayout()
            tb.addWidget(tombol("Ini yang benar", lambda _=False, x=lid: self.pilih_ini(u, absen, hal, ids, x), "utama"))
            tb.addWidget(tombol("Absen salah...", lambda _=False, x=lid: self.absen_salah(u, x, absen)))
            v.addLayout(tb)
            w = QWidget()
            w.setLayout(v)
            w.setMinimumHeight(640)
            baris.addWidget(kartu(w, margin=10))
        w = QWidget()
        w.setLayout(baris)
        self.isi_lay.addWidget(w)

    def pilih_ini(self, u, absen, hal, ids, dipilih):
        for lid in ids:
            if lid != dipilih:
                u.pindahkan_lembar(lid, "kembar_dipindah", "kembar")
        l = u.satu_lembar(dipilih)
        u.catat("Pilih lembar kembar", f"{absen:02d}", f"Halaman {hal}", f"{len(ids)} lembar", "-",
                f"{l['berkas_asli']} dipakai, lainnya ke 4_cek_gagal_scan/kembar")
        rapikan_nama(u)
        self.pesan.tampil(f"Absen {absen:02d} dinilai dengan {l['berkas_asli']}.")
        self.ulang()

    def absen_salah(self, u, lid, absen_lama):
        n, ok = QInputDialog.getInt(self, "Absen salah", "Lembar ini sebenarnya milik No. Absen:", absen_lama, 1, 49)
        if not ok or n == absen_lama:
            return
        u.ubah_lembar(lid, absen_guru=n)
        u.catat("Pilih lembar kembar", f"{absen_lama:02d}", "No. Absen", "-", "-", f"Lembar dicatat sebagai absen {n:02d}")
        rapikan_nama(u)
        self.pesan.tampil(f"Lembar dicatat sebagai Absen {n:02d}. Kedua siswa dinilai ulang.")
        self.ulang()


# ---------------------------------------------------------------------------
class HalValidasi(_DasarValidasi):
    judul = "Validasi tanpa koreksi"
    sub = ("Mode PG + koreksi manual. Tidak ditemukan coretan nomor atau silang kotak 1/2 dari guru di lembar ini, "
           "jadi isian dan uraiannya belum dinilai.")

    def tampil(self, u):
        rk = hitung(u)
        ids = sorted(set(rk.tanpa_koreksi))
        if u.mode != "manual":
            self.isi_lay.addWidget(kartu(label("Menu ini hanya untuk mode PG + koreksi manual.")))
            return
        if not ids:
            self.isi_lay.addWidget(kartu(label("Semua lembar sudah punya tanda koreksi atau sudah divalidasi.")))
            return
        self.i = min(self.i, len(ids) - 1)
        lid = ids[self.i]
        l = u.satu_lembar(lid)
        absen = u.absen_lembar(l)
        self.isi_lay.addWidget(self.navigasi(len(ids), f"· {l['berkas_asli']} · Absen {absen:02d} · halaman {l['hal']}"))
        tb = QHBoxLayout()
        tb.addWidget(tombol("Benar semua", lambda: self.putus(u, l, "benar_semua"), "utama"))
        tb.addWidget(tombol("Salah jawaban (pindahkan)", lambda: self.putus(u, l, "salah_jawaban"), "bahaya"))
        tb.addWidget(tombol("Ada koreksi, tidak terbaca", lambda: self.putus(u, l, "tidak_terbaca")))
        tb.addStretch(1)
        self.isi_lay.addWidget(kartu(tb, label("Benar semua: isian penuh, uraian level 2. Salah jawaban: lembar "
                                               "dipindah ke 4_cek_gagal_scan/salah_jawaban. Ada koreksi tidak "
                                               "terbaca: semua nomor masuk Periksa jawaban.", "kecil"),
                                     _gambar_label(_gambar(u, l), 760)))

    def putus(self, u, l, keputusan):
        absen = u.absen_lembar(l)
        teks = {"benar_semua": "Benar semua", "salah_jawaban": "Salah jawaban, lembar dipindah",
                "tidak_terbaca": "Ada koreksi, tidak terbaca"}[keputusan]
        if keputusan == "salah_jawaban":
            u.pindahkan_lembar(l["id"], "salah_jawaban", "salah_jawaban")
        else:
            u.set_validasi(l["id"], keputusan)
        u.catat("Validasi tanpa koreksi", f"{absen:02d}", f"Halaman {l['hal']}", "-", "-", teks)
        self.pesan.tampil(f"Absen {absen:02d}: {teks}.")
        self.ulang()


# ---------------------------------------------------------------------------
class HalAbsen(_DasarValidasi):
    judul = "Perbaiki No. Absen"
    sub = "Lembar yang kotak No. Absen-nya kosong atau ragu. Gambar hanya ditampilkan untuk guru, tidak dibaca AI."

    def tampil(self, u):
        rk = hitung(u)
        daftar = rk.absen_ragu
        if not daftar:
            self.isi_lay.addWidget(kartu(label("Semua lembar punya No. Absen yang jelas.")))
            return
        self.i = min(self.i, len(daftar) - 1)
        l = daftar[self.i]
        img = _gambar(u, l)
        alasan = {"kosong": "kotak No. Absen kosong", "ragu": "silang No. Absen ragu atau ganda"}.get(
            l.get("absen_status"), "No. Absen tidak terbaca")
        self.isi_lay.addWidget(self.navigasi(len(daftar), f"· {l['berkas_asli']} · halaman {l['hal']} · {alasan}"))
        potong = None
        if img is not None:
            s = baca.SKALA
            potong = img[int(140 * s):int(212 * s), int((X0 - 6) * s):int((X1 + 6) * s)]
        self.spin = QSpinBox()
        self.spin.setRange(1, 49)
        self.spin.setFixedWidth(100)
        if l.get("absen"):
            self.spin.setValue(int(l["absen"]))
        tb = QHBoxLayout()
        tb.addWidget(label("No. Absen", wrap=False))
        tb.addWidget(self.spin)
        tb.addWidget(tombol("Simpan", lambda: self.simpan(u, l), "utama"))
        tb.addStretch(1)
        tb.addWidget(tombol("Hapus lembar", lambda: self.hapus(u, l), "bahaya"))
        self.isi_lay.addWidget(kartu(_gambar_label(potong, 900), tb,
                                     label("\"Hapus lembar\" untuk scan yang bukan lembar siswa (kertas kosong, lembar "
                                           "contoh, scan rusak yang sudah dipindai ulang). Dihapus permanen.", "kecil"),
                                     _gambar_label(img, 560)))

    def simpan(self, u, l):
        n = self.spin.value()
        u.ubah_lembar(l["id"], absen_guru=n)
        u.catat("Perbaiki No. Absen", f"{n:02d}", l["berkas_asli"], "-", l.get("absen") or "-", f"Absen {n:02d}")
        rapikan_nama(u)
        self.pesan.tampil(f"{l['berkas_asli']} dicatat sebagai Absen {n:02d}.")
        self.ulang()

    def hapus(self, u, l):
        if not tanya(self, "Hapus lembar", f"Hapus {l['berkas_asli']} halaman {l['hal']}?\n\nLembar ini dihapus "
                                           "permanen dan tidak ikut dinilai. Tindakan ini tidak bisa dibatalkan."):
            return
        u.hapus_lembar_permanen(l["id"])
        u.catat("Perbaiki No. Absen", "-", l["berkas_asli"], "-", "-", "Dihapus (bukan lembar siswa)")
        self.pesan.tampil(f"{l['berkas_asli']} dihapus.")
        self.ulang()


__all__ = ["HalPeriksa", "HalKembar", "HalValidasi", "HalAbsen", "buka", "Qt"]
