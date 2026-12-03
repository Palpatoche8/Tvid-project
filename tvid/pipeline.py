"""Enchaînement : pgm -> (désentrelacement) -> images yuv444 à afficher.

render() est un générateur : il produit des Output dans l'ordre d'affichage,
chacun avec sa durée en DEMI-périodes image (= durée d'un field), ce qui
permet de mélanger images progressives (2 demi-périodes, 3 avec
repeat_first_field) et fields désentrelacés (1 demi-période chacun).
"""
import os
from dataclasses import dataclass

import numpy as np

from .color import frame_to_444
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


def render(frames, flags, args):
    for i, path in enumerate(frames):
        fl = flags[i]
        y, u, v = split_planes(read_pgm(path), fl.width or None,
                               fl.chroma_height or None)
        yield Output(frame_to_444(y, u, v, args.chroma_upsampling), 2, i,
                     f"#{i} {fl.type}")
