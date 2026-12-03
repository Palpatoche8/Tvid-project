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

## 2026-12-03 — Changement de méthode de travail
- Décision (Thomas) : Claude fait tout le projet (A, B, C, D) d'un coup, sans s'arrêter pour faire choisir l'équipe. Pour chaque gros élément, Claude implémente la variante qu'il recommande et documente les alternatives dans `VARIANTES.md`. Claude répond aux questions d'analyse dans `REPONSES.md`, commit et push sur la branche de travail.
- Conséquence : les choix ci-dessous (sauf le parser) ont été **faits par Claude sur délégation de Thomas**, pas débattus en équipe. À relire avant la soutenance.

## 2026-12-03 — Parser .pgm
- Variantes : A. parser PGM générique ; B. en-tête strict mpeg2dec + assert de taille ; C. Pillow/imageio.
- Retenue : **B** (tranché par Thomas).
- Testé : plans Y/U/V identiques à `ffmpeg -pix_fmt yuv420p` (écart max 1), U à gauche, V à droite ; 4:2:2 aussi.

## 2026-12-03 — Éléments choisis par Claude (délégation)
Détail des variantes, mesures et pistes dans `VARIANTES.md` (numéro de section entre parenthèses).
- **Modifs mpeg2dec (§1)** : option `-l <fichier>`, une ligne clé=valeur par image affichée (fichier sidecar `flags.log`), tout lu dans `mpeg2_info_t`. Alternatives : stderr, flags dans le nom des pgm. Testé : frame_period = 27e6/ips à 24, 25, 29.97.
- **YUV → RGB (§3)** : flottant, BT.601 range limité par défaut, chroma interpolée avec positionnement MPEG-2 ; forme matricielle. Alternatives en CLI : `--yuv-matrix bt709`, `--full-range`, `--chroma-upsampling dup`. Testé : BT.601 plus proche de ffmpeg (28.8 dB) que BT.709 (23 dB).
- **Architecture (§4)** : modules `tvid/` + générateur `render()` produisant des sorties avec durée en demi-périodes.
- **Cadence (§5)** : horloge absolue, saut d'images si plus d'une image de retard (`--no-drop` pour désactiver). Testé : 48 images à 25 ips en 1.91 s.
- **Bob (§6)** : interpolation linéaire avec décalage de parité, chroma des fields à 0.25/0.75 ligne ; `--bob dup` disponible. Testé vs source 50p : 25.1 dB (dup 24.7, sans désentrelacement 23.8, ordre inversé 20.8).
- **Heuristique B.6 (§7)** : détection de peigne par image + ordre des fields estimé sur le mouvement (`--heuristic`). Testé sur deux flux fabriqués en `progressive_sequence=1` : retrouve le bon ordre (25.1 dB) dans les deux cas.
- **Adaptatif (§8)** : blocs 8, SAD moyen sur la luma entre fields de même parité, seuil 8, coupure franche (`--dilate 0`). Testé sur grille fixe + objet mobile : 27.8 dB contre 12.6 dB en bob. La dilatation, d'abord mise à 1, dégradait la mesure (25.4 dB) : passée à 0.
- **Performance** : conversion YUV→RGB passée en produit matriciel (7.4 → 4.6 ms) au lieu de numba ; l'adaptatif tient alors 50 fields/s sur le conteneur de développement.

## Non vérifié (à faire par l'équipe)
- Aucune observation sur les vraies vidéos (absentes du conteneur), ni comparaison vlc, ni affichage sur un vrai écran : voir la fin du `README.md` et les marques **[hypothèse]** de `REPONSES.md`.

## 2026-12-03 — Vérification sous Windows
- Demande (Thomas) : un script de vérification Python qui tourne sous Windows (PowerShell), décode les vrais flux, logge flags / frame_period / progressive_sequence / PID, et écrit tout dans `out/verif.txt` pour l'envoyer à Claude.
- Fait par Claude : `scripts/verif.py` (17 tests automatiques sur flux synthétiques + analyse des vrais flux + commandes pour l'examen visuel) ; scripts shell remplacés par `scripts/decode.py` et `scripts/make_test_streams.py` ; `tools/bin/mpeg2dec.exe` compilé par compilation croisée mingw-w64 (non testé sous Windows : Wine indisponible).
- Choix techniques : décodage via `mpeg2dec -o pgmpipe` lu au fil de l'eau (analyse de flux longs sans écrire tous les pgm, 250 gardés par flux) ; vérification croisée des flags avec `ffprobe -show_frames` ; si mpeg2dec ne marche pas, l'analyse ffprobe reste disponible.
- Testé (Linux) : 17/17 OK ; décodage d'un flux de 2900 images sans blocage.
- `REPONSES.md` : tableau d'état ; toutes les valeurs propres aux vrais flux marquées **NON VÉRIFIÉ** en attendant `out/verif.txt`.
