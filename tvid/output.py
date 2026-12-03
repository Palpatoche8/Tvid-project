"""Sorties : fichiers .ppm ou écran (pygame), et horloge de cadence."""
import os
import time

import numpy as np


def write_ppm(path, rgb):
    """PPM binaire (P6) : en-tête texte puis RGB 8 bits ligne par ligne."""
    h, w, _ = rgb.shape
    with open(path, "wb") as f:
        f.write(b"P6\n%d %d\n255\n" % (w, h))
        f.write(np.ascontiguousarray(rgb).tobytes())


class PpmSink:
    def __init__(self, directory):
        os.makedirs(directory, exist_ok=True)
        self.directory = directory
        self.count = 0

    def show(self, rgb, caption=""):
        write_ppm(os.path.join(self.directory, f"{self.count:05d}.ppm"), rgb)
        self.count += 1
        return True

    def close(self):
        print(f"{self.count} images écrites dans {self.directory}")
