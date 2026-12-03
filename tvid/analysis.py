"""Analyse d'un flux décodé : flags + mesures sur le contenu, résumé par plages.

Utilisé par `tvid.py --stats` et par `scripts/verif.py`.
"""
from collections import Counter

from .heuristics import FieldOrderDetector, comb_fraction


class Analyzer:
    """Accumule, image par image, les mesures sur la luma :
    comb  = fraction de blocs en peigne (0 = aucun peigne),
    order = ordre des fields estimé sur le mouvement ('T' top first, 'B' bottom first).
    """

    def __init__(self, comb_threshold=0.002):
        self.detector = FieldOrderDetector(initial_tff=1)
        self.comb_threshold = comb_threshold
        self.comb = []
        self.order = []

    def add(self, y):
        self.comb.append(comb_fraction(y))
        self.order.append("BT"[self.detector.update(y)])


def _short(s, n):
    return s if len(s) <= n else s[:n // 2] + "…" + s[-(n // 2 - 1):]


def summarize(flags, analyzer=None, max_lines=60):
    """Lignes de texte : résumé global puis plages d'images aux flags identiques."""
    n = len(flags) if analyzer is None else min(len(flags), len(analyzer.comb))
    flags = flags[:n]
    lines = []
    if n == 0:
        return ["(aucune image)"]
    fp = Counter(f.frame_period for f in flags)
    lines.append(f"images analysées : {n}")
    lines.append("frame_period : " + ", ".join(
        f"{p} ({27e6 / p:.3f} ips) x{c}" if p else f"inconnu x{c}" for p, c in fp.items()))
    lines.append("progressive_sequence : " + ", ".join(
        f"{v} x{c}" for v, c in Counter(f.progressive_sequence for f in flags).items()))
    lines.append("tailles : " + ", ".join(
        f"{w}x{h} (chroma h={ch}) x{c}" for (w, h, ch), c in
        Counter((f.width, f.height, f.chroma_height) for f in flags).items()))
    lines.append("types : " + ", ".join(
        f"{t} x{c}" for t, c in sorted(Counter(f.type for f in flags).items())))
    lines.append("(progressive_frame, top_field_first, repeat_first_field) : " + ", ".join(
        f"({a},{b},{c}) x{k}" for (a, b, c), k in sorted(Counter(
            (f.progressive_frame, f.top_field_first, f.repeat_first_field) for f in flags).items())))
    if analyzer:
        combed = sum(c > analyzer.comb_threshold for c in analyzer.comb[:n])
        lines.append(f"images avec peigne mesuré (> {analyzer.comb_threshold}) : "
                     f"{combed}/{n} ; comb moyen {sum(analyzer.comb[:n]) / n:.4f}")
        mismatch = [i for i in range(n) if not flags[i].progressive_frame
                    and analyzer.order[i] != "BT"[flags[i].top_field_first]]
        lines.append(f"images entrelacées dont l'ordre mesuré contredit top_field_first : "
                     f"{len(mismatch)}" + (f" ({_ranges(mismatch)})" if mismatch else ""))

    lines.append("")
    head = "images        pseq pf tff rff frame_period  taille    "
    lines.append(head + ("comb   ordre mesuré   types" if analyzer else "types"))
    start, shown = 0, 0
    key = lambda f: (f.progressive_sequence, f.progressive_frame, f.top_field_first,
                     f.repeat_first_field, f.frame_period, f.width, f.height)
    for i in range(1, n + 1):
        if i < n and key(flags[i]) == key(flags[start]):
            continue
        if shown == max_lines:
            lines.append(f"… (plages suivantes omises, voir flags.log)")
            break
        f = flags[start]
        types = _short("".join(x.type for x in flags[start:i]), 16)
        row = (f"{start:6d}-{i - 1:<6d} {f.progressive_sequence:4d} {f.progressive_frame:2d} "
               f"{f.top_field_first:3d} {f.repeat_first_field:3d} {f.frame_period:12d}  "
               f"{f.width}x{f.height:<5d} ")
        if analyzer:
            comb = sum(analyzer.comb[start:i]) / (i - start)
            row += f"{comb:6.4f} {_short(''.join(analyzer.order[start:i]), 13):14s} "
        lines.append(row + types)
        start, shown = i, shown + 1
    return lines


def _ranges(idx):
    """[3,4,5,9] -> '3-5, 9' (limité à 10 plages)."""
    out, s = [], idx[0]
    for a, b in zip(idx, idx[1:] + [None]):
        if b != a + 1:
            out.append(f"{s}-{a}" if a != s else f"{s}")
            s = b
    return ", ".join(out[:10]) + (" …" if len(out) > 10 else "")
