#!/usr/bin/env python3
"""tvid : joue une pile de pgm produite par mpeg2dec (voir README.md).

    python3 tvid.py <dossier_pgm> [--out ppm|screen] [options]
"""
import argparse
import os
import sys

from tvid.color import yuv_to_rgb
from tvid.output import PpmSink
from tvid.pipeline import load_stream, render


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input", help="dossier contenant N.pgm (+ flags.log)")
    p.add_argument("--out", choices=["ppm", "screen"], default="ppm")
    p.add_argument("--ppm-dir", help="dossier des .ppm (défaut <input>/ppm)")
    g = p.add_argument_group("conversion YUV -> RGB")
    g.add_argument("--yuv-matrix", choices=["bt601", "bt709"], default="bt601")
    g.add_argument("--full-range", action="store_true",
                   help="Y/U/V sur 0-255 (défaut : range limité 16-235/240)")
    g.add_argument("--chroma-upsampling", choices=["dup", "interp"], default="interp")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    frames, flags = load_stream(args.input)
    sink = PpmSink(args.ppm_dir or os.path.join(args.input, "ppm"))
    for out in render(frames, flags, args):
        sink.show(yuv_to_rgb(out.yuv, args.yuv_matrix, args.full_range), out.label)
    sink.close()


if __name__ == "__main__":
    sys.exit(main())
