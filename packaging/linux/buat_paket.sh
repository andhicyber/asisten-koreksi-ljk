#!/usr/bin/env bash
# Membuat paket Linux dari hasil PyInstaller (dist/AsistenKoreksiLJK):
#   dist/asisten-koreksi-ljk_<versi>_amd64.deb   (Ubuntu, Debian, Linux Mint, Zorin)
#   dist/AsistenKoreksiLJK-<versi>-x86_64.AppImage (semua distro; dilewati bila appimagetool tidak ada)
#   dist/AsistenKoreksiLJK-<versi>-linux-x86_64.tar.gz
set -euo pipefail
AKAR="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$AKAR"
VERSI="$(python3 -c 'import re;print(re.search(r"__version__ = \"(.+?)\"", open("src/asisten_ljk/__init__.py").read()).group(1))')"
BUNDEL="dist/AsistenKoreksiLJK"
[ -x "$BUNDEL/asisten-koreksi-ljk" ] || { echo "Jalankan dulu: pyinstaller packaging/asisten-koreksi-ljk.spec"; exit 1; }
LIN="packaging/linux"

# ---- .deb ----
KERJA="$(mktemp -d)"
trap 'rm -rf "$KERJA"' EXIT
D="$KERJA/deb"
mkdir -p "$D/DEBIAN" "$D/opt/asisten-koreksi-ljk" "$D/usr/bin" "$D/usr/share/applications" \
         "$D/usr/share/icons/hicolor/256x256/apps" "$D/usr/share/doc/asisten-koreksi-ljk"
cp -a "$BUNDEL/." "$D/opt/asisten-koreksi-ljk/"
ln -s /opt/asisten-koreksi-ljk/asisten-koreksi-ljk "$D/usr/bin/asisten-koreksi-ljk"
cp "$LIN/asisten-koreksi-ljk.desktop" "$D/usr/share/applications/"
cp "$LIN/asisten-koreksi-ljk.png" "$D/usr/share/icons/hicolor/256x256/apps/"
cp LICENSE AUTHORS "$D/usr/share/doc/asisten-koreksi-ljk/"
UKURAN="$(du -sk "$D" | cut -f1)"
# Paket hanya jalan di glibc yang sama atau lebih baru dari komputer pembuatnya.
GLIBC="$(getconf GNU_LIBC_VERSION | awk '{print $2}')"
cat > "$D/DEBIAN/control" <<KONTROL
Package: asisten-koreksi-ljk
Version: $VERSI
Section: education
Priority: optional
Architecture: amd64
Installed-Size: $UKURAN
Depends: libc6 (>= $GLIBC), libgl1, libegl1, libxkbcommon0, libxkbcommon-x11-0, libfontconfig1, libdbus-1-3, libxcb-cursor0
Maintainer: Andhi, Nurul, Fitri <tidak-ada@asisten-koreksi-ljk.invalid>
Description: Asisten Koreksi LJK - koreksi lembar jawab siswa SD
 Membuat lembar jawab, membaca hasil scan, menilai pilihan ganda,
 isian, dan uraian, lalu membuat rekap Excel. Gratis, GPL-3.0.
 Dibuat oleh Andhi, Nurul, dan Fitri.
KONTROL
cat > "$D/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
exit 0
POST
chmod 755 "$D/DEBIAN/postinst"
find "$D" -type d -exec chmod 755 {} +
dpkg-deb --root-owner-group --build "$D" "dist/asisten-koreksi-ljk_${VERSI}_amd64.deb"

# ---- tar.gz ----
tar -C dist -czf "dist/AsistenKoreksiLJK-${VERSI}-linux-x86_64.tar.gz" AsistenKoreksiLJK

# ---- AppImage ----
ALAT="${APPIMAGETOOL:-$(command -v appimagetool || true)}"
if [ -n "$ALAT" ]; then
  A="$KERJA/AppDir"
  mkdir -p "$A/usr/lib"
  cp -a "$BUNDEL" "$A/usr/lib/asisten-koreksi-ljk"
  cp "$LIN/asisten-koreksi-ljk.desktop" "$LIN/asisten-koreksi-ljk.png" "$A/"
  cat > "$A/AppRun" <<'RUN'
#!/bin/sh
DIR="$(dirname "$(readlink -f "$0")")"
exec "$DIR/usr/lib/asisten-koreksi-ljk/asisten-koreksi-ljk" "$@"
RUN
  chmod +x "$A/AppRun"
  ARCH=x86_64 "$ALAT" --no-appstream "$A" "dist/AsistenKoreksiLJK-${VERSI}-x86_64.AppImage"
else
  echo "appimagetool tidak ditemukan, AppImage dilewati."
fi
ls -lh dist/*.deb dist/*.tar.gz dist/*.AppImage 2>/dev/null || true
