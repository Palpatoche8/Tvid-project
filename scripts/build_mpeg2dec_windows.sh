#!/bin/sh
# Compile mpeg2dec.exe pour Windows (64 bits, statique) depuis Linux/WSL avec
# mingw-w64 (apt install gcc-mingw-w64-x86-64), puis le copie dans tools/bin/.
#  --disable-directx : la sortie DirectX de mpeg2dec ne compile pas en 64 bits
#  ac_cv_c_inline=__inline__ : sinon configure définit `inline` comme un
#    attribut always_inline, ce qui casse les en-têtes de mingw (définitions multiples)
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
B="$ROOT/build/mpeg2dec-win"
rm -rf "$B" && mkdir -p "$B" && cp -r "$ROOT/tools/mpeg2dec/." "$B/"
cd "$B"
autoreconf -fi
./configure --host=x86_64-w64-mingw32 --disable-sdl --without-x --disable-directx \
    ac_cv_c_inline=__inline__ LDFLAGS=-static
make
mkdir -p "$ROOT/tools/bin"
cp src/mpeg2dec.exe "$ROOT/tools/bin/mpeg2dec.exe"
echo "OK : tools/bin/mpeg2dec.exe"
