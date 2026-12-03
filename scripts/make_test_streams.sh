#!/bin/sh
# Fabrique les flux de test synthétiques utilisés pour les mesures de
# VARIANTES.md, dans out/test/ (on connaît l'image source 50p de chaque field,
# ce qui permet de mesurer objectivement un désentrelaceur).
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
D="$ROOT/out/test"; mkdir -p "$D"; cd "$D"
FF="ffmpeg -loglevel error -y"
# 1. mire 50p -> entrelacée top first, signalée correctement
$FF -f lavfi -i "testsrc2=size=720x576:rate=50" -t 2 -pix_fmt rgb24 -f rawvideo src50.rgb
$FF -f lavfi -i "testsrc2=size=720x576:rate=50" -vf "tinterlace=mode=interleave_top,setfield=tff" \
    -t 2 -c:v mpeg2video -b:v 8M -flags +ilme+ildct -top 1 -r 25 inter_tff.m2v
# 2. même contenu entrelacé, mais encodé comme progressif (progressive_sequence=1) : cas B.6
$FF -f lavfi -i "testsrc2=size=720x576:rate=50" -vf "tinterlace=mode=interleave_top" \
    -t 2 -c:v mpeg2video -b:v 8M -r 25 fake_prog_tff.m2v
$FF -f lavfi -i "testsrc2=size=720x576:rate=50" -vf "tinterlace=mode=interleave_bottom" \
    -t 2 -c:v mpeg2video -b:v 8M -r 25 fake_prog_bff.m2v
# 3. grille fixe de lignes fines + objet en mouvement : cas D
$FF -f lavfi -i "color=c=gray:size=720x576:rate=50,drawgrid=width=12:height=3:thickness=1:color=white" \
    -f lavfi -i "testsrc2=size=160x120:rate=50" \
    -filter_complex "[0][1]overlay=x='mod(t*300,560)':y=200,format=yuv444p" -t 2 grid50.y4m
$FF -i grid50.y4m -pix_fmt rgb24 -f rawvideo grid50.rgb
$FF -i grid50.y4m -vf "tinterlace=mode=interleave_top,setfield=tff" \
    -c:v mpeg2video -b:v 12M -flags +ilme+ildct -top 1 -r 25 grid.m2v
# 4. progressif 24 et 29.97 ips (frame_period), 4:2:2, TS à deux programmes
$FF -f lavfi -i "testsrc2=size=352x288:rate=24" -t 1 -c:v mpeg2video -b:v 4M prog24.m2v
$FF -f lavfi -i "testsrc2=size=720x480:rate=30000/1001" -t 1 -c:v mpeg2video -b:v 4M ntsc.m2v
$FF -f lavfi -i "testsrc2=size=720x576:rate=25" -t 0.5 -c:v mpeg2video -pix_fmt yuv422p -b:v 8M c422.m2v
$FF -f lavfi -i "testsrc2=size=352x288:rate=25" -f lavfi -i "testsrc=size=720x576:rate=25" \
    -f lavfi -i "sine=f=440" -t 1 -map 0:v -map 1:v -map 2:a -c:v mpeg2video -c:a mp2 \
    -program title=Un:st=0:st=2 -program title=Deux:st=1 -mpegts_start_pid 0x100 multi.ts
for f in inter_tff fake_prog_tff fake_prog_bff grid prog24 ntsc c422; do
    "$ROOT/scripts/decode.sh" "$f.m2v" "$f" 2>/dev/null | tail -1
done
"$ROOT/scripts/decode.sh" multi.ts multi_p2 0x101 2>/dev/null | tail -1
