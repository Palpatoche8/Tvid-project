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
    p.add_argument("--stats", action="store_true",
                   help="n'affiche rien : résume les flags par plages d'images, avec "
                        "le peigne et l'ordre des fields mesurés sur le contenu")
    g = p.add_argument_group("cadence (affichage écran)")
    g.add_argument("--fps", type=float,
                   help="force la cadence en images/s (prioritaire sur frame_period)")
    g.add_argument("--no-drop", action="store_true",
                   help="ne jamais sauter d'image en cas de retard (la vidéo ralentit)")
    g = p.add_argument_group("désentrelacement")
    g.add_argument("--deint", choices=["none", "bob", "adaptive"], default="bob",
                   help="désentrelaceur pour les images entrelacées (défaut bob)")
    g.add_argument("--bob", choices=["dup", "interp"], default="interp",
                   help="bob : duplication ou interpolation des lignes manquantes")
    g = p.add_argument_group("désentrelaceur adaptatif (--deint adaptive)")
    g.add_argument("--block-size", type=int, default=8,
                   help="taille des blocs en lignes/colonnes de field (défaut 8)")
    g.add_argument("--threshold", type=float, default=8.0,
                   help="seuil immobile/mouvement, en niveaux 0-255 (défaut 8)")
    g.add_argument("--metric", choices=["mad", "max"], default="mad",
                   help="mad : différence absolue moyenne du bloc ; max : différence max")
    g.add_argument("--motion-planes", choices=["y", "yuv"], default="y",
                   help="mesure du mouvement sur la luma seule ou sur Y+U+V")
    g.add_argument("--dilate", type=int, default=0,
                   help="étend le mouvement aux N blocs voisins (défaut 0)")
    g.add_argument("--show-mask", action="store_true",
                   help="teinte en rouge les zones traitées en bob")
    g = p.add_argument_group("forçage des flags MPEG-2 ('flags' = valeur du flux)")
    g.add_argument("--progressive-frame", choices=["flags", "0", "1", "detect"],
                   default="flags", help="detect : détection de peigne (B.6)")
    g.add_argument("--tff", choices=["flags", "0", "1", "detect"], default="flags",
                   help="top_field_first : ordre des fields ; detect : d'après le mouvement (B.6)")
    g.add_argument("--rff", choices=["flags", "0", "1"], default="flags",
                   help="repeat_first_field")
    g.add_argument("--heuristic", action="store_true",
                   help="flux mal signalé (B.6) : --progressive-frame detect --tff detect")
    g.add_argument("--comb-threshold", type=float, default=0.002,
                   help="fraction de blocs en peigne au-delà de laquelle l'image "
                        "est traitée comme entrelacée (défaut 0.002)")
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


def print_stats(frames, flags, args):
    """Résumé par plages d'images consécutives ayant les mêmes flags.

    comb  = fraction moyenne de blocs en peigne (0 = aucun effet de peigne),
    ordre = ordre des fields estimé sur le mouvement (T = top first, B = bottom first).
    """
    from tvid.heuristics import FieldOrderDetector, comb_fraction
    from tvid.pgm import read_pgm, split_planes
    det = FieldOrderDetector()
    rows = []
    for i, (path, fl) in enumerate(zip(frames, flags)):
        y, _, _ = split_planes(read_pgm(path), fl.width or None, fl.chroma_height or None)
        key = (fl.progressive_sequence, fl.progressive_frame, fl.top_field_first,
               fl.repeat_first_field, fl.frame_period, y.shape)
        rows.append((key, comb_fraction(y), "BT"[det.update(y)], fl.type))
    print("images      pseq pf tff rff frame_period taille     comb  ordre mesuré  types")
    start = 0
    for i in range(1, len(rows) + 1):
        if i == len(rows) or rows[i][0] != rows[start][0]:
            (pseq, pf, tff, rff, fp, shape), chunk = rows[start][0], rows[start:i]
            comb = sum(r[1] for r in chunk) / len(chunk)
            order = "".join(r[2] for r in chunk)
            order = order if len(order) <= 12 else order[:6] + "…" + order[-5:]
            types = "".join(r[3] for r in chunk)
            types = types if len(types) <= 16 else types[:15] + "…"
            print(f"{start:5d}-{i - 1:<5d} {pseq:4d} {pf:2d} {tff:3d} {rff:3d} {fp:12d} "
                  f"{shape[1]}x{shape[0]:<5d} {comb:5.3f} {order:13s} {types}")
            start = i


def main(argv=None):
    args = parse_args(argv)
    if args.heuristic:
        args.progressive_frame = args.tff = "detect"
    frames, flags = load_stream(args.input)
    if args.stats:
        return print_stats(frames, flags, args)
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
