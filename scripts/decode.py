#!/usr/bin/env python3
"""Décode un flux MPEG-2 en N.pgm + flags.log (Linux, macOS, Windows).

    python scripts/decode.py <fichier.m2v|.ts> <dossier_sortie> [pid] [--max-frames N]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tvid.decode import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
