"""Lecture des .pgm produits par mpeg2dec (-o pgm) et extraction des plans Y, U, V.

Disposition écrite par tools/mpeg2dec/libvo/video_out_pgm.c :

    +-----------------+   largeur PGM = 2 * chroma_width
    |        Y        |   (= largeur luma en 4:2:0 / 4:2:2)
    |   h lignes      |
    +--------+--------+
    |   U    |   V    |   chroma_height lignes, U et V côte à côte
    +--------+--------+   (h/2 en 4:2:0, h en 4:2:2)

L'en-tête ne dit PAS où finit Y : hauteur PGM = h + chroma_height.
Sans autre info on suppose du 4:2:0 (h = 2/3 de la hauteur PGM) ;
flags.log (colonne chroma_height) permet de lever l'ambiguïté.
"""
import os
import re

import numpy as np

# Format exact de video_out_pgm.c : sprintf("P5\n%d %d\n255\n", ...)
HEADER = re.compile(rb"P5\n(\d+) (\d+)\n255\n")


def read_pgm(path):
    """Renvoie l'image PGM brute (tableau uint8 hauteur x largeur, lecture seule)."""
    with open(path, "rb") as f:
        data = f.read()
    m = HEADER.match(data)
    if not m:
        raise ValueError(f"{path}: en-tête inattendu {data[:20]!r}")
    w, h = int(m[1]), int(m[2])
    if len(data) != m.end() + w * h:
        raise ValueError(f"{path}: taille incohérente (fichier tronqué ?)")
    return np.frombuffer(data, np.uint8, offset=m.end()).reshape(h, w)


def split_planes(img, width=None, chroma_height=None):
    """Découpe l'image PGM en vues (pas de copie) Y, U, V.

    width         : largeur luma (flags.log) ; par défaut la largeur du PGM.
    chroma_height : hauteur chroma (flags.log) ; par défaut 4:2:0 supposé.
    """
    total_h, pgm_w = img.shape
    cw = pgm_w // 2
    if chroma_height is None:
        chroma_height = total_h // 3          # 4:2:0 : h + h/2 = total
    h = total_h - chroma_height
    w = width or pgm_w
    y = img[:h, :w]
    u = img[h:, :cw]                          # moitié gauche
    v = img[h:, cw:]                          # moitié droite
    return y, u, v


def list_frames(directory):
    """Liste N.pgm triés numériquement (10.pgm après 9.pgm, pas après 1.pgm)."""
    names = [n for n in os.listdir(directory) if re.fullmatch(r"\d+\.pgm", n)]
    names.sort(key=lambda n: int(n[:-4]))
    return [os.path.join(directory, n) for n in names]
