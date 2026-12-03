"""Lecture de flags.log (écrit par mpeg2dec -l) et choix de la cadence."""
from dataclasses import dataclass

DEFAULT_FPS = 25.0
CLOCK_27MHZ = 27_000_000


@dataclass
class FrameFlags:
    progressive_frame: int = 1
    top_field_first: int = 1
    repeat_first_field: int = 0
    progressive_sequence: int = 0
    frame_period: int = 0              # 0 = inconnu
    type: str = "?"
    width: int = 0
    height: int = 0
    chroma_height: int = 0


def read_flags_log(path):
    """Une entrée par ligne 'clé=valeur ...' ; l'indice = numéro du pgm."""
    frames = []
    with open(path) as f:
        for line in f:
            kv = dict(item.split("=", 1) for item in line.split())
            frames.append(FrameFlags(
                progressive_frame=int(kv["progressive_frame"]),
                top_field_first=int(kv["top_field_first"]),
                repeat_first_field=int(kv["repeat_first_field"]),
                progressive_sequence=int(kv["progressive_sequence"]),
                frame_period=int(kv["frame_period"]),
                type=kv.get("type", "?"),
                width=int(kv.get("width", 0)),
                height=int(kv.get("height", 0)),
                chroma_height=int(kv.get("chroma_height", 0)),
            ))
    return frames


def choose_fps(cli_fps, flags):
    """Priorité : option --fps > frame_period du sequence header > 25 ips."""
    if cli_fps:
        return cli_fps, "ligne de commande"
    for fl in flags:
        if fl.frame_period:
            return CLOCK_27MHZ / fl.frame_period, f"frame_period={fl.frame_period}"
    return DEFAULT_FPS, "défaut"
