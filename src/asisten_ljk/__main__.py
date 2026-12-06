"""Titik masuk: `python -m asisten_ljk` atau program terpasang."""
import sys


def main() -> int:
    if "--versi" in sys.argv or "--version" in sys.argv:
        from . import NAMA_APLIKASI, __version__

        print(f"{NAMA_APLIKASI} {__version__}")
        return 0
    if "--uji-mandiri" in sys.argv:
        # Dipakai skrip build untuk memastikan paket terpasang lengkap.
        from .lembar import buat_lembar
        from . import baca, sintetis

        layout, pdf = buat_lembar(None, ujian_id="UJI123", versi=1, mapel="Uji",
                                  identitas={"sekolah": "Uji", "kelas": "1"},
                                  susunan={"pg": 5, "isian": 2, "uraian": 1, "opsi": "ABCD"})
        from . import excel, ai, pembaruan, soal  # noqa: F401  (pastikan openpyxl, AI, cek versi, analisis soal ikut terpaket)
        from .ui import app, hal_soal  # noqa: F401  (pastikan Qt ikut terpaket)

        hal = sintetis.render_pdf(pdf, 200)[0]
        k = baca.kenali(hal)
        templat = baca.render_templat(pdf)
        ok = k.berhasil and k.qr == ("UJI123", 1, 1) and len(templat) == 2
        print("uji mandiri:", "OK" if ok else "GAGAL")
        return 0 if ok else 1
    from .ui.app import main as jalankan

    return jalankan()


if __name__ == "__main__":
    sys.exit(main())
