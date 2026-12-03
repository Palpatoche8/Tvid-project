#!/usr/bin/env python3
"""PSNR moyen d'un dossier de .ppm par rapport à une source RGB brute 50p.

    python3 scripts/psnr.py <dossier_ppm> <source.rgb> [--from 20 --to 40]

Si le dossier contient une sortie par field (bob, adaptatif : 2x plus de
ppm que d'images), la sortie k est comparée à la source k ; sinon (une
sortie par image) la sortie k//2 est comparée à la source k.
"""
import argparse
import os

import numpy as np


def read_ppm(path):
    data = open(path, "rb").read()
    _, w, h, _ = data.split(maxsplit=4)[:4]
    w, h = int(w), int(h)
    return np.frombuffer(data[-w * h * 3:], np.uint8).reshape(h, w, 3).astype(float)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("ppm_dir"); p.add_argument("source")
    p.add_argument("--from", dest="start", type=int, default=20)
    p.add_argument("--to", dest="stop", type=int, default=40)
    a = p.parse_args()
    files = sorted(f for f in os.listdir(a.ppm_dir) if f.endswith(".ppm"))
    first = read_ppm(os.path.join(a.ppm_dir, files[0]))
    src = np.fromfile(a.source, np.uint8).reshape(-1, *first.shape)
    per_field = len(files) > len(src) * 3 // 4
    vals = []
    for k in range(a.start, a.stop):
        out = read_ppm(os.path.join(a.ppm_dir, files[k if per_field else k // 2]))
        mse = ((out - src[k]) ** 2).mean()
        vals.append(10 * np.log10(255 ** 2 / mse))
    print(f"{a.ppm_dir}: PSNR moyen {np.mean(vals):.2f} dB (sources {a.start}-{a.stop - 1})")


if __name__ == "__main__":
    main()
