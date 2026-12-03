"""Lancement de mpeg2dec depuis Python (Linux, macOS, Windows).

mpeg2dec est lancé en mode `-o pgmpipe` (tous les pgm concaténés sur stdout)
avec `-l flags.log`. On lit le flux image par image : on peut ainsi analyser
un long flux sans tout écrire sur disque, et ne garder que les N premiers pgm.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Emplacements essayés, dans l'ordre, si --mpeg2dec n'est pas donné
CANDIDATES = [
    ROOT / "build" / "mpeg2dec" / "src" / "mpeg2dec",          # scripts/build_mpeg2dec.sh (Linux/WSL)
    ROOT / "tools" / "bin" / "mpeg2dec.exe",                   # binaire Windows fourni
]


def find_mpeg2dec(explicit=None):
    """Chemin de mpeg2dec, ou None s'il est introuvable."""
    if explicit:
        return str(explicit)
    if os.environ.get("MPEG2DEC"):
        return os.environ["MPEG2DEC"]
    for c in CANDIDATES:
        if c.exists() and (os.name == "nt") == (c.suffix == ".exe"):
            return str(c)
    return shutil.which("mpeg2dec")


def _read_exact(f, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = f.read(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return bytes(buf)


def iter_pgm_pipe(f):
    """Itère sur les pgm concaténés (en-tête 'P5\\n<w> <h>\\n255\\n' + données)."""
    while True:
        magic = f.readline()
        if not magic:
            return
        if magic.strip() != b"P5":
            raise ValueError(f"flux pgm inattendu : {magic[:20]!r}")
        size = f.readline()
        maxval = f.readline()
        w, h = map(int, size.split())
        data = _read_exact(f, w * h)
        if data is None:
            return                               # dernière image tronquée (processus arrêté)
        yield magic + size + maxval, w, h, data


def decode(input_path, outdir, pid=None, mpeg2dec=None, keep_pgm=None,
           max_frames=None, on_frame=None):
    """Décode `input_path` (ES, ou TS avec `pid`) dans `outdir`.

    Écrit outdir/flags.log et outdir/N.pgm pour les `keep_pgm` premières images
    (None = toutes). `on_frame(index, img_uint8_2d)` est appelé pour chaque image
    (analyse au fil de l'eau). S'arrête après `max_frames` images si donné.
    Renvoie (nombre d'images lues, message de mpeg2dec sur stderr).
    """
    import numpy as np

    exe = find_mpeg2dec(mpeg2dec)
    if exe is None:
        raise FileNotFoundError("mpeg2dec introuvable (voir README, section Installation)")
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    for old in outdir.glob("*.pgm"):
        old.unlink()
    log = outdir / "flags.log"
    cmd = [exe, "-o", "pgmpipe", "-l", str(log)]
    if pid is not None:
        cmd += ["-t", str(pid)]
    cmd.append(str(Path(input_path).resolve()))
    # stderr dans un fichier temporaire et pas dans un tuyau : mpeg2dec y écrit
    # régulièrement sa progression ; un tuyau non lu finirait par se remplir et
    # bloquer mpeg2dec (surtout sous Windows où le tampon est petit).
    errfile = tempfile.TemporaryFile()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errfile)
    count = 0
    try:
        for header, w, h, data in iter_pgm_pipe(proc.stdout):
            if keep_pgm is None or count < keep_pgm:
                with open(outdir / f"{count}.pgm", "wb") as f:
                    f.write(header)
                    f.write(data)
            if on_frame:
                on_frame(count, np.frombuffer(data, np.uint8).reshape(h, w))
            count += 1
            if max_frames and count >= max_frames:
                break
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.communicate()
        errfile.seek(0)
        err = errfile.read()
        errfile.close()
    return count, err.decode("utf-8", "replace")


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(description="Décode un flux MPEG-2 en N.pgm + flags.log.")
    p.add_argument("input", help="fichier .m2v ou .ts")
    p.add_argument("outdir", help="dossier de sortie (ex. out/pendulum)")
    p.add_argument("pid", nargs="?", help="PID vidéo pour un .ts (ex. 0x1e1)")
    p.add_argument("--mpeg2dec", help="chemin de mpeg2dec(.exe)")
    p.add_argument("--max-frames", type=int, help="s'arrêter après N images")
    a = p.parse_args(argv)
    n, err = decode(a.input, a.outdir, a.pid, a.mpeg2dec, max_frames=a.max_frames)
    if n == 0:
        sys.stderr.write(err)
    print(f"{n} images dans {a.outdir}")
    return 0 if n else 1
