# Variantes envisagées par élément

Pour chaque élément : les variantes, celle retenue et pourquoi, et des pistes
concrètes pour modifier le code soi-même. Les options CLI citées permettent de
comparer les variantes sans toucher au code (`python3 tvid.py --help`).

---

## 1. Modifs mpeg2dec : flags, frame_period, progressive_sequence (A.4, A.8, B.5)

**Variante A — sidecar `flags.log` via une option `-l <fichier>`** (retenue)
Une ligne `clé=valeur` par image *affichée*, écrite au même endroit que l'appel
`output->draw` : la ligne N correspond donc à `N.pgm`. Tout vient de
`mpeg2_info_t` (déjà exposé par libmpeg2), aucune modif du parsing bas niveau.
+ alignement image ↔ flags garanti, lisible à l'œil, `grep`/`awk` friendly
− un fichier de plus à transporter avec les pgm
```c
if (info->display_fbuf) {
    log_frame_flags (info);   /* lit info->display_picture->flags,
                                 info->sequence->frame_period / ->flags */
    output->draw (...);
}
```

**Variante B — `fprintf(stderr, ...)` puis parsing de la sortie**
+ 3 lignes de C − mélangé aux autres messages de mpeg2dec, il faut rediriger
et filtrer ; facile de perdre l'alignement si un message s'intercale.

**Variante C — encoder les flags dans le nom du pgm** (`12_p0_t1_r0.pgm`)
+ aucun fichier annexe − modifie `video_out_pgm.c` (autre module), le parser
devient fragile, et `frame_period` / `progressive_sequence` n'ont rien à faire
dans chaque nom de fichier.

**Pourquoi A** : le plus simple à lire et à exploiter, et la modif reste isolée
dans `src/mpeg2dec.c` (une fonction `log_frame_flags` + une option).

Point vérifié : `frame_period` vaut bien 27e6/ips (1080000 à 25 ips, 1125000 à
24, 900900 à 29.97) sur des flux générés par ffmpeg.

**Pistes pour le modifier**
- Journaliser aussi `display_picture_2nd` (field pictures) et le
  `temporal_reference` : `log_frame_flags` dans `tools/mpeg2dec/src/mpeg2dec.c`.
- Ajouter les infos du GOP (`info->gop`, `GOP_FLAG_CLOSED_GOP`,
  `GOP_FLAG_BROKEN_LINK`) — utile pour repérer les coupures de montage (partie C).
- Journaliser `SEQ_MASK_VIDEO_FORMAT` et la colour description
  (`seq->colour_primaries`, `matrix_coefficients`) pour choisir la matrice
  YUV→RGB automatiquement (`tvid/flags.py` + `tvid/color.py`).

---

## 2. Parsing du .pgm et extraction Y, U, V (A.3, A.5)

Disposition vérifiée sur un flux 720x576 (en-tête `P5\n720 864\n255\n`) et
comparée octet à octet avec `ffmpeg -pix_fmt yuv420p` (écart max 1, dû à l'IDCT) :
Y en haut (h lignes), puis U à gauche et V à droite sur `chroma_height` lignes.

**Variante A — parser PGM générique** (blancs + commentaires `#`)
+ lit n'importe quel PGM − ~20 lignes pour un cas que mpeg2dec ne produit pas.

**Variante B — en-tête strict au format de mpeg2dec + assert de taille** (retenue)
```python
HEADER = re.compile(rb"P5\n(\d+) (\d+)\n255\n")
m = HEADER.match(data); w, h = int(m[1]), int(m[2])
assert len(data) == m.end() + w * h          # détecte un pgm tronqué
img = np.frombuffer(data, np.uint8, offset=m.end()).reshape(h, w)
y, u, v = img[:hy], img[hy:, :w//2], img[hy:, w//2:]   # vues, pas de copie
```
+ court, échoue bruyamment si le fichier n'est pas celui attendu
− ne lit que les PGM de mpeg2dec (assumé)

**Variante C — Pillow / imageio**
+ une ligne − dépendance en plus, pas de contrôle de cohérence.

**Pourquoi B** : choix de l'équipe (Thomas). Le seul point délicat est la
hauteur de Y : l'en-tête donne `h + chroma_height`. On lit `chroma_height`
dans `flags.log`, sinon on suppose du 4:2:0 (`h = 2/3` de la hauteur PGM).
Les fichiers sont triés numériquement (`10.pgm` après `9.pgm`).

**Pistes pour le modifier**
- Lire directement la sortie `mpeg2dec -o pgmpipe` (pgm concaténés sur stdout)
  au lieu d'un dossier : boucle sur `HEADER.match` dans `tvid/pgm.py`, et
  `load_stream` dans `tvid/pipeline.py`. Évite d'écrire des Go sur disque.
- Gérer le 4:4:4 (`UUVV` sur deux lignes, cf. commentaire de
  `video_out_pgm.c`) dans `split_planes`.
- Rogner à `display_width/height` (sequence display extension) au lieu de la
  taille codée multiple de 16 : `split_planes`, après avoir journalisé ces
  champs côté mpeg2dec.

---

## 3. Conversion YUV → RGB (A.5)

Paramètres comparables en CLI : `--yuv-matrix bt601|bt709`, `--full-range`,
`--chroma-upsampling dup|interp`.

**Variante A — flottant numpy, matrice paramétrée, chroma interpolée avec le
bon positionnement** (retenue)
```python
y = (Y - 16) * 255/219 ; cb = (U - 128) * 255/224 ; cr = (V - 128) * 255/224
r = y + 2(1-Kr) cr
b = y + 2(1-Kb) cb
g = y - 2Kb(1-Kb)/Kg cb - 2Kr(1-Kr)/Kg cr        # Kg = 1 - Kr - Kb
```
Chroma 4:2:0 → 4:4:4 avec `resample_2x(c, offset, axis)` : l'échantillon k est
à la position `2k + offset` ; offset 0 en horizontal (co-situé avec les colonnes
paires), 0.5 en vertical pour une image progressive, 0.25 / 0.75 pour un field
top / bottom (voir section bob).
Implémentée sous forme matricielle (`yuv_to_rgb_matrix` construit `A` et
`offset` depuis Kr, Kb et le range, puis `rgb = yuv @ A.T + offset`) : même
résultat au bit près que les trois formules, mais 4.6 ms au lieu de 7.4 ms par
image 720x576 — ça a suffi pour que l'adaptatif tienne les 50 fields/s.
+ lisible, une seule fonction de rééchantillonnage sert aussi au bob
− flottant (float32) : rapide avec numpy, mais pas exact au bit près comme du matériel

**Variante B — entier virgule fixe** (style libmpeg2 `convert/rgb.c`)
```python
# BT.601 range limité, coefficients * 256
c = Y.astype(np.int32) - 16; d = U - 128; e = V - 128
r = (298*c + 409*e + 128) >> 8
g = (298*c - 100*d - 208*e + 128) >> 8
b = (298*c + 516*d + 128) >> 8
```
+ ce que fait le matériel, exact au bit près − une table par matrice/range,
moins lisible, et l'interpolation chroma doit aussi être faite en entier.

**Variante C — duplication de chroma sans positionnement + matrice fixe BT.601**
+ 5 lignes − couleurs décalées d'une demi-ligne et marches d'escalier sur les
contours colorés ; disponible via `--chroma-upsampling dup` pour comparer.

**Pourquoi A, BT.601, range limité par défaut** : MPEG-2 SD (PAL/NTSC) est en
BT.601 range limité sauf indication contraire dans la sequence display
extension. Testé : sur une mire ffmpeg, BT.601 donne 28.8 dB de PSNR vs la
conversion de ffmpeg, BT.709 23 dB (les écarts restants sont sur les contours
saturés : ffmpeg interpole la chroma autrement).

**Pistes pour le modifier**
- Choisir la matrice automatiquement selon `matrix_coefficients` (à journaliser
  dans mpeg2dec) : `yuv_to_rgb` dans `tvid/color.py`, appelé par `tvid.py`.
- Remplacer l'interpolation linéaire par un filtre plus long (4 taps, Catmull-Rom)
  dans `resample_2x` : comparer sur les contours rouges de Jaggies1.
- Implémenter la variante B en option `--yuv-arith int` et mesurer le gain
  (`time python3 tvid.py ...`).
- Gérer le rapport d'aspect pixel (`pixel_width/height` du sequence header,
  16:9 anamorphique) en redimensionnant à l'affichage.

---

## 4. Architecture de l'app et sortie ppm / écran (A.6)

**Variante A — un seul script** : tout dans `tvid.py`.
+ un fichier à lire − devient un mur de 500 lignes avec bob + adaptatif.

**Variante B — petits modules + générateur** (retenue)
```
tvid.py            CLI, boucle de lecture (ppm ou écran)
tvid/pgm.py        lecture pgm, découpage Y/U/V
tvid/flags.py      lecture flags.log, choix de la cadence
tvid/color.py      rééchantillonnage chroma, YUV -> RGB
tvid/deinterlace.py bob, adaptatif
tvid/heuristics.py détection de peigne / ordre des fields (B.6)
tvid/pipeline.py   render() : pgm -> Output(yuv, durée) dans l'ordre d'affichage
tvid/output.py     PpmSink, ScreenSink (pygame), Clock
```
`render()` est un générateur qui produit des `Output(yuv, halfperiods, ...)`.
Les deux sorties consomment le même flux : ppm ignore la durée, l'écran s'en
sert pour la cadence. Le désentrelaceur ne connaît pas la sortie.
+ chaque fichier fait une chose, on peut tester une étape seule dans un REPL
− il faut suivre le flux à travers 3-4 fichiers

**Variante C — pipeline par processus** (mpeg2dec `pgmpipe` | tvid)
+ pas de fichiers intermédiaires − plus dur à déboguer, il faut quand même
le flags.log à côté.

**Affichage pygame** : `pygame.image.frombuffer(rgb.tobytes(), (w, h), "RGB")`
puis `blit` + `flip` (pas de transposition, contrairement à `surfarray`).
Barre de titre = numéro d'image, type, flags, cadence (utile pour B.4).

**Pistes pour le modifier**
- Agrandir la fenêtre (x2) pour mieux voir les artefacts : `pg.transform.scale`
  dans `ScreenSink.show` (`tvid/output.py`), option `--zoom`.
- Pas à pas image par image (touche flèche droite en pause) dans
  `ScreenSink.poll` : très utile pour analyser les parties B et C.
- Mettre en cache les RGB pour rejouer en boucle sans recalculer.

---

## 5. Gestion de la cadence (A.7, A.9) — partie de Lancelot

Priorité de la cadence (`choose_fps` dans `tvid/flags.py`) :
`--fps` en CLI > `27e6 / frame_period` lu dans flags.log > 25 ips.

L'unité de temps du lecteur est la **demi-période** (durée d'un field) :
une image progressive dure 2 demi-périodes (3 avec `repeat_first_field`),
un field désentrelacé en bob dure 1 demi-période. Ainsi la cadence double
naturellement en bob (50 sorties/s pour un flux à 25 ips) sans cas particulier.

**Variante A — `sleep(1/fps)` après chaque image**
```python
for img in images:
    show(img)
    time.sleep(1 / fps)
```
+ 3 lignes − le temps de calcul et d'affichage s'ajoute à chaque image : à 10 ms
de calcul et 25 ips, la vidéo tourne à 20 ips. L'erreur s'accumule (dérive).

**Variante B — horloge absolue avec rattrapage** (retenue)
```python
t0 = perf_counter(); ticks = 0
for out in stream:
    deadline = t0 + ticks * halfperiod
    if perf_counter() - deadline > 2 * halfperiod:   # > 1 image de retard
        ticks += out.halfperiods; continue          # on saute (drop)
    rgb = convert(out)                               # calcul AVANT l'attente
    sleep(max(0, deadline - perf_counter()))
    show(rgb); ticks += out.halfperiods
```
Chaque image vise une date absolue `t0 + n * période` : un retard ponctuel
n'est pas propagé, l'image suivante est simplement affichée sans attendre.
Si on a plus d'une image de retard, on saute des sorties (on économise la
conversion RGB et l'affichage) : la vidéo reste synchrone avec le temps réel,
comme un vrai lecteur (qui doit rester synchrone avec le son).
`--no-drop` désactive le saut : on affiche tout, la vidéo ralentit.
+ pas de dérive, comportement d'un vrai lecteur, testable (stats en fin de lecture)
− un peu plus de code ; `time.sleep` a une précision ~1 ms (suffisant à 50 Hz)

**Variante C — synchro sur le rafraîchissement écran (vsync)**
`pygame.display.set_mode(..., vsync=1)` et compter les rafraîchissements.
+ aucun déchirement d'image − dépend de l'écran (60 Hz ≠ 25/50 Hz → saccades
3:2 de toute façon), pas portable, pas de contrôle de la cadence demandée.

**Pourquoi B** : c'est la seule qui respecte vraiment la cadence quand le
calcul prend du temps (bob et adaptatif). Testé (pilote SDL "dummy") :
48 images à 25 ips en 1.91 s (attendu 47/25 = 1.88 s + 1re image) ;
`--fps 100` sur un flux de 28 images → 18 affichées, 10 sautées.

**Pour l'oral** : savoir expliquer pourquoi le calcul est fait *avant*
l'attente (on convertit pendant le temps qu'on aurait passé à dormir), et
pourquoi le seuil de saut est d'une image (2 demi-périodes) et pas zéro
(sinon la moindre gigue de l'ordonnanceur ferait sauter des images).

**Pistes pour le modifier**
- Rendre le seuil de saut configurable (`--drop-threshold` en ms) dans
  `play_screen` (`tvid.py`).
- Afficher en direct le retard et le nombre d'images sautées dans la barre de
  titre (`clock.late()` dans `play_screen`).
- Remplacer le dernier ms de `sleep` par une attente active pour une précision
  sub-milliseconde (`Clock.wait` dans `tvid/output.py`) et mesurer la gigue.
- Si on prend trop de retard en adaptatif : calculer les images dans un thread
  (file `queue.Queue` de taille 3) pendant que le thread principal attend.

---

## 6. Désentrelaceur bob (A.10) — partie de Lancelot

Options : `--deint none|bob`, `--bob dup|interp`, et forçage des flags
`--progressive-frame flags|0|1`, `--tff flags|0|1`, `--rff flags|0|1`.

### Ce que fait le bob, pas à pas (`render` dans `tvid/pipeline.py`)
1. Pour chaque image : si `progressive_frame == 1` (ou `--deint none`), on
   l'affiche telle quelle pendant 2 demi-périodes (3 si `repeat_first_field`,
   ou 2/4/6 si `progressive_sequence`, cf. `frame_halfperiods`).
2. Sinon on sort **un field par sortie**, dans l'ordre donné par
   `top_field_first` (`field_order`) : `[top, bottom]` si tff=1,
   `[bottom, top]` sinon, `+ [premier]` si `repeat_first_field`.
   Chaque sortie dure 1 demi-période → 50 sorties/s pour un flux 25 ips.
3. Chaque field est extrait en yuv444 à demi-hauteur (`field_to_444`),
   puis remis à pleine hauteur (`bob` → `resample_2x(field, parity)`).

### Les deux subtilités à savoir défendre
- **Décalage vertical selon la parité** : la ligne k du field est la ligne
  image `2k + parity`. Le bottom field est donc une ligne image plus bas que
  le top. On reconstruit avec `offset = parity`. Sans ça, l'image saute d'une
  ligne de haut en bas 50 fois par seconde (scintillement des contours horizontaux).
- **Chroma 4:2:0 entrelacée** : la chroma est entrelacée elle aussi
  (ligne chroma paire → top field, impaire → bottom). On prend donc
  `U[parity::2]` comme pour Y. Dans le field, la chroma n'est pas au milieu
  de deux lignes luma comme en progressif (0.5) mais à 0.25 (top) ou 0.75
  (bottom) ligne de field (position normalisée MPEG-2 : ligne image 0.5 pour
  le top, 2.5 pour le bottom). `field_to_444` dans `tvid/color.py`.

**Variante A — duplication de lignes** (`--bob dup`)
```python
out[2k + parity] = out[2k + parity + 1] = field[k]   # (bord : ligne 0 du bottom = field[0])
```
+ trivial, aucun flou − contours en escalier, la ligne dupliquée n'est pas
au même endroit selon la parité : le décalage d'une ligne reste visible
(scintillement vertical plus fort).

**Variante B — interpolation linéaire** (retenue, défaut `--bob interp`)
```python
out[2k + parity] = field[k]                          # lignes existantes : copiées
out[2k + parity + 1] = (field[k] + field[k + 1]) / 2 # lignes manquantes : moyenne
```
Implémenté par `resample_2x(field, offset=parity, axis=0)`, la même fonction
que pour la chroma : la ligne k du field est en position `2k + parity`.
+ lignes manquantes au bon endroit, moins de scintillement, coût négligeable
− légère perte de netteté verticale (inhérente au bob)

**Variante C — interpolation orientée contours (ELA)**
Pour chaque pixel manquant, on cherche la direction (−1, 0, +1 pixel) où
`|haut[x+d] - bas[x-d]|` est minimale et on moyenne dans cette direction.
+ diagonales beaucoup moins crénelées (Jaggies1 !) − 3x plus de calcul, plus de code.

**Pourquoi B** : meilleur compromis simplicité / qualité. Mesuré sur un flux de
test fabriqué depuis une mire 50p (on connaît l'image attendue pour chaque field) :

| sortie | PSNR vs source 50p |
|---|---|
| bob interp, bon ordre des fields | 25.1 dB |
| bob dup, bon ordre | 24.7 dB |
| pas de désentrelacement (`--deint none`) | 23.8 dB |
| bob, ordre inversé (`--tff 0` sur un flux tff) | 20.8 dB |
| bob sans décalage de parité (test manuel) | 25.0 dB |

Le décalage chroma 0.25/0.75 n'a pas pu être validé par ce test (la mire
ffmpeg n'a pas une chroma entrelacée MPEG-2 réelle) : **à vérifier à l'œil**
sur les contours colorés de Jaggies1 / pendulum, en comparant avec
`--chroma-upsampling dup`.

**Pour l'oral** : un bob ne « répare » rien, il affiche chaque field au bon
moment et au bon endroit. La résolution verticale est divisée par 2 mais la
résolution temporelle est doublée (50 images/s), donc le mouvement est fluide.
C'est pour ça que `bw_numbers.m2v` clignote : un détail d'une ligne n'existe
que dans un des deux fields.

**Pistes pour le modifier**
- Implémenter la variante C (ELA) comme `--bob ela` : nouvelle fonction dans
  `tvid/deinterlace.py`, appelée depuis `render` (`tvid/pipeline.py`).
- Désentrelacer uniquement la luma et faire la chroma en duplication pour
  gagner du temps : `field_to_444` / `bob`.
- Gérer les *field pictures* (deux pictures par image, colonne
  `field_pictures=1` du log) : vérifier que les flags pris sont bien ceux du
  premier field.
- Option `--deint weave-check` qui affiche le field courant en noir/blanc et
  l'autre en couleur, pour voir l'ordre des fields à l'œil.

---

## 7. Option heuristique pour un flux mal signalé (B.6) — partie de Lancelot

Contexte : quand l'encodeur déclare `progressive_sequence = 1` (donc toutes
les images `progressive_frame = 1`) alors que le contenu est entrelacé, un
lecteur conforme à la norme n'a aucune raison de désentrelacer : on voit des
peignes sur tout ce qui bouge. Et en `progressive_sequence = 1`,
`top_field_first` ne décrit plus l'ordre des fields (il sert, avec
`repeat_first_field`, à répéter l'image 2 ou 3 fois) : on ne connaît donc
même pas l'ordre des fields.

Options : `--heuristic` (= `--progressive-frame detect --tff detect`),
`--comb-threshold`, et le forçage manuel `--progressive-frame 0 --tff 0|1`.

**Variante A — forçage manuel** (déjà là : `--progressive-frame 0 --tff 1`)
+ zéro code, parfait pour expérimenter − il faut connaître l'ordre des fields,
et un flux qui mélange vrai progressif et entrelacé (pubs, inserts) sera
désentrelacé partout (perte de résolution verticale sur le vrai progressif).

**Variante B — détection de peigne par image + ordre des fields d'après le
mouvement** (retenue : `--heuristic`, `tvid/heuristics.py`)
1. *Peigne* (`comb_fraction`) : pour chaque ligne, on compare l'écart avec les
   lignes voisines de l'**autre** field (`inter`) et avec les lignes voisines
   du **même** field (`intra`). Sur une image progressive ils sont du même
   ordre ; sur une image entrelacée qui bouge, `inter >> intra`. On compte
   les blocs 16x16 où `inter > 10` et `inter > 2 * intra` ; au-delà de
   `--comb-threshold` (0.2 % des blocs) l'image est traitée comme entrelacée.
   Une image entrelacée **immobile** n'a pas de peigne : elle est affichée
   telle quelle, ce qui est justement le bon résultat (weave parfait).
2. *Ordre des fields* (`FieldOrderDetector`) : avec l'image précédente
   (Tp, Bp) et la courante (T, B), si c'est top first alors Bp et T sont
   consécutifs dans le temps (Tp et B sont à 3 fields d'écart), et
   inversement. On compare `|Bp - T|` et `|Tp - B|` (fields remis à pleine
   hauteur avec leur décalage de parité), on lisse sur quelques images.
```python
inter = |Y[r] - (Y[r-1] + Y[r+1]) / 2|      # voisines de l'autre field
intra = |Y[r] - (Y[r-2] + Y[r+2]) / 2|      # voisines du même field
peigne = mean_bloc(inter) > 10  and  mean_bloc(inter) > 2 * mean_bloc(intra)
score  = 0.8 * score + 0.2 * (|Tp - B| - |Bp - T|)   # > 0 : top first
```
+ s'adapte image par image, aucune connaissance préalable du flux
− seuils empiriques ; un contenu à fines rayures horizontales peut déclencher
un faux positif (sans gravité : il est alors désentrelacé en bob).

**Variante C — se fier à `top_field_first` même en progressive_sequence**
Hypothèse : l'encodeur a recopié l'ordre des fields de la source dans `tff`.
+ trivial − en `progressive_sequence = 1`, la norme impose `tff = 0` quand
`rff = 0` : si le flux respecte ça, l'info est perdue. **À vérifier sur
cnn.ts** avec `--stats` (le tff varie-t-il ?).

**Pourquoi B** : c'est la seule qui ne demande pas de deviner à la main.
Validée (`python scripts/make_test_streams.py` + `scripts/psnr.py`) sur deux flux fabriqués exprès (contenu entrelacé top first et
bottom first, encodés avec `progressive_sequence = 1`, `tff = 0`) :

| flux | flags du flux | forcé tff=1 | forcé tff=0 | `--heuristic` |
|---|---|---|---|---|
| contenu top first | 23.8 dB (peignes) | **25.1** | 20.9 | **25.1** |
| contenu bottom first | 23.7 dB (peignes) | 21.1 | **25.1** | **25.1** |

(PSNR vs la source 50p ; l'heuristique trouve à chaque fois le bon choix.)

**Pour l'oral** : savoir expliquer pourquoi le mauvais ordre des fields est
**pire** que pas de désentrelacement du tout (le mouvement va en avant-arrière
50 fois par seconde), et pourquoi le test d'ordre compare des fields de
parité opposée remis à pleine hauteur (sinon le décalage d'une ligne
fausserait la mesure).

**Pistes pour le modifier**
- Exposer `min_level` et `ratio` de `comb_fraction` en options
  (`tvid/heuristics.py`, `tvid.py`) et les régler sur cnn.ts.
- Décision par scène plutôt que par image (vote sur les N dernières images) :
  évite qu'une image peu animée bascule seule en progressif, dans
  `resolve_flags` (`tvid/pipeline.py`).
- Ne calculer le détecteur d'ordre que sur une bande centrale de l'image pour
  aller 4x plus vite (`FieldOrderDetector.update`).
- Combiner avec l'adaptatif (partie D) : `--heuristic --deint adaptive`.

---

## 8. Désentrelaceur adaptatif spatial (D) — partie de Lancelot

Options : `--deint adaptive`, `--block-size`, `--threshold`, `--metric mad|max`,
`--motion-planes y|yuv`, `--dilate`, `--show-mask` (zones en bob teintées en rouge).
Code : `AdaptiveDeinterlacer` dans `tvid/deinterlace.py`, appelé par `render`.

### Principe (dans l'ordre de l'énoncé)
Pour chaque field courant F(t), de parité p :
1. **découpage** de F(t) en blocs `block x block` (en lignes de field, donc
   `block` de large sur `2*block` de haut dans l'image) ;
2. **mesure** du mouvement entre F(t) et le field de **même parité**
   précédent F(t-2). Même parité = mêmes lignes de l'image : on peut comparer
   pixel à pixel sans se soucier du décalage d'une ligne. (Comparer F(t) et
   F(t-1) mesurerait aussi la différence spatiale entre lignes paires et
   impaires : tout contour horizontal paraîtrait "en mouvement".)
3. bloc **en mouvement** (métrique > seuil) → lignes manquantes interpolées
   (bob) : pas de peigne, mais demi-résolution verticale ;
4. bloc **immobile** → lignes manquantes copiées depuis le field précédent
   F(t-1), de parité opposée (weave) : pleine résolution verticale, et c'est
   exact puisque rien n'a bougé.
Les lignes du field courant sont toujours recopiées telles quelles. La chroma
suit la décision prise sur la luma (même masque sur les 3 plans en 4:4:4).

```python
diff   = |F(t) - F(t-2)|[..., Y]                       # même parité
metric = mean(diff par bloc)          # ou max avec --metric max
moving = metric > seuil
out[p::2]   = F(t)                                     # lignes existantes
out[1-p::2] = where(moving, bob(F(t))[1-p::2], F(t-1)) # lignes manquantes
```

### Choix et variantes envisagées
**Métrique** — *A. SAD moyen par bloc* (retenue, `--metric mad`) : robuste au
bruit (une moyenne sur 64 pixels lisse le bruit de compression).
*B. Différence max* (`--metric max`) : détecte un petit objet dans un grand
bloc, mais un seul pixel bruité suffit à basculer en bob → seuil à monter
(~30). *C. Comptage de pixels > seuil* : intermédiaire, deux seuils à régler.

**Plans** — *luma seule* (retenue, `--motion-planes y`) : le mouvement se voit
sur la luma, la chroma 4:2:0 est moins résolue et plus bruitée.
*Y+U+V* (`--motion-planes yuv`) : utile seulement pour un objet coloré de même
luminance que le fond (rare).

**Taille des blocs** — 8 (retenue) : assez fin pour suivre un contour d'objet ;
16 = moins de calcul mais grandes zones de bob autour des objets ; 4 = plus de
blocs isolés qui clignotent bob/weave d'un field à l'autre.

**Transitions entre blocs** — *A. coupure franche* (retenue, `--dilate 0`).
*B. dilatation* (`--dilate 1`) : un bloc voisin d'un bloc en mouvement passe
aussi en bob, pour attraper les bords d'objet sous le seuil. *C. masque
progressif* (mélange pondéré bob/weave selon la métrique, en rampe entre
seuil bas et seuil haut) : pas de frontière visible, un paramètre de plus.

**Seuil** — 8 niveaux (sur 255) en SAD moyen : au-dessus du bruit de
compression typique (2-4), en dessous d'un vrai mouvement.

### Mesures (flux de test : grille fixe de lignes fines + objet qui bouge)
Reproduire : `python scripts/make_test_streams.py`, puis `python3 tvid.py out/test/grid --deint adaptive --ppm-dir out/test/g` et `python3 scripts/psnr.py out/test/g out/test/grid50.rgb --to 60` (sorties 20 à 59).
| réglage | image entière | bande de l'objet |
|---|---|---|
| bob | 12.6 dB | 13.0 dB |
| adaptatif bloc 8, mad, seuil 8, dilate 0 (défaut) | **27.8 dB** | **21.6 dB** |
| idem dilate 1 | 25.4 dB | 20.6 dB |
| bloc 16 (dilate 1) | 23.6 dB | 19.8 dB |
| seuil 1 (tout en bob ou presque) | 19.9 dB | 16.7 dB |
| seuil 40 | 26.3 dB | 20.9 dB |

La grille fixe est restituée en pleine résolution (le bob la floute et la
fait scintiller), l'objet en mouvement reste sans peigne. La dilatation, que
j'avais d'abord mise par défaut, *dégrade* ce test (elle remet en bob la
grille fixe autour de l'objet) : défaut passé à 0. **À revérifier à l'œil
sur ctv.ts** (bords des personnages qui bougent : apparition de peignes ?).

Vitesse : ~10 ms par field en 720x576 ; avec la conversion matricielle, le
lecteur tient 50 fields/s (96 sorties affichées, 0 sautée sur le flux de test).

**Pour l'oral** : savoir dire pourquoi on compare F(t) à F(t-2) et pas
F(t-1) (point 2 ci-dessus), pourquoi le weave est *exact* sur une zone
immobile (les deux fields sont deux moitiés de la même image fixe), et
pourquoi le gain est maximal sur les **zones fixes très détaillées** : textes,
logos de chaîne, bandeaux, décors (c'est la question D.2).

**Pistes pour le modifier**
- Masque progressif (variante C des transitions) : remplacer le `np.where`
  de `AdaptiveDeinterlacer.process` par `alpha * bob + (1 - alpha) * weave`
  avec `alpha = clip((metric - s1) / (s2 - s1), 0, 1)`.
- Vérifier aussi le mouvement du field opposé (F(t-1) vs F(t-3)), puisque
  c'est lui qu'on recopie en weave : garder un historique de 2 fields par
  parité dans `self.last`.
- Si c'est trop lent sur une autre machine : `numba.njit` sur une boucle
  explicite par bloc (calcul de la métrique + copie des lignes) dans
  `tvid/deinterlace.py`, ou réduire le coût de `field_to_444` en ne
  calculant le mouvement que sur Y avant de convertir la chroma.
- Remplacer le bob des zones en mouvement par un ELA (interpolation selon les
  contours) : c'est l'idée de base de yadif / du mode "X" de vlc.
