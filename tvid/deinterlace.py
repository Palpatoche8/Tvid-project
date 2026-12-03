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


def _block_metric(diff, block, metric):
    """Réduit une carte de différences (h x w) en une valeur par bloc.

    Les blocs incomplets en bord sont complétés en répétant le bord.
    """
    h, w = diff.shape
    hb, wb = -(-h // block), -(-w // block)            # division arrondie au-dessus
    d = np.pad(diff, ((0, hb * block - h), (0, wb * block - w)), mode="edge")
    d = d.reshape(hb, block, wb, block)
    return d.mean(axis=(1, 3)) if metric == "mad" else d.max(axis=(1, 3))


def _dilate(mask, radius):
    """Étend les blocs "en mouvement" à leurs voisins (radius blocs)."""
    if radius <= 0:
        return mask
    p = np.pad(mask, radius)
    out = np.zeros_like(mask)
    h, w = mask.shape
    for dy in range(2 * radius + 1):
        for dx in range(2 * radius + 1):
            out |= p[dy:dy + h, dx:dx + w]
    return out


class AdaptiveDeinterlacer:
    """Désentrelaceur adaptatif spatial par blocs (partie D).

    Pour chaque field courant F(t) de parité p :
      1. on le compare au field de MÊME parité précédent F(t-2) (mêmes lignes
         de l'image, donc comparables pixel à pixel, sans décalage) ;
      2. on découpe la différence en blocs block x block (en lignes de field,
         soit block x 2*block pixels dans l'image) et on calcule SAD moyen
         ("mad") ou max par bloc ;
      3. bloc > seuil -> "en mouvement" : lignes manquantes interpolées (bob) ;
         sinon "immobile" : lignes manquantes prises dans le field précédent
         F(t-1), de parité opposée (weave) -> pleine résolution verticale.
    Les lignes du field courant sont toujours recopiées telles quelles.
    Il faut appeler process()/push() pour CHAQUE field dans l'ordre temporel.
    """

    def __init__(self, block=8, threshold=8.0, metric="mad", planes="y",
                 dilate=0, bob_mode="interp"):
        self.block, self.threshold, self.metric = block, threshold, metric
        self.planes, self.dilate, self.bob_mode = planes, dilate, bob_mode
        self.last = {0: None, 1: None}          # dernier field vu de chaque parité

    def push(self, field, parity):
        """Mémorise un field sans produire d'image (images progressives)."""
        self.last[parity] = field

    def process(self, field, parity):
        """Renvoie (image h x w x 3, masque mouvement h/2 x w en lignes de field)."""
        same = self.last[parity]                # F(t-2) : même parité
        prev = self.last[1 - parity]            # F(t-1) : parité opposée
        bobbed = bob(field, parity, self.bob_mode)
        self.push(field, parity)
        if same is None or prev is None or same.shape != field.shape or prev.shape != field.shape:
            # début de flux (ou changement de résolution) : pas d'historique -> bob
            return bobbed, np.ones(field.shape[:2], bool)

        diff = np.abs(field - same)
        diff = diff[..., 0] if self.planes == "y" else diff.mean(axis=2)
        moving = _block_metric(diff, self.block, self.metric) > self.threshold
        moving = _dilate(moving, self.dilate)
        # masque bloc -> masque pixel (en lignes de field), rogné à la taille du field
        mask = np.repeat(np.repeat(moving, self.block, 0), self.block, 1)
        mask = mask[:field.shape[0], :field.shape[1]]

        out = np.empty_like(bobbed)
        out[parity::2] = field                  # lignes du field courant
        # lignes manquantes (parité opposée) : bob si mouvement, sinon weave.
        # La ligne manquante 2k+1-parity est entre les lignes de field k et
        # k+1 (top) ou k-1 et k (bottom) : on lui applique le masque de la
        # ligne de field k, l'erreur d'une ligne est négligeable à l'échelle d'un bloc.
        missing = 1 - parity
        out[missing::2] = np.where(mask[..., None], bobbed[missing::2], prev)
        return out, mask
