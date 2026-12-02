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
