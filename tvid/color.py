"""Suréchantillonnage chroma (4:2:0 -> 4:4:4) et conversion YUV -> RGB.

Tout le pipeline travaille sur des images "yuv444" : tableau float32
hauteur x largeur x 3 (Y, U, V à la même résolution).
"""
import numpy as np

# (Kr, Kb) des deux matrices usuelles ; Kg = 1 - Kr - Kb
MATRICES = {"bt601": (0.299, 0.114), "bt709": (0.2126, 0.0722)}


def resample_2x(a, offset, axis, mode="interp"):
    """Double la taille de `a` le long de `axis`.

    Convention : l'échantillon k de `a` est situé à la position 2*k + offset
    dans la grille de sortie. On calcule chaque ligne/colonne de sortie r
    à partir de cette position :
      - "dup"    : copie de l'échantillon (r - int(offset)) // 2
                   (duplication pure, ignore le décalage sous-pixel) ;
      - "interp" : interpolation linéaire entre les 2 échantillons qui
                   encadrent la position r (respecte le décalage exact).
    La même fonction sert pour la chroma (offset 0, 0.25, 0.5, 0.75)
    et pour le bob (offset = parité du field, 0 ou 1).
    """
    n = a.shape[axis]
    r = np.arange(2 * n)
    if mode == "dup":
        idx = np.clip((r - int(offset)) // 2, 0, n - 1)
        return np.take(a, idx, axis=axis)
    t = (r - offset) / 2.0                 # position de r en indices de `a`
    i0 = np.floor(t).astype(np.intp)
    w = (t - i0).astype(np.float32)        # poids de l'échantillon suivant
    i1 = np.clip(i0 + 1, 0, n - 1)         # bords : on répète le dernier
    i0 = np.clip(i0, 0, n - 1)
    shape = [1] * a.ndim
    shape[axis] = -1
    w = w.reshape(shape)
    a0 = np.take(a, i0, axis=axis)
    return a0 + w * (np.take(a, i1, axis=axis) - a0)


def _chroma_to_444(c, luma_shape, v_offset, mode):
    c = c.astype(np.float32)
    if c.shape[0] < luma_shape[0]:          # 4:2:0 : chroma sous-échantillonnée en vertical
        c = resample_2x(c, v_offset, axis=0, mode=mode)
    if c.shape[1] < luma_shape[1]:          # 4:2:0 et 4:2:2 : en horizontal
        # MPEG-2 : chroma co-située horizontalement avec les colonnes paires de luma
        c = resample_2x(c, 0.0, axis=1, mode=mode)
    return c


def frame_to_444(y, u, v, mode="interp"):
    """Image progressive -> yuv444.

    En 4:2:0 progressif, la ligne chroma k est à mi-chemin entre les lignes
    luma 2k et 2k+1 : position 2k + 0.5 -> offset 0.5.
    (Sur une image entrelacée affichée sans désentrelacer, cela mélange la
    chroma des deux fields : c'est voulu, c'est l'image telle qu'elle est.)
    """
    return np.dstack([y.astype(np.float32),
                      _chroma_to_444(u, y.shape, 0.5, mode),
                      _chroma_to_444(v, y.shape, 0.5, mode)])


def field_to_444(y, u, v, parity, mode="interp"):
    """Extrait un field (parity 0 = top = lignes paires, 1 = bottom) -> yuv444
    à la hauteur du field (h/2 lignes).

    En 4:2:0 entrelacé, la chroma est elle aussi entrelacée : la ligne chroma
    paire appartient au top field, la ligne impaire au bottom field.
    Donc le field `parity` = lignes parity::2 de Y ET de U, V.

    Position verticale de la chroma DANS le field (norme MPEG-2, 4:2:0 entrelacé) :
      top field    : chroma en ligne image 0.5, 4.5, ...  -> ligne field 0.25 + 2k
      bottom field : chroma en ligne image 2.5, 6.5, ...  -> ligne field 0.75 + 2k
    (ligne field = (ligne image - parity) / 2). Ignorer ce décalage décale la
    couleur d'un quart de ligne différemment selon le field : en bob, ça
    "sautille" verticalement sur les contours colorés.
    """
    yf = y[parity::2]
    # même découpage pour la chroma (en 4:2:2 aussi : une ligne chroma par ligne luma)
    uf, vf = u[parity::2], v[parity::2]
    off = 0.25 if parity == 0 else 0.75
    return np.dstack([yf.astype(np.float32),
                      _chroma_to_444(uf, yf.shape, off, mode),
                      _chroma_to_444(vf, yf.shape, off, mode)])


def yuv_to_rgb(yuv, matrix="bt601", full_range=False):
    """yuv444 float32 -> RGB uint8 (hauteur x largeur x 3).

    Range limité (défaut MPEG-2) : Y dans [16, 235], U/V dans [16, 240].
    """
    kr, kb = MATRICES[matrix]
    kg = 1.0 - kr - kb
    y = yuv[..., 0]
    cb = yuv[..., 1] - 128.0
    cr = yuv[..., 2] - 128.0
    if not full_range:
        y = (y - 16.0) * (255.0 / 219.0)
        cb = cb * (255.0 / 224.0)
        cr = cr * (255.0 / 224.0)
    r = y + 2.0 * (1.0 - kr) * cr
    b = y + 2.0 * (1.0 - kb) * cb
    g = y - (2.0 * kb * (1.0 - kb) / kg) * cb - (2.0 * kr * (1.0 - kr) / kg) * cr
    rgb = np.dstack([r, g, b])
    return np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
