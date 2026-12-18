#!/usr/bin/env bash
# Fabrique une AppImage de COVECE à partir du dossier compilé par Nuitka (mode standalone).
#
# Usage : packaging/appimage.sh <dossier .dist de Nuitka> <fichier .AppImage de sortie>
# Nécessite : appimagetool dans le PATH (ou variable APPIMAGETOOL), rsvg-convert (librsvg2-bin).
set -euo pipefail

dist=$(readlink -f "$1")
sortie=$(readlink -m "$2")
racine=$(cd "$(dirname "$0")/.." && pwd)
outil=${APPIMAGETOOL:-appimagetool}

travail=$(mktemp -d)
trap 'rm -rf "$travail"' EXIT
appdir="$travail/COVECE.AppDir"
mkdir -p "$appdir/usr/bin"
cp -a "$dist"/. "$appdir/usr/bin/"
# exécutable nommé covece-app (« covece/ » est déjà le dossier des ressources du paquet) ;
# un dossier laissé par une compilation « onefile » contient à la place un seul « *.bin »
exe="$appdir/usr/bin/covece-app"
if [ ! -f "$exe" ]; then
  bins=("$appdir"/usr/bin/*.bin)
  if [ ${#bins[@]} -eq 1 ] && [ -f "${bins[0]}" ]; then mv "${bins[0]}" "$exe"; fi
fi
[ -f "$exe" ] && [ -x "$exe" ] || { echo "exécutable absent de $dist" >&2; exit 1; }

cat > "$appdir/AppRun" <<'FIN'
#!/bin/sh
ICI="$(dirname "$(readlink -f "$0")")"
exec "$ICI/usr/bin/covece-app" "$@"
FIN
chmod +x "$appdir/AppRun"

cp "$racine/packaging/covece.desktop" "$appdir/covece.desktop"
rsvg-convert -w 256 -h 256 "$racine/src/covece/ressources/covece.svg" -o "$appdir/covece.png"
cp "$appdir/covece.png" "$appdir/.DirIcon"

ARCH=x86_64 "$outil" "$appdir" "$sortie"
echo "AppImage : $sortie"
