import numpy as np


# A.10 bob : garder les lignes du field, interpoler les autres
def bob(img, parity):
    out = img.copy()
    h = img.shape[0]
    # lignes de l'autre field = moyenne de la ligne du dessus et du dessous
    for r in range(1 - parity, h, 2):
        above = img[r - 1] if r > 0 else img[r + 1]
        below = img[r + 1] if r < h - 1 else img[r - 1]
        out[r] = (above + below) / 2
    return out


# B.6 peigne avec chaque ligne loin de la moyenne de ses 2 voisines
def comb_score(y):
    y = y.astype(np.float32)
    line = y[1:-1]
    above = y[:-2]
    below = y[2:]
    return abs(line - (above + below) / 2).mean()


# D.1 adaptatif bob si la zone bouge, otherwise image d'origine
def adaptive(img, prev, parity, seuil, block):
    out = bob(img, parity)
    diff = abs(img[:, :, 0] - prev[:, :, 0])
    h, w = diff.shape
    moving = 0
    total = 0
    for r in range(0, h, block):
        for c in range(0, w, block):
            total += 1
            if diff[r:r + block, c:c + block].mean() < seuil:
                out[r:r + block, c:c + block] = img[r:r + block, c:c + block]
            else:
                moving += 1
    # renvoyer aussi les zones en bob pour les logs
    return out, moving, total
