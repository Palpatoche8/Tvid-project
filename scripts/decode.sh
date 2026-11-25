#!/bin/sh
# décoder une vidéo en N.pgm + flags.log : scripts/decode.sh video.m2v out/video [pid]
DEC=$(pwd)/build/mpeg2dec/src/mpeg2dec
IN=$(realpath "$1")
mkdir -p "$2" && cd "$2"
rm -f *.pgm
if [ -n "$3" ]; then
    $DEC -o pgm -l flags.log -t $3 "$IN"
else
    $DEC -o pgm -l flags.log "$IN"
fi
