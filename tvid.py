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
source = "defaut"
if flags[0]["fps"]:
    fps = flags[0]["fps"]
    source = "flags.log"
if args.fps:
    fps = args.fps
    source = "--fps"
# print(nb, "images,", len(flags), "lignes de flags,", round(fps, 3), "fps (" + source + ")")
# print("mode:", "screen" if args.screen else "ppm", "| deint:", args.deint, "| detect:", args.detect)
# if args.deint == "adaptive":
#     print("adaptive: seuil", args.threshold, "| block", args.block)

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
        late = time.time() - start - t
        # print(f"[{i}] skip, retard {late * 1000:.0f} ms")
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

    info = f"[{i}] {fl['type']} prog={progressive} tff={tff} rff={fl['repeat_first_field']}"

    # B.6
    if args.detect and progressive:
        score = comb_score(y)
        info += f" peigne={score:.2f}"
        # seuil calibre : CNN progressive >= 3.54, film CTV <= 3.35
        if score > 3.5:
            progressive = 0
            info += " -> entrelacee"

    img = frame_444(y, u, v)
    if args.deint == "none" or progressive:
        images = [(img, 3 if fl["repeat_first_field"] else 2)]
        info += f" | frame ({images[0][1]} fields)"
    else:
        order = [0, 1] if tff else [1, 0]
        images = []
        for p in order:
            if args.deint == "bob" or prev is None:
                images.append((bob(img, p), 1))
                info += f" | bob p={p}"
            else:
                out, moving, total = adaptive(img, prev, p, args.threshold, args.block)
                images.append((out, 1))
                info += f" | adaptive p={p} {100 * moving // total}% bob"
    prev = img
    # print(info)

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

# elapsed = time.time() - start
# print(count, "images,", skipped, "sautees,", round(elapsed, 2), "s,", round(count / elapsed, 1), "images/s")
# print("duree video:", round(t, 2), "s")
