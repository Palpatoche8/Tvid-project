#!/usr/bin/env python3
"""tvid : joue une pile de pgm produite par mpeg2dec (voir README.md).

    python3 tvid.py <dossier_pgm> [--out ppm|screen] [options]
"""
import argparse
import os
import sys
import time

from tvid.color import yuv_to_rgb
from tvid.flags import choose_fps
from tvid.output import Clock, PpmSink, ScreenSink
from tvid.pipeline import load_stream, render


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", help="dossier contenant N.pgm (+ flags.log)")
    p.add_argument("--out", choices=["ppm", "screen"], default="ppm")
    p.add_argument("--ppm-dir", help="dossier des .ppm (défaut <input>/ppm)")
    g = p.add_argument_group("cadence (affichage écran)")
    g.add_argument("--fps", type=float,
                   help="force la cadence en images/s (prioritaire sur frame_period)")
    g.add_argument("--no-drop", action="store_true",
                   help="ne jamais sauter d'image en cas de retard (la vidéo ralentit)")
    g = p.add_argument_group("désentrelacement")
    g.add_argument("--deint", choices=["none", "bob"], default="bob",
                   help="désentrelaceur pour les images entrelacées (défaut bob)")
    g.add_argument("--bob", choices=["dup", "interp"], default="interp",
                   help="bob : duplication ou interpolation des lignes manquantes")
    g = p.add_argument_group("forçage des flags MPEG-2 ('flags' = valeur du flux)")
    g.add_argument("--progressive-frame", choices=["flags", "0", "1"], default="flags")
    g.add_argument("--tff", choices=["flags", "0", "1"], default="flags",
                   help="top_field_first : ordre des fields")
    g.add_argument("--rff", choices=["flags", "0", "1"], default="flags",
                   help="repeat_first_field")
    g = p.add_argument_group("conversion YUV -> RGB")
    g.add_argument("--yuv-matrix", choices=["bt601", "bt709"], default="bt601")
    g.add_argument("--full-range", action="store_true",
                   help="Y/U/V sur 0-255 (défaut : range limité 16-235/240)")
    g.add_argument("--chroma-upsampling", choices=["dup", "interp"], default="interp")
    return p.parse_args(argv)


def to_rgb(out, args):
    return yuv_to_rgb(out.yuv, args.yuv_matrix, args.full_range)


def play_ppm(stream, args):
    sink = PpmSink(args.ppm_dir or os.path.join(args.input, "ppm"))
    for out in stream:
        sink.show(to_rgb(out, args))
    sink.close()


def play_screen(stream, args, fps, first_size):
    # Les durées sont en demi-périodes : un field désentrelacé dure 1/(2*fps).
    clock = Clock(0.5 / fps)
    sink = ScreenSink(*first_size)
    shown = dropped = 0
    start = time.perf_counter()
    for out in stream:
        # Retard de plus d'une période image : on saute cette sortie
        # (on économise la conversion RGB et l'affichage) pour rattraper.
        if not args.no_drop and clock.late() > 2 * clock.halfperiod:
            dropped += 1
            clock.advance(out.halfperiods)
            continue
        rgb = to_rgb(out, args)
        clock.wait()
        if not sink.show(rgb, f"tvid {out.label}  ({fps:.3f} ips)"):
            break
        clock.advance(out.halfperiods)
        shown += 1
    sink.close()
    elapsed = time.perf_counter() - start
    print(f"{shown} images affichées, {dropped} sautées, "
          f"{elapsed:.2f} s ({shown / max(elapsed, 1e-9):.2f} affichages/s)")


def main(argv=None):
    args = parse_args(argv)
    frames, flags = load_stream(args.input)
    fps, source = choose_fps(args.fps, flags)
    print(f"{len(frames)} images, cadence {fps:.3f} ips ({source})")
    stream = render(frames, flags, args)
    if args.out == "ppm":
        play_ppm(stream, args)
    else:
        first = next(iter(render(frames[:1], flags[:1], args))).yuv.shape
        play_screen(stream, args, fps, (first[1], first[0]))


if __name__ == "__main__":
    sys.exit(main())
