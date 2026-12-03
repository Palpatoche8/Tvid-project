import argparse
import os
import time

from yuv import read_pgm, read_flags, frame_444, to_rgb
from deinterlace import bob, comb_score, adaptive


def save_ppm(path, rgb):
    h, w, _ = rgb.shape
    with open(path, "wb") as f:
        f.write(b"P6\n%d %d\n255\n" % (w, h))
        f.write(rgb.tobytes())


parser = argparse.ArgumentParser()
parser.add_argument("dir")  # dossier avec les N.pgm + flags.log
parser.add_argument("--screen", action="store_true")  # A.6 afficher au lieu d'ecrire des ppm
parser.add_argument("--fps", type=float)  # A.7 forcer la cadence
parser.add_argument("--deint", default="bob", choices=["none", "bob", "adaptive"])
parser.add_argument("--progressive", type=int)  # forcer progressive_frame
parser.add_argument("--tff", type=int)  # forcer top_field_first
parser.add_argument("--detect", action="store_true")  # B.6
parser.add_argument("--threshold", type=float, default=10)  # D.1 seuil de mouvement
parser.add_argument("--block", type=int, default=8)  # D.1 taille des zones
args = parser.parse_args()

nb = len([f for f in os.listdir(args.dir) if f.endswith(".pgm")])
flags = read_flags(args.dir + "/flags.log")

# A.9
fps = 25
if flags[0]["fps"]:
    fps = flags[0]["fps"]
if args.fps:
    fps = args.fps
print(nb, "images,", round(fps, 3), "fps")

if args.screen:
    import pygame
    screen = None
else:
    os.makedirs(args.dir + "/ppm", exist_ok=True)

start = time.time()

# duree d'un field
field_time = 1 / (2 * fps)
# date de la prochaine image
t = 0

count = 0
skipped = 0
prev = None

for i in range(nb):
    y, u, v = read_pgm(f"{args.dir}/{i}.pgm")
    fl = flags[i]

    # A.7 trop en retard : skip l'image sans la calculer
    if args.screen and time.time() - start > t + 2 * field_time:
        t += 2 * field_time
        skipped += 1
        prev = None
        continue

    progressive = fl["progressive_frame"]
    tff = fl["top_field_first"]
    if args.progressive is not None:
        progressive = args.progressive
    if args.tff is not None:
        tff = args.tff

    # B.6
    # seuil calibre : CNN progressive >= 3.54, film CTV <= 3.35
    if args.detect and progressive and comb_score(y) > 3.5:
        progressive = 0

    img = frame_444(y, u, v)
    if args.deint == "none" or progressive:
        images = [(img, 3 if fl["repeat_first_field"] else 2)]
    else:
        order = [0, 1] if tff else [1, 0]
        images = []
        for p in order:
            if args.deint == "bob" or prev is None:
                images.append((bob(img, p), 1))
            else:
                images.append((adaptive(img, prev, p, args.threshold, args.block), 1))
    prev = img

    for img, n in images:
        rgb = to_rgb(img)
        if args.screen:
            delay = start + t - time.time()
            if delay > 0:
                time.sleep(delay)
            h, w, _ = rgb.shape
            if screen is None:
                screen = pygame.display.set_mode((w, h))
            screen.blit(pygame.image.frombuffer(rgb.tobytes(), (w, h), "RGB"), (0, 0))
            pygame.display.flip()
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    exit()
        else:
            save_ppm(f"{args.dir}/ppm/{count:05d}.ppm", rgb)
        count += 1
        t += n * field_time

print(count, "images,", skipped, "sautees")
