#!/bin/sh
# Compile tools/mpeg2dec hors du dépôt, dans build/mpeg2dec (ignoré par git).
# Le dossier .auto/ (install-sh, config.guess...) n'est pas versionné :
# autoreconf -fi le régénère. Binaire produit : build/mpeg2dec/src/mpeg2dec
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
BUILD="$ROOT/build/mpeg2dec"
mkdir -p "$BUILD"
# copie des sources modifiées depuis la dernière fois (-u : ne pas écraser
# les fichiers régénérés par autoreconf, plus récents)
cp -ru "$ROOT/tools/mpeg2dec/." "$BUILD/"
cd "$BUILD"
if [ ! -f Makefile ]; then
    autoreconf -fi
    ./configure --disable-sdl
fi
make
echo "OK : $BUILD/src/mpeg2dec"
