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
    src = np.concatenate([penanda[i] for i in ids]).astype(np.float32)
    dst = np.concatenate([_titik_penanda_pt(i) for i in ids]) * SKALA
    if len(ids) >= 3:
        M, _ = cv2.findHomography(src, dst, cv2.RANSAC, 6.0)
    else:
        # Dua penanda: cukup untuk transformasi afine (geser, putar, skala, miring).
        A, _ = cv2.estimateAffine2D(src, dst, method=cv2.LMEDS)
        M = None if A is None else np.vstack([A, [0, 0, 1]])
    if M is None:
        return Kenal(False, jumlah_penanda=len(ids), pesan="Pelurusan gagal")
    proj = cv2.perspectiveTransform(src.reshape(-1, 1, 2), M).reshape(-1, 2)
    galat = float(np.sqrt(((proj - dst) ** 2).sum(axis=1)).max()) / SKALA
    if galat > 4.0:
        return Kenal(False, jumlah_penanda=len(ids), galat_pt=galat, pesan="Pelurusan tidak wajar")
    lebar, tinggi = ukuran_kanvas()
    lurus = cv2.warpPerspective(gray, M, (lebar, tinggi), flags=cv2.INTER_LINEAR,
                                borderMode=cv2.BORDER_CONSTANT, borderValue=255)
    return Kenal(True, hal=hal, lurus=lurus, jumlah_penanda=len(ids), galat_pt=galat)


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
        # Cetakan diperlebar sedikit agar selisih posisi 1-2 piksel tidak
        # terbaca sebagai tinta.
        self.templat_lebar = cv2.erode(self.templat, np.ones((5, 5), np.uint8))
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

    def _potong(self, rect_pt, inset_pt=0.0):
        x, y, w, h = rect_pt if len(rect_pt) == 4 else (rect_pt[0], rect_pt[1], rect_pt[2], rect_pt[2])
        dx, dy = self._geser_untuk((x, y, w, h))
        x0 = int(round((x + inset_pt) * SKALA))
        y0 = int(round((y + inset_pt) * SKALA))
        x1 = int(round((x + w - inset_pt) * SKALA))
        y1 = int(round((y + h - inset_pt) * SKALA))
        sx, sy = int(round(dx)), int(round(dy))
        scan = self.norm[max(0, y0 + sy):max(0, y1 + sy), max(0, x0 + sx):max(0, x1 + sx)]
        tmpl = self.templat_lebar[y0:y1, x0:x1]
        if scan.shape != tmpl.shape:
            hh, ww = min(scan.shape[0], tmpl.shape[0]), min(scan.shape[1], tmpl.shape[1])
            scan, tmpl = scan[:hh, :ww], tmpl[:hh, :ww]
        return scan, tmpl

    def rasio_tinta(self, rect_pt, inset_pt=2.2, ambang=TINTA_PENSIL) -> float:
        scan, tmpl = self._potong(rect_pt, inset_pt)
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
        isian[no] = {
            "tulisan": round(hal.rasio_tinta(el["kotak"], inset_pt=3.0, ambang=TINTA_PENSIL), 4),
            "coret": round(_rasio_coret(hal, el["nomor"]), 4),
        }
    hasil["isian"] = isian

    uraian = {}
    for no, el in L.get("uraian", {}).items():
        rasio = {k: hal.rasio_tinta(r, ambang=TINTA_GURU) for k, r in el["skor"].items()}
        uraian[no] = {
            "tulisan": round(hal.rasio_tinta(el["kotak"], inset_pt=3.0, ambang=TINTA_PENSIL), 4),
            "coret": round(_rasio_coret(hal, el["nomor"]), 4),
            "skor_kotak": _bulat(rasio),
        }
    hasil["uraian"] = uraian
    return hasil


def _rasio_coret(hal: Halaman, rect_nomor) -> float:
    return hal.rasio_tinta(rect_nomor, inset_pt=1.0, ambang=TINTA_GURU)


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


def _cari_empat_sudut(gray: np.ndarray) -> dict[str, np.ndarray]:
    """Cari 4 kotak hitam pekat di sudut kertas (mengabaikan pola kotak QR)."""
    h, w = gray.shape
    pad = 12
    g = cv2.copyMakeBorder(gray, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255)
    kertas = max(140.0, float(np.percentile(gray, 90)))
    ambang = int(min(170, kertas * 0.62))
    _, bw = cv2.threshold(g, ambang, 255, cv2.THRESH_BINARY_INV)
    contours, _ = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    terbaik: dict[str, tuple[float, np.ndarray]] = {}
    for c in contours:
        x, y, cw, ch = cv2.boundingRect(c)
        area = cv2.contourArea(c)
        if cw < w * 0.012 or cw > w * 0.045 or ch < h * 0.008 or ch > h * 0.035:
            continue
        rasio_sisi = cw / float(ch)
        isi = area / float(cw * ch)
        if not (0.65 <= rasio_sisi <= 1.55) or isi < 0.72:
            continue
        # Harus pekat di bagian tengah (membedakan kotak sudut dari kotak penanda QR).
        ix0, iy0 = x + cw // 4, y + ch // 4
        ix1, iy1 = x + (3 * cw) // 4, y + (3 * ch) // 4
        if g[iy0:iy1, ix0:ix1].mean() > kertas * 0.45:
            continue
        cx, cy = (x - pad) + cw / 2.0, (y - pad) + ch / 2.0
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
            skor = area * isi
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
    varian = [
        (crop, 1.0),
        (otsu, 1.0),
        (cv2.resize(crop, None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA), 0.6),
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
    sudut = _cari_empat_sudut(gray)
    if len(sudut) < 2:
        return Kenal(False, pesan="Penanda 4 sudut tidak ditemukan")
    qr_teks, qr_pusat = _deteksi_qr_kanan_atas(gray)
    parsed = urai_qr_lama(qr_teks)
    if parsed is None:
        return Kenal(False, pesan="Bukan format LJK 4-sudut")
    _, hal = parsed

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

    if len(kunci_sudut) < 3 and "QR" in sudut:
        kunci_sudut.append("QR")
    if len(kunci_sudut) >= 3:
        k3 = kunci_sudut[:3]
        src = np.array([sudut[k] for k in k3], dtype=np.float32)
        dst = np.array([_DST_LAMA_PT[k] * SKALA for k in k3], dtype=np.float32)
        A = cv2.getAffineTransform(src, dst)
        lurus = cv2.warpAffine(gray, A, (lebar, tinggi), flags=cv2.INTER_LINEAR, borderValue=255)
        return Kenal(True, hal=hal, lurus=lurus, jumlah_penanda=len(k3), galat_pt=0.0,
                     format_lama=True, qr_mentah=qr_teks)
    return Kenal(False, jumlah_penanda=len(kunci_sudut), pesan="Penanda sudut tidak cukup untuk meluruskan lembar")


def layout_empat_sudut(susunan: dict | None = None) -> dict:
    """Bangun layout kanonik (pt) untuk LJK format lama 4-sudut (maks 15 PG, 10 isian, 5 uraian)."""
    sus = susunan or {"pg": 15, "isian": 10, "uraian": 5, "opsi": "ABCD"}
    n_pg = min(15, max(0, int(sus.get("pg", 15))))
    n_is = min(10, max(0, int(sus.get("isian", 10))))
    n_ur = min(5, max(0, int(sus.get("uraian", 5))))
    opsi = "ABC" if str(sus.get("opsi", "ABCD")).upper() == "ABC" else "ABCD"
    sus_bersih = {"pg": n_pg, "isian": n_is, "uraian": n_ur, "opsi": opsi}

    absen = {
        "puluhan": {str(i): [round(110.5 + i * 20.48, 2), 110.2, 14.3] for i in range(5)},
        "satuan": {str(i): [round(110.5 + i * 20.48, 2), 131.2, 14.3] for i in range(10)},
    }

    kolom_pg_x = [
        [70.3, 103.6, 137.3, 171.2],
        [261.3, 294.8, 328.2, 361.3],
        [450.3, 483.5, 516.7, 550.0],
    ]
    baris_pg_y = [213.3, 249.8, 286.2, 322.7, 359.2]
    pg: dict[str, dict] = {}
    for idx in range(n_pg):
        kol_i, bar_i = idx // 5, idx % 5
        pg[str(idx + 1)] = {
            h: [kolom_pg_x[kol_i][hi], baris_pg_y[bar_i], 18.5]
            for hi, h in enumerate(opsi)
        }

    isian: dict[str, dict] = {}
    for idx in range(n_is):
        no = n_pg + idx + 1
        kol_i, bar_i = idx // 5, idx % 5
        x_kotak = 74.5 if kol_i == 0 else 337.0
        x_no = 38.0 if kol_i == 0 else 300.0
        y_kotak = round((443.5 if kol_i == 0 else 444.0) + bar_i * 48.8, 2)
        isian[str(no)] = {
            "kotak": [x_kotak, y_kotak, 216.5, 34.2],
            "nomor": [x_no, round(y_kotak + 1.0, 2), 30.0, 27.0],
        }

    uraian_y = [
        (193.5, 73.8),
        (283.5, 73.8),
        (373.7, 72.6),
        (462.3, 102.7),
        (581.3, 81.0),
    ]
    uraian: dict[str, dict] = {}
    for idx in range(n_ur):
        no = n_pg + n_is + idx + 1
        y_u, h_u = uraian_y[idx]
        uraian[str(no)] = {
            "kotak": [96.7, y_u, 454.5, h_u],
            "nomor": [38.0, y_u, 44.0, 48.0],
            "skor": {},
        }

    return {
        "format_lama": True,
        "susunan": sus_bersih,
        "halaman": {
            "1": {"absen": absen, "pg": pg, "isian": isian, "uraian": {}, "blok": []},
            "2": {"absen": absen, "pg": {}, "isian": {}, "uraian": uraian, "blok": []},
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
    disilang = [k for k, r in rasio.items() if r >= T_BULAT_LAMA]
    ragu = [k for k, r in rasio.items() if T_BULAT_LAMA_RAGU <= r < T_BULAT_LAMA]
    if len(disilang) == 1 and not ragu:
        return disilang[0], "ok"
    if not disilang and not ragu:
        return "", "kosong"
    terbesar = max(rasio, key=rasio.get)
    if len(disilang) > 1:
        return terbesar, "ganda"
    return terbesar, "ragu"


def _tinta_kotak_lama(norm: np.ndarray, rect_pt, inset_pt: float = 4.5, ambang: int = 185) -> float:
    x, y, w, h = rect_pt
    x0 = max(0, int(round((x + inset_pt) * SKALA)))
    y0 = max(0, int(round((y + inset_pt) * SKALA)))
    x1 = min(norm.shape[1], int(round((x + w - inset_pt) * SKALA)))
    y1 = min(norm.shape[0], int(round((y + h - inset_pt) * SKALA)))
    patch = norm[y0:y1, x0:x1]
    return float((patch < ambang).mean()) if patch.size else 0.0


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
        tulisan = _tinta_kotak_lama(norm, el["kotak"], inset_pt=4.5, ambang=185)
        # Nomor tercetak sendiri punya kepadatan ~0.052; coretan guru menaikkan menjadi >= 0.068.
        gelap_no = _tinta_kotak_lama(norm, el["nomor"], inset_pt=0.0, ambang=190)
        coret = max(0.0, (gelap_no - 0.055) * 1.5)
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
        uraian[no] = {
            "tulisan": round(tulisan, 4),
            "coret": 0.0,
            "skor_kotak": {"1": 0.0, "2": 0.0},
        }
    hasil["uraian"] = uraian
    return hasil
