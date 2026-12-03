"""Désentrelaceurs. Ils travaillent sur des fields yuv444 (h/2 x w x 3)
produits par color.field_to_444 et renvoient une image h x w x 3.

Rappel parité : parity 0 = top field = lignes image paires (0, 2, 4...),
parity 1 = bottom field = lignes image impaires (1, 3, 5...).
"""
import numpy as np

from .color import resample_2x


def bob(field, parity, mode="interp"):
    """Bob : un field -> une image pleine hauteur.

    La ligne k du field est la ligne image 2k + parity : le bottom field est
    décalé d'une ligne image (une demi-ligne de field) vers le bas. Il faut
    donc reconstruire avec offset = parity, sinon le bottom field est affiché
    une ligne trop haut et l'image "tremble" verticalement à chaque field.
      mode "dup"    : chaque ligne du field est doublée
      mode "interp" : les lignes manquantes = moyenne des deux voisines
    Dans les deux cas les lignes du field courant sont recopiées telles quelles.
    """
    return resample_2x(field, parity, axis=0, mode=mode)
