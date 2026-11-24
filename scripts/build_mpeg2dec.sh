#!/bin/sh
# build mpeg2dec dans build/ (autoreconf car il manque .auto/)
mkdir -p build
cp -r tools/mpeg2dec build/
cd build/mpeg2dec
autoreconf -fi && ./configure --disable-sdl && make
