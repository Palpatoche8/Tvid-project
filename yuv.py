import numpy as np


# A.3 lire un pgm de mpeg2dec : Y en haut, U et V côte à côte en dessous
def read_pgm(path):
    with open(path, "rb") as f:
        f.readline()
        w, h = map(int, f.readline().split())
        f.readline()
        img = np.frombuffer(f.read(), np.uint8).reshape(h, w)
    # 4:2:0 : hauteur du pgm = hauteur de Y + moitié pour U|V, donc Y = 2/3
    hy = h * 2 // 3
    y = img[:hy]
    u = img[hy:, :w // 2]
    v = img[hy:, w // 2:]
    return y, u, v

def to_rgb(img):
    y = img[:, :, 0] - 16
    u = img[:, :, 1] - 128
    v = img[:, :, 2] - 128
    r = 1.164 * y + 1.596 * v
    g = 1.164 * y - 0.392 * u - 0.813 * v
    b = 1.164 * y + 2.017 * u
    return np.clip(np.dstack([r, g, b]), 0, 255).astype(np.uint8)

def read_flags(path):
    flags = []
    for line in open(path):
        d = {}
        for item in line.split():
            k, val = item.split("=")
            if val.isdigit():
                d[k] = int(val)
            elif "." in val:
                d[k] = float(val)
            else:
                d[k] = val
        flags.append(d)
    return flags


# A.5 upscale la chroma en 4:4:4 (duplication)
def frame_444(y, u, v):
    # 1 pixel de chroma couvre 2x2 pixels de luma : doubler les lignes puis les colonnes
    u = np.repeat(u, 2, axis=0)
    u = np.repeat(u, 2, axis=1)
    v = np.repeat(v, 2, axis=0)
    v = np.repeat(v, 2, axis=1)
    return np.dstack([y, u, v]).astype(np.float32)