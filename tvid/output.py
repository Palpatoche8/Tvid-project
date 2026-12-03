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


class Clock:
    """Horloge absolue : l'image n doit apparaître à t0 + n * durée.

    On ne fait PAS `sleep(période)` après chaque image : le temps de calcul
    s'ajouterait à chaque fois et la vidéo dériverait. On vise une date
    absolue ; si on est en retard, on n'attend pas (rattrapage), et le
    lecteur peut décider de sauter des images (voir `late()`).
    """

    def __init__(self, halfperiod):
        self.halfperiod = halfperiod          # durée d'un field, en secondes
        self.t0 = None
        self.ticks = 0                        # demi-périodes écoulées

    def deadline(self):
        if self.t0 is None:
            self.t0 = time.perf_counter()
        return self.t0 + self.ticks * self.halfperiod

    def late(self):
        """Retard (s) par rapport à la date de la prochaine image (<0 = en avance)."""
        return time.perf_counter() - self.deadline()

    def wait(self):
        """Dort jusqu'à la date de la prochaine image."""
        delay = self.deadline() - time.perf_counter()
        if delay > 0:
            time.sleep(delay)

    def advance(self, halfperiods):
        self.ticks += halfperiods


class ScreenSink:
    """Affichage pygame. q/Échap : quitter ; espace : pause."""

    def __init__(self, width, height):
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        import pygame                          # import ici : inutile en mode ppm
        self.pg = pygame
        pygame.display.init()                  # pas pygame.init() : pas besoin du son
        self.screen = pygame.display.set_mode((width, height))

    def show(self, rgb, caption=""):
        """Affiche l'image ; renvoie False si l'utilisateur veut quitter."""
        pg = self.pg
        h, w, _ = rgb.shape
        if (w, h) != self.screen.get_size():  # changement de résolution en cours de flux
            self.screen = pg.display.set_mode((w, h))
        surf = pg.image.frombuffer(np.ascontiguousarray(rgb).tobytes(), (w, h), "RGB")
        self.screen.blit(surf, (0, 0))
        pg.display.set_caption(caption)
        pg.display.flip()
        return self.poll()

    def poll(self, paused=False):
        pg = self.pg
        while True:
            for e in pg.event.get():
                if e.type == pg.QUIT or (e.type == pg.KEYDOWN and e.key in (pg.K_q, pg.K_ESCAPE)):
                    return False
                if e.type == pg.KEYDOWN and e.key == pg.K_SPACE:
                    paused = not paused
            if not paused:
                return True
            time.sleep(0.02)

    def close(self):
        self.pg.quit()
