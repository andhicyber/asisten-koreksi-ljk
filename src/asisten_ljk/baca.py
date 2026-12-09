"""Mesin baca lembar jawab: pelurusan, QR, dan pembacaan kotak silang.

Semua di sini kode biasa (OpenCV), tanpa AI.

Langkah per gambar:
1. Cari penanda ArUco. Nomor penanda menunjukkan halaman dan posisinya,
   jadi lembar terbalik atau bergeser tetap bisa diluruskan. Cukup 2 penanda.
2. Luruskan ke ukuran baku (SKALA piksel per pt).
3. Baca QR (kode ujian, versi, halaman).
4. Per blok (absen, kolom PG, isian, uraian), haluskan pelurusan dengan
   mencocokkan cetakan lembar kosong (templat) ke hasil scan.
5. Ukur tinta baru per kotak = scan dibanding templat, sehingga huruf atau
   angka cetakan di dalam kotak tidak ikut terhitung.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from pathlib import Path

import cv2
import numpy as np

from .lembar import posisi_penanda, urai_qr, W, H

SKALA = 3.0  # piksel per pt pada gambar yang sudah diluruskan (216 dpi)
EKSTENSI_GAMBAR = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
EKSTENSI = EKSTENSI_GAMBAR | {".pdf"}

# Ambang rasio tinta di dalam kotak (dikalibrasi dengan lembar sintetis).
T_SILANG = 0.085      # kotak dianggap disilang
T_RAGU = 0.035        # di antara T_RAGU dan T_SILANG: ragu
TINTA_PENSIL = 60     # selisih kegelapan terhadap templat untuk tanda siswa
TINTA_GURU = 22       # tinta guru sering pucat di scan
T_CORET = 0.018       # rasio tinta di daerah nomor: dicoret
T_CORET_RAGU = 0.007
T_TULISAN = 0.006     # kotak isian/uraian dianggap berisi tulisan


def ukuran_kanvas() -> tuple[int, int]:
    return int(round(W * SKALA)), int(round(H * SKALA))


# ---------------------------------------------------------------------------
# Memuat gambar
# ---------------------------------------------------------------------------
def muat_gambar(path: Path) -> list[np.ndarray]:
    """Kembalikan daftar gambar abu-abu (satu per halaman PDF)."""
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        import pypdfium2 as pdfium

        hasil = []
        pdf = pdfium.PdfDocument(str(path))
        try:
            for i in range(len(pdf)):
                hal = pdf[i]
                # Render sekitar 250 dpi: cukup untuk penanda dan QR.
                gambar = hal.render(scale=250 / 72, grayscale=True).to_numpy()
                if gambar.ndim == 3:
                    gambar = cv2.cvtColor(gambar, cv2.COLOR_BGR2GRAY)
                hasil.append(np.ascontiguousarray(gambar))
        finally:
            pdf.close()
        return hasil
    data = np.fromfile(str(path), dtype=np.uint8)  # aman untuk nama berhuruf non-ASCII di Windows
    gambar = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
    if gambar is None:
        raise ValueError(f"Gambar tidak bisa dibuka: {path.name}")
    return [gambar]


def simpan_jpg(path: Path, gambar: np.ndarray, kualitas: int = 88) -> None:
    ok, buf = cv2.imencode(".jpg", gambar, [cv2.IMWRITE_JPEG_QUALITY, kualitas])
    if not ok:
        raise ValueError("Gagal menyimpan gambar")
    Path(path).write_bytes(buf.tobytes())


def baca_jpg(path: Path) -> np.ndarray:
    data = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)


# ---------------------------------------------------------------------------
# Templat (lembar kosong yang dirender dari PDF sendiri)
# ---------------------------------------------------------------------------
def render_templat(pdf_bytes: bytes) -> list[np.ndarray]:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(pdf_bytes)
    hasil = []
    try:
        lebar, tinggi = ukuran_kanvas()
        for i in range(len(pdf)):
            g = pdf[i].render(scale=SKALA, grayscale=True).to_numpy()
            if g.ndim == 3:
                g = cv2.cvtColor(g, cv2.COLOR_BGR2GRAY)
            if g.shape[1] != lebar or g.shape[0] != tinggi:
                g = cv2.resize(g, (lebar, tinggi), interpolation=cv2.INTER_AREA)
            hasil.append(np.ascontiguousarray(g))
    finally:
        pdf.close()
    return hasil


# ---------------------------------------------------------------------------
# Penanda dan pelurusan
# ---------------------------------------------------------------------------
_KAMUS = None
_DETEKTOR = None


def _detektor():
    global _KAMUS, _DETEKTOR
    if _DETEKTOR is None:
        _KAMUS = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        p = cv2.aruco.DetectorParameters()
        p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
        p.adaptiveThreshWinSizeMin = 5
        p.adaptiveThreshWinSizeMax = 45
        p.adaptiveThreshWinSizeStep = 8
        _DETEKTOR = cv2.aruco.ArucoDetector(_KAMUS, p)
    return _DETEKTOR


@dataclass
class Kenal:
    berhasil: bool
    hal: int | None = None
    lurus: np.ndarray | None = None
    qr: tuple | None = None          # (ujian_id, versi, hal) atau None
    jumlah_penanda: int = 0
    galat_pt: float = 0.0
    pesan: str = ""
    format_lama: bool = False        # True bila memakai format LJK 4-sudut lama
    qr_mentah: str = ""              # isi QR asli untuk format lama (mis. 'ASAS-SUNDA-K3|KOSONG|1')


def cari_penanda(gray: np.ndarray) -> dict[int, np.ndarray]:
    """id -> 4 sudut (piksel gambar asli). Dicoba di beberapa ukuran."""
    hasil: dict[int, np.ndarray] = {}
    tinggi = gray.shape[0]
    for target in (2600, 1800, tinggi):
        f = min(1.0, target / float(tinggi))
        kecil = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else gray
        for varian in (kecil, cv2.normalize(kecil, None, 0, 255, cv2.NORM_MINMAX)):
            sudut, ids, _ = _detektor().detectMarkers(varian)
            if ids is None:
                continue
            for s, i in zip(sudut, ids.flatten()):
                i = int(i)
                if i < 18 and i not in hasil:
                    hasil[i] = s.reshape(4, 2) / f
        if len(hasil) >= 4:
            break
    return hasil


def _titik_penanda_pt(mid: int) -> np.ndarray:
    hal = mid // 6 + 1
    x, y = posisi_penanda(hal)[mid]
    from .lembar import PENANDA as s
    return np.array([[x, y], [x + s, y], [x + s, y + s], [x, y + s]], dtype=np.float32)


def luruskan(gray: np.ndarray) -> Kenal:
    penanda = cari_penanda(gray)
    if not penanda:
        return Kenal(False, pesan="Penanda sudut tidak ditemukan")
    per_hal: dict[int, list[int]] = {}
    for mid in penanda:
        per_hal.setdefault(mid // 6 + 1, []).append(mid)
    hal, ids = max(per_hal.items(), key=lambda kv: len(kv[1]))
    if len(ids) < 2:
        return Kenal(False, jumlah_penanda=len(ids), pesan="Hanya 1 penanda terbaca; pindai ulang")
    def _fit(id_list: list[int]):
        src = np.concatenate([penanda[i] for i in id_list]).astype(np.float32)
        dst = np.concatenate([_titik_penanda_pt(i) for i in id_list]) * SKALA
        if len(id_list) >= 3:
            M_fit, _ = cv2.findHomography(src, dst, cv2.RANSAC, 6.0)
        else:
            # Dua penanda: cukup untuk transformasi afine (geser, putar, skala, miring).
            A, _ = cv2.estimateAffine2D(src, dst, method=cv2.LMEDS)
            M_fit = None if A is None else np.vstack([A, [0, 0, 1]])
        if M_fit is None:
            return None, 999.0, {}
        proj = cv2.perspectiveTransform(src.reshape(-1, 1, 2), M_fit).reshape(-1, 2)
        errs = np.sqrt(((proj - dst) ** 2).sum(axis=1)) / SKALA
        per_m = {mid: float(errs[idx * 4:(idx + 1) * 4].max()) for idx, mid in enumerate(id_list)}
        return M_fit, max(per_m.values()), per_m

    aktif = list(ids)
    M, galat, per_m = _fit(aktif)
    # Bila 1-2 penanda sedikit terlipat/tertarik di tepi kertas, buang penanda terburuk
    # selama masih tersisa minimal 3 penanda yang cocok kuat.
    while M is not None and galat > 4.0 and len(aktif) >= 4:
        terburuk = max(per_m, key=per_m.get)
        aktif = [i for i in aktif if i != terburuk]
        M, galat, per_m = _fit(aktif)
    if M is None:
        return Kenal(False, jumlah_penanda=len(ids), pesan="Pelurusan gagal")
    if galat > 4.0:
        return Kenal(False, jumlah_penanda=len(ids), galat_pt=galat, pesan="Pelurusan tidak wajar")
    lebar, tinggi = ukuran_kanvas()
    lurus = cv2.warpPerspective(gray, M, (lebar, tinggi), flags=cv2.INTER_LINEAR,
                                borderMode=cv2.BORDER_CONSTANT, borderValue=255)
    return Kenal(True, hal=hal, lurus=lurus, jumlah_penanda=len(aktif), galat_pt=galat)


# ---------------------------------------------------------------------------
# QR
# ---------------------------------------------------------------------------
def _decode_qr(img: np.ndarray) -> str:
    det = cv2.QRCodeDetector()
    try:
        teks, _, _ = det.detectAndDecode(img)
        if teks:
            return teks
    except cv2.error:
        pass
    try:
        det2 = cv2.QRCodeDetectorAruco()
        teks, _, _ = det2.detectAndDecode(img)
        if teks:
            return teks
    except (cv2.error, AttributeError):
        pass
    return ""


def baca_qr(lurus: np.ndarray, kotak_qr_pt) -> tuple | None:
    x, y, s = kotak_qr_pt
    m = 14
    x0, y0 = int((x - m) * SKALA), int(max(0, y - m) * SKALA)
    x1, y1 = int((x + s + m) * SKALA), int((y + s + m) * SKALA)
    crop = lurus[y0:y1, x0:x1]
    if crop.size == 0:
        return None
    varian = [crop]
    _, otsu = cv2.threshold(cv2.GaussianBlur(crop, (3, 3), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    varian.append(otsu)
    varian.append(cv2.resize(otsu, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST))
    varian.append(cv2.resize(crop, None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA))
    for v in varian:
        hasil = urai_qr(_decode_qr(v))
        if hasil:
            return hasil
    return None


def baca_qr_gambar_asli(gray: np.ndarray) -> tuple | None:
    f = min(1.0, 2000 / gray.shape[0])
    kecil = cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else gray
    return urai_qr(_decode_qr(kecil))


def kenali(gray: np.ndarray) -> Kenal:
    """Luruskan dan baca QR satu gambar (ArUco 6-penanda v1.0, cadangan 4-sudut format lama)."""
    from .lembar import kotak_qr, kotak_qr2

    k = luruskan(gray)
    if k.berhasil:
        k.qr = baca_qr(k.lurus, kotak_qr()) or baca_qr(k.lurus, kotak_qr2()) or baca_qr_gambar_asli(gray)
        return k
    # Jalur cadangan: format LJK lama dengan 4 penanda kotak hitam sudut + 1 QR kanan atas.
    k_lama = luruskan_empat_sudut(gray)
    if k_lama.berhasil:
        return k_lama
    k.qr = baca_qr_gambar_asli(gray)
    return k


def kemiripan_templat(lurus: np.ndarray, templat: np.ndarray) -> float:
    """Korelasi kasar gambar lurus dengan templat (untuk cadangan bila QR gagal)."""
    a = cv2.resize(lurus, (200, 283), interpolation=cv2.INTER_AREA).astype(np.float32)
    b = cv2.resize(templat, (200, 283), interpolation=cv2.INTER_AREA).astype(np.float32)
    a -= a.mean()
    b -= b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d else 0.0


def kemiripan_struktur(lurus: np.ndarray, templat: np.ndarray) -> tuple[float, float]:
    """Ukur kecocokan struktur cetakan (pearson, recall_cetakan) tahan tulisan tangan & beda kop/QR.

    Mengabaikan kop/QR bagian atas (y < 14%) dan tepi penanda agar lembar yang dibuat di komputer
    lain (beda ID QR / teks kop) atau halaman 2 yang penuh tulisan tangan tetap cocok akurat.
    """
    pearson = kemiripan_templat(lurus, templat)
    h, w = templat.shape[:2]
    y0, y1 = int(h * 0.14), int(h * 0.94)
    x0, x1 = int(w * 0.05), int(w * 0.95)
    t_roi = templat[y0:y1, x0:x1]
    l_roi = lurus[y0:y1, x0:x1]
    cetakan = (t_roi < 180).astype(np.uint8)
    n_cet = int(cetakan.sum())
    if not n_cet:
        return pearson, 0.0
    kertas = max(120.0, float(np.percentile(l_roi, 92)))
    norm = np.clip(l_roi.astype(np.float32) * (255.0 / kertas), 0, 255).astype(np.uint8)
    gelap = (norm < 210).astype(np.uint8)
    gelap_lebar = cv2.dilate(gelap, np.ones((9, 9), np.uint8))
    recall = float((cetakan & gelap_lebar).sum()) / n_cet
    return pearson, recall


# ---------------------------------------------------------------------------
# Pembacaan kotak
# ---------------------------------------------------------------------------
@dataclass
class Halaman:
    """Gambar halaman yang sudah lurus + templatnya, siap diukur."""
    lurus: np.ndarray
    templat: np.ndarray
    layout: dict
    geser: dict = field(default_factory=dict)  # nama blok -> (dx, dy) piksel

    def __post_init__(self):
        g = self.lurus.astype(np.float32)
        kertas = float(np.percentile(g, 92))
        kertas = max(kertas, 120.0)
        self.norm = np.clip(g * (255.0 / kertas), 0, 255).astype(np.uint8)
        # Masker cetakan biner: semua piksel cetakan (termasuk huruf/angka abu-abu muda
        # A/B/C/D, 0..9, 1/2 dan garis tulis tipis) dijadikan 0 agar tidak terbaca sebagai
        # tinta siswa/guru meskipun hasil scan hitam-putih (B&W) menghitamkannya.
        cetakan = (self.templat < 245).astype(np.uint8) * 255
        self.templat_lebar = np.where(
            cv2.dilate(cetakan, np.ones((3, 3), np.uint8)) > 0, 0, 255
        ).astype(np.uint8)
        self.templat_tebal = np.where(
            cv2.dilate(cetakan, np.ones((5, 5), np.uint8)) > 0, 0, 255
        ).astype(np.uint8)
        self._hitung_geser()

    # -- pelurusan halus per blok --
    def _hitung_geser(self):
        for blok in self.layout.get("blok", []):
            x, y, w, h = [v * SKALA for v in blok["kotak"]]
            x0, y0 = int(max(0, x)), int(max(0, y))
            x1, y1 = int(min(self.norm.shape[1], x + w)), int(min(self.norm.shape[0], y + h))
            if x1 - x0 < 20 or y1 - y0 < 20:
                continue
            a = 255.0 - cv2.GaussianBlur(self.templat[y0:y1, x0:x1], (5, 5), 0).astype(np.float32)
            b = 255.0 - cv2.GaussianBlur(self.norm[y0:y1, x0:x1], (5, 5), 0).astype(np.float32)
            jendela = cv2.createHanningWindow((x1 - x0, y1 - y0), cv2.CV_32F)
            (dx, dy), respon = cv2.phaseCorrelate(a, b, jendela)
            batas = 6 * SKALA
            if respon > 0.05 and abs(dx) <= batas and abs(dy) <= batas:
                self.geser[blok["nama"]] = (float(dx), float(dy))
            else:
                self.geser[blok["nama"]] = (0.0, 0.0)

    def _geser_untuk(self, rect_pt) -> tuple[float, float]:
        cx = (rect_pt[0] + (rect_pt[2] if len(rect_pt) > 2 else 0) / 2)
        cy = (rect_pt[1] + (rect_pt[3] if len(rect_pt) > 3 else rect_pt[2]) / 2)
        for blok in self.layout.get("blok", []):
            x, y, w, h = blok["kotak"]
            if x <= cx <= x + w and y <= cy <= y + h:
                return self.geser.get(blok["nama"], (0.0, 0.0))
        return (0.0, 0.0)

    def geser_lokal(self, rect_pt, pad_pt: float = 6.0, maks_px: int = 8) -> tuple[float, float]:
        """Haluskan geser di sekitar satu baris isian/uraian (tahan regangan vertikal scanner)."""
        base_dx, base_dy = self._geser_untuk(rect_pt)
        x, y, w, h = rect_pt if len(rect_pt) == 4 else (rect_pt[0], rect_pt[1], rect_pt[2], rect_pt[2])
        x0 = max(0, int((x - pad_pt) * SKALA))
        y0 = max(0, int((y - pad_pt) * SKALA))
        x1 = min(self.templat.shape[1], int((x + w + pad_pt) * SKALA))
        y1 = min(self.templat.shape[0], int((y + h + pad_pt) * SKALA))
        t = 255.0 - cv2.GaussianBlur(self.templat[y0:y1, x0:x1], (3, 3), 0).astype(np.float32)
        sx0 = max(0, int(round(x0 + base_dx)) - maks_px)
        sy0 = max(0, int(round(y0 + base_dy)) - maks_px)
        sx1 = min(self.norm.shape[1], int(round(x1 + base_dx)) + maks_px)
        sy1 = min(self.norm.shape[0], int(round(y1 + base_dy)) + maks_px)
        s = 255.0 - cv2.GaussianBlur(self.norm[sy0:sy1, sx0:sx1], (3, 3), 0).astype(np.float32)
        if s.shape[0] < t.shape[0] or s.shape[1] < t.shape[1] or t.size == 0:
            return base_dx, base_dy
        res = cv2.matchTemplate(s, t, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val < 0.25:
            return base_dx, base_dy
        return float(sx0 + max_loc[0] - x0), float(sy0 + max_loc[1] - y0)

    def _potong(self, rect_pt, inset_pt=0.0, geser: tuple[float, float] | None = None, tebal: bool = False):
        x, y, w, h = rect_pt if len(rect_pt) == 4 else (rect_pt[0], rect_pt[1], rect_pt[2], rect_pt[2])
        dx, dy = self._geser_untuk((x, y, w, h)) if geser is None else geser
        x0 = int(round((x + inset_pt) * SKALA))
        y0 = int(round((y + inset_pt) * SKALA))
        x1 = int(round((x + w - inset_pt) * SKALA))
        y1 = int(round((y + h - inset_pt) * SKALA))
        sx, sy = int(round(dx)), int(round(dy))
        scan = self.norm[max(0, y0 + sy):max(0, y1 + sy), max(0, x0 + sx):max(0, x1 + sx)]
        sumber_tmpl = self.templat_tebal if tebal else self.templat_lebar
        tmpl = sumber_tmpl[y0:y1, x0:x1]
        if scan.shape != tmpl.shape:
            hh, ww = min(scan.shape[0], tmpl.shape[0]), min(scan.shape[1], tmpl.shape[1])
            scan, tmpl = scan[:hh, :ww], tmpl[:hh, :ww]
        return scan, tmpl

    def rasio_tinta(self, rect_pt, inset_pt=2.2, ambang=TINTA_PENSIL,
                    geser: tuple[float, float] | None = None, tebal: bool = False) -> float:
        scan, tmpl = self._potong(rect_pt, inset_pt, geser=geser, tebal=tebal)
        if scan.size == 0:
            return 0.0
        tinta = (tmpl.astype(np.int16) - scan.astype(np.int16)) >= ambang
        return float(tinta.mean())

    def potongan(self, rect_pt, tepi_pt=3.0) -> np.ndarray:
        """Potongan gambar (bukan dinormalisasi) untuk ditampilkan ke guru/AI."""
        x, y, w, h = rect_pt
        dx, dy = self._geser_untuk(rect_pt)
        x0 = max(0, int((x - tepi_pt) * SKALA + dx))
        y0 = max(0, int((y - tepi_pt) * SKALA + dy))
        x1 = int((x + w + tepi_pt) * SKALA + dx)
        y1 = int((y + h + tepi_pt) * SKALA + dy)
        return self.lurus[y0:y1, x0:x1].copy()


def pilih_kotak(rasio: dict[str, float]) -> tuple[str, str]:
    """Dari rasio tinta per kotak -> (jawaban, status).

    status: ok, kosong, ganda, ragu. Untuk ganda/ragu, jawaban berisi
    kotak paling tebal sebagai usulan.
    """
    disilang = [k for k, r in rasio.items() if r >= T_SILANG]
    ragu = [k for k, r in rasio.items() if T_RAGU <= r < T_SILANG]
    if len(disilang) == 1 and not ragu:
        return disilang[0], "ok"
    if not disilang and not ragu:
        return "", "kosong"
    terbesar = max(rasio, key=rasio.get)
    if len(disilang) > 1:
        return terbesar, "ganda"
    return terbesar, "ragu"


def baca_isi_halaman(hal: Halaman, opsi: str = "ABCD") -> dict:
    """Ukur semua kotak pada satu halaman. Hasil bisa disimpan sebagai JSON."""
    L = hal.layout
    hasil: dict = {"geser_pt": {k: [round(v[0] / SKALA, 2), round(v[1] / SKALA, 2)] for k, v in hal.geser.items()}}

    absen = {}
    for bag in ("puluhan", "satuan"):
        rasio = {d: hal.rasio_tinta(r) for d, r in L["absen"][bag].items()}
        jwb, status = pilih_kotak(rasio)
        absen[bag] = {"nilai": jwb, "status": status, "rasio": _bulat(rasio)}
    hasil["absen"] = absen
    p, s = absen["puluhan"], absen["satuan"]
    if p["status"] == "ok" and s["status"] == "ok":
        nilai = int(p["nilai"]) * 10 + int(s["nilai"])
        hasil["no_absen"] = nilai if nilai > 0 else None
        hasil["absen_status"] = "ok" if nilai > 0 else "ragu"
    elif p["status"] == "kosong" and s["status"] == "ok" and s["nilai"] != "0":
        # Siswa hanya menyilang satuan (absen 1-9) tanpa puluhan 0: usulkan, tandai ragu.
        hasil["no_absen"] = int(s["nilai"])
        hasil["absen_status"] = "ragu"
    elif p["status"] == "kosong" and s["status"] == "kosong":
        hasil["no_absen"] = None
        hasil["absen_status"] = "kosong"
    else:
        try:
            hasil["no_absen"] = int(p["nilai"] or 0) * 10 + int(s["nilai"] or 0) or None
        except ValueError:
            hasil["no_absen"] = None
        hasil["absen_status"] = "ragu"

    pg = {}
    for no, kotak in L.get("pg", {}).items():
        rasio = {h: hal.rasio_tinta(r) for h, r in kotak.items()}
        jwb, status = pilih_kotak(rasio)
        pg[no] = {"jawab": jwb, "status": status, "rasio": _bulat(rasio)}
    hasil["pg"] = pg

    isian = {}
    for no, el in L.get("isian", {}).items():
        g_is = hal.geser_lokal(el["nomor"], pad_pt=6.0)
        isian[no] = {
            "tulisan": round(hal.rasio_tinta(el["kotak"], inset_pt=3.0, ambang=TINTA_PENSIL,
                                             geser=g_is, tebal=True), 4),
            "coret": round(_rasio_coret(hal, el["nomor"], geser=g_is), 4),
        }
    hasil["isian"] = isian

    uraian = {}
    for no, el in L.get("uraian", {}).items():
        nx, ny, nw, nh = el["nomor"]
        g_ur = hal.geser_lokal([nx - 4, ny - 4, nw + 12, nh + 36], pad_pt=4.0)
        rasio = {k: hal.rasio_tinta(r, ambang=TINTA_GURU, geser=g_ur) for k, r in el["skor"].items()}
        uraian[no] = {
            "tulisan": round(hal.rasio_tinta(el["kotak"], inset_pt=3.0, ambang=TINTA_PENSIL,
                                             geser=g_ur, tebal=True), 4),
            "coret": round(_rasio_coret(hal, el["nomor"], geser=g_ur), 4),
            "skor_kotak": _bulat(rasio),
        }
    hasil["uraian"] = uraian
    return hasil


def _rasio_coret(hal: Halaman, rect_nomor, geser: tuple[float, float] | None = None) -> float:
    scan, tmpl = hal._potong(rect_nomor, inset_pt=1.0, geser=geser, tebal=True)
    if scan.size == 0:
        return 0.0
    tinta = ((tmpl.astype(np.int16) - scan.astype(np.int16)) >= TINTA_GURU).astype(np.uint8) * 255
    # Hilangkan garis debu scanner tipis 1 piksel sambil mempertahankan coretan guru.
    tinta = cv2.morphologyEx(tinta, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    return float((tinta > 0).mean())


def _bulat(d: dict) -> dict:
    return {k: round(float(v), 4) for k, v in d.items()}


# -- penafsiran tanda guru (dipakai modul nilai) --
def status_coret(r: float) -> str:
    if r >= T_CORET:
        return "dicoret"
    if r >= T_CORET_RAGU:
        return "ragu"
    return "tidak"


def ada_tulisan(r: float) -> bool:
    return r >= T_TULISAN


# ---------------------------------------------------------------------------
# Dukungan kompatibilitas format LJK 4-sudut (versi lama / prototipe)
# ---------------------------------------------------------------------------
_DST_LAMA_PT = {
    "TL": np.array([20.0, 17.0], dtype=np.float32),
    "TR": np.array([W - 20.0, 17.0], dtype=np.float32),
    "BR": np.array([W - 20.0, H - 17.0], dtype=np.float32),
    "BL": np.array([20.0, H - 17.0], dtype=np.float32),
    "QR": np.array([522.0, 62.7], dtype=np.float32),
}
T_BULAT_LAMA = 0.28
T_BULAT_LAMA_RAGU = 0.16
T_BULAT_LAMA_TITIK = 0.11


def urai_qr_lama(teks: str) -> tuple[str, int] | None:
    """Urai QR format lama (mis. 'ASAS-SUNDA-K3|KOSONG|1') -> (kode, hal)."""
    bagian = [b.strip() for b in (teks or "").strip().split("|")]
    if len(bagian) < 2 or bagian[0] == "ALJK":
        return None
    try:
        hal = int(bagian[-1])
    except ValueError:
        return None
    if hal not in (1, 2):
        return None
    return bagian[0], hal


def _cari_empat_sudut(gray: np.ndarray, qr_pusat: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Cari 4 kotak hitam pekat di sudut kertas (mengabaikan pola kotak QR; tahan tepi atas/bawah terpotong)."""
    h, w = gray.shape
    pad = 12
    g = cv2.copyMakeBorder(gray, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255)
    kertas = max(140.0, float(np.percentile(gray, 90)))
    ambang = int(min(185, kertas * 0.68))
    _, bw = cv2.threshold(g, ambang, 255, cv2.THRESH_BINARY_INV)
    contours, _ = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    terbaik: dict[str, tuple[float, np.ndarray]] = {}
    for c in contours:
        x, y, cw, ch = cv2.boundingRect(c)
        area = cv2.contourArea(c)
        di_tepi_atas = y <= pad + 4
        di_tepi_bawah = (y + ch) >= (pad + h - 18)
        di_tepi_vert = di_tepi_atas or di_tepi_bawah
        min_ch = h * (0.005 if di_tepi_vert else 0.008)
        if cw < w * 0.012 or cw > w * 0.045 or ch < min_ch or ch > h * 0.035:
            continue
        rasio_sisi = cw / float(ch)
        isi = area / float(cw * ch)
        # Kotak sudut atas/bawah yang sedikit terpotong tepi pemindai lebih pipih dan isinya lebih rendah.
        min_isi = 0.50 if di_tepi_vert else 0.72
        maks_rasio = 2.60 if di_tepi_vert else 1.65
        if not (0.60 <= rasio_sisi <= maks_rasio) or isi < min_isi:
            continue
        # Harus gelap di bagian tengah (tahan cetakan/fotokopi pucat, beda dari pola QR).
        ix0, iy0 = x + cw // 4, y + ch // 4
        ix1, iy1 = x + (3 * cw) // 4, y + (3 * ch) // 4
        if g[iy0:iy1, ix0:ix1].mean() > kertas * 0.65:
            continue
        cx = (x - pad) + cw / 2.0
        # Bila terpotong di tepi atas/bawah, rekonstruksi pusat Y dari sisi yang masih utuh memakai lebar kotak (cw).
        if di_tepi_atas and ch < cw * 0.85:
            cy = (y - pad) + ch - cw / 2.0
        elif di_tepi_bawah and ch < cw * 0.85:
            cy = (y - pad) + cw / 2.0
        else:
            cy = (y - pad) + ch / 2.0
        # Abaikan kotak penanda sudut di dalam QR kanan atas.
        if qr_pusat is not None and math.hypot(cx - float(qr_pusat[0]), cy - float(qr_pusat[1])) < w * 0.08:
            continue
        tag = None
        if cx < w * 0.09 and cy < h * 0.08:
            tag = "TL"
        elif cx > w * 0.91 and cy < h * 0.08:
            tag = "TR"
        elif cx < w * 0.09 and cy > h * 0.90:
            tag = "BL"
        elif cx > w * 0.91 and cy > h * 0.90:
            tag = "BR"
        if tag is not None:
            sudut_xy = {"TL": (0.0, 0.0), "TR": (float(w), 0.0), "BL": (0.0, float(h)), "BR": (float(w), float(h))}[tag]
            jarak = math.hypot(cx - sudut_xy[0], cy - sudut_xy[1])
            skor = isi * 1000.0 - jarak
            if tag not in terbaik or skor > terbaik[tag][0]:
                terbaik[tag] = (skor, np.array([cx, cy], dtype=np.float32))
    return {k: v[1] for k, v in terbaik.items()}


def _deteksi_qr_kanan_atas(gray: np.ndarray) -> tuple[str, np.ndarray | None]:
    """Baca teks & pusat QR di sudut kanan atas pada gambar asli."""
    h, w = gray.shape
    x_off = int(w * 0.70)
    crop = gray[:int(h * 0.22), x_off:]
    if crop.size == 0:
        return "", None
    _, otsu = cv2.threshold(cv2.GaussianBlur(crop, (3, 3), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    close3 = cv2.morphologyEx(crop, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    varian = [
        (crop, 1.0),
        (otsu, 1.0),
        (cv2.resize(crop, None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA), 0.6),
        (close3, 1.0),
        (cv2.resize(cv2.GaussianBlur(crop, (3, 3), 0), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA), 0.5),
    ]
    det1 = cv2.QRCodeDetector()
    det2 = getattr(cv2, "QRCodeDetectorAruco", None)
    det2_inst = det2() if det2 else None
    for img_v, f in varian:
        for det in (det1, det2_inst):
            if det is None:
                continue
            try:
                teks, pts, _ = det.detectAndDecode(img_v)
            except cv2.error:
                continue
            if teks:
                pusat = None
                if pts is not None and pts.size >= 8:
                    pusat = (pts.reshape(-1, 2).mean(axis=0) / f) + np.array([x_off, 0.0], dtype=np.float32)
                return teks, pusat
    return "", None


def luruskan_empat_sudut(gray: np.ndarray) -> Kenal:
    """Luruskan lembar LJK format lama (4 kotak sudut hitam + 1 QR kanan atas, tahan 1-2 sudut atas terpotong)."""
    qr_teks, qr_pusat = _deteksi_qr_kanan_atas(gray)
    parsed = urai_qr_lama(qr_teks)
    if parsed is None:
        return Kenal(False, pesan="Bukan format LJK 4-sudut")
    _, hal = parsed
    sudut = _cari_empat_sudut(gray, qr_pusat)
    if len(sudut) < 2:
        return Kenal(False, pesan="Penanda 4 sudut tidak ditemukan")

    if qr_pusat is not None:
        sudut["QR"] = qr_pusat.astype(np.float32)

    kunci_sudut = [k for k in ("TL", "TR", "BR", "BL") if k in sudut]
    lebar, tinggi = ukuran_kanvas()
    if len(kunci_sudut) == 4:
        src = np.array([sudut[k] for k in kunci_sudut], dtype=np.float32)
        dst = np.array([_DST_LAMA_PT[k] * SKALA for k in kunci_sudut], dtype=np.float32)
        M = cv2.getPerspectiveTransform(src, dst)
        lurus = cv2.warpPerspective(gray, M, (lebar, tinggi), flags=cv2.INTER_LINEAR, borderValue=255)
        return Kenal(True, hal=hal, lurus=lurus, jumlah_penanda=4, galat_pt=0.0,
                     format_lama=True, qr_mentah=qr_teks)

    # Jika ada 3 sudut kertas asli (rentang vertikal & horizontal lebar), pakai affine selama skalanya seragam.
    if len(kunci_sudut) == 3:
        src = np.array([sudut[k] for k in kunci_sudut], dtype=np.float32)
        dst = np.array([_DST_LAMA_PT[k] * SKALA for k in kunci_sudut], dtype=np.float32)
        A = cv2.getAffineTransform(src, dst)
        sx = math.hypot(A[0, 0], A[1, 0])
        sy = math.hypot(A[0, 1], A[1, 1])
        cos_a = abs(A[0, 0] * A[0, 1] + A[1, 0] * A[1, 1]) / max(1e-6, sx * sy)
        if 0.96 <= (sy / max(1e-6, sx)) <= 1.04 and cos_a < 0.04:
            lurus = cv2.warpAffine(gray, A, (lebar, tinggi), flags=cv2.INTER_LINEAR, borderValue=255)
            return Kenal(True, hal=hal, lurus=lurus, jumlah_penanda=3, galat_pt=0.0,
                         format_lama=True, qr_mentah=qr_teks)

    # Jika hanya 2 sudut kertas yang tersisa (mis. TL+TR karena tepi bawah terpotong) atau affine tidak wajar,
    # gunakan transformasi kesebangunan (rotasi + skala seragam + geser) dari sudut-sudut kertas asli
    # agar tidak terjadi amplifikasi galat vertikal dari titik QR yang terlalu dekat dengan tepi atas.
    if len(kunci_sudut) >= 2:
        src2 = np.array([sudut[k] for k in kunci_sudut], dtype=np.float32)
        dst2 = np.array([_DST_LAMA_PT[k] * SKALA for k in kunci_sudut], dtype=np.float32)
        A, _ = cv2.estimateAffinePartial2D(src2, dst2)
        if A is not None:
            lurus = cv2.warpAffine(gray, A, (lebar, tinggi), flags=cv2.INTER_LINEAR, borderValue=255)
            return Kenal(True, hal=hal, lurus=lurus, jumlah_penanda=len(kunci_sudut), galat_pt=0.0,
                         format_lama=True, qr_mentah=qr_teks)
    return Kenal(False, jumlah_penanda=len(kunci_sudut), pesan="Penanda sudut tidak cukup untuk meluruskan lembar")


def layout_empat_sudut(susunan: dict | None = None) -> dict:
    """Bangun layout kanonik (pt) untuk LJK format lama 4-sudut (dinamis hingga 30 PG, 16 isian, 10 uraian)."""
    sus = susunan or {"pg": 15, "isian": 10, "uraian": 5, "opsi": "ABCD"}
    n_pg = min(30, max(0, int(sus.get("pg", 15))))
    n_is = min(16, max(0, int(sus.get("isian", 10))))
    n_ur = min(10, max(0, int(sus.get("uraian", 5))))
    opsi = "ABC" if str(sus.get("opsi", "ABCD")).upper() == "ABC" else "ABCD"
    sus_bersih = {"pg": n_pg, "isian": n_is, "uraian": n_ur, "opsi": opsi}

    absen = {
        "puluhan": {str(i): [round(110.5 + i * 20.36, 2), 110.7, 14.3] for i in range(5)},
        "satuan": {str(i): [round(110.5 + i * 20.36, 2), 131.4, 14.3] for i in range(10)},
    }

    kolom_pg_x = [
        [70.3, 103.6, 137.3, 171.2],
        [261.3, 294.8, 328.2, 361.3],
        [450.3, 483.5, 516.7, 550.0],
    ]
    baris_pg = max(1, math.ceil(n_pg / 3)) if n_pg > 0 else 0
    pg: dict[str, dict] = {}
    for idx in range(n_pg):
        kol_i, bar_i = idx // baris_pg, idx % baris_pg
        y_pg = round(213.5 + bar_i * 36.6, 2)
        pg[str(idx + 1)] = {
            h: [kolom_pg_x[kol_i][hi], y_pg, 18.5]
            for hi, h in enumerate(opsi)
        }

    baris_is = max(1, math.ceil(n_is / 2)) if n_is > 0 else 0
    geser_pg = (baris_pg - 5) * 36.8 if n_pg > 0 else -184.0
    y_awal_is = 443.5 + geser_pg
    isian: dict[str, dict] = {}
    for idx in range(n_is):
        no = n_pg + idx + 1
        kol_i, bar_i = (0, idx) if idx < baris_is else (1, idx - baris_is)
        x_kotak = 74.5 if kol_i == 0 else 337.0
        x_no = 38.0 if kol_i == 0 else 300.0
        y_kotak = round((y_awal_is if kol_i == 0 else y_awal_is + 0.5) + bar_i * 48.8, 2)
        isian[str(no)] = {
            "kotak": [x_kotak, y_kotak, 216.5, 34.2],
            "nomor": [x_no, round(y_kotak + 1.0, 2), 30.0, 27.0],
        }

    uraian_y_baku = [
        (193.5, 73.8),
        (283.5, 73.8),
        (373.7, 72.6),
        (462.3, 102.7),
        (581.3, 81.0),
    ]
    if n_ur <= len(uraian_y_baku):
        uraian_y = uraian_y_baku[:n_ur]
    else:
        gap = 16.3
        avail = (H - 70.0 - 196.0) * ((H - 34.0) / (H - 48.0))
        h_box = min(101.8, (avail - gap * (n_ur - 1)) / n_ur)
        uraian_y = [(round(193.5 + i * (h_box + gap), 1), round(h_box, 1)) for i in range(n_ur)]
    uraian: dict[str, dict] = {}
    for idx in range(n_ur):
        no = n_pg + n_is + idx + 1
        y_u, h_u = uraian_y[idx]
        uraian[str(no)] = {
            "kotak": [96.7, y_u, 454.5, h_u],
            "nomor": [38.0, y_u, 44.0, 48.0],
            "skor": {},
        }

    blok_hal1 = [{"nama": "absen", "kotak": [40.0, 95.0, 380.0, 62.0]}]
    if pg:
        blok_hal1.append({"nama": "pg-1", "kotak": [35.0, 200.0, 540.0, round(max(190.0, baris_pg * 36.8 + 10.0), 1)]})
    if isian:
        blok_hal1.append({
            "nama": f"isian-{n_pg + 1}",
            "kotak": [32.0, round(y_awal_is - 10.0, 1), 530.0, round(max(60.0, baris_is * 48.8 + 15.0), 1)],
        })
    blok_hal2 = [{"nama": "absen", "kotak": [40.0, 95.0, 380.0, 62.0]}]
    if uraian:
        blok_hal2.append({"nama": f"uraian-{n_pg + n_is + 1}", "kotak": [32.0, 185.0, 526.0, 488.0]})

    return {
        "format_lama": True,
        "susunan": sus_bersih,
        "halaman": {
            "1": {"absen": absen, "pg": pg, "isian": isian, "uraian": {}, "blok": blok_hal1},
            "2": {"absen": absen, "pg": {}, "isian": {}, "uraian": uraian, "blok": blok_hal2},
        },
    }


def _isi_lingkaran_lama(norm: np.ndarray, rect_pt) -> float:
    x_pt, y_pt, d_pt = rect_pt[0], rect_pt[1], rect_pt[2]
    cx, cy = (x_pt + d_pt / 2.0) * SKALA, (y_pt + d_pt / 2.0) * SKALA
    r = d_pt * 0.35 * SKALA
    x0, y0 = max(0, int(cx - r)), max(0, int(cy - r))
    x1, y1 = min(norm.shape[1], int(cx + r) + 1), min(norm.shape[0], int(cy + r) + 1)
    patch = norm[y0:y1, x0:x1]
    if patch.size == 0:
        return 0.0
    yy, xx = np.ogrid[:patch.shape[0], :patch.shape[1]]
    mask = (xx - (cx - x0)) ** 2 + (yy - (cy - y0)) ** 2 <= r * r
    vals = patch[mask]
    return float((vals < 175).mean()) if vals.size else 0.0


def _pilih_bulatan_lama(rasio: dict[str, float]) -> tuple[str, str]:
    if not rasio:
        return "", "kosong"
    urut = sorted(rasio.items(), key=lambda kv: kv[1], reverse=True)
    terbesar, maks = urut[0]
    kedua = urut[1][1] if len(urut) >= 2 else 0.0
    # Latar bulatan kosong (pada scan hitam-putih/B&W, huruf/angka cetakan di dalam
    # lingkaran kosong bisa terbaca ~0.16..0.21; pada scan abu-abu umumnya ~0.04..0.09).
    latar = min(0.22, float(np.median([v for _, v in urut[2:]]))) if len(urut) >= 3 else 0.0

    disilang = [k for k, r in rasio.items() if r >= T_BULAT_LAMA]
    ragu = [
        k for k, r in rasio.items()
        if T_BULAT_LAMA_RAGU <= r < T_BULAT_LAMA and (r - latar) >= 0.08
    ]
    if len(disilang) == 1:
        if not ragu or (maks >= 0.55 and kedua < 0.24 and (maks - kedua) >= 0.40):
            return disilang[0], "ok"
        return disilang[0], "ragu"
    if len(disilang) > 1:
        return terbesar, "ganda"
    if ragu:
        return terbesar, "ragu"
    # Siswa kadang hanya memberi titik kecil di tengah bulatan (0.11..0.16): usulkan sebagai ragu
    # bila memang menonjol di atas latar bulatan kosong.
    if maks >= T_BULAT_LAMA_TITIK and (maks - latar) >= 0.06:
        return terbesar, "ragu"
    return "", "kosong"


def _tinta_kotak_lama(norm: np.ndarray, rect_pt, inset_pt: float = 4.5, ambang: int = 185) -> float:
    x, y, w, h = rect_pt
    x0 = max(0, int(round((x + inset_pt) * SKALA)))
    y0 = max(0, int(round((y + inset_pt) * SKALA)))
    x1 = min(norm.shape[1], int(round((x + w - inset_pt) * SKALA)))
    y1 = min(norm.shape[0], int(round((y + h - inset_pt) * SKALA)))
    patch = norm[y0:y1, x0:x1]
    return float((patch < ambang).mean()) if patch.size else 0.0


def _coret_isian_lama(norm: np.ndarray, el: dict) -> float:
    """Deteksi garis coret pensil/pulpen guru pada nomor soal isian format lama.

    Nomor tercetak selalu menempati pita vertikal tipis (~23 px) di tengah koridor
    nomor. Coretan guru memanjang melampaui batas atas dan/atau bawah angka tercetak,
    sehingga tahan terhadap perbedaan kepekatan cetakan maupun pensil tipis.
    """
    kx, ky, _kw, kh = el["kotak"]
    x0 = max(0, int(round((kx - 36.0) * SKALA)))
    x1 = min(norm.shape[1], int(round((kx - 5.5) * SKALA)))
    y0 = max(0, int(round((ky - 10.0) * SKALA)))
    y1 = min(norm.shape[0], int(round((ky + kh + 10.0) * SKALA)))
    patch = norm[y0:y1, x0:x1]
    if patch.size == 0:
        return 0.0
    ph, pw = patch.shape

    bg = float(np.percentile(patch, 90))
    diff = np.clip(bg - patch.astype(np.float32), 0, 255)

    # 1. Kunci pita vertikal angka tercetak (tinggi baku ~23 px pada 216 dpi).
    cx0, cx1 = int(pw * 0.20), int(pw * 0.90)
    dark_core = diff[:, cx0:cx1] >= 75
    row_sum = dark_core.sum(axis=1)
    mid_y = int(round((10.0 + 16.0) * SKALA))
    win_y0, win_y1 = max(0, mid_y - 26), min(ph, mid_y + 26)
    h_dig = 23
    best_s, best_y = -1, max(0, mid_y - h_dig // 2)
    for yy in range(win_y0, max(win_y0 + 1, win_y1 - h_dig)):
        s = int(row_sum[yy:yy + h_dig].sum())
        if s > best_s:
            best_s, best_y = s, yy
    dig_y0, dig_y1 = best_y, min(ph - 1, best_y + h_dig)

    col_sum = dark_core[dig_y0:dig_y1 + 1, :].sum(axis=0)
    act_x = np.where(col_sum >= 2)[0]
    if len(act_x) >= 4:
        dig_x0 = cx0 + int(act_x[0])
        dig_x1 = cx0 + int(act_x[-1])
        if dig_x1 - dig_x0 > 54:
            cx_d = (dig_x0 + dig_x1) // 2
            dig_x0, dig_x1 = max(0, cx_d - 24), min(pw - 1, cx_d + 24)
    else:
        dig_x0, dig_x1 = int(pw * 0.30), int(pw * 0.80)

    # 2. Masker tinta + pensil tipis (selisih >= 18 dari kertas lokal).
    ink = (diff >= 18).astype(np.uint8) * 255
    ink_clean = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    ink_conn = cv2.morphologyEx(ink_clean, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))

    # 3. Ukur ekstensi vertikal komponen yang menyentuh/melintasi angka tercetak.
    ink_d = cv2.dilate(ink_conn, np.ones((3, 3), np.uint8))
    n_lbl, _labels, stats, _ = cv2.connectedComponentsWithStats(ink_d)
    ext_a = 0
    ext_b = 0
    for i in range(1, n_lbl):
        bx, by, bw, bh, _area = stats[i]
        if bx <= dig_x1 + 5 and (bx + bw) >= dig_x0 - 5 and by <= dig_y1 + 3 and (by + bh) >= dig_y0 - 3:
            ext_a = max(ext_a, int(dig_y0 - by))
            ext_b = max(ext_b, int((by + bh) - dig_y1))
    ext_sum = ext_a + ext_b

    # Konversi ke skala baku status_coret (T_CORET_RAGU=0.007, T_CORET=0.018).
    if ext_sum >= 14:
        return round(min(0.15, T_CORET + 0.004 + (ext_sum - 14) * 0.002), 4)
    if ext_sum >= 10:
        return 0.012
    return 0.0


def _fitur_komponen_uraian(mask: np.ndarray, dig_y0: int, dig_y1: int, pad_y: int) -> dict | None:
    ys, xs = np.where(mask > 0)
    area_tot = int(len(xs))
    if area_tot < 40:
        return None
    above_px = int((ys < dig_y0 - pad_y).sum())
    below_px = int((ys > dig_y1 + pad_y).sum())
    mx0, mx1 = int(xs.min()), int(xs.max())
    my0, my1 = int(ys.min()), int(ys.max())
    mw, mh = max(1, mx1 - mx0 + 1), max(1, my1 - my0 + 1)

    pts = np.column_stack([xs.astype(np.float64), ys.astype(np.float64)])
    centered = pts - pts.mean(axis=0)
    cov = np.cov(centered.T)
    eigvals, eigvecs = np.linalg.eigh(cov)
    std_maj = math.sqrt(max(1e-6, float(eigvals[1])))
    std_min = math.sqrt(max(0.0, float(eigvals[0])))
    pca_ratio = std_min / std_maj

    vx, vy = float(eigvecs[0, 1]), float(eigvecs[1, 1])
    if vy > 0:
        vx, vy = -vx, -vy
    angle_deg = math.degrees(math.atan2(-vy, vx))

    perp = np.abs(centered[:, 0] * (-vy) + centered[:, 1] * vx)
    perp_p90 = float(np.percentile(perp, 90))
    proj = centered[:, 0] * vx + centered[:, 1] * vy
    span_maj = float(np.percentile(proj, 98) - np.percentile(proj, 2))

    crop_m = mask[my0:my1 + 1, mx0:mx1 + 1] > 0
    v_cross = np.diff(np.pad(crop_m.astype(np.int8), ((1, 1), (0, 0))), axis=0) == 1
    multi_v = float((v_cross.sum(axis=0) >= 2).mean()) if mw else 0.0
    h_cross = np.diff(np.pad(crop_m.astype(np.int8), ((0, 0), (1, 1))), axis=1) == 1
    multi_h = float((h_cross.sum(axis=1) >= 2).mean()) if mh else 0.0

    return {
        "area": area_tot, "above": above_px, "below": below_px,
        "mx0": mx0, "my0": my0, "mx1": mx1, "my1": my1,
        "mw": mw, "mh": mh, "wh": mw / mh,
        "pca": pca_ratio, "ang": angle_deg, "p90": perp_p90, "span": span_maj,
        "mv": multi_v, "mh_c": multi_h, "gap_y": int(my0 - dig_y1),
    }


def _baca_uraian_lama(norm: np.ndarray, el: dict) -> tuple[float, dict[str, float]]:
    """Baca koreksi guru pada soal uraian format lama: coret (/ = 0), angka '1', atau angka '2'.

    Mengembalikan (coret, skor_kotak) yang kompatibel langsung dengan modul nilai:
    - Coret nomor (0): coret >= T_CORET, skor_kotak = {1: 0, 2: 0}
    - Angka 1 di bawah nomor: coret = 0, skor_kotak = {1: 0.16, 2: 0}
    - Angka 2 di bawah nomor: coret = 0, skor_kotak = {1: 0, 2: 0.16}
    - Tanpa koreksi: coret = 0, skor_kotak = {1: 0, 2: 0}
    - Tanda meragukan: coret = 0.012 (masuk antrean Periksa jawaban)
    """
    kosong = (0.0, {"1": 0.0, "2": 0.0})
    kx, ky, _kw, kh = el["kotak"]
    x0 = max(0, int(round(20.0 * SKALA)))
    x1 = min(norm.shape[1], int(round((kx - 8.0) * SKALA)))
    y0 = max(0, int(round((ky - 10.0) * SKALA)))
    y1 = min(norm.shape[0], int(round((ky + min(kh, 82.0)) * SKALA)))
    patch = norm[y0:y1, x0:x1]
    if patch.size == 0:
        return kosong
    ph, pw = patch.shape

    # Tekan bayangan tembus halaman belakang sambil mempertahankan goresan pensil tajam.
    bg_local = cv2.morphologyEx(patch, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    diff_local = np.clip(bg_local.astype(np.float32) - patch.astype(np.float32), 0, 255)
    bg_global = float(np.percentile(patch, 90))
    diff_global = np.clip(bg_global - patch.astype(np.float32), 0, 255)
    diff = np.minimum(diff_local, diff_global)

    # 1. Kunci lokasi nomor soal tercetak (26. - 30.) pada pita atas.
    uy0 = max(0, int(round(12.0 * SKALA)))
    uy1 = min(ph, int(round(36.0 * SKALA)))
    ux0 = max(0, int(round(14.0 * SKALA)))
    ux1 = min(pw, int(round(52.0 * SKALA)))
    dark = diff_global[uy0:uy1, ux0:ux1] >= 65
    rsum = dark.sum(axis=1)
    h_dig = 24
    best_s, best_y = -1, int(round(18.0 * SKALA))
    for yy in range(uy0, max(uy0 + 1, uy1 - h_dig + 1)):
        s = int(rsum[yy - uy0:yy - uy0 + h_dig].sum())
        if s > best_s:
            best_s, best_y = s, yy
    dig_y0, dig_y1 = best_y, min(ph - 1, best_y + h_dig)

    csum = dark[max(0, dig_y0 - uy0):min(uy1 - uy0, dig_y1 - uy0 + 1), :].sum(axis=0)
    act_x = np.where(csum >= 2)[0]
    if len(act_x) >= 4:
        dig_x0 = ux0 + int(act_x[0])
        dig_x1 = ux0 + int(act_x[-1])
        if dig_x1 - dig_x0 > 58:
            best_xs, best_x = -1, dig_x0
            for xx in range(dig_x0, dig_x1 - 52 + 1):
                sx = int(csum[xx - ux0:xx - ux0 + 52].sum())
                if sx > best_xs:
                    best_xs, best_x = sx, xx
            dig_x0, dig_x1 = best_x, best_x + 52
    else:
        dig_x0, dig_x1 = int(22 * SKALA), int(40 * SKALA)

    # 2. Ekstrak goresan pensil/pulpen guru di luar kotak ketat nomor tercetak.
    ink = (diff >= 22).astype(np.uint8) * 255
    ink = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))

    pad_x, pad_y = 4, 4
    mask_mark = ink.copy()
    mask_mark[max(0, dig_y0 - pad_y):min(ph, dig_y1 + pad_y + 1),
              max(0, dig_x0 - pad_x):min(pw, dig_x1 + pad_x + 1)] = 0
    mask_mark[:4, :] = 0
    mask_mark[-4:, :] = 0
    mask_mark[:, :4] = 0
    mask_mark[:, -4:] = 0

    n_lbl, labels, stats, centroids = cv2.connectedComponentsWithStats(mask_mark)
    comps = []
    for i in range(1, n_lbl):
        bx, by, bw, bh, area = stats[i]
        if area < 18 or max(bw, bh) < 9:
            continue
        # Abaikan noda jauh di bawah atau jauh di atas nomor yang tidak menyentuh wilayah nomor.
        if by > dig_y1 + 115 and area < 120:
            continue
        if (by + bh) < dig_y0 - 12:
            continue
        comps.append((area, i, bx, by, bw, bh, centroids[i]))
    if not comps:
        return kosong

    comps.sort(key=lambda c: -c[0])
    main_c = comps[0]
    mcx, mcy = main_c[6]
    clean_mark = np.zeros_like(mask_mark)
    for area, i, _bx, _by, _bw, _bh, (cx, cy) in comps:
        if i == main_c[1] or (math.hypot(cx - mcx, cy - mcy) <= 85 and area >= 20):
            clean_mark[labels == i] = 255

    f = _fitur_komponen_uraian(clean_mark, dig_y0, dig_y1, pad_y)
    if f is None or f["span"] < 20.0 or max(f["mw"], f["mh"]) < 16:
        return kosong

    # Jika ada tanda dominan di bawah nomor (mis. angka '2') disertai noda kecil di atas,
    # evaluasi geometri khusus pada bagian bawah nomor.
    f_bawah = None
    if f["below"] >= 380 and f["above"] <= f["below"] * 0.25:
        bawah_mask = clean_mark.copy()
        bawah_mask[:min(ph, dig_y1 + pad_y + 1), :] = 0
        f_bawah = _fitur_komponen_uraian(bawah_mask, dig_y0, dig_y1, pad_y)

    # 3. Klasifikasi geometris: angka '2' -> angka '1' -> garis coret '/' -> ragu.
    fc2 = f_bawah if f_bawah is not None else f
    if (
        (f_bawah is not None or f["above"] == 0)
        and fc2["p90"] >= 8.5
        and fc2["pca"] >= 0.25
        and fc2["mh_c"] >= 0.10
        and fc2["mv"] >= 0.20
        and fc2["mh"] >= 38
        and fc2["mw"] >= 24
        and fc2["area"] >= 380
    ):
        return 0.0, {"1": 0.0, "2": 0.16}

    if (
        f["above"] == 0
        and 74.0 <= f["ang"] <= 112.0
        and f["wh"] <= 0.45
        and f["pca"] <= 0.25
        and f["p90"] <= 7.0
        and f["mh_c"] <= 0.08
        and f["mh"] >= 30
        and f["gap_y"] >= 2
    ):
        return 0.0, {"1": 0.16, "2": 0.0}

    dekat_nomor = f["gap_y"] <= 25 and f["my1"] >= dig_y0 - 6
    if dekat_nomor and (
        f["above"] >= 12
        or (15.0 <= f["ang"] <= 70.0 and f["p90"] <= 10.0 and f["mh_c"] <= 0.12 and f["span"] >= 22.0)
        or (15.0 <= f["ang"] <= 65.0 and f["gap_y"] <= 10 and f["mh_c"] <= 0.15)
    ):
        return 0.05, {"1": 0.0, "2": 0.0}

    # Noda tipis / garis datar kecil jauh dari nomor -> anggap kosong; selain itu masuk Periksa jawaban.
    if f["area"] < 80 and f["mh"] < 16:
        return kosong
    return 0.012, {"1": 0.0, "2": 0.0}


def baca_isi_halaman_lama(lurus: np.ndarray, layout_hal: dict, opsi: str = "ABCD") -> dict:
    """Baca isi satu halaman LJK format lama (tanpa templat PDF, memakai masker bulatan & normalisasi kertas)."""
    g = lurus.astype(np.float32)
    kertas = max(120.0, float(np.percentile(g, 92)))
    norm = np.clip(g * (255.0 / kertas), 0, 255).astype(np.uint8)
    hasil: dict = {"geser_pt": {}, "format_lama": True}

    absen = {}
    for bag in ("puluhan", "satuan"):
        rasio = {d: _isi_lingkaran_lama(norm, r) for d, r in layout_hal["absen"][bag].items()}
        jwb, status = _pilih_bulatan_lama(rasio)
        absen[bag] = {"nilai": jwb, "status": status, "rasio": _bulat(rasio)}
    hasil["absen"] = absen
    p, s = absen["puluhan"], absen["satuan"]
    if p["status"] == "ok" and s["status"] == "ok":
        nilai = int(p["nilai"]) * 10 + int(s["nilai"])
        hasil["no_absen"] = nilai if nilai > 0 else None
        hasil["absen_status"] = "ok" if nilai > 0 else "ragu"
    elif p["status"] == "kosong" and s["status"] == "ok" and s["nilai"] != "0":
        hasil["no_absen"] = int(s["nilai"])
        hasil["absen_status"] = "ragu"
    elif p["status"] == "kosong" and s["status"] == "kosong":
        hasil["no_absen"] = None
        hasil["absen_status"] = "kosong"
    else:
        try:
            hasil["no_absen"] = int(p["nilai"] or 0) * 10 + int(s["nilai"] or 0) or None
        except ValueError:
            hasil["no_absen"] = None
        hasil["absen_status"] = "ragu"

    pg = {}
    for no, kotak in layout_hal.get("pg", {}).items():
        rasio = {h: _isi_lingkaran_lama(norm, r) for h, r in kotak.items()}
        jwb, status = _pilih_bulatan_lama(rasio)
        pg[no] = {"jawab": jwb, "status": status, "rasio": _bulat(rasio)}
    hasil["pg"] = pg

    isian = {}
    for no, el in layout_hal.get("isian", {}).items():
        k = el["kotak"]
        # Jawaban isian sering berupa 1 kata pendek dengan pensil tipis di sisi kiri/tengah kotak.
        tulisan = max(
            _tinta_kotak_lama(norm, k, inset_pt=3.5, ambang=205),
            _tinta_kotak_lama(norm, [k[0], k[1], k[2] * 0.45, k[3]], inset_pt=3.5, ambang=205),
            _tinta_kotak_lama(norm, [k[0] + k[2] * 0.25, k[1], k[2] * 0.45, k[3]], inset_pt=3.5, ambang=205),
        )
        coret = _coret_isian_lama(norm, el)
        isian[no] = {"tulisan": round(tulisan, 4), "coret": round(coret, 4)}
    hasil["isian"] = isian

    uraian = {}
    for no, el in layout_hal.get("uraian", {}).items():
        # Kotak uraian sangat lebar: ukur kepadatan di kotak penuh dan di bagian kiri tempat siswa mulai menulis.
        k = el["kotak"]
        tulisan = max(
            _tinta_kotak_lama(norm, k, inset_pt=5.0, ambang=200),
            _tinta_kotak_lama(norm, [k[0], k[1], k[2] * 0.45, k[3]], inset_pt=5.0, ambang=200),
        )
        coret, skor_kotak = _baca_uraian_lama(norm, el)
        uraian[no] = {
            "tulisan": round(tulisan, 4),
            "coret": round(coret, 4),
            "skor_kotak": _bulat(skor_kotak),
        }
    hasil["uraian"] = uraian
    return hasil
