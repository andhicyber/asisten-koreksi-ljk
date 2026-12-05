"""Menu Butuh Validasi: Periksa jawaban, Pilih lembar kembar,
Validasi tanpa koreksi, Perbaiki No. Absen.

Gambar lembar hanya ditampilkan ke guru di layar ini.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QSpinBox,
                               QVBoxLayout, QWidget)

from .. import baca
from ..excel import potongan_soal
from ..lembar import X0, X1
from ..nilai import hitung
from ..proses import rapikan_nama
from .gaya import (BarisPil, NavKasus, Pesan, angka, baris, buka, chip, gulir, kartu, kepala_halaman, label, pemisah,
                   pixmap_dari, tanya, tombol)


def _potong_absen(img, L_hal):
    """Kotak No. Absen (tulisan + puluhan + satuan) disusun bertumpuk agar terbaca di gambar kecil."""
    import numpy as np

    if img is None or "absen" not in L_hal:
        return None
    s = baca.SKALA
    bagian = []
    for nama in ("puluhan", "satuan"):
        kot = list(L_hal["absen"][nama].values())
        x0 = min(k[0] for k in kot) - 46
        x1 = max(k[0] + k[2] for k in kot) + 4
        y0 = min(k[1] for k in kot) - 4
        y1 = max(k[1] + k[2] for k in kot) + 4
        bagian.append(img[int(y0 * s):int(y1 * s), max(0, int(x0 * s)):int(x1 * s)])
    t = L_hal.get("absen_tulis")
    if t:
        x0, y0 = t[0][0] - 72, t[0][1] - 3
        x1, y1 = t[-1][0] + t[-1][2] + 4, t[0][1] + t[0][3] + 3
        bagian.insert(0, img[int(y0 * s):int(y1 * s), int(x0 * s):int(x1 * s)])
    lebar = max(b.shape[1] for b in bagian)
    hasil = [np.pad(b, ((4, 4), (0, lebar - b.shape[1])), constant_values=255) for b in bagian]
    return np.vstack(hasil)


def _potong_blok(img, L_hal, awalan):
    """Potong gambar lurus pada gabungan blok yang namanya diawali salah satu awalan (pt -> px)."""
    if img is None:
        return None
    kotak = [b["kotak"] for b in L_hal.get("blok", []) if b["nama"].startswith(awalan)]
    if not kotak:
        return None
    s = baca.SKALA
    x0 = min(k[0] for k in kotak) - 6
    y0 = min(k[1] for k in kotak) - 6
    x1 = max(k[0] + k[2] for k in kotak) + 6
    y1 = max(k[1] + k[3] for k in kotak) + 6
    return img[max(0, int(y0 * s)):int(y1 * s), max(0, int(x0 * s)):int(x1 * s)]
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

    kata_nav = "Kasus"
    ket_nav = "kasus belum dipilih"
    lebar_maks = 1100

    def __init__(self, ctx):
        super().__init__(ctx)
        self.hitung_kanan = label("", wrap=False)
        self.hitung_kanan.setStyleSheet("font-weight:700; color:#4B5565;")
        self.kepala = kepala_halaman(self.judul, self.sub, [self.hitung_kanan])
        self.kepala.layout().setAlignment(self.hitung_kanan, Qt.AlignBottom)
        self.kepala.setMaximumWidth(self.lebar_maks)
        self.v.addWidget(self.kepala)
        self.nav = NavKasus(self.kata_nav, self.ket_nav)
        self.nav.pindah.connect(self._ke_kasus)
        self.pil = BarisPil()
        self.pil.dipilih.connect(self._pilih)
        self.v.addWidget(self.pil)
        self.pesan = Pesan()
        self.v.addWidget(self.pesan)
        self.isi = QWidget()
        self.isi.setMaximumWidth(self.lebar_maks)
        self.isi_lay = QVBoxLayout(self.isi)
        self.isi_lay.setContentsMargins(0, 0, 0, 0)
        self.isi_lay.setSpacing(12)
        self.v.addWidget(self.isi)
        self.v.addStretch(1)
        self.mapel = None
        self.i = 0

    def segarkan(self):
        m = self.ctx.mapel_sah()
        daftar = self.ctx.daftar_mapel()
        self.pil.isi([(x, self.ctx.ujian(x).mapel) for x in daftar], m)
        self.pil.setVisible(len(daftar) > 1)
        self.pesan.sembunyi()
        self._pilih(m, reset=True)

    def _pilih(self, m, reset=True):
        self.hitung_kanan.setText("")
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
        nav = NavKasus(self.kata_nav, self.ket_nav)
        nav.pindah.connect(self._ke_kasus)
        nav.atur(self.i, n)
        return nav

    def _ke_kasus(self, i):
        self.i = max(0, i)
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

    lebar_maks = 860

    def segarkan(self):
        super().segarkan()
        i = getattr(self.ctx, "mulai_periksa", None)
        if i is not None:
            self.ctx.mulai_periksa = None
            self._ke_kasus(i)

    def tampil(self, u):
        rk = hitung(u)
        daftar = rk.cek
        if not daftar:
            self.isi_lay.addWidget(kartu(label("Tidak ada jawaban yang perlu dicek untuk mapel ini.")))
            return
        self.i = min(self.i, len(daftar) - 1)
        self.hitung_kanan.setText(f"{self.i + 1} dari {len(daftar)}")
        it = daftar[self.i]
        nama = self.ctx.nama_siswa().get(it.absen, "")
        l = u.satu_lembar(it.lembar_id) if it.lembar_id else None
        img = _gambar(u, l) if l else None
        pot = potongan_soal(img, u.layout(l["versi"])["halaman"][str(l["hal"])], it.jenis, it.nomor) \
            if img is not None else None
        jenis = {"pg": "PG", "isian": "Isian", "uraian": "Uraian"}[it.jenis]
        b = rk.bobot
        satuan = b["uraian"] if it.jenis == "uraian" else (b["pg"] if it.jenis == "pg" else b["isian"])
        judul = baris(chip(jenis, "biru"), label(f"<b style='font-size:15px'>{jenis} {it.nomor}</b>"
                                                  f"<span style='color:#4B5565'> · Absen {it.absen:02d}"
                                                  f"{(' · ' + nama) if nama else ''}"
                                                  f"{(' · ' + u.mapel) if len(self.ctx.daftar_mapel()) > 1 else ''}"
                                                  "</span>", wrap=False))
        g = _gambar_label(pot, 780) if pot is not None else label("(potongan gambar tidak tersedia)")
        g.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        g.setStyleSheet("background:#FAFAF9; border:1px solid #94A3B8; border-radius:6px; padding:10px;")
        kiri = QVBoxLayout()
        kiri.setSpacing(2)
        kiri.addWidget(label("<b>Kunci / rubrik</b>", "kecil"))
        kiri.addWidget(label(it.kunci_jawab or "(kunci kosong)"))
        if it.teks:
            kiri.addWidget(label(f"<span style='color:#4B5565'>Dibaca: {it.teks}</span>", "kecil"))
        kanan = QVBoxLayout()
        kanan.setSpacing(2)
        kanan.addWidget(label("<b>Alasan perlu dicek</b>", "kecil"))
        kanan.addWidget(label(it.alasan))
        dua = QHBoxLayout()
        dua.setSpacing(24)
        dua.addLayout(kiri, 1)
        dua.addLayout(kanan, 1)
        self.pilihan = QButtonGroup(self)
        bar = QHBoxLayout()
        bar.setSpacing(10)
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
        sumber = {"kode": "aplikasi", "AI": "AI", "guru": "guru"}.get(it.sumber_usulan, it.sumber_usulan or "aplikasi")
        usul = "-" if it.usulan is None else angka(it.usulan)
        ket = "Level uraian (skor = level × " + angka(satuan) + ")" if it.jenis == "uraian" else "Skor"
        tb = QHBoxLayout()
        sb = tombol("Sebelumnya", lambda: self._ke_kasus(self.i - 1))
        sb.setEnabled(self.i > 0)
        tb.addWidget(sb)
        tb.addWidget(tombol("Simpan & lanjut", lambda: self.simpan(u, it), "utama"))
        if it.jenis == "isian" and it.teks:
            tb.addWidget(tombol("Benar + jadikan kunci", lambda: self.jadikan_kunci(u, it), "garisBiru"))
        tb.addStretch(1)
        self.isi_lay.addWidget(kartu(judul, g, dua, label(f"<b>{ket}</b> (usulan {sumber}: {usul})", "kecil"), bar,
                                     pemisah(), tb, jarak=14, margin=22))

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
    lebar_maks = 16777215

    def tampil(self, u):
        rk = hitung(u)
        daftar = rk.kembar
        if not daftar:
            self.kepala.sub.setText(self.sub)
            self.isi_lay.addWidget(kartu(label("Tidak ada lembar kembar untuk mapel ini.")))
            return
        self.i = min(self.i, len(daftar) - 1)
        absen, hal, ids = daftar[self.i]
        nama = self.ctx.nama_siswa().get(absen, "")
        lembar = [u.satu_lembar(lid) for lid in ids]
        mirip = ""
        try:
            from ..proses import _korelasi, _peta_tinta

            cache: dict = {}
            p = [_peta_tinta(u, l, cache) for l in lembar[:2]]
            if all(x is not None for x in p):
                mirip = f" (kemiripan {angka(round(_korelasi(p[0], p[1]), 2))})"
        except Exception:  # noqa: BLE001
            pass
        self.kepala.sub.setText(f"{u.mapel} · Absen {absen:02d}{(' ' + nama) if nama else ''} · halaman {hal} punya "
                                f"{len(ids)} lembar dengan kertas berbeda{mirip}. Siswa ini belum dinilai sampai dipilih.")
        self.isi_lay.addWidget(self.navigasi(len(daftar)))
        baris_k = QHBoxLayout()
        baris_k.setSpacing(20)
        for l in lembar:
            lid = l["id"]
            img = _gambar(u, l)
            v = QVBoxLayout()
            v.setSpacing(10)
            v.addWidget(baris(label(f"<b>{l['berkas_asli']}</b>", wrap=False),
                              label(f"dipindai {l['waktu'][11:16].replace(':', '.')}", "kecil", wrap=False),
                              regang=1))
            gl = _gambar_label(img, 460)
            gl.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
            v.addWidget(gl)
            v.addWidget(baris(tombol("Ini yang benar", lambda _=False, x=lid: self.pilih_ini(u, absen, hal, ids, x),
                                     "utama"),
                              tombol("Absen salah...", lambda _=False, x=lid: self.absen_salah(u, x, absen))))
            w = QWidget()
            w.setLayout(v)
            baris_k.addWidget(kartu(w, margin=16), 1)
        w = QWidget()
        w.setLayout(baris_k)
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
    judul = "Validasi lembar tanpa koreksi"
    sub = ("Jalur PG + koreksi manual. Tidak ditemukan coretan nomor atau tanda kotak 1/2 dari guru di lembar ini, "
           "jadi isian dan uraiannya belum dinilai.")
    kata_nav = "Lembar"
    ket_nav = "lembar belum divalidasi"
    lebar_maks = 860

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
        self.isi_lay.addWidget(self.navigasi(len(ids)))
        tb = baris(tombol("Benar semua", lambda: self.putus(u, l, "benar_semua"), "utama"),
                   tombol("Salah jawaban (pindahkan)", lambda: self.putus(u, l, "salah_jawaban"), "garisMerah"),
                   tombol("Ada koreksi, tidak terbaca", lambda: self.putus(u, l, "tidak_terbaca")))
        tb.setToolTip("Benar semua: isian penuh, uraian level 2. Salah jawaban: lembar dipindah ke "
                      "4_cek_gagal_scan/salah_jawaban. Ada koreksi tidak terbaca: semua nomor masuk Periksa jawaban.")
        self.isi_lay.addWidget(tb)
        img = _gambar(u, l)
        pot = _potong_blok(img, u.layout(l["versi"])["halaman"][str(l["hal"])], ("isian", "uraian"))
        gl = _gambar_label(pot if pot is not None else img, 780)
        gl.setAlignment(Qt.AlignCenter)
        gl.setStyleSheet("background:#FAFAF9; border:1px solid #E3E8EF; border-radius:8px; padding:8px;")
        self.isi_lay.addWidget(kartu(
            baris(label(f"<b>{l['berkas_asli']}</b>", wrap=False),
                  label(f"{u.mapel} · Absen {absen:02d} · halaman {l['hal']}", "kecil", wrap=False), regang=1),
            gl, label("Benar semua: isian penuh, uraian level 2. Salah jawaban: lembar dipindah ke "
                      "4_cek_gagal_scan/salah_jawaban. Ada koreksi tidak terbaca: semua nomor masuk Periksa jawaban.",
                      "kecil"), margin=16))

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
    lebar_maks = 980

    def tampil(self, u):
        rk = hitung(u)
        daftar = rk.absen_ragu
        if not daftar:
            self.isi_lay.addWidget(kartu(label("Semua lembar punya No. Absen yang jelas.")))
            return
        for l in daftar:
            img = _gambar(u, l)
            alasan = {"kosong": "kotak No. Absen kosong", "ragu": "silang No. Absen ragu atau ganda"}.get(
                l.get("absen_status"), "No. Absen tidak terbaca")
            pot = _potong_absen(img, u.layout(l["versi"])["halaman"][str(l["hal"])])
            gb = _gambar_label(pot, 280)
            gb.setStyleSheet("background:#F8FAFC; border:1px solid #E3E8EF; border-radius:8px; padding:6px;")
            gb.setToolTip("Klik untuk melihat seluruh lembar")
            gb.mousePressEvent = lambda _e, ll=l: buka(u.folder / ll["berkas_lurus"]) if ll.get("berkas_lurus") else None
            e = QLineEdit(str(l["absen"]) if l.get("absen") else "")
            e.setFixedWidth(80)
            e.setMinimumHeight(38)
            e.setAlignment(Qt.AlignCenter)
            info = QVBoxLayout()
            info.setSpacing(2)
            info.addWidget(label(f"<b>{l['berkas_asli']}</b>", wrap=False))
            info.addWidget(label(f"{u.mapel} · hal. {l['hal']} · {alasan}", "kecil"))
            h = QHBoxLayout()
            h.setSpacing(16)
            h.addWidget(gb)
            h.addLayout(info, 1)
            h.addWidget(label("No. Absen", "kecil", wrap=False))
            h.addWidget(e)
            h.addWidget(tombol("Simpan", lambda _=False, ll=l, ee=e: self.simpan(u, ll, ee), "utama"))
            h.addWidget(tombol("Hapus lembar", lambda _=False, ll=l: self.hapus(u, ll), "garisMerah"))
            self.isi_lay.addWidget(kartu(h, margin=16))
        self.isi_lay.addWidget(label("\"Hapus lembar\" untuk scan yang bukan lembar siswa (kertas kosong, lembar contoh, "
                                     "scan rusak yang sudah dipindai ulang). Lembar dihapus permanen setelah "
                                     "konfirmasi. Klik gambar untuk melihat seluruh lembar.", "kecil"))

    def simpan(self, u, l, e):
        try:
            n = int(e.text().strip())
            assert 1 <= n <= 49
        except (ValueError, AssertionError):
            self.pesan.tampil("No. Absen harus angka 1 sampai 49.", "galat")
            return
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
