"""Désentrelaceur bob (A.10).

Une image entrelacée contient 2 fields pris à 1/50 s (ou 1/60 s) d'écart :
    top field    = lignes paires   0, 2, 4, ...
    bottom field = lignes impaires 1, 3, 5, ...
Le bob affiche chaque field seul, étiré à la hauteur de l'image :
1 image entrelacée en entrée -> 2 images en sortie (une par field).
"""
from .color import field_to_444, frame_to_444, resample_2x


def deinterlace(y, u, v, fl, args):
    """Une image décodée -> liste des images à afficher.

    Chaque élément est (yuv444, durée en demi-périodes, nom) :
      image progressive : [(image entière, 2, "")]
      image entrelacée  : [(1er field étiré, 1, "bob top"),
                           (2e field étiré,  1, "bob bottom")]  (ou l'inverse)
    1 + 1 = 2 : les deux fields durent autant que l'image d'origine.
    """
    mode = args.chroma_upsampling

    # flags du flux, sauf si la ligne de commande les force
    progressive = fl.progressive_frame
    tff = fl.top_field_first
    if args.force_progressive is not None:
        progressive = args.force_progressive
    if args.force_tff is not None:
        tff = args.force_tff

    # MPEG-2 : on ne désentrelace que les images marquées entrelacées
    if args.deinterlace == "none" or progressive:
        return [(frame_to_444(y, u, v, mode), 2, "")]

    # bob : un field après l'autre, dans l'ordre d'affichage
    if tff:
        order = [0, 1]          # top puis bottom
    else:
        order = [1, 0]          # bottom puis top
    images = []
    for parity in order:
        name = "top" if parity == 0 else "bottom"
        images.append((bob(y, u, v, parity, mode), 1, "bob " + name))
    return images


def bob(y, u, v, parity, mode="interp"):
    """Field `parity` (0 = top, 1 = bottom) étiré à pleine hauteur -> yuv444.

    1. field_to_444 garde les lignes du field (Y, U et V) et met la chroma à
       la taille du field, à sa vraie position (0.25 top / 0.75 bottom).
    2. resample_2x double la hauteur. La ligne k du field est la ligne
       2k + parity de l'image, donc offset = parity :
         top    : lignes paires = lignes du field, impaires = interpolées
         bottom : lignes impaires = lignes du field, paires = interpolées
    Y et chroma sont étirées ensemble : elles restent alignées.
    """
    field = field_to_444(y, u, v, parity, mode)
    return resample_2x(field, parity, axis=0, mode=mode)
