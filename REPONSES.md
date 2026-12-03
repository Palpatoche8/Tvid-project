# Réponses aux questions de l'énoncé

> **ÉTAT : AUCUNE RÉPONSE N'EST ENCORE VÉRIFIÉE SUR LES VRAIS FLUX.**
> `videos/` n'est pas dans le dépôt (trop gros pour GitHub) et l'environnement
> de développement n'avait ni les vidéos, ni vlc, ni écran. Les *mécanismes*
> (décodage, flags, conversion, cadence, bob, heuristique, adaptatif) sont
> validés automatiquement sur des flux synthétiques par `scripts/verif.py`.
> Les *valeurs* propres à pendulum / cnn.ts / ctv.ts (PID, flags, diagnostics)
> seront remplies à partir de `out/verif.txt` produit chez nous.

Marques utilisées :
- **[vérifié synthétique]** : constaté sur un flux de test fabriqué avec ffmpeg
  (ou dans le code) — test automatique de `scripts/verif.py` ;
- **[NON VÉRIFIÉ — vrais flux]** : valeur ou diagnostic propre aux vraies
  vidéos, **pas encore observé** : hypothèse à confirmer avec `out/verif.txt` ;
- **[à vérifier à l'œil]** : nécessite vlc / un écran / un regard humain.

## Tableau d'état

| Question | Mécanisme (verif.py, flux synthétiques) | Vrais flux |
|---|---|---|
| A.1 visualiser avec vlc | — | NON VÉRIFIÉ (à l'œil) |
| A.2 pile de pgm | OK | NON VÉRIFIÉ |
| A.3 structure pgm | OK (720x576 4:2:0, 4:2:2) | NON VÉRIFIÉ (résolution/sampling réels) |
| A.4 flags | OK | NON VÉRIFIÉ (valeurs) |
| A.5 ppm | OK | NON VÉRIFIÉ (couleurs à l'œil) |
| A.6 écran | OK (pilote SDL dummy) | NON VÉRIFIÉ (vrai écran) |
| A.7 cadence CLI | OK (22 images en 2.10 s à 10 ips) | NON VÉRIFIÉ (à l'œil) |
| A.8 frame_period | OK (24 / 25 / 29.97 ips) | NON VÉRIFIÉ (valeur) |
| A.9 priorité cadence | OK | NON VÉRIFIÉ |
| A.10 bob | OK (PSNR, ordre, parité) | NON VÉRIFIÉ (vs vlc, à l'œil) |
| B.1 PID | OK (TS de test) | NON VÉRIFIÉ (valeur) |
| B.2 démux -t | OK | NON VÉRIFIÉ |
| B.3 observation | — | NON VÉRIFIÉ (à l'œil) |
| B.4 flags pf/tff | OK (détection « déclaré progressif mais peigne ») | NON VÉRIFIÉ |
| B.5 progressive_sequence | OK | NON VÉRIFIÉ (valeur, diagnostic) |
| B.6 heuristique | OK (retrouve le bon ordre, 2 flux) | NON VÉRIFIÉ (à l'œil) |
| C.1 programmes, 3e PID | OK (TS de test) | NON VÉRIFIÉ (valeurs) |
| C.2 jouer | OK | NON VÉRIFIÉ |
| C.3 effets spéciaux / montage | OK (fields inversés repérés sur un « montage » de test) | NON VÉRIFIÉ (hypothèse) |
| C.4 1er PID | OK (TS de test) | NON VÉRIFIÉ (valeur) |
| C.5 jouer | OK | NON VÉRIFIÉ |
| C.6 signalisation | OK (repeat_first_field géré) | NON VÉRIFIÉ (hypothèse) |
| D.1 adaptatif | OK (+15 dB vs bob sur grille fixe) | NON VÉRIFIÉ (à l'œil, réglage seuil) |
| D.2 où ça s'améliore | OK (zones fixes +31.8 dB, mobiles +8.8 dB) | NON VÉRIFIÉ (logo/sous-titres ?) |
| D.3 vs vlc X | — | NON VÉRIFIÉ (à l'œil) |

Commandes : `python` sous Windows (PowerShell), `python3` sous Linux.

Préalable (une fois) :
```bash
python scripts/verif.py        # décode tout, écrit out/verif.txt
```
Les vrais flux décodés par verif.py sont dans `out/verif/<nom>` (`<fichier>_<PID>` pour les TS) :
on peut remplacer `out/pendulum`, `out/cnn`... ci-dessous par ces dossiers.

---

## A. Flux MPEG-2 élémentaires

### A.1 — visualiser bw_numbers / pendulum / Jaggies1 avec vlc
```bash
vlc -V x11 videos/elementary/bw_numbers.m2v      # ou -V xvideo
vlc -V x11 videos/elementary/pendulum.m2v
vlc -V x11 videos/elementary/Jaggies1.m2v
```
**[à vérifier à l'œil]** Rôle attendu de chaque flux **[NON VÉRIFIÉ — vrais flux]** :
bw_numbers = un motif noir/blanc différent dans chaque field, pour voir l'ordre
des fields (d'où le clignotement en bob) ; pendulum = mouvement continu, pour
voir les peignes et juger la fluidité ; Jaggies1 = diagonales fines, pour juger
le crénelage d'un désentrelaceur.
**Choix pour nos expériences : pendulum** (mouvement lisible, pas de
clignotement violent ; bw_numbers réservé à la vérification de l'ordre des fields).

### A.2 — convertir en pile de pgm
```bash
python scripts/decode.py videos/elementary/pendulum.m2v out/pendulum
```
(lance `mpeg2dec -o pgmpipe -l flags.log` et écrit `N.pgm` + `flags.log` dans le dossier).
`out/verif.txt` contient déjà, pour chaque vrai flux, l'en-tête du pgm 0, les
flags et leur répartition (`python tvid.py <dossier> --stats` donne la même chose).
**[vérifié synthétique]** mpeg2dec écrit `0.pgm`, `1.pgm`, … dans le dossier courant, une
image par image **affichée** (ordre d'affichage, pas ordre de décodage).
Remarque **[vérifié synthétique]** : sur un flux sans `sequence_end_code`, les 2 dernières
images ne sortent pas (48 pgm pour 50 images) : libmpeg2 attend la suite.

### A.3 — structure des pgm, résolution, profondeur, sampling mode
```bash
ffprobe -v error -show_entries stream=width,height,pix_fmt,field_order videos/elementary/pendulum.m2v
```
**[vérifié synthétique]** (code de `libvo/video_out_pgm.c` + flux de test 720x576) :
- PGM binaire `P5`, maxval 255 → **8 bits** par échantillon, niveaux de gris ;
- ce n'est pas une image : c'est un **conteneur des 3 plans YUV** :
  - en haut, **Y** sur `h` lignes et toute la largeur ;
  - en dessous, sur `chroma_height` lignes, **U à gauche et V à droite**,
    côte à côte (chacun `chroma_width` = largeur/2) ;
- largeur PGM = `2 * chroma_width` (= largeur luma), hauteur PGM = `h + chroma_height` ;
- pour 720x576 : en-tête `P5 720 864 255`, Y 720x576, U et V 360x288
  → **sampling 4:2:0** (chroma divisée par 2 en horizontal et en vertical) ;
  en 4:2:2 la chroma aurait la même hauteur que Y (testé : PGM 720x1152).
- Vérifié octet à octet contre `ffmpeg -pix_fmt yuv420p` : écart max 1 (IDCT).
- Comme les images sont entrelacées, chaque plan contient les deux fields
  entremêlés (lignes paires = top field, impaires = bottom), **chroma comprise**.

**[NON VÉRIFIÉ — vrais flux]** les trois flux de test sont en 720x576 (ou 720x480) 4:2:0 :
le confirmer avec `ffprobe` ci-dessus (`pix_fmt=yuv420p`).

### A.4 — logger progressive_frame, top_field_first, repeat_first_field
**[vérifié synthétique]** Option ajoutée : `mpeg2dec -l <fichier>`, une ligne par image
affichée, alignée sur `N.pgm` (voir `log_frame_flags` dans
`tools/mpeg2dec/src/mpeg2dec.c`). Les flags viennent de
`info->display_picture->flags` (`PIC_FLAG_PROGRESSIVE_FRAME`,
`PIC_FLAG_TOP_FIELD_FIRST`, `PIC_FLAG_REPEAT_FIRST_FIELD`), déjà exposés par libmpeg2.
```bash
python tvid.py out/pendulum --stats        # résumé par plages d'images
```
**[NON VÉRIFIÉ — vrais flux]** pendulum : `progressive_frame=0`, `top_field_first` constant,
`repeat_first_field=0`. À relever.

### A.5 → A.7 — conversion RGB, ppm/écran, cadence forcée
```bash
python tvid.py out/pendulum --deint none                 # -> out/pendulum/ppm/*.ppm
python tvid.py out/pendulum --deint none --out screen
python tvid.py out/pendulum --deint none --out screen --fps 10
```
**[vérifié synthétique]** sur flux de test (mode SDL "dummy"). **[à vérifier à l'œil]** sur
un vrai écran : couleurs correctes (comparer avec vlc), cadence fluide.

### A.8 — frame_period depuis le sequence header
**[vérifié synthétique]** `info->sequence->frame_period` est déjà calculé par libmpeg2 (en
ticks 27 MHz) ; il est journalisé dans chaque ligne de `flags.log`.
Testé : 1080000 à 25 ips, 1125000 à 24 ips, 900900 à 29.97 ips (= 27e6/ips).

### A.9 — cadence : CLI > frame_period > 25 ips
**[vérifié synthétique]** La ligne `N images, cadence X ips (source)` au lancement indique
d'où vient la cadence ; sans `flags.log` → 25 ips par défaut.

### A.10 — bob
```bash
python tvid.py out/pendulum --out screen                 # bob interpolé (défaut)
python tvid.py out/pendulum --out screen --bob dup
vlc -V x11 --deinterlace=1 --deinterlace-mode bob videos/elementary/pendulum.m2v
```
**[vérifié synthétique]** sur flux de test : 2 sorties par image entrelacée, 50 sorties/s,
ordre des fields respecté (ordre inversé = nettement pire, cf. VARIANTES §6).
**[à vérifier à l'œil]** comparaison avec vlc côte à côte ; sur bw_numbers
(attention : clignotement fort), vérifier que les chiffres défilent dans le
bon ordre et ne "reculent" jamais.

---

## B. cnn.ts

### B.1 — PID vidéo
```bash
ffprobe -v error -show_entries stream=index,id,codec_name,codec_type,width,height,field_order -of compact videos/ts/cnn.ts
ffplay videos/ts/cnn.ts          # le PID apparaît entre crochets : Stream #0:0[0x...]
```
**[NON VÉRIFIÉ — vrais flux]** Le PID est la valeur `id=0x…` de la ligne
`codec_type=video`. À relever.

### B.2 — démultiplexer avec mpeg2dec
```bash
python scripts/decode.py videos/ts/cnn.ts out/cnn <PID>        # ex. 0x1e1
```
**[vérifié synthétique]** le chemin `-t <pid>` fonctionne (testé sur un TS à 2 programmes).

### B.3 — désentrelacer et jouer en cadence : qu'observe-t-on ?
```bash
python tvid.py out/cnn --out screen
```
**[NON VÉRIFIÉ — vrais flux]** On s'attend à des **effets de peigne** sur tout ce
qui bouge (texte défilant du bandeau, mouvements de caméra) : notre lecteur,
conforme à la norme, n'a *pas* désentrelacé. À confirmer.

### B.4 — flags progressive_frame / top_field_first : que se passe-t-il ?
```bash
python tvid.py out/cnn --stats
vlc -V x11 --deinterlace-mode bob videos/ts/cnn.ts
vlc -V x11 --deinterlace=1 --deinterlace-mode bob videos/ts/cnn.ts   # désentrelacement forcé
```
**[NON VÉRIFIÉ — vrais flux]** `progressive_frame=1` partout alors que la colonne `comb` de
`--stats` est > 0 (peignes mesurés dans le contenu) : les images sont
**déclarées progressives mais sont entrelacées**. Si c'est le cas, vlc en mode
auto (`--deinterlace=-1`) ne désentrelace pas non plus, et il faut
`--deinterlace=1` pour le forcer — comparer les deux commandes vlc.

### B.5 — progressive_sequence
**[vérifié synthétique]** journalisé (`progressive_sequence=` dans `flags.log`, colonne
`pseq` de `--stats`), lu dans `info->sequence->flags & SEQ_FLAG_PROGRESSIVE_SEQUENCE`.
**[NON VÉRIFIÉ — vrais flux]** `progressive_sequence=1` : l'encodeur affirme que
**toute** la séquence est progressive. Or le contenu est entrelacé (peignes).
L'erreur de compréhension probable : avoir pris `progressive_sequence` /
`progressive_frame` pour une indication sur *la façon de coder* (des images
entières, "frame pictures", plutôt que des fields séparés), alors que ces flags
décrivent *la nature du balayage de la source* et disent au décodeur **comment
l'afficher**. Conséquence : en `progressive_sequence=1`, `top_field_first` ne
porte plus l'ordre des fields (avec `repeat_first_field=0` il doit valoir 0) :
l'ordre des fields du contenu n'est plus signalé du tout.
À vérifier : la colonne `tff` de `--stats` (toujours 0 ?) et la colonne
`ordre mesuré` (T ou B ?).

### B.6 — option heuristique
```bash
python tvid.py out/cnn --out screen --heuristic
python tvid.py out/cnn --out screen --progressive-frame 0 --tff 1   # forçage manuel
python tvid.py out/cnn --out screen --progressive-frame 0 --tff 0
```
**[vérifié sur flux fabriqués]** `--heuristic` détecte les images en peigne et
l'ordre des fields à partir du mouvement, et retrouve le bon choix sur deux
flux "à la cnn" (contenu entrelacé top first / bottom first, encodé en
`progressive_sequence=1`). Détails : VARIANTES §7.
**[à vérifier à l'œil]** sur cnn.ts : plus de peignes, mouvement fluide, pas
d'aller-retour (signe d'un ordre de fields inversé).

---

## C. ctv.ts (plusieurs programmes)

### C.1 — numéros de programmes, 3e PID vidéo
```bash
ffprobe -v error -show_entries program=program_num:stream=id,codec_type,codec_name,width,height -of compact videos/ts/ctv.ts
ffplay videos/ts/ctv.ts           # touche 'v' : stream vidéo suivant ; 'c' : programme suivant
```
**[vérifié synthétique]** sur un TS de test, ffprobe liste chaque programme (`program_num`)
avec ses streams et leur PID (`id`). **[NON VÉRIFIÉ — vrais flux]** relever les
programmes et le 3e PID vidéo. Préciser dans le rapport l'ordre retenu
("3e" dans l'ordre des PID ou des programmes ?).

### C.2 — démultiplexer et jouer
```bash
python scripts/decode.py videos/ts/ctv.ts out/ctv3 <PID_3>
python tvid.py out/ctv3 --out screen
python tvid.py out/ctv3 --stats
```

### C.3 — le gâteau : quel problème pendant les effets spéciaux ? montage ?
```bash
python tvid.py out/ctv3 --stats             # comparer les colonnes tff et "ordre mesuré"
python tvid.py out/ctv3 --out screen --tff 0     # puis --tff 1, sur la plage des effets
vlc -V x11 --program=<num> --deinterlace=1 --deinterlace-mode bob videos/ts/ctv.ts
```
**[NON VÉRIFIÉ — vrais flux]** Problème attendu pendant les effets seulement :
mouvement saccadé en **aller-retour** (ou peignes marqués) en bob, alors que le
reste est correct. Hypothèse sur le montage : les effets ont été **calculés
avec l'ordre de fields inverse** de celui du reste du programme (ou décalés
d'une ligne, ce qui revient à échanger top et bottom), puis insérés sans
correction ; les flags `top_field_first`, eux, ne changent pas.
Comment le prouver : dans `--stats`, sur la plage d'images des effets, la
colonne `ordre mesuré` doit différer de `tff`, et `--tff <inverse>` doit
rendre l'effet fluide (mais casser le reste). Regarder aussi image par image
les ppm de cette plage (`--deint bob` → `out/ctv3/ppm/`).

### C.4 — premier PID vidéo
Même commande qu'en C.1. **[NON VÉRIFIÉ — vrais flux]**

### C.5 — démultiplexer et jouer
```bash
python scripts/decode.py videos/ts/ctv.ts out/ctv1 <PID_1>
python tvid.py out/ctv1 --out screen
```

### C.6 — particularité de la signalisation des images
```bash
python tvid.py out/ctv1 --stats
```
**[NON VÉRIFIÉ — vrais flux]** Piste principale : `repeat_first_field` utilisé
(motif alterné 1/0 avec `top_field_first` qui alterne), sur des images
`progressive_frame=1` : c'est un **télécinéma 3:2 "soft"** (pulldown) : un
contenu film à 23.976 ips codé tel quel, le décodeur devant répéter un field
une image sur deux pour sortir 29.97 ips. Autre piste à vérifier : des flags
qui changent en cours de programme (alternance progressif / entrelacé).
Notre lecteur respecte `repeat_first_field` (durées 3 demi-périodes, ou field
répété en bob) : comparer la fluidité avec `--rff 0`.

---

## D. Désentrelaceur adaptatif

### D.1 — implémentation
```bash
python tvid.py out/ctv3 --out screen --deint adaptive
python tvid.py out/ctv3 --out screen --deint adaptive --show-mask      # zones en bob en rouge
python tvid.py out/ctv3 --out screen --deint adaptive --threshold 4 --block-size 16
```
**[vérifié sur flux de test]** voir VARIANTES §8.

### D.2 — où voit-on le plus d'amélioration (ctv.ts) ? pourquoi ?
**[vérifié sur flux de test]** gain maximal sur les **zones fixes et très
détaillées** : sur une grille fixe de lignes fines, PSNR 27.8 dB contre
12.6 dB en bob. Pourquoi : sur une zone immobile, les deux fields sont les
deux moitiés d'une même image fixe ; le weave les recombine et restitue
**toute la résolution verticale**, alors que le bob n'en garde que la moitié
et fait **scintiller** (un détail d'une ligne n'existe que dans un field sur deux).
**[NON VÉRIFIÉ — vrais flux, à l'œil]** : logo de la chaîne,
**sous-titres incrustés** et bandeaux de texte, décor fixe derrière les acteurs.
Avec `--show-mask`, ces zones doivent rester non teintées.

### D.3 — comparer avec vlc mode X
```bash
vlc -V x11 --program=<num> --deinterlace=1 --deinterlace-mode X videos/ts/ctv.ts
```
**[à vérifier à l'œil]** Attendu : vlc "X" reste meilleur sur les contours en
mouvement (il interpole selon les contours au lieu d'un bob vertical),
comparable sur les zones fixes.
