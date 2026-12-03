# Journal de décisions

Format par élément : date · variantes envisagées · variante retenue · qui a tranché · pourquoi · tests effectués.

## 2026-12-03 — Fichiers hors git
- Décision (équipe) : `videos/` et les sorties générées (`.pgm`, `.ppm`) ne sont jamais versionnés ; les sorties vont dans `out/`, ignoré par `.gitignore`.
- Raison : fichiers trop gros pour GitHub.

## 2026-12-03 — Équipe et répartition
- Équipe : Thomas (pilote la session), Lancelot. Claude code avec Thomas, y compris les parties de Lancelot (avec explications détaillées pour qu'il puisse les reprendre et les défendre).
- Thomas : mpeg2dec (A.4, A.8, B.5), démultiplexage TS (B.1, B.2, C.1, C.4), conversion YUV → RGB + ppm + affichage (A.5, A.6).
- Lancelot : cadence (A.7, A.9), bob (A.10), heuristique B.6, désentrelaceur adaptatif (D).
- Ordre de travail : celui de l'énoncé.

## 2026-12-03 — Langage + lib d'affichage
- Variantes envisagées : A. C + SDL2 ; B. Python + numpy + pygame ; C. Python + numpy + OpenCV.
- Retenue : **B — Python + numpy + pygame** (tranché par Thomas).
- Pourquoi : code rapide à écrire et surtout facile à modifier. Opérations numpy lisibles, parité des fields et alignement chroma commentés. Si un point devient trop lent : proposer des variantes (numba, etc.) plutôt que réécrire en C.
- Tests : aucun pour l'instant.

## 2026-12-03 — Compilation de mpeg2dec
- Constat : dans `tools/mpeg2dec` poussé, `configure` n'est pas exécutable et le dossier `.auto/` manque (`configure: error: cannot find install-sh`).
- Contournement testé (copie hors dépôt) : `autoreconf -fi && ./configure && make` → compile, `src/mpeg2dec -o pgm` fonctionne sur un flux de test généré par ffmpeg.

## 2026-12-03 — Désentrelaceur bob (A.10)
- Retenue : bob par interpolation linéaire verticale (`tvid/deinterlace.py`), réutilise `field_to_444` (chroma placée à 0.25 / 0.75 dans le field) puis `resample_2x` avec offset = parité. Seules les images `progressive_frame=0` sont désentrelacées, dans l'ordre `top_field_first` ; chaque field dure 1 demi-période.
- Options : `--deinterlace none|bob` (défaut bob), `--force-progressive 0|1`, `--force-tff 0|1` (conseil de l'énoncé, utile pour B et C).
- Tests (pendulum.m2v, 533 images entrelacées TFF) : 1066 ppm en bob ; les lignes du field sont conservées à l'identique et les lignes manquantes sont la moyenne de leurs voisines ; le field top montre « O », le bottom « K ». À l'écran (pilote dummy) : 641 affichées, 425 sautées en 17.8 s — la conversion Python est trop lente pour 59.94 sorties/s, la durée totale est respectée.
