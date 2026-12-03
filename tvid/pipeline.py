"""Enchaînement : pgm -> (désentrelacement) -> images yuv444 à afficher.

render() est un générateur : il produit des Output dans l'ordre d'affichage,
chacun avec sa durée en DEMI-périodes image (= durée d'un field), ce qui
permet de mélanger images progressives (2 demi-périodes, 3 avec
repeat_first_field) et fields désentrelacés (1 demi-période chacun).
"""
import os
from dataclasses import dataclass

import numpy as np

from .color import field_to_444, frame_to_444
from .deinterlace import bob
from .heuristics import FieldOrderDetector, comb_fraction
from .flags import FrameFlags, read_flags_log
from .pgm import list_frames, read_pgm, split_planes


@dataclass
class Output:
    yuv: np.ndarray        # hauteur x largeur x 3, float32
    halfperiods: int       # durée d'affichage en demi-périodes
    frame: int             # numéro du pgm source
    label: str             # info pour la barre de titre / les logs


def load_stream(directory):
    """Liste des pgm + flags (flags.log si présent, sinon valeurs par défaut)."""
    frames = list_frames(directory)
    if not frames:
        raise SystemExit(f"aucun N.pgm dans {directory}")
    log = os.path.join(directory, "flags.log")
    flags = read_flags_log(log) if os.path.exists(log) else []
    if len(flags) < len(frames):          # pas de log ou log incomplet
        flags += [FrameFlags() for _ in range(len(frames) - len(flags))]
    return frames, flags


def _pick(cli_value, flag_value, detected=None):
    """'flags' = valeur du flux, 'detect' = heuristique, sinon '0' / '1' forcé."""
    if cli_value == "flags":
        return flag_value
    if cli_value == "detect":
        return detected
    return int(cli_value)


def resolve_flags(fl, args, y, detector):
    """Flags effectivement utilisés pour une image (flux, forcés ou détectés)."""
    detected_pf = detected_tff = None
    if args.progressive_frame == "detect":
        detected_pf = int(comb_fraction(y) <= args.comb_threshold)
    if args.tff == "detect":
        detected_tff = detector.update(y)
    pf = _pick(args.progressive_frame, fl.progressive_frame, detected_pf)
    tff = _pick(args.tff, fl.top_field_first, detected_tff)
    rff = _pick(args.rff, fl.repeat_first_field)
    # progressive_sequence n'a de sens que si l'image est traitée comme progressive
    pseq = fl.progressive_sequence if pf else 0
    return pf, tff, rff, pseq


def frame_halfperiods(tff, rff, pseq):
    """Durée d'une image affichée telle quelle, en demi-périodes (norme MPEG-2).

    progressive_sequence = 0 : rff répète le 1er field -> 3 fields au lieu de 2.
    progressive_sequence = 1 : rff (+tff) répète l'image : 1, 2 ou 3 images.
    """
    if pseq:
        return 2 * (1 + rff * (1 + tff))
    return 2 + rff


def field_order(tff, rff):
    """Parités des fields dans l'ordre d'affichage (0 = top, 1 = bottom)."""
    order = [0, 1] if tff else [1, 0]
    if rff:                          # repeat_first_field : le 1er field est ré-affiché
        order.append(order[0])
    return order


def render(frames, flags, args):
    detector = FieldOrderDetector(initial_tff=1)
    for i, path in enumerate(frames):
        fl = flags[i]
        y, u, v = split_planes(read_pgm(path), fl.width or None,
                               fl.chroma_height or None)
        pf, tff, rff, pseq = resolve_flags(fl, args, y, detector)
        label = f"#{i} {fl.type} pf={pf} tff={tff} rff={rff}"

        if args.deint == "none" or pf:
            # image progressive (ou pas de désentrelacement) : affichée telle quelle
            yield Output(frame_to_444(y, u, v, args.chroma_upsampling),
                         frame_halfperiods(tff, rff, pseq), i, label)
            continue

        # Image entrelacée : 2 (ou 3) sorties, une par field, dans l'ordre
        # donné par top_field_first, chacune affichée une demi-période.
        fields = {}
        for parity in field_order(tff, rff):
            if parity not in fields:
                fields[parity] = field_to_444(y, u, v, parity, args.chroma_upsampling)
            yield Output(bob(fields[parity], parity, args.bob), 1, i,
                         f"{label} {'TB'[parity]}")
