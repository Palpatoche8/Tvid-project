import argparse
import os
import time

from yuv import read_pgm, read_flags, frame_444, to_rgb


def save_ppm(path, rgb):
    h, w, _ = rgb.shape
    with open(path, "wb") as f:
        f.write(b"P6\n%d %d\n255\n" % (w, h))
        f.write(rgb.tobytes())


parser = argparse.ArgumentParser()
parser.add_argument("dir")  # dossier avec les N.pgm + flags.log
parser.add_argument("--screen", action="store_true")  # A.6 afficher au lieu d'ecrire des ppm
parser.add_argument("--fps", type=float)  # A.7 forcer la cadence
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

for i in range(nb):
    y, u, v = read_pgm(f"{args.dir}/{i}.pgm")
    fl = flags[i]

    # A.7 trop en retard : skip l'image sans la calculer
    if args.screen and time.time() - start > t + 2 * field_time:
        t += 2 * field_time
        skipped += 1
        continue

    img = frame_444(y, u, v)
    images = [(img, 2)]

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
