#!/usr/bin/env python3
"""Fabrique les flux de test synthétiques (ffmpeg) dans out/test/ et les décode.

    python scripts/make_test_streams.py

On connaît l'image source 50p de chaque field : on peut donc mesurer
objectivement un désentrelaceur (scripts/psnr.py). Linux, macOS, Windows.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tvid.decode import decode  # noqa: E402

SRC50 = "testsrc2=size=720x576:rate=50"
GRID = "color=c=gray:size=720x576:rate=50,drawgrid=width=12:height=3:thickness=1:color=white"
ILACE = ["-flags", "+ilme+ildct", "-top", "1"]      # codage entrelacé, top_field_first=1

# nom -> (arguments ffmpeg sans "-y" ni le fichier de sortie, pid à décoder)
STREAMS = {
    # mire 50p -> entrelacée top first, correctement signalée
    "inter_tff.m2v": (["-f", "lavfi", "-i", SRC50, "-vf", "tinterlace=mode=interleave_top,setfield=tff",
                       "-t", "2", "-c:v", "mpeg2video", "-b:v", "8M", *ILACE, "-r", "25"], None),
    # même contenu entrelacé, encodé comme progressif (progressive_sequence=1) : cas B
    "fake_prog_tff.m2v": (["-f", "lavfi", "-i", SRC50, "-vf", "tinterlace=mode=interleave_top",
                           "-t", "2", "-c:v", "mpeg2video", "-b:v", "8M", "-r", "25"], None),
    "fake_prog_bff.m2v": (["-f", "lavfi", "-i", SRC50, "-vf", "tinterlace=mode=interleave_bottom",
                           "-t", "2", "-c:v", "mpeg2video", "-b:v", "8M", "-r", "25"], None),
    # "montage" : 1 s correcte, 1 s avec l'ordre des fields inversé, 1 s correcte,
    # le tout signalé top_field_first=1 : cas C.3
    "montage.m2v": (["-f", "lavfi", "-i", SRC50, "-filter_complex",
                     "[0]split=3[a][b][c];"
                     "[a]trim=0:1,tinterlace=mode=interleave_top[x];"
                     "[b]trim=1:2,setpts=PTS-STARTPTS,tinterlace=mode=interleave_bottom[y];"
                     "[c]trim=2:3,setpts=PTS-STARTPTS,tinterlace=mode=interleave_top[z];"
                     "[x][y][z]concat=n=3,setfield=tff",
                     "-c:v", "mpeg2video", "-b:v", "8M", *ILACE, "-r", "25"], None),
    # grille fixe de lignes fines + objet en mouvement : cas D
    "grid50.y4m": (["-f", "lavfi", "-i", GRID, "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=50",
                    "-filter_complex", "[0][1]overlay=x='mod(t*300,560)':y=200,format=yuv444p",
                    "-t", "2"], None),
    "grid.m2v": (["-i", "grid50.y4m", "-vf", "tinterlace=mode=interleave_top,setfield=tff",
                  "-c:v", "mpeg2video", "-b:v", "12M", *ILACE, "-r", "25"], None),
    # progressif 24 et 29.97 ips (frame_period), 4:2:2
    "prog24.m2v": (["-f", "lavfi", "-i", "testsrc2=size=352x288:rate=24", "-t", "1",
                    "-c:v", "mpeg2video", "-b:v", "4M"], None),
    "ntsc.m2v": (["-f", "lavfi", "-i", "testsrc2=size=720x480:rate=30000/1001", "-t", "1",
                  "-c:v", "mpeg2video", "-b:v", "4M"], None),
    "c422.m2v": (["-f", "lavfi", "-i", "testsrc2=size=720x576:rate=25", "-t", "0.5",
                  "-c:v", "mpeg2video", "-pix_fmt", "yuv422p", "-b:v", "8M"], None),
    # TS à deux programmes : programme 1 = PID 0x100 (352x288) + audio 0x102, programme 2 = PID 0x101 (720x576)
    "multi.ts": (["-f", "lavfi", "-i", "testsrc2=size=352x288:rate=25",
                  "-f", "lavfi", "-i", "testsrc=size=720x576:rate=25", "-f", "lavfi", "-i", "sine=f=440",
                  "-t", "1", "-map", "0:v", "-map", "1:v", "-map", "2:a", "-c:v", "mpeg2video",
                  "-c:a", "mp2", "-program", "title=Un:st=0:st=2", "-program", "title=Deux:st=1",
                  "-mpegts_start_pid", "0x100"], None),
}
# sources RGB brutes 50p, pour les mesures de PSNR
RAW = {
    "src50.rgb": ["-f", "lavfi", "-i", SRC50, "-t", "2"],
    "montage50.rgb": ["-f", "lavfi", "-i", SRC50, "-t", "3"],
    "grid50.rgb": ["-i", "grid50.y4m"],
}
# flux décodés : dossier -> (fichier, pid)
DECODED = {"inter_tff": ("inter_tff.m2v", None), "fake_prog_tff": ("fake_prog_tff.m2v", None),
           "fake_prog_bff": ("fake_prog_bff.m2v", None), "montage": ("montage.m2v", None),
           "grid": ("grid.m2v", None), "prog24": ("prog24.m2v", None), "ntsc": ("ntsc.m2v", None),
           "c422": ("c422.m2v", None), "multi_p1": ("multi.ts", "0x100"),
           "multi_p2": ("multi.ts", "0x101")}


def ffmpeg(args, cwd):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], cwd=cwd, check=True)


def make_all(dest=ROOT / "out" / "test", mpeg2dec=None, log=print):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for name, (args, _) in STREAMS.items():
        ffmpeg([*args, name], dest)
    for name, args in RAW.items():
        ffmpeg([*args, "-pix_fmt", "rgb24", "-f", "rawvideo", name], dest)
    for d, (src, pid) in DECODED.items():
        n, _ = decode(dest / src, dest / d, pid, mpeg2dec)
        log(f"{n} images dans {dest / d}")
    return dest


if __name__ == "__main__":
    make_all()
