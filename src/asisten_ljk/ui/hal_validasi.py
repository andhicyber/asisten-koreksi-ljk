"""Menu Butuh Validasi: Periksa jawaban, Pilih lembar kembar,
Validasi tanpa koreksi, Perbaiki No. Absen.

Seluruh interaksi (form inline Absen salah, konfirmasi hapus inline,
navigasi titik hijau/biru, serta tombol Batalkan/Ubah) mengikuti mockup 100%
dengan penyimpanan & pemulihan nyata di data_ujian.db.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QVBoxLayout, QWidget)

from .. import baca
from ..excel import potongan_soal
from ..nilai import hitung
from ..proses import rapikan_nama
from .gaya import (buang_widget, BarisPil, NavKasus, Pesan, angka, baris, buka, chip, kartu, kepala_halaman, label,
                   pasang_pixmap_zoom, pemisah, pixmap_dari, tombol)
from .hal_dasar import Halaman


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
        pasang_pixmap_zoom(lb, pixmap_dari(img), lebar=lebar)
    lb.setStyleSheet("background:white; border:1px solid #CBD2DC;")
    return lb


def _hapus_layout(lay):
    while lay.count():
        it = lay.takeAt(0)
        if it.widget():
            w = it.widget()
            buang_widget(w)
        elif it.layout():
            _hapus_layout(it.layout())


def _banner_biru(teks: str, tombol_kanan: list[QWidget]) -> QFrame:
    f = QFrame()
    f.setObjectName("bannerBiru")
    h = QHBoxLayout(f)
    h.setContentsMargins(16, 12, 16, 12)
    h.setSpacing(12)
    h.addWidget(label(teks), 1)
    for b in tombol_kanan:
        h.addWidget(b)
    return f


class _DasarValidasi(Halaman):
    judul = ""
    sub = ""
    menu_id = ""
    kata_nav = "Kasus"
    ket_nav = "kasus belum dipilih"
    teks_semua_nav = "Semua kasus sudah dipilih"
    lebar_maks = 1100

    def __init__(self, ctx):
        super().__init__(ctx)
        self.hitung_kanan = label("", wrap=False)
        self.hitung_kanan.setStyleSheet("font-weight:600; color:#4B5565;")
        self.kepala = kepala_halaman(self.judul, self.sub, [self.hitung_kanan])
        self.kepala.layout().setAlignment(self.hitung_kanan, Qt.AlignBottom)
        self.kepala.setMaximumWidth(self.lebar_maks)
        self.v.addWidget(self.kepala)
        self.pil = BarisPil()
        self.pil.dipilih.connect(lambda m: self._pilih(m, reset=True))
        self.v.addWidget(self.pil)
        self.pesan = Pesan()
        self.pesan.setMaximumWidth(self.lebar_maks)
        self.v.addWidget(self.pesan)
        self.isi = QWidget()
        self.isi.setMaximumWidth(self.lebar_maks)
        self.isi_lay = QVBoxLayout(self.isi)
        self.isi_lay.setContentsMargins(0, 0, 0, 0)
        self.isi_lay.setSpacing(16)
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
            self._reset_sesi()
        if m:
            self.ctx.pilih_mapel(m)
        self._bersih()
        u = self.ctx.ujian(m) if m else None
        if not u:
            self.isi_lay.addWidget(label("Belum ada mapel."))
            return
        self.tampil(u)
        self._tampil_riwayat(u)

    def _tampil_riwayat(self, u):
        if not self.menu_id:
            return
        daftar = u.riwayat_aksi(self.menu_id, batas=5)
        kecuali = self._riwayat_terlihat_sesi()
        daftar = [r for r in daftar if r["id"] not in kecuali]
        if not daftar:
            return
        baris_r = []
        for r in daftar:
            jam = r["waktu"][11:16].replace(":", ".") if len(r["waktu"]) >= 16 else r["waktu"]
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(label(f"<span style='color:#4B5565; font-size:12px'>{jam}</span>&nbsp;&nbsp;{r['ringkasan']}"), 1)
            row.addWidget(tombol("Batalkan", lambda _=False, rid=r["id"]: self._batalkan_riwayat_persisten(u, rid),
                                 "garisBiruMuda"))
            w = QWidget()
            w.setLayout(row)
            baris_r.append(w)
        kepala_r = label("<b style='font-size:13px; color:#4B5565'>Riwayat keputusan tersimpan (bisa dibatalkan kapan saja)</b>",
                         "kecil")
        self.isi_lay.addWidget(kartu(kepala_r, *baris_r, jarak=8, margin=14))

    def _riwayat_terlihat_sesi(self) -> set[int]:
        return set()

    def _batalkan_riwayat_persisten(self, u, riwayat_id: int):
        d = u.batalkan_riwayat(riwayat_id)
        if not d:
            return
        rapikan_nama(u)
        self._reset_sesi()
        self.pesan.tampil(f"Dibatalkan: {d['ringkasan']}.", "biru")
        self.ulang()

    def _reset_sesi(self):
        pass

    def _bersih(self):
        while self.isi_lay.count():
            it = self.isi_lay.takeAt(0)
            if it.widget():
                w = it.widget()
                buang_widget(w)
            elif it.layout():
                _hapus_layout(it.layout())

    def ulang(self):
        # Ditunda dengan alasan yang sama seperti _ke_kasus: ulang() dipanggil dari klik tombol di dalam isi.
        def _jalankan():
            self._pilih(self.mapel, reset=False)
            self.ctx.berubah.emit()
        QTimer.singleShot(0, _jalankan)

    def tampil(self, u):
        raise NotImplementedError

    def navigasi(self, n: int, selesai: set[int] | None = None):
        nav = NavKasus(self.kata_nav, self.ket_nav)
        nav.pindah.connect(self._ke_kasus)
        nav.atur(self.i, n, selesai=selesai, teks_semua=self.teks_semua_nav)
        return nav

    def _ke_kasus(self, i: int):
        self.i = max(0, i)
        # Bangun ulang sesudah klik selesai diproses: tombol yang diklik ikut dibongkar oleh _pilih, dan
        # membongkarnya di tengah sinyal clicked-nya sendiri memicu crash access violation (crash.log 2026-12-10).
        QTimer.singleShot(0, lambda: self._pilih(self.mapel, reset=False))


# ---------------------------------------------------------------------------
class HalPeriksa(_DasarValidasi):
    judul = "Periksa jawaban"
    sub = "Jawaban yang ragu. Usulan AI sudah terpilih, guru yang memutuskan."
    menu_id = "periksa"
    lebar_maks = 820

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
        judul = baris(chip(jenis, "biru"), label(f"<b style='font-size:14px'>{jenis} {it.nomor}</b>"
                                                  f"<span style='color:#4B5565'> · Absen {it.absen:02d}"
                                                  f"{(' · ' + nama) if nama else ''}"
                                                  f"{(' · ' + u.mapel) if len(self.ctx.daftar_mapel()) > 1 else ''}"
                                                  "</span>", wrap=False))
        g = _gambar_label(pot, 760) if pot is not None else label("(potongan gambar tidak tersedia)")
        g.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        g.setStyleSheet("background:#FCFCFA; border:1.5px solid #94A3B8; border-radius:6px; padding:12px;")
        kiri = QVBoxLayout()
        kiri.setSpacing(4)
        kiri.addWidget(label("<b>Kunci / rubrik</b>", "kecil"))
        l_kunci = label(it.kunci_jawab or "(kunci kosong)")
        l_kunci.setTextFormat(Qt.PlainText)
        kiri.addWidget(l_kunci)
        if it.teks:
            kiri.addWidget(label(f"<span style='color:#4B5565'>Dibaca: {it.teks}</span>", "kecil"))
        kanan = QVBoxLayout()
        kanan.setSpacing(4)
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
        if it.usulan is None:
            ket_skor = "Skor (tanpa usulan AI, guru memilih)"
        else:
            tampil_usul = angka(it.usulan) if it.jenis == "uraian" else ("0" if it.usulan == 0 else angka(satuan))
            ket_skor = (f"Level uraian (usulan {sumber}: {tampil_usul}, skor = level × {angka(satuan)})"
                        if it.jenis == "uraian" else f"Skor (usulan {sumber}: {tampil_usul})")

        tb = QHBoxLayout()
        tb.setSpacing(10)
        sb = tombol("Sebelumnya", lambda: self._ke_kasus(self.i - 1))
        sb.setEnabled(self.i > 0)
        tb.addWidget(sb)
        tb.addWidget(tombol("Simpan & lanjut", lambda: self.simpan(u, it), "utama"))
        if it.jenis == "isian" and it.teks:
            tb.addWidget(tombol("Benar + jadikan kunci", lambda: self.jadikan_kunci(u, it), "garisBiru"))
        tb.addStretch(1)
        self.isi_lay.addWidget(kartu(judul, g, dua, label(f"<b>{ket_skor}</b>", "kecil"), bar,
                                     pemisah(), tb, jarak=14, margin=22))

    def _nilai_terpilih(self):
        b = self.pilihan.checkedButton()
        return None if b is None else b.property("nilai")

    def simpan(self, u, it):
        v = self._nilai_terpilih()
        if v is None:
            self.pesan.tampil("Pilih skor dulu.", "awas")
            return
        lama = u.keputusan().get(it.kunci)
        u.set_keputusan(it.kunci, float(v), it.alasan)
        u.catat("Periksa jawaban", f"{it.absen:02d}", f"{it.jenis.capitalize()} {it.nomor}", it.teks,
                "-" if it.usulan is None else it.usulan, f"Skor {v}")
        u.tambah_riwayat(
            "periksa",
            f"Absen {it.absen:02d} · {it.jenis.upper() if it.jenis == 'pg' else it.jenis.capitalize()} {it.nomor} = {angka(v)}",
            {"kind": "periksa", "kunci": it.kunci, "lama": lama},
        )
        self.pesan.tampil(f"Tersimpan: {it.jenis} {it.nomor} absen {it.absen:02d} = {angka(v)}.")
        self.ulang()

    def jadikan_kunci(self, u, it):
        k = u.kunci()
        lama = k.get("isian", {}).get(str(it.nomor), "")
        kep_lama = u.keputusan().get(it.kunci)
        alt = [a.strip() for a in lama.split("/") if a.strip()]
        if it.teks.strip() and it.teks.strip() not in alt:
            alt.append(it.teks.strip())
        k.setdefault("isian", {})[str(it.nomor)] = " / ".join(alt)
        u.simpan_kunci(k)
        u.set_keputusan(it.kunci, 1.0, "dijadikan kunci")
        u.catat("Periksa jawaban", f"{it.absen:02d}", f"Isian {it.nomor}", it.teks, it.usulan,
                "Benar + dijadikan kunci")
        u.tambah_riwayat(
            "periksa",
            f"Absen {it.absen:02d} · Isian {it.nomor} benar + \"{it.teks}\" dijadikan kunci",
            {"kind": "periksa", "kunci": it.kunci, "lama": kep_lama,
             "isian_no": str(it.nomor), "isian_lama": lama},
        )
        self.pesan.tampil(f"\"{it.teks}\" ditambahkan sebagai jawaban benar isian {it.nomor}. "
                          "Siswa lain dengan jawaban sama ikut benar.")
        self.ulang()


# ---------------------------------------------------------------------------
class HalKembar(_DasarValidasi):
    judul = "Pilih lembar kembar"
    sub = ("Satu No. Absen punya lebih dari satu lembar untuk halaman yang sama, dan kertasnya berbeda. "
           "Siswa ini belum dinilai sampai dipilih. Lembar yang tidak dipilih dipindah, tidak dihapus.")
    menu_id = "kembar"
    kata_nav = "Kasus"
    ket_nav = "kasus belum dipilih"
    teks_semua_nav = "Semua kasus sudah dipilih"
    lebar_maks = 16777215

    def __init__(self, ctx):
        self._sesi_kasus: list[tuple[int, int, list[int]]] = []
        self._keputusan: dict[int, dict] = {}
        self._form_lid: int | None = None
        super().__init__(ctx)

    def _reset_sesi(self):
        self._sesi_kasus = []
        self._keputusan = {}
        self._form_lid = None

    def _ke_kasus(self, i: int):
        self._form_lid = None
        super()._ke_kasus(i)

    def _opsi_absen(self, kecualikan: int) -> list[tuple[int, str]]:
        siswa = self.ctx.siswa()
        if siswa:
            return [(d["absen"], f"{d['absen']:02d} · {d['nama'] or '(nama belum diisi)'}")
                    for d in siswa if d["absen"] != kecualikan]
        return [(n, f"{n:02d}") for n in range(1, 50) if n != kecualikan]

    def _label_absen(self, absen: int) -> str:
        nm = self.ctx.nama_siswa().get(absen, "")
        return f"{absen:02d} · {nm}" if nm else f"{absen:02d}"

    def tampil(self, u):
        rk = hitung(u)
        if not self._sesi_kasus:
            self._sesi_kasus = list(rk.kembar)
        else:
            # Tambahkan kasus baru jika ada yang baru muncul
            ada = {(a, h) for a, h, _ in self._sesi_kasus}
            for item in rk.kembar:
                if (item[0], item[1]) not in ada:
                    self._sesi_kasus.append(item)
        daftar = self._sesi_kasus
        if not daftar:
            self.kepala.sub.setText(self.sub)
            self.isi_lay.addWidget(kartu(label("Tidak ada lembar kembar untuk mapel ini.")))
            return

        self.i = min(self.i, len(daftar) - 1)
        absen, hal, ids = daftar[self.i]
        dec = self._keputusan.get(self.i)
        selesai_set = set(self._keputusan.keys())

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

        self.kepala.sub.setText(
            f"{u.mapel} · Absen {absen:02d}{(' ' + nama) if nama else ''} · halaman {hal} punya "
            f"{len(ids)} lembar dengan kertas berbeda{mirip}. Siswa ini belum dinilai sampai dipilih."
        )
        self.isi_lay.addWidget(self.navigasi(len(daftar), selesai=selesai_set))

        baris_k = QHBoxLayout()
        baris_k.setSpacing(20)
        for l in lembar:
            lid = l["id"]
            if dec and dec["kind"] == "pick" and dec["dipilih"] != lid:
                continue  # Sesuai mockup: lembar yang tidak dipilih disembunyikan dari layar

            img = _gambar(u, l)
            v = QVBoxLayout()
            v.setSpacing(12)

            badge_teks, badge_warna, warna_tepi = "", "biru", "#E3E8EF"
            if dec and dec["kind"] == "pick" and dec["dipilih"] == lid:
                badge_teks, badge_warna, warna_tepi = f"Dipakai untuk Absen {absen:02d}", "biru", "#1D4ED8"
            elif dec and dec["kind"] == "fix" and dec["lid"] == lid:
                badge_teks = f"Dipindah ke Absen {self._label_absen(dec['absen_baru'])}"
                badge_warna, warna_tepi = "hijau", "#16A34A"
            elif dec and dec["kind"] == "fix":
                badge_teks, badge_warna, warna_tepi = f"Tetap Absen {absen:02d}", "biru", "#1D4ED8"

            if badge_teks:
                v.addWidget(baris(chip(badge_teks, badge_warna)))

            v.addWidget(baris(label(f"<b>{l['berkas_asli']}</b>", wrap=False),
                              label(f"dipindai {l['waktu'][11:16].replace(':', '.')}", "kecil", wrap=False),
                              regang=1))
            gl = _gambar_label(img, 300)
            gl.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
            gl.setToolTip("Klik untuk melihat seluruh lembar ukuran penuh")
            gl.mousePressEvent = lambda _e, ll=l: buka(u.folder / ll["berkas_lurus"]) if ll.get("berkas_lurus") else None
            v.addWidget(gl)

            if not dec:
                if self._form_lid == lid:
                    box = QFrame()
                    box.setObjectName("kotakForm")
                    bv = QVBoxLayout(box)
                    bv.setContentsMargins(12, 12, 12, 12)
                    bv.setSpacing(10)
                    bv.addWidget(label("Lembar ini sebenarnya milik", "labelKolom"))
                    cb = QComboBox()
                    cb.setMinimumHeight(42)
                    sudah_ada = {u.absen_lembar(x) for x in u.lembar("aktif") if x["hal"] == hal}
                    pilihan_absen = self._opsi_absen(absen)
                    idx_bawaan = 0
                    for idx_o, (no_a, lbl_a) in enumerate(pilihan_absen):
                        cb.addItem(lbl_a, no_a)
                        if idx_bawaan == 0 and no_a not in sudah_ada:
                            idx_bawaan = idx_o
                    cb.setCurrentIndex(idx_bawaan)
                    bv.addWidget(cb)
                    bv.addWidget(baris(
                        tombol("Pindahkan", lambda _=False, x=lid, c=cb: self._simpan_absen_salah(u, absen, x, c),
                               "utama"),
                        tombol("Batal", self._tutup_form_absen),
                    ))
                    v.addWidget(box)
                else:
                    v.addWidget(baris(
                        tombol("Ini yang benar",
                               lambda _=False, x=lid: self.pilih_ini(u, absen, hal, ids, x), "utama"),
                        tombol("Absen salah…", lambda _=False, x=lid: self._buka_form_absen(x)),
                    ))

            k_frame = kartu(v, margin=16)
            if warna_tepi != "#E3E8EF":
                k_frame.setStyleSheet(f"QFrame#kartu {{ background: white; border: 1.5px solid {warna_tepi}; "
                                      "border-radius: 14px; }")
            baris_k.addWidget(k_frame, 1)

        w = QWidget()
        w.setLayout(baris_k)
        self.isi_lay.addWidget(w)

        if dec:
            if dec["kind"] == "pick":
                teks_b = (f"Lembar yang tidak dipilih disembunyikan dari layar dan filenya dipindah ke "
                          f"4_cek_gagal_scan/kembar. Absen {absen:02d} dinilai ulang dengan lembar yang dipilih.")
            else:
                teks_b = (f"Lembar {dec['file']} dicatat sebagai Absen {self._label_absen(dec['absen_baru'])}. "
                          "Kedua siswa dinilai ulang.")
            sisa = [k for k in range(len(daftar)) if k not in selesai_set]
            next_idx = next((k for k in sisa if k > self.i), sisa[0] if sisa else None)
            tombol_b = []
            if next_idx is not None:
                tombol_b.append(tombol("Lanjut ke kasus berikutnya",
                                       lambda _=False, nk=next_idx: self._ke_kasus(nk), "utama"))
            else:
                tombol_b.append(tombol("Semua selesai · ke Rekap", lambda: self.ke.emit("rekap"), "utama"))
            tombol_b.append(tombol("Batalkan", lambda: self._batalkan(u), "garisBiruMuda"))
            self.isi_lay.addWidget(_banner_biru(teks_b, tombol_b))

    def _buka_form_absen(self, lid: int):
        self._form_lid = lid
        self._pilih(self.mapel, reset=False)

    def _tutup_form_absen(self):
        self._form_lid = None
        self._pilih(self.mapel, reset=False)

    def _riwayat_terlihat_sesi(self) -> set[int]:
        return {d["riwayat_id"] for d in self._keputusan.values() if d.get("riwayat_id")}

    def pilih_ini(self, u, absen, hal, ids, dipilih):
        dipindah = []
        for lid in ids:
            if lid != dipilih:
                u.pindahkan_lembar(lid, "kembar_dipindah", "kembar")
                dipindah.append(lid)
        l = u.satu_lembar(dipilih)
        u.catat("Pilih lembar kembar", f"{absen:02d}", f"Halaman {hal}", f"{len(ids)} lembar", "-",
                f"{l['berkas_asli']} dipakai, lainnya ke 4_cek_gagal_scan/kembar")
        rid = u.tambah_riwayat(
            "kembar",
            f"Absen {absen:02d} hal. {hal}: {l['berkas_asli']} dipakai",
            {"kind": "kembar_pick", "dipindah": dipindah},
        )
        rapikan_nama(u)
        self._form_lid = None
        self._keputusan[self.i] = {"kind": "pick", "dipilih": dipilih, "dipindah": dipindah, "riwayat_id": rid}
        self.ulang()

    def _simpan_absen_salah(self, u, absen_lama: int, lid: int, cb: QComboBox):
        n = cb.currentData()
        if n is None or n == absen_lama:
            return
        l = u.satu_lembar(lid)
        absen_guru_lama = l.get("absen_guru")
        u.ubah_lembar(lid, absen_guru=int(n))
        u.catat("Pilih lembar kembar", f"{absen_lama:02d}", "No. Absen", "-", "-",
                f"Lembar dicatat sebagai absen {int(n):02d}")
        rid = u.tambah_riwayat(
            "kembar",
            f"{l['berkas_asli']} dipindah dari Absen {absen_lama:02d} ke Absen {int(n):02d}",
            {"kind": "kembar_fix", "lid": lid, "absen_guru_lama": absen_guru_lama},
        )
        rapikan_nama(u)
        self._form_lid = None
        self._keputusan[self.i] = {
            "kind": "fix",
            "lid": lid,
            "file": l["berkas_asli"],
            "absen_baru": int(n),
            "absen_guru_lama": absen_guru_lama,
            "riwayat_id": rid,
        }
        self.ulang()

    def _batalkan(self, u):
        dec = self._keputusan.pop(self.i, None)
        if not dec:
            return
        if dec.get("riwayat_id"):
            u.batalkan_riwayat(dec["riwayat_id"])
        elif dec["kind"] == "pick":
            for lid in dec["dipindah"]:
                u.pulihkan_lembar(lid)
        elif dec["kind"] == "fix":
            u.ubah_lembar(dec["lid"], absen_guru=dec["absen_guru_lama"])
        rapikan_nama(u)
        self.ulang()


# ---------------------------------------------------------------------------
class HalValidasi(_DasarValidasi):
    judul = "Validasi lembar tanpa koreksi"
    sub = ("Jalur PG + koreksi manual. Tidak ditemukan coretan nomor atau tanda kotak 1/2 dari guru di lembar ini, "
           "jadi isian dan uraiannya belum dinilai.")
    menu_id = "validasi"
    kata_nav = "Lembar"
    ket_nav = "lembar belum divalidasi"
    teks_semua_nav = "Semua lembar sudah divalidasi"
    lebar_maks = 820

    def __init__(self, ctx):
        self._sesi_ids: list[int] = []
        self._keputusan: dict[int, dict] = {}
        super().__init__(ctx)

    def _reset_sesi(self):
        self._sesi_ids = []
        self._keputusan = {}

    def tampil(self, u):
        rk = hitung(u)
        if u.mode != "manual":
            self.isi_lay.addWidget(kartu(label("Menu ini hanya untuk mode PG + koreksi manual.")))
            return
        terkini = sorted(set(rk.tanpa_koreksi))
        if not self._sesi_ids:
            self._sesi_ids = list(terkini)
        else:
            for lid in terkini:
                if lid not in self._sesi_ids:
                    self._sesi_ids.append(lid)
        ids = self._sesi_ids
        if not ids:
            self.isi_lay.addWidget(kartu(label("Semua lembar sudah punya tanda koreksi atau sudah divalidasi.")))
            return

        self.i = min(self.i, len(ids) - 1)
        lid = ids[self.i]
        l = u.satu_lembar(lid)
        absen = u.absen_lembar(l)
        dec = self._keputusan.get(lid)
        selesai_set = {k for k, x in enumerate(ids) if x in self._keputusan}

        self.isi_lay.addWidget(self.navigasi(len(ids), selesai=selesai_set))

        if not dec:
            tb = baris(
                tombol("Benar semua", lambda: self.putus(u, l, "benar_semua"), "utama"),
                tombol("Salah jawaban (pindahkan)", lambda: self.putus(u, l, "salah_jawaban"), "garisOranye"),
                tombol("Ada koreksi, tidak terbaca", lambda: self.putus(u, l, "tidak_terbaca")),
            )
            tb.setToolTip("Benar semua: isian penuh, uraian level 2. Salah jawaban: lembar dipindah ke "
                          "4_cek_gagal_scan/salah_jawaban. Ada koreksi tidak terbaca: semua nomor masuk Periksa jawaban.")
            self.isi_lay.addWidget(tb)

        img = _gambar(u, l)
        pot = _potong_blok(img, u.layout(l["versi"])["halaman"][str(l["hal"])], ("isian", "uraian"))
        gl = _gambar_label(pot if pot is not None else img, 760)
        gl.setAlignment(Qt.AlignCenter)
        gl.setStyleSheet("background:#F8FAFC; border:1px solid #E3E8EF; border-radius:6px; padding:8px;")
        absen_teks = f"{absen:02d}" if absen is not None else "-"
        self.isi_lay.addWidget(kartu(
            baris(label(f"<b>{l['berkas_asli']}</b>", wrap=False),
                  label(f"{u.mapel} · Absen {absen_teks}", "kecil", wrap=False), regang=1),
            gl,
            margin=16,
        ))

        if dec:
            sisa = [k for k in range(len(ids)) if k not in selesai_set]
            next_idx = next((k for k in sisa if k > self.i), sisa[0] if sisa else None)
            tombol_b = []
            if dec["keputusan"] == "tidak_terbaca":
                tombol_b.append(tombol("Buka di Periksa jawaban", lambda: self.ke.emit("periksa"), "garisBiruMuda"))
            if next_idx is not None:
                tombol_b.append(tombol("Lanjut ke lembar berikutnya",
                                       lambda _=False, nk=next_idx: self._ke_kasus(nk), "utama"))
            else:
                tombol_b.append(tombol("Semua selesai · ke Rekap", lambda: self.ke.emit("rekap"), "utama"))
            tombol_b.append(tombol("Batalkan", lambda: self._batalkan(u, lid), "garisBiruMuda"))
            self.isi_lay.addWidget(_banner_biru(dec["teks"], tombol_b))

    def _riwayat_terlihat_sesi(self) -> set[int]:
        return {d["riwayat_id"] for d in self._keputusan.values() if d.get("riwayat_id")}

    def putus(self, u, l, keputusan):
        absen = u.absen_lembar(l)
        b = l["bacaan"]
        jml_butir = len(b.get("isian", {})) + len(b.get("uraian", {}))
        teks_cat = {"benar_semua": "Benar semua", "salah_jawaban": "Salah jawaban, lembar dipindah",
                    "tidak_terbaca": "Ada koreksi, tidak terbaca"}[keputusan]
        val_lama = u.validasi().get(l["id"])
        absen_teks = f"{absen:02d}" if absen is not None else "-"
        if keputusan == "salah_jawaban":
            u.pindahkan_lembar(l["id"], "salah_jawaban", "salah_jawaban")
            teks_banner = "Lembar dipindah ke 4_cek_gagal_scan/salah_jawaban/."
            payload = {"kind": "validasi_pindah", "lid": l["id"]}
        elif keputusan == "benar_semua":
            u.set_validasi(l["id"], keputusan)
            teks_banner = "Tersimpan: benar semua (isian penuh, uraian nilai 2)."
            payload = {"kind": "validasi_set", "lid": l["id"], "val_lama": val_lama}
        else:
            u.set_validasi(l["id"], keputusan)
            teks_banner = (f"Lembar tetap di tempatnya dan PG sudah dinilai. {jml_butir} nomor isian dan uraian "
                           "ditambahkan ke Periksa jawaban untuk dinilai manual.")
            payload = {"kind": "validasi_set", "lid": l["id"], "val_lama": val_lama}
        u.catat("Validasi tanpa koreksi", absen_teks, f"Halaman {l['hal']}", "-", "-", teks_cat)
        rid = u.tambah_riwayat("validasi", f"Absen {absen_teks} hal. {l['hal']} ({l['berkas_asli']}): {teks_cat}",
                               payload)
        self._keputusan[l["id"]] = {"keputusan": keputusan, "teks": teks_banner, "riwayat_id": rid}
        self.ulang()

    def _batalkan(self, u, lid: int):
        dec = self._keputusan.pop(lid, None)
        if not dec:
            return
        if dec.get("riwayat_id"):
            u.batalkan_riwayat(dec["riwayat_id"])
        elif dec["keputusan"] == "salah_jawaban":
            u.pulihkan_lembar(lid)
        else:
            u.set_validasi(lid, None)
        self.ulang()


# ---------------------------------------------------------------------------
class HalAbsen(_DasarValidasi):
    judul = "Perbaiki No. Absen"
    sub = "Lembar yang kotak No. Absen-nya kosong atau ragu. Gambar hanya ditampilkan untuk guru, tidak dibaca AI."
    menu_id = "absen"
    lebar_maks = 900

    def __init__(self, ctx):
        self._sesi_ids: list[int] = []
        self._selesai: dict[int, dict] = {}
        self._konfirm_lid: int | None = None
        self._galat_lid: dict[int, str] = {}
        self._ketik_lid: dict[int, str] = {}
        super().__init__(ctx)

    def _reset_sesi(self):
        self._sesi_ids = []
        self._selesai = {}
        self._konfirm_lid = None
        self._galat_lid = {}
        self._ketik_lid = {}

    def tampil(self, u):
        rk = hitung(u)
        terkini = [l["id"] for l in rk.absen_ragu]
        if not self._sesi_ids:
            self._sesi_ids = list(terkini)
        else:
            for lid in terkini:
                if lid not in self._sesi_ids:
                    self._sesi_ids.append(lid)

        if not self._sesi_ids:
            self.isi_lay.addWidget(kartu(label("Semua lembar punya No. Absen yang jelas.")))
            return

        for lid in self._sesi_ids:
            l = u.satu_lembar(lid)
            done = self._selesai.get(lid)
            if done:
                f = QFrame()
                f.setObjectName("bannerAbu" if done["kind"] == "hapus" else "bannerHijau")
                fh = QHBoxLayout(f)
                fh.setContentsMargins(16, 12, 16, 12)
                fh.setSpacing(10)
                lbl = label(done["teks"])
                lbl.setStyleSheet(f"color:{'#4B5565' if done['kind'] == 'hapus' else '#166534'};")
                fh.addWidget(lbl, 1)
                if done["kind"] == "simpan":
                    fh.addWidget(tombol("Ubah", lambda _=False, x=lid: self._ubah(u, x), "garisBiruMuda"))
                self.isi_lay.addWidget(f)
                continue

            img = _gambar(u, l)
            alasan = {"kosong": "kotak No. Absen kosong", "ragu": "silang No. Absen ragu atau ganda"}.get(
                l.get("absen_status"), "No. Absen tidak terbaca")
            pot = _potong_absen(img, u.layout(l["versi"])["halaman"][str(l["hal"])])
            gb = _gambar_label(pot, 180)
            gb.setStyleSheet("background:#F8FAFC; border:1px solid #E3E8EF; border-radius:6px; padding:6px;")
            gb.setToolTip("Klik untuk melihat seluruh lembar")
            gb.mousePressEvent = lambda _e, ll=l: buka(u.folder / ll["berkas_lurus"]) if ll.get("berkas_lurus") else None

            nilai_awal = self._ketik_lid.get(lid, str(l["absen"]) if l.get("absen") else "")
            e = QLineEdit(nilai_awal)
            e.setFixedWidth(68)
            e.setMinimumHeight(40)
            e.setMaxLength(2)
            e.setAlignment(Qt.AlignCenter)
            e.textChanged.connect(lambda t, x=lid: self._ketik_lid.__setitem__(x, t))

            info_v = QVBoxLayout()
            info_v.setSpacing(4)
            info_v.addWidget(label(f"<b>{l['berkas_asli']}</b>", wrap=False))
            info_v.addWidget(label(f"{u.mapel} · hal. {l['hal']} · {alasan}", "kecil"))

            h = QHBoxLayout()
            h.setSpacing(16)
            h.addWidget(gb)
            h.addLayout(info_v, 1)
            h.addWidget(label("No. Absen", "kecil", wrap=False))
            h.addWidget(e)

            konfirm = self._konfirm_lid == lid
            if not konfirm:
                h.addWidget(tombol("Simpan", lambda _=False, ll=l, ee=e: self.simpan(u, ll, ee), "utama"))
                h.addWidget(tombol("Hapus lembar", lambda _=False, x=lid: self._tanya_hapus(x), "garisMerah"))

            isi_kartu = [h]
            err = self._galat_lid.get(lid)
            if err:
                le = label(err)
                le.setStyleSheet("color:#B42318; font-size:13px;")
                isi_kartu.append(le)

            if konfirm:
                box = QFrame()
                box.setObjectName("bannerMerah")
                bh = QHBoxLayout(box)
                bh.setContentsMargins(14, 12, 14, 12)
                bh.setSpacing(12)
                t_konf = label(f"Hapus <b>{l['berkas_asli']}</b>? Lembar ini dihapus permanen dan tidak ikut "
                               "dinilai. Tindakan ini tidak bisa dibatalkan.")
                t_konf.setStyleSheet("color:#7A271A;")
                bh.addWidget(t_konf, 1)
                bh.addWidget(tombol("Batal", self._batal_hapus))
                bh.addWidget(tombol("Ya, hapus", lambda _=False, ll=l: self.hapus(u, ll), "merahUtama"))
                isi_kartu.append(box)

            k_frame = kartu(*isi_kartu, jarak=12, margin=16)
            if konfirm:
                k_frame.setStyleSheet("QFrame#kartu { background: white; border: 1px solid #FECDCA; "
                                      "border-radius: 14px; }")
            self.isi_lay.addWidget(k_frame)

        self.isi_lay.addWidget(label("\"Hapus lembar\" untuk scan yang bukan lembar siswa (kertas kosong, lembar contoh, "
                                     "scan rusak yang sudah dipindai ulang). Lembar dihapus permanen setelah "
                                     "konfirmasi. Klik gambar untuk melihat seluruh lembar.", "kecil"))

    def _tanya_hapus(self, lid: int):
        self._konfirm_lid = lid
        self._galat_lid.pop(lid, None)
        self._pilih(self.mapel, reset=False)

    def _batal_hapus(self):
        self._konfirm_lid = None
        self._pilih(self.mapel, reset=False)

    def _riwayat_terlihat_sesi(self) -> set[int]:
        return {d["riwayat_id"] for d in self._selesai.values() if d.get("riwayat_id")}

    def simpan(self, u, l, e):
        lid = l["id"]
        teks = e.text().strip()
        self._ketik_lid[lid] = teks
        try:
            n = int(teks)
            assert 1 <= n <= 49
        except (ValueError, AssertionError):
            self._galat_lid[lid] = "Isi No. Absen 1 sampai 49 dulu, atau pilih Hapus lembar bila ini bukan lembar siswa."
            self._pilih(self.mapel, reset=False)
            return
        self._galat_lid.pop(lid, None)
        self._konfirm_lid = None
        absen_guru_lama = l.get("absen_guru")
        u.ubah_lembar(lid, absen_guru=n)
        u.catat("Perbaiki No. Absen", f"{n:02d}", l["berkas_asli"], "-", l.get("absen") or "-", f"Absen {n:02d}")
        rid = u.tambah_riwayat(
            "absen",
            f"{l['berkas_asli']} disimpan sebagai No. Absen {n:02d}",
            {"kind": "absen_simpan", "lid": lid, "absen_guru_lama": absen_guru_lama},
        )
        rapikan_nama(u)
        self._selesai[lid] = {
            "kind": "simpan",
            "no": n,
            "riwayat_id": rid,
            "teks": f"{l['berkas_asli']} disimpan sebagai No. Absen {n:02d}. Mapel ini dinilai ulang otomatis.",
        }
        self.ulang()

    def _ubah(self, u, lid: int):
        done = self._selesai.pop(lid, None)
        if done and done.get("riwayat_id"):
            u.batalkan_riwayat(done["riwayat_id"])
        else:
            u.ubah_lembar(lid, absen_guru=None)
            u.catat("Perbaiki No. Absen", "-", f"Lembar #{lid}", "-", "-", "Ubah No. Absen")
        rapikan_nama(u)
        self.ulang()

    def hapus(self, u, l):
        lid = l["id"]
        self._konfirm_lid = None
        self._galat_lid.pop(lid, None)
        u.hapus_lembar_permanen(lid)
        u.catat("Perbaiki No. Absen", "-", l["berkas_asli"], "-", "-", "Dihapus (bukan lembar siswa)")
        self._selesai[lid] = {
            "kind": "hapus",
            "teks": f"{l['berkas_asli']} ({u.mapel} · hal. {l['hal']}) sudah dihapus dan tidak ikut dinilai.",
        }
        self.ulang()


__all__ = ["HalPeriksa", "HalKembar", "HalValidasi", "HalAbsen", "buka", "Qt"]
