"""Heuristiques pour les flux mal signalés (partie B.6).

Quand l'encodeur ment sur progressive_frame / progressive_sequence, on
regarde le contenu de l'image au lieu des flags :
  - comb_fraction    : l'image est-elle "en peigne" (deux instants mélangés) ?
  - FieldOrderDetector : quel field est le premier dans le temps ?
Tout se fait sur la luma uniquement.
"""
import numpy as np

from .color import resample_2x


def _block_means(a, block):
    """Moyenne de `a` (2D) par blocs block x block (bords incomplets ignorés)."""
    h = a.shape[0] // block * block
    w = a.shape[1] // block * block
    return a[:h, :w].reshape(h // block, block, w // block, block).mean(axis=(1, 3))


def comb_fraction(y, block=16, min_level=10.0, ratio=2.0):
    """Fraction des blocs de l'image qui présentent un effet de peigne.

    Pour chaque ligne r on compare :
      inter = |Y[r] - (Y[r-1] + Y[r+1]) / 2|  voisines de l'AUTRE field
      intra = |Y[r] - (Y[r-2] + Y[r+2]) / 2|  voisines du MÊME field
    Image progressive : les deux sont du même ordre (un contour horizontal
    donne autant de l'un que de l'autre). Image entrelacée avec mouvement :
    les deux fields ne se superposent plus, inter >> intra (dents de peigne).
    Un bloc est "peigné" si inter est assez fort (min_level, en niveaux de
    gris) ET nettement plus fort que intra (ratio).
    """
    y = y.astype(np.float32)
    inter = np.abs(y[2:-2] - 0.5 * (y[1:-3] + y[3:-1]))
    intra = np.abs(y[2:-2] - 0.5 * (y[:-4] + y[4:]))
    a = _block_means(inter, block)
    b = _block_means(intra, block)
    combed = (a > min_level) & (a > ratio * b)
    return float(combed.mean())


class FieldOrderDetector:
    """Devine l'ordre des fields à partir du mouvement.

    Avec l'image précédente (Tp, Bp) et la courante (T, B) :
      si top first   : ordre temporel Tp, Bp, T, B -> Bp et T sont voisins
                       (1 field d'écart), Tp et B sont à 3 fields d'écart ;
      si bottom first: ordre Bp, Tp, B, T          -> Tp et B sont voisins.
    Donc on compare cost_tff = |Bp - T| et cost_bff = |Tp - B| : le plus
    petit indique l'ordre. Les fields sont remis à pleine hauteur (bob) avec
    leur décalage de parité pour être comparables. Le score est lissé dans le
    temps (moyenne glissante) : sur une image fixe les deux coûts sont égaux
    et on garde la décision précédente.
    """

    def __init__(self, initial_tff=1, smoothing=0.8):
        self.prev = None
        self.score = 0.0                  # > 0 : top first ; < 0 : bottom first
        self.tff = initial_tff
        self.smoothing = smoothing

    def update(self, y):
        y = y[:, ::2].astype(np.float32)  # une colonne sur 2 : suffisant, 2x plus rapide
        top = resample_2x(y[0::2], 0, axis=0)
        bot = resample_2x(y[1::2], 1, axis=0)
        if self.prev is not None:
            ptop, pbot = self.prev
            cost_tff = np.abs(pbot - top).mean()
            cost_bff = np.abs(ptop - bot).mean()
            self.score = self.smoothing * self.score + (1 - self.smoothing) * (cost_bff - cost_tff)
            if abs(self.score) > 0.05:    # hystérésis : pas de bascule sur du bruit
                self.tff = int(self.score > 0)
        self.prev = (top, bot)
        return self.tff
