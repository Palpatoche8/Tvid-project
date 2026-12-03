#!/usr/bin/env python3
"""Vérification complète du projet, question par question. Écrit out/verif.txt.

    python scripts/verif.py                      # tout (Windows PowerShell, Linux, macOS)
    python scripts/verif.py --skip-synthetic     # seulement les vrais flux de videos/
    python scripts/verif.py --max-frames 3000    # limiter l'analyse des longs flux

Partie 1 : environnement (Python, numpy, pygame, ffmpeg, mpeg2dec, vidéos trouvées).
Partie 2 : tests automatiques sur des flux synthétiques (ffmpeg) -> OK / ECHEC.
Partie 3 : vrais flux de videos/ : PID, programmes, flags, frame_period,
           progressive_sequence, peigne et ordre des fields mesurés,
           vérification croisée avec ffprobe.
Partie 4 : ce qui reste à vérifier à l'œil, avec les commandes (PID remplis).
Aucune commande shell : uniquement Python + ffmpeg/ffprobe + mpeg2dec.
"""
import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402

from tvid.analysis import Analyzer, summarize  # noqa: E402
from tvid.decode import decode, find_mpeg2dec  # noqa: E402
from tvid.flags import choose_fps, read_flags_log  # noqa: E402
from tvid.pgm import list_frames, read_pgm, split_planes  # noqa: E402

TVID = [sys.executable, str(ROOT / "tvid.py")]


# --------------------------------------------------------------------------- rapport

class Report:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(path, "w", encoding="utf-8")
        self.path = path
        self.status = Counter()
        self.failures = []

    def __call__(self, text=""):
        for line in str(text).splitlines() or [""]:
            try:
                print(line)
            except UnicodeEncodeError:           # console Windows en cp1252
                print(line.encode("ascii", "replace").decode())
            self.f.write(line + "\n")
        self.f.flush()

    def section(self, title):
        self("")
        self("=" * 78)
        self(title)
        self("=" * 78)

    def check(self, qid, title, fn):
        """fn() -> (ok: bool | None, détail: str). None = non fait (outil manquant)."""
        t = time.perf_counter()
        try:
            ok, detail = fn()
        except Exception as e:                   # noqa: BLE001
            ok, detail = False, f"ERREUR {type(e).__name__}: {e}\n" + traceback.format_exc(limit=3)
        tag = {True: "OK", False: "ECHEC", None: "NON FAIT"}[ok]
        self.status[tag] += 1
        if ok is False:
            self.failures.append(f"{qid} {title}")
        self(f"[{tag:8s}] {qid:5s} {title}  ({time.perf_counter() - t:.1f} s)")
        for line in str(detail).splitlines():
            self(f"           {line}")


def run(cmd, env=None, cwd=None, timeout=600):
    # sous Windows, un Python enfant dont la sortie est redirigée écrit en cp1252 :
    # on force l'UTF-8 pour pouvoir relire ses messages accentués
    env = dict(env or os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env, cwd=cwd, timeout=timeout)
    return p.returncode, p.stdout + p.stderr


def tool_version(cmd):
    try:
        rc, out = run(cmd, timeout=30)
        return out.strip().splitlines()[0] if out.strip() else f"(code {rc})"
    except (OSError, subprocess.SubprocessError) as e:
        return f"introuvable ({e.__class__.__name__})"


# --------------------------------------------------------------------------- ffprobe

def ffprobe_json(args, path):
    rc, out = run(["ffprobe", "-v", "error", *args, "-of", "json", str(path)])
    if rc != 0:
        raise RuntimeError(out[-500:])
    return json.loads(out)


def ffprobe_frame_flags(path, select, max_frames):
    """Flags image par image vus par ffprobe (vérification croisée indépendante)."""
    d = ffprobe_json(["-select_streams", select, "-read_intervals", f"%+#{max_frames}",
                      "-show_entries", "frame=interlaced_frame,top_field_first,repeat_pict"], path)
    c = Counter((f.get("interlaced_frame"), f.get("top_field_first"), f.get("repeat_pict"))
                for f in d.get("frames", []))
    return sum(c.values()), c


def describe_streams(path):
    d = ffprobe_json(["-show_programs", "-show_streams"], path)
    return d.get("programs", []), d.get("streams", [])


# --------------------------------------------------------------------------- utilitaires

def read_ppm(path):
    data = Path(path).read_bytes()
    m = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", data)
    w, h = int(m[1]), int(m[2])
    return np.frombuffer(data[-w * h * 3:], np.uint8).reshape(h, w, 3).astype(np.float64)


def psnr(a, b):
    mse = ((a - b) ** 2).mean()
    return 99.0 if mse == 0 else 10 * np.log10(255 ** 2 / mse)


def psnr_dir(ppm_dir, src_rgb, rows=None, start=20, stop=40):
    """PSNR moyen d'une sortie tvid vs la source 50p (1 sortie par field ou par image)."""
    files = sorted(Path(ppm_dir).glob("*.ppm"))
    first = read_ppm(files[0])
    src = np.fromfile(src_rgb, np.uint8).reshape(-1, *first.shape)
    per_field = len(files) > len(src) * 3 // 4
    vals = []
    for k in range(start, stop):
        out = read_ppm(files[k if per_field else k // 2])
        ref = src[k].astype(np.float64)
        if rows:
            out, ref = out[rows[0]:rows[1]], ref[rows[0]:rows[1]]
        vals.append(psnr(out, ref))
    return float(np.mean(vals))


def tvid(args, env=None):
    rc, out = run([*TVID, *map(str, args)], env=env)
    if rc != 0:
        raise RuntimeError(f"tvid.py {' '.join(map(str, args))} -> code {rc}\n{out[-800:]}")
    return out


def flags_of(d):
    return read_flags_log(Path(d) / "flags.log")


# --------------------------------------------------------------------------- partie 2

def synthetic_checks(rep, mpeg2dec, work):
    from make_test_streams import make_all
    from tvid.pipeline import field_order, frame_halfperiods

    t = work / "test"
    rep("Génération des flux de test (ffmpeg) et décodage (mpeg2dec)...")
    make_all(t, mpeg2dec, log=rep)
    o = work / "sorties"
    dummy = dict(os.environ, SDL_VIDEODRIVER="dummy")

    def a2():
        n = len(list_frames(t / "inter_tff"))
        lines = len(flags_of(t / "inter_tff"))
        return n > 0 and lines >= n, f"{n} pgm (N.pgm, tri numérique), {lines} lignes dans flags.log"
    rep.check("A.2", "mpeg2dec convertit un flux en pile de pgm", a2)

    def a3():
        hdr = (t / "inter_tff" / "0.pgm").read_bytes()[:16]
        hdr422 = (t / "c422" / "0.pgm").read_bytes()[:16]
        run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(t / "inter_tff.m2v"), "-frames:v", "1",
             "-f", "rawvideo", "-pix_fmt", "yuv420p", str(o / "ref.yuv")])
        raw = np.fromfile(o / "ref.yuv", np.uint8)
        w, h = 720, 576
        ref = [raw[:w * h].reshape(h, w), raw[w * h:w * h * 5 // 4].reshape(h // 2, w // 2),
               raw[w * h * 5 // 4:].reshape(h // 2, w // 2)]
        mine = split_planes(read_pgm(t / "inter_tff" / "0.pgm"))
        diffs = [int(np.abs(a.astype(int) - b).max()) for a, b in zip(mine, ref)]
        ok = hdr.startswith(b"P5\n720 864\n255\n") and hdr422.startswith(b"P5\n720 1152\n255\n") \
            and max(diffs) <= 2
        return ok, (f"en-tête 4:2:0 {hdr[:15]!r} (720x576 + chroma 288 lignes), "
                    f"4:2:2 {hdr422[:16]!r}\n"
                    f"plans Y,U,V vs ffmpeg yuv420p : écart max {diffs} (U à gauche, V à droite)")
    rep.check("A.3", "structure du pgm : Y puis U|V, 8 bits, 4:2:0 / 4:2:2", a3)

    def a4():
        fi = Counter((f.progressive_frame, f.top_field_first, f.repeat_first_field)
                     for f in flags_of(t / "inter_tff"))
        fp = Counter((f.progressive_frame, f.progressive_sequence) for f in flags_of(t / "prog24"))
        ok = set(fi) == {(0, 1, 0)} and set(fp) == {(1, 1)}
        return ok, f"entrelacé tff : (pf,tff,rff) {dict(fi)} ; progressif : (pf,pseq) {dict(fp)}"
    rep.check("A.4", "flags progressive_frame / top_field_first / repeat_first_field loggés", a4)

    def a5():
        tvid([t / "prog24", "--deint", "none", "--ppm-dir", o / "a5_601"])
        tvid([t / "prog24", "--deint", "none", "--yuv-matrix", "bt709", "--ppm-dir", o / "a5_709"])
        run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(t / "prog24.m2v"), "-frames:v", "1",
             "-pix_fmt", "rgb24", "-f", "rawvideo", str(o / "ref.rgb")])
        ref = np.fromfile(o / "ref.rgb", np.uint8).reshape(288, 352, 3).astype(np.float64)
        p601 = psnr(read_ppm(o / "a5_601" / "00000.ppm"), ref)
        p709 = psnr(read_ppm(o / "a5_709" / "00000.ppm"), ref)
        n = len(list((o / "a5_601").glob("*.ppm")))
        return n == 22 and p601 > 25 and p601 > p709, \
            f"{n} ppm ; PSNR vs conversion ffmpeg : BT.601 {p601:.1f} dB, BT.709 {p709:.1f} dB"
    rep.check("A.5", "conversion YUV -> RGB en ppm", a5)

    def a6():
        out = tvid([t / "inter_tff", "--deint", "none", "--out", "screen"], env=dummy)
        return "affichées" in out, out.strip().splitlines()[-1] + "  (pilote SDL dummy)"
    rep.check("A.6", "rendu écran (pygame)", a6)

    def a7():
        out = tvid([t / "prog24", "--deint", "none", "--out", "screen", "--fps", "10"], env=dummy)
        m = re.search(r"(\d+) images affichées, (\d+) sautées, ([\d.]+) s", out)
        shown, el = int(m[1]), float(m[3])
        expected = (shown - 1) / 10
        return abs(el - expected) < 0.3, f"--fps 10 : {shown} images en {el:.2f} s (attendu ~{expected:.2f} s)"
    rep.check("A.7", "cadence forcée en ligne de commande", a7)

    def a8():
        got = {d: flags_of(t / d)[0].frame_period for d in ("prog24", "inter_tff", "ntsc")}
        want = {"prog24": 1125000, "inter_tff": 1080000, "ntsc": 900900}
        return got == want, ", ".join(f"{d}: frame_period={v} -> {27e6 / v:.3f} ips"
                                      for d, v in got.items())
    rep.check("A.8", "frame_period remonté du sequence header (27e6 / ips)", a8)

    def a9():
        fl = flags_of(t / "prog24")
        r = [choose_fps(None, fl), choose_fps(12, fl), choose_fps(None, [])]
        ok = abs(r[0][0] - 24) < 1e-6 and r[1][0] == 12 and r[2][0] == 25
        return ok, " | ".join(f"{v:.3f} ips ({s})" for v, s in r)
    rep.check("A.9", "priorité cadence : CLI > frame_period > 25 ips", a9)

    def a10():
        runs = {"bob interp": ["--bob", "interp"], "bob dup": ["--bob", "dup"],
                "sans désentrelacement": ["--deint", "none"], "ordre inversé": ["--tff", "0"]}
        res = {}
        for name, extra in runs.items():
            d = o / ("a10_" + name.replace(" ", "_"))
            tvid([t / "inter_tff", "--ppm-dir", d, *extra])
            res[name] = (len(list(d.glob("*.ppm"))), psnr_dir(d, t / "src50.rgb"))
        p = {k: v[1] for k, v in res.items()}
        ok = res["bob interp"][0] == 96 and p["bob interp"] >= p["bob dup"] \
            > p["sans désentrelacement"] > p["ordre inversé"]
        return ok, "\n".join(f"{k:22s} {n:3d} sorties  {v:.2f} dB vs source 50p" for k, (n, v) in res.items())
    rep.check("A.10", "bob : 2 sorties par image, ordre tff, parité", a10)

    def b1():
        progs, streams = describe_streams(t / "multi.ts")
        p = {pr["program_num"]: [s["id"] for s in pr["streams"]] for pr in progs}
        v = [s["id"] for s in streams if s["codec_type"] == "video"]
        return p == {1: ["0x100", "0x102"], 2: ["0x101"]} and v == ["0x100", "0x101"], \
            f"programmes {p} ; PID vidéo {v}"
    rep.check("B.1", "trouver programmes et PID vidéo avec ffprobe (TS de test)", b1)

    def b2():
        s1 = split_planes(read_pgm(list_frames(t / "multi_p1")[0]))[0].shape
        s2 = split_planes(read_pgm(list_frames(t / "multi_p2")[0]))[0].shape
        return s1 == (288, 352) and s2 == (576, 720), f"-t 0x100 -> {s1[1]}x{s1[0]}, -t 0x101 -> {s2[1]}x{s2[0]}"
    rep.check("B.2", "démultiplexage d'un PID de TS par mpeg2dec -t", b2)

    def b4():
        fl = flags_of(t / "fake_prog_tff")
        an = Analyzer()
        for p in list_frames(t / "fake_prog_tff"):
            an.add(split_planes(read_pgm(p))[0])
        pf = Counter(f.progressive_frame for f in fl)
        combed = sum(c > an.comb_threshold for c in an.comb)
        return pf == {1: len(fl)} and combed > len(fl) // 2, \
            f"flags : progressive_frame=1 sur {pf[1]} images ; peigne mesuré sur {combed}/{len(an.comb)}"
    rep.check("B.3-4", "détecter un contenu entrelacé déclaré progressif (--stats)", b4)

    def b5():
        ps = Counter(f.progressive_sequence for f in flags_of(t / "fake_prog_tff"))
        pi = Counter(f.progressive_sequence for f in flags_of(t / "inter_tff"))
        return ps == {1: sum(ps.values())} and pi == {0: sum(pi.values())}, \
            f"flux 'à la cnn' : progressive_sequence {dict(ps)} ; flux entrelacé correct : {dict(pi)}"
    rep.check("B.5", "progressive_sequence loggé", b5)

    def b6():
        lines, ok = [], True
        for d, best in (("fake_prog_tff", "1"), ("fake_prog_bff", "0")):
            res = {}
            for name, extra in {"flags du flux": [], "forcé tff=1": ["--progressive-frame", "0", "--tff", "1"],
                                "forcé tff=0": ["--progressive-frame", "0", "--tff", "0"],
                                "--heuristic": ["--heuristic"]}.items():
                od = o / f"b6_{d}_{name.replace(' ', '_').replace('=', '').replace('-', '')}"
                tvid([t / d, "--ppm-dir", od, *extra])
                res[name] = psnr_dir(od, t / "src50.rgb")
            ok &= abs(res["--heuristic"] - res[f"forcé tff={best}"]) < 0.3 \
                and res["--heuristic"] > res["flags du flux"] + 0.5
            lines.append(f"{d}: " + ", ".join(f"{k} {v:.2f} dB" for k, v in res.items()))
        return ok, "\n".join(lines)
    rep.check("B.6", "heuristique : retrouve désentrelacement et ordre des fields", b6)

    def c3():
        fl = flags_of(t / "montage")
        an = Analyzer()
        for p in list_frames(t / "montage"):
            an.add(split_planes(read_pgm(p))[0])
        bad = [i for i, f in enumerate(fl[:len(an.order)]) if an.order[i] != "BT"[f.top_field_first]]
        ok = len(bad) >= 15 and min(bad) >= 20 and max(bad) <= 56
        return ok, (f"segment inversé réel : images 25-49 ; contradiction ordre mesuré / tff "
                    f"détectée sur {len(bad)} images ({min(bad) if bad else '-'}-{max(bad) if bad else '-'}),"
                    f" retard ~4 images dû au lissage")
    rep.check("C.3", "repérer un passage aux fields inversés (montage) avec --stats", c3)

    def c6():
        r = (field_order(1, 1), field_order(0, 1), frame_halfperiods(1, 1, 0),
             frame_halfperiods(0, 1, 1), frame_halfperiods(1, 1, 1))
        ok = r == ([0, 1, 0], [1, 0, 1], 3, 4, 6)
        return ok, (f"bob avec rff : tff -> fields {r[0]}, bff -> {r[1]} ; durée image entrelacée rff = "
                    f"{r[2]} demi-périodes ; progressive_sequence rff -> {r[3]} (x2) / {r[4]} (x3)\n"
                    "(pas de flux rff synthétique : ffmpeg ne sait pas produire de pulldown 'soft')")
    rep.check("C.6", "repeat_first_field pris en compte (durées, field répété)", c6)

    def d1():
        res = {}
        for name, extra in {"bob": [], "adaptatif": ["--deint", "adaptive"]}.items():
            od = o / f"d1_{name}"
            tvid([t / "grid", "--ppm-dir", od, *extra])
            res[name] = (psnr_dir(od, t / "grid50.rgb", stop=60),
                         psnr_dir(od, t / "grid50.rgb", rows=(190, 330), stop=60),
                         psnr_dir(od, t / "grid50.rgb", rows=(340, 576), stop=60))
        tvid([t / "grid", "--deint", "adaptive", "--show-mask", "--ppm-dir", o / "d1_mask"])
        out = tvid([t / "grid", "--deint", "adaptive", "--out", "screen"], env=dummy).strip().splitlines()[-1]
        gain_static = res["adaptatif"][2] - res["bob"][2]
        gain_moving = res["adaptatif"][1] - res["bob"][1]
        ok = res["adaptatif"][0] > res["bob"][0] + 10 and gain_static > gain_moving
        return ok, "\n".join([f"{k:10s} image {v[0]:.2f} dB | bande de l'objet mobile {v[1]:.2f} dB | "
                              f"zone fixe {v[2]:.2f} dB" for k, v in res.items()] +
                             [f"gain zone fixe {gain_static:+.1f} dB, gain zone mobile {gain_moving:+.1f} dB (D.2)",
                              f"temps réel : {out}"])
    rep.check("D.1-2", "adaptatif : weave sur zones fixes, bob sur zones mobiles", d1)


# --------------------------------------------------------------------------- partie 3

def analyze_stream(rep, src, outdir, pid, mpeg2dec, args, chroma_422):
    """Décode (mpeg2dec), analyse au fil de l'eau, résume, et compare avec ffprobe."""
    an = Analyzer()
    t0 = time.perf_counter()

    def on_frame(i, img):
        total_h = img.shape[0]
        h = total_h // 2 if chroma_422 else total_h - total_h // 3
        an.add(img[:h])
        if i and i % 1000 == 0:
            print(f"    ... {i} images ({time.perf_counter() - t0:.0f} s)")

    n, err = decode(src, outdir, pid, mpeg2dec, keep_pgm=args.keep_pgm,
                    max_frames=args.max_frames or None, on_frame=on_frame)
    rep(f"  mpeg2dec : {n} images en {time.perf_counter() - t0:.1f} s ; "
        f"{min(n, args.keep_pgm)} pgm gardés dans {outdir}")
    if n == 0:
        rep("  ECHEC du décodage. Message de mpeg2dec :")
        rep("    " + err.strip().replace("\n", "\n    "))
        return
    hdr = (Path(outdir) / "0.pgm").read_bytes()[:20].split(b"\n")[:3]
    fl = read_flags_log(Path(outdir) / "flags.log")
    f0 = fl[0]
    cw = f0.width // 2 if f0.width else 0
    sampling = ("4:2:0" if f0.chroma_height * 2 == f0.height else
                "4:2:2" if f0.chroma_height == f0.height else "?")
    rep(f"  pgm 0 : en-tête {b' '.join(hdr).decode()} -> Y {f0.width}x{f0.height}, "
        f"U et V {cw}x{f0.chroma_height} côte à côte -> {sampling}")
    for line in summarize(fl, an):
        rep("  " + line)
    rep("  premières lignes de flags.log :")
    for line in (Path(outdir) / "flags.log").read_text().splitlines()[:5]:
        rep("    " + line)


def ffprobe_cross_check(rep, path, select, n):
    try:
        total, c = ffprobe_frame_flags(path, select, n)
        rep(f"  ffprobe ({total} premières images) (interlaced_frame, top_field_first, repeat_pict) : "
            + ", ".join(f"{k} x{v}" for k, v in sorted(c.items(), key=str)))
    except Exception as e:  # noqa: BLE001
        rep(f"  ffprobe : erreur {e}")


def real_streams(rep, mpeg2dec, args):
    vdir = Path(args.videos)
    out = ROOT / "out" / "verif"
    found = {"elementary": [], "ts": []}
    if not vdir.is_dir():
        rep(f"Dossier {vdir} introuvable : partie 3 non faite.")
        return found
    es = sorted(p for p in vdir.rglob("*") if p.suffix.lower() in (".m2v", ".mpv", ".m2p", ".mpg"))
    ts = sorted(p for p in vdir.rglob("*") if p.suffix.lower() in (".ts", ".m2ts"))

    for src in es:
        rep.section(f"Flux élémentaire : {src.relative_to(vdir)}  ({src.stat().st_size / 1e6:.1f} Mo)")
        try:
            _, streams = describe_streams(src)
            for s in streams:
                rep(f"  ffprobe : {s.get('codec_name')} {s.get('width')}x{s.get('height')} "
                    f"pix_fmt={s.get('pix_fmt')} field_order={s.get('field_order')} "
                    f"r_frame_rate={s.get('r_frame_rate')} profil={s.get('profile')}")
            c422 = any("422" in (s.get("pix_fmt") or "") for s in streams)
        except Exception as e:  # noqa: BLE001
            rep(f"  ffprobe : erreur {e}")
            c422 = False
        ffprobe_cross_check(rep, src, "v:0", args.ffprobe_frames)
        if mpeg2dec:
            analyze_stream(rep, src, out / src.stem, None, mpeg2dec, args, c422)
        found["elementary"].append(src)

    for src in ts:
        rep.section(f"Transport stream : {src.relative_to(vdir)}  ({src.stat().st_size / 1e6:.1f} Mo)")
        try:
            progs, streams = describe_streams(src)
        except Exception as e:  # noqa: BLE001
            rep(f"  ffprobe : erreur {e}")
            continue
        for pr in progs:
            tags = pr.get("tags", {})
            rep(f"  programme {pr.get('program_num')} (program_id {pr.get('program_id')}, "
                f"PMT PID {pr.get('pmt_pid')}) {tags.get('service_name', '')} "
                f"{tags.get('service_provider', '')}".rstrip())
            for s in pr.get("streams", []):
                extra = (f"{s.get('width')}x{s.get('height')} {s.get('field_order', '')} "
                         f"{s.get('r_frame_rate')}" if s.get("codec_type") == "video" else
                         s.get("tags", {}).get("language", ""))
                rep(f"      PID {s.get('id')} ({int(s.get('id'), 16)})  {s.get('codec_type'):9s} "
                    f"{s.get('codec_name')}  {extra}")
        video = [s for s in streams if s.get("codec_type") == "video"]
        by_index = [s["id"] for s in video]
        by_pid = sorted(by_index, key=lambda x: int(x, 16))
        prog_of = {s["id"]: pr.get("program_num") for pr in progs for s in pr.get("streams", [])}
        rep(f"  PID vidéo dans l'ordre de ffprobe/ffplay : {by_index}")
        rep(f"  PID vidéo triés par valeur            : {by_pid}")
        for rank in (1, 3):
            if len(by_index) >= rank:
                a, b = by_index[rank - 1], by_pid[rank - 1]
                rep(f"  {rank}e PID vidéo : {a} (programme {prog_of.get(a)}) dans l'ordre ffprobe"
                    + ("" if a == b else f" ; {b} (programme {prog_of.get(b)}) si tri par valeur"))
        for s in video:
            pid = s["id"]
            rep("")
            rep(f"  --- PID {pid} (programme {prog_of.get(pid)}) ---")
            ffprobe_cross_check(rep, src, f"i:{pid}", args.ffprobe_frames)
            if mpeg2dec and s.get("codec_name") in ("mpeg2video", "mpeg1video"):
                analyze_stream(rep, src, out / f"{src.stem}_{pid}", pid, mpeg2dec, args,
                               "422" in (s.get("pix_fmt") or ""))
            elif s.get("codec_name") not in ("mpeg2video", "mpeg1video"):
                rep(f"  codec {s.get('codec_name')} : pas du MPEG-2, mpeg2dec ne le décode pas")
        found["ts"].append((src, progs, by_index, prog_of))
    return found


# --------------------------------------------------------------------------- partie 4

def visual_todo(rep, found):
    rep("Commandes à lancer (PowerShell ou bash), depuis la racine du dépôt :")
    rep("")
    for src in found["elementary"]:
        d = Path("out") / "verif" / src.stem
        rep(f"# {src.name}")
        rep(f"python tvid.py {d} --out screen --deint none     # A.6 couleurs + cadence frame_period")
        rep(f"python tvid.py {d} --out screen                  # A.10 bob")
        rep(f"vlc --deinterlace=1 --deinterlace-mode bob {src}")
    for src, progs, vids, prog_of in found["ts"]:
        for pid in vids:
            d = Path("out") / "verif" / f"{src.stem}_{pid}"
            rep(f"# {src.name} PID {pid} (programme {prog_of.get(pid)})")
            rep(f"python tvid.py {d} --out screen               # bob selon les flags")
            rep(f"python tvid.py {d} --out screen --heuristic   # B.6")
            rep(f"python tvid.py {d} --out screen --deint adaptive --show-mask   # D")
            rep(f"vlc --program={prog_of.get(pid)} --deinterlace=1 --deinterlace-mode bob {src}")
            rep(f"vlc --program={prog_of.get(pid)} --deinterlace=1 --deinterlace-mode X {src}")
    rep("")
    rep("Points à juger à l'œil (voir README) : couleurs vs vlc, fluidité, bob vs vlc bob,")
    rep("ordre des fields sur bw_numbers, chroma des contours colorés (Jaggies1),")
    rep("cnn : plus de peignes avec --heuristic ; ctv 3e PID : passage des effets spéciaux ;")
    rep("ctv : zones fixes (logo, sous-titres) plus nettes en adaptatif qu'en bob.")


# --------------------------------------------------------------------------- main

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--videos", default=str(ROOT / "videos"))
    p.add_argument("--mpeg2dec", help="chemin de mpeg2dec(.exe) (sinon recherche automatique)")
    p.add_argument("--max-frames", type=int, default=0, help="limite d'images analysées par flux (0 = tout)")
    p.add_argument("--keep-pgm", type=int, default=250, help="pgm gardés sur disque par flux (défaut 250)")
    p.add_argument("--ffprobe-frames", type=int, default=3000, help="images lues par ffprobe (défaut 3000)")
    p.add_argument("--skip-synthetic", action="store_true")
    p.add_argument("--skip-real", action="store_true")
    p.add_argument("--output", default=str(ROOT / "out" / "verif.txt"))
    args = p.parse_args()

    rep = Report(Path(args.output))
    rep(f"Vérification tvid — {time.strftime('%Y-%m-%d %H:%M:%S')}")
    rep.section("1. Environnement")
    rep(f"système : {platform.platform()} ; Python {platform.python_version()} ({sys.executable})")
    rep(f"numpy {np.__version__}")
    try:
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        import pygame
        rep(f"pygame {pygame.version.ver} (SDL {'.'.join(map(str, pygame.get_sdl_version()))})")
    except ImportError:
        rep("pygame : NON INSTALLÉ (pip install pygame) -> affichage écran impossible")
    for tool in ("ffmpeg", "ffprobe"):
        rep(f"{tool} : {shutil.which(tool) or 'NON TROUVÉ'} — {tool_version([tool, '-version'])}")
    exe = find_mpeg2dec(args.mpeg2dec)
    mpeg2dec_ok = False
    if exe:
        rc, out = run([exe, "-h"], timeout=30)
        mpeg2dec_ok = "pgmpipe" in out and "-l" in out
        rep(f"mpeg2dec : {exe} — {out.strip().splitlines()[0] if out.strip() else '(aucune sortie)'}"
            f" — option -l (log des flags) : {'oui' if mpeg2dec_ok else 'NON (binaire non modifié ?)'}")
    else:
        rep("mpeg2dec : NON TROUVÉ (voir README, Installation) -> décodage impossible, "
            "seules les infos ffprobe seront données")
    mpeg2dec = exe if mpeg2dec_ok else None
    vdir = Path(args.videos)
    if vdir.is_dir():
        for f in sorted(vdir.rglob("*")):
            if f.is_file():
                rep(f"vidéo : {f.relative_to(vdir)}  {f.stat().st_size / 1e6:.1f} Mo")
    else:
        rep(f"vidéos : dossier {vdir} absent")

    if not args.skip_synthetic:
        rep.section("2. Tests automatiques sur flux synthétiques")
        if not (shutil.which("ffmpeg") and mpeg2dec):
            rep("NON FAIT : il faut ffmpeg et mpeg2dec (avec l'option -l).")
        else:
            work = ROOT / "out" / "verif_synth"
            (work / "sorties").mkdir(parents=True, exist_ok=True)
            synthetic_checks(rep, mpeg2dec, work)

    found = {"elementary": [], "ts": []}
    if not args.skip_real:
        rep.section("3. Vrais flux (videos/)")
        if not shutil.which("ffprobe"):
            rep("ffprobe introuvable : PID et vérification croisée impossibles.")
        else:
            found = real_streams(rep, mpeg2dec, args)

    rep.section("4. À vérifier à l'œil")
    visual_todo(rep, found)

    rep.section("Bilan")
    rep(", ".join(f"{k}: {v}" for k, v in rep.status.items()) or "aucun test automatique lancé")
    for f in rep.failures:
        rep(f"  ECHEC : {f}")
    rep(f"Rapport complet : {rep.path}")
    return 1 if rep.failures else 0


if __name__ == "__main__":
    sys.exit(main())
