#!/bin/sh
# Décode un flux MPEG-2 en pile de pgm + journal des flags.
#   scripts/decode.sh <fichier.m2v|.ts> <dossier_sortie> [pid]
# Produit <dossier_sortie>/N.pgm et <dossier_sortie>/flags.log
# (mpeg2dec écrit ses pgm dans le dossier courant, d'où le cd).
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
MPEG2DEC="$ROOT/build/mpeg2dec/src/mpeg2dec"
[ -x "$MPEG2DEC" ] || { echo "Lancez d'abord scripts/build_mpeg2dec.sh" >&2; exit 1; }
[ $# -ge 2 ] || { echo "usage: $0 <entrée> <dossier_sortie> [pid]" >&2; exit 1; }
IN=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
mkdir -p "$2"
cd "$2"
rm -f ./*.pgm flags.log
if [ -n "$3" ]; then
    "$MPEG2DEC" -o pgm -l flags.log -t "$3" "$IN"
else
    "$MPEG2DEC" -o pgm -l flags.log "$IN"
fi
echo "$(ls ./*.pgm | wc -l) images dans $2"
